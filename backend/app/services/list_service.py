"""Списки пользователя: табы, таблица «Мои списки», метрики профиля, история и источники."""

from __future__ import annotations

import base64
import binascii
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.errors import ApiError
from app.db.types import utcnow
from app.models import (
    Anime,
    AnimeGenre,
    AnimeSource,
    Episode,
    EpisodeEvent,
    EpisodeSource,
    Genre,
    SourceSite,
    User,
    UserAnimeList,
    WatchProgress,
)
from app.models.userdata import LIST_STATUSES
from app.security.sanitize import clean_title
from app.services.schedule_service import (
    day_label,
    fmt_int,
    minutes_label,
    plural,
    relative_past,
    resolve_tz,
    site_brief,
)

LIST_STATUS_LABELS = {
    "watching": "Смотрю",
    "planned": "Запланировано",
    "completed": "Просмотрено",
    "on_hold": "Отложено",
    "dropped": "Брошено",
}

KIND_LABELS = {
    "tv": "TV",
    "movie": "Фильм",
    "ova": "OVA",
    "ona": "ONA",
    "special": "Спешл",
    "music": "Клип",
}

SOURCE_STATUS_LABELS = {
    "synced": "Активен",
    "syncing": "Синхрон.",
    "stale": "Устарел",
    "error": "Ошибка",
    "disabled": "Отключён",
}

SORTS = ("last_watched", "updated", "added", "title", "score", "progress")

# средняя длительность серии, когда источник её не отдал — иначе метрика «Часов» пустует
FALLBACK_EPISODE_MIN = 24

MAX_PER_PAGE = 100


# --------------------------------------------------------------------------- #
# Общие помощники по записи списка
# --------------------------------------------------------------------------- #


def get_anime(db: Session, anime_id: int) -> Anime:
    anime = db.get(Anime, anime_id)
    if anime is None:
        raise ApiError(404, "anime_not_found", "Тайтл не найден")
    return anime


def get_entry(db: Session, user_id: int, anime_id: int) -> UserAnimeList | None:
    return db.scalar(
        select(UserAnimeList).where(
            UserAnimeList.user_id == user_id, UserAnimeList.anime_id == anime_id
        )
    )


def total_episodes(db: Session, anime: Anime) -> int:
    """Знаменатель прогресса «12 / 28»: план тайтла, иначе фактически известные серии."""
    if anime.episodes_total:
        return anime.episodes_total
    if anime.episodes_count:
        return anime.episodes_count
    return db.scalar(
        select(func.count()).select_from(Episode).where(Episode.anime_id == anime.id)
    ) or 0


def watched_count(db: Session, user_id: int, anime_id: int) -> int:
    return (
        db.scalar(
            select(func.count())
            .select_from(WatchProgress)
            .where(
                WatchProgress.user_id == user_id,
                WatchProgress.anime_id == anime_id,
                WatchProgress.is_watched == 1,
            )
        )
        or 0
    )


def ensure_entry(
    db: Session, user: User, anime_id: int, *, default_status: str = "watching"
) -> UserAnimeList:
    """Тайтл попадает в список сам, как только по нему появился прогресс."""
    entry = get_entry(db, user.id, anime_id)
    if entry is None:
        entry = UserAnimeList(user_id=user.id, anime_id=anime_id, status=default_status)
        db.add(entry)
        db.flush()
    return entry


def sync_watched_counters(
    db: Session, user: User, anime: Anime, *, allow_decrease: bool = False
) -> UserAnimeList:
    """Пересчитывает отметки просмотра тайтла и двигает статус списка.

    Счётчик выводится из watch_progress, а не наращивается вручную: только так отметка
    остаётся верной при смене зеркала и «Пересмотреть».

    allow_decrease защищает импортированный прогресс: у тайтла, отмеченного
    просмотренным целиком, строк watch_progress нет вовсе, и пересмотр одной серии
    не должен обнулять «28 / 28». Уменьшают счётчик только снятие отметки и сброс.
    """
    entry = ensure_entry(db, user, anime.id)
    watched = watched_count(db, user.id, anime.id)
    entry.episodes_watched = watched if allow_decrease else max(entry.episodes_watched, watched)

    last_at = db.scalar(
        select(func.max(WatchProgress.updated_at)).where(
            WatchProgress.user_id == user.id, WatchProgress.anime_id == anime.id
        )
    )
    if last_at is not None:
        entry.last_watched_at = last_at

    total = total_episodes(db, anime)
    if entry.episodes_watched and entry.status == "planned":
        entry.status = "watching"
    if total and entry.episodes_watched >= total:
        if entry.status != "dropped":
            entry.status = "completed"
            entry.completed_at = entry.completed_at or utcnow()
    elif entry.status == "completed":
        # серия снята с отметки — тайтл больше не завершён
        entry.status = "watching"
        entry.completed_at = None

    entry.updated_at = utcnow()
    return entry


def entry_state(db: Session, entry: UserAnimeList, anime: Anime) -> dict:
    """Состояние записи для кнопки «В мой список» и строки прогресса."""
    total = total_episodes(db, anime)
    percent = round(entry.episodes_watched / total * 100) if total else 0
    return {
        "anime_id": anime.id,
        "slug": anime.slug,
        "title": anime.display_title,
        "in_list": True,
        "status": entry.status,
        "status_label": LIST_STATUS_LABELS.get(entry.status, entry.status),
        "score": entry.score,
        "episodes_watched": entry.episodes_watched,
        "episodes_total": total,
        "progress_label": f"{entry.episodes_watched} / {total}" if total else str(entry.episodes_watched),
        "percent": min(100, percent),
        "notify_new_episodes": bool(entry.notify_new_episodes),
        "preferred_site_id": entry.preferred_site_id,
        "preferred_audio_label": entry.preferred_audio_label,
        "is_favorite": bool(entry.is_favorite),
        "added_at": entry.added_at,
        "updated_at": entry.updated_at,
        "completed_at": entry.completed_at,
        "last_watched_at": entry.last_watched_at,
    }


# --------------------------------------------------------------------------- #
# Табы и таблица
# --------------------------------------------------------------------------- #


def counts(db: Session, user: User) -> dict:
    rows = db.execute(
        select(UserAnimeList.status, func.count())
        .where(UserAnimeList.user_id == user.id)
        .group_by(UserAnimeList.status)
    ).all()
    result = {status: 0 for status in LIST_STATUSES}
    for status, count in rows:
        if status in result:
            result[status] = count
    result["total"] = sum(result[status] for status in LIST_STATUSES)
    return result


def _sources_by_anime(db: Session, anime_ids: list[int]) -> dict[int, list[dict]]:
    if not anime_ids:
        return {}
    rows = db.execute(
        select(AnimeSource.anime_id, SourceSite)
        .join(SourceSite, SourceSite.id == AnimeSource.site_id)
        .where(AnimeSource.anime_id.in_(anime_ids))
        .order_by(AnimeSource.anime_id, AnimeSource.created_at, AnimeSource.id)
    ).all()
    result: dict[int, list[dict]] = {}
    for anime_id, site in rows:
        bucket = result.setdefault(anime_id, [])
        if all(existing["id"] != site.id for existing in bucket):
            bucket.append(site_brief(site))
    return result


def _genre_by_anime(db: Session, anime_ids: list[int]) -> dict[int, str]:
    """Первый жанр тайтла — правая часть подписи «TV · 2024 · Фэнтези»."""
    if not anime_ids:
        return {}
    rows = db.execute(
        select(AnimeGenre.anime_id, Genre.name_ru)
        .join(Genre, Genre.id == AnimeGenre.genre_id)
        .where(AnimeGenre.anime_id.in_(anime_ids))
        .order_by(AnimeGenre.anime_id, AnimeGenre.is_primary.desc(), AnimeGenre.rank, Genre.id)
    ).all()
    result: dict[int, str] = {}
    for anime_id, name in rows:
        result.setdefault(anime_id, name)
    return result


def rows(
    db: Session,
    user: User,
    *,
    status: str | None = None,
    q: str | None = None,
    sort: str | None = None,
    page: int = 1,
    per_page: int | None = None,
) -> dict:
    """Строки таблицы «Мои списки» с пагинацией и человекочитаемыми подписями."""
    if status is not None and status not in LIST_STATUSES:
        raise ApiError(
            422, "invalid_status", "Неизвестный статус списка", fields={"status": "неизвестный статус"}
        )
    sort = sort or str(user.settings.get("list_sort") or "last_watched")
    if sort not in SORTS:
        raise ApiError(422, "invalid_sort", "Неизвестная сортировка", fields={"sort": "неизвестная сортировка"})

    page = max(1, page)
    if per_page is None:
        per_page = int(user.settings.get("per_page") or 12)
    per_page = max(1, min(per_page, MAX_PER_PAGE))

    stmt = (
        select(UserAnimeList, Anime)
        .join(Anime, Anime.id == UserAnimeList.anime_id)
        .where(UserAnimeList.user_id == user.id)
    )
    if status:
        stmt = stmt.where(UserAnimeList.status == status)
    if q:
        needle = f"%{clean_title(q).lower()}%"
        stmt = stmt.where(
            or_(
                func.lower(Anime.title_ru).like(needle),
                func.lower(Anime.title_romaji).like(needle),
                func.lower(Anime.title_en).like(needle),
                func.lower(Anime.title_norm).like(needle),
            )
        )

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0

    if sort == "last_watched":
        # SQLite сортирует NULL первыми — пустые строки должны уезжать вниз
        stmt = stmt.order_by(
            UserAnimeList.last_watched_at.is_(None),
            UserAnimeList.last_watched_at.desc(),
            UserAnimeList.id.desc(),
        )
    elif sort == "updated":
        stmt = stmt.order_by(UserAnimeList.updated_at.desc(), UserAnimeList.id.desc())
    elif sort == "added":
        stmt = stmt.order_by(UserAnimeList.added_at.desc(), UserAnimeList.id.desc())
    elif sort == "title":
        stmt = stmt.order_by(Anime.title_norm, Anime.id)
    elif sort == "score":
        stmt = stmt.order_by(
            UserAnimeList.score.is_(None), UserAnimeList.score.desc(), UserAnimeList.id.desc()
        )
    else:  # progress
        stmt = stmt.order_by(UserAnimeList.episodes_watched.desc(), UserAnimeList.id.desc())

    page_rows = db.execute(stmt.limit(per_page).offset((page - 1) * per_page)).all()
    anime_ids = [anime.id for _, anime in page_rows]
    sources = _sources_by_anime(db, anime_ids)
    genres = _genre_by_anime(db, anime_ids)
    now = utcnow()

    items: list[dict] = []
    for entry, anime in page_rows:
        total_eps = total_episodes(db, anime)
        percent = min(100, round(entry.episodes_watched / total_eps * 100)) if total_eps else 0
        site_list = sources.get(anime.id, [])
        genre = genres.get(anime.id, "")
        meta_parts = [KIND_LABELS.get(anime.kind, anime.kind.upper())]
        if anime.season_year:
            meta_parts.append(str(anime.season_year))
        if genre:
            meta_parts.append(genre)

        items.append(
            {
                "anime_id": anime.id,
                "slug": anime.slug,
                "title": anime.display_title,
                "poster_url": anime.poster_url,
                "kind": anime.kind,
                "kind_label": KIND_LABELS.get(anime.kind, anime.kind.upper()),
                "year": anime.season_year,
                "genre": genre,
                "meta_label": " · ".join(meta_parts),
                "status": entry.status,
                "status_label": LIST_STATUS_LABELS.get(entry.status, entry.status),
                "episodes_watched": entry.episodes_watched,
                "episodes_total": total_eps,
                "progress_label": f"{entry.episodes_watched} / {total_eps}"
                if total_eps
                else str(entry.episodes_watched),
                "percent": percent,
                "percent_label": f"{percent}%",
                "sources": site_list,
                "sources_count": len(site_list),
                # в таблице печатается первый источник, остальные сворачиваются в «+3»
                "source_label": site_list[0]["name"] if site_list else "",
                "sources_extra": max(0, len(site_list) - 1),
                "sources_extra_label": f"+{len(site_list) - 1}" if len(site_list) > 1 else "",
                "score": entry.score,
                "score_label": f"{entry.score:g}" if entry.score is not None else "",
                "updated_at": entry.updated_at,
                "last_watched_at": entry.last_watched_at,
                "updated_label": relative_past(entry.last_watched_at or entry.updated_at, now),
                "notify_new_episodes": bool(entry.notify_new_episodes),
                "is_favorite": bool(entry.is_favorite),
            }
        )

    shown = (page - 1) * per_page + len(items)
    noun = plural(total, "тайтла", "тайтлов", "тайтлов")
    summary = f"Показано {shown} из {total} {noun}"
    if status:
        summary += f" в списке «{LIST_STATUS_LABELS[status]}»"

    return {
        "items": items,
        "total": total,
        "page": page,
        "per_page": per_page,
        "pages": max(1, -(-total // per_page)),
        "has_more": shown < total,
        "status": status,
        "sort": sort,
        "q": q or "",
        "summary_label": summary,
    }


# --------------------------------------------------------------------------- #
# Изменение записи
# --------------------------------------------------------------------------- #


def upsert(db: Session, user: User, anime_id: int, payload: Any) -> dict:
    """Создаёт или правит запись списка.

    status необязателен: при первом добавлении тайтл уходит в «Смотрю», если по нему
    уже есть прогресс, и в «Запланировано», если нет.
    """
    anime = get_anime(db, anime_id)
    entry = get_entry(db, user.id, anime_id)
    fields = payload.model_fields_set
    created = entry is None

    if entry is None:
        watched = watched_count(db, user.id, anime_id)
        has_progress = bool(watched) or bool(payload.episodes_watched)
        if not has_progress:
            has_progress = bool(
                db.scalar(
                    select(WatchProgress.id).where(
                        WatchProgress.user_id == user.id, WatchProgress.anime_id == anime_id
                    )
                )
            )
        default = payload.status or ("watching" if has_progress else "planned")
        entry = UserAnimeList(user_id=user.id, anime_id=anime_id, status=default)
        db.add(entry)
        db.flush()
        entry.episodes_watched = watched

    if payload.status is not None:
        entry.status = payload.status
        if payload.status == "completed":
            entry.completed_at = entry.completed_at or utcnow()
            if "episodes_watched" not in fields:
                # «Просмотрено» без явного числа означает, что пройден весь тайтл
                entry.episodes_watched = total_episodes(db, anime) or entry.episodes_watched
        else:
            entry.completed_at = None

    if "score" in fields:
        entry.score = payload.score
    if "episodes_watched" in fields and payload.episodes_watched is not None:
        entry.episodes_watched = payload.episodes_watched
    if "notify_new_episodes" in fields and payload.notify_new_episodes is not None:
        entry.notify_new_episodes = int(payload.notify_new_episodes)
    if "preferred_site_id" in fields:
        if payload.preferred_site_id is not None and db.get(SourceSite, payload.preferred_site_id) is None:
            raise ApiError(
                422,
                "site_not_found",
                "Такого источника нет",
                fields={"preferred_site_id": "неизвестный источник"},
            )
        entry.preferred_site_id = payload.preferred_site_id
    if "preferred_audio_label" in fields:
        entry.preferred_audio_label = clean_title(payload.preferred_audio_label)[:80]

    entry.updated_at = utcnow()
    db.flush()

    state = entry_state(db, entry, anime)
    state["created"] = created
    return state


def remove(db: Session, user: User, anime_id: int) -> dict:
    """Убирает тайтл из списка. Прогресс просмотра остаётся — при возврате он на месте."""
    entry = get_entry(db, user.id, anime_id)
    if entry is None:
        raise ApiError(404, "list_entry_not_found", "Тайтл не в вашем списке")
    db.delete(entry)
    db.flush()
    return {"anime_id": anime_id, "in_list": False, "removed": True, "counts": counts(db, user)}


# --------------------------------------------------------------------------- #
# Метрики профиля
# --------------------------------------------------------------------------- #


def stats(db: Session, user: User) -> dict:
    """Пять метрик шапки профиля: тайтлы, серии, часы, источники, средняя оценка."""
    titles = (
        db.scalar(
            select(func.count()).select_from(UserAnimeList).where(UserAnimeList.user_id == user.id)
        )
        or 0
    )
    episodes = (
        db.scalar(
            select(func.coalesce(func.sum(UserAnimeList.episodes_watched), 0)).where(
                UserAnimeList.user_id == user.id
            )
        )
        or 0
    )
    # часы считаем по длительности серии тайтла: у аниме она стабильна, а точных
    # длительностей каждой серии источники почти никогда не дают
    minutes = (
        db.scalar(
            select(
                func.coalesce(
                    func.sum(
                        UserAnimeList.episodes_watched
                        * func.coalesce(Anime.duration_min, FALLBACK_EPISODE_MIN)
                    ),
                    0,
                )
            )
            .select_from(UserAnimeList)
            .join(Anime, Anime.id == UserAnimeList.anime_id)
            .where(UserAnimeList.user_id == user.id)
        )
        or 0
    )
    sources = (
        db.scalar(
            select(func.count(func.distinct(AnimeSource.site_id))).where(
                AnimeSource.added_by_user_id == user.id
            )
        )
        or 0
    )
    avg_score = db.scalar(
        select(func.avg(UserAnimeList.score)).where(
            UserAnimeList.user_id == user.id, UserAnimeList.score.is_not(None)
        )
    )

    hours = int(minutes // 60)
    return {
        "titles": titles,
        "titles_label": fmt_int(titles),
        "episodes_watched": int(episodes),
        "episodes_watched_label": fmt_int(int(episodes)),
        "hours": hours,
        "hours_label": fmt_int(hours),
        "sources": sources,
        "sources_label": fmt_int(sources),
        "avg_score": round(float(avg_score), 1) if avg_score is not None else None,
        "avg_score_label": f"{round(float(avg_score), 1):g}" if avg_score is not None else "—",
    }


# --------------------------------------------------------------------------- #
# История просмотра (курсор)
# --------------------------------------------------------------------------- #


def _encode_cursor(dt: datetime, row_id: int) -> str:
    raw = f"{int(dt.timestamp() * 1_000_000)}:{row_id}".encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _decode_cursor(cursor: str) -> tuple[datetime, int]:
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        micros, _, row_id = base64.urlsafe_b64decode(padded.encode()).decode().partition(":")
        return datetime.fromtimestamp(int(micros) / 1_000_000, tz=timezone.utc), int(row_id)
    except (ValueError, binascii.Error, UnicodeDecodeError) as exc:
        raise ApiError(
            422, "invalid_cursor", "Некорректный курсор", fields={"cursor": "некорректный курсор"}
        ) from exc


def history(db: Session, user: User, *, cursor: str | None = None, limit: int = 20) -> dict:
    """Курсорная лента «Последняя активность» по watch_progress."""
    limit = max(1, min(limit, 100))
    tz = resolve_tz(user)
    now = utcnow()

    stmt = (
        select(WatchProgress, Episode, Anime)
        .join(Episode, Episode.id == WatchProgress.episode_id)
        .join(Anime, Anime.id == WatchProgress.anime_id)
        .where(WatchProgress.user_id == user.id)
        .order_by(WatchProgress.updated_at.desc(), WatchProgress.id.desc())
    )
    if cursor:
        at, row_id = _decode_cursor(cursor)
        stmt = stmt.where(
            or_(
                WatchProgress.updated_at < at,
                (WatchProgress.updated_at == at) & (WatchProgress.id < row_id),
            )
        )

    fetched = db.execute(stmt.limit(limit + 1)).all()
    has_more = len(fetched) > limit
    fetched = fetched[:limit]

    sites = {s.id: s for s in db.scalars(select(SourceSite)).all()}
    items: list[dict] = []
    for progress, episode, anime in fetched:
        site = sites.get(progress.last_site_id or -1)
        items.append(
            {
                "episode_id": episode.id,
                "anime_id": anime.id,
                "slug": anime.slug,
                "title": anime.display_title,
                "poster_url": anime.poster_url,
                "episode_number": episode.number,
                "episode_display": episode.display_number,
                "episode_title": episode.title_ru or episode.title_romaji or episode.title_en,
                "action_label": f"Просмотрена серия {episode.display_number}"
                if progress.is_watched
                else f"Остановились на серии {episode.display_number}",
                "site_name": site.name if site else "",
                "source_label": f"{anime.display_title} · {site.name}" if site else anime.display_title,
                "audio_label": progress.audio_label,
                "percent": round(progress.percent),
                "position_sec": progress.position_sec,
                "is_watched": bool(progress.is_watched),
                "updated_at": progress.updated_at,
                "when_label": relative_past(progress.updated_at, now),
                "day_label": day_label(progress.updated_at, tz, now),
            }
        )

    next_cursor = None
    if has_more and fetched:
        last_progress = fetched[-1][0]
        next_cursor = _encode_cursor(last_progress.updated_at, last_progress.id)

    return {"items": items, "has_more": has_more, "next_cursor": next_cursor, "limit": limit}


# --------------------------------------------------------------------------- #
# Новые серии
# --------------------------------------------------------------------------- #


def new_episodes(
    db: Session,
    user: User,
    *,
    limit: int = 20,
    notified_only: bool = False,
    unwatched_only: bool = True,
) -> dict:
    """Новые серии в тайтлах пользователя — блоки «Новые серии» и «Вышло, пока вас не было»."""
    limit = max(1, min(limit, 50))
    tz = resolve_tz(user)
    now = utcnow()

    listed = select(UserAnimeList.anime_id).where(
        UserAnimeList.user_id == user.id, UserAnimeList.status != "dropped"
    )
    if notified_only:
        listed = listed.where(UserAnimeList.notify_new_episodes == 1)

    stmt = (
        select(EpisodeEvent, Episode, Anime)
        .join(Episode, Episode.id == EpisodeEvent.episode_id)
        .join(Anime, Anime.id == EpisodeEvent.anime_id)
        .where(EpisodeEvent.kind == "new_episode", EpisodeEvent.anime_id.in_(listed))
        .order_by(EpisodeEvent.created_at.desc(), EpisodeEvent.id.desc())
    )
    if unwatched_only:
        watched = select(WatchProgress.episode_id).where(
            WatchProgress.user_id == user.id, WatchProgress.is_watched == 1
        )
        stmt = stmt.where(Episode.id.not_in(watched))

    fetched = db.execute(stmt.limit(limit * 3)).all()

    # один и тот же выпуск может прийти событием от нескольких источников
    unique: dict[int, tuple[Any, Episode, Anime]] = {}
    for event, episode, anime in fetched:
        unique.setdefault(episode.id, (event, episode, anime))
    selected = list(unique.values())[:limit]

    episode_ids = [episode.id for _, episode, _ in selected]
    mirrors: dict[int, list[dict]] = {}
    if episode_ids:
        rows_ = db.execute(
            select(EpisodeSource.episode_id, SourceSite)
            .join(SourceSite, SourceSite.id == EpisodeSource.site_id)
            .where(EpisodeSource.episode_id.in_(episode_ids))
            .order_by(EpisodeSource.episode_id, EpisodeSource.priority, EpisodeSource.id)
        ).all()
        for episode_id, site in rows_:
            bucket = mirrors.setdefault(episode_id, [])
            if all(existing["id"] != site.id for existing in bucket):
                bucket.append(site_brief(site))

    items: list[dict] = []
    for event, episode, anime in selected:
        sites = mirrors.get(episode.id, [])
        duration = episode.duration_sec or ((anime.duration_min or 0) * 60)
        items.append(
            {
                "event_id": event.id,
                "episode_id": episode.id,
                "anime_id": anime.id,
                "slug": anime.slug,
                "title": anime.display_title,
                "poster_url": anime.poster_url,
                "episode_number": episode.number,
                "episode_label": f"EP {episode.display_number}",
                "episode_title": episode.title_ru or episode.title_romaji or episode.title_en,
                "headline": (
                    f"{episode.title_ru} · {anime.display_title}"
                    if episode.title_ru
                    else anime.display_title
                ),
                "duration_label": minutes_label(duration),
                "sites": sites,
                "sources_count": len(sites),
                "created_at": event.created_at,
                "when_label": day_label(event.created_at, tz, now),
            }
        )

    return {
        "items": items,
        "total": len(items),
        "total_label": f"{len(items)} {plural(len(items), 'новая', 'новых', 'новых')}",
        "episode_ids": episode_ids,
    }


# --------------------------------------------------------------------------- #
# Подключённые источники
# --------------------------------------------------------------------------- #


def sources(db: Session, user: User) -> dict:
    """Сайты, которые пользователь подключил сам, со счётчиками и состоянием синхронизации."""
    now = utcnow()
    rows_ = db.execute(
        select(AnimeSource, SourceSite)
        .join(SourceSite, SourceSite.id == AnimeSource.site_id)
        .where(AnimeSource.added_by_user_id == user.id)
    ).all()

    grouped: dict[int, dict] = {}
    for source, site in rows_:
        bucket = grouped.setdefault(
            site.id,
            {
                **site_brief(site),
                "titles_count": 0,
                "episodes_count": 0,
                "provides_video": bool(site.provides_video),
                "provides_episodes": bool(site.provides_episodes),
                "statuses": set(),
                "last_synced_at": None,
                "error_message": "",
            },
        )
        bucket["titles_count"] += 1
        bucket["episodes_count"] += source.episodes_found
        bucket["statuses"].add(source.status)
        if source.last_synced_at and (
            bucket["last_synced_at"] is None or source.last_synced_at > bucket["last_synced_at"]
        ):
            bucket["last_synced_at"] = source.last_synced_at
        if source.status == "error" and source.error_message and not bucket["error_message"]:
            bucket["error_message"] = source.error_message

    items: list[dict] = []
    for bucket in grouped.values():
        statuses: set[str] = bucket.pop("statuses")
        # состояние сайта определяет худшая из его привязок: ошибка важнее «активен»
        if "error" in statuses:
            status = "error"
        elif "syncing" in statuses:
            status = "syncing"
        elif "stale" in statuses:
            status = "stale"
        elif "synced" in statuses:
            status = "synced"
        else:
            status = "disabled"

        titles = bucket["titles_count"]
        episodes = bucket["episodes_count"]
        titles_label = f"{fmt_int(titles)} {plural(titles, 'тайтл', 'тайтла', 'тайтлов')}"
        if bucket["provides_episodes"] or episodes:
            episodes_part = f"{fmt_int(episodes)} {plural(episodes, 'серия', 'серии', 'серий')}"
        else:
            episodes_part = "метаданные"

        if status == "syncing":
            last_label = "идёт сейчас"
        elif status == "error":
            last_label = bucket["error_message"] or "источник недоступен"
        else:
            last_label = relative_past(bucket["last_synced_at"], now) if bucket["last_synced_at"] else "ещё не синхронизирован"

        items.append(
            {
                **bucket,
                "status": status,
                "status_label": SOURCE_STATUS_LABELS.get(status, status),
                "counts_label": f"{titles_label} · {episodes_part}",
                "last_label": last_label,
            }
        )

    items.sort(key=lambda i: (-i["titles_count"], i["name"]))
    total = len(items)
    return {
        "items": items,
        "total": total,
        "total_label": f"{total} подключено",
        "titles_total": sum(i["titles_count"] for i in items),
        "episodes_total": sum(i["episodes_count"] for i in items),
    }
