"""Пересчёт таблицы расписания по уже известным датам выхода.

Сетевым наполнением занимается модуль импорта: он проставляет anime.next_episode_at и
next_episode_no. Эта задача только материализует их в schedule и подтягивает факты —
привязку к канонической серии и число появившихся зеркал.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.session import session_scope
from app.db.types import utcnow
from app.models import Anime, AnimeSource, Episode, EpisodeSource, ScheduleEntry
from app.workers.queue import enqueue, register

log = logging.getLogger(__name__)

KIND = "schedule_refresh"
DEFAULT_SEASON = 1


def refresh_schedule(db: Session) -> dict[str, int]:
    """Синхронизирует schedule с anime.next_episode_at. Возвращает счётчики изменений."""
    now = utcnow()
    created = updated = aired = 0

    planned = db.scalars(
        select(Anime).where(Anime.next_episode_at.is_not(None), Anime.status != "released")
    ).all()
    anime_ids = [a.id for a in planned]

    # ожидаемые площадки: где тайтл уже подключён, там серия и появится
    expected: dict[int, list[int]] = {}
    if anime_ids:
        for anime_id, site_id in db.execute(
            select(AnimeSource.anime_id, AnimeSource.site_id)
            .where(AnimeSource.anime_id.in_(anime_ids))
            .distinct()
        ).all():
            expected.setdefault(anime_id, []).append(site_id)

    existing: dict[tuple[int, int], ScheduleEntry] = {}
    if anime_ids:
        existing = {
            (e.anime_id, e.episode_no): e
            for e in db.scalars(
                select(ScheduleEntry).where(
                    ScheduleEntry.anime_id.in_(anime_ids),
                    ScheduleEntry.season_no == DEFAULT_SEASON,
                )
            ).all()
        }

    for anime in planned:
        episode_no = anime.next_episode_no or (anime.episodes_aired + 1) or 1
        entry = existing.get((anime.id, episode_no))
        if entry is None:
            entry = ScheduleEntry(
                anime_id=anime.id,
                season_no=DEFAULT_SEASON,
                episode_no=episode_no,
                airs_at=anime.next_episode_at,
            )
            db.add(entry)
            created += 1
        else:
            updated += 1

        entry.airs_at = anime.next_episode_at
        entry.tz = anime.airing_tz
        entry.source_of_truth = entry.source_of_truth or "anime"
        site_ids = expected.get(anime.id, [])
        entry.expected_site_ids_json = site_ids
        entry.expected_sites_count = len(site_ids) or anime.sources_count

        # каноническая серия может уже существовать — тогда таймер ведёт прямо на неё
        if entry.episode_id is None:
            entry.episode_id = db.scalar(
                select(Episode.id).where(
                    Episode.anime_id == anime.id,
                    Episode.season_no == DEFAULT_SEASON,
                    Episode.category == "regular",
                    Episode.number == episode_no,
                    Episode.sub_number == 0,
                )
            )

    db.flush()

    # факт выхода: считаем зеркала и закрываем прошедшие записи
    pending = db.scalars(
        select(ScheduleEntry).where(
            ScheduleEntry.status == "scheduled", ScheduleEntry.airs_at <= now
        )
    ).all()
    for entry in pending:
        if entry.episode_id is not None:
            entry.sources_count = (
                db.scalar(
                    select(func.count())
                    .select_from(EpisodeSource)
                    .where(EpisodeSource.episode_id == entry.episode_id)
                )
                or 0
            )
        entry.status = "aired"
        aired += 1

    return {"created": created, "updated": updated, "aired": aired}


def _run() -> dict[str, int]:
    with session_scope() as db:
        return refresh_schedule(db)


@register(KIND)
async def handle(payload: dict[str, Any]) -> None:
    del payload
    # SQLite-сессия синхронная — уводим её с цикла событий
    stats = await asyncio.to_thread(_run)
    log.info(
        "расписание обновлено: +%d, изменено %d, вышло %d",
        stats["created"],
        stats["updated"],
        stats["aired"],
    )


def enqueue_refresh(*, delay_sec: float = 0.0) -> int | None:
    """Ставит пересчёт в очередь; параллельные постановки схлопываются по dedup_key."""
    return enqueue(KIND, {}, delay_sec=delay_sec, dedup_key=KIND)
