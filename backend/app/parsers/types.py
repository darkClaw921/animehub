"""Общие структуры движка разбора: что адаптер возвращает наверх."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import IntEnum, StrEnum


class Capability(StrEnum):
    TITLE = "title"
    EPISODE_LIST = "episode_list"
    EPISODE_TITLES = "episode_titles"
    AIR_DATES = "air_dates"
    STREAMS = "streams"
    SEARCH = "search"
    SCHEDULE = "schedule"


class MatchStrength(IntEnum):
    NONE = 0
    WEAK = 1
    STRONG = 2


@dataclass(slots=True)
class SourceRef:
    """Откуда получены данные."""

    site_slug: str
    url: str
    external_key: str = ""


@dataclass(slots=True)
class AiringUpdate:
    """Что каталог знает про эфир тайтла прямо сейчас.

    Отдельная лёгкая структура, а не полная карточка: расписание переспрашивает даты
    регулярно и пачками, и тянуть ради даты описание с постером незачем. Пустое
    next_episode_at — это ответ, а не отсутствие ответа: у завершённого тайтла
    следующей серии нет, и сохранённую дату надо снять.
    """

    anilist_id: str = ""
    mal_id: str = ""
    status: str = ""
    episodes_total: int = 0
    next_episode_no: int | None = None
    next_episode_at: datetime | None = None


@dataclass(slots=True)
class StreamRef:
    """Прямая ссылка на поток конкретного качества."""

    url: str
    quality: str = ""
    kind: str = "hls"  # hls | mp4 | dash
    headers: dict[str, str] = field(default_factory=dict)


@dataclass(slots=True)
class TrackRef:
    """Дорожка: озвучка или субтитры."""

    kind: str  # audio | sub
    label: str = ""
    lang: str = ""
    url: str = ""
    format: str = "embedded"
    is_default: bool = False


@dataclass(slots=True)
class TitleCandidate:
    """Тайтл, каким его увидел источник."""

    source: SourceRef
    title_ru: str = ""
    title_romaji: str = ""
    title_en: str = ""
    title_native: str = ""
    synonyms: list[str] = field(default_factory=list)
    year: int | None = None
    season_code: str = ""
    kind: str = "tv"
    status: str = "released"
    episodes_total: int = 0
    episodes_aired: int = 0
    duration_min: int | None = None
    poster_url: str = ""
    description: str = ""
    genres: list[str] = field(default_factory=list)
    studios: list[str] = field(default_factory=list)
    rating_score: float | None = None
    rating_votes: int = 0
    age_rating: str = ""
    external_ids: dict[str, str] = field(default_factory=dict)
    next_episode_no: int | None = None
    next_episode_at: datetime | None = None
    airing_day_of_week: int | None = None

    @property
    def display_title(self) -> str:
        return self.title_ru or self.title_romaji or self.title_en or self.title_native


@dataclass(slots=True)
class EpisodeRef:
    """Серия, какой её увидел источник. Номер разложен на целую и дробную часть."""

    number: int
    season: int = 1
    sub_number: int = 0
    category: str = "regular"
    absolute_number: int | None = None
    title: str = ""
    title_ru: str = ""
    title_en: str = ""
    description: str = ""
    aired_at: datetime | None = None
    duration_sec: int | None = None
    page_url: str = ""
    embed_url: str = ""
    thumbnail: str = ""
    external_key: str = ""
    opening: tuple[int, int] | None = None
    ending: tuple[int, int] | None = None
    streams: list[StreamRef] = field(default_factory=list)
    tracks: list[TrackRef] = field(default_factory=list)
    audio_label: str = ""
    audio_kind: str = "none"
    confidence: float = 1.0
    # пометки, из-за которых серия уедет в «нужна проверка»: synthetic, no_title, no_stream
    issues: list[str] = field(default_factory=list)

    @property
    def quality_max(self) -> str:
        order = {"2160p": 4, "1080p": 3, "720p": 2, "480p": 1, "360p": 0}
        qualities = [s.quality for s in self.streams if s.quality]
        if not qualities:
            return ""
        return max(qualities, key=lambda q: order.get(q, -1))

    @property
    def key(self) -> tuple[int, str, int, int]:
        return (self.season, self.category, self.number, self.sub_number)


@dataclass(slots=True)
class LinkVerdict:
    """Итог проверки ссылки на первом шаге импорта."""

    url: str
    normalized_url: str
    site_slug: str = ""
    site_name: str = ""
    support_level: str = "unsupported"
    url_kind: str = "unknown"  # title | episode | unknown
    supported: bool = False
    external_key: str = ""
    note: str = ""
    http_status: int | None = None
    error_code: str = ""
    error_message: str = ""
