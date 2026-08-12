"""Карточка тайтла: метрики, сезоны, серии, резолвер плеера, источники и похожие."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db.session import session_scope
from app.db.types import utcnow
from app.models import Anime, Episode, EpisodeSource, User, UserAnimeList, WatchProgress
from app.security.sessions import CSRF_COOKIE_NAME
from tests.test_catalog import seed_world  # общий набор данных каталога и карточки


@pytest.fixture
def world(fresh_db) -> dict[str, int]:  # noqa: ANN001, ARG001
    return seed_world()


@pytest.fixture
def client(world) -> TestClient:  # noqa: ANN001, ARG001
    from app.main import app
    from app.security import ratelimit

    ratelimit._buckets.clear()
    with TestClient(app, base_url="http://localhost:8080") as c:
        yield c


def _login(client: TestClient, username: str = "igor") -> int:
    client.get("/api/v1/auth/csrf")
    response = client.post(
        "/api/v1/auth/register",
        json={"username": username, "password": "correct-horse-battery"},
        headers={
            "X-CSRF-Token": client.cookies.get(CSRF_COOKIE_NAME, ""),
            "Origin": "http://localhost:8080",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def test_detail_by_id_and_slug(client: TestClient, world: dict[str, int]) -> None:
    by_id = client.get(f"/api/v1/anime/{world['frieren']}")
    assert by_id.status_code == 200
    payload = by_id.json()

    by_slug = client.get(f"/api/v1/anime/{payload['slug']}").json()
    assert by_slug["id"] == payload["id"]

    assert payload["title"] == "Провожающая в последний путь Фрирен"
    assert "Sousou no Frieren" in payload["title_secondary"]
    assert payload["kind_label"] == "TV"
    assert payload["status_label"] == "Онгоинг"
    assert payload["poster_source_label"] == "постер из Shikimori"
    assert payload["user"] is None  # гость


def test_detail_keeps_genre_order(client: TestClient, world: dict[str, int]) -> None:
    payload = client.get(f"/api/v1/anime/{world['frieren']}").json()
    assert [g["slug"] for g in payload["genres"]] == [
        "adventure",
        "drama",
        "fantasy",
        "shounen",
    ]
    # хлебная крошка «Каталог / Приключения / …» берёт первый жанр по rank
    assert payload["primary_genre"]["name"] == "Приключения"


def test_detail_metrics(client: TestClient, world: dict[str, int]) -> None:
    metrics = client.get(f"/api/v1/anime/{world['frieren']}").json()["metrics"]
    assert metrics["episodes_collected"] == 8
    assert metrics["episodes_announced"] == 28
    assert metrics["sources_total"] == 6
    assert metrics["sources_active"] == 5
    assert metrics["sources_error"] == 1
    assert metrics["audio_tracks"] == 3
    assert metrics["sub_tracks"] == 2
    assert metrics["progress_pct"] == 0
    assert metrics["remaining_minutes"] == 8 * 24


def test_unknown_title_is_404(client: TestClient) -> None:
    response = client.get("/api/v1/anime/nesushchestvuyushchiy")
    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


def test_user_block_with_progress(client: TestClient, world: dict[str, int]) -> None:
    user_id = _login(client)
    frieren = world["frieren"]

    with session_scope() as db:
        assert db.get(User, user_id) is not None
        db.add(
            UserAnimeList(
                user_id=user_id,
                anime_id=frieren,
                status="watching",
                score=9.0,
                episodes_watched=2,
            )
        )
        episodes = list(
            db.scalars(
                select(Episode)
                .where(Episode.anime_id == frieren, Episode.category == "regular")
                .order_by(Episode.season_no, Episode.number)
            ).all()
        )
        mirror = db.scalar(
            select(EpisodeSource).where(EpisodeSource.episode_id == episodes[2].id)
        )
        db.add(
            WatchProgress(
                user_id=user_id,
                anime_id=frieren,
                episode_id=episodes[2].id,
                position_sec=872,
                duration_sec=1440,
                percent=60.0,
                last_episode_source_id=mirror.id,
                last_site_id=mirror.site_id,
                audio_label=mirror.audio_label,
                updated_at=utcnow(),
            )
        )

    payload = client.get(f"/api/v1/anime/{frieren}").json()
    user = payload["user"]
    assert user["list_status"] == "watching"
    assert user["score"] == 9.0
    assert user["continue"]["number"] == 3
    assert user["continue"]["position_sec"] == 872
    assert user["continue"]["site"] == "animego"
    assert user["continue"]["audio_label"] == "AniLibria"
    # прогресс считается от собранных серий, а не от анонсированных
    assert payload["metrics"]["episodes_watched"] == 2
    assert payload["metrics"]["progress_pct"] == 25


def test_seasons_include_movies_tab(client: TestClient, world: dict[str, int]) -> None:
    payload = client.get(f"/api/v1/anime/{world['frieren']}/seasons").json()
    assert [(i["season_no"], i["episodes_count"]) for i in payload["items"]] == [(1, 6), (2, 1)]
    assert [(i["category"], i["label"]) for i in payload["extra"]] == [("movie", "Фильмы")]
    assert payload["total"] == 8
    assert "дубли объединены автоматически" in payload["subtitle"]


def test_episodes_list(client: TestClient, world: dict[str, int]) -> None:
    payload = client.get(
        f"/api/v1/anime/{world['frieren']}/episodes",
        params={"season": 1, "per_page": 4},
    ).json()
    assert payload["total"] == 6
    assert payload["pages"] == 2
    assert [e["number"] for e in payload["items"]] == [1, 2, 3, 4]

    row = payload["items"][0]
    assert row["title"] == "Серия 1"
    assert row["duration_sec"] == 1440
    assert [m["site_slug"] for m in row["mirrors"]] == ["animego", "anilibria"]
    assert row["mirrors_more"] == 1  # «+1 ещё» — остальные зеркала под кнопкой
    assert row["mirrors_total"] == 3
    assert row["action"] == "watch"

    newest_first = client.get(
        f"/api/v1/anime/{world['frieren']}/episodes",
        params={"season": 1, "sort": "-number", "per_page": 12},
    ).json()
    assert [e["number"] for e in newest_first["items"]][:2] == [6, 5]

    movies = client.get(
        f"/api/v1/anime/{world['frieren']}/episodes", params={"category": "movie"}
    ).json()
    assert movies["total"] == 1
    assert movies["items"][0]["title"] == "Фильм: путь на север"


def test_episode_actions_follow_progress(client: TestClient, world: dict[str, int]) -> None:
    user_id = _login(client, "watcher")
    frieren = world["frieren"]
    with session_scope() as db:
        episodes = list(
            db.scalars(
                select(Episode)
                .where(
                    Episode.anime_id == frieren,
                    Episode.category == "regular",
                    Episode.season_no == 1,
                )
                .order_by(Episode.number)
            ).all()
        )
        db.add(
            WatchProgress(
                user_id=user_id,
                anime_id=frieren,
                episode_id=episodes[0].id,
                position_sec=1440,
                percent=100.0,
                is_watched=1,
            )
        )
        db.add(
            WatchProgress(
                user_id=user_id,
                anime_id=frieren,
                episode_id=episodes[1].id,
                position_sec=300,
                percent=21.0,
            )
        )

    rows = client.get(
        f"/api/v1/anime/{frieren}/episodes", params={"season": 1, "per_page": 12}
    ).json()["items"]
    by_number = {r["number"]: r for r in rows}
    assert by_number[1]["action"] == "rewatch"
    assert by_number[2]["action"] == "continue"
    assert by_number[2]["progress_pct"] == 21
    assert by_number[3]["action"] == "watch"


def test_episode_lookup_resolves_player_address(client: TestClient, world: dict[str, int]) -> None:
    frieren = world["frieren"]
    payload = client.get(
        f"/api/v1/anime/{frieren}/episodes/lookup", params={"season": 1, "number": 3}
    ).json()
    assert payload["episode"]["number"] == 3
    assert payload["episode"]["mirrors_total"] == 3

    first = client.get(
        f"/api/v1/anime/{frieren}/episodes/lookup", params={"season": 1, "number": 1}
    ).json()
    assert first["prev_id"] is None
    assert first["next_id"] == payload["prev_id"]

    # соседи ищутся в пределах категории, но через границу сезонов
    last = client.get(
        f"/api/v1/anime/{frieren}/episodes/lookup", params={"season": 1, "number": 6}
    ).json()
    next_payload = client.get(
        f"/api/v1/anime/{frieren}/episodes/lookup", params={"season": 2, "number": 1}
    ).json()
    assert last["next_id"] == next_payload["episode"]["id"]

    missing = client.get(
        f"/api/v1/anime/{frieren}/episodes/lookup", params={"season": 1, "number": 99}
    )
    assert missing.status_code == 404
    assert missing.json()["code"] == "episode_not_found"


def test_sources_table_has_ready_labels(client: TestClient, world: dict[str, int]) -> None:
    payload = client.get(f"/api/v1/anime/{world['frieren']}/sources").json()
    by_site = {row["site"]["slug"]: row for row in payload["items"]}
    assert len(by_site) == 6

    animego = by_site["animego"]
    assert animego["status_label"] == "Синхронизировано"
    assert animego["episodes_label"] == "28 / 28"
    assert animego["episodes_note"] == "все серии"
    assert animego["tracks_summary"] == "AniLibria · AnimeVost"
    assert animego["tracks_note"] == "2 озвучки RU"
    assert animego["last_synced_label"] == "5 минут назад"

    assert by_site["crunchyroll"]["status_label"] == "Обновляется"
    assert by_site["jutsu"]["status_label"] == "Устарело"
    assert by_site["shikimori"]["episodes_note"] == "метаданные"

    broken = by_site["anime365"]
    assert broken["status_label"] == "Ошибка парсинга"
    assert broken["status_tone"] == "error"
    assert broken["episodes_note"] == "нет 10 серий"
    assert broken["error_message"].startswith("Anime365 вернул 403")

    assert payload["summary"]["total"] == 6
    assert payload["summary"]["label"] == "5 активных · 1 с ошибкой"


def test_sources_status_is_light(client: TestClient, world: dict[str, int]) -> None:
    payload = client.get(f"/api/v1/anime/{world['frieren']}/sources/status").json()
    assert payload["summary"]["active"] == 5
    assert payload["summary"]["error"] == 1
    statuses = {row["status"]: row["status_label"] for row in payload["items"]}
    assert statuses["error"] == "Ошибка парсинга"
    assert "site" not in payload["items"][0]  # лёгкий ответ: без справочника сайтов


def test_similar_titles(client: TestClient, world: dict[str, int]) -> None:
    payload = client.get(
        f"/api/v1/anime/{world['frieren']}/similar", params={"limit": 3}
    ).json()
    ids = [item["id"] for item in payload["items"]]
    assert world["frieren"] not in ids
    # «Магическая битва» делит с Фрирен два жанра, «Ветер крепчает» — один
    assert ids[0] == world["jujutsu"]
    assert world["kaze"] in ids
    assert payload["subtitle"].startswith("Подобраны по жанрам")


def test_similar_without_genres_falls_back(client: TestClient) -> None:
    from app.services import anime_service

    with session_scope() as db:
        lonely = anime_service.upsert_anime(db, title_ru="Одинокий тайтл", kind="tv")
        lonely_id = lonely.id

    payload = client.get(f"/api/v1/anime/{lonely_id}/similar").json()
    assert payload["total"] > 0
    assert all(item["id"] != lonely_id for item in payload["items"])


def test_detail_reflects_recount_after_source_removed(
    client: TestClient, world: dict[str, int]
) -> None:
    from app.models import AnimeSource
    from app.services import anime_service

    frieren = world["frieren"]
    with session_scope() as db:
        source = db.scalar(select(AnimeSource).where(AnimeSource.anime_id == frieren))
        db.delete(source)
        db.flush()
        anime_service.recount(db, frieren)
        assert db.get(Anime, frieren).sources_count == 5

    assert client.get(f"/api/v1/anime/{frieren}").json()["metrics"]["sources_total"] == 5
