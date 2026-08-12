"""Надёжность зеркал по фактам проксирования.

Цифры «98% · 42 мс» в таблице «Источник потока» берутся отсюда. Считаем их по тому,
что реально отдал апстрим нашему прокси, — активного простукивания чужих CDN нет:
это трафик впустую и лишний повод попасть в бан.

Счётчики живут в памяти и сливаются в episode_sources пачкой раз в минуту: писать
строку на каждый сегмент означало бы сотни UPDATE на одну серию.
"""

from __future__ import annotations

import asyncio
import atexit
import logging
import time
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select

from app.db.retry import retry_on_locked
from app.db.session import session_scope
from app.db.types import utcnow
from app.models import EpisodeSource

log = logging.getLogger(__name__)

# доля нового измерения в EWMA: 0.25 — примерно четыре последних запроса заметно весят
ALPHA = 0.25
FLUSH_INTERVAL_SEC = 60.0

SLOW_LATENCY_MS = 200
LOW_RELIABILITY_PCT = 80.0


@dataclass(slots=True)
class MirrorStat:
    reliability_pct: float | None = None
    latency_ms: float | None = None
    ok_count: int = 0
    fail_count: int = 0
    last_ok_at: datetime | None = None
    last_reason: str = ""


_stats: dict[int, MirrorStat] = {}
_last_flush = time.monotonic()
_flush_task: asyncio.Task | None = None


def _ewma(previous: float | None, sample: float) -> float:
    if previous is None:
        return sample
    return previous * (1 - ALPHA) + sample * ALPHA


def _stat(source_id: int) -> MirrorStat:
    stat = _stats.get(source_id)
    if stat is None:
        stat = MirrorStat()
        _stats[source_id] = stat
    return stat


def record_ok(source_id: int, latency_ms: float | None = None) -> None:
    stat = _stat(source_id)
    stat.reliability_pct = _ewma(stat.reliability_pct, 100.0)
    if latency_ms is not None:
        stat.latency_ms = _ewma(stat.latency_ms, max(0.0, latency_ms))
    stat.ok_count += 1
    stat.last_ok_at = utcnow()
    stat.last_reason = ""
    _maybe_flush()


def record_fail(source_id: int, *, reason: str = "") -> None:
    stat = _stat(source_id)
    stat.reliability_pct = _ewma(stat.reliability_pct, 0.0)
    stat.fail_count += 1
    stat.last_reason = reason
    _maybe_flush()


def stat_for(source_id: int) -> MirrorStat | None:
    return _stats.get(source_id)


def effective(source: EpisodeSource) -> tuple[float | None, int | None]:
    """Свежие цифры из памяти, если они есть, иначе сохранённые в БД."""
    stat = _stats.get(source.id)
    reliability = source.reliability_pct
    latency = source.latency_ms
    if stat is not None:
        if stat.reliability_pct is not None:
            reliability = stat.reliability_pct
        if stat.latency_ms is not None:
            latency = int(round(stat.latency_ms))
    return reliability, latency


def _maybe_flush() -> None:
    """Планирует слив, не блокируя обработчик запроса."""
    global _flush_task
    if time.monotonic() - _last_flush < FLUSH_INTERVAL_SEC or not _stats:
        return
    if _flush_task is not None and not _flush_task.done():
        return
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    _flush_task = loop.create_task(_flush_async(), name="stream-health-flush")


async def _flush_async() -> None:
    # запись идёт в потоке: SQLite-сессия синхронная, цикл событий держать нечем
    try:
        await asyncio.to_thread(flush)
    except Exception:  # noqa: BLE001
        # статистика зеркал не стоит падения фонового задания — накопленное вернулось в память
        log.warning("не удалось слить статистику зеркал", exc_info=True)


@retry_on_locked()
def flush() -> int:
    """Переносит накопленное в episode_sources. Возвращает число обновлённых зеркал."""
    global _last_flush
    _last_flush = time.monotonic()
    if not _stats:
        return 0

    pending = dict(_stats)
    _stats.clear()

    updated = 0
    try:
        with session_scope() as db:
            rows = db.scalars(
                select(EpisodeSource).where(EpisodeSource.id.in_(list(pending)))
            ).all()
            found = {row.id: row for row in rows}
            for source_id, stat in pending.items():
                row = found.get(source_id)
                if row is None:
                    continue
                if stat.reliability_pct is not None:
                    row.reliability_pct = round(stat.reliability_pct, 1)
                if stat.latency_ms is not None:
                    row.latency_ms = int(round(stat.latency_ms))
                row.probe_ok_count += stat.ok_count
                row.probe_fail_count += stat.fail_count
                if stat.last_ok_at is not None:
                    row.last_ok_at = stat.last_ok_at
                updated += 1
    except Exception:
        # накопленное не теряем: вернём в память и попробуем на следующем круге
        for source_id, stat in pending.items():
            existing = _stats.get(source_id)
            if existing is None:
                _stats[source_id] = stat
            else:
                existing.ok_count += stat.ok_count
                existing.fail_count += stat.fail_count
        raise
    return updated


def reset() -> None:
    """Только для тестов."""
    global _last_flush
    _stats.clear()
    _last_flush = time.monotonic()


@atexit.register
def _flush_at_exit() -> None:
    try:
        flush()
    except Exception:  # noqa: BLE001
        log.debug("не удалось слить статистику зеркал при остановке", exc_info=True)
