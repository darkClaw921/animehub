"""Персональная главная (экран 07) и данные гостевого лендинга.

Экран собирается одним запросом: приветствие, три метрики, «Продолжить просмотр»,
таймер ближайшей серии, «Сегодня в эфире», неделя и «Вышло, пока вас не было».
Дробить это на восемь запросов нельзя — блоки обязаны показывать одно и то же «сейчас».
"""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.types import utcnow
from app.models import Anime, SourceSite, User
from app.services import list_service, progress_service, schedule_service
from app.services.schedule_service import (
    date_header,
    day_part,
    fmt_int,
    plural,
    relative_future,
    resolve_tz,
    sources_label,
    when_label,
)

# сколько новых серий готовы показать в «Вышло, пока вас не было»
MISSED_LIMIT = 6
NEW_EPISODES_SCAN = 20
POPULAR_LIMIT = 6


def _greeting_name(user: User) -> str:
    """В приветствии только имя: «С возвращением, Игорь», а не всё ФИО из профиля."""
    name = (user.display_name or user.username).strip()
    return name.split()[0] if name else user.username


def _summary_text(new_count: int, next_item: dict | None, tz, now) -> str:
    parts: list[str] = []
    if new_count:
        noun = plural(new_count, "новая серия", "новые серии", "новых серий")
        parts.append(f"Пока вас не было, вышло {new_count} {noun} в ваших тайтлах")
    if next_item is not None:
        airs_at = next_item["airs_at"]
        local = airs_at.astimezone(tz)
        today = now.astimezone(tz).date()
        delta = (local.date() - today).days
        if delta == 0:
            when = f"уже сегодня {day_part(airs_at, tz)}"
        elif delta == 1:
            when = f"завтра {day_part(airs_at, tz)}"
        else:
            when = when_label(airs_at, tz, now)
        clause = f"ближайшая выйдет {when}"
        parts.append(f"а {clause}" if parts else clause.capitalize())

    if not parts:
        return "Новых серий пока нет — самое время добавить тайтл по ссылке."
    return ", ".join(parts) + "."


def home(db: Session, user: User) -> dict:
    """Всё для экрана 07 одним ответом."""
    tz = resolve_tz(user)
    now = utcnow()

    list_counts = list_service.counts(db, user)
    stats = list_service.stats(db, user)
    new_episodes = list_service.new_episodes(
        db, user, limit=NEW_EPISODES_SCAN, notified_only=True
    )
    continue_watching = progress_service.continue_watching(db, user, limit=4)

    next_release = schedule_service.next_episode(db, user, scope="my")
    if next_release["item"] is None:
        # у нового аккаунта списки пусты — показываем ближайшую серию каталога,
        # иначе блок таймера выглядит сломанным
        next_release = schedule_service.next_episode(db, user, scope="all")

    items = continue_watching["items"]
    return {
        "server_time": now,
        "tz": str(tz),
        "tz_label": schedule_service.tz_label(tz, now),
        "date_label": date_header(now, tz),
        "greeting": f"С возвращением, {_greeting_name(user)}",
        "user": {
            "id": user.id,
            "username": user.username,
            "display_name": user.display_name or user.username,
            "avatar_initials": user.avatar_initials or user.username[:2].upper(),
            "plan_badge": user.plan_badge,
        },
        "summary": _summary_text(new_episodes["total"], next_release["item"], tz, now),
        "metrics": {
            "new_episodes": new_episodes["total"],
            "new_episodes_label": plural(
                new_episodes["total"], "новая серия", "новые серии", "новых серий"
            ),
            "in_progress": list_counts["watching"],
            "in_progress_label": "в процессе",
            "sources": stats["sources"],
            "sources_label": plural(stats["sources"], "источник", "источника", "источников"),
        },
        "continue_watching": {
            # крупная карточка + мелкие: композиция блока на экране 07
            "featured": items[0] if items else None,
            "items": items[1:],
            "total": continue_watching["total"],
        },
        "next_release": next_release,
        "today": schedule_service.today(db, user, scope="my"),
        "week": schedule_service.week(db, user, scope="my"),
        "missed": {
            "items": new_episodes["items"][:MISSED_LIMIT],
            "total": new_episodes["total"],
            "total_label": f"{new_episodes['total']} "
            + plural(new_episodes["total"], "новая", "новых", "новых"),
            "episode_ids": [i["episode_id"] for i in new_episodes["items"][:MISSED_LIMIT]],
        },
        "counts": list_counts,
        "stats": stats,
        "sources": list_service.sources(db, user),
    }


def landing(db: Session, user: User | None = None, *, tz_param: str | None = None) -> dict:
    """Данные гостевого лендинга: популярные тайтлы, сводка и ближайшие релизы."""
    now = utcnow()
    tz = resolve_tz(user, tz_param)

    popular_rows = db.scalars(
        select(Anime)
        .order_by(
            Anime.popularity.desc(),
            Anime.sources_count.desc(),
            Anime.rating_score.is_(None),
            Anime.rating_score.desc(),
            Anime.id,
        )
        .limit(POPULAR_LIMIT)
    ).all()

    popular = []
    for anime in popular_rows:
        meta_parts = [str(anime.season_year)] if anime.season_year else []
        meta_parts.append(list_service.KIND_LABELS.get(anime.kind, anime.kind.upper()))
        if anime.episodes_total:
            meta_parts.append(f"{anime.episodes_total} эп")
        popular.append(
            {
                "anime_id": anime.id,
                "slug": anime.slug,
                "title": anime.display_title,
                "poster_url": anime.poster_url,
                "kind": anime.kind,
                "year": anime.season_year,
                "episodes_total": anime.episodes_total,
                "meta_label": " · ".join(meta_parts),
                "rating_score": anime.rating_score,
                "rating_label": f"{anime.rating_score:g}" if anime.rating_score else "",
                "sources_count": anime.sources_count,
                "sources_label": sources_label(anime.sources_count),
            }
        )

    titles_total = db.scalar(select(func.count()).select_from(Anime)) or 0
    episodes_total = db.scalar(select(func.coalesce(func.sum(Anime.episodes_count), 0))) or 0
    sites_known = db.scalar(select(func.count()).select_from(SourceSite)) or 0
    sites_supported = (
        db.scalar(
            select(func.count())
            .select_from(SourceSite)
            .where(SourceSite.support_level.in_(("api", "profile")))
        )
        or 0
    )

    next_release = schedule_service.next_episode(db, user, tz_param=tz_param, scope="all")
    next_item = next_release["item"]

    return {
        "server_time": now,
        "tz": str(tz),
        "tz_label": schedule_service.tz_label(tz, now),
        "popular": popular,
        "summary": {
            "titles_total": titles_total,
            "titles_total_label": fmt_int(titles_total),
            "episodes_total": int(episodes_total),
            "episodes_total_label": fmt_int(int(episodes_total)),
            "sites_known": sites_known,
            "sites_supported": sites_supported,
        },
        "next_release": next_release,
        "next_release_label": relative_future(next_item["airs_at"], now) if next_item else "",
        "upcoming": schedule_service.upcoming(
            db, user, tz_param=tz_param, scope="all", limit=4
        ),
        "week": schedule_service.week(db, user, tz_param=tz_param, scope="all"),
    }
