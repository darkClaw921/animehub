"""Определение кодировки страницы.

Порядок: заголовок Content-Type → <meta charset> → utf-8 → windows-1251.
Фолбэк на cp1251 не декоративный: jut.su и sibnet до сих пор отдают именно её.
"""

from __future__ import annotations

import re

_META_CHARSET = re.compile(
    rb"""<meta[^>]+charset\s*=\s*["']?\s*([a-zA-Z0-9_\-]+)""", re.IGNORECASE
)
_META_HTTP_EQUIV = re.compile(
    rb"""<meta[^>]+content\s*=\s*["'][^"']*charset\s*=\s*([a-zA-Z0-9_\-]+)""", re.IGNORECASE
)

_ALIASES = {
    "cp1251": "windows-1251",
    "win-1251": "windows-1251",
    "utf8": "utf-8",
}


def _normalize(name: str) -> str:
    n = name.strip().lower()
    return _ALIASES.get(n, n)


def detect_charset(body: bytes, content_type: str | None) -> str:
    if content_type:
        for chunk in content_type.split(";"):
            chunk = chunk.strip()
            if chunk.lower().startswith("charset="):
                return _normalize(chunk[len("charset=") :].strip("\"' "))

    head = body[:4096]
    for pattern in (_META_CHARSET, _META_HTTP_EQUIV):
        match = pattern.search(head)
        if match:
            return _normalize(match.group(1).decode("ascii", "ignore"))

    return ""


def decode_body(body: bytes, content_type: str | None = None, fallback: str = "") -> str:
    """Текст страницы. fallback — кодировка из профиля сайта.

    Профиль подсказывает кодировку только там, где сайт о ней молчит: сайты переезжают
    на utf-8, не предупреждая, и записанная в профиле cp1251 превратила бы уже
    исправленную страницу обратно в мусор.
    """
    charset = detect_charset(body, content_type)
    candidates = [c for c in (charset, _normalize(fallback), "utf-8", "windows-1251") if c]

    for enc in candidates:
        try:
            return body.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return body.decode("utf-8", errors="replace")
