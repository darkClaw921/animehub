"""Персональная главная и данные гостевого лендинга."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, DbSession, OptionalUser
from app.services import home_service

router = APIRouter(tags=["home"])


@router.get("/me/home")
def my_home(db: DbSession, user: CurrentUser) -> dict:
    """Весь экран 07 одним ответом: метрики, продолжить просмотр, таймер, расписание."""
    return home_service.home(db, user)


@router.get("/home/landing")
def landing(
    db: DbSession,
    user: OptionalUser,
    tz: Annotated[str | None, Query(max_length=64)] = None,
) -> dict:
    """Гостевой лендинг: популярные тайтлы, сводка и ближайшие релизы."""
    return home_service.landing(db, user, tz_param=tz)
