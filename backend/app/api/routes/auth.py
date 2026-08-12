"""Регистрация, вход и профиль. Только логин и пароль — ни почты, ни внешних провайдеров."""

from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy import func, select

from app.api.deps import (
    CsrfProtected,
    CurrentIdentity,
    CurrentUser,
    DbSession,
    rate_limit,
)
from app.api.errors import ApiError
from app.config import settings
from app.db.types import utcnow
from app.models import AnimeSource, User, UserAnimeList
from app.schemas.auth import (
    ChangePasswordRequest,
    LoginRequest,
    RegisterRequest,
    UpdateMeRequest,
    UserOut,
)
from app.security import ratelimit
from app.security.csrf import set_csrf_cookie
from app.security.passwords import (
    PasswordPolicyError,
    hash_password,
    needs_rehash,
    normalize_username,
    policy,
    validate_password,
    verify_password,
)
from app.security.sessions import (
    clear_session_cookie,
    create_session,
    revoke_all_sessions,
    revoke_session,
    set_session_cookie,
)

router = APIRouter(prefix="/auth", tags=["auth"])


def _user_out(db: DbSession, user: User) -> UserOut:
    sources = (
        db.scalar(
            select(func.count(func.distinct(AnimeSource.site_id))).where(
                AnimeSource.added_by_user_id == user.id
            )
        )
        or 0
    )
    titles = (
        db.scalar(
            select(func.count()).select_from(UserAnimeList).where(UserAnimeList.user_id == user.id)
        )
        or 0
    )
    return UserOut(
        id=user.id,
        username=user.username,
        display_name=user.display_name or user.username,
        avatar_initials=user.avatar_initials or user.username[:2].upper(),
        plan_badge=user.plan_badge,
        settings=user.settings,
        sources_connected=sources,
        titles_in_lists=titles,
        created_at=user.created_at,
    )


@router.get("/policy")
def auth_policy() -> dict:
    return policy()


@router.get("/csrf", status_code=status.HTTP_204_NO_CONTENT)
def issue_csrf(response: Response, identity: CurrentIdentity) -> Response:
    """Фронт дёргает это до первого небезопасного запроса."""
    set_csrf_cookie(response, identity.token)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit("register_ip"))],
)
def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: DbSession,
    _csrf: CsrfProtected = None,
) -> UserOut:
    if not settings.registration_enabled:
        raise ApiError(403, "registration_disabled", "Регистрация временно закрыта")
    if settings.registration_invite_code and payload.invite_code != settings.registration_invite_code:
        raise ApiError(403, "invalid_invite", "Неверный код приглашения")

    username_norm = normalize_username(payload.username)
    exists = db.scalar(select(User.id).where(User.username_norm == username_norm))
    if exists:
        raise ApiError(
            409,
            "username_taken",
            "Этот логин уже занят",
            fields={"username": "Логин уже занят"},
        )

    try:
        password = validate_password(payload.password, username=payload.username)
    except PasswordPolicyError as exc:
        raise ApiError(
            422, "weak_password", exc.message, fields={"password": exc.message}
        ) from exc

    user = User(
        username=payload.username,
        username_norm=username_norm,
        password_hash=hash_password(password),
        display_name=payload.username,
        avatar_initials=payload.username[:2].upper(),
        password_changed_at=utcnow(),
        last_login_at=utcnow(),
    )
    db.add(user)
    db.flush()

    token, _session = create_session(
        db,
        user,
        ip=ratelimit.client_ip(request),
        user_agent=request.headers.get("user-agent", ""),
    )
    db.commit()

    set_session_cookie(response, token)
    set_csrf_cookie(response, token)
    response.status_code = status.HTTP_201_CREATED
    return _user_out(db, user)


@router.post("/login", dependencies=[Depends(rate_limit("login_ip"))])
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: DbSession,
    _csrf: CsrfProtected = None,
) -> UserOut:
    username_norm = normalize_username(payload.username)
    user = db.scalar(select(User).where(User.username_norm == username_norm))

    now = utcnow()
    if user is not None and user.locked_until and user.locked_until > now:
        retry_after = int((user.locked_until - now).total_seconds())
        raise ApiError(
            423,
            "account_locked",
            "Аккаунт временно заблокирован из-за неудачных попыток входа",
            extra={"retry_after": retry_after},
            headers={"Retry-After": str(retry_after)},
        )

    # проверка выполняется всегда, даже если пользователя нет — ответ не должен
    # отличаться по времени и по тексту
    ok = verify_password(payload.password, user.password_hash if user else None)

    if not ok:
        if user is not None:
            user.failed_login_count += 1
            minutes = ratelimit.lock_duration_minutes(user.failed_login_count)
            if minutes:
                user.locked_until = now + timedelta(minutes=minutes)
            db.commit()
        raise ApiError(401, "invalid_credentials", "Неверный логин или пароль")

    assert user is not None
    if not user.is_active:
        raise ApiError(403, "account_disabled", "Аккаунт отключён")

    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(payload.password)

    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = now

    token, _session = create_session(
        db,
        user,
        ip=ratelimit.client_ip(request),
        user_agent=request.headers.get("user-agent", ""),
        remember_me=payload.remember_me,
    )
    db.commit()

    ratelimit.reset("login_ip", ratelimit.ip_key(ratelimit.client_ip(request)))
    set_session_cookie(response, token, remember_me=payload.remember_me)
    set_csrf_cookie(response, token)
    return _user_out(db, user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    response: Response,
    db: DbSession,
    identity: CurrentIdentity,
    _csrf: CsrfProtected = None,
) -> Response:
    if identity.session is not None:
        revoke_session(db, identity.session)
        db.commit()
    clear_session_cookie(response)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.post("/logout-all", status_code=status.HTTP_204_NO_CONTENT)
def logout_all(
    response: Response,
    db: DbSession,
    user: CurrentUser,
    _csrf: CsrfProtected = None,
) -> Response:
    revoke_all_sessions(db, user.id)
    db.commit()
    clear_session_cookie(response)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get("/me")
def me(db: DbSession, user: CurrentUser) -> UserOut:
    return _user_out(db, user)


@router.patch("/me")
def update_me(
    payload: UpdateMeRequest,
    db: DbSession,
    user: CurrentUser,
    _csrf: CsrfProtected = None,
) -> UserOut:
    # Присланное дописывается к сохранённому, а не заменяет его целиком: экраны шлют
    # только те настройки, которыми управляют — панель списков не знает про плеер, —
    # и полная запись обнуляла бы чужие ключи до значений по умолчанию.
    user.settings_json = {
        **(user.settings_json or {}),
        **payload.settings.model_dump(exclude_unset=True),
    }
    db.commit()
    return _user_out(db, user)


@router.post("/password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(
    payload: ChangePasswordRequest,
    response: Response,
    db: DbSession,
    identity: CurrentIdentity,
    user: CurrentUser,
    _csrf: CsrfProtected = None,
) -> Response:
    if not verify_password(payload.current_password, user.password_hash):
        raise ApiError(
            403,
            "wrong_password",
            "Текущий пароль указан неверно",
            fields={"current_password": "Неверный пароль"},
        )
    try:
        new_password = validate_password(payload.new_password, username=user.username)
    except PasswordPolicyError as exc:
        raise ApiError(
            422, "weak_password", exc.message, fields={"new_password": exc.message}
        ) from exc

    user.password_hash = hash_password(new_password)
    user.password_changed_at = utcnow()
    # прочие сессии закрываются: смена пароля должна выкидывать чужие устройства
    revoke_all_sessions(db, user.id, keep_id=identity.session.id if identity.session else None)
    db.commit()

    response.status_code = status.HTTP_204_NO_CONTENT
    return response
