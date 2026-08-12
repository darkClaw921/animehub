"""Схемы списков пользователя."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

ListStatus = Literal["watching", "planned", "completed", "on_hold", "dropped"]
ListSort = Literal["last_watched", "updated", "added", "title", "score", "progress"]


class ListUpsertRequest(BaseModel):
    """Тело PUT /me/lists/{anime_id}.

    status необязателен: сервер сам решает, куда положить тайтл при первом добавлении.
    Пустые и заданные явно значения различаются через model_fields_set, поэтому
    score=null действительно снимает оценку, а отсутствие поля её не трогает.
    """

    status: ListStatus | None = None
    score: float | None = Field(default=None, ge=0, le=10)
    episodes_watched: int | None = Field(default=None, ge=0, le=10_000)
    notify_new_episodes: bool | None = None
    preferred_site_id: int | None = Field(default=None, ge=1)
    preferred_audio_label: str | None = Field(default=None, max_length=80)


class MarkNewEpisodesRequest(BaseModel):
    """Тело POST /me/new-episodes/mark-all-watched; ids позволяют отменить операцию."""

    ids: list[int] | None = Field(default=None, max_length=500)
    watched: bool = True
