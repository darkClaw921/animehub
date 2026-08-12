"""Универсальный резолвер: работает только там, где прямая ссылка уже известна.

Если в qualities_json или в embed_url/page_url лежит .m3u8 либо .mp4 — играем.
Разбирать чужие плееры, обфусцированный js и балансеры мы не беремся: честное None
превращается в 409 no_playable_mirror, а интерфейс показывает «Недоступен»
вместо вечного спиннера.
"""

from __future__ import annotations

from urllib.parse import urlsplit

from app.models import EpisodeSource
from app.resolvers.base import (
    ResolvedStreamData,
    StreamResolver,
    base_of,
    is_safe_url,
    pick_quality,
    quality_label,
    quality_table,
    quality_value,
    site_headers,
    site_hosts,
    stream_kind_of,
)


class GenericResolver(StreamResolver):
    name = "generic"

    def can_handle(self, episode_source: EpisodeSource) -> bool:
        if quality_table(episode_source.qualities_json):
            return True
        return any(
            stream_kind_of(url) is not None and is_safe_url(url)
            for url in (episode_source.embed_url, episode_source.page_url)
            if url
        )

    async def resolve(
        self, episode_source: EpisodeSource, quality: str | None = None
    ) -> ResolvedStreamData | None:
        wanted = quality_value(quality) or quality_value(episode_source.quality_max)

        table = quality_table(episode_source.qualities_json)
        chosen = pick_quality(table, wanted)
        if chosen is not None:
            height, url = chosen
            label = quality_label(height)
        else:
            url = self._direct_url(episode_source)
            if url is None:
                return None
            label = quality_label(wanted) or episode_source.quality_max

        kind = stream_kind_of(url)
        if kind is None:
            return None

        hosts = site_hosts(episode_source)
        for candidate in (*table.values(), url):
            host = urlsplit(candidate).hostname
            if host:
                hosts.add(host.lower())

        return ResolvedStreamData(
            stream_url=url,
            stream_kind=kind,
            base_url=base_of(url),
            req_headers=site_headers(episode_source),
            quality=label,
            duration_sec=episode_source.duration_sec,
            extra_hosts=hosts,
            resolver=self.name,
        )

    @staticmethod
    def _direct_url(episode_source: EpisodeSource) -> str | None:
        for url in (episode_source.embed_url, episode_source.page_url):
            if url and stream_kind_of(url) is not None and is_safe_url(url):
                return url
        return None
