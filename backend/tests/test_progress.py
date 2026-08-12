"""Единый прогресс просмотра: смена зеркала, автоотметка, троттлинг, массовые отметки."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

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
    user_id: int,
    *,
    slug: str = "frieren",
    title: str = "Frieren: За гранью странствий",
    episodes: int = 4,
    duration_sec: int = 1440,
    sites: tuple[str, ...] = ("animego", "anilibria"),
) -> dict:
    """Тайтл с сериями и зеркалами на нескольких сайтах."""
    from app.db.session import session_scope
    from app.models import Anime, AnimeSource, Episode, EpisodeSource, SourceSite

    with session_scope() as db:
        anime = Anime(
            slug=slug,
            title_ru=title,
            title_norm=title.lower(),
            kind="tv",
            status="ongoing",
            season_year=2024,
            episodes_total=episodes,
            episodes_count=episodes,
            duration_min=duration_sec // 60,
        )
        db.add(anime)
        db.flush()

        episode_ids: list[int] = []
        for number in range(1, episodes + 1):
            episode = Episode(
                anime_id=anime.id,
                number=number,
                duration_sec=duration_sec,
                title_ru=f"Серия {number}",
            )
            db.add(episode)
            db.flush()
            episode_ids.append(episode.id)

        site_ids: dict[str, int] = {}
        mirrors: dict[int, dict[str, int]] = {ep: {} for ep in episode_ids}
        for slug_site in sites:
            site = db.scalar(select(SourceSite).where(SourceSite.slug == slug_site))
            assert site is not None
            site_ids[slug_site] = site.id
            source = AnimeSource(
                anime_id=anime.id,
                site_id=site.id,
                url=f"https://{site.domain}/anime/{slug}",
                external_key=slug,
                status="synced",
                episodes_found=episodes,
                added_by_user_id=user_id,
            )
            db.add(source)
            db.flush()
            for index, episode_id in enumerate(episode_ids, start=1):
                mirror = EpisodeSource(
                    episode_id=episode_id,
                    anime_source_id=source.id,
                    site_id=site.id,
                    page_url=f"https://{site.domain}/anime/{slug}/{index}",
                    external_key=f"{slug}-{index}",
                    audio_label="Дубляж" if slug_site == "anilibria" else "AniDub",
                    quality_max="1080p",
                    duration_sec=duration_sec,
                )
                db.add(mirror)
                db.flush()
                mirrors[episode_id][slug_site] = mirror.id

        anime.sources_count = len(sites)
        return {
            "anime_id": anime.id,
            "episode_ids": episode_ids,
            "mirrors": mirrors,
            "site_ids": site_ids,
        }


def test_progress_survives_mirror_switch(client: TestClient) -> None:
    """Дословное обещание лендинга: сменили озвучку — отметка осталась одна и та же."""
    from app.db.session import session_scope
    from app.models import WatchProgress

    user_id = _register(client)
    data = _seed_title(user_id)
    episode_id = data["episode_ids"][0]

    r = client.put(
        f"/api/v1/progress/episodes/{episode_id}",
        json={
            "position_sec": 500,
            "duration_sec": 1440,
            "mirror_id": data["mirrors"][episode_id]["animego"],
        },
        headers=_csrf(client),
    )
    assert r.status_code == 200, r.text
    assert r.json()["position_sec"] == 500

    # то же место, но уже на другом сайте с другой озвучкой
    r = client.put(
        f"/api/v1/progress/episodes/{episode_id}",
        json={
            "position_sec": 505,
            "duration_sec": 1440,
            "mirror_id": data["mirrors"][episode_id]["anilibria"],
            "audio_label": "Дубляж",
        },
        headers=_csrf(client),
    )
    assert r.status_code == 200, r.text
    assert r.json()["skipped"] is False  # смена зеркала пишется сразу, без троттлинга
    assert r.json()["position_sec"] == 505

    with session_scope() as db:
        rows = db.scalar(
            select(func.count())
            .select_from(WatchProgress)
            .where(WatchProgress.user_id == user_id, WatchProgress.episode_id == episode_id)
        )
        progress = db.scalar(select(WatchProgress).where(WatchProgress.episode_id == episode_id))
        # ключ (user_id, episode_id) — одна отметка на все зеркала сразу
        assert rows == 1
        assert progress.position_sec == 505
        assert progress.last_site_id == data["site_ids"]["anilibria"]

    card = client.get("/api/v1/progress/continue").json()["items"][0]
    assert card["episode_id"] == episode_id
    assert card["site_name"] == "AniLibria"
    assert card["position_label"] == "08:25"


def test_auto_marks_watched_at_90_percent(client: TestClient) -> None:
    user_id = _register(client)
    data = _seed_title(user_id)
    episode_id = data["episode_ids"][0]

    body = client.put(
        f"/api/v1/progress/episodes/{episode_id}",
        json={"position_sec": 1296, "duration_sec": 1440},  # ровно 90%
        headers=_csrf(client),
    ).json()
    assert body["percent"] == 90.0
    assert body["is_watched"] is True
    assert body["episodes_watched"] == 1
    assert body["list_status"] == "watching"  # тайтл заехал в список сам

    counts = client.get("/api/v1/me/lists/counts").json()
    assert counts["watching"] == 1


def test_saved_at_returned_even_when_throttled(client: TestClient) -> None:
    """Индикатор «Прогресс сохранён · 12:34» не должен замирать из-за троттлинга."""
    user_id = _register(client)
    data = _seed_title(user_id)
    episode_id = data["episode_ids"][0]

    first = client.put(
        f"/api/v1/progress/episodes/{episode_id}",
        json={"position_sec": 100, "duration_sec": 1440},
        headers=_csrf(client),
    ).json()
    assert first["skipped"] is False

    second = client.put(
        f"/api/v1/progress/episodes/{episode_id}",
        json={"position_sec": 104, "duration_sec": 1440},
        headers=_csrf(client),
    ).json()

    assert second["skipped"] is True
    assert second["saved_at"] == first["saved_at"]  # эффективное время последней записи
    assert second["percent"] == first["percent"]
    assert second["position_sec"] == 100
    assert len(second["saved_at_label"]) == 5 and ":" in second["saved_at_label"]
    assert second["server_time"] > second["saved_at"]


def test_seek_is_saved_immediately(client: TestClient) -> None:
    user_id = _register(client)
    data = _seed_title(user_id)
    episode_id = data["episode_ids"][0]

    client.put(
        f"/api/v1/progress/episodes/{episode_id}",
        json={"position_sec": 100, "duration_sec": 1440},
        headers=_csrf(client),
    )
    jumped = client.put(
        f"/api/v1/progress/episodes/{episode_id}",
        json={"position_sec": 900, "duration_sec": 1440},
        headers=_csrf(client),
    ).json()
    assert jumped["skipped"] is False
    assert jumped["position_sec"] == 900


def test_watched_toggle_completes_and_reopens_title(client: TestClient) -> None:
    user_id = _register(client)
    data = _seed_title(user_id, episodes=2)
    first, second = data["episode_ids"]

    client.post(
        f"/api/v1/progress/episodes/{first}/watched", json={"watched": True}, headers=_csrf(client)
    )
    state = client.post(
        f"/api/v1/progress/episodes/{second}/watched",
        json={"watched": True},
        headers=_csrf(client),
    ).json()
    assert state["episodes_watched"] == 2
    assert state["status"] == "completed"
    assert state["status_label"] == "Просмотрено"
    assert state["percent"] == 100

    reopened = client.post(
        f"/api/v1/progress/episodes/{second}/watched",
        json={"watched": False},
        headers=_csrf(client),
    ).json()
    assert reopened["episodes_watched"] == 1
    assert reopened["status"] == "watching"


def test_rewatch_does_not_shrink_imported_progress(client: TestClient) -> None:
    """У импортированного тайтла нет строк watch_progress — пересмотр не должен его обнулять."""
    user_id = _register(client)
    data = _seed_title(user_id, episodes=4)

    client.put(
        f"/api/v1/me/lists/{data['anime_id']}",
        json={"status": "completed"},
        headers=_csrf(client),
    )
    assert client.get("/api/v1/me/lists").json()["items"][0]["progress_label"] == "4 / 4"

    # пересматриваем первую серию
    client.put(
        f"/api/v1/progress/episodes/{data['episode_ids'][0]}",
        json={"position_sec": 1400, "duration_sec": 1440},
        headers=_csrf(client),
    )
    row = client.get("/api/v1/me/lists").json()["items"][0]
    assert row["episodes_watched"] == 4
    assert row["status"] == "completed"

    # а вот явное снятие отметки счётчик уменьшает
    after = client.post(
        f"/api/v1/progress/episodes/{data['episode_ids'][0]}/watched",
        json={"watched": False},
        headers=_csrf(client),
    ).json()
    assert after["episodes_watched"] == 0
    assert after["status"] == "watching"


def test_reset_progress_for_rewatch(client: TestClient) -> None:
    user_id = _register(client)
    data = _seed_title(user_id, episodes=2)
    episode_id = data["episode_ids"][0]

    client.post(
        f"/api/v1/progress/episodes/{episode_id}/watched",
        json={"watched": True},
        headers=_csrf(client),
    )
    reset = client.delete(f"/api/v1/progress/episodes/{episode_id}", headers=_csrf(client)).json()
    assert reset["episodes_watched"] == 0
    assert reset["is_watched"] is False

    again = client.delete(f"/api/v1/progress/episodes/{episode_id}", headers=_csrf(client))
    assert again.status_code == 404
    assert again.json()["code"] == "progress_not_found"


def test_bulk_watched_up_to_number_and_undo(client: TestClient) -> None:
    user_id = _register(client)
    data = _seed_title(user_id, episodes=4)

    result = client.post(
        "/api/v1/progress/bulk-watched",
        json={"anime_id": data["anime_id"], "up_to_number": 3, "watched": True},
        headers=_csrf(client),
    ).json()
    assert result["updated"] == 3
    assert result["titles"][0]["episodes_watched"] == 3
    assert result["titles"][0]["progress_label"] == "3 / 4"

    undo = client.post(
        "/api/v1/progress/bulk-watched",
        json={"episode_ids": result["episode_ids"], "watched": False},
        headers=_csrf(client),
    ).json()
    assert undo["titles"][0]["episodes_watched"] == 0


def test_continue_advances_to_next_episode(client: TestClient) -> None:
    """Досмотренная серия уступает место следующей — карточка ведёт вперёд, а не назад."""
    user_id = _register(client)
    data = _seed_title(user_id, episodes=4)
    first, second = data["episode_ids"][0], data["episode_ids"][1]

    client.put(
        f"/api/v1/progress/episodes/{first}",
        json={
            "position_sec": 1440,
            "duration_sec": 1440,
            "mirror_id": data["mirrors"][first]["animego"],
        },
        headers=_csrf(client),
    )

    card = client.get("/api/v1/progress/continue?limit=4").json()["items"][0]
    assert card["episode_id"] == second
    assert card["position_sec"] == 0
    assert card["episode_label"] == "Серия 2 из 4"
    assert card["short_label"] == "EP 2 / 4"
    assert card["remaining_label"] == "осталось 24 мин"


def test_mirror_from_other_episode_rejected(client: TestClient) -> None:
    user_id = _register(client)
    data = _seed_title(user_id, episodes=2)
    first, second = data["episode_ids"]

    r = client.put(
        f"/api/v1/progress/episodes/{first}",
        json={
            "position_sec": 10,
            "duration_sec": 1440,
            "mirror_id": data["mirrors"][second]["animego"],
        },
        headers=_csrf(client),
    )
    assert r.status_code == 422
    assert r.json()["code"] == "mirror_not_found"


def test_progress_requires_auth(client: TestClient) -> None:
    r = client.get("/api/v1/progress/continue")
    assert r.status_code == 401
    assert r.json()["code"] == "unauthorized"


def test_unknown_episode_returns_404(client: TestClient) -> None:
    _register(client)
    r = client.put(
        "/api/v1/progress/episodes/999999",
        json={"position_sec": 10, "duration_sec": 1440},
        headers=_csrf(client),
    )
    assert r.status_code == 404
    assert r.json()["code"] == "episode_not_found"
