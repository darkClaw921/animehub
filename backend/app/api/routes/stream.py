"""Видео-прокси: плейлисты, сегменты, ключи и субтитры.

Единственный вход для плеера. URL сюда не передаётся никогда — только билет ctx_token
и относительный путь внутри origin_base контекста, который сервер создал сам.
"""

from __future__ import annotations

import logging

import httpx
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response, StreamingResponse

from app.api.deps import CurrentUser, DbSession, rate_limit
from app.api.errors import ApiError
from app.db.retry import retry_on_locked
from app.db.session import session_scope
from app.models import EpisodeSource
from app.net.client import LIMIT_M3U8, LIMIT_SUBTITLE
from app.net.ssrf import BlockedUrl
from app.stream import health
from app.stream.concurrency import limiter
from app.stream.context import (
    build_target,
    factory_from_context,
    host_of,
    load_context,
    rel_from_request,
    upstream_headers,
)
from app.stream.hls import PlaylistError, rewrite_playlist
from app.stream.proxy import (
    KEY_MAX_BYTES,
    SAFETY_HEADERS,
    ensure_proxy_enabled,
    get_client,
    proxy_asset,
)
from app.stream.subtitles import to_vtt

log = logging.getLogger(__name__)

router = APIRouter(prefix="/stream", tags=["stream"])

PLAYLIST_CONTENT_TYPE = "application/vnd.apple.mpegurl"
SUBTITLE_CONTENT_TYPE = "text/vtt; charset=utf-8"

# субтитры и плейлисты источники отдают под какими угодно типами, поэтому доверяем
# не заголовку, а содержимому: плейлист обязан начинаться с #EXTM3U
SUBTITLE_CONTENT_TYPES = (
    "text/vtt",
    "application/x-subrip",
    "text/plain",
    "application/octet-stream",
    "text/srt",
    "application/vtt",
)

RateLimited = Depends(rate_limit("stream_proxy", per_user=True))


def _response_headers(cache_control: str) -> dict[str, str]:
    return {**SAFETY_HEADERS, "cache-control": cache_control}


@retry_on_locked()
def _mark_drm(source_id: int) -> None:
    """DRM — свойство зеркала навсегда: больше мы к нему не пойдём."""
    with session_scope() as db:
        source = db.get(EpisodeSource, source_id)
        if source is None:
            return
        source.is_playable = 0
        source.health = "unavailable"
        source.block_reason = "drm"


@router.get("/{ctx_token}/p.m3u8", dependencies=[RateLimited])
async def playlist(
    ctx_token: str,
    request: Request,
    db: DbSession,
    user: CurrentUser,
    u: str = Query(..., max_length=4096, description="b64url относительного пути плейлиста"),
) -> Response:
    """Отдаёт плейлист источника, переписанный на наши адреса."""
    ensure_proxy_enabled()
    ctx = load_context(db, ctx_token, user)
    target = build_target(ctx, rel_from_request(u))

    client = get_client(request)
    try:
        result = await client.fetch(
            target, headers=upstream_headers(ctx), max_bytes=LIMIT_M3U8
        )
    except BlockedUrl as exc:
        health.record_fail(ctx.episode_source_id, reason=exc.code)
        raise ApiError(
            502, "upstream_unavailable", "Источник не отдал плейлист", extra={"reason": exc.code}
        ) from exc
    except httpx.HTTPError as exc:
        health.record_fail(ctx.episode_source_id, reason="network_error")
        raise ApiError(502, "upstream_unavailable", "Источник не отвечает") from exc

    if result.status_code != 200:
        health.record_fail(ctx.episode_source_id, reason=f"http_{result.status_code}")
        raise ApiError(
            502,
            "upstream_unavailable",
            "Источник не отдал плейлист — попробуйте другое зеркало",
            extra={"reason": f"http_{result.status_code}"},
        )

    body = result.text
    if not body.lstrip("﻿").lstrip().startswith("#EXTM3U"):
        health.record_fail(ctx.episode_source_id, reason="not_a_playlist")
        raise ApiError(502, "upstream_unavailable", "Источник вернул не плейлист")

    # base — адрес ПОСЛЕ всех редиректов, иначе относительные ссылки уедут не туда
    final_host = host_of(result.url)
    factory = factory_from_context(db, ctx, extra_hosts={final_host})

    def link_for(absolute: str, kind: str) -> str | None:
        link = factory.link(absolute, nested=(kind == "playlist"))
        if kind == "playlist":
            return link.playlist_url()
        if kind == "key":
            return link.asset_url(is_key=True)
        return link.asset_url()

    try:
        rewritten = rewrite_playlist(
            body,
            result.url,
            allowed_hosts=factory.hosts,
            link_for=link_for,
        )
    except PlaylistError as exc:
        db.rollback()
        health.record_fail(ctx.episode_source_id, reason=exc.code)
        if exc.code == "drm_protected":
            _mark_drm(ctx.episode_source_id)
            raise ApiError(502, "drm_protected", exc.message) from exc
        raise ApiError(
            502, "upstream_unavailable", exc.message, extra={"reason": exc.code}
        ) from exc

    db.commit()
    health.record_ok(ctx.episode_source_id)

    if rewritten.dropped:
        log.info(
            "плейлист зеркала #%s: выброшено %d ссылок на неразрешённые хосты",
            ctx.episode_source_id,
            rewritten.dropped,
        )
    if not rewritten.variants and not rewritten.segments:
        raise ApiError(
            502,
            "upstream_unavailable",
            "В плейлисте не осталось воспроизводимых ссылок",
            extra={"reason": "empty_playlist", "dropped": rewritten.dropped},
        )

    # LIVE обновляется постоянно: кешировать его нельзя даже на секунду
    cache = "no-store" if rewritten.is_live else "private, max-age=30"
    return Response(
        rewritten.text,
        media_type=PLAYLIST_CONTENT_TYPE,
        headers=_response_headers(cache),
    )


@router.get("/{ctx_token}/s/{rel}", dependencies=[RateLimited])
async def asset(
    ctx_token: str,
    rel: str,
    request: Request,
    db: DbSession,
    user: CurrentUser,
    k: str | None = Query(None, description="1 — ресурс размером с ключ, вне лимита потоков"),
) -> StreamingResponse:
    """Сегмент, ключ или mp4 целиком. Range уходит на апстрим как есть."""
    ensure_proxy_enabled()
    ctx = load_context(db, ctx_token, user)
    target = build_target(ctx, rel_from_request(rel))

    is_key = k == "1"
    # ключи и плейлисты вне семафора: иначе hls.js упрётся в лимит в середине серии
    slot = None if is_key else await limiter.acquire(user.id)

    return await proxy_asset(
        request,
        ctx,
        target,
        slot=slot,
        allow_range=not is_key,
        max_bytes=KEY_MAX_BYTES if is_key else None,
        cache_control="no-store" if is_key else "private, max-age=600",
    )


@router.get("/{ctx_token}/sub/{rel}.vtt", dependencies=[RateLimited])
async def subtitles(
    ctx_token: str,
    rel: str,
    request: Request,
    db: DbSession,
    user: CurrentUser,
) -> Response:
    """Субтитры в WebVTT: SRT конвертируется на лету."""
    ensure_proxy_enabled()
    ctx = load_context(db, ctx_token, user)
    target = build_target(ctx, rel_from_request(rel))

    client = get_client(request)
    try:
        result = await client.fetch(
            target, headers=upstream_headers(ctx), max_bytes=LIMIT_SUBTITLE
        )
    except BlockedUrl as exc:
        raise ApiError(
            502, "upstream_unavailable", "Источник не отдал субтитры", extra={"reason": exc.code}
        ) from exc
    except httpx.HTTPError as exc:
        raise ApiError(502, "upstream_unavailable", "Источник не отвечает") from exc

    if result.status_code != 200:
        raise ApiError(
            502,
            "upstream_unavailable",
            "Источник не отдал субтитры",
            extra={"reason": f"http_{result.status_code}"},
        )

    declared = (result.headers.get("content-type") or "").split(";")[0].strip().lower()
    if declared and declared not in SUBTITLE_CONTENT_TYPES:
        raise ApiError(
            502, "upstream_unavailable", "Формат субтитров источника не поддерживается"
        )

    try:
        vtt = to_vtt(result.content, result.headers.get("content-type"))
    except ValueError as exc:
        raise ApiError(502, "subtitles_unsupported", str(exc)) from exc

    return Response(
        vtt,
        media_type=SUBTITLE_CONTENT_TYPE,
        headers=_response_headers("private, max-age=3600"),
    )
