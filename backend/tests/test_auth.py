"""Регистрация, вход, CSRF и блокировка аккаунта."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.api.routes.meta import SUPPORTED_LEVELS
from app.security import ratelimit
from app.security.sessions import CSRF_COOKIE_NAME
from app.seed import SITES


@pytest.fixture
def client(fresh_db) -> TestClient:  # noqa: ANN001, ARG001
    from app.main import app

    ratelimit._buckets.clear()
    with TestClient(app, base_url="http://localhost:8080") as c:
        yield c


def _csrf(client: TestClient) -> dict[str, str]:
    client.get("/api/v1/auth/csrf")
    return {
        "X-CSRF-Token": client.cookies.get(CSRF_COOKIE_NAME, ""),
        "Origin": "http://localhost:8080",
    }


def test_register_login_me_logout(client: TestClient) -> None:
    headers = _csrf(client)

    r = client.post(
        "/api/v1/auth/register",
        json={"username": "igor", "password": "correct-horse-battery"},
        headers=headers,
    )
    assert r.status_code == 201, r.text
    assert r.json()["username"] == "igor"
    assert r.json()["avatar_initials"] == "IG"  # инициалы для аватара в шапке

    me = client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["username"] == "igor"

    headers = _csrf(client)
    assert client.post("/api/v1/auth/logout", headers=headers).status_code == 204
    assert client.get("/api/v1/auth/me").status_code == 401

    headers = _csrf(client)
    r = client.post(
        "/api/v1/auth/login",
        json={"username": "IGOR", "password": "correct-horse-battery"},
        headers=headers,
    )
    assert r.status_code == 200, r.text  # логин нечувствителен к регистру


def test_csrf_required_for_unsafe_methods(client: TestClient) -> None:
    headers = _csrf(client)
    client.post(
        "/api/v1/auth/register",
        json={"username": "csrfuser", "password": "correct-horse-battery"},
        headers=headers,
    )

    # без заголовка токена
    r = client.post("/api/v1/auth/logout", headers={"Origin": "http://localhost:8080"})
    assert r.status_code == 403
    assert r.json()["code"] == "csrf_token"

    # с чужого источника
    r = client.post(
        "/api/v1/auth/logout",
        headers={**_csrf(client), "Origin": "https://evil.example"},
    )
    assert r.status_code == 403
    assert r.json()["code"] == "csrf_origin"


def test_duplicate_username_rejected(client: TestClient) -> None:
    headers = _csrf(client)
    body = {"username": "dupe", "password": "correct-horse-battery"}
    assert client.post("/api/v1/auth/register", json=body, headers=headers).status_code == 201

    headers = _csrf(client)
    r = client.post("/api/v1/auth/register", json=body, headers=headers)
    assert r.status_code == 409
    assert r.json()["code"] == "username_taken"


def test_weak_password_rejected(client: TestClient) -> None:
    headers = _csrf(client)
    r = client.post(
        "/api/v1/auth/register",
        json={"username": "weakuser", "password": "password123"},
        headers=headers,
    )
    # короткие пароли отсекает схема (422), распространённые — политика (тоже 422)
    assert r.status_code == 422
    assert r.json()["code"] in {"weak_password", "validation_error"}


def test_wrong_password_is_indistinguishable(client: TestClient) -> None:
    headers = _csrf(client)
    client.post(
        "/api/v1/auth/register",
        json={"username": "existing", "password": "correct-horse-battery"},
        headers=headers,
    )
    client.post("/api/v1/auth/logout", headers=_csrf(client))

    r1 = client.post(
        "/api/v1/auth/login",
        json={"username": "existing", "password": "wrong-password-here"},
        headers=_csrf(client),
    )
    r2 = client.post(
        "/api/v1/auth/login",
        json={"username": "nosuchuser", "password": "wrong-password-here"},
        headers=_csrf(client),
    )
    assert r1.status_code == r2.status_code == 401
    assert r1.json()["code"] == r2.json()["code"] == "invalid_credentials"
    assert r1.json()["detail"] == r2.json()["detail"]


def test_account_locks_after_repeated_failures(client: TestClient) -> None:
    headers = _csrf(client)
    client.post(
        "/api/v1/auth/register",
        json={"username": "locky", "password": "correct-horse-battery"},
        headers=headers,
    )
    client.post("/api/v1/auth/logout", headers=_csrf(client))

    statuses = []
    for _ in range(12):
        # лимит по IP не должен маскировать проверку блокировки аккаунта
        ratelimit._buckets.clear()
        r = client.post(
            "/api/v1/auth/login",
            json={"username": "locky", "password": "definitely-wrong"},
            headers=_csrf(client),
        )
        statuses.append(r.status_code)

    assert 423 in statuses, statuses
    locked = client.post(
        "/api/v1/auth/login",
        json={"username": "locky", "password": "correct-horse-battery"},
        headers=_csrf(client),
    )
    assert locked.status_code == 423
    assert locked.json()["retry_after"] > 0


def test_login_rate_limited_per_ip(client: TestClient) -> None:
    for _ in range(5):
        client.post(
            "/api/v1/auth/login",
            json={"username": "ghost", "password": "whatever-long-pass"},
            headers=_csrf(client),
        )
    r = client.post(
        "/api/v1/auth/login",
        json={"username": "ghost", "password": "whatever-long-pass"},
        headers=_csrf(client),
    )
    assert r.status_code == 429
    assert r.headers.get("retry-after")


def test_password_change_revokes_other_sessions(client: TestClient) -> None:
    from app.main import app

    headers = _csrf(client)
    client.post(
        "/api/v1/auth/register",
        json={"username": "changer", "password": "correct-horse-battery"},
        headers=headers,
    )

    with TestClient(app, base_url="http://localhost:8080") as other:
        other.get("/api/v1/auth/csrf")
        other.post(
            "/api/v1/auth/login",
            json={"username": "changer", "password": "correct-horse-battery"},
            headers={
                "X-CSRF-Token": other.cookies.get(CSRF_COOKIE_NAME, ""),
                "Origin": "http://localhost:8080",
            },
        )
        assert other.get("/api/v1/auth/me").status_code == 200

        r = client.post(
            "/api/v1/auth/password",
            json={
                "current_password": "correct-horse-battery",
                "new_password": "another-strong-secret",
            },
            headers=_csrf(client),
        )
        assert r.status_code == 204
        # вторая сессия выкинута, текущая жива
        assert other.get("/api/v1/auth/me").status_code == 401
        assert client.get("/api/v1/auth/me").status_code == 200


def test_meta_endpoints(client: TestClient) -> None:
    # цифры считаются из справочника, а не зашиты в вёрстку: добавление сайта
    # не должно требовать правки чисел ни в UI, ни здесь
    known = len(SITES)
    supported = sum(1 for s in SITES if s["support_level"] in SUPPORTED_LEVELS)

    summary = client.get("/api/v1/meta/summary").json()
    assert summary["sites_known"] == known
    assert summary["sites_supported"] == supported

    sites = client.get("/api/v1/meta/sites").json()
    assert sites["total"] == known
    assert sites["supported_count"] == supported
    kodik = next(s for s in sites["items"] if s["slug"] == "kodik")
    assert kodik["support_level"] == "unsupported"

    features = client.get("/api/v1/meta/features").json()
    assert features["registration"] is True
