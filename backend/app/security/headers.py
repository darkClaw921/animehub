"""Заголовки безопасности и условный gzip.

CSP собрана под реальные потребности приложения:
- style-src 'unsafe-inline' — все прогресс-бары дизайна это style={{width}} (атрибут стиля);
- worker-src blob: — hls.js поднимает воркер из blob;
- media-src blob: — MSE-буферы плеера;
- frame-src 'none' — чужие плееры мы не встраиваем, видео идёт через собственный прокси.
"""

from __future__ import annotations

import gzip
import io

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.config import settings

CSP = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob:; "
    "media-src 'self' blob:; "
    "worker-src 'self' blob:; "
    "connect-src 'self'; "
    "font-src 'self'; "
    "object-src 'none'; "
    "frame-src 'none'; "
    "frame-ancestors 'none'; "
    "base-uri 'none'; "
    "form-action 'self'"
)

GZIP_TYPES = (
    "application/json",
    "application/problem+json",
    "text/html",
    "text/css",
    "text/plain",
    "application/javascript",
    "text/javascript",
    "image/svg+xml",
)

# проксирование и картинки исключены: сжатие сняло бы Content-Length и сломало 206 Partial Content
GZIP_EXCLUDED_PREFIXES = ("/api/v1/stream", "/api/v1/img")

MIN_GZIP_SIZE = 900


class SecurityHeadersMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path: str = scope.get("path", "")
        is_stream = path.startswith(GZIP_EXCLUDED_PREFIXES)

        async def send_wrapper(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers.setdefault("x-content-type-options", "nosniff")
                headers.setdefault("referrer-policy", "no-referrer")
                headers.setdefault("x-frame-options", "DENY")
                headers.setdefault("cross-origin-opener-policy", "same-origin")
                headers.setdefault("cross-origin-resource-policy", "same-origin")
                headers.setdefault("x-robots-tag", "noindex, nofollow")
                # microphone=(self) — под голосовой ввод в поиске. Пустой список
                # запрещает фичу и своему origin тоже, и Web Speech API в этом случае
                # молча отдаёт not-allowed: ни запроса разрешения, ни внятной ошибки.
                # Разрешено ровно своё происхождение, встраивать нас всё равно нельзя
                # (frame-ancestors 'none'). Остальные датчики остаются закрытыми.
                headers.setdefault(
                    "permissions-policy",
                    "geolocation=(), microphone=(self), camera=(), payment=(), usb=()",
                )
                if not is_stream:
                    headers.setdefault("content-security-policy", CSP)
                # HSTS только под HTTPS: иначе self-hosted на http://192.168.x.x получит белый экран
                if settings.https_enabled:
                    headers.setdefault(
                        "strict-transport-security", "max-age=31536000; includeSubDomains"
                    )
            await send(message)

        await self.app(scope, receive, send_wrapper)


class ConditionalGZipMiddleware:
    """Сжимает только текстовые ответы и никогда — потоковые."""

    def __init__(self, app: ASGIApp, minimum_size: int = MIN_GZIP_SIZE) -> None:
        self.app = app
        self.minimum_size = minimum_size

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        accepts = any(
            k == b"accept-encoding" and b"gzip" in v.lower()
            for k, v in scope.get("headers", [])
        )
        path: str = scope.get("path", "")
        if not accepts or path.startswith(GZIP_EXCLUDED_PREFIXES):
            await self.app(scope, receive, send)
            return

        state: dict = {"start": None, "compress": False, "body": io.BytesIO()}

        async def send_wrapper(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                ctype = headers.get("content-type", "").split(";")[0].strip()
                already = "content-encoding" in headers
                state["compress"] = ctype in GZIP_TYPES and not already
                state["start"] = message
                if not state["compress"]:
                    await send(message)
                return

            if message["type"] == "http.response.body":
                if not state["compress"]:
                    await send(message)
                    return
                state["body"].write(message.get("body", b""))
                if message.get("more_body", False):
                    return

                raw = state["body"].getvalue()
                start = state["start"]
                headers = MutableHeaders(scope=start)
                if len(raw) < self.minimum_size:
                    headers["content-length"] = str(len(raw))
                    await send(start)
                    await send({"type": "http.response.body", "body": raw, "more_body": False})
                    return

                packed = gzip.compress(raw, compresslevel=5)
                headers["content-encoding"] = "gzip"
                headers["content-length"] = str(len(packed))
                headers.add_vary_header("accept-encoding")
                await send(start)
                await send({"type": "http.response.body", "body": packed, "more_body": False})

        await self.app(scope, receive, send_wrapper)
