"""Каталог: фильтры по каждому измерению, сортировки, пагинация, подсказка и поиск."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db.session import session_scope
from app.db.types import utcnow
from app.models import (
    Anime,
    AnimeSource,
    Episode,
    EpisodeSource,
    EpisodeSourceTrack,
    SourceSite,
)
from app.services import anime_service

# ---------------------------------------------------------------------------------------
# фикстуры данных: пять тайтлов с сериями, зеркалами, дорожками и источниками
# ---------------------------------------------------------------------------------------


def _site_id(db, slug: str) -> int:
    site = db.scalar(select(SourceSite).where(SourceSite.slug == slug))
    assert site is not None, f"в справочнике нет сайта {slug}"
    return site.id


def _add_source(
    db,
    anime: Anime,
    slug: str,
    *,
    status: str = "synced",
    found: int = 0,
    expected: int = 0,
    role: str = "both",
    audio: int = 0,
    subs: int = 0,
    summary: str = "",
    error: str = "",
    minutes_ago: int = 5,
) -> AnimeSource:
    source = AnimeSource(
        anime_id=anime.id,
        site_id=_site_id(db, slug),
        url=f"https://{slug}.example/anime/{anime.slug}",
        role=role,
        status=status,
        episodes_found=found,
        episodes_expected=expected,
        audio_tracks_count=audio,
        sub_tracks_count=subs,
        tracks_summary=summary,
        error_message=error,
        error_code="http_403" if error else "",
        last_synced_at=utcnow() - timedelta(minutes=minutes_ago),
    )
    db.add(source)
    db.flush()
    return source


def _add_episode(
    db,
    anime: Anime,
    number: int,
    *,
    season: int = 1,
    category: str = "regular",
    title: str = "",
    duration: int = 1440,
    days_ago: int = 7,
    mirrors: list[dict[str, Any]] | None = None,
    sources: dict[str, AnimeSource] | None = None,
) -> Episode:
    episode = Episode(
        anime_id=anime.id,
        season_no=season,
        number=number,
        category=category,
        title_ru=title or f"Серия {number}",
        duration_sec=duration,
        aired_at=utcnow() - timedelta(days=days_ago),
    )
    db.add(episode)
    db.flush()

    for mirror in mirrors or []:
        parent = (sources or {})[mirror["site"]]
        row = EpisodeSource(
            episode_id=episode.id,
            anime_source_id=parent.id,
            site_id=parent.site_id,
            page_url=f"{parent.url}/episode-{number}-{mirror['site']}",
            embed_url="",
            quality_max=mirror.get("quality", ""),
            audio_label=mirror.get("audio_label", ""),
            audio_lang=mirror.get("audio_lang", ""),
            audio_kind=mirror.get("audio_kind", "none"),
            duration_sec=duration,
            health="stable",
            priority=mirror.get("priority", 100),
        )
        db.add(row)
        db.flush()
        for lang, label in mirror.get("subs", []):
            db.add(
                EpisodeSourceTrack(
                    episode_source_id=row.id,
                    kind="sub",
                    lang=lang,
                    label=label,
                    format="vtt",
                )
            )
    episode.mirrors_count = len(mirrors or [])
    db.flush()
    return episode


RU_DUB = {"audio_kind": "dub", "audio_lang": "ru", "audio_label": "AniLibria"}
RU_DUB2 = {"audio_kind": "voiceover", "audio_lang": "ru", "audio_label": "AnimeVost"}
ORIGINAL = {"audio_kind": "original", "audio_lang": "ja", "audio_label": "Оригинал"}


def seed_world() -> dict[str, int]:
    """Пять тайтлов, покрывающих все измерения фильтров каталога. Возвращает slug → id."""
    with session_scope() as db:
        frieren = anime_service.upsert_anime(
            db,
            title_ru="Провожающая в последний путь Фрирен",
            title_romaji="Sousou no Frieren",
            title_en="Frieren: Beyond Journey's End",
            title_native="葬送のフリーレン",
            kind="tv",
            status="ongoing",
            season_year=2024,
            episodes_total=28,
            duration_min=24,
            description="Эльфийка Фрирен пережила своих спутников по отряду героя.",
            poster_url="https://cdn.example/frieren.jpg",
            poster_source_slug="shikimori",
            rating_score=8.94,
            rating_votes=12480,
            genres=["adventure", "drama", "fantasy", "shounen"],
            aliases=["Фрирен"],
            external_ids={"shikimori": "52991"},
        )
        sources = {
            "animego": _add_source(
                db, frieren, "animego", found=28, expected=28, audio=2,
                summary="AniLibria · AnimeVost", minutes_ago=5,
            ),
            "shikimori": _add_source(
                db, frieren, "shikimori", role="metadata", found=28, expected=28, subs=1,
                summary="Субтитры RU", minutes_ago=12,
            ),
            "crunchyroll": _add_source(
                db, frieren, "crunchyroll", status="syncing", found=26, expected=28, subs=2,
                summary="Субтитры EN · RU", minutes_ago=60,
            ),
            "anilibria": _add_source(
                db, frieren, "anilibria", found=24, expected=28, audio=1,
                summary="AniLibria", minutes_ago=180,
            ),
            "jutsu": _add_source(
                db, frieren, "jutsu", status="stale", found=28, expected=28, audio=2,
                summary="AniDUB · Студийная", minutes_ago=2880,
            ),
            "anime365": _add_source(
                db, frieren, "anime365", status="error", found=18, expected=28, subs=1,
                summary="Субтитры RU",
                error="Anime365 вернул 403 при последнем разборе страницы — 10 серий недоступны",
                minutes_ago=5760,
            ),
        }
        for number in range(1, 7):
            _add_episode(
                db,
                frieren,
                number,
                title=f"Серия {number}",
                days_ago=40 - number * 7,
                sources=sources,
                mirrors=[
                    {"site": "animego", "quality": "1080p", "priority": 10, **RU_DUB},
                    {"site": "anilibria", "quality": "1080p", "priority": 20, **RU_DUB2},
                    {
                        "site": "crunchyroll",
                        "quality": "1080p",
                        "priority": 30,
                        "subs": [("ru", "Русские"), ("en", "English")],
                        **ORIGINAL,
                    },
                ],
            )
        _add_episode(db, frieren, 1, season=2, title="Новый сезон", days_ago=1, sources=sources)
        _add_episode(
            db, frieren, 1, category="movie", title="Фильм: путь на север", days_ago=100,
            sources=sources,
        )

        jujutsu = anime_service.upsert_anime(
            db,
            title_ru="Магическая битва",
            title_romaji="Jujutsu Kaisen",
            kind="tv",
            status="released",
            season_year=2023,
            episodes_total=2,
            duration_min=24,
            rating_score=8.9,
            genres=["action", "shounen", "drama"],
        )
        jj_sources = {
            slug: _add_source(db, jujutsu, slug, found=2, expected=2, audio=1, summary="AniLibria")
            for slug in ("animego", "anilibria", "jutsu", "animevost", "yummyanime")
        }
        for number in (1, 2):
            _add_episode(
                db,
                jujutsu,
                number,
                days_ago=200,
                sources=jj_sources,
                mirrors=[{"site": "animego", "quality": "720p", **RU_DUB}],
            )

        kaze = anime_service.upsert_anime(
            db,
            title_ru="Ветер крепчает",
            title_romaji="Kaze Tachinu",
            kind="movie",
            status="released",
            season_year=2013,
            episodes_total=1,
            duration_min=126,
            rating_score=8.3,
            genres=["drama", "historical"],
        )
        kaze_sources = {"anilibria": _add_source(db, kaze, "anilibria", found=1, expected=1, subs=1)}
        _add_episode(
            db,
            kaze,
            1,
            days_ago=3000,
            duration=7560,
            sources=kaze_sources,
            mirrors=[
                {
                    "site": "anilibria",
                    "quality": "480p",
                    "subs": [("ru", "Русские")],
                    **ORIGINAL,
                }
            ],
        )

        dandadan = anime_service.upsert_anime(
            db,
            title_ru="Дандадан",
            title_romaji="Dandadan",
            kind="tv",
            status="ongoing",
            season_year=2024,
            episodes_total=12,
            duration_min=24,
            rating_score=8.6,
            genres=["action", "comedy", "supernatural"],
        )
        dd_sources = {
            slug: _add_source(db, dandadan, slug, found=2, expected=12, audio=1)
            for slug in ("animego", "anilibria")
        }
        for number in (1, 2):
            _add_episode(
                db,
                dandadan,
                number,
                days_ago=10,
                sources=dd_sources,
                mirrors=[{"site": "animego", "quality": "1080p", **RU_DUB}],
            )

        kaiju = anime_service.upsert_anime(
            db,
            title_ru="Кайдзю №8",
            title_romaji="Kaiju No. 8",
            kind="tv",
            status="released",
            season_year=2024,
            episodes_total=12,
            duration_min=24,
            rating_score=8.0,
            genres=["action", "sci-fi"],
        )
        kj_sources = {
            slug: _add_source(db, kaiju, slug, found=3, expected=12, subs=1)
            for slug in ("animego", "jutsu", "sovetromantica", "animedia")
        }
        for number in (1, 2, 3):
            _add_episode(
                db,
                kaiju,
                number,
                days_ago=30,
                sources=kj_sources,
                mirrors=[
                    {
                        "site": "animego",
                        "quality": "720p",
                        "subs": [("ru", "Русские")],
                        "audio_kind": "none",
                    }
                ],
            )

        ids = {
            "frieren": frieren.id,
            "jujutsu": jujutsu.id,
            "kaze": kaze.id,
            "dandadan": dandadan.id,
            "kaiju": kaiju.id,
        }
        for anime_id in ids.values():
            anime_service.recount(db, anime_id)
        # индекс переписываем целиком: виртуальная таблица переживает пересоздание схемы в фикстуре
        anime_service.rebuild_fts(db)
        return ids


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


def _titles(payload: dict) -> set[str]:
    return {item["title"] for item in payload["items"]}


def _ids(payload: dict) -> list[int]:
    return [item["id"] for item in payload["items"]]


# ---------------------------------------------------------------------------------------
# сервисный слой
# ---------------------------------------------------------------------------------------


def test_slug_transliterates_and_stays_unique(fresh_db) -> None:  # noqa: ANN001, ARG001
    assert anime_service.slugify("Магическая битва") == "magicheskaya-bitva"
    with session_scope() as db:
        first = anime_service.upsert_anime(db, title_ru="Дандадан")
        second = anime_service.upsert_anime(db, title_ru="Дандадан", title_romaji="Dan Da Dan 2")
        assert first.slug == "dandadan"
        # второй тайтл с тем же названием опознан как тот же самый, слаг не задвоился
        assert second.id == first.id

        other = Anime(slug="dandadan-x", title_ru="Другой")
        db.add(other)
        db.flush()
        assert anime_service.unique_slug(db, "Дандадан") == "dandadan-2"


def test_recount_fills_denormalized_counters(world) -> None:  # noqa: ANN001
    with session_scope() as db:
        frieren = db.get(Anime, world["frieren"])
        assert frieren.sources_count == 6
        assert frieren.episodes_count == 8  # 6 серий + серия второго сезона + фильм
        assert frieren.max_quality == "1080p"
        assert frieren.has_ru_dub == 1 and frieren.has_ru_sub == 1 and frieren.has_orig_sub == 1
        assert frieren.audio_tracks_count == 3  # AniLibria, AnimeVost, Оригинал
        assert frieren.sub_tracks_count == 2  # Русские + English
        assert frieren.is_complete == 0  # собрано 7 серий из 28

        jujutsu = db.get(Anime, world["jujutsu"])
        assert jujutsu.is_complete == 1
        assert jujutsu.has_ru_sub == 0


def test_upsert_matches_by_external_id(fresh_db) -> None:  # noqa: ANN001, ARG001
    with session_scope() as db:
        first = anime_service.upsert_anime(
            db, title_ru="Название источника", external_ids={"shikimori": "1"}
        )
        again = anime_service.upsert_anime(
            db,
            title_ru="Совсем другое написание",
            external_ids={"shikimori": "1"},
            poster_url="https://cdn.example/p.jpg",
        )
        assert again.id == first.id
        assert again.title_ru == "Совсем другое написание"
        assert again.poster_url == "https://cdn.example/p.jpg"

        # пустые поля не затирают уже известные данные
        third = anime_service.upsert_anime(db, anime_id=first.id, title_ru="")
        assert third.poster_url == "https://cdn.example/p.jpg"


# ---------------------------------------------------------------------------------------
# фильтры
# ---------------------------------------------------------------------------------------


def test_catalog_returns_cards(client: TestClient) -> None:
    payload = client.get("/api/v1/catalog").json()
    assert payload["total"] == 5
    assert payload["page"] == 1 and payload["pages"] == 1
    card = payload["items"][0]
    assert card["title"] == "Провожающая в последний путь Фрирен"  # сортировка по источникам
    assert card["sources_count"] == 6
    assert card["kind_label"] == "TV"
    assert card["year"] == 2024
    assert "Sousou no Frieren" in card["title_secondary"]
    assert any(b["label"] == "6 источников" for b in card["badges"])


def test_filter_by_genre_is_conjunctive(client: TestClient) -> None:
    only_action = client.get("/api/v1/catalog", params={"genre": "action"}).json()
    assert only_action["total"] == 3

    both = client.get("/api/v1/catalog", params={"genre": ["action", "comedy"]}).json()
    assert _titles(both) == {"Дандадан"}


def test_filter_by_year_status_kind(client: TestClient) -> None:
    assert client.get("/api/v1/catalog", params={"year_from": 2024}).json()["total"] == 3
    assert (
        client.get("/api/v1/catalog", params={"year_from": 2013, "year_to": 2013}).json()["total"]
        == 1
    )
    assert client.get("/api/v1/catalog", params={"status": "ongoing"}).json()["total"] == 2
    assert _titles(client.get("/api/v1/catalog", params={"kind": "movie"}).json()) == {
        "Ветер крепчает"
    }


def test_filter_by_site_and_min_sources(client: TestClient) -> None:
    assert _titles(client.get("/api/v1/catalog", params={"site": "sovetromantica"}).json()) == {
        "Кайдзю №8"
    }
    assert client.get("/api/v1/catalog", params={"min_sources": 5}).json()["total"] == 2


def test_filter_by_audio_quality_score_and_completeness(client: TestClient) -> None:
    assert client.get("/api/v1/catalog", params={"audio": "ru_dub"}).json()["total"] == 3
    assert client.get("/api/v1/catalog", params={"audio": "ru_sub"}).json()["total"] == 3
    assert client.get("/api/v1/catalog", params={"audio": "orig_sub"}).json()["total"] == 2

    # 720p значит «не хуже 720p», поэтому 1080p-тайтлы тоже попадают
    assert client.get("/api/v1/catalog", params={"quality": "720p"}).json()["total"] == 4
    assert client.get("/api/v1/catalog", params={"quality": "1080p"}).json()["total"] == 2

    assert client.get("/api/v1/catalog", params={"score_min": 8.5}).json()["total"] == 3
    assert client.get("/api/v1/catalog", params={"score_max": 8.3}).json()["total"] == 2
    assert client.get("/api/v1/catalog", params={"complete_only": True}).json()["total"] == 2


def test_search_query_inside_catalog(client: TestClient) -> None:
    payload = client.get("/api/v1/catalog", params={"q": "фрирен"}).json()
    assert _titles(payload) == {"Провожающая в последний путь Фрирен"}
    assert client.get("/api/v1/catalog", params={"q": "несуществующее"}).json()["total"] == 0


def test_similar_to_narrows_catalog(client: TestClient, world: dict[str, int]) -> None:
    payload = client.get("/api/v1/catalog", params={"similar_to": world["frieren"]}).json()
    found = set(_ids(payload))
    assert world["frieren"] not in found
    assert {world["jujutsu"], world["kaze"]} <= found

    # несуществующий тайтл не должен превращаться в «весь каталог»
    assert client.get("/api/v1/catalog", params={"similar_to": "нет-такого"}).json()["total"] == 0


# ---------------------------------------------------------------------------------------
# сортировка и пагинация
# ---------------------------------------------------------------------------------------


def test_sorting(client: TestClient, world: dict[str, int]) -> None:
    by_score = client.get("/api/v1/catalog", params={"sort": "score"}).json()
    assert _ids(by_score)[0] == world["frieren"]

    by_year_asc = client.get("/api/v1/catalog", params={"sort": "year", "order": "asc"}).json()
    assert _ids(by_year_asc)[0] == world["kaze"]

    by_title = client.get("/api/v1/catalog", params={"sort": "title", "order": "asc"}).json()
    assert by_title["items"][0]["title"] == "Ветер крепчает"

    by_sources_asc = client.get(
        "/api/v1/catalog", params={"sort": "sources", "order": "asc"}
    ).json()
    assert _ids(by_sources_asc)[0] == world["kaze"]


def test_pagination(client: TestClient) -> None:
    first = client.get("/api/v1/catalog", params={"per_page": 12, "page": 1}).json()
    assert first["pages"] == 1 and len(first["items"]) == 5

    empty = client.get("/api/v1/catalog", params={"per_page": 12, "page": 3}).json()
    assert empty["items"] == [] and empty["total"] == 5


def test_page_limit_and_per_page_are_validated(client: TestClient) -> None:
    too_deep = client.get("/api/v1/catalog", params={"page": 201})
    assert too_deep.status_code == 422
    assert too_deep.json()["code"] == "too_deep"
    assert too_deep.json()["max_page"] == 200

    bad_size = client.get("/api/v1/catalog", params={"per_page": 25})
    assert bad_size.status_code == 422
    assert bad_size.json()["code"] == "validation_error"


# ---------------------------------------------------------------------------------------
# подсказка «Ослабить фильтры»
# ---------------------------------------------------------------------------------------


def test_hint_points_at_the_most_restrictive_filter(client: TestClient) -> None:
    payload = client.get(
        "/api/v1/catalog", params={"kind": "tv", "audio": "orig_sub"}
    ).json()
    assert payload["total"] == 1

    hint = payload["hint"]
    assert hint["relax"]["dimension"] == "audio"
    assert hint["relax"]["extra_count"] == 3
    assert hint["relax"]["message"] == (
        "Снимите фильтр по озвучке, чтобы увидеть ещё 3 совпадения"
    )
    assert "найдено только 1 тайтл" in hint["message"]


def test_hint_can_point_at_genre(client: TestClient) -> None:
    payload = client.get(
        "/api/v1/catalog", params={"genre": "fantasy", "audio": "ru_sub"}
    ).json()
    assert payload["total"] == 1
    assert payload["hint"]["relax"]["dimension"] == "genre"
    assert payload["hint"]["relax"]["extra_count"] == 2


def test_hint_absent_without_filters(client: TestClient) -> None:
    assert client.get("/api/v1/catalog").json()["hint"] is None


# ---------------------------------------------------------------------------------------
# фасеты и справочники
# ---------------------------------------------------------------------------------------


def test_facets_are_global(client: TestClient) -> None:
    payload = client.get("/api/v1/catalog/facets").json()
    facets = payload["facets"]
    assert payload["total_titles"] == 5

    kinds = {i["code"]: i for i in facets["kind"]}
    assert kinds["tv"]["count"] == 4
    assert kinds["movie"]["count"] == 1
    assert kinds["ova_ona"]["label"] == "OVA / ONA"

    buckets = {i["code"]: i["count"] for i in facets["sources_bucket"]}
    # источников: 6, 5, 4, 2, 1
    assert buckets == {"5plus": 2, "3_4": 1, "1_2": 2}

    audio = {i["code"]: i["count"] for i in facets["audio"]}
    assert audio == {"ru_dub": 3, "ru_sub": 3, "orig_sub": 2}

    quality = {i["code"]: i["count"] for i in facets["quality"]}
    assert quality["1080p"] == 2 and quality["720p"] == 4

    years = {i["code"]: i["count"] for i in facets["year"]}
    assert years == {"2024": 3, "2023": 1, "2013": 1}

    genres = {i["code"]: i["count"] for i in facets["genre"]}
    assert genres["action"] == 3 and genres["adventure"] == 1


def test_facets_rebuild_task_is_registered_and_works(world) -> None:  # noqa: ANN001, ARG001
    from app.models import FacetCount
    from app.workers import queue
    from app.workers.tasks import facets_rebuild

    assert facets_rebuild.KIND in queue._HANDLERS

    written = facets_rebuild.rebuild_now()
    assert written > 0
    with session_scope() as db:
        rows = db.scalars(
            select(FacetCount).where(FacetCount.dimension == "sources_bucket")
        ).all()
        assert {r.code for r in rows} == {"5plus", "3_4", "1_2"}


def test_filters_reference(client: TestClient) -> None:
    payload = client.get("/api/v1/catalog/filters").json()
    assert payload["years"] == {"min": 2013, "max": 2024}
    assert {s["code"] for s in payload["sorts"]} == {
        "sources",
        "score",
        "updated",
        "year",
        "title",
        "popularity",
    }
    assert {s["code"] for s in payload["statuses"]} >= {"ongoing", "released"}
    genres = {g["code"]: g["count"] for g in payload["genres"]}
    assert genres["drama"] == 3
    sites = {s["slug"]: s for s in payload["sites"]}
    assert sites["animego"]["titles_count"] == 4
    assert {b["code"] for b in payload["sources_buckets"]} == {"5plus", "3_4", "1_2"}


# ---------------------------------------------------------------------------------------
# строка поиска
# ---------------------------------------------------------------------------------------


def test_search_by_title_and_alias(client: TestClient, world: dict[str, int]) -> None:
    by_romaji = client.get("/api/v1/search", params={"q": "frieren"}).json()
    assert by_romaji["kind"] == "query"
    assert by_romaji["items"][0]["id"] == world["frieren"]

    by_alias = client.get("/api/v1/search", params={"q": "Фрирен"}).json()
    assert by_alias["items"][0]["id"] == world["frieren"]

    by_ru = client.get("/api/v1/search", params={"q": "магическая"}).json()
    assert by_ru["items"][0]["id"] == world["jujutsu"]

    nothing = client.get("/api/v1/search", params={"q": "ничего похожего"}).json()
    assert nothing["items"] == []


def test_search_detects_url_and_site(client: TestClient) -> None:
    payload = client.get("/api/v1/search", params={"q": "https://jut.su/frieren/"}).json()
    assert payload["kind"] == "url"
    assert payload["detected_site"]["slug"] == "jutsu"
    assert payload["detected_site"]["support_label"] == "Поддерживается"


def test_search_marks_unavailable_site_honestly(client: TestClient) -> None:
    """Сайт, до которого мы не достучимся, распознаётся, но поддерживаемым не зовётся."""
    payload = client.get(
        "/api/v1/search", params={"q": "https://animego.org/anime/frieren-2456"}
    ).json()
    assert payload["detected_site"]["slug"] == "animego"
    assert payload["detected_site"]["support_label"] == "Не поддерживается"

    # домен-алиас из domains_json тоже узнаётся, схему писать необязательно
    alias = client.get("/api/v1/search", params={"q": "anilibria.tv/release/frieren.html"}).json()
    assert alias["kind"] == "url"
    assert alias["detected_site"]["slug"] == "anilibria"

    unknown = client.get("/api/v1/search", params={"q": "https://example.org/anime/1"}).json()
    assert unknown["kind"] == "url"
    assert unknown["detected_site"] is None


def test_search_falls_back_to_like_without_fts(
    client: TestClient, world: dict[str, int], monkeypatch
) -> None:  # noqa: ANN001
    """Без FTS5 поиск обязан работать по anime_alias — сборки SQLite без FTS5 существуют."""
    from app.services import search_service

    monkeypatch.setattr(search_service, "fts_ready", lambda db: False)
    payload = client.get("/api/v1/search", params={"q": "фрирен"}).json()
    assert payload["items"][0]["id"] == world["frieren"]
