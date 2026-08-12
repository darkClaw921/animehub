"""Расписание: неделя ПН–ВС, часовой пояс пользователя, таймер и пересчёт задачей."""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.api.routes.meta import SUPPORTED_LEVELS
from app.security import ratelimit
from app.security.sessions import CSRF_COOKIE_NAME
from app.seed import SITES

MSK = ZoneInfo("Europe/Moscow")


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


def _seed_anime(
    *,
    slug: str = "frieren",
    title: str = "Frieren: За гранью странствий",
    sites: tuple[str, ...] = ("animego", "anilibria"),
    user_id: int | None = None,
    episodes: int = 0,
    next_episode_at: datetime | None = None,
    next_episode_no: int | None = None,
) -> dict:
    from app.db.session import session_scope
    from app.models import Anime, AnimeSource, Episode, SourceSite

    with session_scope() as db:
        anime = Anime(
            slug=slug,
            title_ru=title,
            title_norm=title.lower(),
            kind="tv",
            status="ongoing",
            season_year=2024,
            episodes_total=28,
            duration_min=24,
            popularity=100,
            rating_score=9.1,
            sources_count=len(sites),
            next_episode_at=next_episode_at,
            next_episode_no=next_episode_no,
        )
        db.add(anime)
        db.flush()

        episode_ids: list[int] = []
        for number in range(1, episodes + 1):
            episode = Episode(anime_id=anime.id, number=number, duration_sec=1440)
            db.add(episode)
            db.flush()
            episode_ids.append(episode.id)

        site_ids: dict[str, int] = {}
        for site_slug in sites:
            site = db.scalar(select(SourceSite).where(SourceSite.slug == site_slug))
            assert site is not None
            site_ids[site_slug] = site.id
            db.add(
                AnimeSource(
                    anime_id=anime.id,
                    site_id=site.id,
                    url=f"https://{site.domain}/anime/{slug}",
                    external_key=slug,
                    status="synced",
                    added_by_user_id=user_id,
                )
            )
        return {"anime_id": anime.id, "episode_ids": episode_ids, "site_ids": site_ids}


def _add_entry(
    anime_id: int,
    *,
    episode_no: int,
    airs_at: datetime,
    episode_id: int | None = None,
    expected_sites: list[int] | None = None,
    expected_count: int = 0,
    mirrors: int = 0,
) -> int:
    """Запись расписания; mirrors создаёт реальные зеркала для проверки фактического числа."""
    from app.db.session import session_scope
    from app.models import AnimeSource, EpisodeSource, ScheduleEntry

    with session_scope() as db:
        entry = ScheduleEntry(
            anime_id=anime_id,
            season_no=1,
            episode_no=episode_no,
            episode_id=episode_id,
            airs_at=airs_at,
            expected_site_ids_json=expected_sites,
            expected_sites_count=expected_count,
        )
        db.add(entry)
        db.flush()

        if mirrors and episode_id is not None:
            sources = db.scalars(
                select(AnimeSource).where(AnimeSource.anime_id == anime_id).limit(mirrors)
            ).all()
            for index, source in enumerate(sources, start=1):
                db.add(
                    EpisodeSource(
                        episode_id=episode_id,
                        anime_source_id=source.id,
                        site_id=source.site_id,
                        page_url=f"https://mirror-{index}.example/{episode_id}",
                        external_key=f"m{index}-{episode_id}",
                    )
                )
        return entry.id


def _local(day, hour: int, minute: int = 0) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=MSK)


def test_week_returns_seven_days_with_today_marked(client: TestClient) -> None:
    from app.db.types import utcnow

    _register(client)
    data = _seed_anime()
    today_local = utcnow().astimezone(MSK).date()
    monday = today_local - timedelta(days=today_local.weekday())

    _add_entry(data["anime_id"], episode_no=9, airs_at=_local(monday, 17, 0), expected_count=4)
    _add_entry(
        data["anime_id"],
        episode_no=11,
        airs_at=_local(monday + timedelta(days=2), 23, 0),
        expected_count=5,
    )

    body = client.get("/api/v1/schedule/week").json()
    assert len(body["days"]) == 7
    assert [d["weekday"] for d in body["days"]] == ["ПН", "ВТ", "СР", "ЧТ", "ПТ", "СБ", "ВС"]
    assert body["from"] == monday.isoformat()
    assert body["tz"] == "Europe/Moscow"
    assert body["tz_label"] == "МСК"
    assert sum(1 for d in body["days"] if d["is_today"]) == 1
    assert body["total"] == 2

    monday_items = body["days"][0]["items"]
    assert monday_items[0]["time_label"] == "17:00"
    assert monday_items[0]["episode_label"] == "EP 9"
    assert monday_items[0]["title"] == "Frieren: За гранью странствий"

    # день без релизов подписывается явно
    empty = [d for d in body["days"] if not d["items"]]
    assert empty and all(d["empty_label"] == "нет релизов" for d in empty)


def test_past_week_items_are_aired_with_real_mirror_count(client: TestClient) -> None:
    from app.db.types import utcnow

    _register(client)
    data = _seed_anime(episodes=3)
    today_local = utcnow().astimezone(MSK).date()
    last_monday = today_local - timedelta(days=today_local.weekday() + 7)

    _add_entry(
        data["anime_id"],
        episode_no=1,
        airs_at=_local(last_monday + timedelta(days=2), 12, 0),
        episode_id=data["episode_ids"][0],
        expected_count=5,
        mirrors=2,
    )

    body = client.get(f"/api/v1/schedule/week?from={last_monday.isoformat()}").json()
    item = body["days"][2]["items"][0]
    assert item["is_aired"] is True
    assert item["status"] == "aired"
    assert item["status_label"] == "вышла"
    assert item["relative_label"] == "вышла"
    # факт важнее прогноза: показываем реально появившиеся зеркала
    assert item["sources_count"] == 2
    assert item["expected_sites_count"] == 5
    assert item["note"] == "вышла · 2 источника"


def test_expected_release_shows_forecast_and_countdown(client: TestClient) -> None:
    from app.db.types import utcnow

    _register(client)
    data = _seed_anime()
    site_ids = list(data["site_ids"].values())

    _add_entry(
        data["anime_id"],
        episode_no=13,
        airs_at=utcnow() + timedelta(hours=6, minutes=5),
        expected_sites=site_ids,
        expected_count=6,
    )

    body = client.get("/api/v1/schedule/upcoming").json()
    item = body["items"][0]
    assert item["status"] == "expected"
    assert item["status_label"] == "ожидается"
    assert item["relative_label"] == "через 6 ч"
    assert item["expected_sites_count"] == 6
    assert item["sources_label"] == "6 источников"
    assert [s["name"] for s in item["sites"]] == ["AnimeGO", "AniLibria"]
    assert item["when_label"].endswith(item["time_label"])


def test_next_always_returns_server_time(client: TestClient) -> None:
    """Клиент считает смещение часов один раз и дальше тикает от него."""
    from app.db.types import utcnow

    _register(client)

    empty = client.get("/api/v1/schedule/next").json()
    assert empty["item"] is None
    assert empty["countdown"] is None
    assert empty["server_time"]  # даже без релизов время сервера обязано прийти

    data = _seed_anime()
    _add_entry(
        data["anime_id"], episode_no=13, airs_at=utcnow() + timedelta(hours=6, minutes=12, seconds=47)
    )

    body = client.get("/api/v1/schedule/next").json()
    assert body["server_time"]
    assert body["item"]["episode_label"] == "EP 13"
    assert body["countdown"]["hours"] == 6
    assert body["countdown"]["minutes"] == 12
    assert body["countdown"]["total_sec"] > 0
    assert body["item"]["airs_in_sec"] == body["countdown"]["total_sec"]


def test_timezone_comes_from_user_settings_not_query(client: TestClient) -> None:
    from app.db.types import utcnow

    data = _seed_anime()
    airs = (utcnow() + timedelta(days=2)).replace(hour=22, minute=30, second=0, microsecond=0)
    _add_entry(data["anime_id"], episode_no=13, airs_at=airs)

    # гость волен просить свой пояс
    utc_item = client.get("/api/v1/schedule/upcoming?tz=UTC").json()["items"][0]
    assert utc_item["time_label"] == "22:30"
    assert utc_item["date"] == airs.date().isoformat()

    tokyo_item = client.get("/api/v1/schedule/upcoming?tz=Asia/Tokyo").json()["items"][0]
    assert tokyo_item["time_label"] == "07:30"
    assert tokyo_item["date"] == (airs.date() + timedelta(days=1)).isoformat()

    bad = client.get("/api/v1/schedule/upcoming?tz=Europe/Atlantis")
    assert bad.status_code == 422
    assert bad.json()["code"] == "invalid_tz"

    # у вошедшего пояс берётся только из настроек, параметр запроса игнорируется
    _register(client)
    client.patch(
        "/api/v1/auth/me", json={"settings": {"tz": "Asia/Tokyo"}}, headers=_csrf(client)
    )
    mine = client.get("/api/v1/schedule/upcoming?tz=UTC").json()
    assert mine["tz"] == "Asia/Tokyo"
    assert mine["items"][0]["time_label"] == "07:30"


def test_scope_my_filters_by_lists_and_needs_auth(client: TestClient) -> None:
    from app.db.types import utcnow

    mine = _seed_anime(slug="frieren", title="Frieren")
    other = _seed_anime(slug="dandadan", title="Дандадан")
    _add_entry(mine["anime_id"], episode_no=13, airs_at=utcnow() + timedelta(hours=5))
    _add_entry(other["anime_id"], episode_no=7, airs_at=utcnow() + timedelta(hours=8))

    guest = client.get("/api/v1/schedule/week?scope=my")
    assert guest.status_code == 401
    assert guest.json()["code"] == "unauthorized"

    _register(client)
    client.put(f"/api/v1/me/lists/{mine['anime_id']}", json={}, headers=_csrf(client))

    assert client.get("/api/v1/schedule/upcoming?scope=all").json()["total"] == 2
    scoped = client.get("/api/v1/schedule/upcoming?scope=my").json()
    assert scoped["total"] == 1
    assert scoped["items"][0]["title"] == "Frieren"

    # «Только Смотрю» отсекает запланированное
    assert client.get("/api/v1/schedule/upcoming?scope=watching").json()["total"] == 0
    assert client.get("/api/v1/schedule/week?scope=bogus").status_code == 422


def test_today_lists_current_day_only(client: TestClient) -> None:
    from app.db.types import utcnow

    _register(client)
    data = _seed_anime()
    today_local = utcnow().astimezone(MSK).date()
    _add_entry(data["anime_id"], episode_no=13, airs_at=_local(today_local, 19, 30))
    _add_entry(
        data["anime_id"], episode_no=14, airs_at=_local(today_local + timedelta(days=3), 19, 30)
    )

    body = client.get("/api/v1/schedule/today").json()
    assert body["total"] == 1
    assert body["total_label"] == "1 серия"
    assert body["items"][0]["time_label"] == "19:30"
    assert body["date"] == today_local.isoformat()
    assert body["date_label"].isupper()


def test_schedule_refresh_materializes_entries(client: TestClient) -> None:  # noqa: ARG001
    """Задача переносит anime.next_episode_at в расписание и закрывает прошедшие серии."""
    from app.db.session import session_scope
    from app.db.types import utcnow
    from app.models import Anime, ScheduleEntry
    from app.workers.tasks.schedule_refresh import refresh_schedule

    data = _seed_anime(episodes=13, next_episode_at=utcnow() + timedelta(days=2), next_episode_no=13)

    with session_scope() as db:
        stats = refresh_schedule(db)
    assert stats["created"] == 1

    with session_scope() as db:
        entry = db.scalar(select(ScheduleEntry).where(ScheduleEntry.anime_id == data["anime_id"]))
        assert entry.episode_no == 13
        assert entry.expected_sites_count == 2
        assert sorted(entry.expected_site_ids_json) == sorted(data["site_ids"].values())
        assert entry.episode_id == data["episode_ids"][12]  # привязана к канонической серии
        assert entry.status == "scheduled"

    # время вышло, а импорт ещё не сдвинул next_episode_at — повторный прогон закрывает запись
    with session_scope() as db:
        anime = db.get(Anime, data["anime_id"])
        anime.next_episode_at = utcnow() - timedelta(hours=1)

    with session_scope() as db:
        stats = refresh_schedule(db)
        assert stats["aired"] == 1

    with session_scope() as db:
        entry = db.scalar(select(ScheduleEntry).where(ScheduleEntry.anime_id == data["anime_id"]))
        assert entry.status == "aired"

    body = client.get("/api/v1/schedule/week").json()
    assert body["total"] >= 0  # запись уже в прошлом, но выборка не падает


def test_guest_landing_payload(client: TestClient) -> None:
    from app.db.types import utcnow

    data = _seed_anime()
    _add_entry(data["anime_id"], episode_no=13, airs_at=utcnow() + timedelta(hours=6, minutes=5))

    body = client.get("/api/v1/home/landing").json()
    popular = body["popular"][0]
    assert popular["title"] == "Frieren: За гранью странствий"
    assert popular["meta_label"] == "2024 · TV · 28 эп"
    assert popular["sources_label"] == "2 источника"
    assert popular["rating_label"] == "9.1"

    assert body["summary"]["titles_total"] == 1
    assert body["summary"]["sites_known"] == len(SITES)
    assert body["summary"]["sites_supported"] == sum(
        1 for s in SITES if s["support_level"] in SUPPORTED_LEVELS
    )
    assert body["next_release"]["server_time"]
    assert body["next_release"]["item"]["episode_label"] == "EP 13"
    assert body["next_release_label"] == "через 6 ч"
    assert len(body["week"]["days"]) == 7


# --- дата следующей серии: от каталога до базы ---------------------------------------


class _FakeCatalog:
    """AniList, отвечающий заготовленным телом; считает походы наружу."""

    def __init__(self, media: list[dict] | None = None, error: Exception | None = None) -> None:
        self.media = media or []
        self.error = error
        self.calls: list[dict] = []

    async def post_json(self, url: str, payload: dict, **kwargs):  # noqa: ANN003, ANN201, ARG002
        self.calls.append(payload.get("variables") or {})
        if self.error is not None:
            raise self.error
        return {"data": {"Page": {"media": self.media}}}


def _media(anilist_id: int, *, mal_id: int = 0, status: str = "RELEASING", **airing) -> dict:  # noqa: ANN003
    body: dict = {
        "id": anilist_id,
        "idMal": mal_id or None,
        "status": status,
        "episodes": 12,
        "nextAiringEpisode": None,
    }
    if airing:
        body["nextAiringEpisode"] = {"episode": airing["episode"], "airingAt": airing["airing_at"]}
    return body


def _external(anime_id: int, provider: str, external_id: str) -> None:
    from app.db.session import session_scope
    from app.models import AnimeExternalId

    with session_scope() as db:
        db.add(AnimeExternalId(anime_id=anime_id, provider=provider, external_id=external_id))


def test_airing_date_survives_the_import_snapshot() -> None:
    """Дата обязана пережить сохранение черновика: применяется импорт уже из снапшота."""
    from app.db.types import utcnow
    from app.parsers.pipeline import _candidate_from_dict, _candidate_to_dict
    from app.parsers.types import SourceRef, TitleCandidate

    moment = utcnow() + timedelta(days=3)
    candidate = TitleCandidate(
        source=SourceRef(site_slug="anilist", url="https://anilist.co/anime/1"),
        title_romaji="Red River",
        next_episode_no=7,
        next_episode_at=moment,
        airing_day_of_week=1,
    )

    restored = _candidate_from_dict(_candidate_to_dict(candidate))
    assert restored.next_episode_no == 7
    assert restored.next_episode_at == moment
    assert restored.airing_day_of_week == 1


def test_broken_moment_in_snapshot_does_not_break_import() -> None:
    from app.parsers.pipeline import _candidate_from_dict

    restored = _candidate_from_dict({"title_romaji": "X", "next_episode_at": "позавчера"})
    assert restored.next_episode_at is None


def test_airing_date_reaches_the_database_through_upsert(fresh_db) -> None:  # noqa: ANN001, ARG001
    """Дата доезжает до тайтла, а день недели и время выводятся в поясе тайтла."""
    from app.db.session import session_scope
    from app.models import Anime
    from app.services import anime_service

    # 01:30 среды по Токио — это ещё вторник по UTC; зрителю обязан достаться токийский день
    moment = datetime(2026, 8, 18, 16, 30, tzinfo=ZoneInfo("UTC"))

    with session_scope() as db:
        anime = anime_service.upsert_anime(
            db,
            title_romaji="Red River",
            status="ongoing",
            next_episode_no=7,
            next_episode_at=moment,
        )
        anime_id = anime.id

    with session_scope() as db:
        anime = db.get(Anime, anime_id)
        assert anime.next_episode_at == moment
        assert anime.next_episode_no == 7
        # по UTC это ещё вторник (1), но зрителю называют токийскую среду
        assert anime.airing_day_of_week == 2
        assert anime.airing_time_local == "01:30"

    with session_scope() as db:
        anime_service.set_airing(db.get(Anime, anime_id), next_episode_at=None)

    with session_scope() as db:
        anime = db.get(Anime, anime_id)
        assert anime.next_episode_at is None
        assert anime.next_episode_no is None
        assert anime.airing_day_of_week is None
        assert anime.airing_time_local is None


def test_catalog_answer_updates_date_and_status(client: TestClient) -> None:  # noqa: ARG001
    """Ответ каталога переписывает дату и снимает ложное «вышло»."""
    from app.db.session import session_scope
    from app.db.types import utcnow
    from app.models import Anime
    from app.workers.tasks import schedule_refresh

    data = _seed_anime(slug="red-river", title="Красная река")
    _external(data["anime_id"], "anilist", "207809")
    with session_scope() as db:
        db.get(Anime, data["anime_id"]).status = "released"  # так его пометил сайт-плеер

    airing_at = int((utcnow() + timedelta(days=6)).timestamp())
    fake = _FakeCatalog([_media(207809, episode=7, airing_at=airing_at)])

    with session_scope() as db:
        due = schedule_refresh.airing_due(db)
    assert [row["anime_id"] for row in due] == [data["anime_id"]]

    found = _run(schedule_refresh.ask_catalog(due, adapter=_adapter(fake)))
    with session_scope() as db:
        assert schedule_refresh.apply_airing(db, due, found) == 1

    with session_scope() as db:
        anime = db.get(Anime, data["anime_id"])
        assert anime.next_episode_no == 7
        assert anime.status == "ongoing"
        assert anime.airing_checked_at is not None

    # дата на месте — запись расписания появляется, хотя сайт по-прежнему считает тайтл вышедшим
    with session_scope() as db:
        assert schedule_refresh.refresh_schedule(db)["created"] == 1

    body = client.get("/api/v1/schedule/next").json()
    assert body["item"]["episode_label"] == "EP 7"
    assert body["countdown"]["total_sec"] > 0


def test_finished_title_loses_its_date(client: TestClient) -> None:  # noqa: ARG001
    """Каталог закрыл тайтл — дата снимается, иначе таймер тикал бы в прошлое."""
    from app.db.session import session_scope
    from app.db.types import utcnow
    from app.models import Anime
    from app.workers.tasks import schedule_refresh

    data = _seed_anime(next_episode_at=utcnow() + timedelta(days=1), next_episode_no=13)
    _external(data["anime_id"], "anilist", "154587")

    fake = _FakeCatalog([_media(154587, status="FINISHED")])
    with session_scope() as db:
        due = schedule_refresh.airing_due(db)
    found = _run(schedule_refresh.ask_catalog(due, adapter=_adapter(fake)))
    with session_scope() as db:
        schedule_refresh.apply_airing(db, due, found)

    with session_scope() as db:
        anime = db.get(Anime, data["anime_id"])
        assert anime.next_episode_at is None
        assert anime.status == "released"


def test_catalog_is_asked_by_mal_id_when_anilist_is_unknown(fresh_db) -> None:  # noqa: ANN001, ARG001
    """У тайтла может не быть id каталога — тогда спрашиваем по идентификатору MAL."""
    from app.db.session import session_scope
    from app.db.types import utcnow
    from app.models import Anime
    from app.workers.tasks import schedule_refresh

    data = _seed_anime(slug="only-mal")
    _external(data["anime_id"], "mal", "31240")

    airing_at = int((utcnow() + timedelta(days=2)).timestamp())
    fake = _FakeCatalog([_media(21355, mal_id=31240, episode=5, airing_at=airing_at)])

    with session_scope() as db:
        due = schedule_refresh.airing_due(db)
    found = _run(schedule_refresh.ask_catalog(due, adapter=_adapter(fake)))
    with session_scope() as db:
        assert schedule_refresh.apply_airing(db, due, found) == 1

    assert fake.calls == [{"ids": [31240], "perPage": 50}]
    with session_scope() as db:
        assert db.get(Anime, data["anime_id"]).next_episode_no == 5


def test_title_without_external_id_is_never_asked(fresh_db) -> None:  # noqa: ANN001, ARG001
    from app.db.session import session_scope
    from app.workers.tasks import schedule_refresh

    _seed_anime(slug="donghua-without-catalog")
    with session_scope() as db:
        assert schedule_refresh.airing_due(db) == []


def test_unknown_title_is_marked_but_broken_catalog_is_not(fresh_db) -> None:  # noqa: ANN001, ARG001
    """Молчание каталога о тайтле — ответ, а его недоступность — нет: отметка не ставится."""
    from app.db.session import session_scope
    from app.models import Anime
    from app.workers.tasks import schedule_refresh

    data = _seed_anime(slug="unknown-to-catalog")
    _external(data["anime_id"], "anilist", "999999")

    with session_scope() as db:
        due = schedule_refresh.airing_due(db)

    silent = _run(schedule_refresh.ask_catalog(due, adapter=_adapter(_FakeCatalog([]))))
    assert silent == {}
    with session_scope() as db:
        schedule_refresh.apply_airing(db, due, silent)
        assert db.get(Anime, data["anime_id"]).airing_checked_at is not None

    with session_scope() as db:
        db.get(Anime, data["anime_id"]).airing_checked_at = None

    broken = _FakeCatalog(error=RuntimeError("сеть недоступна"))
    assert _run(schedule_refresh.ask_catalog(due, adapter=_adapter(broken))) is None
    with session_scope() as db:
        assert db.get(Anime, data["anime_id"]).airing_checked_at is None


def test_asked_title_is_not_asked_again_right_away(fresh_db) -> None:  # noqa: ANN001, ARG001
    """Выходящий тайтл переспрашивается не чаще раза в три часа."""
    from app.db.session import session_scope
    from app.db.types import utcnow
    from app.models import Anime
    from app.workers.tasks import schedule_refresh

    data = _seed_anime(slug="hot-title")
    _external(data["anime_id"], "anilist", "207809")

    with session_scope() as db:
        db.get(Anime, data["anime_id"]).airing_checked_at = utcnow() - timedelta(minutes=30)
    with session_scope() as db:
        assert schedule_refresh.airing_due(db) == []

    with session_scope() as db:
        db.get(Anime, data["anime_id"]).airing_checked_at = utcnow() - timedelta(hours=4)
    with session_scope() as db:
        assert len(schedule_refresh.airing_due(db)) == 1


def test_finished_title_is_rechecked_once_a_day(fresh_db) -> None:  # noqa: ANN001, ARG001
    """Завершённые переспрашиваются редко, но переспрашиваются: их статус мог быть ложным."""
    from app.db.session import session_scope
    from app.db.types import utcnow
    from app.models import Anime
    from app.workers.tasks import schedule_refresh

    data = _seed_anime(slug="cold-title")
    _external(data["anime_id"], "anilist", "154587")
    with session_scope() as db:
        anime = db.get(Anime, data["anime_id"])
        anime.status = "released"
        anime.airing_checked_at = utcnow() - timedelta(hours=4)

    with session_scope() as db:
        assert schedule_refresh.airing_due(db) == []

    with session_scope() as db:
        db.get(Anime, data["anime_id"]).airing_checked_at = utcnow() - timedelta(days=2)
    with session_scope() as db:
        assert len(schedule_refresh.airing_due(db)) == 1


def _adapter(fake: _FakeCatalog):  # noqa: ANN202
    from app.parsers.adapters.anilist import AniListAdapter

    return AniListAdapter(fake)


def _run(coro):  # noqa: ANN001, ANN202
    import asyncio

    return asyncio.run(coro)
