"""Liveness и readiness."""

from __future__ import annotations

from fastapi import APIRouter, Response, status
from sqlalchemy import func, select

from app.db.session import SessionLocal, has_fts5
from app.models import SourceSite

router = APIRouter(tags=["health"])


@router.get("/healthz")
def healthz() -> dict:
    return {"status": "ok"}


@router.get("/readyz")
def readyz(response: Response) -> dict:
    checks: dict[str, object] = {}
    ok = True

    try:
        with SessionLocal() as db:
            sites = db.scalar(select(func.count()).select_from(SourceSite)) or 0
        checks["database"] = "ok"
        checks["source_sites"] = sites
        if sites == 0:
            ok = False
            checks["database"] = "миграции применены, но справочники не засеяны"
    except Exception as exc:  # noqa: BLE001
        ok = False
        checks["database"] = f"error: {exc.__class__.__name__}"

    checks["fts5"] = has_fts5()
    if not ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {"status": "ok" if ok else "degraded", "checks": checks}
