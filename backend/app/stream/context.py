"""Контексты проксирования: сервер помнит origin_base, клиент — только билет и путь.

Ключевой инвариант модуля: абсолютный URL апстрима собирается ТОЛЬКО здесь, из
ctx.origin_base и относительного пути. Результат обязан начинаться с origin_base,
а его хост — входить в {ctx.host} ∪ ctx.extra_hosts_json. Иначе 403 и никакого запроса.
"""

from __future__ import annotations

import secrets
import time
from dataclasses import dataclass, field
from datetime import timedelta
from urllib.parse import urljoin, urlsplit, urlunsplit

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.api.errors import ApiError
from app.config import settings
from app.db.types import utcnow
from app.models import StreamContext, User
from app.stream.tokens import (
    TokenError,
    decode_rel,
    encode_rel,
    issue_ctx_token,
    parse_ctx_token,
)

STREAM_PREFIX = "/api/v1/stream"
MAX_DEPTH = 3
# заголовки, которые вообще имеет смысл нести на апстрим (Set-Cookie обратно не пойдёт)
UPSTREAM_HEADER_NAMES = ("User-Agent", "Referer", "Origin", "Cookie")

_PURGE_INTERVAL_SEC = 900.0
_last_purge = 0.0


def api_error_from_token(exc: TokenError) -> ApiError:
    """token_expired отдаём 401 — фронт по этому коду тихо перевыпускает билет."""
    status = 401 if exc.code == "token_expired" else 403
    return ApiError(status, exc.code, exc.message)


def host_of(url: str) -> str:
    return (urlsplit(url).hostname or "").lower()


def origin_base_of(url: str) -> str:
    """Каталог документа: всё до последнего «/» в пути, без query и фрагмента."""
    parts = urlsplit(url)
    path = parts.path or "/"
    cut = path.rfind("/")
    base_path = path[: cut + 1] if cut >= 0 else "/"
    return urlunsplit((parts.scheme, parts.netloc, base_path, "", ""))


def allowed_hosts(ctx: StreamContext) -> set[str]:
    return {ctx.host.lower(), *(str(h).lower() for h in (ctx.extra_hosts_json or []))}


def upstream_headers(ctx: StreamContext) -> dict[str, str]:
    """Только явно разрешённые заголовки из контекста, ничего из запроса клиента."""
    stored = {str(k).lower(): str(v) for k, v in (ctx.headers_json or {}).items()}
    headers = {name: stored[name.lower()] for name in UPSTREAM_HEADER_NAMES if name.lower() in stored}
    # identity: лимиты по размеру должны считаться по реальным байтам, а не по сжатым
    headers["Accept-Encoding"] = "identity"
    return headers


def build_target(ctx: StreamContext, rel: str) -> str:
    """Собирает абсолютный URL и проверяет его двумя независимыми способами."""
    absolute = urljoin(ctx.origin_base, rel)
    if not absolute.startswith(ctx.origin_base):
        raise ApiError(403, "path_escape", "Ресурс лежит вне разрешённого каталога источника")
    if host_of(absolute) not in allowed_hosts(ctx):
        raise ApiError(403, "host_not_allowed", "Хост ресурса не разрешён для этого потока")
    return absolute


def load_context(db: Session, token: str, user: User) -> StreamContext:
    """Разбирает билет и поднимает контекст, проверяя привязку к пользователю."""
    try:
        claims = parse_ctx_token(token)
    except TokenError as exc:
        raise api_error_from_token(exc) from exc

    if claims.user_id != user.id:
        raise ApiError(403, "ctx_forbidden", "Билет выписан другому пользователю")

    ctx = db.get(StreamContext, claims.ctx_id)
    if ctx is None:
        raise ApiError(404, "ctx_not_found", "Контекст воспроизведения не найден")
    if ctx.user_id != user.id:
        raise ApiError(403, "ctx_forbidden", "Билет выписан другому пользователю")
    if ctx.revoked_at is not None:
        raise ApiError(403, "ctx_revoked", "Контекст воспроизведения отозван")
    if ctx.expires_at <= utcnow():
        raise ApiError(401, "token_expired", "Срок билета истёк, запросите поток заново")
    return ctx


def revoke_for_source(db: Session, *, user_id: int, episode_source_id: int) -> int:
    """Гасит билеты пользователя на зеркало — после жалобы «источник не работает»."""
    rows = db.scalars(
        select(StreamContext).where(
            StreamContext.user_id == user_id,
            StreamContext.episode_source_id == episode_source_id,
            StreamContext.revoked_at.is_(None),
        )
    ).all()
    now = utcnow()
    for row in rows:
        row.revoked_at = now
    return len(rows)


def purge_expired(db: Session) -> None:
    """Редкая уборка протухших контекстов — таблица не должна расти вечно."""
    global _last_purge
    now = time.monotonic()
    if now - _last_purge < _PURGE_INTERVAL_SEC:
        return
    _last_purge = now
    db.execute(delete(StreamContext).where(StreamContext.expires_at < utcnow() - timedelta(days=1)))


@dataclass(slots=True)
class ContextLink:
    """Пара «контекст + путь внутри него» и готовые ссылки на наши маршруты."""

    ctx: StreamContext
    token: str
    rel: str

    def playlist_url(self) -> str:
        return f"{STREAM_PREFIX}/{self.token}/p.m3u8?u={encode_rel(self.rel)}"

    def asset_url(self, *, is_key: bool = False) -> str:
        # k=1 — подсказка «это ключ, не сегмент»: такие запросы не занимают слот
        # семафора, но жёстко ограничены по размеру, поэтому подделка бесполезна
        suffix = "?k=1" if is_key else ""
        return f"{STREAM_PREFIX}/{self.token}/s/{encode_rel(self.rel)}{suffix}"

    def subtitle_url(self) -> str:
        return f"{STREAM_PREFIX}/{self.token}/sub/{encode_rel(self.rel)}.vtt"


@dataclass(slots=True)
class ContextFactory:
    """Выдаёт контексты по базовым каталогам, переиспользуя уже существующие.

    Один плейлист обычно ссылается на один-два каталога, поэтому переиспользование
    внутри запроса и поиск в БД удерживают stream_contexts от разрастания при
    обновлении LIVE-плейлиста каждые несколько секунд.
    """

    db: Session
    user_id: int
    episode_source_id: int
    hosts: set[str]
    headers: dict[str, str]
    stream_kind: str = "hls"
    depth: int = 0
    ttl_sec: int = field(default_factory=lambda: settings.stream_ctx_ttl_sec)
    _cache: dict[tuple[str, int], ContextLink] = field(default_factory=dict, init=False)

    def link(self, absolute_url: str, *, nested: bool = False) -> ContextLink:
        depth = self.depth + (1 if nested else 0)
        if depth > MAX_DEPTH:
            raise ApiError(
                502,
                "playlist_too_deep",
                "Слишком глубокая вложенность плейлистов у источника",
            )

        clean = urlunsplit((*urlsplit(absolute_url)[:4], ""))  # фрагмент апстриму не нужен
        base = origin_base_of(clean)
        rel = clean[len(base) :]
        if not rel:
            raise ApiError(502, "bad_upstream_url", "Источник вернул ссылку без имени файла")

        cached = self._cache.get((base, depth))
        if cached is not None:
            return ContextLink(ctx=cached.ctx, token=cached.token, rel=rel)

        ctx = self._find_or_create(base, depth)
        token = issue_ctx_token(ctx.id, self.user_id, ctx.expires_at)
        link = ContextLink(ctx=ctx, token=token, rel=rel)
        self._cache[(base, depth)] = link
        return link

    def _find_or_create(self, base: str, depth: int) -> StreamContext:
        now = utcnow()
        existing = self.db.scalars(
            select(StreamContext)
            .where(
                StreamContext.user_id == self.user_id,
                StreamContext.episode_source_id == self.episode_source_id,
                StreamContext.origin_base == base,
                StreamContext.depth == depth,
                StreamContext.revoked_at.is_(None),
                StreamContext.expires_at > now + timedelta(minutes=5),
            )
            .order_by(StreamContext.expires_at.desc())
            .limit(1)
        ).first()
        if existing is not None:
            return existing

        purge_expired(self.db)
        host = host_of(base)
        ctx = StreamContext(
            id=secrets.token_hex(16),
            user_id=self.user_id,
            episode_source_id=self.episode_source_id,
            origin_base=base,
            host=host,
            extra_hosts_json=sorted(self.hosts - {host}),
            headers_json=dict(self.headers),
            stream_kind=self.stream_kind,
            depth=depth,
            expires_at=now + timedelta(seconds=self.ttl_sec),
        )
        self.db.add(ctx)
        self.db.flush()
        return ctx


def factory_from_context(db: Session, ctx: StreamContext, *, extra_hosts: set[str] | None = None) -> ContextFactory:
    """Фабрика, наследующая права уже выданного контекста."""
    return ContextFactory(
        db=db,
        user_id=ctx.user_id,
        episode_source_id=ctx.episode_source_id,
        hosts=allowed_hosts(ctx) | (extra_hosts or set()),
        headers=dict(ctx.headers_json or {}),
        stream_kind=ctx.stream_kind,
        depth=ctx.depth,
    )


def rel_from_request(encoded: str) -> str:
    try:
        return decode_rel(encoded)
    except TokenError as exc:
        raise api_error_from_token(exc) from exc
