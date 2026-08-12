"""Резолвер AniLibria — единственный поставщик видео в первой версии.

Ходить никуда не нужно: адаптер импорта уже сложил прямые HLS-ссылки в
episode_sources.qualities_json вида {"480": url, "720": url, "1080": url}.
Наша задача — выбрать качество и собрать заголовки запроса.
"""

from __future__ import annotations

from urllib.parse import urlsplit

from app.models import EpisodeSource
from app.resolvers.base import (
    ResolvedStreamData,
    StreamResolver,
    base_of,
    pick_quality,
    quality_label,
    quality_table,
    quality_value,
    site_headers,
    site_hosts,
    stream_kind_of,
)

SITE_SLUGS = frozenset({"anilibria"})


class AniLibriaResolver(StreamResolver):
    name = "anilibria"

    def can_handle(self, episode_source: EpisodeSource) -> bool:
        site = episode_source.site
        if site is None or site.slug not in SITE_SLUGS:
            return False
        return bool(quality_table(episode_source.qualities_json))

    async def resolve(
        self, episode_source: EpisodeSource, quality: str | None = None
    ) -> ResolvedStreamData | None:
        table = quality_table(episode_source.qualities_json)
        wanted = quality_value(quality) or quality_value(episode_source.quality_max)
        chosen = pick_quality(table, wanted)
        if chosen is None:
            return None

        height, url = chosen
        kind = stream_kind_of(url) or episode_source.stream_kind or "hls"
        if kind not in ("hls", "mp4"):
            return None

        hosts = site_hosts(episode_source)
        for candidate in table.values():
            host = urlsplit(candidate).hostname
            if host:
                hosts.add(host.lower())

        return ResolvedStreamData(
            stream_url=url,
            stream_kind=kind,
            base_url=base_of(url),
            req_headers=site_headers(episode_source),
            quality=quality_label(height),
            duration_sec=episode_source.duration_sec,
            extra_hosts=hosts,
            resolver=self.name,
        )
