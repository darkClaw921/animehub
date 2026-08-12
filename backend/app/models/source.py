"""Сайты-источники, их привязка к тайтлам и блоклист доменов."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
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

SUPPORT_LEVELS = ("api", "profile", "generic", "drm_blocked", "unsupported")
ADAPTERS = (
    "anilist",
    "anilibria",
    "shikimori",
    "jikan",
    # сайты, чья страница не разбирается, но собственное API открыто
    "anime365",
    "animelib",
    "yummyanime",
    "profile",
    "generic",
)
SOURCE_STATUSES = ("synced", "syncing", "stale", "error", "disabled")


class SourceSite(Base):
    """Справочник сайтов. support_level — честный уровень поддержки, из него считаются цифры в UI."""

    __tablename__ = "source_sites"
    __table_args__ = (
        CheckConstraint(f"support_level IN {SUPPORT_LEVELS}", name="support_level"),
        CheckConstraint(f"adapter IN {ADAPTERS}", name="adapter"),
        CheckConstraint("health_status IN ('ok','degraded','down')", name="health_status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    slug: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    domain: Mapped[str] = mapped_column(String(120), nullable=False)
    domains_json: Mapped[list | None] = mapped_column(JSONText, nullable=True)

    adapter: Mapped[str] = mapped_column(String(16), nullable=False, default="generic")
    profile_key: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    support_level: Mapped[str] = mapped_column(String(16), nullable=False, default="unsupported")
    capabilities_json: Mapped[list | None] = mapped_column(JSONText, nullable=True)

    provides_metadata: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    provides_episodes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    provides_video: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    logo_letter: Mapped[str] = mapped_column(String(2), nullable=False, default="")
    accent_color: Mapped[str] = mapped_column(String(9), nullable=False, default="#582CFF")

    is_enabled: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    health_status: Mapped[str] = mapped_column(String(10), nullable=False, default="ok")
    health_checked_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    last_error: Mapped[str] = mapped_column(Text, nullable=False, default="")

    rate_limit_rpm: Mapped[int] = mapped_column(Integer, nullable=False, default=60)
    default_sync_interval_sec: Mapped[int] = mapped_column(Integer, nullable=False, default=10800)
    requires_referer: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    titles_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    episodes_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        UtcDateTime, nullable=False, default=utcnow, onupdate=utcnow
    )

    @property
    def all_domains(self) -> list[str]:
        return [self.domain, *(self.domains_json or [])]


class AnimeSource(Base):
    """Подключённый к тайтлу источник — строка таблицы «Подключённые источники» на экране 04."""

    __tablename__ = "anime_sources"
    __table_args__ = (
        CheckConstraint("role IN ('video','metadata','both')", name="role"),
        CheckConstraint(f"status IN {SOURCE_STATUSES}", name="status"),
        # уникальность в рамках тайтла, а не глобально по url: второй пользователь
        # получает «источник уже подключён», а не конфликт
        UniqueConstraint("anime_id", "url", name="uq_anime_sources_anime_url"),
        UniqueConstraint("anime_id", "site_id", "external_key", name="uq_anime_sources_key"),
        Index("ix_anime_sources_anime_id", "anime_id"),
        Index("ix_anime_sources_next_sync_at", "next_sync_at"),
        Index("ix_anime_sources_added_by_user_id", "added_by_user_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    anime_id: Mapped[int] = mapped_column(
        ForeignKey("anime.id", ondelete="CASCADE"), nullable=False
    )
    site_id: Mapped[int] = mapped_column(ForeignKey("source_sites.id"), nullable=False)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    external_key: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    title_on_source: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    role: Mapped[str] = mapped_column(String(10), nullable=False, default="both")

    episodes_found: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    episodes_expected: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    missing_numbers_json: Mapped[list | None] = mapped_column(JSONText, nullable=True)
    tracks_summary: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    audio_tracks_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    sub_tracks_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    tracks_json: Mapped[list | None] = mapped_column(JSONText, nullable=True)

    status: Mapped[str] = mapped_column(String(10), nullable=False, default="syncing")
    last_synced_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    last_success_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    next_sync_at: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    sync_interval_sec: Mapped[int] = mapped_column(Integer, nullable=False, default=10800)
    error_code: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    error_message: Mapped[str] = mapped_column(Text, nullable=False, default="")
    fail_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    added_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        UtcDateTime, nullable=False, default=utcnow, onupdate=utcnow
    )

    site: Mapped[SourceSite] = relationship()


class DomainBlocklist(Base):
    """Мгновенный рубильник по домену: takedown или три подряд 403."""

    __tablename__ = "domain_blocklist"

    domain: Mapped[str] = mapped_column(String(120), primary_key=True)
    until: Mapped[datetime | None] = mapped_column(UtcDateTime, nullable=True)
    reason: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, default=utcnow)
