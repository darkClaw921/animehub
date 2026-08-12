"""Потоковое проксирование сегментов, ключей и mp4.

Клиентский Range уезжает на апстрим как есть. Эмуляции перемотки отбрасыванием байт
здесь нет намеренно: качать серию с начала ради прыжка на 20-ю минуту — это трафик
источника и наш, а зеркало без поддержки Range честнее пометить supports_range=0
и увести пользователя на следующее.
"""

from __future__ import annotations

import asyncio
import logging
import re
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass

import httpx
from fastapi import Request
from fastapi.responses import StreamingResponse

from app.api.errors import ApiError
from app.config import settings
from app.db.retry import retry_on_locked
from app.db.session import session_scope
from app.models import EpisodeSource, StreamContext
from app.net.client import SafeAsyncClient
from app.net.ssrf import BlockedUrl
from app.stream import health
from app.stream.concurrency import Slot
from app.stream.context import upstream_headers

log = logging.getLogger(__name__)

CHUNK_SIZE = 256 * 1024
DISCONNECT_CHECK_BYTES = 2 * 1024 * 1024
# ключ шифрования HLS — это 16 байт; всё крупное под видом ключа мы обрываем
KEY_MAX_BYTES = 64 * 1024

STREAM_TIMEOUT = httpx.Timeout(connect=5.0, read=30.0, write=10.0, pool=5.0)

CONTENT_TYPE_ALLOWLIST = frozenset(
    {
        "application/octet-stream",
        "application/vnd.apple.mpegurl",
        "application/x-mpegurl",
        "audio/mpegurl",
        "text/vtt",
        "application/x-subrip",
    }
)
CONTENT_TYPE_PREFIXES = ("video/", "audio/")

# обратно клиенту уходит только это; Set-Cookie апстрима не пересекает границу прокси
RESPONSE_HEADER_ALLOWLIST = (
    "content-type",
    "content-length",
    "content-range",
    "accept-ranges",
    "etag",
    "last-modified",
)

# имена в нижнем регистре: Starlette не склеивает дубли, отличающиеся регистром
SAFETY_HEADERS = {
    "x-content-type-options": "nosniff",
    "content-security-policy": "sandbox; default-src 'none'",
    "cross-origin-resource-policy": "same-origin",
    "referrer-policy": "no-referrer",
}

UPSTREAM_GONE_STATUSES = (401, 403, 404, 410)

_RANGE_SINGLE = re.compile(r"^bytes=(\d*)-(\d*)$", re.IGNORECASE)
_no_range_marked: set[int] = set()
_background: set[asyncio.Task] = set()


class RangeNotSatisfiable(Exception):
    """Range, который мы принципиально не обслуживаем (например, multi-range)."""


@dataclass(frozen=True, slots=True)
class RangeSpec:
    raw: str
    start: int | None
    end: int | None

    @property
    def is_suffix(self) -> bool:
        """«bytes=-N» — Safari так дочитывает moov в хвосте mp4."""
        return self.start is None


def parse_range(value: str | None) -> RangeSpec | None:
    """Разбирает заголовок Range. Возвращает None, если диапазон не задан или невнятен."""
    if not value:
        return None
    raw = value.strip()
    if "," in raw:
        # несколько диапазонов означают multipart/byteranges — собирать его мы не будем
        raise RangeNotSatisfiable("multi-range не поддерживается")

    match = _RANGE_SINGLE.match(raw)
    if match is None:
        return None  # RFC 9110: непонятный Range игнорируется, а не ломает ответ
    start_text, end_text = match.group(1), match.group(2)

    if not start_text and not end_text:
        return None
    if not start_text:
        length = int(end_text)
        if length <= 0:
            raise RangeNotSatisfiable("пустой суффиксный диапазон")
        return RangeSpec(raw=f"bytes=-{length}", start=None, end=length)

    start = int(start_text)
    if not end_text:
        return RangeSpec(raw=f"bytes={start}-", start=start, end=None)

    end = int(end_text)
    if end < start:
        raise RangeNotSatisfiable("конец диапазона меньше начала")
    return RangeSpec(raw=f"bytes={start}-{end}", start=start, end=end)


def content_type_allowed(content_type: str | None) -> bool:
    base = (content_type or "").split(";")[0].strip().lower()
    if not base:
        return False
    return base in CONTENT_TYPE_ALLOWLIST or base.startswith(CONTENT_TYPE_PREFIXES)


def get_client(request: Request) -> SafeAsyncClient:
    """Общий на процесс клиент из lifespan; на всякий случай поднимаем свой."""
    client = getattr(request.app.state, "http", None)
    if client is None:
        client = SafeAsyncClient()
        request.app.state.http = client
    return client


def ensure_proxy_enabled() -> None:
    if not settings.proxy_enabled or settings.proxy_mode == "off":
        raise ApiError(503, "proxy_disabled", "Проксирование видео отключено в настройках сервера")


@retry_on_locked()
def _persist_no_range(source_id: int) -> None:
    with session_scope() as db:
        source = db.get(EpisodeSource, source_id)
        if source is not None and source.supports_range:
            source.supports_range = 0


async def _persist_no_range_async(source_id: int) -> None:
    try:
        await asyncio.to_thread(_persist_no_range, source_id)
    except Exception:  # noqa: BLE001
        log.warning("не удалось отметить зеркало #%s как без Range", source_id, exc_info=True)


def mark_range_unsupported(source_id: int) -> None:
    """Одна отметка на процесс: зеркало без Range — это свойство зеркала, а не запроса."""
    if source_id in _no_range_marked:
        return
    _no_range_marked.add(source_id)
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        _persist_no_range(source_id)
        return
    # ссылку держим до конца: задача без ссылки может быть собрана сборщиком мусора
    task = loop.create_task(_persist_no_range_async(source_id))
    _background.add(task)
    task.add_done_callback(_background.discard)


def _upstream_failed(source_id: int, reason: str, *, status: int = 502) -> ApiError:
    health.record_fail(source_id, reason=reason)
    return ApiError(
        status,
        "upstream_unavailable",
        "Источник не отдал видео — попробуйте другое зеркало",
        extra={"reason": reason},
    )


def _client_headers(response: httpx.Response, *, cache_control: str) -> dict[str, str]:
    headers = {
        name: response.headers[name]
        for name in RESPONSE_HEADER_ALLOWLIST
        if name in response.headers
    }
    headers.update(SAFETY_HEADERS)
    headers["cache-control"] = cache_control
    return headers


async def _pump(
    response: httpx.Response,
    request: Request,
    *,
    source_id: int,
    slot: Slot | None,
    max_bytes: int | None,
) -> AsyncIterator[bytes]:
    """Перекачка тела с проверками разрыва соединения и общего времени жизни."""
    deadline = time.monotonic() + settings.stream_max_seconds
    sent = 0
    since_check = 0
    try:
        async for chunk in response.aiter_raw(CHUNK_SIZE):
            if max_bytes is not None and sent + len(chunk) > max_bytes:
                log.warning("ресурс превысил лимит %d байт, обрываем", max_bytes)
                break
            yield chunk
            sent += len(chunk)
            since_check += len(chunk)

            if since_check >= DISCONNECT_CHECK_BYTES:
                since_check = 0
                if await request.is_disconnected():
                    log.debug("клиент отключился, прекращаем перекачку")
                    break
                if time.monotonic() > deadline:
                    log.warning("превышено stream_max_seconds, обрываем поток")
                    break
    except (httpx.HTTPError, BlockedUrl):
        health.record_fail(source_id, reason="stream_broken")
        raise
    finally:
        await response.aclose()
        if slot is not None:
            slot.release()


async def proxy_asset(
    request: Request,
    ctx: StreamContext,
    url: str,
    *,
    slot: Slot | None = None,
    allow_range: bool = True,
    max_bytes: int | None = None,
    cache_control: str = "private, max-age=600",
) -> StreamingResponse:
    """Проксирует один ресурс апстрима, отдавая клиенту только разрешённые заголовки."""
    client = get_client(request)
    headers = upstream_headers(ctx)

    spec: RangeSpec | None = None
    if allow_range:
        try:
            spec = parse_range(request.headers.get("range"))
        except RangeNotSatisfiable as exc:
            if slot is not None:
                slot.release()
            raise ApiError(
                416,
                "range_not_satisfiable",
                "Такой диапазон байт мы не обслуживаем",
                headers={"Accept-Ranges": "bytes"},
            ) from exc
        if spec is not None:
            headers["Range"] = spec.raw

    started = time.monotonic()
    try:
        response, _final_url = await client.stream_with_redirects(
            "GET", url, headers=headers, timeout=STREAM_TIMEOUT
        )
    except BlockedUrl as exc:
        if slot is not None:
            slot.release()
        raise _upstream_failed(ctx.episode_source_id, exc.code) from exc
    except httpx.HTTPError as exc:
        if slot is not None:
            slot.release()
        raise _upstream_failed(ctx.episode_source_id, "network_error") from exc

    latency_ms = (time.monotonic() - started) * 1000
    try:
        if response.status_code in UPSTREAM_GONE_STATUSES:
            # именно этот набор фронт трактует как «зеркало умерло, идём к следующему»
            raise _upstream_failed(ctx.episode_source_id, f"http_{response.status_code}")
        if response.status_code == 416:
            raise ApiError(
                416,
                "range_not_satisfiable",
                "Источник не смог отдать запрошенный диапазон",
                headers={"Accept-Ranges": "bytes"},
            )
        if response.status_code >= 400 or response.status_code not in (200, 206):
            raise _upstream_failed(ctx.episode_source_id, f"http_{response.status_code}")
        if not content_type_allowed(response.headers.get("content-type")):
            raise _upstream_failed(ctx.episode_source_id, "bad_content_type")
    except BaseException:
        await response.aclose()
        if slot is not None:
            slot.release()
        raise

    upstream_ranges = response.headers.get("accept-ranges", "").lower()
    if allow_range and (
        (spec is not None and response.status_code == 200)  # Range проигнорирован
        or upstream_ranges == "none"
        or (response.status_code == 200 and not upstream_ranges)
    ):
        # перемотки на этом зеркале не будет: фронт заранее уведёт на следующее
        mark_range_unsupported(ctx.episode_source_id)

    health.record_ok(ctx.episode_source_id, latency_ms)

    client_headers = _client_headers(response, cache_control=cache_control)
    client_headers.setdefault("accept-ranges", "bytes" if allow_range else "none")

    return StreamingResponse(
        _pump(
            response,
            request,
            source_id=ctx.episode_source_id,
            slot=slot,
            max_bytes=max_bytes,
        ),
        status_code=response.status_code,
        headers=client_headers,
    )
