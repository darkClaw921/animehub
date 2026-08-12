"""Ограничение одновременных проксируемых потоков.

Под лимит попадают ТОЛЬКО сегменты и mp4. Плейлисты, ключи и субтитры исключены
сознательно: hls.js на одной серии держит видео, аудио, ключ и обновление плейлиста
одновременно, и общий лимит выбирался бы в середине эпизода на ровном месте.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable

from app.api.errors import ApiError
from app.config import settings

log = logging.getLogger(__name__)

# при каком размере словаря пробуем выкинуть пользователей без активных загрузок
_PRUNE_THRESHOLD = 256


class Slot:
    """Занятый слот. Освобождается ровно один раз, откуда бы ни пришло завершение."""

    __slots__ = ("_semaphores", "_on_release", "_released")

    def __init__(
        self,
        semaphores: tuple[asyncio.BoundedSemaphore, ...],
        on_release: Callable[[], None],
    ) -> None:
        self._semaphores = semaphores
        self._on_release = on_release
        self._released = False

    def release(self) -> None:
        if self._released:
            return
        self._released = True
        for sem in self._semaphores:
            sem.release()
        self._on_release()


class StreamLimiter:
    """Пара семафоров: общий на процесс и персональный на пользователя."""

    def __init__(self) -> None:
        self._loop: asyncio.AbstractEventLoop | None = None
        self._global: asyncio.BoundedSemaphore | None = None
        self._per_user: dict[int, asyncio.BoundedSemaphore] = {}
        self._active: dict[int, int] = {}

    def _bind(self) -> asyncio.BoundedSemaphore:
        """Семафоры живут в рамках одного цикла событий; при смене цикла создаются заново."""
        loop = asyncio.get_running_loop()
        if self._loop is not loop or self._global is None:
            self._loop = loop
            self._global = asyncio.BoundedSemaphore(max(1, settings.proxy_max_concurrent_global))
            self._per_user.clear()
            self._active.clear()
        return self._global

    def _for_user(self, user_id: int) -> asyncio.BoundedSemaphore:
        sem = self._per_user.get(user_id)
        if sem is None:
            if len(self._per_user) >= _PRUNE_THRESHOLD:
                for uid in [u for u, n in self._active.items() if n <= 0]:
                    self._per_user.pop(uid, None)
                    self._active.pop(uid, None)
            sem = asyncio.BoundedSemaphore(max(1, settings.proxy_max_concurrent_per_user))
            self._per_user[user_id] = sem
        return sem

    async def acquire(self, user_id: int) -> Slot:
        """Захват строго без ожидания: очередь на семафоре плееру не поможет.

        asyncio.wait_for(sem.acquire(), 0) здесь неприменим — при нулевом таймауте он
        отменяет задачу до первого шага, поэтому TimeoutError приходил бы даже на
        свободном семафоре. Проверка locked() и acquire() идут в одном шаге корутины:
        точки await между ними нет, значит нет и гонки.
        """
        shared = self._bind()
        personal = self._for_user(user_id)

        if personal.locked():
            raise ApiError(
                429,
                "too_many_streams",
                "Слишком много одновременных загрузок с вашего аккаунта",
                extra={"scope": "user", "limit": settings.proxy_max_concurrent_per_user},
                headers={"Retry-After": "2"},
            )
        if shared.locked():
            raise ApiError(
                429,
                "server_busy",
                "Сервер сейчас отдаёт максимум потоков, попробуйте через несколько секунд",
                extra={"scope": "global", "limit": settings.proxy_max_concurrent_global},
                headers={"Retry-After": "5"},
            )

        await personal.acquire()
        try:
            await shared.acquire()
        except BaseException:
            personal.release()
            raise

        self._active[user_id] = self._active.get(user_id, 0) + 1

        def _done() -> None:
            self._active[user_id] = max(0, self._active.get(user_id, 1) - 1)

        return Slot((personal, shared), _done)

    def reset(self) -> None:
        """Сброс состояния — нужен тестам и перезапуску цикла событий."""
        self._loop = None
        self._global = None
        self._per_user.clear()
        self._active.clear()


limiter = StreamLimiter()
