"""Мета-информация: рубильники возможностей, сводка и список сайтов-источников.

Цифры «18 источников · парсеры в норме» из футера и «поддерживается 14 сайтов» с экрана
импорта считаются здесь, из таблицы source_sites, а не зашиты в вёрстку.
"""

from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy import func, select

from app.api.deps import DbSession
from app.config import settings
from app.models import Anime, SourceSite

router = APIRouter(prefix="/meta", tags=["meta"])

SUPPORTED_LEVELS = ("api", "profile")

SUPPORT_LABELS = {
    "api": "Официальное API",
    "profile": "Поддерживается",
    "generic": "Универсальный разбор",
    "drm_blocked": "Защищено DRM",
    "unsupported": "Не поддерживается",
}


@router.get("/features")
def features() -> dict:
    """Фронт держит это в кеше и по нему решает, что показывать, а что отключить."""
    return {
        "proxy": settings.proxy_mode if settings.proxy_enabled else "off",
        "download": settings.download_enabled,
        "import": settings.import_enabled,
        "registration": settings.registration_enabled,
        "invite_required": bool(settings.registration_invite_code),
    }


@router.get("/summary")
def summary(db: DbSession) -> dict:
    total_sites = db.scalar(select(func.count()).select_from(SourceSite)) or 0
    supported = (
        db.scalar(
            select(func.count())
            .select_from(SourceSite)
            .where(SourceSite.support_level.in_(SUPPORTED_LEVELS))
        )
        or 0
    )
    active = (
        db.scalar(
            select(func.count())
            .select_from(SourceSite)
            .where(SourceSite.is_enabled == 1, SourceSite.health_status == "ok")
        )
        or 0
    )
    down = (
        db.scalar(
            select(func.count())
            .select_from(SourceSite)
            .where(SourceSite.is_enabled == 1, SourceSite.health_status == "down")
        )
        or 0
    )
    degraded = (
        db.scalar(
            select(func.count())
            .select_from(SourceSite)
            .where(SourceSite.is_enabled == 1, SourceSite.health_status == "degraded")
        )
        or 0
    )
    titles = db.scalar(select(func.count()).select_from(Anime)) or 0

    health = "ok"
    if down:
        health = "down"
    elif degraded:
        health = "degraded"

    return {
        "titles_total": titles,
        "sites_known": total_sites,
        "sites_supported": supported,
        "sources_active": active,
        "parsers_health": health,
    }


@router.get("/sites")
def sites(db: DbSession) -> dict:
    rows = db.scalars(
        select(SourceSite).order_by(
            SourceSite.support_level, SourceSite.name
        )
    ).all()
    items = [
        {
            "slug": s.slug,
            "name": s.name,
            "domain": s.domain,
            "logo_letter": s.logo_letter or s.name[:1].upper(),
            "accent_color": s.accent_color,
            "support_level": s.support_level,
            "support_label": SUPPORT_LABELS.get(s.support_level, s.support_level),
            "capabilities": s.capabilities_json or [],
            "provides_video": bool(s.provides_video),
            "provides_episodes": bool(s.provides_episodes),
            "provides_metadata": bool(s.provides_metadata),
            "health_status": s.health_status,
            "is_enabled": bool(s.is_enabled),
            "titles_count": s.titles_count,
            "episodes_count": s.episodes_count,
            "last_error": s.last_error,
        }
        for s in rows
    ]
    return {
        "items": items,
        "total": len(items),
        "supported_count": sum(1 for i in items if i["support_level"] in SUPPORTED_LEVELS),
    }
