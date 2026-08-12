"""Списки пользователя: табы, таблица «Мои списки», метрики профиля, история, источники."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Path, Query

from app.api.deps import CsrfProtected, CurrentUser, DbSession
from app.schemas.lists import ListSort, ListStatus, ListUpsertRequest, MarkNewEpisodesRequest
from app.schemas.progress import BulkWatchedRequest
from app.services import list_service, progress_service

router = APIRouter(prefix="/me", tags=["lists"])

AnimeId = Annotated[int, Path(ge=1)]


@router.get("/lists/counts")
def list_counts(db: DbSession, user: CurrentUser) -> dict:
    """Цифры на табах «Смотрю · Запланировано · Просмотрено · Отложено · Брошено»."""
    return list_service.counts(db, user)


@router.get("/lists")
def lists(
    db: DbSession,
    user: CurrentUser,
    status: Annotated[ListStatus | None, Query()] = None,
    q: Annotated[str | None, Query(max_length=120)] = None,
    sort: Annotated[ListSort | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    per_page: Annotated[int | None, Query(ge=1, le=100)] = None,
) -> dict:
    return list_service.rows(
        db, user, status=status, q=q, sort=sort, page=page, per_page=per_page
    )


@router.put("/lists/{anime_id}")
def upsert_list_entry(
    anime_id: AnimeId,
    payload: ListUpsertRequest,
    db: DbSession,
    user: CurrentUser,
    _csrf: CsrfProtected = None,
) -> dict:
    """Добавляет или правит тайтл в списке. Итоговый статус возвращается в ответе."""
    state = list_service.upsert(db, user, anime_id, payload)
    db.commit()
    return state


@router.delete("/lists/{anime_id}")
def delete_list_entry(
    anime_id: AnimeId,
    db: DbSession,
    user: CurrentUser,
    _csrf: CsrfProtected = None,
) -> dict:
    state = list_service.remove(db, user, anime_id)
    db.commit()
    return state


@router.get("/stats")
def stats(db: DbSession, user: CurrentUser) -> dict:
    """Пять метрик профиля: тайтлы, серии, часы, источники, средняя оценка."""
    return list_service.stats(db, user)


@router.get("/history")
def history(
    db: DbSession,
    user: CurrentUser,
    cursor: Annotated[str | None, Query(max_length=120)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> dict:
    return list_service.history(db, user, cursor=cursor, limit=limit)


@router.get("/new-episodes")
def new_episodes(
    db: DbSession,
    user: CurrentUser,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    notified_only: Annotated[bool, Query()] = False,
) -> dict:
    return list_service.new_episodes(db, user, limit=limit, notified_only=notified_only)


@router.post("/new-episodes/mark-all-watched")
def mark_new_episodes(
    payload: MarkNewEpisodesRequest,
    db: DbSession,
    user: CurrentUser,
    _csrf: CsrfProtected = None,
) -> dict:
    """Отмечает новые серии просмотренными. Возвращает ids — по ним делается отмена."""
    ids = payload.ids
    if ids is None:
        ids = list_service.new_episodes(db, user, limit=50)["episode_ids"]
    if not ids:
        return {"updated": 0, "episode_ids": [], "watched": payload.watched, "titles": []}

    result = progress_service.bulk_watched(
        db, user, BulkWatchedRequest(episode_ids=ids, watched=payload.watched)
    )
    db.commit()
    return result


@router.get("/sources")
def sources(db: DbSession, user: CurrentUser) -> dict:
    """Подключённые пользователем источники со счётчиками и состоянием синхронизации."""
    return list_service.sources(db, user)
