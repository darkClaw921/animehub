"""Durable-очередь задач поверх таблицы task_queue.

Задачи живут в БД, а не в памяти: рестарт контейнера не теряет запущенный разбор —
зависшие задачи возвращаются в очередь, и «Черновик сохранён 12:04» остаётся правдой.
"""

from __future__ import annotations

import asyncio
import logging
import os
import traceback
from collections.abc import Awaitable, Callable
from datetime import timedelta
from typing import Any

from sqlalchemy import select, update

from app.config import settings
from app.db.retry import retry_on_locked, tx_immediate
from app.db.session import session_scope
from app.db.types import utcnow
from app.models import TaskQueue

log = logging.getLogger(__name__)

TaskHandler = Callable[[dict[str, Any]], Awaitable[None]]

_HANDLERS: dict[str, TaskHandler] = {}

STALE_LOCK = timedelta(minutes=10)
POLL_INTERVAL = 1.0


def register(kind: str) -> Callable[[TaskHandler], TaskHandler]:
    def decorator(fn: TaskHandler) -> TaskHandler:
        _HANDLERS[kind] = fn
        return fn

    return decorator


@retry_on_locked()
def enqueue(
    kind: str,
    payload: dict[str, Any] | None = None,
    *,
    priority: int = 100,
    delay_sec: float = 0.0,
    dedup_key: str | None = None,
    max_attempts: int = 3,
) -> int | None:
    """Ставит задачу. При совпадении dedup_key с активной задачей возвращает None."""
    with session_scope() as db:
        if dedup_key:
            existing = db.scalar(
                select(TaskQueue.id).where(
                    TaskQueue.dedup_key == dedup_key,
                    TaskQueue.status.in_(("queued", "running")),
                )
            )
            if existing:
                return None

        task = TaskQueue(
            kind=kind,
            payload_json=payload or {},
            priority=priority,
            status="queued",
            run_at=utcnow() + timedelta(seconds=delay_sec),
            dedup_key=dedup_key,
            max_attempts=max_attempts,
        )
        db.add(task)
        db.flush()
        return task.id


class TaskWorker:
    """Пул корутин, разбирающих очередь. Живёт внутри того же процесса, что и API."""

    def __init__(self, concurrency: int | None = None) -> None:
        self.concurrency = concurrency or settings.worker_concurrency
        self.worker_id = f"w{os.getpid()}"
        self._tasks: list[asyncio.Task] = []
        self._stopping = asyncio.Event()

    async def start(self) -> None:
        self._reclaim_stale()
        for i in range(self.concurrency):
            self._tasks.append(asyncio.create_task(self._loop(i), name=f"taskworker-{i}"))
        log.info("очередь задач запущена: %d воркеров", self.concurrency)

    async def stop(self) -> None:
        self._stopping.set()
        for task in self._tasks:
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks.clear()

    def _reclaim_stale(self) -> None:
        """Задачи, брошенные предыдущим процессом, возвращаются в очередь."""
        with session_scope() as db:
            result = db.execute(
                update(TaskQueue)
                .where(
                    TaskQueue.status == "running",
                    TaskQueue.locked_at < utcnow() - STALE_LOCK,
                )
                .values(status="queued", locked_at=None, locked_by="")
            )
            if result.rowcount:
                log.warning("возвращено в очередь после рестарта: %d задач", result.rowcount)

    @retry_on_locked()
    def _claim(self) -> tuple[int, str, dict] | None:
        with session_scope() as db:
            with tx_immediate(db):
                row = db.scalar(
                    select(TaskQueue)
                    .where(TaskQueue.status == "queued", TaskQueue.run_at <= utcnow())
                    .order_by(TaskQueue.priority, TaskQueue.run_at, TaskQueue.id)
                    .limit(1)
                )
                if row is None:
                    return None
                row.status = "running"
                row.locked_at = utcnow()
                row.locked_by = self.worker_id
                row.attempts += 1
                return row.id, row.kind, dict(row.payload_json or {})

    @retry_on_locked()
    def _finish(self, task_id: int, error: str | None) -> None:
        with session_scope() as db:
            task = db.get(TaskQueue, task_id)
            if task is None:
                return
            if error is None:
                task.status = "done"
                task.finished_at = utcnow()
                task.last_error = ""
            elif task.attempts >= task.max_attempts:
                task.status = "failed"
                task.finished_at = utcnow()
                task.last_error = error[:2000]
            else:
                task.status = "queued"
                task.locked_at = None
                task.locked_by = ""
                task.last_error = error[:2000]
                task.run_at = utcnow() + timedelta(seconds=5 * (2**task.attempts))

    async def _loop(self, index: int) -> None:
        del index
        while not self._stopping.is_set():
            try:
                claimed = await asyncio.to_thread(self._claim)
                if claimed is None:
                    await asyncio.sleep(POLL_INTERVAL)
                    continue

                task_id, kind, payload = claimed
                handler = _HANDLERS.get(kind)
                if handler is None:
                    await asyncio.to_thread(
                        self._finish, task_id, f"нет обработчика для задачи {kind}"
                    )
                    continue

                try:
                    await handler(payload)
                except asyncio.CancelledError:
                    raise
                except Exception:  # noqa: BLE001
                    log.exception("задача %s (#%d) упала", kind, task_id)
                    await asyncio.to_thread(self._finish, task_id, traceback.format_exc())
                else:
                    await asyncio.to_thread(self._finish, task_id, None)
            except asyncio.CancelledError:
                break
            except Exception:  # noqa: BLE001
                log.exception("сбой цикла воркера")
                await asyncio.sleep(2.0)
