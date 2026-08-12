"""Схемы экрана плеера: серия, зеркала, дорожки и панель следующих серий."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class SiteRefOut(BaseModel):
    slug: str
    name: str
    domain: str
    logo_letter: str = ""
    accent_color: str = ""


class AnimeRefOut(BaseModel):
    id: int
    slug: str
    title: str
    poster_url: str = ""
    episodes_total: int = 0
    episodes_aired: int = 0


class EpisodeRefOut(BaseModel):
    id: int
    season_no: int
    number: int
    display_number: str
    title: str = ""
    duration_sec: int | None = None
    aired_at: datetime | None = None


class ProgressOut(BaseModel):
    position_sec: int = 0
    duration_sec: int | None = None
    percent: float = 0.0
    is_watched: bool = False
    audio_label: str = ""
    quality: str = ""
    last_mirror_id: int | None = None
    updated_at: datetime | None = None


class EpisodeDetailOut(BaseModel):
    id: int
    anime: AnimeRefOut
    season_no: int
    number: int
    sub_number: int
    display_number: str
    category: str
    title: str = ""
    description: str = ""
    duration_sec: int | None = None
    aired_at: datetime | None = None
    thumbnail_url: str = ""
    intro_start_sec: int | None = None
    intro_end_sec: int | None = None
    outro_start_sec: int | None = None
    mirrors_count: int = 0
    status: str = "published"
    meta_updated_at: datetime | None = None
    prev_episode: EpisodeRefOut | None = None
    next_episode: EpisodeRefOut | None = None
    progress: ProgressOut | None = None


class SkipSegmentOut(BaseModel):
    """Отрезок, который плеер предлагает пропустить."""

    kind: str
    start_sec: int
    end_sec: int
    provider: str
    source_label: str = ""
    # seek — перемотать внутри файла, next — предложить следующую серию
    action: str = "seek"
    label: str = ""
    # можно ли перематывать без спроса: у неточного отрезка остаётся только кнопка
    auto_ok: bool = False
    is_user: bool = False


class SkipsOut(BaseModel):
    episode_id: int
    duration_sec: int = 0
    items: list[SkipSegmentOut] = []


class SkipMarkIn(BaseModel):
    """Отметка зрителя. Начало опенинга можно не указывать — важен его конец."""

    kind: Literal["opening", "ending", "recap", "preview"]
    start_sec: int | None = Field(None, ge=0)
    end_sec: int | None = Field(None, ge=0)
    duration_sec: int = Field(0, ge=0)


class MirrorOut(BaseModel):
    """Строка таблицы «Источник потока»."""

    id: int
    site: SiteRefOut
    quality_max: str = ""
    qualities: list[str] = []
    audio_label: str = ""
    audio_kind: str = "none"
    audio_lang: str = ""
    reliability_pct: float | None = None
    latency_ms: int | None = None
    health: str = "unknown"
    block_reason: str = ""
    role: str = "fallback"
    role_label: str = ""
    stability_label: str = ""
    is_playable: bool = True
    supports_range: bool = True
    report_count: int = 0
    filesize_bytes: int | None = None
    filesize_is_estimate: bool = False
    duration_sec: int | None = None
    last_ok_at: datetime | None = None


class AudioOptionOut(BaseModel):
    """Озвучка — это другое зеркало, а не дорожка внутри одного файла."""

    label: str
    kind: str = "none"
    lang: str = ""
    mirror_ids: list[int] = []
    is_current: bool = False


class SubtitleOptionOut(BaseModel):
    id: int
    mirror_id: int
    label: str
    lang: str = ""
    format: str = "vtt"
    is_supported: bool = True
    is_default: bool = False


class MirrorsOut(BaseModel):
    items: list[MirrorOut] = []
    audio_options: list[AudioOptionOut] = []
    subtitle_options: list[SubtitleOptionOut] = []
    total: int = 0
    playable_count: int = 0
    selected_mirror_id: int | None = None


class MirrorReportOut(BaseModel):
    mirror_id: int
    health: str
    role: str
    role_label: str
    report_count: int
    revoked_contexts: int = 0


class NextEpisodeOut(BaseModel):
    id: int
    number: int
    display_number: str
    title: str = ""
    duration_sec: int | None = None
    thumbnail_url: str = ""
    sites: list[str] = []
    mirrors_count: int = 0
    is_watched: bool = False


class NextEpisodesOut(BaseModel):
    items: list[NextEpisodeOut] = []
    total: int = 0
    watched_count: int = 0
    autoplay: bool = True
    autoplay_delay_sec: int = 10
    current_number: int = 0
