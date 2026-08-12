"""Очистка строк, пришедших с чужих сайтов.

Названия серий и тайтлов попадают в интерфейс и в лог импорта, поэтому из них
убираются управляющие символы и переключатели направления письма — ими маскируют
настоящее содержимое строки (классика: «серия‮gpj.exe»).
"""

from __future__ import annotations

import re
import unicodedata

_BIDI = dict.fromkeys(
    [
        0x202A,
        0x202B,
        0x202C,
        0x202D,
        0x202E,
        0x2066,
        0x2067,
        0x2068,
        0x2069,
        0x200E,
        0x200F,
        0x061C,
    ]
)

_TAGS = re.compile(r"<[^>]{0,200}>")
_WS = re.compile(r"\s+")

LIMIT_TITLE = 300
LIMIT_DESCRIPTION = 5000
LIMIT_LOG = 500


def clean_text(raw: object = None, *, limit: int = LIMIT_TITLE, keep_newlines: bool = False) -> str:
    if not raw:
        return ""
    if not isinstance(raw, str):
        # Сюда приходит всё, что прислал чужой сайт. Поле, где вчера была строка, завтра
        # оказывается объектом, и разбор целого тайтла не должен на этом падать: такое
        # значение нам просто нечего показать пользователю.
        return ""

    text = unicodedata.normalize("NFC", raw)
    text = text.translate(_BIDI)
    text = _TAGS.sub(" ", text)
    text = "".join(
        ch
        for ch in text
        if ch in ("\n", "\t") or unicodedata.category(ch) not in ("Cc", "Cf", "Co", "Cs")
    )

    if keep_newlines:
        text = "\n".join(_WS.sub(" ", line).strip() for line in text.splitlines())
        text = re.sub(r"\n{3,}", "\n\n", text).strip()
    else:
        text = _WS.sub(" ", text).strip()

    return text[:limit].strip()


def clean_title(raw: str | None) -> str:
    return clean_text(raw, limit=LIMIT_TITLE)


def clean_description(raw: str | None) -> str:
    return clean_text(raw, limit=LIMIT_DESCRIPTION, keep_newlines=True)


def clean_log(raw: str | None) -> str:
    return clean_text(raw, limit=LIMIT_LOG)
