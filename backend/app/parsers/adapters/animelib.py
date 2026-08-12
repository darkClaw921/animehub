"""AnimeLib — страница тайтла собирается в браузере, данные лежат в публичном API.

Разбирать оболочку бессмысленно: в разметке нет ни названия, ни серий. Зато API
отдаёт и карточку, и полный список серий с номерами сезонов. Видео сайт раздаёт
собственным плеером, который наш проигрыватель не открывает, поэтому серии
приходят без потоков.
"""

from __future__ import annotations

import logging
import re
from collections.abc import AsyncIterator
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

API_BASE = "https://api.cdnlibs.org/api"
SITE_BASE = "https://animelib.org"

# ссылка вида animelib.org/ru/anime/16133--jujutsu-kaisen-anime
_SLUG_RE = re.compile(r"/anime/(\d+--[A-Za-z0-9_-]+|[A-Za-z0-9_-]+)")

KIND_MAP = {
    "тв сериал": "tv",
    "тв": "tv",
    "ona": "ona",
    "ova": "ova",
    "фильм": "movie",
    "спешл": "special",
    "короткометражка": "special",
}

STATUS_MAP = {"анонс": "announced", "онгоинг": "ongoing", "выходит": "ongoing", "завершён": "released"}


class AnimeLibAdapter(SourceAdapter):
    slug = "animelib"
    site_slug = "animelib"
    domains = ("animelib.org", "anilib.me", "anilib.top")
    capabilities = frozenset({Capability.TITLE, Capability.EPISODE_LIST})
    priority = 40

    @staticmethod
    def extract_key(url: str) -> str:
        match = _SLUG_RE.search(url)
        return match.group(1) if match else ""

    async def _anime(self, key: str) -> dict[str, Any] | None:
        params = "&".join(f"fields[]={f}" for f in ("summary", "genres", "otherNames", "episodes_count"))
        try:
            data = await self.client.get_json(f"{API_BASE}/anime/{key}?{params}")
        except Exception:  # noqa: BLE001
            log.info("AnimeLib: тайтл %s не получен", key)
            return None
        payload = (data or {}).get("data")
        return payload if isinstance(payload, dict) else None

    async def _episodes(self, anime_id: int) -> list[dict[str, Any]]:
        try:
            data = await self.client.get_json(f"{API_BASE}/episodes?anime_id={anime_id}")
        except Exception:  # noqa: BLE001
            return []
        payload = (data or {}).get("data")
        return payload if isinstance(payload, list) else []

    async def inspect_link(self, url: str) -> LinkVerdict:
        key = self.extract_key(url)
        verdict = LinkVerdict(
            url=url,
            normalized_url=url,
            site_slug=self.site_slug,
            site_name="AnimeLib",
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

        anime_id = anime.get("id")
        count = len(await self._episodes(anime_id)) if isinstance(anime_id, int) else 0
        verdict.url_kind = "title"
        verdict.note = f"Ссылка валидна · страница тайтла · в списке источника {count} эпизодов"
        return verdict

    def _to_title(self, anime: dict[str, Any], url: str) -> TitleCandidate:
        label = str((anime.get("type") or {}).get("label") or "").lower()
        status = str((anime.get("status") or {}).get("label") or "").lower()
        names = anime.get("otherNames") or []

        return TitleCandidate(
            source=SourceRef(
                site_slug=self.site_slug, url=url, external_key=str(anime.get("id") or "")
            ),
            title_ru=clean_title(anime.get("rus_name") or anime.get("name")),
            title_romaji=clean_title(anime.get("name")),
            title_en=clean_title(anime.get("eng_name")),
            synonyms=[clean_title(n) for n in names if isinstance(n, str)][:5],
            year=self._year(anime.get("releaseDateString") or anime.get("releaseDate")),
            kind=KIND_MAP.get(label, "tv"),
            status=STATUS_MAP.get(status, "released"),
            poster_url=self._poster(anime),
            description=clean_description(self._summary(anime.get("summary"))),
            genres=[g.get("name", "") for g in (anime.get("genres") or []) if g.get("name")],
            rating_score=float(anime.get("shiki_rate") or 0) or None,
            age_rating=str((anime.get("ageRestriction") or {}).get("label") or ""),
            external_ids={
                k: str(v)
                for k, v in (("animelib", anime.get("id")), ("anilist", anime.get("anilist_id")))
                if v
            },
        )

    @classmethod
    def _summary(cls, raw: Any) -> str:
        """Описание приходит деревом узлов редактора, а не строкой.

        Плоский текст собирается обходом: узлы бывают вложенными, а абзацы разделены
        не переводом строки, а самой структурой дерева.
        """
        if isinstance(raw, str):
            return raw
        if isinstance(raw, list):
            return "\n".join(filter(None, (cls._summary(item) for item in raw)))
        if isinstance(raw, dict):
            if isinstance(raw.get("text"), str):
                return raw["text"]
            inner = cls._summary(raw.get("content"))
            return f"\n{inner}" if raw.get("type") == "paragraph" else inner
        return ""

    @staticmethod
    def _year(raw: Any) -> int | None:
        match = re.search(r"(19|20)\d{2}", str(raw or ""))
        return int(match.group(0)) if match else None

    @staticmethod
    def _poster(anime: dict[str, Any]) -> str:
        cover = anime.get("cover") or {}
        for key in ("default", "md", "thumbnail"):
            value = cover.get(key)
            if isinstance(value, str) and value.startswith("http"):
                return value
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
        anime_id = anime.get("id")
        if not isinstance(anime_id, int):
            return

        page_url = f"{SITE_BASE}/ru/anime/{anime.get('slug_url') or key}"
        seen: set[tuple[int, str, int, int]] = set()
        for raw in await self._episodes(anime_id):
            number = self._int(raw.get("number"))
            if number is None:
                continue
            name = clean_title(raw.get("name"))

            episode = EpisodeRef(
                number=number,
                season=self._int(raw.get("season")) or 1,
                title=name,
                page_url=page_url,
                external_key=str(raw.get("id") or ""),
                confidence=0.9,
                # собственный плеер сайта наш проигрыватель не открывает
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
