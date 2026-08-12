"""Единый прогресс просмотра.

Позиция привязана к канонической серии (user_id, episode_id), а не к зеркалу: смена
озвучки или сайта не создаёт вторую отметку и не теряет секунду, на которой остановились.
Это дословное обещание блока «Сменили озвучку — прогресс остался», поэтому все операции
здесь работают с одной строкой watch_progress на серию.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.api.errors import ApiError
from app.db.types import utcnow
from app.models import (
    Anime,
    Episode,
    EpisodeSource,
    SourceSite,
    User,
    UserAnimeList,
    WatchProgress,
)
from app.security.sanitize import clean_title
from app.services import list_service
from app.services.anime_service import WATCHED_THRESHOLD_PCT
from app.services.schedule_service import (
    clock_label,
    hhmm,
    minutes_label,
    plural,
    relative_past,
    resolve_tz,
    site_brief,
)

# планка «серия просмотрена» одна на весь бэкенд, определена в anime_service
WATCHED_PERCENT = WATCHED_THRESHOLD_PCT
# плеер шлёт позицию каждые несколько секунд; чаще этого в базу писать нечего
THROTTLE_SEC = 10.0
# перемотку сохраняем сразу, не дожидаясь окна троттлинга
SEEK_JUMP_SEC = 60
BULK_LIMIT = 500


def _get_episode(db: Session, episode_id: int) -> tuple[Episode, Anime]:
    episode = db.get(Episode, episode_id)
    if episode is None:
        raise ApiError(404, "episode_not_found", "Серия не найдена")
    anime = db.get(Anime, episode.anime_id)
    if anime is None:
        raise ApiError(404, "anime_not_found", "Тайтл не найден")
    return episode, anime


def _get_progress(db: Session, user_id: int, episode_id: int) -> WatchProgress | None:
    return db.scalar(
        select(WatchProgress).where(
            WatchProgress.user_id == user_id, WatchProgress.episode_id == episode_id
        )
    )


def _percent(position_sec: int, duration_sec: int | None) -> float:
    if not duration_sec:
        return 0.0
    return round(min(100.0, max(0.0, position_sec / duration_sec * 100)), 2)


def _mirror(db: Session, episode: Episode, mirror_id: int | None) -> EpisodeSource | None:
    if mirror_id is None:
        return None
    mirror = db.get(EpisodeSource, mirror_id)
    if mirror is None or mirror.episode_id != episode.id:
        raise ApiError(
            422,
            "mirror_not_found",
            "Это зеркало не относится к серии",
            fields={"mirror_id": "зеркало не найдено"},
        )
    return mirror


def save_position(db: Session, user: User, episode_id: int, payload: Any) -> dict:
    """Сохраняет позицию плеера.

    Ответ всегда содержит эффективные saved_at и percent — даже когда запись пропущена
    троттлингом: подпись «Прогресс сохранён · 12:34» обязана оставаться живой.
    """
    episode, anime = _get_episode(db, episode_id)
    mirror = _mirror(db, episode, payload.mirror_id)
    tz = resolve_tz(user)
    now = utcnow()

    progress = _get_progress(db, user.id, episode_id)
    duration = payload.duration_sec or episode.duration_sec
    if progress is not None and not duration:
        duration = progress.duration_sec

    position = payload.position_sec
    if duration:
        position = min(position, duration)
    percent = _percent(position, duration)

    quality = clean_title(payload.quality)[:8] if payload.quality else ""
    audio = clean_title(payload.audio_label)[:80] if payload.audio_label else ""
    if mirror is not None:
        quality = quality or mirror.quality_max
        audio = audio or mirror.audio_label

    if progress is None:
        progress = WatchProgress(
            user_id=user.id,
            episode_id=episode.id,
            anime_id=anime.id,
            created_at=now,
        )
        db.add(progress)
        should_write = True
    else:
        elapsed = (now - progress.updated_at).total_seconds()
        mirror_changed = mirror is not None and mirror.id != progress.last_episode_source_id
        crosses_watched = percent >= WATCHED_PERCENT and not progress.is_watched
        seeked = abs(position - progress.position_sec) >= SEEK_JUMP_SEC
        should_write = (
            elapsed >= THROTTLE_SEC
            or mirror_changed
            or crosses_watched
            or seeked
            or (quality and quality != progress.quality)
            or (audio and audio != progress.audio_label)
        )

    if not should_write:
        entry = list_service.get_entry(db, user.id, anime.id)
        return _save_out(
            progress, episode, tz, now, skipped=True, entry=entry, db=db, anime=anime
        )

    progress.position_sec = position
    progress.duration_sec = duration
    progress.percent = percent
    if quality:
        progress.quality = quality
    if audio:
        progress.audio_label = audio
    if mirror is not None:
        progress.last_episode_source_id = mirror.id
        progress.last_site_id = mirror.site_id
    progress.updated_at = now

    # автоотметка: дошли до 90% — серия просмотрена, список подтягивается сам
    if percent >= WATCHED_PERCENT and not progress.is_watched:
        progress.is_watched = 1
        progress.watched_at = now

    db.flush()
    entry = list_service.sync_watched_counters(db, user, anime)
    db.flush()
    return _save_out(progress, episode, tz, now, skipped=False, entry=entry, db=db, anime=anime)


def _save_out(
    progress: WatchProgress,
    episode: Episode,
    tz: ZoneInfo,
    now: datetime,
    *,
    skipped: bool,
    entry: UserAnimeList | None,
    db: Session,
    anime: Anime,
) -> dict:
    remaining = 0
    if progress.duration_sec:
        remaining = max(0, progress.duration_sec - progress.position_sec)
    return {
        "episode_id": progress.episode_id,
        "anime_id": progress.anime_id,
        "episode_number": episode.number,
        "position_sec": progress.position_sec,
        "position_label": clock_label(progress.position_sec),
        "duration_sec": progress.duration_sec,
        "percent": round(progress.percent, 2),
        "is_watched": bool(progress.is_watched),
        "skipped": skipped,
        "saved_at": progress.updated_at,
        # подпись «Прогресс сохранён · 12:34» — время последней настоящей записи
        "saved_at_label": hhmm(progress.updated_at, tz),
        "server_time": now,
        "remaining_sec": remaining,
        "remaining_label": f"осталось {minutes_label(remaining)}" if remaining else "",
        "episodes_watched": entry.episodes_watched if entry else 0,
        "episodes_total": list_service.total_episodes(db, anime),
        "list_status": entry.status if entry else None,
    }


def set_watched(db: Session, user: User, episode_id: int, watched: bool) -> dict:
    """Отметка «просмотрено» руками. Одна отметка на все источники сразу."""
    episode, anime = _get_episode(db, episode_id)
    now = utcnow()
    progress = _get_progress(db, user.id, episode_id)

    if progress is None:
        progress = WatchProgress(
            user_id=user.id,
            episode_id=episode.id,
            anime_id=anime.id,
            duration_sec=episode.duration_sec,
            created_at=now,
        )
        db.add(progress)

    if watched:
        progress.is_watched = 1
        progress.watched_at = now
        progress.percent = 100.0
    else:
        progress.is_watched = 0
        progress.watched_at = None
        progress.percent = _percent(progress.position_sec, progress.duration_sec)
    progress.updated_at = now

    db.flush()
    # снятие отметки — единственный случай, когда счётчик тайтла имеет право уменьшиться
    entry = list_service.sync_watched_counters(db, user, anime, allow_decrease=not watched)
    db.flush()

    state = list_service.entry_state(db, entry, anime)
    state["episode_id"] = episode.id
    state["is_watched"] = bool(progress.is_watched)
    return state


def reset(db: Session, user: User, episode_id: int) -> dict:
    """«Пересмотреть»: отметка и позиция стираются, счётчики списка пересчитываются."""
    episode, anime = _get_episode(db, episode_id)
    progress = _get_progress(db, user.id, episode_id)
    if progress is None:
        raise ApiError(404, "progress_not_found", "По этой серии нет отметки просмотра")

    db.delete(progress)
    db.flush()
    entry = list_service.sync_watched_counters(db, user, anime, allow_decrease=True)
    db.flush()

    state = list_service.entry_state(db, entry, anime)
    state["episode_id"] = episode.id
    state["is_watched"] = False
    state["reset"] = True
    return state


def _bulk_episode_ids(db: Session, payload: Any) -> list[int]:
    if payload.episode_ids:
        ids = list(dict.fromkeys(payload.episode_ids))[:BULK_LIMIT]
        found = set(db.scalars(select(Episode.id).where(Episode.id.in_(ids))).all())
        missing = [i for i in ids if i not in found]
        if missing:
            raise ApiError(
                404,
                "episode_not_found",
                "Часть серий не найдена",
                extra={"missing_episode_ids": missing[:20]},
            )
        return ids

    stmt = select(Episode.id).where(Episode.anime_id == payload.anime_id)
    scope = payload.scope or "regular"
    if scope == "regular":
        stmt = stmt.where(Episode.category == "regular")
    elif scope == "aired":
        stmt = stmt.where(Episode.aired_at.is_not(None), Episode.aired_at <= utcnow())
    if payload.up_to_number is not None:
        stmt = stmt.where(Episode.number <= payload.up_to_number)
    stmt = stmt.order_by(Episode.number, Episode.sub_number).limit(BULK_LIMIT)
    return list(db.scalars(stmt).all())


def bulk_watched(db: Session, user: User, payload: Any) -> dict:
    """Массовая отметка: «просмотрел всё до серии N» и обратная операция."""
    if payload.anime_id is not None:
        list_service.get_anime(db, payload.anime_id)

    episode_ids = _bulk_episode_ids(db, payload)
    if not episode_ids:
        return {"updated": 0, "episode_ids": [], "watched": payload.watched, "titles": []}

    now = utcnow()
    episodes = {
        e.id: e for e in db.scalars(select(Episode).where(Episode.id.in_(episode_ids))).all()
    }
    existing = {
        p.episode_id: p
        for p in db.scalars(
            select(WatchProgress).where(
                WatchProgress.user_id == user.id, WatchProgress.episode_id.in_(episode_ids)
            )
        ).all()
    }

    touched: set[int] = set()
    updated = 0
    for episode_id in episode_ids:
        episode = episodes[episode_id]
        progress = existing.get(episode_id)
        if progress is None:
            if not payload.watched:
                continue  # снимать нечего
            progress = WatchProgress(
                user_id=user.id,
                episode_id=episode_id,
                anime_id=episode.anime_id,
                duration_sec=episode.duration_sec,
                created_at=now,
            )
            db.add(progress)

        if payload.watched:
            progress.is_watched = 1
            progress.watched_at = now
            progress.percent = 100.0
        else:
            progress.is_watched = 0
            progress.watched_at = None
            progress.percent = _percent(progress.position_sec, progress.duration_sec)
        progress.updated_at = now
        touched.add(episode.anime_id)
        updated += 1

    db.flush()
    titles = []
    for anime_id in touched:
        anime = db.get(Anime, anime_id)
        if anime is None:
            continue
        entry = list_service.sync_watched_counters(
            db, user, anime, allow_decrease=not payload.watched
        )
        titles.append(list_service.entry_state(db, entry, anime))
    db.flush()

    return {
        "updated": updated,
        # список возвращается целиком: по нему клиент делает «отменить»
        "episode_ids": episode_ids,
        "watched": payload.watched,
        "titles": titles,
    }


def _next_episode(db: Session, episode: Episode) -> Episode | None:
    """Следующая серия того же сезона: карточка «Продолжить» ведёт вперёд, а не назад."""
    return db.scalar(
        select(Episode)
        .where(
            Episode.anime_id == episode.anime_id,
            Episode.season_no == episode.season_no,
            Episode.category == episode.category,
            or_(
                Episode.number > episode.number,
                and_(
                    Episode.number == episode.number,
                    Episode.sub_number > episode.sub_number,
                ),
            ),
        )
        .order_by(Episode.number, Episode.sub_number)
        .limit(1)
    )


def continue_watching(db: Session, user: User, *, limit: int = 4) -> dict:
    """Карточки «Продолжить просмотр»: по одной на тайтл, с местом, где остановились."""
    limit = max(1, min(limit, 20))
    tz = resolve_tz(user)
    now = utcnow()

    # по одной — самой свежей — строке прогресса на тайтл
    latest = (
        select(
            WatchProgress.anime_id.label("anime_id"),
            func.max(WatchProgress.updated_at).label("last_at"),
        )
        .where(WatchProgress.user_id == user.id)
        .group_by(WatchProgress.anime_id)
        .order_by(func.max(WatchProgress.updated_at).desc())
        .limit(limit * 3)
        .subquery()
    )
    rows = db.execute(
        select(WatchProgress, Episode, Anime)
        .join(
            latest,
            and_(
                latest.c.anime_id == WatchProgress.anime_id,
                latest.c.last_at == WatchProgress.updated_at,
            ),
        )
        .join(Episode, Episode.id == WatchProgress.episode_id)
        .join(Anime, Anime.id == WatchProgress.anime_id)
        .where(WatchProgress.user_id == user.id)
        .order_by(WatchProgress.updated_at.desc(), WatchProgress.id.desc())
    ).all()

    anime_ids = {anime.id for _, _, anime in rows}
    entries = {
        e.anime_id: e
        for e in db.scalars(
            select(UserAnimeList).where(
                UserAnimeList.user_id == user.id, UserAnimeList.anime_id.in_(anime_ids or {-1})
            )
        ).all()
    }
    sites = {s.id: s for s in db.scalars(select(SourceSite)).all()}

    items: list[dict] = []
    seen: set[int] = set()
    for progress, episode, anime in rows:
        if anime.id in seen:
            continue
        seen.add(anime.id)
        entry = entries.get(anime.id)
        if entry is not None and entry.status == "dropped":
            continue

        target = episode
        position = progress.position_sec
        duration = progress.duration_sec or episode.duration_sec
        if progress.is_watched:
            nxt = _next_episode(db, episode)
            if nxt is None:
                continue  # тайтл досмотрен — продолжать нечего
            target = nxt
            position = 0
            duration = nxt.duration_sec or progress.duration_sec

        total = list_service.total_episodes(db, anime)
        percent = round(_percent(position, duration))
        remaining = max(0, (duration or 0) - position)
        site = sites.get(progress.last_site_id or -1)
        source_label = site.name if site else ""
        if source_label and progress.audio_label:
            source_label = f"{site.name} · {progress.audio_label}"

        items.append(
            {
                "anime_id": anime.id,
                "slug": anime.slug,
                "title": anime.display_title,
                "poster_url": anime.poster_url,
                "backdrop_url": anime.backdrop_url,
                "episode_id": target.id,
                "episode_number": target.number,
                "episode_display": target.display_number,
                "episode_title": target.title_ru or target.title_romaji or target.title_en,
                "episodes_total": total,
                "episode_label": f"Серия {target.display_number} из {total}"
                if total
                else f"Серия {target.display_number}",
                "short_label": f"EP {target.display_number} / {total}"
                if total
                else f"EP {target.display_number}",
                "position_sec": position,
                "position_label": clock_label(position),
                "resume_label": f"Продолжить с {clock_label(position)}"
                if position
                else "Смотреть",
                "stopped_label": f"остановились на {clock_label(position)}" if position else "",
                "duration_sec": duration,
                "percent": percent,
                "percent_label": f"{percent}% серии",
                "remaining_sec": remaining,
                "remaining_label": f"осталось {minutes_label(remaining)}" if remaining else "",
                "site": site_brief(site) if site else None,
                "site_name": site.name if site else "",
                "audio_label": progress.audio_label,
                "quality": progress.quality,
                "source_label": source_label,
                "watched_at": progress.updated_at,
                "when_label": relative_past(progress.updated_at, now),
                "list_status": entry.status if entry else None,
            }
        )
        if len(items) >= limit:
            break

    return {
        "items": items,
        "total": len(items),
        "total_label": f"{len(items)} {plural(len(items), 'тайтл', 'тайтла', 'тайтлов')}",
        "tz": str(tz),
        "server_time": now,
    }
