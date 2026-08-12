"""Фоновая нарезка кадров-превью.

Считать кадр в момент запроса картинки нельзя: это секунды ожидания на каждый
`<video>`. Поэтому запрос превью только ставит задачу и отдаёт обложку, а кадр
появляется к следующему открытию страницы. После импорта тайтла кадры считаются
сразу для всех его серий, чтобы список открывался уже с картинками.
"""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import select

from app.db.session import session_scope
from app.media import preview
from app.models import Episode
from app.workers.queue import enqueue, register

log = logging.getLogger(__name__)

KIND_EPISODE = "episode.preview"
KIND_ANIME = "anime.previews"

# на один тайтл за раз: длинные сериалы не должны занимать очередь на часы
MAX_EPISODES_PER_RUN = 60


def request_episode_preview(episode_id: int) -> None:
    """Ставит нарезку кадра, если её ещё нет в очереди."""
    if not preview.previews_available() or preview.has_preview(episode_id):
        return
    enqueue(
        KIND_EPISODE,
        {"episode_id": episode_id},
        priority=200,
        dedup_key=f"preview:{episode_id}",
        max_attempts=2,
    )


def request_anime_previews(anime_id: int) -> None:
    if not preview.previews_available():
        return
    enqueue(
        KIND_ANIME,
        {"anime_id": anime_id},
        priority=210,
        dedup_key=f"previews:{anime_id}",
        max_attempts=2,
    )


@register(KIND_EPISODE)
async def episode_preview_task(payload: dict[str, Any]) -> None:
    episode_id = int(payload["episode_id"])
    await preview.generate(episode_id)


@register(KIND_ANIME)
async def anime_previews_task(payload: dict[str, Any]) -> None:
    anime_id = int(payload["anime_id"])

    with session_scope() as db:
        episode_ids = list(
            db.scalars(
                select(Episode.id)
                .where(Episode.anime_id == anime_id)
                .order_by(Episode.season_no, Episode.number, Episode.sub_number)
                .limit(MAX_EPISODES_PER_RUN)
            ).all()
        )

    done = 0
    for episode_id in episode_ids:
        if preview.has_preview(episode_id):
            continue
        if await preview.generate(episode_id):
            done += 1

    log.info("превью тайтла #%s: готово %d из %d", anime_id, done, len(episode_ids))
