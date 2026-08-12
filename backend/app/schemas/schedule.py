"""Схемы расписания."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

ScheduleScope = Literal["all", "my", "watching"]


class CountdownOut(BaseModel):
    days: int
    hours: int
    minutes: int
    seconds: int
    total_sec: int


class ScheduleNextOut(BaseModel):
    """Ответ /schedule/next.

    server_time обязателен: клиент один раз считает расхождение своих часов с сервером
    и дальше тикает локально — без этого таймер обратного отсчёта уплывает.
    """

    server_time: datetime
    tz: str
    tz_label: str
    scope: ScheduleScope
    item: dict | None = None
    countdown: CountdownOut | None = None
