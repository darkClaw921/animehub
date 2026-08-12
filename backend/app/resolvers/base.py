"""Общий интерфейс резолверов потока.

Резолвер превращает строку зеркала (episode_sources) в прямую ссылку на видео.
Ни один резолвер не отдаёт ссылку клиенту — она уезжает в stream_contexts,
клиент получает только подписанный билет.
"""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from app.config import settings
from app.models import EpisodeSource
from app.net.ssrf import BlockedUrl, validate_url_shape

QUALITY_ORDER = (2160, 1440, 1080, 720, 576, 480, 360, 240, 144)
_QUALITY_DIGITS = re.compile(r"(\d{3,4})")


@dataclass(slots=True)
class ResolvedStreamData:
    """Результат резолва: всё, что нужно, чтобы завести контекст проксирования."""

    stream_url: str
    stream_kind: str  # hls | mp4
    base_url: str
    req_headers: dict[str, str] = field(default_factory=dict)
    quality: str = ""
    duration_sec: int | None = None
    extra_hosts: set[str] = field(default_factory=set)
    resolver: str = ""


class StreamResolver(ABC):
    name: str = ""
    # хосты встраиваемых плееров, которые резолвер разбирает. Импорт смотрит сюда,
    # чтобы пометить зеркало играбельным, когда прямой ссылки в разметке ещё нет
    embed_hosts: frozenset[str] = frozenset()

    @abstractmethod
    def can_handle(self, episode_source: EpisodeSource) -> bool:
        """Берётся ли этот резолвер за такое зеркало."""

    @abstractmethod
    async def resolve(
        self, episode_source: EpisodeSource, quality: str | None = None
    ) -> ResolvedStreamData | None:
        """Прямая ссылка либо None, если поток честно не достаётся."""


def quality_value(raw: str | int | None) -> int | None:
    """«1080p», «1080», 1080 → 1080. Всё непонятное → None."""
    if raw is None:
        return None
    if isinstance(raw, int):
        return raw if raw > 0 else None
    match = _QUALITY_DIGITS.search(str(raw))
    return int(match.group(1)) if match else None


def quality_label(value: int | None) -> str:
    return f"{value}p" if value else ""


def stream_kind_of(url: str) -> str | None:
    """Вид потока по расширению. Ничего, кроме hls и mp4, первая версия не играет."""
    path = urlsplit(url).path.lower()
    if path.endswith((".m3u8", ".m3u")):
        return "hls"
    if path.endswith((".mp4", ".m4v", ".mov", ".webm")):
        return "mp4"
    return None


def is_safe_url(url: str) -> bool:
    """Синтаксическая проверка без DNS: DNS всё равно повторится перед запросом."""
    try:
        validate_url_shape(url)
    except BlockedUrl:
        return False
    return True


def base_of(url: str) -> str:
    path = urlsplit(url).path
    cut = path.rfind("/")
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}{path[: cut + 1] if cut >= 0 else '/'}"


def quality_table(raw: object) -> dict[int, str]:
    """Приводит qualities_json к {высота: url}.

    Источники хранят это по-разному: AniLibria — словарём {"1080": url},
    профильные парсеры — списком объектов.
    """
    table: dict[int, str] = {}
    if isinstance(raw, dict):
        items = raw.items()
    elif isinstance(raw, list):
        items = []
        for entry in raw:
            if isinstance(entry, str):
                items.append((None, entry))
            elif isinstance(entry, dict):
                url = entry.get("url") or entry.get("src") or entry.get("file")
                items.append(
                    (entry.get("quality") or entry.get("height") or entry.get("label"), url)
                )
    else:
        return table

    for key, value in items:
        if not isinstance(value, str) or not value:
            continue
        height = quality_value(key) or quality_value(value)
        if height is None or not is_safe_url(value):
            continue
        table[height] = value
    return table


def pick_quality(table: dict[int, str], wanted: int | None) -> tuple[int, str] | None:
    """Точное совпадение, иначе ближайшее снизу, иначе самое высокое доступное."""
    if not table:
        return None
    available = sorted(table, reverse=True)
    if wanted is not None:
        if wanted in table:
            return wanted, table[wanted]
        lower = [h for h in available if h < wanted]
        if lower:
            return lower[0], table[lower[0]]
    best = available[0]
    return best, table[best]


def site_headers(episode_source: EpisodeSource) -> dict[str, str]:
    """Referer и Origin сайта-источника: без них многие CDN отвечают 403."""
    headers = {"User-Agent": settings.parser_user_agent}
    site = episode_source.site
    domain = site.domain if site is not None else ""
    reference = episode_source.page_url or (f"https://{domain}/" if domain else "")
    if reference:
        parts = urlsplit(reference)
        if parts.scheme in ("http", "https") and parts.netloc:
            headers["Referer"] = reference
            headers["Origin"] = f"{parts.scheme}://{parts.netloc}"
    return headers


def site_hosts(episode_source: EpisodeSource) -> set[str]:
    site = episode_source.site
    hosts = {d.lower() for d in (site.all_domains if site is not None else []) if d}
    for url in (episode_source.page_url, episode_source.embed_url):
        host = urlsplit(url or "").hostname
        if host:
            hosts.add(host.lower())
    return hosts
