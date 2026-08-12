"""CSRF: stateless double-submit + проверка источника запроса.

Токен — HMAC от хеша сессии, поэтому отдельная колонка в БД не нужна и он
автоматически становится недействительным при ротации сессии.
"""

from __future__ import annotations

import hmac
from hashlib import sha256
from urllib.parse import urlsplit

from fastapi import Request, Response

from app.config import settings
from app.core.keys import K_CSRF
from app.security.sessions import CSRF_COOKIE_NAME, session_hash

HEADER_NAME = "X-CSRF-Token"
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS", "TRACE"})
ANON_MARKER = "anonymous"


def make_token(session_token: str | None) -> str:
    base = session_hash(session_token) if session_token else ANON_MARKER
    return hmac.new(K_CSRF, base.encode(), sha256).hexdigest()


def set_csrf_cookie(response: Response, session_token: str | None) -> str:
    token = make_token(session_token)
    response.set_cookie(
        CSRF_COOKIE_NAME,
        token,
        httponly=False,  # его читает фронт, чтобы положить в заголовок
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
        max_age=settings.session_ttl_days * 86400,
    )
    return token


def _origin_allowed(request: Request) -> bool:
    origin = request.headers.get("origin")
    referer = request.headers.get("referer")
    site = request.headers.get("sec-fetch-site")

    if site in {"same-origin", "same-site", "none"}:
        # none — переход по адресной строке; для unsafe-методов это всё равно
        # требует совпадения Origin ниже, если заголовок присутствует
        if site != "none":
            return True

    candidate = origin or referer
    if not candidate:
        # ни Origin, ни Referer, ни Sec-Fetch-Site — отказываем: это не браузерный запрос
        return site == "same-origin"

    parts = urlsplit(candidate)
    expected = urlsplit(settings.app_origin)
    if parts.hostname == expected.hostname:
        return True
    # self-hosted часто открывают по IP или другому имени того же сервера
    host_header = request.headers.get("host", "").split(":")[0]
    return bool(host_header) and parts.hostname == host_header


def verify_csrf(request: Request, session_token: str | None) -> str | None:
    """Возвращает код ошибки либо None, если запрос прошёл проверку."""
    if request.method in SAFE_METHODS:
        return None

    if not _origin_allowed(request):
        return "csrf_origin"

    sent = request.headers.get(HEADER_NAME) or ""
    expected = make_token(session_token)
    if not sent or not hmac.compare_digest(sent, expected):
        return "csrf_token"
    return None
