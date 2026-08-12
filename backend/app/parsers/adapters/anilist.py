"""AniList — основной источник метаданных.

Выбран основным, потому что отвечает стабильно и без антибот-защиты, а также умеет
искать по названию и отдавать дату следующей серии для расписания.
Списка серий с названиями у него нет — его дают другие источники.
"""

from __future__ import annotations

import logging
import re
from collections.abc import AsyncIterator
from datetime import datetime, timezone
from typing import Any

from app.parsers.base import SourceAdapter
from app.parsers.types import (
    AiringUpdate,
    Capability,
    EpisodeRef,
    LinkVerdict,
    SourceRef,
    TitleCandidate,
)
from app.security.sanitize import clean_description, clean_title

log = logging.getLogger(__name__)

GRAPHQL_URL = "https://graphql.anilist.co"

_ID_RE = re.compile(r"/anime/(\d+)")

MEDIA_FIELDS = """
id idMal
title { romaji english native }
synonyms format status episodes duration seasonYear season
averageScore popularity favourites genres
description(asHtml: false)
coverImage { large extraLarge }
bannerImage
startDate { year month day }
endDate { year month day }
studios(isMain: true) { nodes { name } }
nextAiringEpisode { episode airingAt }
"""

QUERY_BY_ID = f"query($id: Int) {{ Media(id: $id, type: ANIME) {{ {MEDIA_FIELDS} }} }}"
QUERY_BY_MAL = f"query($idMal: Int) {{ Media(idMal: $idMal, type: ANIME) {{ {MEDIA_FIELDS} }} }}"
QUERY_SEARCH = f"""
query($search: String, $perPage: Int) {{
  Page(perPage: $perPage) {{ media(search: $search, type: ANIME) {{ {MEDIA_FIELDS} }} }}
}}
"""

# Расписанию нужна только дата, поэтому здесь свой короткий набор полей: за один
# запрос спрашиваем сразу о полусотне тайтлов, и тянуть на каждый описание с
# постером — значит без нужды получить ответ в сотни килобайт.
AIRING_FIELDS = "id idMal status episodes nextAiringEpisode { episode airingAt }"

QUERY_AIRING_BY_ID = f"""
query($ids: [Int], $perPage: Int) {{
  Page(perPage: $perPage) {{ media(id_in: $ids, type: ANIME) {{ {AIRING_FIELDS} }} }}
}}
"""
QUERY_AIRING_BY_MAL = f"""
query($ids: [Int], $perPage: Int) {{
  Page(perPage: $perPage) {{ media(idMal_in: $ids, type: ANIME) {{ {AIRING_FIELDS} }} }}
}}
"""

# у AniList на страницу не больше 50 записей
AIRING_BATCH = 50

FORMAT_MAP = {
    "TV": "tv",
    "TV_SHORT": "tv",
    "MOVIE": "movie",
    "SPECIAL": "special",
    "OVA": "ova",
    "ONA": "ona",
    "MUSIC": "music",
}

STATUS_MAP = {
    "FINISHED": "released",
    "RELEASING": "ongoing",
    "NOT_YET_RELEASED": "announced",
    "CANCELLED": "released",
    "HIATUS": "paused",
}


class AniListAdapter(SourceAdapter):
    slug = "anilist"
    site_slug = "anilist"
    domains = ("anilist.co", "graphql.anilist.co")
    capabilities = frozenset(
        {Capability.TITLE, Capability.AIR_DATES, Capability.SEARCH, Capability.SCHEDULE}
    )
    priority = 20

    async def _query(self, query: str, variables: dict[str, Any]) -> dict[str, Any] | None:
        try:
            data = await self.client.post_json(
                GRAPHQL_URL, {"query": query, "variables": variables}
            )
        except Exception:  # noqa: BLE001
            log.info("AniList: запрос не выполнен (%s)", variables)
            return None
        return data.get("data") if isinstance(data, dict) else None

    @staticmethod
    def extract_key(url: str) -> str:
        match = _ID_RE.search(url)
        return match.group(1) if match else ""

    async def inspect_link(self, url: str) -> LinkVerdict:
        key = self.extract_key(url)
        verdict = LinkVerdict(
            url=url,
            normalized_url=url,
            site_slug=self.site_slug,
            site_name="AniList",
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

    def _to_title(self, media: dict[str, Any], url: str) -> TitleCandidate:
        title = media.get("title") or {}
        start = media.get("startDate") or {}
        studios = [n.get("name", "") for n in ((media.get("studios") or {}).get("nodes") or [])]
        next_ep = media.get("nextAiringEpisode") or {}
        score = media.get("averageScore")

        external: dict[str, str] = {"anilist": str(media.get("id", ""))}
        if media.get("idMal"):
            external["mal"] = str(media["idMal"])

        airing_at = (
            datetime.fromtimestamp(next_ep["airingAt"], tz=timezone.utc)
            if next_ep.get("airingAt")
            else None
        )

        return TitleCandidate(
            source=SourceRef(
                site_slug=self.site_slug, url=url, external_key=str(media.get("id", ""))
            ),
            title_romaji=clean_title(title.get("romaji")),
            title_en=clean_title(title.get("english")),
            title_native=clean_title(title.get("native")),
            synonyms=[clean_title(s) for s in (media.get("synonyms") or []) if s][:12],
            year=media.get("seasonYear") or start.get("year"),
            season_code=(media.get("season") or "").lower(),
            kind=FORMAT_MAP.get(media.get("format") or "TV", "tv"),
            status=STATUS_MAP.get(media.get("status") or "FINISHED", "released"),
            episodes_total=media.get("episodes") or 0,
            episodes_aired=(next_ep.get("episode", 1) - 1) if next_ep else (media.get("episodes") or 0),
            duration_min=media.get("duration"),
            poster_url=((media.get("coverImage") or {}).get("extraLarge") or ""),
            description=clean_description(re.sub(r"<[^>]+>", " ", media.get("description") or "")),
            genres=media.get("genres") or [],
            studios=[s for s in studios if s],
            # AniList хранит оценку в процентах, у нас десятибалльная шкала
            rating_score=round(score / 10, 2) if score else None,
            rating_votes=media.get("popularity") or 0,
            external_ids=external,
            next_episode_no=next_ep.get("episode"),
            next_episode_at=airing_at,
            airing_day_of_week=airing_at.weekday() if airing_at else None,
        )

    async def fetch_title(self, url: str) -> TitleCandidate | None:
        key = self.extract_key(url)
        if not key:
            return None
        data = await self._query(QUERY_BY_ID, {"id": int(key)})
        media = (data or {}).get("Media")
        return self._to_title(media, url) if media else None

    async def fetch_by_mal_id(self, mal_id: int | str) -> TitleCandidate | None:
        """Мост из MyAnimeList: по идентификатору MAL достаём карточку AniList."""
        data = await self._query(QUERY_BY_MAL, {"idMal": int(mal_id)})
        media = (data or {}).get("Media")
        if not media:
            return None
        return self._to_title(media, f"https://anilist.co/anime/{media.get('id')}")

    async def fetch_by_id(self, anilist_id: int | str) -> TitleCandidate | None:
        data = await self._query(QUERY_BY_ID, {"id": int(anilist_id)})
        media = (data or {}).get("Media")
        if not media:
            return None
        return self._to_title(media, f"https://anilist.co/anime/{media.get('id')}")

    async def fetch_airing(
        self, ids: list[str] | list[int], *, by_mal: bool = False
    ) -> list[AiringUpdate] | None:
        """Даты следующих серий сразу для пачки тайтлов.

        None означает «каталог не ответил» и отличается от пустого списка, за которым
        стоит настоящий ответ: раз тайтла в выдаче нет, дату по нему обновлять нечем.
        Смешивать их нельзя — иначе сбой сети снял бы у всех даты как устаревшие.
        """
        numeric = [int(value) for value in ids if str(value).isdigit()]
        if not numeric:
            return []

        query = QUERY_AIRING_BY_MAL if by_mal else QUERY_AIRING_BY_ID
        updates: list[AiringUpdate] = []
        for start in range(0, len(numeric), AIRING_BATCH):
            chunk = numeric[start : start + AIRING_BATCH]
            data = await self._query(query, {"ids": chunk, "perPage": AIRING_BATCH})
            if data is None:
                return None
            for media in ((data.get("Page") or {}).get("media") or []):
                updates.append(self._to_airing(media))
        return updates

    @staticmethod
    def _to_airing(media: dict[str, Any]) -> AiringUpdate:
        next_ep = media.get("nextAiringEpisode") or {}
        airing_at = (
            datetime.fromtimestamp(next_ep["airingAt"], tz=timezone.utc)
            if next_ep.get("airingAt")
            else None
        )
        return AiringUpdate(
            anilist_id=str(media.get("id") or ""),
            mal_id=str(media.get("idMal") or ""),
            status=STATUS_MAP.get(media.get("status") or "", ""),
            episodes_total=media.get("episodes") or 0,
            next_episode_no=next_ep.get("episode"),
            next_episode_at=airing_at,
        )

    async def fetch_episodes(
        self, url: str, title: TitleCandidate | None
    ) -> AsyncIterator[EpisodeRef]:
        """Списка серий у источника нет — метаданные приходят из fetch_title."""
        del url, title
        return
        yield  # pragma: no cover - делает функцию генератором

    async def search(self, query: str, *, limit: int = 10) -> list[TitleCandidate]:
        data = await self._query(QUERY_SEARCH, {"search": query, "perPage": limit})
        media_list = ((data or {}).get("Page") or {}).get("media") or []
        return [
            self._to_title(media, f"https://anilist.co/anime/{media.get('id')}")
            for media in media_list
        ]
