"""Конфигурация приложения. Fail-fast: неизвестный ключ или слабый SECRET_KEY роняют старт."""

from __future__ import annotations

import secrets
from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="forbid",  # неизвестный ключ в .env — ошибка, а не молчаливое игнорирование
        case_sensitive=False,
    )

    # --- базовое ---
    app_port: int = 8080
    app_origin: str = "http://localhost:8080"
    secret_key: str = ""
    data_dir: Path = Path("/data")
    database_url: str = "sqlite:////data/animehub.db"
    log_level: str = "INFO"
    debug: bool = False
    dev: bool = False

    # --- сессии и пароли ---
    cookie_secure: bool = False
    https_enabled: bool = False
    trusted_proxies: str = ""
    session_ttl_days: int = 30
    session_absolute_ttl_days: int = 90
    registration_enabled: bool = True
    registration_invite_code: str = ""
    argon2_memory_kib: int = 65536
    argon2_time_cost: int = 3
    argon2_parallelism: int = 2

    # --- воркеры и импорт ---
    worker_concurrency: int = 4
    import_enabled: bool = True
    respect_robots_txt: bool = True
    host_rps_limit: float = 1.0
    parser_user_agent: str = "AnimeHub/1.0 (+http://localhost:8080/about)"

    # --- видео-прокси ---
    proxy_enabled: bool = True
    proxy_mode: str = "proxy"  # proxy | redirect | off
    proxy_max_concurrent_global: int = 8
    proxy_max_concurrent_per_user: int = 6
    proxy_host_allowlist: str = ""
    proxy_host_denylist: str = ""
    domain_blocklist: str = ""
    stream_max_seconds: int = 14400
    stream_ctx_ttl_sec: int = 21600
    download_enabled: bool = False

    # --- превью серий ---
    # кадр вырезается из потока; без ffmpeg превью просто не генерируются,
    # и плеер откатывается на обложку тайтла
    preview_enabled: bool = True
    preview_width: int = 640
    ffmpeg_path: str = "ffmpeg"

    @field_validator("secret_key")
    @classmethod
    def _check_secret(cls, v: str) -> str:
        if v and len(v.encode()) < 32:
            raise ValueError("SECRET_KEY должен быть не короче 32 байт")
        return v

    @field_validator("proxy_mode")
    @classmethod
    def _check_proxy_mode(cls, v: str) -> str:
        if v not in {"proxy", "redirect", "off"}:
            raise ValueError("PROXY_MODE должен быть proxy, redirect или off")
        return v

    # --- производные ---
    @property
    def secret_bytes(self) -> bytes:
        return self.secret_key.encode()

    @property
    def trusted_proxy_list(self) -> list[str]:
        return [p.strip() for p in self.trusted_proxies.split(",") if p.strip()]

    @property
    def proxy_allowlist(self) -> set[str]:
        return {h.strip().lower() for h in self.proxy_host_allowlist.split(",") if h.strip()}

    @property
    def proxy_denylist(self) -> set[str]:
        return {h.strip().lower() for h in self.proxy_host_denylist.split(",") if h.strip()}

    @property
    def static_encoded_blocklist(self) -> set[str]:
        return {h.strip().lower() for h in self.domain_blocklist.split(",") if h.strip()}

    @property
    def http_cache_dir(self) -> Path:
        return self.data_dir / "cache" / "http"


def _load() -> Settings:
    s = Settings()
    if not s.secret_key:
        # entrypoint генерирует ключ в /data/secret.key; локальный запуск без него — эфемерный ключ
        key_file = s.data_dir / "secret.key"
        if key_file.is_file():
            s.secret_key = key_file.read_text().strip()
        else:
            s.secret_key = secrets.token_urlsafe(48)
    return s


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return _load()


settings = get_settings()
