"""Shikimori — русские названия и жанры.

Источник живёт за антибот-защитой, поэтому работает по принципу «получилось — хорошо»:
при блокировке ссылка помечается ошибкой «сайт закрыл доступ», а импорт продолжается
по другим источникам. Списка серий с названиями API не отдаёт.
"""

from __future__ import annotations

import logging
import re
from collections.abc import AsyncIterator
from typing import Any

from app.net.client import detect_block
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

API_BASE = "https://shikimori.one/api"

# в ссылках встречается и /animes/54012-title, и /animes/z54012-title
_ID_RE = re.compile(r"/animes?/(?:[a-z])?(\d+)")

KIND_MAP = {
    "tv": "tv",
    "movie": "movie",
    "ova": "ova",
    "ona": "ona",
    "special": "special",
    "music": "music",
    "tv_special": "special",
}

STATUS_MAP = {"released": "released", "ongoing": "ongoing", "anons": "announced"}


class ShikimoriAdapter(SourceAdapter):
    slug = "shikimori"
    site_slug = "shikimori"
    domains = ("shikimori.one", "shikimori.me", "shikimori.org")
    capabilities = frozenset({Capability.TITLE, Capability.AIR_DATES, Capability.SEARCH})
    priority = 30

    @staticmethod
    def extract_key(url: str) -> str:
        match = _ID_RE.search(url)
        return match.group(1) if match else ""

    async def _get(self, path: str) -> Any | None:
        try:
            result = await self.client.fetch(
                f"{API_BASE}{path}",
                headers={"Accept": "application/json"},
                max_bytes=1024 * 1024,
            )
        except Exception:  # noqa: BLE001
            return None

        blocked = detect_block(result.status_code, result.headers, result.content)
        if blocked:
            log.info("Shikimori закрыл доступ (%s)", blocked)
            return None
        if result.status_code >= 400:
            return None

        import json

        try:
            return json.loads(result.content)
        except json.JSONDecodeError:
            return None

    async def inspect_link(self, url: str) -> LinkVerdict:
        key = self.extract_key(url)
        verdict = LinkVerdict(
            url=url,
            normalized_url=url,
            site_slug=self.site_slug,
            site_name="Shikimori",
            support_level="api",
            external_key=key,
            supported=bool(key),
            url_kind="title" if key else "unknown",
        )
        if not key:
            verdict.error_code = "unknown_url_kind"
            verdict.note = "В ссылке не найден идентификатор тайтла"
            return verdict

        data = await self._get(f"/animes/{key}")
        if data is None:
            verdict.supported = False
            verdict.error_code = "http_403"
            verdict.error_message = "Дополнительный источник недоступен — сайт закрыл доступ."
            return verdict

        verdict.note = "Ссылка валидна · страница тайтла · источник даёт метаданные"
        return verdict

    def _to_title(self, data: dict[str, Any], url: str) -> TitleCandidate:
        external: dict[str, str] = {"shikimori": str(data.get("id", ""))}
        if data.get("myanimelist_id"):
            external["mal"] = str(data["myanimelist_id"])

        genres = [g.get("russian") or g.get("name", "") for g in (data.get("genres") or [])]
        studios = [s.get("name", "") for s in (data.get("studios") or [])]
        aired = parse_air_date(data.get("aired_on"))

        return TitleCandidate(
            source=SourceRef(
                site_slug=self.site_slug, url=url, external_key=str(data.get("id", ""))
            ),
            title_ru=clean_title(data.get("russian")),
            title_romaji=clean_title(data.get("name")),
            title_native=clean_title(data.get("japanese")),
            synonyms=[clean_title(s) for s in (data.get("synonyms") or []) if s][:12],
            year=aired.year if aired else None,
            kind=KIND_MAP.get(data.get("kind") or "tv", "tv"),
            status=STATUS_MAP.get(data.get("status") or "released", "released"),
            episodes_total=data.get("episodes") or 0,
            episodes_aired=data.get("episodes_aired") or 0,
            duration_min=data.get("duration"),
            poster_url=self._poster(data),
            description=clean_description(
                re.sub(r"\[[^\]]+\]", "", data.get("description") or "")
            ),
            genres=[g for g in genres if g],
            studios=[s for s in studios if s],
            rating_score=float(data["score"]) if data.get("score") else None,
            age_rating=(data.get("rating") or "").upper(),
            external_ids=external,
            next_episode_at=parse_air_date(data.get("next_episode_at")),
        )

    @staticmethod
    def _poster(data: dict[str, Any]) -> str:
        image = data.get("image") or {}
        src = image.get("original") or image.get("preview") or ""
        if src.startswith("/"):
            return f"https://shikimori.one{src}"
        return src

    async def fetch_title(self, url: str) -> TitleCandidate | None:
        key = self.extract_key(url)
        if not key:
            return None
        data = await self._get(f"/animes/{key}")
        return self._to_title(data, url) if isinstance(data, dict) else None

    async def fetch_external_links(self, key: str) -> list[str]:
        """Соседние источники того же тайтла — из них предлагаются ссылки для импорта."""
        data = await self._get(f"/animes/{key}/external_links")
        if not isinstance(data, list):
            return []
        return [item.get("url", "") for item in data if item.get("url")]

    async def fetch_episodes(
        self, url: str, title: TitleCandidate | None
    ) -> AsyncIterator[EpisodeRef]:
        """У источника нет списка серий: он даёт только метаданные."""
        del url, title
        return
        yield  # pragma: no cover

    async def search(self, query: str, *, limit: int = 10) -> list[TitleCandidate]:
        data = await self._get(f"/animes?search={query}&limit={limit}")
        if not isinstance(data, list):
            return []
        results = []
        for item in data:
            full = await self._get(f"/animes/{item.get('id')}")
            if isinstance(full, dict):
                results.append(
                    self._to_title(full, f"https://shikimori.one/animes/{item.get('id')}")
                )
        return results
