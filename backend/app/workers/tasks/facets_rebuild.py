"""Фоновая пересборка фасетов каталога.

Счётчики блока «Точная настройка» глобальные, поэтому считать их на каждый запрос
каталога незачем: импорт и синхронизация ставят задачу с dedup_key, и она пересобирает
таблицу facet_counts целиком — не чаще одного раза на пачку изменений.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from app.db.session import session_scope
from app.services import facets_service
from app.workers.queue import enqueue, register

log = logging.getLogger(__name__)

KIND = "facets_rebuild"
DEDUP_KEY = "facets_rebuild"
# небольшая задержка склеивает серию импортов в одну пересборку
DEFAULT_DELAY_SEC = 30.0


def rebuild_now() -> int:
    """Синхронная пересборка — ею пользуются задача и скрипты обслуживания."""
    with session_scope() as db:
        return facets_service.rebuild_facets(db)


def schedule(delay_sec: float = DEFAULT_DELAY_SEC) -> int | None:
    """Ставит пересборку в очередь; повторный вызов при активной задаче ничего не создаёт."""
    return enqueue(KIND, {}, priority=200, delay_sec=delay_sec, dedup_key=DEDUP_KEY)


@register(KIND)
async def handle(payload: dict[str, Any]) -> None:
    del payload
    # работа с SQLite синхронная — уводим её из event loop, чтобы не блокировать API
    written = await asyncio.to_thread(rebuild_now)
    log.info("фасеты пересобраны: %d строк", written)
