"""Системные таблицы: очередь задач, HTTP-кеш, контексты стриминга."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.types import JSONText, UtcDateTime, utcnow

TASK_STATUSES = ("queued", "running", "done", "failed", "cancelled")


class TaskQueue(Base):
    """Durable-очередь в таблице: разбор переживает рестарт контейнера."""

    __tablename__ = "task_queue"
    __table_args__ = (
        CheckConstraint(f"status IN {TASK_STATUSES}", name="status"),
        Index("ix_task_queue_ready", "status", "run_at", "priority"),
        Index(
            "uq_task_queue_dedup",
            "dedup_key",
            unique=True,
            sqlite_where=text("dedup_key IS NOT NULL AND status IN ('queued','running')"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    kind: Mapped[str] = mapped_column(String(40), nullable=False)
    payload_json: Mapped[dict | None] = mapped_column(JSONText, nullable=True)
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=100)
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="queued")
    run_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=utcnow)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    locked_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    locked_by: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    dedup_key: Mapped[str | None] = mapped_column(String(120), nullable=True)
    last_error: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        UtcDateTime, nullable=False, default=utcnow, onupdate=utcnow
    )
    finished_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)


class ParseCache(Base):
    """Метаданные HTTP-кеша; тела лежат на диске в DATA_DIR/cache/http."""

    __tablename__ = "parse_cache"

    url_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    etag: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    last_modified: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    status_code: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    body_path: Mapped[str] = mapped_column(Text, nullable=False, default="")
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    fetched_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=utcnow)
    expires_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)


class StreamContext(Base):
    """Подписанный контекст проксирования: клиент никогда не передаёт URL, только ctx + относительный путь."""

    __tablename__ = "stream_contexts"
    __table_args__ = (Index("ix_stream_contexts_expires_at", "expires_at"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    episode_source_id: Mapped[int] = mapped_column(
        ForeignKey("episode_sources.id", ondelete="CASCADE"), nullable=False
    )
    origin_base: Mapped[str] = mapped_column(Text, nullable=False)
    host: Mapped[str] = mapped_column(String(120), nullable=False)
    extra_hosts_json: Mapped[list | None] = mapped_column(JSONText, nullable=True)
    headers_json: Mapped[dict | None] = mapped_column(JSONText, nullable=True)
    stream_kind: Mapped[str] = mapped_column(String(6), nullable=False, default="hls")
    depth: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)


class ResolvedStream(Base):
    """Кеш резолва прямой ссылки на поток, чтобы не ходить к источнику на каждый запрос плеера."""

    __tablename__ = "resolved_streams"
    __table_args__ = (Index("ix_resolved_streams_source_quality", "episode_source_id", "quality"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    episode_source_id: Mapped[int] = mapped_column(
        ForeignKey("episode_sources.id", ondelete="CASCADE"), nullable=False
    )
    quality: Mapped[str] = mapped_column(String(8), nullable=False, default="")
    stream_url: Mapped[str] = mapped_column(Text, nullable=False)
    stream_kind: Mapped[str] = mapped_column(String(6), nullable=False, default="hls")
    base_url: Mapped[str] = mapped_column(Text, nullable=False, default="")
    req_headers_json: Mapped[dict | None] = mapped_column(JSONText, nullable=True)
    bytes_total: Mapped[int | None] = mapped_column(Integer, nullable=True)
    resolver: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    resolved_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=utcnow)
    expires_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    last_used_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
