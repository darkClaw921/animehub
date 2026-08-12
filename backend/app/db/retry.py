"""Сериализация записи в SQLite: BEGIN IMMEDIATE + повтор при 'database is locked'."""

from __future__ import annotations

import functools
import random
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any, TypeVar

from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

T = TypeVar("T")


@contextmanager
def tx_immediate(db: Session) -> Iterator[Session]:
    """Транзакция, сразу берущая RESERVED-блокировку — без гонки upgrade'а read→write."""
    if db.in_transaction():
        db.rollback()
    db.connection().exec_driver_sql("BEGIN IMMEDIATE")
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise


def retry_on_locked(
    attempts: int = 7, base_delay: float = 0.1
) -> Callable[[Callable[..., T]], Callable[..., T]]:
    def decorator(fn: Callable[..., T]) -> Callable[..., T]:
        @functools.wraps(fn)
        def wrapper(*args: Any, **kwargs: Any) -> T:
            last: Exception | None = None
            for attempt in range(attempts):
                try:
                    return fn(*args, **kwargs)
                except OperationalError as exc:  # noqa: PERF203
                    msg = str(exc).lower()
                    if "locked" not in msg and "busy" not in msg:
                        raise
                    last = exc
                    time.sleep(base_delay * (2**attempt) + random.random() * base_delay)
            raise last  # type: ignore[misc]

        return wrapper

    return decorator
