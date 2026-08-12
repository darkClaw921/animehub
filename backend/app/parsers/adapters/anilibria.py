"""AniLibria — единственный источник, отдающий в первой версии готовые видеопотоки.

API v1 (anilibria.top) возвращает для каждой серии прямые HLS-ссылки трёх качеств
и тайминги опенинга — из последних берётся кнопка «Пропустить опенинг» в плеере.
"""

from __future__ import annotations

import logging
import re
from collections.abc import AsyncIterator
from datetime import timezone
from typing import Any

from app.net.client import LIMIT_JSON
from app.parsers.base import SourceAdapter
from app.parsers.normalize import parse_air_date, parse_duration
from app.parsers.types import (
    Capability,
    EpisodeRef,
    LinkVerdict,
    SourceRef,
    StreamRef,
    TitleCandidate,
    TrackRef,
)
from app.security.sanitize import clean_description, clean_title

log = logging.getLogger(__name__)

API_BASE = "https://anilibria.top/api/v1"

# /anime/releases/{alias|id} — ссылка вида anilibria.top/anime/releases/release/<alias>
_ALIAS_RE = re.compile(r"/anime/releases/(?:release/)?([A-Za-z0-9_-]+)")

KIND_MAP = {
    "TV": "tv",
    "ONA": "ona",
    "OVA": "ova",
    "MOVIE": "movie",
    "SPECIAL": "special",
    "WEB": "ona",
}


class AniLibriaAdapter(SourceAdapter):
    slug = "anilibria"
    site_slug = "anilibria"
    domains = ("anilibria.top", "anilibria.tv", "aniliberty.top")
    capabilities = frozenset(
        {
            Capability.TITLE,
            Capability.EPISODE_LIST,
            Capability.EPISODE_TITLES,
            Capability.AIR_DATES,
            Capability.STREAMS,
            Capability.SEARCH,
            Capability.SCHEDULE,
        }
    )
    priority = 10

    @staticmethod
    def extract_key(url: str) -> str:
        match = _ALIAS_RE.search(url)
        return match.group(1) if match else ""

    async def _release(self, key: str) -> dict[str, Any] | None:
        try:
            return await self.client.get_json(f"{API_BASE}/anime/releases/{key}")
        except Exception:  # noqa: BLE001
            log.info("AniLibria: релиз %s не получен", key)
            return None

    async def inspect_link(self, url: str) -> LinkVerdict:
        key = self.extract_key(url)
        verdict = LinkVerdict(
            url=url,
            normalized_url=url,
            site_slug=self.site_slug,
            site_name="AniLibria",
            support_level="api",
            external_key=key,
            supported=bool(key),
        )
        if not key:
            verdict.note = "Не удалось определить релиз в ссылке"
            verdict.error_code = "unknown_url_kind"
            return verdict

        release = await self._release(key)
        if release is None:
            verdict.supported = False
            verdict.error_code = "not_found"
            verdict.error_message = "Релиз не найден в API источника"
            return verdict

        episodes = release.get("episodes") or []
        verdict.url_kind = "title"
        verdict.note = (
            f"Ссылка валидна · страница тайтла · в списке источника {len(episodes)} эпизодов"
        )
        return verdict

    def _to_title(self, release: dict[str, Any], url: str) -> TitleCandidate:
        name = release.get("name") or {}
        kind_raw = ((release.get("type") or {}).get("value") or "TV").upper()
        genres = [g.get("name", "") for g in (release.get("genres") or []) if g.get("name")]

        status = "released"
        if release.get("is_ongoing"):
            status = "ongoing"
        elif release.get("is_in_production"):
            status = "announced"

        return TitleCandidate(
            source=SourceRef(
                site_slug=self.site_slug, url=url, external_key=str(release.get("id", ""))
            ),
            title_ru=clean_title(name.get("main")),
            title_romaji=clean_title(name.get("english")),
            title_en=clean_title(name.get("english")),
            synonyms=[s for s in [clean_title(name.get("alternative"))] if s],
            year=release.get("year"),
            season_code=((release.get("season") or {}).get("value") or ""),
            kind=KIND_MAP.get(kind_raw, "tv"),
            status=status,
            episodes_total=release.get("episodes_total") or 0,
            episodes_aired=len(release.get("episodes") or []),
            duration_min=(
                int(release["average_duration_of_episode"] or 0)
                if release.get("average_duration_of_episode")
                else None
            ),
            poster_url=self._poster(release),
            description=clean_description(release.get("description")),
            genres=genres,
            age_rating=((release.get("age_rating") or {}).get("label") or ""),
            external_ids={"anilibria": str(release.get("id", ""))},
        )

    @staticmethod
    def _poster(release: dict[str, Any]) -> str:
        poster = release.get("poster") or {}
        for key in ("optimized", "src"):
            value = poster.get(key)
            if isinstance(value, dict):
                value = value.get("src")
            if isinstance(value, str) and value:
                return value if value.startswith("http") else f"https://anilibria.top{value}"
        return ""

    async def fetch_title(self, url: str) -> TitleCandidate | None:
        key = self.extract_key(url)
        if not key:
            return None
        release = await self._release(key)
        if release is None:
            return None
        return self._to_title(release, url)

    async def fetch_episodes(
        self, url: str, title: TitleCandidate | None
    ) -> AsyncIterator[EpisodeRef]:
        del title
        key = self.extract_key(url)
        if not key:
            return
        release = await self._release(key)
        if release is None:
            return

        release_id = release.get("id")
        for raw in release.get("episodes") or []:
            ordinal = raw.get("ordinal")
            if ordinal is None:
                continue
            number = int(ordinal)
            sub_number = int(round((float(ordinal) - number) * 10)) if float(ordinal) % 1 else 0

            streams = [
                StreamRef(url=raw[field], quality=quality, kind="hls")
                for field, quality in (
                    ("hls_1080", "1080p"),
                    ("hls_720", "720p"),
                    ("hls_480", "480p"),
                )
                if raw.get(field)
            ]

            opening = raw.get("opening") or {}
            ending = raw.get("ending") or {}

            yield EpisodeRef(
                number=number,
                sub_number=sub_number,
                season=1,
                title=clean_title(raw.get("name") or raw.get("name_english")),
                title_ru=clean_title(raw.get("name")),
                title_en=clean_title(raw.get("name_english")),
                duration_sec=parse_duration(raw.get("duration")),
                aired_at=parse_air_date(raw.get("updated_at")),
                page_url=f"https://anilibria.top/anime/releases/release/{release.get('alias', key)}",
                external_key=str(raw.get("id") or f"{release_id}-{ordinal}"),
                thumbnail=self._episode_preview(raw),
                opening=(
                    (int(opening["start"]), int(opening["stop"]))
                    if opening.get("start") is not None and opening.get("stop") is not None
                    else None
                ),
                ending=(
                    (int(ending["start"]), int(ending["stop"]))
                    if ending.get("start") is not None and ending.get("stop") is not None
                    else None
                ),
                streams=streams,
                tracks=[TrackRef(kind="audio", label="AniLibria", lang="ru", is_default=True)],
                audio_label="AniLibria",
                audio_kind="voiceover",
                issues=[] if streams else ["no_stream"],
            )

    @staticmethod
    def _episode_preview(raw: dict[str, Any]) -> str:
        preview = raw.get("preview") or {}
        src = preview.get("optimized") or preview.get("src")
        if isinstance(src, dict):
            src = src.get("src")
        if isinstance(src, str) and src:
            return src if src.startswith("http") else f"https://anilibria.top{src}"
        return ""

    async def search(self, query: str, *, limit: int = 10) -> list[TitleCandidate]:
        try:
            data = await self.client.fetch(
                f"{API_BASE}/app/search/releases?query={query}",
                max_bytes=LIMIT_JSON,
                headers={"Accept": "application/json"},
            )
            import json

            items = json.loads(data.content)
        except Exception:  # noqa: BLE001
            return []

        results: list[TitleCandidate] = []
        for item in items[:limit]:
            alias = item.get("alias") or item.get("id")
            results.append(
                self._to_title(item, f"https://anilibria.top/anime/releases/release/{alias}")
            )
        return results

    async def fetch_schedule_week(self) -> list[dict[str, Any]]:
        """Расписание на неделю — используется задачей обновления расписания."""
        try:
            data = await self.client.get_json(f"{API_BASE}/anime/schedule/week")
        except Exception:  # noqa: BLE001
            return []
        return data if isinstance(data, list) else []

    @staticmethod
    def to_utc(value: Any) -> Any:
        parsed = parse_air_date(value)
        return parsed.astimezone(timezone.utc) if parsed else None
