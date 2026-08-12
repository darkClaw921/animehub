"""Переписывание HLS-плейлистов под собственный прокси.

Плейлист — единственное место, где чужие URL попадают в наш ответ, поэтому решение
о допустимости принимается здесь, ДО первого запроса за сегментом: ссылка на чужой
хост выбрасывается вместе со своим тегом, а плейлист под Widevine объявляется
непроигрываемым целиком (ровно случай Crunchyroll с экрана каталога источников).
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit

MAX_BODY_BYTES = 4 * 1024 * 1024
MAX_LINES = 50_000

# теги, у которых переписывается атрибут URI="…"; значение — вид ресурса
URI_TAGS: dict[str, str] = {
    "EXT-X-KEY": "key",
    "EXT-X-SESSION-KEY": "key",
    "EXT-X-MAP": "segment",
    "EXT-X-MEDIA": "playlist",
    "EXT-X-I-FRAME-STREAM-INF": "playlist",
    "EXT-X-PART": "segment",
    "EXT-X-PRELOAD-HINT": "segment",
    "EXT-X-RENDITION-REPORT": "playlist",
}

# схемы защиты, которые мы не умеем и не будем расшифровывать
DRM_KEYFORMATS = (
    "urn:uuid:edef8ba9-79d6-4ace-a3c8-27dcd51d21ed",  # Widevine
    "urn:uuid:9a04f079-9840-4286-ab92-e65be0885f95",  # PlayReady
    "com.apple.streamingkeydelivery",  # FairPlay
    "com.microsoft.playready",
)
DRM_METHODS = ("SAMPLE-AES-CTR", "SAMPLE-AES-CENC")

_ATTR = re.compile(r'([A-Za-z0-9-]+)=("[^"]*"|[^,]*)')
_URI_ATTR = re.compile(r'(URI=)"([^"]*)"', re.IGNORECASE)
# теги, которые описывают выброшенную строку и без неё становятся мусором
_ORPHAN_TAGS = ("#EXTINF", "#EXT-X-BYTERANGE", "#EXT-X-STREAM-INF")

LinkFactory = Callable[[str, str], str | None]


class PlaylistError(Exception):
    """Плейлист непригоден: DRM, недопустимый ключ, превышение лимитов."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(slots=True)
class RewriteResult:
    text: str
    is_master: bool
    is_live: bool
    variants: int
    segments: int
    dropped: int


def parse_attributes(payload: str) -> dict[str, str]:
    """Разбор списка атрибутов тега. Кавычки снимаются, имена приводятся к верхнему регистру."""
    attrs: dict[str, str] = {}
    for match in _ATTR.finditer(payload):
        value = match.group(2)
        if len(value) >= 2 and value.startswith('"') and value.endswith('"'):
            value = value[1:-1]
        attrs[match.group(1).upper()] = value
    return attrs


def is_drm_key(attrs: dict[str, str]) -> bool:
    method = attrs.get("METHOD", "").upper()
    keyformat = attrs.get("KEYFORMAT", "").lower()
    if any(marker in keyformat for marker in DRM_KEYFORMATS):
        return True
    # SAMPLE-AES-CTR без опознанного KEYFORMAT — всё равно CENC, наш плеер его не откроет
    return method in DRM_METHODS


def _absolute(base_url: str, uri: str) -> str | None:
    """Абсолютный http(s)-адрес либо None, если ссылка нам не годится."""
    candidate = uri.strip()
    if not candidate or candidate.startswith("#"):
        return None
    absolute = urljoin(base_url, candidate)
    parts = urlsplit(absolute)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return None
    return absolute


def _drop_orphan_tag(out: list[str]) -> None:
    """Снимает описание строки, которую только что выбросили."""
    while out and out[-1].upper().startswith(_ORPHAN_TAGS):
        out.pop()


def rewrite_playlist(
    body: str,
    base_url: str,
    *,
    allowed_hosts: set[str],
    link_for: LinkFactory,
) -> RewriteResult:
    """Переписывает плейлист, полученный по base_url (адрес ПОСЛЕ всех редиректов).

    link_for(absolute_url, kind) отдаёт нашу ссылку либо None — тогда строка выбрасывается.
    Хост проверяется здесь же: до link_for доходят только разрешённые адреса.
    """
    if len(body.encode("utf-8", "ignore")) > MAX_BODY_BYTES:
        raise PlaylistError("playlist_too_large", "Плейлист источника слишком велик")

    lines = body.splitlines()
    if len(lines) > MAX_LINES:
        raise PlaylistError("playlist_too_long", "В плейлисте источника слишком много строк")

    hosts = {h.lower() for h in allowed_hosts}
    out: list[str] = []
    is_master = False
    has_endlist = False
    has_segments = False
    variants = 0
    segments = 0
    dropped = 0
    expect_variant = False

    for raw in lines:
        line = raw.strip()
        if not line:
            out.append("")
            continue

        if line.startswith("#"):
            upper = line.upper()
            if upper.startswith("#EXT-X-STREAM-INF"):
                is_master = True
                expect_variant = True
                out.append(line)
                continue
            if upper.startswith("#EXT-X-ENDLIST"):
                has_endlist = True
                out.append(line)
                continue
            if upper.startswith("#EXTINF"):
                has_segments = True

            tag, _, payload = line[1:].partition(":")
            kind = URI_TAGS.get(tag.upper())
            if kind is None:
                out.append(line)
                continue

            attrs = parse_attributes(payload)
            if kind == "key" and attrs.get("METHOD", "").upper() != "NONE" and is_drm_key(attrs):
                raise PlaylistError(
                    "drm_protected",
                    "Поток защищён DRM — воспроизведение через AnimeHub невозможно",
                )

            uri = attrs.get("URI")
            if not uri:
                out.append(line)
                continue

            absolute = _absolute(base_url, uri)
            replacement = None
            if absolute is not None and urlsplit(absolute).hostname.lower() in hosts:
                replacement = link_for(absolute, kind)

            if replacement is None:
                if kind == "key":
                    # без ключа сегменты не расшифровать: молча выбрасывать тег нельзя
                    raise PlaylistError(
                        "key_host_blocked", "Ключ шифрования лежит на неразрешённом хосте"
                    )
                dropped += 1
                continue

            out.append(_URI_ATTR.sub(lambda m: f'{m.group(1)}"{replacement}"', line, count=1))
            if kind == "playlist":
                variants += 1
            continue

        # строка без «#» — это URI: вариант после EXT-X-STREAM-INF либо сегмент
        kind = "playlist" if expect_variant else "segment"
        expect_variant = False

        absolute = _absolute(base_url, line)
        replacement = None
        if absolute is not None and urlsplit(absolute).hostname.lower() in hosts:
            replacement = link_for(absolute, kind)

        if replacement is None:
            dropped += 1
            _drop_orphan_tag(out)
            continue

        out.append(replacement)
        if kind == "playlist":
            variants += 1
        else:
            segments += 1
            has_segments = True

    return RewriteResult(
        text="\n".join(out) + "\n",
        is_master=is_master,
        # LIVE — медиаплейлист без #EXT-X-ENDLIST: его нельзя кешировать даже секунду
        is_live=bool(has_segments and not is_master and not has_endlist),
        variants=variants,
        segments=segments,
        dropped=dropped,
    )
