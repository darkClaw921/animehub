"""Схемы прогресса просмотра."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

# сутки — потолок для позиции и длительности: всё, что больше, точно мусор
MAX_SECONDS = 86_400


class ProgressSaveRequest(BaseModel):
    position_sec: int = Field(ge=0, le=MAX_SECONDS)
    duration_sec: int | None = Field(default=None, ge=1, le=MAX_SECONDS)
    mirror_id: int | None = Field(default=None, ge=1)
    quality: str | None = Field(default=None, max_length=8)
    audio_label: str | None = Field(default=None, max_length=80)


class ProgressSaveOut(BaseModel):
    """Ответ PUT /progress/episodes/{id}.

    saved_at и percent приходят всегда, в том числе при skipped=true: индикатор
    «Прогресс сохранён · 12:34» в плеере не должен замирать из-за троттлинга.
    """

    episode_id: int
    anime_id: int
    episode_number: int
    position_sec: int
    position_label: str
    duration_sec: int | None = None
    percent: float
    is_watched: bool
    skipped: bool
    saved_at: datetime
    saved_at_label: str
    server_time: datetime
    remaining_sec: int = 0
    remaining_label: str = ""
    episodes_watched: int = 0
    episodes_total: int = 0
    list_status: str | None = None


class WatchedRequest(BaseModel):
    watched: bool = True


class BulkWatchedRequest(BaseModel):
    """«Просмотрел всё до серии N» и обратная операция."""

    watched: bool = True
    anime_id: int | None = Field(default=None, ge=1)
    episode_ids: list[int] | None = Field(default=None, max_length=500)
    up_to_number: int | None = Field(default=None, ge=0)
    scope: Literal["all", "regular", "aired"] | None = None

    @model_validator(mode="after")
    def _need_target(self) -> BulkWatchedRequest:
        if self.anime_id is None and not self.episode_ids:
            raise ValueError("нужен anime_id или episode_ids")
        return self
