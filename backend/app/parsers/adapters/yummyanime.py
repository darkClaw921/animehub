"""Yummy Anime — сайт целиком отрисовывается в браузере, разбирать нечего.

Страница тайтла приходит пустой оболочкой, а данные подтягивает её же публичный
API. Поэтому здесь не селекторы, а два запроса: карточка тайтла и список серий.
Плееры сайта наш проигрыватель не открывает, так что серии приходят без потоков —
источник ценен списком серий и таймингами опенинга.
"""

from __future__ import annotations

import logging
import re
from collections.abc import AsyncIterator
from datetime import datetime, timezone
from typing import Any

from app.parsers.base import SourceAdapter
from app.parsers.types import (
    Capability,
    EpisodeRef,
    LinkVerdict,
    SourceRef,
    TitleCandidate,
)
from app.security.sanitize import clean_description, clean_title

log = logging.getLogger(__name__)

API_BASE = "https://api.yani.tv"
SITE_BASE = "https://yummy-anime.ru"

# ссылка вида yummy-anime.ru/catalog/item/<alias>
_ALIAS_RE = re.compile(r"/catalog/item/([A-Za-z0-9_-]+)")

KIND_MAP = {
    "tv": "tv",
    "ona": "ona",
    "ova": "ova",
    "movie": "movie",
    "special": "special",
    "music": "special",
}

STATUS_MAP = {
    "announcement": "announced",
    "ongoing": "ongoing",
    "released": "released",
}


class YummyAnimeAdapter(SourceAdapter):
    slug = "yummyanime"
    site_slug = "yummyanime"
    domains = ("yummy-anime.ru", "yummyani.me", "yummyanime.club")
    capabilities = frozenset(
        {
            Capability.TITLE,
            Capability.EPISODE_LIST,
            Capability.AIR_DATES,
        }
    )
    priority = 40

    @staticmethod
    def extract_key(url: str) -> str:
        match = _ALIAS_RE.search(url)
        return match.group(1) if match else ""

    async def _anime(self, key: str) -> dict[str, Any] | None:
        try:
            data = await self.client.get_json(f"{API_BASE}/anime/{key}")
        except Exception:  # noqa: BLE001
            log.info("Yummy Anime: тайтл %s не получен", key)
            return None
        response = (data or {}).get("response")
        return response if isinstance(response, dict) else None

    async def _videos(self, anime_id: int) -> list[dict[str, Any]]:
        try:
            data = await self.client.get_json(f"{API_BASE}/anime/{anime_id}/videos")
        except Exception:  # noqa: BLE001
            return []
        response = (data or {}).get("response")
        return response if isinstance(response, list) else []

    async def inspect_link(self, url: str) -> LinkVerdict:
        key = self.extract_key(url)
        verdict = LinkVerdict(
            url=url,
            normalized_url=url,
            site_slug=self.site_slug,
            site_name="Yummy Anime",
            support_level="profile",
            external_key=key,
            supported=bool(key),
        )
        if not key:
            verdict.note = "В ссылке не удалось определить тайтл"
            verdict.error_code = "unknown_url_kind"
            return verdict

        anime = await self._anime(key)
        if anime is None:
            verdict.supported = False
            verdict.error_code = "not_found"
            verdict.error_message = "Тайтл не найден в API источника"
            return verdict

        aired = ((anime.get("episodes") or {}).get("aired")) or 0
        verdict.url_kind = "title"
        verdict.note = f"Ссылка валидна · страница тайтла · в списке источника {aired} эпизодов"
        return verdict

    def _to_title(self, anime: dict[str, Any], url: str) -> TitleCandidate:
        episodes = anime.get("episodes") or {}
        remote = anime.get("remote_ids") or {}
        external = {
            name: str(remote[field])
            for name, field in (("shikimori", "shikimori_id"), ("myanimelist", "myanimelist_id"))
            if remote.get(field)
        }
        external["yummyanime"] = str(anime.get("anime_id") or "")

        return TitleCandidate(
            source=SourceRef(
                site_slug=self.site_slug, url=url, external_key=str(anime.get("anime_id") or "")
            ),
            title_ru=clean_title(anime.get("title")),
            title_romaji=clean_title(self._other_title(anime)),
            year=anime.get("year"),
            kind=KIND_MAP.get(str((anime.get("type") or {}).get("alias") or "").lower(), "tv"),
            status=STATUS_MAP.get(
                str((anime.get("anime_status") or {}).get("alias") or "").lower(), "released"
            ),
            episodes_total=int(episodes.get("count") or 0),
            episodes_aired=int(episodes.get("aired") or 0),
            duration_min=int(anime.get("duration") or 0) or None,
            poster_url=self._poster(anime),
            description=clean_description(anime.get("description")),
            genres=[g.get("title", "") for g in (anime.get("genres") or []) if g.get("title")],
            studios=[s.get("title", "") for s in (anime.get("studios") or []) if s.get("title")],
            rating_score=float((anime.get("rating") or {}).get("shikimori_rating") or 0) or None,
            age_rating=str((anime.get("min_age") or {}).get("title") or ""),
            external_ids=external,
        )

    @staticmethod
    def _other_title(anime: dict[str, Any]) -> str:
        for name in anime.get("other_titles") or []:
            if isinstance(name, str) and name.isascii():
                return name
        return ""

    @staticmethod
    def _poster(anime: dict[str, Any]) -> str:
        poster = anime.get("poster") or {}
        for key in ("fullsize", "huge", "big", "medium"):
            value = poster.get(key)
            if isinstance(value, str) and value:
                # API отдаёт адреса без схемы: //static.yani.tv/...
                return f"https:{value}" if value.startswith("//") else value
        return ""

    async def fetch_title(self, url: str) -> TitleCandidate | None:
        key = self.extract_key(url)
        if not key:
            return None
        anime = await self._anime(key)
        if anime is None:
            return None
        return self._to_title(anime, url)

    async def fetch_episodes(
        self, url: str, title: TitleCandidate | None
    ) -> AsyncIterator[EpisodeRef]:
        del title
        key = self.extract_key(url)
        if not key:
            return
        anime = await self._anime(key)
        if anime is None:
            return

        anime_id = anime.get("anime_id")
        if not isinstance(anime_id, int):
            return

        page_url = f"{SITE_BASE}/catalog/item/{key}"
        seen: set[tuple[int, str, int, int]] = set()
        for raw in await self._videos(anime_id):
            number = self._number(raw.get("number"))
            if number is None:
                continue

            episode = EpisodeRef(
                number=number,
                season=1,
                title="",
                duration_sec=int(raw.get("duration") or 0) or None,
                aired_at=self._aired(raw.get("date")),
                page_url=page_url,
                external_key=str(raw.get("video_id") or ""),
                opening=self._span((raw.get("skips") or {}).get("opening")),
                ending=self._span((raw.get("skips") or {}).get("ending")),
                audio_label=str((raw.get("data") or {}).get("dubbing") or ""),
                audio_kind="voiceover",
                confidence=0.9,
                # плеера этого сайта наш проигрыватель не открывает — серия без потока
                issues=["no_title", "no_stream"],
            )
            if episode.key in seen:
                continue
            seen.add(episode.key)
            yield episode

    @staticmethod
    def _number(raw: Any) -> int | None:
        match = re.search(r"\d{1,4}", str(raw or ""))
        return int(match.group(0)) if match else None

    @staticmethod
    def _aired(raw: Any) -> datetime | None:
        if not isinstance(raw, int) or raw <= 0:
            return None
        return datetime.fromtimestamp(raw, tz=timezone.utc)

    @staticmethod
    def _span(raw: Any) -> tuple[int, int] | None:
        """Пропуск заставки задан началом и длиной, а нам нужен отрезок."""
        if not isinstance(raw, dict):
            return None
        start, length = raw.get("time"), raw.get("length")
        if not isinstance(start, int) or not isinstance(length, int) or length <= 0:
            return None
        return start, start + length
