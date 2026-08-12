from __future__ import annotations

import os
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

TEST_DIR = Path("/tmp/animehub-test")
TEST_DIR.mkdir(parents=True, exist_ok=True)

os.environ.setdefault("SECRET_KEY", "test-secret-key-that-is-long-enough-000000")
os.environ.setdefault("DATA_DIR", str(TEST_DIR))
os.environ.setdefault("DATABASE_URL", f"sqlite:///{TEST_DIR}/test.db")
os.environ.setdefault("APP_ORIGIN", "http://localhost:8080")
os.environ.setdefault("WORKER_CONCURRENCY", "1")

import pytest  # noqa: E402


@pytest.fixture
def fresh_db():
    """Пустая база на каждый тест: схема создаётся из моделей, справочники засеиваются."""
    from app.db.session import engine
    from app.models import Base
    from app.seed import seed

    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    seed()
    yield
    Base.metadata.drop_all(bind=engine)
