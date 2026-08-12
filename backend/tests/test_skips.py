"""Пропуск заставок: выбор варианта, внешний каталог, отметки зрителя и путь данных от сайта."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.security import ratelimit
from app.security.sessions import CSRF_COOKIE_NAME
from app.services import skips_service


@pytest.fixture
def client(fresh_db) -> TestClient:  # noqa: ANN001, ARG001
    from app.main import app

    ratelimit._buckets.clear()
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


def _seed_episode(
    *, duration_sec: int = 1435, mal_id: str = "40748", season_no: int = 1
) -> dict:
    """Серия с зеркалом AniLibria и внешним идентификатором тайтла."""
    from app.db.session import session_scope
    from app.models import (
        Anime,
        AnimeExternalId,
        AnimeSource,
        Episode,
        EpisodeSource,
        SourceSite,
    )

    with session_scope() as db:
        anime = Anime(
            slug="jujutsu-kaisen",
            title_ru="Магическая битва",
            title_norm="магическая битва",
            kind="tv",
            status="released",
            episodes_total=24,
            episodes_count=24,
        )
        db.add(anime)
        db.flush()
        if mal_id:
            db.add(
                AnimeExternalId(anime_id=anime.id, provider="mal", external_id=mal_id)
            )

        episode = Episode(
            anime_id=anime.id,
            season_no=season_no,
            number=1,
            duration_sec=duration_sec,
            title_ru="Серия 1",
        )
        db.add(episode)
        db.flush()

        site = db.scalar(select(SourceSite).where(SourceSite.slug == "anilibria"))
        assert site is not None
        source = AnimeSource(
            anime_id=anime.id,
            site_id=site.id,
            url=f"https://{site.domain}/anime/jujutsu-kaisen",
            external_key="jujutsu-kaisen",
            status="synced",
            episodes_found=1,
        )
        db.add(source)
        db.flush()
        mirror = EpisodeSource(
            episode_id=episode.id,
            anime_source_id=source.id,
            site_id=site.id,
            page_url="https://anilibria.top/anime/releases/release/jujutsu-kaisen",
            external_key="jjk-1",
            quality_max="1080p",
            duration_sec=duration_sec,
        )
        db.add(mirror)
        db.flush()
        return {
            "anime_id": anime.id,
            "episode_id": episode.id,
            "mirror_id": mirror.id,
            "site_id": site.id,
        }


def _skip(**kwargs):  # noqa: ANN003, ANN201
    from app.models import EpisodeSkip

    kwargs.setdefault("episode_id", 1)
    kwargs.setdefault("kind", "opening")
    kwargs.setdefault("provider", "site")
    kwargs.setdefault("source_slug", "")
    kwargs.setdefault("ref_duration_sec", 0)
    return EpisodeSkip(**kwargs)


# --- выбор варианта: чистая политика, без базы ---------------------------------------


def test_user_mark_beats_site_and_catalog() -> None:
    """Зритель видел заставку своими глазами — его отметка старше любого источника."""
    rows = [
        _skip(start_sec=56, end_sec=145, provider="aniskip", ref_duration_sec=1435),
        _skip(start_sec=50, end_sec=140, provider="site", source_slug="anilibria"),
        _skip(start_sec=60, end_sec=150, provider="user"),
    ]
    picked = skips_service.choose(rows, mirror_slug="anilibria", duration_sec=1435)

    assert len(picked) == 1
    assert (picked[0].provider, picked[0].end_sec) == ("user", 150)
    assert picked[0].auto_ok is True


def test_playing_mirror_wins_among_sites() -> None:
    rows = [
        _skip(start_sec=10, end_sec=100, provider="site", source_slug="yummyanime"),
        _skip(start_sec=56, end_sec=145, provider="site", source_slug="anilibria"),
    ]
    picked = skips_service.choose(rows, mirror_slug="anilibria", duration_sec=0)

    assert picked[0].source_slug == "anilibria"


def test_timing_from_another_rip_is_not_cut_silently() -> None:
    """Отрезок измерен на файле другой длины — кнопку показываем, резать сами не смеем."""
    rows = [_skip(start_sec=56, end_sec=145, provider="aniskip", ref_duration_sec=1540)]
    picked = skips_service.choose(rows, duration_sec=1435)

    assert picked[0].auto_ok is False
    assert picked[0].label == "Пропустить опенинг"


def test_ending_to_the_end_of_file_offers_next_episode() -> None:
    rows = [
        _skip(kind="ending", start_sec=1347, end_sec=1434, provider="aniskip", ref_duration_sec=1435)
    ]
    picked = skips_service.choose(rows, duration_sec=1435)

    assert picked[0].action == "next"
    assert picked[0].label == "Следующая серия"


def test_ending_in_the_middle_is_a_plain_skip() -> None:
    rows = [
        _skip(kind="ending", start_sec=1200, end_sec=1290, provider="aniskip", ref_duration_sec=1435)
    ]
    picked = skips_service.choose(rows, duration_sec=1435)

    assert picked[0].action == "seek"
    assert picked[0].label == "Пропустить эндинг"


def test_ending_without_known_rip_length_never_auto_skips() -> None:
    """Эндинг отсчитывается от конца: ошибка в длине уводит ровно в сцену после титров."""
    rows = [_skip(kind="ending", start_sec=1200, end_sec=1290, provider="site", source_slug="anilibria")]
    picked = skips_service.choose(rows, mirror_slug="anilibria", duration_sec=0)

    assert picked[0].auto_ok is False


# --- внешний каталог -----------------------------------------------------------------


class _FakeClient:
    """Каталог, отвечающий заготовленным телом; считает походы наружу."""

    def __init__(self, payload=None, error: Exception | None = None) -> None:  # noqa: ANN001
        self.payload = payload
        self.error = error
        self.calls: list[tuple[str, dict]] = []

    async def get_json(self, url: str, *, headers=None, params=None):  # noqa: ANN001, ANN201, ARG002
        self.calls.append((url, params or {}))
        if self.error is not None:
            raise self.error
        return self.payload


ANISKIP_OK = {
    "found": True,
    "results": [
        {
            "interval": {"startTime": 55.4, "endTime": 145.4},
            "skipType": "mixed-op",
            "episodeLength": 1435.0,
        },
        {
            "interval": {"startTime": 1347.6, "endTime": 1434.2},
            "skipType": "ed",
            "episodeLength": 1435.0,
        },
    ],
}


@pytest.mark.asyncio
async def test_catalog_answer_is_stored(client: TestClient) -> None:  # noqa: ARG001
    """«Склеенный» опенинг каталога — тот же отрезок, а длина рипа приходит из ответа."""
    from app.db.session import session_scope
    from app.models import Episode, EpisodeSkip

    data = _seed_episode()
    fake = _FakeClient(ANISKIP_OK)

    with session_scope() as db:
        episode = db.get(Episode, data["episode_id"])
        assert await skips_service.fetch_external(db, episode, client=fake, duration_sec=1435)

    with session_scope() as db:
        rows = db.scalars(
            select(EpisodeSkip).where(EpisodeSkip.episode_id == data["episode_id"])
        ).all()
        kinds = {row.kind: row for row in rows}
        assert set(kinds) == {"opening", "ending"}
        assert (kinds["opening"].start_sec, kinds["opening"].end_sec) == (55, 145)
        assert kinds["opening"].ref_duration_sec == 1435
        assert db.get(Episode, data["episode_id"]).skips_checked_at is not None

    assert fake.calls[0][1]["episodeLength"] == 1435


@pytest.mark.asyncio
async def test_empty_answer_is_remembered_but_failure_is_not(client: TestClient) -> None:  # noqa: ARG001
    """Молчание каталога запоминаем, аварию — нет: иначе она закроет серию на неделю."""
    import httpx

    from app.db.session import session_scope
    from app.models import Episode

    data = _seed_episode()

    with session_scope() as db:
        episode = db.get(Episode, data["episode_id"])
        await skips_service.fetch_external(
            db, episode, client=_FakeClient({"found": False, "results": []}), duration_sec=1435
        )
        assert episode.skips_checked_at is not None
        assert skips_service.external_due(episode) is False

        episode.skips_checked_at = None
        broken = _FakeClient(error=httpx.ConnectError("сеть недоступна"))
        await skips_service.fetch_external(db, episode, client=broken, duration_sec=1435)
        assert episode.skips_checked_at is None
        assert skips_service.external_due(episode) is True


@pytest.mark.asyncio
async def test_catalog_is_not_asked_without_mal_id_or_beyond_first_season(
    client: TestClient,  # noqa: ARG001
) -> None:
    from app.db.session import session_scope
    from app.models import Episode

    no_mal = _seed_episode(mal_id="")
    fake = _FakeClient(ANISKIP_OK)
    with session_scope() as db:
        episode = db.get(Episode, no_mal["episode_id"])
        assert await skips_service.fetch_external(db, episode, client=fake, duration_sec=1435) is False
    assert fake.calls == []

    # у второго сезона своя нумерация, а внешний идентификатор тайтла — от первого:
    # ответ пришёл бы правдоподобный, но не про эту серию
    with session_scope() as db:
        episode = db.get(Episode, no_mal["episode_id"])
        episode.season_no = 2
        assert skips_service.external_due(episode) is False


@pytest.mark.asyncio
async def test_catalog_is_not_asked_without_duration(client: TestClient) -> None:  # noqa: ARG001
    """Без длины файла каталог отдаёт вариант для чужого рипа — спрашивать бессмысленно."""
    from app.db.session import session_scope
    from app.models import Episode

    data = _seed_episode()
    fake = _FakeClient(ANISKIP_OK)
    with session_scope() as db:
        episode = db.get(Episode, data["episode_id"])
        assert await skips_service.fetch_external(db, episode, client=fake, duration_sec=0) is False
    assert fake.calls == []


# --- маршруты ------------------------------------------------------------------------


def test_skips_endpoint_asks_catalog_once(client: TestClient, monkeypatch) -> None:  # noqa: ANN001
    fake = _FakeClient(ANISKIP_OK)
    monkeypatch.setattr("app.api.routes.episodes.get_client", lambda _request: fake)

    _register(client)
    data = _seed_episode()

    first = client.get(f"/api/v1/episodes/{data['episode_id']}/skips?duration_sec=1435")
    assert first.status_code == 200, first.text
    kinds = {item["kind"]: item for item in first.json()["items"]}
    assert set(kinds) == {"opening", "ending"}
    assert kinds["ending"]["action"] == "next"
    assert kinds["opening"]["source_label"] == "AniSkip"

    second = client.get(f"/api/v1/episodes/{data['episode_id']}/skips?duration_sec=1435")
    assert second.status_code == 200
    assert len(fake.calls) == 1, "второй запрос обязан отвечать из базы"


def test_manual_mark_overrides_catalog_and_can_be_removed(client: TestClient) -> None:
    _register(client)
    data = _seed_episode()
    episode_id = data["episode_id"]

    from app.db.session import session_scope

    with session_scope() as db:
        db.add(
            _skip(
                episode_id=episode_id,
                start_sec=56,
                end_sec=145,
                provider="aniskip",
                ref_duration_sec=1435,
            )
        )

    marked = client.put(
        f"/api/v1/episodes/{episode_id}/skips",
        json={"kind": "opening", "end_sec": 150, "duration_sec": 1435},
        headers=_csrf(client),
    )
    assert marked.status_code == 200, marked.text
    opening = next(i for i in marked.json()["items"] if i["kind"] == "opening")
    assert (opening["provider"], opening["end_sec"], opening["is_user"]) == ("user", 150, True)
    # начало берём из варианта каталога: зритель правит промах, а не размечает с нуля
    assert opening["start_sec"] == 56

    removed = client.delete(f"/api/v1/episodes/{episode_id}/skips/all", headers=_csrf(client))
    assert removed.status_code == 200, removed.text
    back = next(i for i in removed.json()["items"] if i["kind"] == "opening")
    assert (back["provider"], back["end_sec"]) == ("aniskip", 145)


def test_bounds_are_marked_one_at_a_time(client: TestClient) -> None:
    """Заставка бывает не в начале серии, поэтому начало и конец отмечаются по отдельности."""
    _register(client)
    data = _seed_episode()
    episode_id = data["episode_id"]

    # зритель дошёл до начала заставки и нажал кнопку — конца он ещё не знает
    started = client.put(
        f"/api/v1/episodes/{episode_id}/skips",
        json={"kind": "opening", "start_sec": 300, "duration_sec": 1435},
        headers=_csrf(client),
    )
    assert started.status_code == 200, started.text
    opening = next(i for i in started.json()["items"] if i["kind"] == "opening")
    assert (opening["start_sec"], opening["end_sec"]) == (300, 390)

    # через полторы минуты заставка кончилась — второе нажатие правит только конец
    ended = client.put(
        f"/api/v1/episodes/{episode_id}/skips",
        json={"kind": "opening", "end_sec": 377, "duration_sec": 1435},
        headers=_csrf(client),
    )
    assert ended.status_code == 200, ended.text
    opening = next(i for i in ended.json()["items"] if i["kind"] == "opening")
    assert (opening["start_sec"], opening["end_sec"]) == (300, 377)


def test_ending_marked_by_start_runs_to_the_end_of_file(client: TestClient) -> None:
    _register(client)
    data = _seed_episode()

    marked = client.put(
        f"/api/v1/episodes/{data['episode_id']}/skips",
        json={"kind": "ending", "start_sec": 1380, "duration_sec": 1435},
        headers=_csrf(client),
    )
    ending = next(i for i in marked.json()["items"] if i["kind"] == "ending")
    assert (ending["start_sec"], ending["end_sec"]) == (1380, 1435)
    assert ending["action"] == "next"


def test_mark_without_any_bound_is_rejected(client: TestClient) -> None:
    _register(client)
    data = _seed_episode()

    r = client.put(
        f"/api/v1/episodes/{data['episode_id']}/skips",
        json={"kind": "opening", "duration_sec": 1435},
        headers=_csrf(client),
    )
    assert r.status_code == 422
    assert r.json()["type"].endswith("skip_no_bound")


def test_manual_mark_validates_bounds_and_requires_csrf(client: TestClient) -> None:
    _register(client)
    data = _seed_episode()
    episode_id = data["episode_id"]

    too_long = client.put(
        f"/api/v1/episodes/{episode_id}/skips",
        json={"kind": "opening", "start_sec": 0, "end_sec": 1200, "duration_sec": 1435},
        headers=_csrf(client),
    )
    assert too_long.status_code == 422

    out_of_range = client.put(
        f"/api/v1/episodes/{episode_id}/skips",
        json={"kind": "opening", "start_sec": 10, "end_sec": 1500, "duration_sec": 1435},
        headers=_csrf(client),
    )
    assert out_of_range.status_code == 422

    no_csrf = client.put(
        f"/api/v1/episodes/{episode_id}/skips",
        json={"kind": "opening", "end_sec": 145, "duration_sec": 1435},
    )
    assert no_csrf.status_code == 403


def test_episode_card_still_reports_timings(client: TestClient) -> None:
    """Контракт карточки серии не изменился, хотя колонок под тайминги больше нет."""
    _register(client)
    data = _seed_episode()

    from app.db.session import session_scope

    with session_scope() as db:
        db.add(
            _skip(
                episode_id=data["episode_id"],
                start_sec=56,
                end_sec=145,
                provider="site",
                source_slug="anilibria",
                ref_duration_sec=1435,
            )
        )
        db.add(
            _skip(
                episode_id=data["episode_id"],
                kind="ending",
                start_sec=1347,
                end_sec=1434,
                provider="site",
                source_slug="anilibria",
                ref_duration_sec=1435,
            )
        )

    card = client.get(f"/api/v1/episodes/{data['episode_id']}").json()
    assert (card["intro_start_sec"], card["intro_end_sec"]) == (56, 145)
    assert card["outro_start_sec"] == 1347


# --- путь данных от источника --------------------------------------------------------


def test_site_timings_reach_the_database(client: TestClient) -> None:
    """Опенинг и эндинг доезжают от адаптера до базы: раньше эндинг терялся по дороге."""
    from app.db.session import session_scope
    from app.models import EpisodeSkip

    data = _seed_episode()
    with session_scope() as db:
        skips_service.store_from_source(
            db,
            data["episode_id"],
            opening=(56, 145),
            ending=(1347, 1434),
            source_slug="anilibria",
            ref_duration_sec=1435,
        )

    with session_scope() as db:
        rows = db.scalars(
            select(EpisodeSkip).where(EpisodeSkip.episode_id == data["episode_id"])
        ).all()
        assert {row.kind for row in rows} == {"opening", "ending"}
        assert all(row.source_slug == "anilibria" for row in rows)


def test_second_site_does_not_overwrite_the_first(client: TestClient) -> None:
    """У каждого сайта своя строка: спор «кто первый, тот и прав» больше не возникает."""
    from app.db.session import session_scope
    from app.models import EpisodeSkip

    data = _seed_episode()
    with session_scope() as db:
        skips_service.store_from_source(
            db, data["episode_id"], opening=(56, 145), source_slug="anilibria", ref_duration_sec=1435
        )
        skips_service.store_from_source(
            db, data["episode_id"], opening=(88, 178), source_slug="yummyanime", ref_duration_sec=1470
        )

    with session_scope() as db:
        rows = db.scalars(
            select(EpisodeSkip).where(
                EpisodeSkip.episode_id == data["episode_id"], EpisodeSkip.kind == "opening"
            )
        ).all()
        assert {row.source_slug: row.end_sec for row in rows} == {
            "anilibria": 145,
            "yummyanime": 178,
        }


def test_settings_survive_partial_update(client: TestClient) -> None:
    """Панель списков не знает про плеер: её сохранение не должно сбрасывать чужие ключи."""
    _register(client)

    client.patch(
        "/api/v1/auth/me", json={"settings": {"skip_mode": "auto_all"}}, headers=_csrf(client)
    )
    after = client.patch(
        "/api/v1/auth/me", json={"settings": {"per_page": 24}}, headers=_csrf(client)
    )
    assert after.status_code == 200, after.text
    settings = after.json()["settings"]
    assert settings["skip_mode"] == "auto_all"
    assert settings["per_page"] == 24
