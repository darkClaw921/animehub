"""Серии, их зеркала на разных сайтах и дорожки (озвучки/субтитры)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.types import JSONText, UtcDateTime, utcnow

CATEGORIES = ("regular", "movie", "special", "ova")
EP_STATUSES = ("published", "placeholder", "needs_review")
STREAM_KINDS = ("hls", "mp4", "dash")
HEALTHS = ("stable", "slow", "unavailable", "geo_blocked", "unknown")


class Episode(Base):
    """Каноническая серия тайтла. Ключ дедупликации собирает зеркала разных сайтов в одну строку."""

    __tablename__ = "episodes"
    __table_args__ = (
        CheckConstraint(f"category IN {CATEGORIES}", name="category"),
        CheckConstraint(f"status IN {EP_STATUSES}", name="status"),
        UniqueConstraint(
            "anime_id", "season_no", "category", "number", "sub_number", name="uq_episodes_key"
        ),
        Index("ix_episodes_order", "anime_id", "season_no", "category", "number", "sub_number"),
        Index("ix_episodes_aired_at", "aired_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    anime_id: Mapped[int] = mapped_column(
        ForeignKey("anime.id", ondelete="CASCADE"), nullable=False
    )
    season_no: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    number: Mapped[int] = mapped_column(Integer, nullable=False)
    # 12.5 хранится как number=12, sub_number=5 — float в UNIQUE-ключе SQLite терял бы спецвыпуски
    sub_number: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    number_abs: Mapped[int | None] = mapped_column(Integer, nullable=True)
    category: Mapped[str] = mapped_column(String(10), nullable=False, default="regular")

    title_ru: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    title_romaji: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    title_en: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    duration_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)
    aired_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    thumbnail_url: Mapped[str] = mapped_column(Text, nullable=False, default="")

    intro_start_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)
    intro_end_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)
    outro_start_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)

    mirrors_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="published")
    meta_updated_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        UtcDateTime, nullable=False, default=utcnow, onupdate=utcnow
    )

    mirrors: Mapped[list[EpisodeSource]] = relationship(
        back_populates="episode", cascade="all, delete-orphan"
    )

    @property
    def display_number(self) -> str:
        return f"{self.number}.{self.sub_number}" if self.sub_number else str(self.number)


class EpisodeSource(Base):
    """Зеркало серии на конкретном сайте — строка таблицы «Источник потока» на экране 05."""

    __tablename__ = "episode_sources"
    __table_args__ = (
        CheckConstraint(f"stream_kind IN {STREAM_KINDS}", name="stream_kind"),
        CheckConstraint(f"health IN {HEALTHS}", name="health"),
        CheckConstraint(
            "audio_kind IN ('dub','voiceover','original','none')", name="audio_kind"
        ),
        UniqueConstraint("episode_id", "site_id", "external_key", name="uq_episode_sources_key"),
        UniqueConstraint("episode_id", "page_url", name="uq_episode_sources_page"),
        Index("ix_episode_sources_episode_priority", "episode_id", "priority"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    episode_id: Mapped[int] = mapped_column(
        ForeignKey("episodes.id", ondelete="CASCADE"), nullable=False
    )
    anime_source_id: Mapped[int] = mapped_column(
        ForeignKey("anime_sources.id", ondelete="CASCADE"), nullable=False
    )
    site_id: Mapped[int] = mapped_column(ForeignKey("source_sites.id"), nullable=False)

    page_url: Mapped[str] = mapped_column(Text, nullable=False, default="")
    embed_url: Mapped[str] = mapped_column(Text, nullable=False, default="")
    external_key: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    title_on_source: Mapped[str] = mapped_column(String(300), nullable=False, default="")

    quality_max: Mapped[str] = mapped_column(String(8), nullable=False, default="")
    qualities_json: Mapped[list | None] = mapped_column(JSONText, nullable=True)
    audio_label: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    audio_lang: Mapped[str] = mapped_column(String(8), nullable=False, default="")
    audio_kind: Mapped[str] = mapped_column(String(10), nullable=False, default="none")
    duration_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)
    filesize_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    filesize_is_estimate: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    stream_kind: Mapped[str] = mapped_column(String(6), nullable=False, default="hls")
    # 0 — смотреть можно только на сайте источника (наш плеер такое не откроет)
    is_playable: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    supports_range: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    health: Mapped[str] = mapped_column(String(12), nullable=False, default="unknown")
    block_reason: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    reliability_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    probe_ok_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    probe_fail_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    report_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=100)

    last_ok_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        UtcDateTime, nullable=False, default=utcnow, onupdate=utcnow
    )

    episode: Mapped[Episode] = relationship(back_populates="mirrors")
    site: Mapped["SourceSite"] = relationship()  # noqa: F821
    tracks: Mapped[list[EpisodeSourceTrack]] = relationship(
        back_populates="source", cascade="all, delete-orphan"
    )


class EpisodeSourceTrack(Base):
    """Дорожка зеркала: озвучка или субтитры. ASS помечается неподдерживаемым — браузер его не рендерит."""

    __tablename__ = "episode_source_tracks"
    __table_args__ = (
        CheckConstraint("kind IN ('audio','sub')", name="kind"),
        CheckConstraint("format IN ('vtt','srt','ass','embedded')", name="format"),
        Index("ix_episode_source_tracks_source_kind", "episode_source_id", "kind"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    episode_source_id: Mapped[int] = mapped_column(
        ForeignKey("episode_sources.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[str] = mapped_column(String(6), nullable=False)
    lang: Mapped[str] = mapped_column(String(8), nullable=False, default="")
    label: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    url: Mapped[str] = mapped_column(Text, nullable=False, default="")
    format: Mapped[str] = mapped_column(String(10), nullable=False, default="embedded")
    is_default: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_supported: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    source: Mapped[EpisodeSource] = relationship(back_populates="tracks")
