"""Расписание выхода серий и журнал ресинхронизаций."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.types import JSONText, UtcDateTime, utcnow

SCHEDULE_STATUSES = ("scheduled", "aired", "delayed", "cancelled")


class ScheduleEntry(Base):
    __tablename__ = "schedule"
    __table_args__ = (
        CheckConstraint(f"status IN {SCHEDULE_STATUSES}", name="status"),
        UniqueConstraint("anime_id", "season_no", "episode_no", name="uq_schedule_key"),
        Index("ix_schedule_airs_at", "airs_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    anime_id: Mapped[int] = mapped_column(
        ForeignKey("anime.id", ondelete="CASCADE"), nullable=False
    )
    season_no: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    episode_no: Mapped[int] = mapped_column(Integer, nullable=False)
    episode_id: Mapped[int | None] = mapped_column(
        ForeignKey("episodes.id", ondelete="SET NULL"), nullable=True
    )
    airs_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    tz: Mapped[str] = mapped_column(String(40), nullable=False, default="Asia/Tokyo")
    status: Mapped[str] = mapped_column(String(12), nullable=False, default="scheduled")

    # факт: сколько зеркал уже есть; прогноз: где серия появится, по прошлым сериям тайтла
    sources_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    expected_sites_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    expected_site_ids_json: Mapped[list | None] = mapped_column(JSONText, nullable=True)

    source_of_truth: Mapped[str] = mapped_column(String(16), nullable=False, default="")
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        UtcDateTime, nullable=False, default=utcnow, onupdate=utcnow
    )


class SyncRun(Base):
    __tablename__ = "sync_runs"
    __table_args__ = (Index("ix_sync_runs_anime_source_id", "anime_source_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    anime_source_id: Mapped[int] = mapped_column(
        ForeignKey("anime_sources.id", ondelete="CASCADE"), nullable=False
    )
    started_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    added: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duplicates: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    errors: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(12), nullable=False, default="running")
    log_json: Mapped[list | None] = mapped_column(JSONText, nullable=True)
