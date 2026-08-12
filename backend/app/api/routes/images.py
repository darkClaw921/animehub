"""Прокси постеров и превью.

Политика безопасности страницы запрещает картинки с чужих доменов, а постеры лежат
именно там. Открытым релеем прокси при этом не становится: пропускаются только адреса,
которые уже сохранены в нашей базе, — произвольный URL передать нельзя.
"""

from __future__ import annotations

import logging
from typing import Annotated

from fastapi import APIRouter, Query, Response
from sqlalchemy import exists, func, or_, select

from app.api.deps import DbSession
from app.api.errors import ApiError
from app.models import Anime, Episode, EpisodeSource, ImportJob, ImportJobCandidate
from app.net.client import LIMIT_IMAGE, SafeAsyncClient
from app.net.ssrf import BlockedUrl

log = logging.getLogger(__name__)

router = APIRouter(tags=["images"])

ALLOWED_TYPES = ("image/jpeg", "image/png", "image/webp", "image/avif", "image/gif")
CACHE_CONTROL = "public, max-age=86400, immutable"


def _known_url(db: DbSession, url: str) -> bool:
    """Адрес обязан встречаться в наших данных — иначе это чужая ссылка."""
    checks = (
        select(exists().where(or_(Anime.poster_url == url, Anime.backdrop_url == url))),
        select(exists().where(Episode.thumbnail_url == url)),
        select(exists().where(EpisodeSource.page_url == url)),
        select(exists().where(ImportJobCandidate.poster_url == url)),
        # распознанный тайтл ещё не подтверждён и живёт только внутри работы импорта,
        # но его обложку нужно показать на шаге проверки
        select(
            exists().where(
                func.json_extract(ImportJob.candidate_json, "$.poster_url") == url
            )
        ),
    )
    return any(bool(db.scalar(check)) for check in checks)


@router.get("/img")
async def proxy_image(
    db: DbSession,
    u: Annotated[str, Query(max_length=2048, description="Адрес картинки из наших данных")],
) -> Response:
    if not _known_url(db, u):
        raise ApiError(403, "unknown_image", "Эта картинка не относится к данным сервиса")

    try:
        async with SafeAsyncClient() as client:
            result = await client.fetch(u, max_bytes=LIMIT_IMAGE)
    except BlockedUrl as exc:
        raise ApiError(400, exc.code, exc.message) from exc
    except Exception as exc:  # noqa: BLE001
        log.info("постер не загрузился: %s", exc.__class__.__name__)
        raise ApiError(502, "image_unavailable", "Источник не отдал картинку") from exc

    if result.status_code >= 400:
        raise ApiError(502, "image_unavailable", "Источник не отдал картинку")

    content_type = (result.headers.get("content-type") or "").split(";")[0].strip().lower()
    if content_type not in ALLOWED_TYPES:
        raise ApiError(502, "bad_content_type", "Источник вернул не картинку")

    return Response(
        content=result.content,
        media_type=content_type,
        headers={
            "Cache-Control": CACHE_CONTROL,
            "X-Content-Type-Options": "nosniff",
            "Cross-Origin-Resource-Policy": "same-origin",
        },
    )
