"""Заголовки безопасности: что закрыто, то закрыто, а микрофон открыт своему origin.

Голосовой ввод в поиске держится ровно на одной директиве. Пустой список
`microphone=()` запрещает фичу и первой стороне тоже: браузер не спрашивает
разрешение и не пишет ничего в консоль, Web Speech API просто отдаёт `not-allowed`.
Отладить это со стороны фронтенда почти невозможно — отсюда тест на заголовок.

Обратная половина теста важнее: разрешение не должно расползтись на камеру,
геолокацию, платежи и USB, а список — стать `*`.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.security.headers import CSP


@pytest.fixture
def client(fresh_db) -> TestClient:  # noqa: ANN001, ARG001
    from app.main import app

    with TestClient(app, base_url="http://localhost:8080") as c:
        yield c


def _policy(client: TestClient) -> str:
    response = client.get("/healthz")
    assert response.status_code == 200
    return response.headers["permissions-policy"]


def test_microphone_allows_self(client: TestClient) -> None:
    assert "microphone=(self)" in _policy(client)


@pytest.mark.parametrize("feature", ["geolocation", "camera", "payment", "usb"])
def test_other_sensors_stay_closed(client: TestClient, feature: str) -> None:
    assert f"{feature}=()" in _policy(client)


def test_microphone_is_not_open_to_everyone(client: TestClient) -> None:
    policy = _policy(client)
    assert "microphone=*" not in policy
    assert "microphone=()" not in policy, "пустой список запрещает микрофон и своему origin"


def test_csp_still_forbids_framing_and_inline_scripts(client: TestClient) -> None:
    """Голосовой ввод не потребовал ослабления CSP: он не грузит ни скриптов, ни сокетов."""
    response = client.get("/healthz")
    assert response.headers["content-security-policy"] == CSP
    assert "script-src 'self';" in CSP
    assert "'unsafe-inline'" not in CSP.split("style-src")[0]
    assert "frame-ancestors 'none'" in CSP
