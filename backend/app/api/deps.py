"""Общие зависимости маршрутов: текущий пользователь, проверка CSRF, лимиты."""

from __future__ import annotations

import secrets
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request, Response
from sqlalchemy.orm import Session

from app.api.errors import ApiError
from app.db.session import get_db
from app.models import AuthSession, User
from app.security import ratelimit
from app.security.csrf import verify_csrf
from app.security.sessions import ANON_COOKIE_NAME, COOKIE_NAME, resolve_session

DbSession = Annotated[Session, Depends(get_db)]


@dataclass(slots=True)
class Identity:
    user: User | None
    session: AuthSession | None
    token: str | None

    @property
    def is_authenticated(self) -> bool:
        return self.user is not None


def get_identity(request: Request, db: DbSession) -> Identity:
    token = request.cookies.get(COOKIE_NAME)
    resolved = resolve_session(db, token)
    if resolved is None:
        return Identity(user=None, session=None, token=token)
    user, session = resolved
    return Identity(user=user, session=session, token=token)


CurrentIdentity = Annotated[Identity, Depends(get_identity)]


def current_user(identity: CurrentIdentity) -> User:
    if identity.user is None:
        raise ApiError(401, "unauthorized", "Требуется вход в аккаунт")
    return identity.user


def optional_user(identity: CurrentIdentity) -> User | None:
    return identity.user


CurrentUser = Annotated[User, Depends(current_user)]
OptionalUser = Annotated[User | None, Depends(optional_user)]


def csrf_protect(request: Request, identity: CurrentIdentity) -> None:
    """Проверка CSRF для небезопасных методов."""
    error = verify_csrf(request, identity.token)
    if error == "csrf_origin":
        raise ApiError(403, "csrf_origin", "Запрос пришёл с недоверенного адреса")
    if error == "csrf_token":
        raise ApiError(403, "csrf_token", "Не пройдена проверка CSRF-токена")


CsrfProtected = Annotated[None, Depends(csrf_protect)]


def rate_limit(rule: str, *, per_user: bool = False):
    """Фабрика зависимостей ограничения частоты."""

    def dependency(request: Request, identity: CurrentIdentity) -> None:
        if per_user and identity.user is not None:
            subject = f"u{identity.user.id}"
        else:
            subject = ratelimit.ip_key(ratelimit.client_ip(request))

        retry_after = ratelimit.check(rule, subject)
        if retry_after is not None:
            raise ApiError(
                429,
                "rate_limited",
                "Слишком много запросов, попробуйте позже",
                extra={"retry_after": retry_after},
                headers={"Retry-After": str(retry_after)},
            )

    return dependency


def ensure_anon_key(request: Request, response: Response) -> str:
    """Ключ гостя для импорта без входа: шаги 1–3 доступны без аккаунта."""
    key = request.cookies.get(ANON_COOKIE_NAME)
    if not key or len(key) < 16:
        key = secrets.token_urlsafe(24)
        response.set_cookie(
            ANON_COOKIE_NAME,
            key,
            httponly=True,
            samesite="lax",
            path="/",
            max_age=86400,
        )
    return key


def db_transaction(db: DbSession) -> Iterator[Session]:
    """Коммитит по завершении обработчика, откатывает при исключении."""
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
