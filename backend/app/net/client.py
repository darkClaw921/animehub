"""Единственный исходящий HTTP-клиент приложения.

Один долгоживущий экземпляр на процесс: HLS-серия это порядка сотен запросов,
и новый TLS-handshake на каждый сегмент недопустим.

Редиректы обрабатываются вручную — каждый хоп заново проходит проверку SSRF,
а при смене хоста сбрасываются Cookie и Authorization.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from types import TracebackType
from typing import Any

import httpx

from app.config import settings
from app.net.encoding import decode_body
from app.net.ssrf import BlockedUrl, validate_and_pin
from app.net.transport import PinnedTransport

log = logging.getLogger(__name__)

MAX_REDIRECTS = 3

# лимиты тел по типам содержимого — чтобы одна страница не съела память процесса
LIMIT_HTML = 2 * 1024 * 1024
LIMIT_JSON = 1 * 1024 * 1024
LIMIT_M3U8 = 4 * 1024 * 1024
LIMIT_KEY = 1024
LIMIT_SUBTITLE = 512 * 1024
LIMIT_IMAGE = 5 * 1024 * 1024

DEFAULT_TIMEOUT = httpx.Timeout(connect=5.0, read=20.0, write=10.0, pool=5.0)


class BodyTooLarge(Exception):
    def __init__(self, limit: int) -> None:
        super().__init__(f"Ответ превышает допустимые {limit} байт")
        self.limit = limit


@dataclass(slots=True)
class FetchResult:
    status_code: int
    url: str
    headers: httpx.Headers
    content: bytes

    @property
    def text(self) -> str:
        return decode_body(self.content, self.headers.get("content-type"))


class SafeAsyncClient:
    def __init__(self, *, user_agent: str | None = None) -> None:
        self._client = httpx.AsyncClient(
            transport=PinnedTransport(retries=0, verify=True),
            follow_redirects=False,  # редиректы ведём сами, чтобы проверять каждый хоп
            http2=False,
            timeout=DEFAULT_TIMEOUT,
            limits=httpx.Limits(max_connections=32, max_keepalive_connections=16),
            headers={
                "User-Agent": user_agent or settings.parser_user_agent,
                # Сжатие разрешаем: часть источников без него отвечает ошибкой шлюза.
                # Защиту это не ослабляет — тело читается потоково и обрывается по
                # РАСПАКОВАННЫМ байтам, так что архивная бомба упрётся в тот же лимит;
                # заявленный Content-Length при сжатии лишь перестаёт быть подсказкой.
                # Без brotli и zstd намеренно: их нет в образе, а httpx о них не просит.
                "Accept-Encoding": "gzip, deflate",
            },
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def __aenter__(self) -> SafeAsyncClient:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        await self.aclose()

    # --- низкоуровневый доступ ---

    async def stream_with_redirects(
        self,
        method: str,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        max_redirects: int = MAX_REDIRECTS,
        extra_blocklist: set[str] | None = None,
        timeout: httpx.Timeout | None = None,
    ) -> tuple[httpx.Response, str]:
        """Возвращает НЕзакрытый потоковый ответ и итоговый URL после всех редиректов.

        Итоговый URL возвращается явным элементом кортежа: он нужен как base для
        относительных ссылок в m3u8, и подвешивать его атрибутом на Response нельзя.
        """
        current = url
        hop_headers = dict(headers or {})

        for hop in range(max_redirects + 1):
            target = validate_and_pin(current, extra_blocklist=extra_blocklist)
            request = self._client.build_request(
                method,
                target.url,
                headers=hop_headers,
                timeout=timeout or DEFAULT_TIMEOUT,
                extensions={"pinned_target": target},
            )
            response = await self._client.send(request, stream=True)

            if response.status_code not in (301, 302, 303, 307, 308) or hop == max_redirects:
                return response, str(target.url)

            location = response.headers.get("location", "")
            await response.aclose()
            if not location:
                raise BlockedUrl("bad_redirect", "Источник вернул редирект без адреса")

            next_url = str(httpx.URL(current).join(location))
            if httpx.URL(next_url).host != httpx.URL(current).host:
                # кросс-хостовый переход: секреты предыдущего хоста дальше не едут
                hop_headers.pop("Cookie", None)
                hop_headers.pop("cookie", None)
                hop_headers.pop("Authorization", None)
                hop_headers.pop("authorization", None)
            current = next_url

        raise BlockedUrl("too_many_redirects", "Слишком много перенаправлений")

    async def fetch(
        self,
        url: str,
        *,
        method: str = "GET",
        headers: dict[str, str] | None = None,
        max_bytes: int = LIMIT_HTML,
        extra_blocklist: set[str] | None = None,
        timeout: httpx.Timeout | None = None,
    ) -> FetchResult:
        """Скачивает тело целиком с жёстким лимитом по РАСПАКОВАННЫМ байтам."""
        response, final_url = await self.stream_with_redirects(
            method,
            url,
            headers=headers,
            extra_blocklist=extra_blocklist,
            timeout=timeout,
        )
        try:
            declared = response.headers.get("content-length")
            if declared and declared.isdigit() and int(declared) > max_bytes:
                raise BodyTooLarge(max_bytes)

            chunks: list[bytes] = []
            total = 0
            async for chunk in response.aiter_bytes():
                total += len(chunk)
                if total > max_bytes:
                    raise BodyTooLarge(max_bytes)
                chunks.append(chunk)
            body = b"".join(chunks)
        finally:
            await response.aclose()

        return FetchResult(
            status_code=response.status_code,
            url=final_url,
            headers=response.headers,
            content=body,
        )

    async def get_json(
        self,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        params: dict[str, Any] | None = None,
    ) -> Any:
        full = str(httpx.URL(url).copy_merge_params(params or {}))
        result = await self.fetch(
            full,
            headers={"Accept": "application/json", **(headers or {})},
            max_bytes=LIMIT_JSON,
        )
        if result.status_code >= 400:
            raise httpx.HTTPStatusError(
                f"{result.status_code} от {url}",
                request=httpx.Request("GET", url),
                response=httpx.Response(result.status_code),
            )
        import json

        return json.loads(result.content)

    async def post_json(
        self,
        url: str,
        payload: dict[str, Any],
        *,
        headers: dict[str, str] | None = None,
    ) -> Any:
        import json

        target = validate_and_pin(url)
        request = self._client.build_request(
            "POST",
            target.url,
            json=payload,
            headers={"Accept": "application/json", **(headers or {})},
            extensions={"pinned_target": target},
        )
        response = await self._client.send(request, stream=True)
        try:
            chunks: list[bytes] = []
            total = 0
            async for chunk in response.aiter_bytes():
                total += len(chunk)
                if total > LIMIT_JSON:
                    raise BodyTooLarge(LIMIT_JSON)
                chunks.append(chunk)
            body = b"".join(chunks)
        finally:
            await response.aclose()

        if response.status_code >= 400:
            raise httpx.HTTPStatusError(
                f"{response.status_code} от {url}",
                request=request,
                response=httpx.Response(response.status_code),
            )
        return json.loads(body)


def detect_block(status_code: int, headers: httpx.Headers, body: bytes) -> str | None:
    """Распознаёт антибот-заглушку. Возвращает код причины либо None.

    Для нашего продукта это не редкий случай, а штатный сценарий: интерфейс импорта
    отдельно рисует карточку «сайт закрыл доступ» с кнопками «Повторить» и «Убрать источник».
    """
    if status_code not in (401, 403, 429, 503):
        return None

    lowered = body[:4096].lower()
    if headers.get("cf-mitigated") or b"just a moment" in lowered or b"cf-chl" in lowered:
        return "cloudflare_challenge"
    if b"ddos-guard" in lowered or "__ddg1" in headers.get("set-cookie", "").lower():
        return "ddos_guard"
    if status_code == 403:
        return "http_403"
    if status_code == 429:
        return "http_429"
    return "http_block"
