"""Субтитры: приведение к WebVTT — единственному формату, который умеет <track>.

SRT конвертируется на лету, ASS отбрасывается ещё на этапе разбора источника
(в episode_source_tracks он помечен is_supported=0): рендерить его в браузере нечем.
"""

from __future__ import annotations

import re

from app.net.encoding import decode_body

MAX_CUES = 20_000

# теги, которые WebVTT действительно понимает; всё остальное вырезаем вместе с разметкой
ALLOWED_TAGS = frozenset({"b", "i", "u", "c", "v", "lang", "ruby", "rt"})

_SRT_TIME = re.compile(
    r"(?P<sh>\d{1,3}):(?P<sm>\d{2}):(?P<ss>\d{2})[,.](?P<sms>\d{1,3})"
    r"\s*-->\s*"
    r"(?P<eh>\d{1,3}):(?P<em>\d{2}):(?P<es>\d{2})[,.](?P<ems>\d{1,3})"
    r"(?P<rest>.*)"
)
_SEQ_LINE = re.compile(r"^\d{1,6}$")
_TAG = re.compile(r"<(/?)([A-Za-z][A-Za-z0-9._-]*)([^>]*)>")


def _strip_unknown_tags(text: str) -> str:
    """Оставляем только разметку VTT. Таймстемп-теги <00:00:01.000> начинаются с цифры и не трогаются."""

    def repl(match: re.Match[str]) -> str:
        name = match.group(2).lower()
        # v и lang несут аргумент через пробел: <v Рэн>, <lang ru>
        base = name.split(".")[0]
        return match.group(0) if base in ALLOWED_TAGS else ""

    return _TAG.sub(repl, text)


def _normalize_timeline(line: str) -> str | None:
    match = _SRT_TIME.match(line.strip())
    if match is None:
        return None
    g = match.groupdict()
    start = f"{int(g['sh']):02d}:{g['sm']}:{g['ss']}.{g['sms'].ljust(3, '0')[:3]}"
    end = f"{int(g['eh']):02d}:{g['em']}:{g['es']}.{g['ems'].ljust(3, '0')[:3]}"
    # хвост вроде «line:0 position:20%» VTT понимает, SRT-координаты X1:… — нет
    rest = g["rest"].strip()
    if rest.startswith("X1:") or rest.startswith("X2:"):
        rest = ""
    return f"{start} --> {end}{(' ' + rest) if rest else ''}"


def srt_to_vtt(text: str) -> str:
    """Конвертация SRT → WebVTT: запятая в дробной части, порядковые номера как id."""
    out: list[str] = ["WEBVTT", ""]
    cues = 0
    previous_blank = True

    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = raw.rstrip()
        timeline = _normalize_timeline(line)
        if timeline is not None:
            out.append(timeline)
            cues += 1
            if cues > MAX_CUES:
                break
            previous_blank = False
            continue
        # порядковый номер перед строкой времени в VTT не нужен
        if previous_blank and _SEQ_LINE.match(line.strip()):
            continue
        out.append(_strip_unknown_tags(line))
        previous_blank = not line.strip()

    return "\n".join(out).strip() + "\n"


def normalize_vtt(text: str) -> str:
    body = text.replace("\r\n", "\n").replace("\r", "\n")
    if not body.lstrip("﻿").startswith("WEBVTT"):
        body = "WEBVTT\n\n" + body.lstrip()
    return _strip_unknown_tags(body).strip() + "\n"


def to_vtt(content: bytes, content_type: str | None = None) -> str:
    """Приводит тело к WebVTT независимо от того, что заявил источник."""
    text = decode_body(content, content_type).lstrip("﻿")
    if text.lstrip().startswith("WEBVTT"):
        return normalize_vtt(text)
    if _SRT_TIME.search(text):
        return srt_to_vtt(text)
    # ни VTT, ни SRT — отдавать это плееру бессмысленно
    raise ValueError("Формат субтитров не распознан")
