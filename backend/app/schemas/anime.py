"""Схемы карточки тайтла: описание, метрики, сезоны, серии и таблица источников."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.catalog import AnimeCard, Badge


class GenreRef(BaseModel):
    slug: str
    name: str
    rank: int
    is_primary: bool


class AnimeMetrics(BaseModel):
    """Четыре плитки под описанием тайтла."""

    episodes_collected: int
    episodes_announced: int
    sources_total: int
    sources_active: int
    sources_error: int
    audio_tracks: int
    sub_tracks: int
    progress_pct: int
    episodes_watched: int
    remaining_minutes: int


class ContinuePoint(BaseModel):
    episode_id: int
    number: int
    sub_number: int = 0
    season_no: int = 1
    position_sec: int = 0
    site: str = ""
    site_name: str = ""
    audio_label: str = ""
    percent: float = 0.0


class UserBlock(BaseModel):
    """Личная часть карточки. У гостя её нет вовсе — поле user равно null."""

    model_config = ConfigDict(populate_by_name=True)

    list_status: str | None = None
    score: float | None = None
    is_favorite: bool = False
    episodes_watched: int = 0
    continue_point: ContinuePoint | None = Field(
        default=None, alias="continue", serialization_alias="continue"
    )


class AnimeDetail(BaseModel):
    id: int
    slug: str
    title: str
    title_ru: str = ""
    title_romaji: str = ""
    title_en: str = ""
    title_native: str = ""
    title_secondary: str = ""
    synonyms: list[str] = []
    description: str = ""
    poster_url: str = ""
    backdrop_url: str = ""
    poster_source_slug: str = ""
    poster_source_label: str = ""
    kind: str
    kind_label: str
    status: str
    status_label: str
    airing_label: str
    year: int | None = None
    season_year: int | None = None
    season_code: str | None = None
    aired_on: date | None = None
    released_on: date | None = None
    episodes_total: int = 0
    episodes_aired: int = 0
    duration_min: int | None = None
    rating_score: float | None = None
    rating_votes: int = 0
    age_rating: str = ""
    studios: list[str] = []
    genres: list[GenreRef] = []
    primary_genre: GenreRef | None = None
    sources_count: int = 0
    episodes_count: int = 0
    audio_tracks_count: int = 0
    sub_tracks_count: int = 0
    max_quality: str = ""
    has_ru_dub: bool = False
    has_ru_sub: bool = False
    has_orig_sub: bool = False
    is_complete: bool = False
    popularity: int = 0
    favorites: int = 0
    next_episode_no: int | None = None
    next_episode_at: datetime | None = None
    updated_at: datetime
    meta_synced_at: datetime | None = None
    metrics: AnimeMetrics
    user: UserBlock | None = None


class SeasonItem(BaseModel):
    season_no: int | None = None
    label: str
    episodes_count: int
    category: str


class SeasonTab(BaseModel):
    code: str
    label: str
    episodes_count: int


class SeasonsResponse(BaseModel):
    items: list[SeasonItem]
    extra: list[SeasonItem]
    tabs: list[SeasonTab]
    total: int
    subtitle: str


class MirrorChip(BaseModel):
    id: int
    site_slug: str
    site_name: str
    logo_letter: str
    accent_color: str
    audio_label: str = ""
    audio_kind: str = "none"
    quality_max: str = ""
    health: str = "unknown"
    is_playable: bool = True


class EpisodeRow(BaseModel):
    id: int
    season_no: int
    number: int
    sub_number: int
    display_number: str
    category: str
    title: str = ""
    duration_sec: int | None = None
    aired_at: datetime | None = None
    mirrors: list[MirrorChip] = []
    mirrors_more: int = 0
    mirrors_total: int = 0
    action: str = "watch"
    progress_pct: int = 0


class EpisodesPage(BaseModel):
    items: list[EpisodeRow]
    page: int
    per_page: int
    total: int
    pages: int
    season: int | None = None
    category: str = "regular"
    sort: str = "number"


class EpisodeRef(BaseModel):
    id: int
    season_no: int
    number: int
    sub_number: int
    display_number: str
    category: str
    title: str = ""
    duration_sec: int | None = None
    aired_at: datetime | None = None
    mirrors_total: int = 0


class EpisodeLookupResponse(BaseModel):
    """Резолвер адреса плеера: /watch/:animeId/s1/e12 → episode_id и соседи."""

    anime_id: int
    anime_slug: str
    episode: EpisodeRef
    prev_id: int | None = None
    next_id: int | None = None


class SourceSiteRef(BaseModel):
    slug: str
    name: str
    domain: str
    logo_letter: str
    accent_color: str
    support_level: str


class SourceRow(BaseModel):
    """Строка таблицы «Подключённые источники» с готовой подписью статуса."""

    id: int
    site: SourceSiteRef
    url: str
    role: str
    role_label: str
    episodes_found: int
    episodes_expected: int
    episodes_label: str
    episodes_note: str = ""
    missing_numbers: list[int] = []
    tracks_summary: str = ""
    tracks_note: str = ""
    audio_tracks_count: int = 0
    sub_tracks_count: int = 0
    last_synced_at: datetime | None = None
    last_synced_label: str
    next_sync_at: datetime | None = None
    status: str
    status_label: str
    status_tone: str
    error_code: str = ""
    error_message: str = ""


class SourcesSummary(BaseModel):
    total: int
    active: int
    syncing: int
    stale: int
    error: int
    disabled: int
    label: str = ""


class SourcesResponse(BaseModel):
    items: list[SourceRow]
    summary: SourcesSummary
    checked_at: datetime


class SourceStatusRow(BaseModel):
    id: int
    status: str
    status_label: str
    status_tone: str
    episodes_found: int
    episodes_expected: int
    last_synced_at: datetime | None = None
    last_synced_label: str
    error_message: str = ""


class SourcesStatusResponse(BaseModel):
    items: list[SourceStatusRow]
    summary: SourcesSummary
    checked_at: datetime


class SimilarResponse(BaseModel):
    items: list[AnimeCard]
    total: int
    subtitle: str = ""


__all__ = [
    "AnimeCard",
    "AnimeDetail",
    "AnimeMetrics",
    "Badge",
    "ContinuePoint",
    "EpisodeLookupResponse",
    "EpisodeRef",
    "EpisodeRow",
    "EpisodesPage",
    "GenreRef",
    "MirrorChip",
    "SeasonItem",
    "SeasonTab",
    "SeasonsResponse",
    "SimilarResponse",
    "SourceRow",
    "SourceSiteRef",
    "SourceStatusRow",
    "SourcesResponse",
    "SourcesStatusResponse",
    "SourcesSummary",
    "UserBlock",
]
