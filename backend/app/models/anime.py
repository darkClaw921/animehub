"""Каталог: тайтлы, алиасы, внешние идентификаторы, жанры, фасеты."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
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

KINDS = ("tv", "movie", "ova", "ona", "special", "music")
STATUSES = ("announced", "ongoing", "released", "paused")
PROVIDERS = ("shikimori", "mal", "anilist", "kitsu", "anidb", "anilibria", "other")


class Anime(Base):
    __tablename__ = "anime"
    __table_args__ = (
        CheckConstraint(f"kind IN {KINDS}", name="kind"),
        CheckConstraint(f"status IN {STATUSES}", name="status"),
        Index("ix_anime_title_norm", "title_norm"),
        Index("ix_anime_status_sources", "status", "sources_count"),
        Index("ix_anime_rating_score", "rating_score"),
        Index("ix_anime_updated_at", "updated_at"),
        Index("ix_anime_season_year", "season_year"),
        Index("ix_anime_kind", "kind"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    slug: Mapped[str] = mapped_column(String(160), nullable=False, unique=True)

    title_ru: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    title_romaji: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    title_en: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    title_native: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    title_norm: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    synonyms_json: Mapped[list | None] = mapped_column(JSONText, nullable=True)

    kind: Mapped[str] = mapped_column(String(16), nullable=False, default="tv")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="released")
    season_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    season_code: Mapped[str | None] = mapped_column(String(16), nullable=True)
    aired_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    released_on: Mapped[date | None] = mapped_column(Date, nullable=True)

    episodes_total: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    episodes_aired: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duration_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    poster_url: Mapped[str] = mapped_column(Text, nullable=False, default="")
    backdrop_url: Mapped[str] = mapped_column(Text, nullable=False, default="")
    poster_source_slug: Mapped[str] = mapped_column(String(40), nullable=False, default="")

    rating_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    rating_votes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    age_rating: Mapped[str] = mapped_column(String(16), nullable=False, default="")
    studios_json: Mapped[list | None] = mapped_column(JSONText, nullable=True)

    airing_day_of_week: Mapped[int | None] = mapped_column(Integer, nullable=True)
    airing_time_local: Mapped[str | None] = mapped_column(String(8), nullable=True)
    airing_tz: Mapped[str] = mapped_column(String(40), nullable=False, default="Asia/Tokyo")
    next_episode_no: Mapped[int | None] = mapped_column(Integer, nullable=True)
    next_episode_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    # когда у каталога последний раз спрашивали дату следующей серии: без отметки
    # завершённые тайтлы опрашивались бы наравне с выходящими на каждом прогоне
    airing_checked_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)

    # денормализованные счётчики — под фильтры и метрики каталога
    sources_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    episodes_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    audio_tracks_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    sub_tracks_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_quality: Mapped[str] = mapped_column(String(8), nullable=False, default="")
    has_ru_dub: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    has_ru_sub: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    has_orig_sub: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_complete: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    popularity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    favorites: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    created_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        UtcDateTime, nullable=False, default=utcnow, onupdate=utcnow
    )
    meta_synced_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)

    aliases: Mapped[list[AnimeAlias]] = relationship(
        back_populates="anime", cascade="all, delete-orphan"
    )
    external_ids: Mapped[list[AnimeExternalId]] = relationship(
        back_populates="anime", cascade="all, delete-orphan"
    )

    @property
    def display_title(self) -> str:
        return self.title_ru or self.title_romaji or self.title_en or self.title_native


class AnimeAlias(Base):
    __tablename__ = "anime_alias"
    __table_args__ = (Index("ix_anime_alias_alias_norm", "alias_norm"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    anime_id: Mapped[int] = mapped_column(
        ForeignKey("anime.id", ondelete="CASCADE"), nullable=False
    )
    alias_norm: Mapped[str] = mapped_column(String(300), nullable=False)
    lang: Mapped[str] = mapped_column(String(8), nullable=False, default="")
    source: Mapped[str] = mapped_column(String(40), nullable=False, default="")

    anime: Mapped[Anime] = relationship(back_populates="aliases")


class AnimeExternalId(Base):
    __tablename__ = "anime_external_ids"
    __table_args__ = (
        CheckConstraint(f"provider IN {PROVIDERS}", name="provider"),
        UniqueConstraint("provider", "external_id", name="uq_aei_provider_external"),
        UniqueConstraint("anime_id", "provider", name="uq_aei_anime_provider"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    anime_id: Mapped[int] = mapped_column(
        ForeignKey("anime.id", ondelete="CASCADE"), nullable=False
    )
    provider: Mapped[str] = mapped_column(String(16), nullable=False)
    external_id: Mapped[str] = mapped_column(String(64), nullable=False)
    url: Mapped[str] = mapped_column(Text, nullable=False, default="")
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    verified: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=utcnow)

    anime: Mapped[Anime] = relationship(back_populates="external_ids")


class Genre(Base):
    __tablename__ = "genres"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    slug: Mapped[str] = mapped_column(String(60), nullable=False, unique=True)
    name_ru: Mapped[str] = mapped_column(String(80), nullable=False)
    name_en: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    kind: Mapped[str] = mapped_column(String(16), nullable=False, default="genre")
    anime_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class AnimeGenre(Base):
    __tablename__ = "anime_genres"

    anime_id: Mapped[int] = mapped_column(
        ForeignKey("anime.id", ondelete="CASCADE"), primary_key=True
    )
    genre_id: Mapped[int] = mapped_column(
        ForeignKey("genres.id", ondelete="CASCADE"), primary_key=True
    )
    # rank фиксирует порядок жанров источника — иначе хлебная крошка «Каталог / Приключения / …» прыгает
    rank: Mapped[int] = mapped_column(Integer, nullable=False, default=100)
    is_primary: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class FacetCount(Base):
    __tablename__ = "facet_counts"

    dimension: Mapped[str] = mapped_column(String(24), primary_key=True)
    code: Mapped[str] = mapped_column(String(60), primary_key=True)
    label: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rebuilt_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=utcnow)
