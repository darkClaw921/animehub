"""Планировщик периодических задач.

Отдельного процесса нет намеренно: корутина живёт в том же приложении, поэтому наружу
по-прежнему смотрит один порт, а состояние очереди лежит в той же базе.
"""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import timedelta

from app.db.session import session_scope
from app.db.types import utcnow
from app.models import ImportJob, TaskQueue
from app.workers.queue import enqueue, register
from app.workers.tasks.facets_rebuild import KIND as FACETS_REBUILD_KIND
from app.workers.tasks.schedule_refresh import KIND as SCHEDULE_REFRESH_KIND

log = logging.getLogger(__name__)

TICK_SECONDS = 60

# как часто запускать периодические задачи
SCHEDULE_REFRESH_EVERY = timedelta(hours=1)
FACETS_REBUILD_EVERY = timedelta(hours=24)
CLEANUP_EVERY = timedelta(hours=6)
STALE_CHECK_EVERY = timedelta(hours=1)


class Scheduler:
    def __init__(self) -> None:
        self._task: asyncio.Task | None = None
        self._stopping = asyncio.Event()
        self._last: dict[str, float] = {}

    async def start(self) -> None:
        self._task = asyncio.create_task(self._loop(), name="scheduler")
        log.info("планировщик запущен, тик %d с", TICK_SECONDS)

    async def stop(self) -> None:
        self._stopping.set()
        if self._task is not None:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
            self._task = None

    def _due(self, key: str, interval: timedelta) -> bool:
        # _tick выполняется в отдельном потоке через asyncio.to_thread, где нет
        # работающего цикла событий, поэтому часы берём монотонные, а не у цикла
        now = time.monotonic()
        last = self._last.get(key)
        if last is None or now - last >= interval.total_seconds():
            self._last[key] = now
            return True
        return False

    async def _loop(self) -> None:
        # небольшая задержка на старте: сначала должно подняться приложение
        await asyncio.sleep(10)
        await asyncio.to_thread(self._warmup)

        while not self._stopping.is_set():
            try:
                await asyncio.to_thread(self._tick)
            except asyncio.CancelledError:
                break
            except Exception:  # noqa: BLE001
                log.exception("сбой планировщика")
            await asyncio.sleep(TICK_SECONDS)

    def _warmup(self) -> None:
        """На свежей установке фасеты пусты, и фильтры каталога показывали бы нули."""
        from sqlalchemy import func, select

        from app.models import FacetCount

        try:
            with session_scope() as db:
                known = db.scalar(select(func.count()).select_from(FacetCount)) or 0
            if not known:
                enqueue(FACETS_REBUILD_KIND, {}, priority=200, dedup_key="facets-rebuild")
                self._last["facets"] = time.monotonic()
        except Exception:  # noqa: BLE001
            log.exception("не удалось проверить счётчики фильтров при старте")

    def _tick(self) -> None:
        from app.parsers.resync import enqueue_due_sources, mark_stale_sources

        queued = enqueue_due_sources()
        if queued:
            log.info("поставлено на повторный разбор источников: %d", queued)

        if self._due("stale", STALE_CHECK_EVERY):
            marked = mark_stale_sources()
            if marked:
                log.info("помечено устаревших источников: %d", marked)

        if self._due("schedule", SCHEDULE_REFRESH_EVERY):
            enqueue(SCHEDULE_REFRESH_KIND, {}, priority=300, dedup_key="schedule-refresh")

        if self._due("facets", FACETS_REBUILD_EVERY):
            enqueue(FACETS_REBUILD_KIND, {}, priority=400, dedup_key="facets-rebuild")

        if self._due("cleanup", CLEANUP_EVERY):
            enqueue("system.cleanup", {}, priority=500, dedup_key="system-cleanup")


@register("system.cleanup")
async def cleanup_task(_payload: dict) -> None:
    """Уборка: устаревшие черновики импорта и отработавшие записи очереди."""
    now = utcnow()
    with session_scope() as db:
        stale_jobs = (
            db.query(ImportJob)
            .filter(
                ImportJob.expires_at.is_not(None),
                ImportJob.expires_at < now,
                ImportJob.status.notin_(("applying", "completed")),
            )
            .delete(synchronize_session=False)
        )
        old_tasks = (
            db.query(TaskQueue)
            .filter(
                TaskQueue.status.in_(("done", "cancelled")),
                TaskQueue.finished_at.is_not(None),
                TaskQueue.finished_at < now - timedelta(days=3),
            )
            .delete(synchronize_session=False)
        )

    if stale_jobs or old_tasks:
        log.info("уборка: черновиков импорта %d, задач %d", stale_jobs, old_tasks)
