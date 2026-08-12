"""Кадр из самой серии — превью для плеера и списков.

Без него `<video>` до первого нажатия показывает чёрный прямоугольник: обложка тайтла
вертикальная и в кадр 16:9 не ложится, а превью серии отдаёт далеко не каждый источник.
Поэтому кадр берётся из потока: сегмент HLS скачивается нашим же защищённым клиентом
и распаковывается ffmpeg — сам ffmpeg в сеть не ходит, он получает готовые байты на stdin.

Кадр берётся не с начала: первые секунды это студийные логотипы и чёрное поле.
Готовые файлы лежат в data_dir/previews и переживают перезапуск контейнера.
"""

from __future__ import annotations

import asyncio
import logging
import re
import shutil
from functools import lru_cache
from pathlib import Path
from urllib.parse import urljoin

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db.session import session_scope
from app.models import Episode, EpisodeSource
from app.net.client import LIMIT_M3U8, SafeAsyncClient
from app.resolvers.base import ResolvedStreamData
from app.resolvers.registry import resolve_stream

log = logging.getLogger(__name__)

LIMIT_SEGMENT = 16 * 1024 * 1024
# доля длительности, с которой берём кадр: начало серии — это заставки и логотипы
FRAME_AT = 0.18
FFMPEG_TIMEOUT_SEC = 30.0
FETCH_TIMEOUT_SEC = 45.0

_ATTR_RE = re.compile(r'([A-Z0-9-]+)=("[^"]*"|[^,]*)')
_BANDWIDTH_RE = re.compile(r"BANDWIDTH=(\d+)")

# ffmpeg дорог по процессору: даже при нескольких воркерах очереди кадры считаем по одному
_ffmpeg_gate = asyncio.Semaphore(1)


def previews_dir() -> Path:
    return settings.data_dir / "previews"


def preview_path(episode_id: int) -> Path:
    return previews_dir() / f"{episode_id}.jpg"


def has_preview(episode_id: int) -> bool:
    path = preview_path(episode_id)
    return path.is_file() and path.stat().st_size > 0


@lru_cache(maxsize=1)
def ffmpeg_binary() -> str:
    """Путь к ffmpeg либо пустая строка. Без него превью просто не генерируются."""
    return shutil.which(settings.ffmpeg_path) or ""


def previews_available() -> bool:
    return bool(settings.preview_enabled and ffmpeg_binary())


# --- разбор плейлистов -------------------------------------------------------------


def _parse_master(text: str, base: str) -> list[tuple[int, str]]:
    """Мастер-плейлист → [(битрейт, адрес варианта)], от самого лёгкого."""
    variants: list[tuple[int, str]] = []
    pending: int | None = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.upper().startswith("#EXT-X-STREAM-INF"):
            match = _BANDWIDTH_RE.search(line)
            pending = int(match.group(1)) if match else 0
            continue
        if line.startswith("#"):
            continue
        if pending is not None:
            variants.append((pending, urljoin(base, line)))
            pending = None
    return sorted(variants)


def _parse_media(text: str, base: str) -> tuple[str, list[tuple[float, str]], bool]:
    """Медиаплейлист → (init-сегмент, [(длительность, адрес)], зашифрован ли)."""
    init_url = ""
    segments: list[tuple[float, str]] = []
    encrypted = False
    duration = 0.0

    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        upper = line.upper()
        if upper.startswith("#EXTINF"):
            value = line.split(":", 1)[1].split(",")[0] if ":" in line else "0"
            try:
                duration = float(value)
            except ValueError:
                duration = 0.0
            continue
        if upper.startswith("#EXT-X-KEY"):
            attrs = dict(_ATTR_RE.findall(line.split(":", 1)[1] if ":" in line else ""))
            method = attrs.get("METHOD", "").strip('"').upper()
            if method and method != "NONE":
                encrypted = True
            continue
        if upper.startswith("#EXT-X-MAP"):
            attrs = dict(_ATTR_RE.findall(line.split(":", 1)[1] if ":" in line else ""))
            uri = attrs.get("URI", "").strip('"')
            if uri:
                init_url = urljoin(base, uri)
            continue
        if line.startswith("#"):
            continue
        segments.append((duration, urljoin(base, line)))
        duration = 0.0

    return init_url, segments, encrypted


def pick_segment(segments: list[tuple[float, str]]) -> str:
    """Сегмент примерно на FRAME_AT длительности, но никогда не первый."""
    if not segments:
        return ""
    if len(segments) <= 2:
        return segments[-1][1]

    total = sum(duration for duration, _ in segments)
    if total <= 0:
        return segments[max(1, int(len(segments) * FRAME_AT))][1]

    target = total * FRAME_AT
    passed = 0.0
    for index, (duration, url) in enumerate(segments):
        passed += duration
        if passed >= target and index > 0:
            return url
    return segments[1][1]


# --- получение байтов, из которых декодируется кадр ---------------------------------


async def _frame_source(client: SafeAsyncClient, data: ResolvedStreamData) -> bytes:
    """Кусок медиапотока, которого хватит ffmpeg на один кадр."""
    headers = dict(data.req_headers)

    if data.stream_kind != "hls":
        # у mp4 берём начало файла: если moov в хвосте, ffmpeg честно ничего не отдаст
        result = await client.fetch(
            data.stream_url,
            headers={**headers, "Range": "bytes=0-4194303"},
            max_bytes=LIMIT_SEGMENT,
        )
        return result.content if result.status_code < 400 else b""

    playlist = await client.fetch(data.stream_url, headers=headers, max_bytes=LIMIT_M3U8)
    if playlist.status_code >= 400:
        return b""
    text = playlist.content.decode("utf-8", errors="replace")

    variants = _parse_master(text, playlist.url)
    if variants:
        # для кадра берём самый лёгкий вариант: качество картинки тут вторично
        variant = await client.fetch(variants[0][1], headers=headers, max_bytes=LIMIT_M3U8)
        if variant.status_code >= 400:
            return b""
        text = variant.content.decode("utf-8", errors="replace")
        base = variant.url
    else:
        base = playlist.url

    init_url, segments, encrypted = _parse_media(text, base)
    if encrypted or not segments:
        return b""

    segment_url = pick_segment(segments)
    if not segment_url:
        return b""

    payload = b""
    if init_url:
        # фрагментированный mp4 без init-сегмента не декодируется
        init = await client.fetch(init_url, headers=headers, max_bytes=LIMIT_SEGMENT)
        if init.status_code < 400:
            payload += init.content

    segment = await client.fetch(segment_url, headers=headers, max_bytes=LIMIT_SEGMENT)
    if segment.status_code >= 400:
        return b""
    return payload + segment.content


async def _encode_frame(payload: bytes) -> bytes:
    """Первый декодируемый кадр из куска потока → jpeg."""
    binary = ffmpeg_binary()
    if not binary or not payload:
        return b""

    args = [
        binary,
        "-v", "error",
        "-protocol_whitelist", "pipe",
        "-i", "pipe:0",
        "-frames:v", "1",
        "-vf", f"scale={settings.preview_width}:-2",
        "-f", "mjpeg",
        "-q:v", "4",
        "pipe:1",
    ]

    async with _ffmpeg_gate:
        process = await asyncio.create_subprocess_exec(
            *args,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            stdout, stderr = await asyncio.wait_for(
                process.communicate(payload), timeout=FFMPEG_TIMEOUT_SEC
            )
        except TimeoutError:
            process.kill()
            await process.wait()
            log.info("ffmpeg не уложился в %.0f с", FFMPEG_TIMEOUT_SEC)
            return b""

    if process.returncode != 0 or not stdout:
        log.info("ffmpeg не отдал кадр: %s", stderr.decode("utf-8", errors="replace")[:200])
        return b""
    return stdout


# --- точка входа -------------------------------------------------------------------


def playable_mirror_ids(db: Session, episode_id: int) -> list[int]:
    return list(
        db.scalars(
            select(EpisodeSource.id)
            .where(
                EpisodeSource.episode_id == episode_id,
                EpisodeSource.is_playable == 1,
                EpisodeSource.health != "unavailable",
            )
            .order_by(EpisodeSource.priority, EpisodeSource.id)
        ).all()
    )


async def _resolve(mirror_id: int) -> ResolvedStreamData | None:
    """Резолв в отдельной короткой сессии: качать сегмент будем уже без открытой базы."""
    with session_scope() as db:
        mirror = db.get(EpisodeSource, mirror_id)
        if mirror is None:
            return None
        try:
            return await resolve_stream(db, mirror, quality=None)
        except Exception:  # noqa: BLE001
            log.exception("резолв зеркала #%s под превью не удался", mirror_id)
            return None


async def generate(episode_id: int) -> bool:
    """Считает и кладёт на диск кадр серии. False — если играть нечего или ffmpeg не смог."""
    if not previews_available():
        return False
    if has_preview(episode_id):
        return True

    with session_scope() as db:
        if db.get(Episode, episode_id) is None:
            return False
        mirror_ids = playable_mirror_ids(db, episode_id)

    if not mirror_ids:
        return False

    frame = b""
    async with SafeAsyncClient() as client:
        for mirror_id in mirror_ids[:3]:
            data = await _resolve(mirror_id)
            if data is None:
                continue
            try:
                payload = await asyncio.wait_for(
                    _frame_source(client, data), timeout=FETCH_TIMEOUT_SEC
                )
            except Exception:  # noqa: BLE001
                log.info("не удалось забрать кусок потока зеркала #%s", mirror_id)
                continue
            frame = await _encode_frame(payload)
            if frame:
                break

    if not frame:
        return False

    path = preview_path(episode_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    # пишем через временный файл: параллельный запрос не должен прочитать половину кадра
    temporary = path.with_suffix(".part")
    temporary.write_bytes(frame)
    temporary.replace(path)
    log.info("превью серии #%s готово (%d КБ)", episode_id, len(frame) // 1024)
    return True
