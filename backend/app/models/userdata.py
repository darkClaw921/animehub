"""Списки пользователя, единый прогресс просмотра и лента событий по сериям."""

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
from app.db.types import UtcDateTime, utcnow

LIST_STATUSES = ("watching", "planned", "completed", "on_hold", "dropped")
EVENT_KINDS = ("new_episode", "source_added", "source_error")


class UserAnimeList(Base):
    __tablename__ = "user_anime_list"
    __table_args__ = (
        CheckConstraint(f"status IN {LIST_STATUSES}", name="status"),
        CheckConstraint("score IS NULL OR (score >= 0 AND score <= 10)", name="score"),
        UniqueConstraint("user_id", "anime_id", name="uq_user_anime_list_user_anime"),
        Index("ix_user_anime_list_user_status_updated", "user_id", "status", "updated_at"),
        Index("ix_user_anime_list_user_last_watched", "user_id", "last_watched_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    anime_id: Mapped[int] = mapped_column(
        ForeignKey("anime.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(12), nullable=False, default="watching")
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    episodes_watched: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rewatch_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_favorite: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # «Напомнить о выходе» из дизайна — тайтл поднимается в «Вышло, пока вас не было»
    notify_new_episodes: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    preferred_site_id: Mapped[int | None] = mapped_column(
        ForeignKey("source_sites.id", ondelete="SET NULL"), nullable=True
    )
    preferred_audio_label: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    preferred_quality: Mapped[str] = mapped_column(String(8), nullable=False, default="")
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")

    added_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        UtcDateTime, nullable=False, default=utcnow, onupdate=utcnow
    )
    completed_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    last_watched_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)


class WatchProgress(Base):
    """Единый прогресс: позиция привязана к канонической серии, а не к зеркалу.

    Именно поэтому смена озвучки или сайта не теряет отметку просмотра — это обещание
    блока «Сменили озвучку — прогресс остался» на лендинге.
    """

    __tablename__ = "watch_progress"
    __table_args__ = (
        UniqueConstraint("user_id", "episode_id", name="uq_watch_progress_user_episode"),
        Index("ix_watch_progress_user_updated", "user_id", "updated_at"),
        Index("ix_watch_progress_user_anime", "user_id", "anime_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    episode_id: Mapped[int] = mapped_column(
        ForeignKey("episodes.id", ondelete="CASCADE"), nullable=False
    )
    anime_id: Mapped[int] = mapped_column(
        ForeignKey("anime.id", ondelete="CASCADE"), nullable=False
    )

    position_sec: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duration_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)
    percent: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    is_watched: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    watched_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)

    last_episode_source_id: Mapped[int | None] = mapped_column(
        ForeignKey("episode_sources.id", ondelete="SET NULL"), nullable=True
    )
    last_site_id: Mapped[int | None] = mapped_column(
        ForeignKey("source_sites.id", ondelete="SET NULL"), nullable=True
    )
    audio_label: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    quality: Mapped[str] = mapped_column(String(8), nullable=False, default="")

    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        UtcDateTime, nullable=False, default=utcnow, onupdate=utcnow
    )

    episode: Mapped["Episode"] = relationship()  # noqa: F821


class EpisodeEvent(Base):
    """Питает «Новые серии», «Вышло, пока вас не было» и «Сегодня в эфире»."""

    __tablename__ = "episode_events"
    __table_args__ = (
        CheckConstraint(f"kind IN {EVENT_KINDS}", name="kind"),
        Index("ix_episode_events_created_at", "created_at"),
        Index("ix_episode_events_anime_id", "anime_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    anime_id: Mapped[int] = mapped_column(
        ForeignKey("anime.id", ondelete="CASCADE"), nullable=False
    )
    episode_id: Mapped[int | None] = mapped_column(
        ForeignKey("episodes.id", ondelete="CASCADE"), nullable=True
    )
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=utcnow)
