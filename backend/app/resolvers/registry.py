"""Реестр резолверов и кеш резолва.

Кеш нужен не ради скорости первой версии (резолверы локальные), а ради того,
чтобы переключение качества и перезапрос билета после token_expired не заставляли
источник заново отдавать одно и то же.
"""

from __future__ import annotations

import logging
from datetime import timedelta
from urllib.parse import urlsplit

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db.types import utcnow
from app.models import EpisodeSource, ResolvedStream
from app.resolvers.anilibria import AniLibriaResolver
from app.resolvers.aser import AserResolver
from app.resolvers.base import (
    ResolvedStreamData,
    StreamResolver,
    base_of,
    is_safe_url,
    site_hosts,
)
from app.resolvers.generic import GenericResolver

log = logging.getLogger(__name__)

CACHE_TTL_SEC = 1800

# порядок важен: сначала знающие конкретный сайт, generic — последним
RESOLVERS: tuple[StreamResolver, ...] = (
    AniLibriaResolver(),
    AserResolver(),
    GenericResolver(),
)

# хосты плееров, которые кто-то из резолверов умеет раскрыть
EMBED_HOSTS: frozenset[str] = frozenset().union(*(r.embed_hosts for r in RESOLVERS))


def embed_is_supported(url: str | None) -> bool:
    """Знаем ли мы, как достать поток из такого адреса плеера.

    Спрашивает импорт: прямой ссылки в разметке нет, но зеркало всё равно играбельно,
    потому что резолвер раскроет плеер в момент запроса билета.
    """
    if not url:
        return False
    host = (urlsplit(url).hostname or "").lower().removeprefix("www.")
    return host in EMBED_HOSTS


def mirror_is_playable(qualities: object, embed_url: str | None) -> bool:
    """Сможем ли мы проиграть такое зеркало.

    Правило одно на весь проект: прямые ссылки в разметке либо плеер, который
    резолвер раскроет позже. Импорт, повторный импорт и ресинхронизация обязаны
    отвечать на этот вопрос одинаково — иначе серия, добавленная фоном, молча
    оказывается недоступной.
    """
    if isinstance(qualities, dict | list) and qualities:
        return True
    return embed_is_supported(embed_url)


def pick_resolver(episode_source: EpisodeSource) -> StreamResolver | None:
    for resolver in RESOLVERS:
        try:
            if resolver.can_handle(episode_source):
                return resolver
        except Exception:  # noqa: BLE001
            log.exception("резолвер %s упал на проверке зеркала #%s", resolver.name, episode_source.id)
    return None


def _from_cache(db: Session, source_id: int, quality: str | None) -> ResolvedStream | None:
    stmt = select(ResolvedStream).where(
        ResolvedStream.episode_source_id == source_id,
        ResolvedStream.expires_at > utcnow(),
    )
    if quality:
        stmt = stmt.where(ResolvedStream.quality == quality)
    row = db.scalars(stmt.order_by(ResolvedStream.resolved_at.desc()).limit(1)).first()
    if row is None:
        return None
    if not is_safe_url(row.stream_url):
        db.delete(row)
        return None
    return row


def _store(db: Session, source_id: int, data: ResolvedStreamData) -> None:
    db.execute(
        delete(ResolvedStream).where(
            ResolvedStream.episode_source_id == source_id,
            ResolvedStream.quality == data.quality,
        )
    )
    db.add(
        ResolvedStream(
            episode_source_id=source_id,
            quality=data.quality,
            stream_url=data.stream_url,
            stream_kind=data.stream_kind,
            base_url=data.base_url,
            req_headers_json=dict(data.req_headers),
            resolver=data.resolver,
            resolved_at=utcnow(),
            expires_at=utcnow() + timedelta(seconds=CACHE_TTL_SEC),
            last_used_at=utcnow(),
        )
    )


def _extra_hosts(episode_source: EpisodeSource, data: ResolvedStreamData) -> set[str]:
    hosts = set(data.extra_hosts)
    host = urlsplit(data.stream_url).hostname
    if host:
        hosts.add(host.lower())
    return hosts


async def resolve_stream(
    db: Session,
    episode_source: EpisodeSource,
    quality: str | None = None,
    *,
    use_cache: bool = True,
) -> ResolvedStreamData | None:
    """Прямая ссылка на поток зеркала либо None, если играть нечего."""
    if not episode_source.is_playable:
        return None

    if use_cache and quality:
        cached = _from_cache(db, episode_source.id, quality)
        if cached is not None:
            cached.last_used_at = utcnow()
            data = ResolvedStreamData(
                stream_url=cached.stream_url,
                stream_kind=cached.stream_kind,
                base_url=cached.base_url or base_of(cached.stream_url),
                req_headers=dict(cached.req_headers_json or {}),
                quality=cached.quality,
                duration_sec=episode_source.duration_sec,
                extra_hosts=site_hosts(episode_source),
                resolver=cached.resolver,
            )
            data.extra_hosts = _extra_hosts(episode_source, data)
            return data

    resolver = pick_resolver(episode_source)
    if resolver is None:
        return None

    try:
        data = await resolver.resolve(episode_source, quality)
    except Exception:  # noqa: BLE001
        log.exception("резолвер %s не смог разобрать зеркало #%s", resolver.name, episode_source.id)
        return None

    if data is None or not is_safe_url(data.stream_url):
        return None

    data.resolver = data.resolver or resolver.name
    data.base_url = data.base_url or base_of(data.stream_url)
    data.extra_hosts = _extra_hosts(episode_source, data)
    _store(db, episode_source.id, data)
    return data
