"""Сессии в httpOnly-cookie. В БД хранится только sha256 токена."""

from __future__ import annotations

import hashlib
import secrets
from datetime import timedelta

from fastapi import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db.types import utcnow
from app.models import AuthSession, User

COOKIE_NAME = "ah_session"
CSRF_COOKIE_NAME = "ah_csrf"
ANON_COOKIE_NAME = "ah_anon"

TOKEN_BYTES = 32
LAST_SEEN_THROTTLE = timedelta(minutes=5)


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(
    db: Session,
    user: User,
    *,
    ip: str = "",
    user_agent: str = "",
    remember_me: bool = True,
) -> tuple[str, AuthSession]:
    token = secrets.token_urlsafe(TOKEN_BYTES)
    now = utcnow()
    idle_days = settings.session_ttl_days if remember_me else 1
    session = AuthSession(
        user_id=user.id,
        token_hash=_hash(token),
        created_at=now,
        last_seen_at=now,
        expires_at=now + timedelta(days=idle_days),
        absolute_expires_at=now + timedelta(days=settings.session_absolute_ttl_days),
        ip=ip[:45],
        user_agent=user_agent[:255],
    )
    db.add(session)
    db.flush()
    return token, session


def resolve_session(db: Session, token: str | None) -> tuple[User, AuthSession] | None:
    if not token:
        return None
    session = db.scalar(select(AuthSession).where(AuthSession.token_hash == _hash(token)))
    if session is None or session.revoked_at is not None:
        return None

    now = utcnow()
    if session.expires_at <= now or session.absolute_expires_at <= now:
        return None

    user = db.get(User, session.user_id)
    if user is None or not user.is_active:
        return None

    # продлеваем скользящее окно, но не чаще раза в 5 минут — иначе запись на каждый запрос
    if now - session.last_seen_at > LAST_SEEN_THROTTLE:
        session.last_seen_at = now
        session.expires_at = min(
            now + timedelta(days=settings.session_ttl_days),
            session.absolute_expires_at,
        )
    return user, session


def revoke_session(db: Session, session: AuthSession) -> None:
    session.revoked_at = utcnow()


def revoke_all_sessions(db: Session, user_id: int, *, keep_id: int | None = None) -> int:
    sessions = db.scalars(
        select(AuthSession).where(
            AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None)
        )
    ).all()
    count = 0
    for s in sessions:
        if keep_id is not None and s.id == keep_id:
            continue
        s.revoked_at = utcnow()
        count += 1
    return count


def set_session_cookie(response: Response, token: str, *, remember_me: bool = True) -> None:
    max_age = settings.session_ttl_days * 86400 if remember_me else None
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=max_age,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(COOKIE_NAME, path="/")
    response.delete_cookie(CSRF_COOKIE_NAME, path="/")


def session_hash(token: str) -> str:
    return _hash(token)
