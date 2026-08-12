"""Повторный обход подключённых источников.

Отсюда берутся блоки «Новые серии в ваших тайтлах» и «Вышло, пока вас не было»,
а также статусы источников на карточке тайтла.
"""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

from sqlalchemy import select

from app.db.retry import retry_on_locked
from app.db.session import session_scope
from app.db.types import utcnow
from app.models import (
    Anime,
    AnimeSource,
    Episode,
    EpisodeEvent,
    EpisodeSource,
    SourceSite,
    SyncRun,
)
from app.net.client import SafeAsyncClient
from app.parsers.dedup import Outcome, classify, load_existing_keys
from app.parsers.registry import AdapterRegistry
from app.resolvers.registry import mirror_is_playable
from app.security.sanitize import clean_title
from app.services import anime_service, skips_service
from app.workers.queue import enqueue, register

log = logging.getLogger(__name__)

# как часто возвращаться к источнику в зависимости от состояния тайтла
INTERVALS = {
    "ongoing": timedelta(hours=3),
    "announced": timedelta(hours=24),
    "released": timedelta(days=7),
    "paused": timedelta(days=3),
}
MAX_INTERVAL = timedelta(days=7)
STALE_ONGOING = timedelta(hours=24)
STALE_RELEASED = timedelta(days=14)
DISABLE_AFTER_FAILURES = 5


@register("source.resync")
async def resync_source_task(payload: dict[str, Any]) -> None:
    source_id = int(payload["source_id"])

    with session_scope() as db:
        source = db.get(AnimeSource, source_id)
        if source is None or source.status == "disabled":
            return
        anime = db.get(Anime, source.anime_id)
        site = db.get(SourceSite, source.site_id)
        if anime is None or site is None or not site.is_enabled:
            return

        source.status = "syncing"
        url = source.url
        anime_id = anime.id
        anime_status = anime.status
        episodes_total = anime.episodes_total
        run = SyncRun(anime_source_id=source.id, status="running")
        db.add(run)
        db.flush()
        run_id = run.id

    added = duplicates = errors = 0

    try:
        async with SafeAsyncClient() as client:
            adapter = AdapterRegistry(client).for_url(url)
            with session_scope() as db:
                existing = load_existing_keys(db, anime_id)
            seen: set[tuple[int, str, int, int]] = set()

            async for episode in adapter.fetch_episodes(url, None):
                decision = classify(
                    episode,
                    existing_keys=existing,
                    seen_keys=seen,
                    episodes_total=episodes_total,
                )
                seen.add(episode.key)

                if decision.outcome is Outcome.DUPLICATE:
                    duplicates += 1
                    # Сама серия уже в библиотеке, а вот зеркало именно этого источника
                    # могло не появиться вовсе или быть записано тогда, когда его плеер
                    # мы раскрывать ещё не умели. Пропустив дубликат целиком, мы бы
                    # навсегда оставили серию, которую видно, но нельзя открыть.
                    _store_new_episode(source_id, episode)
                    continue
                if decision.outcome is Outcome.ERROR:
                    errors += 1
                    continue

                # серию, вызвавшую сомнения у классификатора, теряем не мы, а пользователь:
                # она попадает в библиотеку, но помеченной, а не наравне с проверенными
                if _store_new_episode(
                    source_id, episode, needs_review=decision.outcome is Outcome.NEEDS_REVIEW
                ):
                    added += 1
    except Exception as exc:  # noqa: BLE001
        log.info("ресинхронизация источника #%s не удалась: %s", source_id, exc.__class__.__name__)
        _mark_failure(source_id, run_id, exc.__class__.__name__)
        return

    _mark_success(source_id, run_id, anime_status, added, duplicates, errors)


@retry_on_locked()
def _store_new_episode(source_id: int, episode, *, needs_review: bool = False) -> bool:  # noqa: ANN001
    """Добавляет серию и зеркало. Возвращает True, если серия действительно новая."""
    with session_scope() as db:
        source = db.get(AnimeSource, source_id)
        if source is None:
            return False

        row = db.scalar(
            select(Episode).where(
                Episode.anime_id == source.anime_id,
                Episode.season_no == episode.season,
                Episode.category == episode.category,
                Episode.number == episode.number,
                Episode.sub_number == episode.sub_number,
            )
        )
        is_new = row is None
        if row is None:
            row = Episode(
                anime_id=source.anime_id,
                season_no=episode.season,
                number=episode.number,
                sub_number=episode.sub_number,
                category=episode.category,
                title_ru=clean_title(episode.title),
                duration_sec=episode.duration_sec,
                aired_at=episode.aired_at,
                status="needs_review" if needs_review else "published",
            )
            db.add(row)
            db.flush()
            db.add(EpisodeEvent(anime_id=source.anime_id, episode_id=row.id, kind="new_episode"))

        # Тайминги дописываем и уже известным сериям: сайт мог проставить их позже, чем
        # мы забрали список, а раньше они попадали в базу только вместе с новой серией —
        # то есть у давно импортированного тайтла не появлялись никогда.
        if episode.opening or episode.ending:
            skips_service.store_from_source(
                db,
                row.id,
                opening=episode.opening,
                ending=episode.ending,
                source_slug=skips_service.site_slug_of(db, source.site_id),
                ref_duration_sec=episode.duration_sec or row.duration_sec or 0,
            )

        external_key = episode.page_url or f"{source.id}-{episode.number}"
        exists = db.scalar(
            select(EpisodeSource.id).where(
                EpisodeSource.episode_id == row.id,
                EpisodeSource.site_id == source.site_id,
                EpisodeSource.external_key == external_key,
            )
        )
        qualities = {s.quality: s.url for s in episode.streams if s.url}
        playable = mirror_is_playable(qualities, episode.embed_url)

        if exists is not None:
            # зеркало уже есть — но поддержка его плеера могла появиться позже,
            # чем оно было записано, и тогда пометку нужно обновить
            mirror = db.get(EpisodeSource, exists)
            if mirror is not None and playable and not mirror.is_playable:
                mirror.is_playable = 1
                mirror.priority = min(mirror.priority, 10)
        else:
            db.add(
                EpisodeSource(
                    episode_id=row.id,
                    anime_source_id=source.id,
                    site_id=source.site_id,
                    page_url=episode.page_url,
                    embed_url=episode.embed_url,
                    external_key=external_key,
                    title_on_source=clean_title(episode.title),
                    quality_max=episode.quality_max,
                    qualities_json=qualities or None,
                    audio_label=episode.audio_label,
                    duration_sec=episode.duration_sec,
                    stream_kind=(episode.streams[0].kind if episode.streams else "hls"),
                    is_playable=1 if playable else 0,
                    priority=10 if playable else 100,
                    last_seen_at=utcnow(),
                )
            )
        return is_new


@retry_on_locked()
def _mark_success(
    source_id: int, run_id: int, anime_status: str, added: int, duplicates: int, errors: int
) -> None:
    with session_scope() as db:
        source = db.get(AnimeSource, source_id)
        run = db.get(SyncRun, run_id)
        if source is None:
            return

        now = utcnow()
        interval = INTERVALS.get(anime_status, INTERVALS["released"])
        source.status = "synced"
        source.last_synced_at = now
        source.last_success_at = now
        source.sync_interval_sec = int(interval.total_seconds())
        source.next_sync_at = now + interval
        source.fail_count = 0
        source.error_code = ""
        source.error_message = ""

        if run is not None:
            run.finished_at = now
            run.status = "done"
            run.added = added
            run.duplicates = duplicates
            run.errors = errors

        anime_service.recount(db, source.anime_id)

    if added:
        log.info("источник #%s: добавлено новых серий — %d", source_id, added)


@retry_on_locked()
def _mark_failure(source_id: int, run_id: int, code: str) -> None:
    with session_scope() as db:
        source = db.get(AnimeSource, source_id)
        run = db.get(SyncRun, run_id)
        if source is None:
            return

        now = utcnow()
        source.fail_count += 1
        source.last_synced_at = now
        source.error_code = code
        source.error_message = "Источник не ответил при повторном разборе"

        # каждая неудача отодвигает следующую попытку вдвое, но не дальше недели
        base = INTERVALS["released"]
        delay = min(base * (2**source.fail_count), MAX_INTERVAL)
        source.next_sync_at = now + delay

        if source.fail_count >= DISABLE_AFTER_FAILURES:
            source.status = "disabled"
            source.error_message = "Источник отключён после серии неудачных обращений"
        else:
            source.status = "error"

        if run is not None:
            run.finished_at = now
            run.status = "failed"


@retry_on_locked()
def mark_stale_sources() -> int:
    """Помечает давно не обновлявшиеся источники — статус виден на карточке тайтла."""
    now = utcnow()
    marked = 0
    with session_scope() as db:
        rows = db.scalars(
            select(AnimeSource).where(AnimeSource.status.in_(("synced", "syncing")))
        ).all()
        for source in rows:
            anime = db.get(Anime, source.anime_id)
            if anime is None or source.last_success_at is None:
                continue
            limit = STALE_ONGOING if anime.status == "ongoing" else STALE_RELEASED
            if now - source.last_success_at > limit:
                source.status = "stale"
                marked += 1
    return marked


def enqueue_due_sources(limit: int = 20) -> int:
    """Ставит в очередь источники, которым подошло время обновления."""
    now = utcnow()
    with session_scope() as db:
        rows = db.scalars(
            select(AnimeSource)
            .where(
                AnimeSource.status.notin_(("disabled", "syncing")),
                AnimeSource.next_sync_at.is_not(None),
                AnimeSource.next_sync_at <= now,
            )
            .order_by(AnimeSource.next_sync_at)
            .limit(limit)
        ).all()
        ids = [row.id for row in rows]

    for source_id in ids:
        enqueue(
            "source.resync",
            {"source_id": source_id},
            priority=200,
            dedup_key=f"resync-{source_id}",
        )
    return len(ids)
