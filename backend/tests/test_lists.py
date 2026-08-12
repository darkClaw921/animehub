"""Списки пользователя: табы, таблица, метрики профиля, история, новые серии, источники."""

from __future__ import annotations

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.security import ratelimit
from app.security.sessions import CSRF_COOKIE_NAME


@pytest.fixture
def client(fresh_db) -> TestClient:  # noqa: ANN001, ARG001
    from app.main import app

    ratelimit._buckets.clear()
    # lifespan не поднимаем: воркер очереди этим тестам не нужен, а его фоновые потоки
    # ходят в ту же SQLite-базу, которую фикстура пересоздаёт между тестами
    yield TestClient(app, base_url="http://localhost:8080")


def _csrf(client: TestClient) -> dict[str, str]:
    client.get("/api/v1/auth/csrf")
    return {
        "X-CSRF-Token": client.cookies.get(CSRF_COOKIE_NAME, ""),
        "Origin": "http://localhost:8080",
    }


def _register(client: TestClient, username: str = "igor") -> int:
    r = client.post(
        "/api/v1/auth/register",
        json={"username": username, "password": "correct-horse-battery"},
        headers=_csrf(client),
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _seed_title(
    user_id: int | None = None,
    *,
    slug: str = "frieren",
    title: str = "Frieren: За гранью странствий",
    kind: str = "tv",
    year: int = 2024,
    episodes_total: int = 28,
    episodes: int = 12,
    duration_min: int = 24,
    genre_slug: str = "fantasy",
    sites: tuple[str, ...] = ("animevost", "anilibria", "shikimori", "jutsu"),
) -> dict:
    """Тайтл с жанром, сериями, зеркалами и подключёнными источниками."""
    from app.db.session import session_scope
    from app.models import (
        Anime,
        AnimeGenre,
        AnimeSource,
        Episode,
        EpisodeSource,
        Genre,
        SourceSite,
    )

    with session_scope() as db:
        anime = Anime(
            slug=slug,
            title_ru=title,
            title_norm=title.lower(),
            kind=kind,
            status="ongoing",
            season_year=year,
            episodes_total=episodes_total,
            episodes_count=episodes,
            duration_min=duration_min,
            popularity=100,
            rating_score=9.1,
            sources_count=len(sites),
        )
        db.add(anime)
        db.flush()

        genre = db.scalar(select(Genre).where(Genre.slug == genre_slug))
        if genre is not None:
            db.add(AnimeGenre(anime_id=anime.id, genre_id=genre.id, is_primary=1, rank=1))

        episode_ids: list[int] = []
        for number in range(1, episodes + 1):
            episode = Episode(
                anime_id=anime.id,
                number=number,
                duration_sec=duration_min * 60,
                title_ru=f"Серия {number}",
            )
            db.add(episode)
            db.flush()
            episode_ids.append(episode.id)

        site_ids: dict[str, int] = {}
        for site_slug in sites:
            site = db.scalar(select(SourceSite).where(SourceSite.slug == site_slug))
            assert site is not None
            site_ids[site_slug] = site.id
            source = AnimeSource(
                anime_id=anime.id,
                site_id=site.id,
                url=f"https://{site.domain}/anime/{slug}",
                external_key=slug,
                status="synced",
                episodes_found=episodes if site.provides_episodes else 0,
                added_by_user_id=user_id,
                last_synced_at=None,
            )
            db.add(source)
            db.flush()
            if not site.provides_episodes:
                continue
            for index, episode_id in enumerate(episode_ids, start=1):
                db.add(
                    EpisodeSource(
                        episode_id=episode_id,
                        anime_source_id=source.id,
                        site_id=site.id,
                        page_url=f"https://{site.domain}/anime/{slug}/{index}",
                        external_key=f"{slug}-{index}",
                        audio_label="Дубляж",
                        quality_max="1080p",
                    )
                )

        return {"anime_id": anime.id, "episode_ids": episode_ids, "site_ids": site_ids}


def test_counts_and_default_status_on_first_add(client: TestClient) -> None:
    """status необязателен: без прогресса тайтл уходит в «Запланировано»."""
    _register(client)
    data = _seed_title()

    r = client.put(f"/api/v1/me/lists/{data['anime_id']}", json={}, headers=_csrf(client))
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "planned"
    assert r.json()["status_label"] == "Запланировано"
    assert r.json()["created"] is True

    counts = client.get("/api/v1/me/lists/counts").json()
    assert counts["planned"] == 1
    assert counts["watching"] == 0
    assert counts["total"] == 1

    moved = client.put(
        f"/api/v1/me/lists/{data['anime_id']}",
        json={"status": "watching", "score": 9.1},
        headers=_csrf(client),
    ).json()
    assert moved["status"] == "watching"
    assert moved["score"] == 9.1
    assert moved["created"] is False
    assert client.get("/api/v1/me/lists/counts").json() == {
        **counts,
        "planned": 0,
        "watching": 1,
    }


def test_readding_title_with_progress_lands_in_watching(client: TestClient) -> None:
    """Удалили тайтл из списка — прогресс остался, и при возврате он снова «Смотрю»."""
    user_id = _register(client)
    data = _seed_title(user_id)
    episode_id = data["episode_ids"][0]

    client.put(
        f"/api/v1/progress/episodes/{episode_id}",
        json={"position_sec": 300, "duration_sec": 1440},
        headers=_csrf(client),
    )
    removed = client.delete(f"/api/v1/me/lists/{data['anime_id']}", headers=_csrf(client)).json()
    assert removed["removed"] is True
    assert removed["counts"]["total"] == 0

    back = client.put(f"/api/v1/me/lists/{data['anime_id']}", json={}, headers=_csrf(client)).json()
    assert back["status"] == "watching"

    # позиция никуда не делась
    card = client.get("/api/v1/progress/continue").json()["items"][0]
    assert card["position_sec"] == 300


def test_list_rows_render_progress_and_sources(client: TestClient) -> None:
    user_id = _register(client)
    data = _seed_title(user_id)
    client.post(
        "/api/v1/progress/bulk-watched",
        json={"anime_id": data["anime_id"], "up_to_number": 12, "watched": True},
        headers=_csrf(client),
    )

    body = client.get("/api/v1/me/lists?status=watching").json()
    assert body["total"] == 1
    row = body["items"][0]
    assert row["progress_label"] == "12 / 28"
    assert row["percent"] == 43  # ровно как в макете
    assert row["meta_label"] == "TV · 2024 · Фэнтези"
    assert row["source_label"] == "AnimeVost"
    assert row["sources_extra_label"] == "+3"
    assert row["status_label"] == "Смотрю"
    assert row["updated_label"]
    assert body["summary_label"] == "Показано 1 из 1 тайтла в списке «Смотрю»"

    assert client.get("/api/v1/me/lists?q=frieren").json()["total"] == 1
    assert client.get("/api/v1/me/lists?q=наруто").json()["total"] == 0
    assert client.get("/api/v1/me/lists?status=dropped").json()["total"] == 0


def test_list_pagination_and_sort(client: TestClient) -> None:
    _register(client)
    for index in range(3):
        data = _seed_title(slug=f"title-{index}", title=f"Тайтл {index}", sites=("animevost",))
        client.put(
            f"/api/v1/me/lists/{data['anime_id']}",
            json={"status": "planned", "score": 7 + index},
            headers=_csrf(client),
        )

    page = client.get("/api/v1/me/lists?per_page=2&page=1&sort=score").json()
    assert page["total"] == 3
    assert page["per_page"] == 2
    assert page["pages"] == 2
    assert page["has_more"] is True
    assert page["items"][0]["score"] == 9

    last = client.get("/api/v1/me/lists?per_page=2&page=2&sort=score").json()
    assert len(last["items"]) == 1
    assert last["has_more"] is False


def test_profile_stats_five_metrics(client: TestClient) -> None:
    user_id = _register(client)
    first = _seed_title(user_id, sites=("animevost", "anilibria"))
    second = _seed_title(
        user_id, slug="vinland", title="Vinland Saga", episodes=8, sites=("animevost", "jutsu")
    )

    client.post(
        "/api/v1/progress/bulk-watched",
        json={"anime_id": first["anime_id"], "up_to_number": 12, "watched": True},
        headers=_csrf(client),
    )
    client.post(
        "/api/v1/progress/bulk-watched",
        json={"anime_id": second["anime_id"], "up_to_number": 8, "watched": True},
        headers=_csrf(client),
    )
    client.put(
        f"/api/v1/me/lists/{first['anime_id']}", json={"score": 9.0}, headers=_csrf(client)
    )
    client.put(
        f"/api/v1/me/lists/{second['anime_id']}", json={"score": 8.0}, headers=_csrf(client)
    )

    stats = client.get("/api/v1/me/stats").json()
    assert stats["titles"] == 2
    assert stats["episodes_watched"] == 20
    assert stats["hours"] == 8  # 20 серий по 24 минуты
    assert stats["sources"] == 3  # animevost, anilibria, jutsu
    assert stats["avg_score"] == 8.5


def test_history_is_cursor_paginated(client: TestClient) -> None:
    user_id = _register(client)
    data = _seed_title(user_id)
    for episode_id in data["episode_ids"][:3]:
        client.put(
            f"/api/v1/progress/episodes/{episode_id}",
            json={"position_sec": 120, "duration_sec": 1440},
            headers=_csrf(client),
        )

    first = client.get("/api/v1/me/history?limit=2").json()
    assert len(first["items"]) == 2
    assert first["has_more"] is True
    assert first["items"][0]["when_label"]
    assert first["items"][0]["action_label"].startswith("Остановились на серии")

    second = client.get(f"/api/v1/me/history?limit=2&cursor={first['next_cursor']}").json()
    assert len(second["items"]) == 1
    assert second["has_more"] is False
    seen = {i["episode_id"] for i in first["items"]} | {i["episode_id"] for i in second["items"]}
    assert len(seen) == 3

    assert client.get("/api/v1/me/history?cursor=%%%").status_code == 422


def test_new_episodes_mark_all_and_undo(client: TestClient) -> None:
    from app.db.session import session_scope
    from app.db.types import utcnow
    from app.models import EpisodeEvent

    user_id = _register(client)
    data = _seed_title(user_id)
    client.put(f"/api/v1/me/lists/{data['anime_id']}", json={}, headers=_csrf(client))

    with session_scope() as db:
        for offset, episode_id in enumerate(data["episode_ids"][:3]):
            db.add(
                EpisodeEvent(
                    anime_id=data["anime_id"],
                    episode_id=episode_id,
                    kind="new_episode",
                    created_at=utcnow() - timedelta(hours=offset),
                )
            )

    body = client.get("/api/v1/me/new-episodes").json()
    assert body["total"] == 3
    item = body["items"][0]
    assert item["episode_label"] == "EP 1"
    assert item["duration_label"] == "24 мин"
    assert item["when_label"] == "сегодня"
    assert [s["name"] for s in item["sites"]] == ["AnimeVost", "AniLibria", "Jut.su"]

    marked = client.post(
        "/api/v1/me/new-episodes/mark-all-watched", json={"watched": True}, headers=_csrf(client)
    ).json()
    assert marked["updated"] == 3
    assert client.get("/api/v1/me/new-episodes").json()["total"] == 0

    undone = client.post(
        "/api/v1/me/new-episodes/mark-all-watched",
        json={"ids": marked["episode_ids"], "watched": False},
        headers=_csrf(client),
    ).json()
    assert undone["updated"] == 3
    assert client.get("/api/v1/me/new-episodes").json()["total"] == 3


def test_connected_sources_are_grouped_by_site(client: TestClient) -> None:
    from app.db.session import session_scope
    from app.db.types import utcnow
    from app.models import AnimeSource

    user_id = _register(client)
    _seed_title(user_id, sites=("animevost", "shikimori"))
    second = _seed_title(user_id, slug="vinland", title="Vinland Saga", sites=("animevost",))

    with session_scope() as db:
        source = db.scalar(select(AnimeSource).where(AnimeSource.anime_id == second["anime_id"]))
        source.status = "error"
        source.error_message = "страница недоступна"
        for row in db.scalars(select(AnimeSource)).all():
            row.last_synced_at = utcnow() - timedelta(minutes=12)

    body = client.get("/api/v1/me/sources").json()
    assert body["total"] == 2
    assert body["total_label"] == "2 подключено"

    animevost = next(i for i in body["items"] if i["slug"] == "animevost")
    assert animevost["titles_count"] == 2
    assert animevost["counts_label"] == "2 тайтла · 24 серии"
    assert animevost["status"] == "error"  # худшее состояние из привязок
    assert animevost["status_label"] == "Ошибка"
    assert animevost["last_label"] == "страница недоступна"

    shikimori = next(i for i in body["items"] if i["slug"] == "shikimori")
    assert shikimori["counts_label"] == "1 тайтл · метаданные"
    assert shikimori["status_label"] == "Активен"
    assert shikimori["last_label"] == "12 мин назад"


def test_my_home_screen_is_assembled(client: TestClient) -> None:
    user_id = _register(client)
    data = _seed_title(user_id)
    episode_id = data["episode_ids"][0]

    client.put(
        f"/api/v1/progress/episodes/{episode_id}",
        json={"position_sec": 581, "duration_sec": 1440},
        headers=_csrf(client),
    )

    body = client.get("/api/v1/me/home").json()
    assert body["greeting"].startswith("С возвращением, ")
    assert body["date_label"].isupper()
    assert body["tz"] == "Europe/Moscow"
    assert body["tz_label"] == "МСК"
    assert body["metrics"]["in_progress"] == 1
    assert body["metrics"]["sources"] == 4  # считаются все сайты, включая метаданные

    featured = body["continue_watching"]["featured"]
    assert featured["episode_id"] == episode_id
    assert featured["episode_label"] == "Серия 1 из 28"
    assert featured["stopped_label"] == "остановились на 09:41"
    assert featured["percent_label"] == "40% серии"
    assert featured["resume_label"] == "Продолжить с 09:41"

    assert len(body["week"]["days"]) == 7
    assert body["next_release"]["server_time"]
    assert body["summary"]
    assert body["stats"]["titles"] == 1


def test_lists_require_auth(client: TestClient) -> None:
    for path in ("/api/v1/me/lists", "/api/v1/me/lists/counts", "/api/v1/me/stats", "/api/v1/me/home"):
        assert client.get(path).status_code == 401, path


def test_unknown_anime_and_invalid_filters(client: TestClient) -> None:
    _register(client)
    r = client.put("/api/v1/me/lists/999999", json={}, headers=_csrf(client))
    assert r.status_code == 404
    assert r.json()["code"] == "anime_not_found"

    assert client.get("/api/v1/me/lists?status=unknown").status_code == 422
    assert client.delete("/api/v1/me/lists/999999", headers=_csrf(client)).status_code == 404
