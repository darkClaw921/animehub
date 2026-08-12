"""Расписание выхода серий: неделя, сегодня, ближайшие и таймер до следующей серии."""

from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import DbSession, OptionalUser
from app.schemas.schedule import ScheduleNextOut, ScheduleScope
from app.services import schedule_service

# импорт регистрирует обработчик очереди: tasks/__init__.py пуст, и без него
# register('schedule_refresh') никогда не выполнится
from app.workers.tasks import schedule_refresh  # noqa: F401

router = APIRouter(prefix="/schedule", tags=["schedule"])

TzParam = Annotated[str | None, Query(max_length=64, description="Только для гостя")]
ScopeParam = Annotated[ScheduleScope, Query()]


@router.get("/week")
def week(
    db: DbSession,
    user: OptionalUser,
    from_: Annotated[date | None, Query(alias="from")] = None,
    scope: ScopeParam = "all",
    tz: TzParam = None,
) -> dict:
    """Семь дней ПН–ВС: время в поясе пользователя, статус серии и число зеркал."""
    return schedule_service.week(db, user, tz_param=tz, from_date=from_, scope=scope)


@router.get("/today")
def today(
    db: DbSession,
    user: OptionalUser,
    scope: ScopeParam = "all",
    tz: TzParam = None,
) -> dict:
    return schedule_service.today(db, user, tz_param=tz, scope=scope)


@router.get("/upcoming")
def upcoming(
    db: DbSession,
    user: OptionalUser,
    scope: ScopeParam = "all",
    tz: TzParam = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
) -> dict:
    return schedule_service.upcoming(db, user, tz_param=tz, scope=scope, limit=limit)


@router.get("/next")
def next_episode(
    db: DbSession,
    user: OptionalUser,
    scope: ScopeParam = "all",
    tz: TzParam = None,
) -> ScheduleNextOut:
    """Ближайшая серия для таймера. server_time обязателен — по нему клиент калибрует часы."""
    return ScheduleNextOut(**schedule_service.next_episode(db, user, tz_param=tz, scope=scope))
