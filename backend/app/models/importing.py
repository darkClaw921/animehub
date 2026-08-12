"""Импорт по ссылке: джоба, её ссылки, кандидаты матчинга, найденные серии и лог событий."""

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

JOB_STATUSES = (
    "draft",
    "validating",
    "matching",
    "parsing",
    "awaiting_confirm",
    "applying",
    "completed",
    "failed",
    "cancelled",
)
JOB_STEPS = ("link", "recognize", "episodes", "confirm")
LINK_STATUSES = ("pending", "validating", "valid", "parsing", "done", "error", "removed")
IJE_STATUSES = ("found", "duplicate", "error", "needs_review")


class ImportJob(Base):
    __tablename__ = "import_jobs"
    __table_args__ = (
        CheckConstraint(f"status IN {JOB_STATUSES}", name="status"),
        CheckConstraint(f"current_step IN {JOB_STEPS}", name="current_step"),
        CheckConstraint("target_mode IN ('new','existing')", name="target_mode"),
        Index("ix_import_jobs_user_created", "user_id", "created_at"),
        Index("ix_import_jobs_status", "status"),
        Index("ix_import_jobs_expires_at", "expires_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(24), nullable=False, unique=True)
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    # гостевой импорт: шаги 1–3 доступны без входа, ключ живёт в cookie ah_anon
    anon_key: Mapped[str] = mapped_column(String(40), nullable=False, default="")

    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    current_step: Mapped[str] = mapped_column(String(12), nullable=False, default="link")
    step_states_json: Mapped[dict | None] = mapped_column(JSONText, nullable=True)

    detected_site_id: Mapped[int | None] = mapped_column(
        ForeignKey("source_sites.id", ondelete="SET NULL"), nullable=True
    )
    anime_id: Mapped[int | None] = mapped_column(
        ForeignKey("anime.id", ondelete="SET NULL"), nullable=True
    )
    target_mode: Mapped[str] = mapped_column(String(10), nullable=False, default="new")
    match_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)

    episodes_expected: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    episodes_processed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    found_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duplicate_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    needs_review_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    pages_total: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    pages_done: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    progress_pct: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    eta_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # числа сводки шага 4: «было 8 → станет 14»
    existing_episodes_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    will_add_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    will_total_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    selected_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    integrity_ok: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    integrity_report_json: Mapped[dict | None] = mapped_column(JSONText, nullable=True)
    # распознанная карточка тайтла: нужна на шаге применения, а между разбором и
    # подтверждением контейнер может быть перезапущен — в памяти её держать нельзя
    candidate_json: Mapped[dict | None] = mapped_column(JSONText, nullable=True)

    draft_saved_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    error_code: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    error_message: Mapped[str] = mapped_column(Text, nullable=False, default="")
    last_event_seq: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=utcnow)
    started_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        UtcDateTime, nullable=False, default=utcnow, onupdate=utcnow
    )
    expires_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)

    links: Mapped[list[ImportJobLink]] = relationship(
        back_populates="job", cascade="all, delete-orphan"
    )


class ImportJobLink(Base):
    """Ссылка внутри джобы. Вторая ссылка с 403 не роняет импорт — у неё есть retry/remove."""

    __tablename__ = "import_job_links"
    __table_args__ = (
        CheckConstraint(f"status IN {LINK_STATUSES}", name="status"),
        UniqueConstraint("job_id", "url", name="uq_import_job_links_job_url"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[int] = mapped_column(
        ForeignKey("import_jobs.id", ondelete="CASCADE"), nullable=False
    )
    url: Mapped[str] = mapped_column(Text, nullable=False)
    site_id: Mapped[int | None] = mapped_column(
        ForeignKey("source_sites.id", ondelete="SET NULL"), nullable=True
    )
    detected_site_name: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    is_primary: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(12), nullable=False, default="pending")
    validation_note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    http_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_code: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    error_message: Mapped[str] = mapped_column(Text, nullable=False, default="")
    episodes_listed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        UtcDateTime, nullable=False, default=utcnow, onupdate=utcnow
    )

    job: Mapped[ImportJob] = relationship(back_populates="links")


class ImportJobCandidate(Base):
    """Альтернативы распознавания — блок «Не тот тайтл?» с процентами совпадения."""

    __tablename__ = "import_job_candidates"
    __table_args__ = (Index("ix_import_job_candidates_job_rank", "job_id", "rank"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[int] = mapped_column(
        ForeignKey("import_jobs.id", ondelete="CASCADE"), nullable=False
    )
    anime_id: Mapped[int | None] = mapped_column(
        ForeignKey("anime.id", ondelete="SET NULL"), nullable=True
    )
    provider: Mapped[str] = mapped_column(String(16), nullable=False, default="")
    external_id: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    title: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    kind: Mapped[str] = mapped_column(String(16), nullable=False, default="")
    episodes_total: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    poster_url: Mapped[str] = mapped_column(Text, nullable=False, default="")
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    rank: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_selected: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class ImportJobEpisode(Base):
    """Строка таблицы «Найденные эпизоды» до подтверждения импорта."""

    __tablename__ = "import_job_episodes"
    __table_args__ = (
        CheckConstraint(f"status IN {IJE_STATUSES}", name="status"),
        UniqueConstraint(
            "job_id",
            "link_id",
            "season_no",
            "category",
            "number",
            "sub_number",
            name="uq_import_job_episodes_key",
        ),
        Index("ix_import_job_episodes_job_status", "job_id", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[int] = mapped_column(
        ForeignKey("import_jobs.id", ondelete="CASCADE"), nullable=False
    )
    link_id: Mapped[int] = mapped_column(
        ForeignKey("import_job_links.id", ondelete="CASCADE"), nullable=False
    )
    season_no: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    number: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    sub_number: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    category: Mapped[str] = mapped_column(String(10), nullable=False, default="regular")

    title: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    source_labels: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    site_ids_json: Mapped[list | None] = mapped_column(JSONText, nullable=True)
    duration_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)
    aired_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)

    status: Mapped[str] = mapped_column(String(14), nullable=False, default="found")
    error_message: Mapped[str] = mapped_column(Text, nullable=False, default="")
    matched_episode_id: Mapped[int | None] = mapped_column(
        ForeignKey("episodes.id", ondelete="SET NULL"), nullable=True
    )
    page_url: Mapped[str] = mapped_column(Text, nullable=False, default="")
    embed_url: Mapped[str] = mapped_column(Text, nullable=False, default="")
    quality: Mapped[str] = mapped_column(String(8), nullable=False, default="")
    audio_label: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    streams_json: Mapped[list | None] = mapped_column(JSONText, nullable=True)
    tracks_json: Mapped[list | None] = mapped_column(JSONText, nullable=True)
    intro_start_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)
    intro_end_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)
    outro_start_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)
    outro_end_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Отсюда «ВЫБРАНО 6 ИЗ 9». Выбираются и новые серии, и уже известные библиотеке:
    # вторые принесут только зеркало своего источника, но ради этого вторую ссылку
    # на тот же тайтл и приносят.
    selected: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=utcnow)


class ImportJobEvent(Base):
    """Лог разбора. Клиент дочитывает его по ?after_seq=N — это и есть «live»-канал."""

    __tablename__ = "import_job_events"
    __table_args__ = (UniqueConstraint("job_id", "seq", name="uq_import_job_events_job_seq"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[int] = mapped_column(
        ForeignKey("import_jobs.id", ondelete="CASCADE"), nullable=False
    )
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    ts: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=utcnow)
    level: Mapped[str] = mapped_column(String(8), nullable=False, default="info")
    event: Mapped[str] = mapped_column(String(20), nullable=False)
    code: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    params_json: Mapped[dict | None] = mapped_column(JSONText, nullable=True)
