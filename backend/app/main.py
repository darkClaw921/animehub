"""Точка входа: API + статика собранного фронта в одном процессе и на одном порту."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, Response

from app.api.errors import register_error_handlers
from app.api.router import api_router
from app.config import settings
from app.logging_conf import configure_logging
from app.security.headers import ConditionalGZipMiddleware, SecurityHeadersMiddleware

log = logging.getLogger(__name__)

STATIC_DIR = Path(__file__).parent / "static"
INDEX_FILE = STATIC_DIR / "index.html"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    configure_logging()
    log.info("AnimeHub стартует (dev=%s, proxy=%s)", settings.dev, settings.proxy_mode)

    from app.net.client import SafeAsyncClient

    app.state.http = SafeAsyncClient()

    # импорт модулей регистрирует обработчики задач очереди по декоратору.
    # Форма `from ... import ...` обязательна: `import app.parsers.pipeline`
    # связал бы имя `app` с модулем и затенил параметр функции.
    from app.parsers import pipeline, resync  # noqa: F401
    from app.workers.tasks import facets_rebuild, previews, schedule_refresh  # noqa: F401

    worker = None
    scheduler = None
    try:
        from app.workers.queue import TaskWorker
        from app.workers.scheduler import Scheduler

        worker = TaskWorker()
        await worker.start()
        app.state.worker = worker

        scheduler = Scheduler()
        await scheduler.start()
        app.state.scheduler = scheduler
    except Exception:  # noqa: BLE001
        log.exception("не удалось поднять фоновые задачи")

    try:
        yield
    finally:
        if scheduler is not None:
            await scheduler.stop()
        if worker is not None:
            await worker.stop()
        await app.state.http.aclose()
        log.info("AnimeHub остановлен")


app = FastAPI(
    title="AnimeHub API",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/api/docs" if settings.debug else None,
    redoc_url=None,
    openapi_url="/api/openapi.json",
)

app.add_middleware(ConditionalGZipMiddleware)
app.add_middleware(SecurityHeadersMiddleware)

register_error_handlers(app)
app.include_router(api_router)


@app.get("/robots.txt", include_in_schema=False)
def robots() -> Response:
    return Response("User-agent: *\nDisallow: /\n", media_type="text/plain")


if STATIC_DIR.is_dir():
    from fastapi.staticfiles import StaticFiles

    assets = STATIC_DIR / "assets"
    if assets.is_dir():
        app.mount("/assets", StaticFiles(directory=assets), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str, request: Request) -> Response:
        """SPA-fallback: всё, что не API и не файл, отдаёт index.html."""
        del request
        candidate = (STATIC_DIR / full_path).resolve()
        if (
            full_path
            and STATIC_DIR.resolve() in candidate.parents
            and candidate.is_file()
        ):
            return FileResponse(candidate)
        if INDEX_FILE.is_file():
            return FileResponse(INDEX_FILE, headers={"Cache-Control": "no-cache"})
        return Response(
            "Фронтенд не собран. Запустите docker compose up --build либо npm run build.",
            status_code=503,
            media_type="text/plain; charset=utf-8",
        )
