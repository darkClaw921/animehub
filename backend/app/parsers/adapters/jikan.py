"""MyAnimeList через открытое зеркало Jikan.

Используется только карточка тайтла: эндпоинт со списком серий на практике
отвечает ошибкой шлюза, поэтому серии отсюда не берём.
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

API_BASE = "https://api.jikan.moe/v4"

_ID_RE = re.compile(r"/anime/(\d+)")

KIND_MAP = {
    "TV": "tv",
    "Movie": "movie",
    "OVA": "ova",
    "ONA": "ona",
    "Special": "special",
    "Music": "music",
}

STATUS_MAP = {
    "Finished Airing": "released",
    "Currently Airing": "ongoing",
    "Not yet aired": "announced",
}


class JikanAdapter(SourceAdapter):
    slug = "jikan"
    site_slug = "myanimelist"
    domains = ("myanimelist.net", "api.jikan.moe")
    capabilities = frozenset({Capability.TITLE, Capability.SEARCH})
    priority = 40

    @staticmethod
    def extract_key(url: str) -> str:
        match = _ID_RE.search(url)
        return match.group(1) if match else ""

    async def _get(self, path: str) -> Any | None:
        try:
            payload = await self.client.get_json(f"{API_BASE}{path}")
        except Exception:  # noqa: BLE001
            log.info("Jikan: запрос %s не выполнен", path)
            return None
        return payload.get("data") if isinstance(payload, dict) else None

    async def inspect_link(self, url: str) -> LinkVerdict:
        key = self.extract_key(url)
        verdict = LinkVerdict(
            url=url,
            normalized_url=url,
            site_slug=self.site_slug,
            site_name="MyAnimeList",
            support_level="api",
            external_key=key,
            supported=bool(key),
            url_kind="title" if key else "unknown",
        )
        if not key:
            verdict.error_code = "unknown_url_kind"
            verdict.note = "В ссылке не найден идентификатор тайтла"
            return verdict
        verdict.note = "Ссылка валидна · страница тайтла · источник даёт метаданные"
        return verdict

    def _to_title(self, data: dict[str, Any], url: str) -> TitleCandidate:
        titles = {t.get("type"): t.get("title") for t in (data.get("titles") or [])}
        aired = parse_air_date((data.get("aired") or {}).get("from"))

        return TitleCandidate(
            source=SourceRef(
                site_slug=self.site_slug, url=url, external_key=str(data.get("mal_id", ""))
            ),
            title_romaji=clean_title(titles.get("Default") or data.get("title")),
            title_en=clean_title(titles.get("English") or data.get("title_english")),
            title_native=clean_title(titles.get("Japanese") or data.get("title_japanese")),
            synonyms=[clean_title(s) for s in (data.get("title_synonyms") or []) if s][:12],
            year=data.get("year") or (aired.year if aired else None),
            kind=KIND_MAP.get(data.get("type") or "TV", "tv"),
            status=STATUS_MAP.get(data.get("status") or "", "released"),
            episodes_total=data.get("episodes") or 0,
            duration_min=self._duration_minutes(data.get("duration")),
            poster_url=((data.get("images") or {}).get("jpg") or {}).get("large_image_url") or "",
            description=clean_description(data.get("synopsis")),
            genres=[g.get("name", "") for g in (data.get("genres") or [])],
            studios=[s.get("name", "") for s in (data.get("studios") or [])],
            rating_score=data.get("score"),
            rating_votes=data.get("scored_by") or 0,
            external_ids={"mal": str(data.get("mal_id", ""))},
        )

    @staticmethod
    def _duration_minutes(raw: str | None) -> int | None:
        if not raw:
            return None
        match = re.search(r"(\d+)\s*min", raw)
        return int(match.group(1)) if match else None

    async def fetch_title(self, url: str) -> TitleCandidate | None:
        key = self.extract_key(url)
        if not key:
            return None
        data = await self._get(f"/anime/{key}")
        return self._to_title(data, url) if isinstance(data, dict) else None

    async def fetch_episodes(
        self, url: str, title: TitleCandidate | None
    ) -> AsyncIterator[EpisodeRef]:
        del url, title
        return
        yield  # pragma: no cover

    async def search(self, query: str, *, limit: int = 10) -> list[TitleCandidate]:
        data = await self._get(f"/anime?q={query}&limit={limit}")
        if not isinstance(data, list):
            return []
        return [
            self._to_title(item, f"https://myanimelist.net/anime/{item.get('mal_id')}")
            for item in data
        ]
