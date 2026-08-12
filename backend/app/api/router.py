"""Сборка всех маршрутов под общим префиксом /api/v1 (плюс системные вне префикса)."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.routes import anime, auth, catalog, health, images, imports, meta
from app.api.routes import episodes, home, lists, progress, schedule, stream

api_router = APIRouter()

# liveness/readiness живут в корне — их дёргает healthcheck контейнера
api_router.include_router(health.router)

v1 = APIRouter(prefix="/api/v1")
v1.include_router(auth.router)
v1.include_router(meta.router)
v1.include_router(catalog.router)
v1.include_router(anime.router)
v1.include_router(imports.router)
v1.include_router(images.router)
v1.include_router(lists.router)
v1.include_router(progress.router)
v1.include_router(schedule.router)
v1.include_router(home.router)
v1.include_router(episodes.router)
v1.include_router(stream.router)

api_router.include_router(v1)
