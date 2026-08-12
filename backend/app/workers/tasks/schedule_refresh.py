"""Расписание выхода серий: спрашиваем даты у каталога и материализуем их.

Задача состоит из двух шагов. Сначала сетевой: у AniList пачками спрашиваются даты
следующих серий — дата живёт ровно до выхода этой серии, поэтому одного похода при
импорте не хватает, иначе расписание застывает на первой же неделе. Потом локальный:
известные даты разворачиваются в записи schedule, а прошедшие записи закрываются.

Каталог опрашивается по разной частоте: выходящие тайтлы — часто, остальные — раз в
сутки. Редкий обход завершённых нужен не ради их дат, а ради статуса: плееры сплошь
и рядом помечают выходящий тайтл завершённым, и без переспроса он никогда бы не
попал в расписание.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.session import session_scope
from app.db.types import utcnow
from app.models import Anime, AnimeExternalId, AnimeSource, Episode, EpisodeSource, ScheduleEntry
from app.models.anime import STATUSES
from app.net.client import SafeAsyncClient
from app.parsers.registry import AdapterRegistry
from app.parsers.types import AiringUpdate
from app.services import anime_service
from app.workers.queue import enqueue, register

log = logging.getLogger(__name__)

KIND = "schedule_refresh"
DEFAULT_SEASON = 1

# как часто переспрашивать каталог о дате следующей серии
AIRING_EVERY_HOT = timedelta(hours=3)
AIRING_EVERY_COLD = timedelta(hours=24)
HOT_STATUSES = ("ongoing", "announced", "paused")
# потолок на прогон: один запрос уносит полсотни тайтлов, четырёх хватит с запасом
AIRING_LIMIT = 200
CATALOG_SLUG = "anilist"


# --------------------------------------------------------------------------- #
# Шаг первый: даты из каталога
# --------------------------------------------------------------------------- #


def airing_due(db: Session, *, limit: int = AIRING_LIMIT) -> list[dict[str, Any]]:
    """Кого пора спросить: тайтлы с внешним идентификатором, выходящие — первыми."""
    known: dict[int, dict[str, str]] = {}
    for anime_id, provider, external_id in db.execute(
        select(
            AnimeExternalId.anime_id, AnimeExternalId.provider, AnimeExternalId.external_id
        ).where(AnimeExternalId.provider.in_((CATALOG_SLUG, "mal")))
    ).all():
        if external_id:
            known.setdefault(anime_id, {})[provider] = external_id

    if not known:
        return []

    now = utcnow()
    due: list[dict[str, Any]] = []
    for anime in db.scalars(select(Anime).where(Anime.id.in_(known))).all():
        is_hot = anime.status in HOT_STATUSES
        every = AIRING_EVERY_HOT if is_hot else AIRING_EVERY_COLD
        checked = anime.airing_checked_at
        if checked is not None and now - checked < every:
            continue
        due.append(
            {
                "anime_id": anime.id,
                "hot": is_hot,
                "checked_at": checked,
                **known[anime.id],
            }
        )

    # выходящие вперёд, дальше — кого дольше всех не спрашивали
    due.sort(key=lambda row: (not row["hot"], row["checked_at"] or utcnow() - timedelta(days=365)))
    return due[:limit]


async def ask_catalog(
    due: list[dict[str, Any]], *, adapter: Any
) -> dict[int, AiringUpdate] | None:
    """Спрашивает каталог. None — каталог не ответил, отличается от «тайтла не знает»."""
    by_anilist = [row[CATALOG_SLUG] for row in due if row.get(CATALOG_SLUG)]
    by_mal = [row["mal"] for row in due if not row.get(CATALOG_SLUG) and row.get("mal")]

    updates: list[AiringUpdate] = []
    if by_anilist:
        answer = await adapter.fetch_airing(by_anilist)
        if answer is None:
            return None
        updates.extend(answer)
    if by_mal:
        answer = await adapter.fetch_airing(by_mal, by_mal=True)
        if answer is None:
            return None
        updates.extend(answer)

    index_anilist = {u.anilist_id: u for u in updates if u.anilist_id}
    index_mal = {u.mal_id: u for u in updates if u.mal_id}

    found: dict[int, AiringUpdate] = {}
    for row in due:
        update = index_anilist.get(row.get(CATALOG_SLUG, "")) or index_mal.get(row.get("mal", ""))
        if update is not None:
            found[row["anime_id"]] = update
    return found


def apply_airing(db: Session, due: list[dict[str, Any]], found: dict[int, AiringUpdate]) -> int:
    """Записывает ответы каталога. Возвращает число тайтлов, у которых дата изменилась."""
    now = utcnow()
    changed = 0

    for row in due:
        anime = db.get(Anime, row["anime_id"])
        if anime is None:
            continue

        # отметку ставим и тем, о ком каталог промолчал: иначе неизвестный ему тайтл
        # уходил бы в запрос на каждом прогоне и вытеснял оттуда остальных
        anime.airing_checked_at = now
        update = found.get(anime.id)
        if update is None:
            continue

        before = anime.next_episode_at
        anime_service.set_airing(
            anime,
            next_episode_at=update.next_episode_at,
            next_episode_no=update.next_episode_no,
        )
        if update.status in STATUSES:
            anime.status = update.status
        if not anime.episodes_total and update.episodes_total:
            anime.episodes_total = update.episodes_total
        if before != anime.next_episode_at:
            changed += 1

    return changed


# --------------------------------------------------------------------------- #
# Шаг второй: даты в записи расписания
# --------------------------------------------------------------------------- #


def refresh_schedule(db: Session) -> dict[str, int]:
    """Синхронизирует schedule с anime.next_episode_at. Возвращает счётчики изменений."""
    now = utcnow()
    created = updated = aired = 0

    # отбираем строго по наличию даты, без оглядки на статус: статус приходит от
    # источника и врёт чаще самой даты, а дата в будущем сама по себе означает,
    # что тайтл ещё выходит
    planned = db.scalars(select(Anime).where(Anime.next_episode_at.is_not(None))).all()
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


# --------------------------------------------------------------------------- #
# Задача очереди
# --------------------------------------------------------------------------- #


def _due() -> list[dict[str, Any]]:
    with session_scope() as db:
        return airing_due(db)


def _apply(due: list[dict[str, Any]], found: dict[int, AiringUpdate]) -> int:
    with session_scope() as db:
        return apply_airing(db, due, found)


def _run() -> dict[str, int]:
    with session_scope() as db:
        return refresh_schedule(db)


async def sync_airing() -> dict[str, int]:
    """Сетевой шаг целиком. Недоступность каталога — не повод ронять пересчёт."""
    due = await asyncio.to_thread(_due)
    if not due:
        return {"asked": 0, "changed": 0}

    try:
        async with SafeAsyncClient() as client:
            adapter = AdapterRegistry(client).by_slug(CATALOG_SLUG)
            if adapter is None:
                return {"asked": 0, "changed": 0}
            found = await ask_catalog(due, adapter=adapter)
    except Exception as exc:  # noqa: BLE001
        log.info("каталог не ответил про даты выхода: %s", exc.__class__.__name__)
        return {"asked": 0, "changed": 0}

    if found is None:
        return {"asked": 0, "changed": 0}
    return {"asked": len(due), "changed": await asyncio.to_thread(_apply, due, found)}


@register(KIND)
async def handle(payload: dict[str, Any]) -> None:
    del payload
    net = await sync_airing()
    # SQLite-сессия синхронная — уводим её с цикла событий
    stats = await asyncio.to_thread(_run)
    log.info(
        "расписание обновлено: спрошено %d, дат изменено %d, записей +%d, изменено %d, вышло %d",
        net["asked"],
        net["changed"],
        stats["created"],
        stats["updated"],
        stats["aired"],
    )


def enqueue_refresh(*, delay_sec: float = 0.0) -> int | None:
    """Ставит пересчёт в очередь; параллельные постановки схлопываются по dedup_key."""
    return enqueue(KIND, {}, delay_sec=delay_sec, dedup_key=KIND)
