"""Схемы аутентификации."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.security.passwords import (
    MAX_LENGTH,
    MIN_LENGTH,
    USERNAME_MAX,
    USERNAME_MIN,
    USERNAME_PATTERN,
)


class RegisterRequest(BaseModel):
    username: str = Field(
        min_length=USERNAME_MIN, max_length=USERNAME_MAX, pattern=USERNAME_PATTERN
    )
    password: str = Field(min_length=MIN_LENGTH, max_length=MAX_LENGTH)
    invite_code: str | None = None


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=USERNAME_MAX)
    password: str = Field(min_length=1, max_length=MAX_LENGTH)
    remember_me: bool = True


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=MAX_LENGTH)
    new_password: str = Field(min_length=MIN_LENGTH, max_length=MAX_LENGTH)


class UserSettings(BaseModel):
    tz: str = "Europe/Moscow"
    autoplay: bool = True
    preferred_quality: str | None = "1080p"
    preferred_audio: str | None = None
    list_sort: str = "last_watched"
    per_page: int = 12
    skip_mode: Literal["off", "button", "auto_opening", "auto_all"] = "button"


class UpdateMeRequest(BaseModel):
    settings: UserSettings


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    display_name: str
    avatar_initials: str
    plan_badge: str | None = None
    settings: dict
    sources_connected: int = 0
    titles_in_lists: int = 0
    created_at: datetime
