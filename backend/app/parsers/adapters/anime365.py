"""Anime365 — сайт закрыт формой входа, но его API отвечает всем.

Страницы каталога переадресуют гостя на страницу входа, поэтому разбирать разметку
бесполезно. Публичное API того же сайта отдаёт и карточку, и полный список серий,
включая трейлеры — их мы в библиотеку не тянем. Видео сайт отдаёт только
авторизованным, так что серии приходят без потоков.
"""

from __future__ import annotations

import logging
import re
from collections.abc import AsyncIterator
from typing import Any

from app.parsers.base import SourceAdapter
from app.parsers.normalize import parse_air_date
from app.parsers.types import (
    Capability,
    EpisodeRef,
    LinkVerdict,
    SourceRef,
    TitleCandidate,
)
from app.security.sanitize import clean_description, clean_title

log = logging.getLogger(__name__)

# домен anime365.ru закрыт защитой, а зеркало отвечает и отдаёт то же самое API
API_BASE = "https://smotret-anime.online/api"

# ссылка вида /catalog/sousou-no-frieren-30414 либо /catalog/...-30414/1-seriya-306115
_ID_RE = re.compile(r"/catalog/[^/?#]*?-(\d{2,8})(?:/|$|[?#])")

KIND_MAP = {
    "tv": "tv",
    "ona": "ona",
    "ova": "ova",
    "movie": "movie",
    "special": "special",
    "music": "special",
}


class Anime365Adapter(SourceAdapter):
    slug = "anime365"
    site_slug = "anime365"
    domains = ("anime365.ru", "smotret-anime.online", "smotret-anime.org", "smotret-anime.com")
    capabilities = frozenset(
        {Capability.TITLE, Capability.EPISODE_LIST, Capability.EPISODE_TITLES, Capability.AIR_DATES}
    )
    priority = 40

    @staticmethod
    def extract_key(url: str) -> str:
        match = _ID_RE.search(url)
        return match.group(1) if match else ""

    async def _series(self, key: str) -> dict[str, Any] | None:
        try:
            data = await self.client.get_json(f"{API_BASE}/series/{key}")
        except Exception:  # noqa: BLE001
            log.info("Anime365: тайтл %s не получен", key)
            return None
        payload = (data or {}).get("data")
        return payload if isinstance(payload, dict) else None

    @staticmethod
    def _real_episodes(series: dict[str, Any]) -> list[dict[str, Any]]:
        """Серии тайтла без трейлеров и анонсов — в библиотеку идут только они."""
        return [
            e
            for e in (series.get("episodes") or [])
            if isinstance(e, dict) and str(e.get("episodeType") or "") != "preview"
        ]

    async def inspect_link(self, url: str) -> LinkVerdict:
        key = self.extract_key(url)
        verdict = LinkVerdict(
            url=url,
            normalized_url=url,
            site_slug=self.site_slug,
            site_name="Anime365",
            support_level="api",
            external_key=key,
            supported=bool(key),
        )
        if not key:
            verdict.note = "В ссылке не удалось определить тайтл"
            verdict.error_code = "unknown_url_kind"
            return verdict

        series = await self._series(key)
        if series is None:
            verdict.supported = False
            verdict.error_code = "not_found"
            verdict.error_message = "Тайтл не найден в API источника"
            return verdict

        count = len(self._real_episodes(series))
        verdict.url_kind = "title"
        verdict.note = f"Ссылка валидна · страница тайтла · в списке источника {count} эпизодов"
        return verdict

    def _to_title(self, series: dict[str, Any], url: str) -> TitleCandidate:
        titles = series.get("titles") or {}
        external = {
            name: str(series[field])
            for name, field in (("myanimelist", "myAnimeListId"), ("anilist", "anilistId"))
            if series.get(field)
        }
        external["anime365"] = str(series.get("id") or "")

        return TitleCandidate(
            source=SourceRef(
                site_slug=self.site_slug, url=url, external_key=str(series.get("id") or "")
            ),
            title_ru=clean_title(titles.get("ru")),
            title_romaji=clean_title(titles.get("romaji")),
            title_en=clean_title(titles.get("en")),
            title_native=clean_title(titles.get("ja")),
            year=series.get("year") if isinstance(series.get("year"), int) else None,
            kind=KIND_MAP.get(str(series.get("type") or "").lower(), "tv"),
            status="ongoing" if series.get("isAiring") else "released",
            episodes_total=int(series.get("numberOfEpisodes") or 0),
            episodes_aired=len(self._real_episodes(series)),
            poster_url=str(series.get("posterUrl") or ""),
            description=clean_description(self._description(series)),
            genres=[g.get("title", "") for g in (series.get("genres") or []) if g.get("title")],
            rating_score=float(series.get("myAnimeListScore") or 0) or None,
            external_ids=external,
        )

    @staticmethod
    def _description(series: dict[str, Any]) -> str:
        for item in series.get("descriptions") or []:
            if isinstance(item, dict) and item.get("value"):
                return str(item["value"])
        return ""

    async def fetch_title(self, url: str) -> TitleCandidate | None:
        key = self.extract_key(url)
        if not key:
            return None
        series = await self._series(key)
        if series is None:
            return None
        return self._to_title(series, url)

    async def fetch_episodes(
        self, url: str, title: TitleCandidate | None
    ) -> AsyncIterator[EpisodeRef]:
        del title
        key = self.extract_key(url)
        if not key:
            return
        series = await self._series(key)
        if series is None:
            return

        page_url = str(series.get("url") or url)
        seen: set[tuple[int, str, int, int]] = set()
        for raw in self._real_episodes(series):
            number = self._int(raw.get("episodeInt"))
            if number is None:
                continue
            name = clean_title(raw.get("episodeTitle"))

            episode = EpisodeRef(
                number=number,
                season=1,
                title=name,
                aired_at=parse_air_date(raw.get("firstUploadedDateTime")),
                page_url=page_url,
                external_key=str(raw.get("id") or ""),
                confidence=0.9,
                # видео сайт открывает только своим пользователям
                issues=["no_stream"] + ([] if name else ["no_title"]),
            )
            if episode.key in seen:
                continue
            seen.add(episode.key)
            yield episode

    @staticmethod
    def _int(raw: Any) -> int | None:
        match = re.search(r"\d{1,4}", str(raw or ""))
        return int(match.group(0)) if match else None
