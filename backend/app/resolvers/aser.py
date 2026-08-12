"""Резолвер плеера aser.pro — его отдаёт AniMedia Online вместо прямой ссылки.

На странице тайтла лежит только адрес плеера (атрибут data-vlnk), потока в разметке
нет. Сам плеер — обычная страница, где Playerjs получает конфигурацию одним полем
file: там либо готовый мастер-плейлист, либо перечисление качеств вида
`[720p]https://…/720/index.m3u8,[360p]https://…/360/index.m3u8`.

Ходить в плеер приходится на каждый резолв, поэтому результат кладётся
в resolved_streams на полчаса — переключение качества и перевыпуск билета
после token_expired второй раз источник не дёргают.
"""

from __future__ import annotations

import logging
import re
from urllib.parse import urljoin, urlsplit

from app.models import EpisodeSource
from app.net.client import LIMIT_HTML, LIMIT_M3U8, SafeAsyncClient
from app.resolvers.base import (
    ResolvedStreamData,
    StreamResolver,
    base_of,
    is_safe_url,
    pick_quality,
    quality_label,
    quality_value,
    site_headers,
    site_hosts,
    stream_kind_of,
)

log = logging.getLogger(__name__)

PLAYER_HOSTS = frozenset({"aser.pro"})

# file:"…" в конфигурации Playerjs — единственное, что нам нужно со страницы плеера
_FILE_RE = re.compile(r"""["']?file["']?\s*:\s*["']([^"']{8,4000})["']""")
# [720p]url,[360p]url — штатный способ Playerjs перечислить качества
_LABELLED_RE = re.compile(r"\[(\d{3,4})[pр]?\]\s*([^,\s\[\]]+)")
_RESOLUTION_RE = re.compile(r"RESOLUTION=\d+x(\d+)", re.IGNORECASE)


def is_player_url(url: str | None) -> bool:
    """Ведёт ли адрес на плеер, который этот резолвер умеет разбирать."""
    if not url:
        return False
    host = (urlsplit(url).hostname or "").lower().removeprefix("www.")
    return host in PLAYER_HOSTS


class AserResolver(StreamResolver):
    name = "aser"
    embed_hosts = PLAYER_HOSTS

    def can_handle(self, episode_source: EpisodeSource) -> bool:
        return is_player_url(episode_source.embed_url)

    async def resolve(
        self, episode_source: EpisodeSource, quality: str | None = None
    ) -> ResolvedStreamData | None:
        embed = episode_source.embed_url
        if not is_player_url(embed) or not is_safe_url(embed):
            return None

        headers = site_headers(episode_source)
        wanted = quality_value(quality) or quality_value(episode_source.quality_max)

        async with SafeAsyncClient() as client:
            page = await client.fetch(embed, headers=headers, max_bytes=LIMIT_HTML)
            if page.status_code >= 400:
                log.info("плеер %s ответил %s", embed, page.status_code)
                return None

            raw = self._player_file(page.content.decode("utf-8", errors="replace"))
            if not raw:
                return None

            table = self._quality_table(raw, page.url)
            chosen = pick_quality(table, wanted)
            if chosen is None:
                return None
            height, url = chosen

            kind = stream_kind_of(url)
            if kind is None:
                return None

            # у мастер-плейлиста качество известно только изнутри: высоту берём оттуда,
            # а сам мастер отдаём как есть — уровнями дальше управляет hls.js
            label = quality_label(height)
            if kind == "hls" and not label:
                label = quality_label(await self._master_height(client, url, headers))

        hosts = site_hosts(episode_source)
        for candidate in (*table.values(), url, embed):
            host = urlsplit(candidate).hostname
            if host:
                hosts.add(host.lower())

        return ResolvedStreamData(
            stream_url=url,
            stream_kind=kind,
            base_url=base_of(url),
            req_headers=headers,
            quality=label,
            duration_sec=episode_source.duration_sec,
            extra_hosts=hosts,
            resolver=self.name,
        )

    # --- разбор страницы плеера ---

    @staticmethod
    def _player_file(html: str) -> str:
        match = _FILE_RE.search(html)
        return match.group(1).strip() if match else ""

    @staticmethod
    def _quality_table(raw: str, base: str) -> dict[int, str]:
        """Строка конфигурации плеера → {высота: адрес}.

        Высота 0 означает «в адресе мастер-плейлист, качества внутри него».
        """
        table: dict[int, str] = {}

        for height, url in _LABELLED_RE.findall(raw):
            absolute = urljoin(base, url.strip())
            if is_safe_url(absolute) and stream_kind_of(absolute):
                table[int(height)] = absolute
        if table:
            return table

        single = urljoin(base, raw.split(",")[0].strip())
        if is_safe_url(single) and stream_kind_of(single):
            table[0] = single
        return table

    @staticmethod
    async def _master_height(client: SafeAsyncClient, url: str, headers: dict[str, str]) -> int | None:
        """Максимальная высота из мастер-плейлиста — только ради подписи качества в UI."""
        try:
            result = await client.fetch(url, headers=headers, max_bytes=LIMIT_M3U8)
        except Exception:  # noqa: BLE001
            return None
        if result.status_code >= 400:
            return None
        heights = [
            int(value)
            for value in _RESOLUTION_RE.findall(result.content.decode("utf-8", errors="replace"))
        ]
        return max(heights) if heights else None
