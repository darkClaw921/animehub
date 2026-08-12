"""Прогресс просмотра: позиция в плеере, отметки просмотра, «Продолжить просмотр»."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query

from app.api.deps import CsrfProtected, CurrentUser, DbSession, rate_limit
from app.schemas.progress import (
    BulkWatchedRequest,
    ProgressSaveOut,
    ProgressSaveRequest,
    WatchedRequest,
)
from app.services import progress_service

router = APIRouter(prefix="/progress", tags=["progress"])

EpisodeId = Annotated[int, Path(ge=1)]


@router.put(
    "/episodes/{episode_id}",
    dependencies=[Depends(rate_limit("api_ip", per_user=True))],
)
def save_progress(
    episode_id: EpisodeId,
    payload: ProgressSaveRequest,
    db: DbSession,
    user: CurrentUser,
    _csrf: CsrfProtected = None,
) -> ProgressSaveOut:
    """Сохраняет позицию. При троттлинге отвечает skipped=true, но saved_at и percent отдаёт."""
    result = progress_service.save_position(db, user, episode_id, payload)
    db.commit()
    return ProgressSaveOut(**result)


@router.post("/episodes/{episode_id}/watched")
def set_watched(
    episode_id: EpisodeId,
    payload: WatchedRequest,
    db: DbSession,
    user: CurrentUser,
    _csrf: CsrfProtected = None,
) -> dict:
    result = progress_service.set_watched(db, user, episode_id, payload.watched)
    db.commit()
    return result


@router.delete("/episodes/{episode_id}")
def reset_progress(
    episode_id: EpisodeId,
    db: DbSession,
    user: CurrentUser,
    _csrf: CsrfProtected = None,
) -> dict:
    """«Пересмотреть»: снимает отметку и позицию по серии."""
    result = progress_service.reset(db, user, episode_id)
    db.commit()
    return result


@router.post("/bulk-watched")
def bulk_watched(
    payload: BulkWatchedRequest,
    db: DbSession,
    user: CurrentUser,
    _csrf: CsrfProtected = None,
) -> dict:
    result = progress_service.bulk_watched(db, user, payload)
    db.commit()
    return result


@router.get("/continue")
def continue_watching(
    db: DbSession,
    user: CurrentUser,
    limit: Annotated[int, Query(ge=1, le=20)] = 4,
) -> dict:
    return progress_service.continue_watching(db, user, limit=limit)
