"""Единственный Engine на процесс: SQLite в WAL, разумный busy_timeout, foreign_keys=ON."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings


def _sqlite_path(url: str) -> Path | None:
    prefix = "sqlite:///"
    if not url.startswith(prefix):
        return None
    return Path(url[len(prefix) :])


_path = _sqlite_path(settings.database_url)
if _path is not None:
    _path.parent.mkdir(parents=True, exist_ok=True)

engine: Engine = create_engine(
    settings.database_url,
    future=True,
    echo=False,
    connect_args={"timeout": 15, "check_same_thread": False},
    pool_pre_ping=True,
)


@event.listens_for(engine, "connect")
def _set_pragmas(dbapi_connection: sqlite3.Connection, _record: object) -> None:
    cur = dbapi_connection.cursor()
    cur.execute("PRAGMA journal_mode=WAL")
    # применение импорта — одна длинная транзакция на десятки серий; пяти секунд
    # ожидания не хватало, и параллельная фоновая задача роняла её блокировкой
    cur.execute("PRAGMA busy_timeout=20000")
    cur.execute("PRAGMA foreign_keys=ON")
    cur.execute("PRAGMA synchronous=NORMAL")
    cur.execute("PRAGMA temp_store=MEMORY")
    cur.execute("PRAGMA cache_size=-16000")
    cur.close()


SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)


def get_db() -> Iterator[Session]:
    """Зависимость FastAPI."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def session_scope() -> Iterator[Session]:
    """Сессия для воркеров и скриптов: коммит на выходе, откат на исключении."""
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def has_fts5() -> bool:
    with engine.connect() as conn:
        row = conn.exec_driver_sql(
            "select sqlite_compileoption_used('ENABLE_FTS5')"
        ).fetchone()
    return bool(row and row[0])
