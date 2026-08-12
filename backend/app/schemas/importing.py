"""Схемы импорта по ссылке."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class DetectRequest(BaseModel):
    url: str = Field(min_length=4, max_length=4096)


class DetectResponse(BaseModel):
    site: dict[str, Any] | None
    url_kind: str
    normalized_url: str
    supported: bool
    support_level: str
    message: str = ""


class CreateJobRequest(BaseModel):
    url: str | None = Field(default=None, max_length=4096)
    urls: list[str] | None = None
    anime_id: int | None = None


class AddLinkRequest(BaseModel):
    url: str = Field(min_length=4, max_length=4096)


class SelectRequest(BaseModel):
    mode: Literal["all", "new", "none"] = "new"
    ids: list[int] | None = None


class SelectOneRequest(BaseModel):
    selected: bool


class MatchRequest(BaseModel):
    anime_id: int | None = None
    candidate_id: int | None = None


class ConfirmRequest(BaseModel):
    add_to_list: Literal["watching", "planned", "completed", "on_hold", "dropped"] | None = None


class JobEventOut(BaseModel):
    seq: int
    ts: datetime
    level: str
    event: str
    code: str
    params: dict[str, Any] = Field(default_factory=dict)


class JobLinkOut(BaseModel):
    id: int
    url: str
    site_name: str
    is_primary: bool
    status: str
    note: str = ""
    error_code: str = ""
    error_message: str = ""
    episodes_listed: int = 0
    actions: list[str] = Field(default_factory=list)


class JobCandidateOut(BaseModel):
    id: int
    anime_id: int | None
    title: str
    year: int | None
    kind: str
    episodes_total: int
    poster_url: str
    confidence_pct: int
    is_selected: bool


class JobEpisodeOut(BaseModel):
    id: int
    number: int
    sub_number: int
    season_no: int
    category: str
    display_number: str
    title: str
    source_labels: str
    duration_sec: int | None
    aired_at: datetime | None
    status: str
    status_label: str
    error_message: str = ""
    quality: str = ""
    selected: bool


class JobOut(BaseModel):
    public_id: str
    status: str
    current_step: str
    step_states: dict[str, str]
    progress_pct: int
    eta_sec: int | None
    episodes_expected: int
    episodes_processed: int
    pages_done: int
    pages_total: int
    found_count: int
    duplicate_count: int
    error_count: int
    needs_review_count: int
    selected_count: int
    existing_episodes_count: int
    will_add_count: int
    will_total_count: int
    integrity_ok: bool
    integrity_report: dict[str, Any] | None
    match_confidence_pct: int | None
    anime_id: int | None
    anime_title: str = ""
    candidate_poster_url: str = ""
    target_mode: str
    detected_site: dict[str, Any] | None
    error_code: str = ""
    error_message: str = ""
    draft_saved_at: datetime | None
    created_at: datetime
    is_owner: bool
    requires_login: bool
    links: list[JobLinkOut]
    candidates: list[JobCandidateOut]
    events: list[JobEventOut]
    last_event_seq: int
