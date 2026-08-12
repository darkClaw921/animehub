"""Схемы каталога, фасетов, панели фильтров и строки поиска."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class Badge(BaseModel):
    code: str
    label: str
    tone: str = "neutral"


class AnimeCard(BaseModel):
    """Карточка сетки каталога: всё, что рисует плитку, приходит одним объектом."""

    id: int
    slug: str
    title: str
    title_secondary: str = ""
    poster_url: str = ""
    year: int | None = None
    kind: str
    kind_label: str
    episodes_total: int = 0
    sources_count: int = 0
    rating_score: float | None = None
    is_complete: bool = False
    badges: list[Badge] = []


class RelaxHint(BaseModel):
    """Один фильтр, который сильнее прочих сузил выборку."""

    dimension: str
    label: str
    extra_count: int
    message: str


class CatalogHint(BaseModel):
    total: int
    filters_summary: str
    message: str
    relax: RelaxHint | None = None


class CatalogPage(BaseModel):
    items: list[AnimeCard]
    page: int
    per_page: int
    total: int
    pages: int
    hint: CatalogHint | None = None


class FacetItem(BaseModel):
    code: str
    label: str
    count: int


class FacetsResponse(BaseModel):
    facets: dict[str, list[FacetItem]]
    rebuilt_at: datetime | None = None
    total_titles: int = 0


class FilterOption(BaseModel):
    code: str
    label: str
    count: int | None = None


class SourceBucketOption(BaseModel):
    code: str
    label: str
    min_sources: int
    max_sources: int | None = None


class SiteOption(BaseModel):
    slug: str
    name: str
    domain: str
    logo_letter: str
    accent_color: str
    support_level: str
    is_enabled: bool
    titles_count: int


class YearRange(BaseModel):
    min: int | None = None
    max: int | None = None


class FiltersResponse(BaseModel):
    genres: list[FilterOption]
    years: YearRange
    statuses: list[FilterOption]
    kinds: list[FilterOption]
    sites: list[SiteOption]
    sorts: list[FilterOption]
    audio: list[FilterOption]
    qualities: list[FilterOption]
    sources_buckets: list[SourceBucketOption]
    per_page_options: list[int]
    orders: list[FilterOption]


class DetectedSite(BaseModel):
    slug: str
    name: str
    domain: str
    logo_letter: str
    accent_color: str
    support_level: str
    support_label: str
    is_enabled: bool
    provides_episodes: bool
    provides_video: bool
    last_error: str = ""


class SearchResponse(BaseModel):
    """Строка поиска отвечает либо на «это ссылка», либо на «это запрос»."""

    kind: Literal["url", "query"]
    query: str
    url: str | None = None
    host: str = ""
    detected_site: DetectedSite | None = None
    items: list[AnimeCard] = []
    total: int = 0
