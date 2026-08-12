"""Схемы выдачи билета воспроизведения."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class SubtitleTrackOut(BaseModel):
    id: int
    label: str
    lang: str
    format: str
    url: str
    is_default: bool = False


class StreamTicketOut(BaseModel):
    """Ответ /episodes/{id}/stream — всё, что нужно плееру для старта."""

    ctx_token: str
    playback_url: str
    kind: str
    duration_sec: int | None = None
    quality: str = ""
    # качества, которые зеркало отдаёт отдельными ссылками. Там, где источник даёт
    # мастер-плейлист, список приходит пустым: уровни внутри потока видит уже плеер
    qualities: list[str] = []
    audio_label: str = ""
    subtitle_tracks: list[SubtitleTrackOut] = []
    expires_at: datetime
    mirror_id: int
    site_slug: str = ""
    site_name: str = ""
    supports_range: bool = True
    # позиция едет вместе с билетом: после token_expired плеер восстановит её сам
    position_sec: int = 0
    download_enabled: bool = False
    proxy_mode: str = "proxy"
