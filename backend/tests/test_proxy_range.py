"""Range и заголовки прокси: разбор диапазонов и то, что уходит клиенту."""

from __future__ import annotations

from collections.abc import AsyncIterator

import httpx
import pytest
from fastapi.testclient import TestClient

from app.security import ratelimit
from app.stream.proxy import (
    RangeNotSatisfiable,
    content_type_allowed,
    parse_range,
)

# --- разбор заголовка Range --------------------------------------------------


def test_plain_range() -> None:
    spec = parse_range("bytes=0-1023")
    assert spec is not None
    assert (spec.start, spec.end) == (0, 1023)
    assert spec.is_suffix is False
    assert spec.raw == "bytes=0-1023"


def test_open_ended_range() -> None:
    spec = parse_range("bytes=4194304-")
    assert spec is not None
    assert (spec.start, spec.end) == (4194304, None)
    assert spec.raw == "bytes=4194304-"


def test_suffix_range() -> None:
    """«bytes=-N» — так Safari дочитывает moov в хвосте mp4."""
    spec = parse_range("bytes=-65536")
    assert spec is not None
    assert spec.is_suffix is True
    assert (spec.start, spec.end) == (None, 65536)
    assert spec.raw == "bytes=-65536"


def test_multi_range_is_refused() -> None:
    with pytest.raises(RangeNotSatisfiable):
        parse_range("bytes=0-1023,2048-4095")
    with pytest.raises(RangeNotSatisfiable):
        parse_range("bytes=0-99, 200-299, 400-")


def test_inverted_and_empty_ranges_are_refused() -> None:
    with pytest.raises(RangeNotSatisfiable):
        parse_range("bytes=500-100")
    with pytest.raises(RangeNotSatisfiable):
        parse_range("bytes=-0")


def test_missing_or_malformed_range_is_ignored() -> None:
    # RFC 9110: непонятный Range просто игнорируется, ответ остаётся полным
    assert parse_range(None) is None
    assert parse_range("") is None
    assert parse_range("items=0-10") is None
    assert parse_range("bytes=abc-def") is None
    assert parse_range("bytes=-") is None


def test_content_type_allowlist() -> None:
    assert content_type_allowed("video/mp2t") is True
    assert content_type_allowed("audio/aac; charset=utf-8") is True
    assert content_type_allowed("application/octet-stream") is True
    assert content_type_allowed("application/vnd.apple.mpegurl") is True
    assert content_type_allowed("text/vtt") is True
    assert content_type_allowed("text/html") is False
    assert content_type_allowed("application/javascript") is False
    assert content_type_allowed(None) is False


# --- проксирование целиком, без единого сетевого запроса ---------------------


class _FakeUpstream:
    """Ответ апстрима с интерфейсом, который использует прокси."""

    def __init__(self, status_code: int, headers: dict[str, str], body: bytes) -> None:
        self.status_code = status_code
        self.headers = httpx.Headers(headers)
        self._body = body
        self.closed = False

    async def aiter_raw(self, chunk_size: int | None = None) -> AsyncIterator[bytes]:
        size = chunk_size or len(self._body) or 1
        for offset in range(0, len(self._body), size):
            yield self._body[offset : offset + size]

    async def aclose(self) -> None:
        self.closed = True


class _FakeClient:
    """Подменяет SafeAsyncClient: запоминает запрос и отдаёт заготовленный ответ."""

    def __init__(self, response: _FakeUpstream) -> None:
        self.response = response
        self.requests: list[tuple[str, str, dict[str, str]]] = []

    async def stream_with_redirects(self, method, url, *, headers=None, **_kwargs):  # noqa: ANN001
        self.requests.append((method, url, dict(headers or {})))
        return self.response, url

    async def aclose(self) -> None:
        """Приложение закрывает клиент на остановке — заглушка обязана это уметь."""


@pytest.fixture
def player(fresh_db):  # noqa: ANN001, ARG001
    """Клиент с зарегистрированным пользователем и готовым контекстом проксирования."""
    from sqlalchemy import select

    from app.db.session import SessionLocal
    from app.main import app
    from app.models import Anime, AnimeSource, Episode, EpisodeSource, SourceSite, User
    from app.security.sessions import CSRF_COOKIE_NAME
    from app.stream.concurrency import limiter
    from app.stream.context import ContextFactory

    ratelimit._buckets.clear()
    limiter.reset()

    with TestClient(app, base_url="http://localhost:8080") as client:
        client.get("/api/v1/auth/csrf")
        registered = client.post(
            "/api/v1/auth/register",
            json={"username": "igor", "password": "correct-horse-battery"},
            headers={
                "X-CSRF-Token": client.cookies.get(CSRF_COOKIE_NAME, ""),
                "Origin": "http://localhost:8080",
            },
        )
        assert registered.status_code == 201, registered.text
        user_id = registered.json()["id"]

        with SessionLocal() as db:
            site = db.scalars(select(SourceSite).where(SourceSite.slug == "anilibria")).one()
            anime = Anime(slug="test-title", title_ru="Тестовый тайтл")
            db.add(anime)
            db.flush()
            source = AnimeSource(anime_id=anime.id, site_id=site.id, url="https://anilibria.top/a/1")
            episode = Episode(anime_id=anime.id, number=12)
            db.add_all([source, episode])
            db.flush()
            mirror = EpisodeSource(
                episode_id=episode.id,
                anime_source_id=source.id,
                site_id=site.id,
                page_url="https://anilibria.top/a/1/e/12",
            )
            db.add(mirror)
            db.flush()

            factory = ContextFactory(
                db=db,
                user_id=user_id,
                episode_source_id=mirror.id,
                hosts={"cdn.example.com"},
                headers={
                    "User-Agent": "AnimeHub/1.0",
                    "Referer": "https://anilibria.top/",
                    "Cookie": "sid=upstream",
                },
            )
            link = factory.link("https://cdn.example.com/hls/1080/seg-001.ts")
            db.commit()
            segment_url = link.asset_url()

        yield client, segment_url

    limiter.reset()


def _install(client: TestClient, response: _FakeUpstream) -> _FakeClient:
    fake = _FakeClient(response)
    client.app.state.http = fake
    return fake


def test_range_is_forwarded_and_206_returned(player) -> None:  # noqa: ANN001
    client, segment_url = player
    body = b"\x47" * 1024
    fake = _install(
        client,
        _FakeUpstream(
            206,
            {
                "content-type": "video/mp2t",
                "content-length": str(len(body)),
                "content-range": "bytes 0-1023/8192",
                "accept-ranges": "bytes",
                "etag": '"abc"',
                "set-cookie": "tracker=1; Path=/",
                "server": "nginx",
            },
            body,
        ),
    )

    response = client.get(segment_url, headers={"Range": "bytes=0-1023"})

    assert response.status_code == 206
    assert response.content == body
    assert response.headers["content-range"] == "bytes 0-1023/8192"
    assert response.headers["accept-ranges"] == "bytes"
    assert response.headers["etag"] == '"abc"'
    # заголовки апстрима, кроме белого списка, до клиента не доходят
    assert "set-cookie" not in response.headers
    assert response.headers.get("server") != "nginx"
    assert response.headers["content-security-policy"] == "sandbox; default-src 'none'"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["cross-origin-resource-policy"] == "same-origin"

    _method, url, sent = fake.requests[0]
    assert url == "https://cdn.example.com/hls/1080/seg-001.ts"
    assert sent["Range"] == "bytes=0-1023"
    assert sent["Accept-Encoding"] == "identity"
    assert sent["Referer"] == "https://anilibria.top/"
    assert sent["Cookie"] == "sid=upstream"
    assert fake.response.closed is True


def test_suffix_range_reaches_upstream(player) -> None:  # noqa: ANN001
    client, segment_url = player
    fake = _install(
        client,
        _FakeUpstream(
            206,
            {"content-type": "video/mp4", "content-range": "bytes 8000-8191/8192"},
            b"\x00" * 192,
        ),
    )

    response = client.get(segment_url, headers={"Range": "bytes=-192"})
    assert response.status_code == 206
    assert fake.requests[0][2]["Range"] == "bytes=-192"


def test_multi_range_gets_416(player) -> None:  # noqa: ANN001
    client, segment_url = player
    fake = _install(client, _FakeUpstream(206, {"content-type": "video/mp2t"}, b""))

    response = client.get(segment_url, headers={"Range": "bytes=0-99,200-299"})

    assert response.status_code == 416
    assert response.json()["code"] == "range_not_satisfiable"
    # к источнику мы даже не пошли
    assert fake.requests == []


def test_forbidden_upstream_status_becomes_502(player) -> None:  # noqa: ANN001
    client, segment_url = player
    _install(client, _FakeUpstream(403, {"content-type": "video/mp2t"}, b""))

    response = client.get(segment_url)
    assert response.status_code == 502
    assert response.json()["code"] == "upstream_unavailable"
    assert response.json()["reason"] == "http_403"


def test_html_content_type_is_refused(player) -> None:  # noqa: ANN001
    client, segment_url = player
    _install(client, _FakeUpstream(200, {"content-type": "text/html"}, b"<html>"))

    response = client.get(segment_url)
    assert response.status_code == 502
    assert response.json()["reason"] == "bad_content_type"


def test_foreign_host_is_not_reachable_through_ctx(player) -> None:  # noqa: ANN001
    client, segment_url = player
    fake = _install(client, _FakeUpstream(200, {"content-type": "video/mp2t"}, b""))

    from app.stream.tokens import b64url_encode

    token = segment_url.split("/")[4]
    evil = f"/api/v1/stream/{token}/s/{b64url_encode(b'https://evil.example.net/seg.ts')}"
    response = client.get(evil)

    assert response.status_code == 403
    assert response.json()["code"] in ("path_escape", "host_not_allowed")
    assert fake.requests == []
