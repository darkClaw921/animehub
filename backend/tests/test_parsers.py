"""Нормализация, матчинг и дедупликация — то, от чего зависит качество импорта."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app.parsers.dedup import Outcome, build_report, classify
from app.parsers.normalize import (
    clean_display_title,
    detect_category,
    normalize_title,
    parse_air_date,
    parse_duration,
    parse_episode_number,
    parse_season,
    quality_from_label,
    slugify,
)
from app.parsers.types import EpisodeRef, SourceRef, StreamRef, TitleCandidate


# --- номера серий: главный источник ошибок при разборе чужих страниц ---


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Серия 12", (12, 0)),
        ("серию 7 смотреть", (7, 0)),
        ("13-я серия", (13, 0)),
        ("24 серия", (24, 0)),
        ("Episode 5", (5, 0)),
        ("EP. 09", (9, 0)),
        ("ep3", (3, 0)),
        ("第12話", (12, 0)),
        ("/episode-8", (8, 0)),
        ("/seriya-15", (15, 0)),
        ("  17  ", (17, 0)),
        ("Серия 12.5", (12, 5)),  # спецвыпуск между сериями
        ("серия 12,5", (12, 5)),
        ("без номера", None),
        ("", None),
    ],
)
def test_parse_episode_number(text: str, expected: tuple[int, int] | None) -> None:
    assert parse_episode_number(text) == expected


def test_sub_number_keeps_specials_apart() -> None:
    """12 и 12.5 обязаны остаться разными сериями — на этом держится ключ дедупликации."""
    assert parse_episode_number("Серия 12") != parse_episode_number("Серия 12.5")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("2 сезон", 2), ("Season 3", 3), ("S02", 2), ("第2期", 2), ("без сезона", 1),
    ],
)
def test_parse_season(text: str, expected: int) -> None:
    assert parse_season(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Фильм: Начало", "movie"),
        ("Gekijouban", "movie"),
        ("Спешл 1", "special"),
        ("OVA 2", "ova"),
        ("Серия 3", "regular"),
    ],
)
def test_detect_category(text: str, expected: str) -> None:
    assert detect_category(text) == expected


# --- нормализация названий ---


def test_normalize_title_strips_site_noise() -> None:
    """Мусор с сайтов не должен мешать сопоставлению тайтлов."""
    left = normalize_title("Фрирен: Провожающая в последний путь — смотреть онлайн в 1080p")
    right = normalize_title("Фрирен: провожающая в последний путь")
    assert left == right


def test_normalize_title_folds_yo() -> None:
    assert normalize_title("Ёжик") == normalize_title("Ежик")


def test_clean_display_title_keeps_case() -> None:
    assert clean_display_title("Sousou no Frieren — смотреть онлайн") == "Sousou no Frieren"


def test_slugify_transliterates() -> None:
    assert slugify("Провожающая в последний путь") == "provozhayuschaya-v-posledniy-put"
    assert slugify("") == "title"


# --- длительность, даты, качество ---


@pytest.mark.parametrize(
    ("value", "expected"),
    [("24:12", 1452), ("1:02:30", 3750), ("24 мин", 1440), ("24 min", 1440), (1560, 1560), (24, 1440), (None, None)],
)
def test_parse_duration(value, expected) -> None:  # noqa: ANN001
    assert parse_duration(value) == expected


def test_parse_air_date_formats() -> None:
    assert parse_air_date("2024-03-21").date().isoformat() == "2024-03-21"
    assert parse_air_date("21.03.2024").date().isoformat() == "2024-03-21"
    assert parse_air_date("21 марта 2024").date().isoformat() == "2024-03-21"
    assert parse_air_date("21 марта", default_year=2024).date().isoformat() == "2024-03-21"
    assert parse_air_date("что-то") is None


@pytest.mark.parametrize(
    ("value", "expected"),
    [("1080", "1080p"), ("1080p", "1080p"), ("FullHD", "1080p"), ("HD", "720p"), ("4k", "2160p"), ("", "")],
)
def test_quality_from_label(value: str, expected: str) -> None:
    assert quality_from_label(value) == expected


# --- дедупликация ---


def _episode(number: int, *, title: str = "Серия", **kwargs) -> EpisodeRef:  # noqa: ANN003
    return EpisodeRef(number=number, title=title, **kwargs)


def test_duplicate_against_library() -> None:
    existing = {(1, "regular", 5, 0): 42}
    decision = classify(_episode(5), existing_keys=existing, seen_keys=set())
    assert decision.outcome is Outcome.DUPLICATE
    assert decision.matched_episode_id == 42


def test_duplicate_within_single_run() -> None:
    seen = {(1, "regular", 5, 0)}
    assert classify(_episode(5), existing_keys={}, seen_keys=seen).outcome is Outcome.DUPLICATE


def test_missing_title_without_any_proof_goes_to_review() -> None:
    """Номер есть, а подтверждения существования серии нет — это и есть кандидат на проверку."""
    bare = EpisodeRef(number=3, title="", page_url="", embed_url="")
    assert classify(bare, existing_keys={}, seen_keys=set()).outcome is Outcome.NEEDS_REVIEW


def test_numbered_episode_without_title_is_found() -> None:
    """У многих сайтов серии только пронумерованы — импорт из-за этого вставать не должен."""
    numbered = _episode(3, title="", page_url="https://example.com/episode/3")
    assert classify(numbered, existing_keys={}, seen_keys=set()).outcome is Outcome.FOUND


def test_episode_known_only_by_player_is_found() -> None:
    """Прямой страницы нет, но есть плеер — серия реальна."""
    embedded = EpisodeRef(number=7, title="", page_url="", embed_url="https://aser.pro/vod/1")
    assert classify(embedded, existing_keys={}, seen_keys=set()).outcome is Outcome.FOUND


def test_number_beyond_announced_goes_to_review() -> None:
    decision = classify(_episode(99), existing_keys={}, seen_keys=set(), episodes_total=12)
    assert decision.outcome is Outcome.NEEDS_REVIEW


def test_episode_without_any_link_is_error() -> None:
    broken = EpisodeRef(number=4, title="Серия", issues=["no_stream"], page_url="")
    assert classify(broken, existing_keys={}, seen_keys=set()).outcome is Outcome.ERROR


def test_good_episode_is_found() -> None:
    good = EpisodeRef(number=4, title="Клятва", page_url="https://example.com/e4")
    assert classify(good, existing_keys={}, seen_keys=set()).outcome is Outcome.FOUND


def test_integrity_report_finds_gaps() -> None:
    decisions = [
        classify(_episode(n, title=f"Серия {n}"), existing_keys={}, seen_keys=set())
        for n in (1, 2, 3, 5, 6)
    ]
    report = build_report(decisions)
    assert report.gaps == [4]
    assert report.ok is False


def test_integrity_report_ok_on_full_range() -> None:
    decisions = [
        classify(_episode(n, title=f"Серия {n}"), existing_keys={}, seen_keys=set())
        for n in range(1, 6)
    ]
    report = build_report(decisions, episodes_total=5)
    assert report.gaps == []
    assert report.ok is True


# --- сопоставление тайтлов ---


def _candidate(**kwargs) -> TitleCandidate:  # noqa: ANN003
    return TitleCandidate(source=SourceRef(site_slug="test", url="https://example.com"), **kwargs)


def test_match_by_external_id_is_exact(fresh_db) -> None:  # noqa: ANN001, ARG001
    from app.db.session import SessionLocal
    from app.parsers.matching import match_title
    from app.services import anime_service

    with SessionLocal() as db:
        anime = anime_service.upsert_anime(
            db,
            title_ru="Провожающая в последний путь Фрирен",
            title_romaji="Sousou no Frieren",
            season_year=2023,
            episodes_total=28,
            external_ids={"anilist": "154587"},
        )
        db.commit()

        result = match_title(db, _candidate(title_romaji="Совсем другое", external_ids={"anilist": "154587"}))
        assert result.decision == "auto"
        assert result.anime is not None and result.anime.id == anime.id
        assert result.confidence_pct == 100


def test_match_by_title_and_year(fresh_db) -> None:  # noqa: ANN001, ARG001
    from app.db.session import SessionLocal
    from app.parsers.matching import match_title
    from app.services import anime_service

    with SessionLocal() as db:
        anime_service.upsert_anime(
            db,
            title_ru="Провожающая в последний путь Фрирен",
            title_romaji="Sousou no Frieren",
            season_year=2023,
            episodes_total=28,
            kind="tv",
        )
        db.commit()

        result = match_title(
            db,
            _candidate(
                title_romaji="Sousou no Frieren", year=2023, episodes_total=28, kind="tv"
            ),
        )
        assert result.decision in ("auto", "suggest")
        assert result.confidence >= 0.7


def test_movie_does_not_match_series(fresh_db) -> None:  # noqa: ANN001, ARG001
    """Фильм и сериал с похожим названием не должны склеиваться в один тайтл."""
    from app.db.session import SessionLocal
    from app.parsers.matching import match_title
    from app.services import anime_service

    with SessionLocal() as db:
        anime_service.upsert_anime(
            db, title_romaji="Magic Battle", season_year=2022, episodes_total=24, kind="tv"
        )
        db.commit()

        result = match_title(
            db,
            _candidate(title_romaji="Magic Battle", year=2023, episodes_total=1, kind="movie"),
        )
        assert result.decision != "auto"


def test_unknown_title_requires_manual_choice(fresh_db) -> None:  # noqa: ANN001, ARG001
    from app.db.session import SessionLocal
    from app.parsers.matching import match_title

    with SessionLocal() as db:
        result = match_title(db, _candidate(title_romaji="Совершенно неизвестный тайтл"))
        assert result.decision == "manual"
        assert result.anime is None


# --- разбор произвольной страницы ---


def test_generic_finds_episode_group() -> None:
    """Эвристика обязана выбрать список серий, а не меню и не блок «похожее»."""
    from selectolax.parser import HTMLParser

    from app.parsers.generic.adapter import GenericHtmlAdapter

    html = """
    <html><body>
      <nav><a href="/">Главная</a><a href="/catalog">Каталог</a></nav>
      <div class="episodes">
        <a href="/anime/x/episode-1">Серия 1 — Начало</a>
        <a href="/anime/x/episode-2">Серия 2 — Дорога</a>
        <a href="/anime/x/episode-3">Серия 3 — Финал</a>
      </div>
      <aside><a href="/anime/y">Похожее аниме</a></aside>
    </body></html>
    """
    adapter = GenericHtmlAdapter(client=None)  # type: ignore[arg-type]
    tree = HTMLParser(html)
    episodes = list(adapter._episodes_from_anchors(tree, "https://example.com/anime/x", 1))  # noqa: SLF001

    assert [e.number for e in episodes] == [1, 2, 3]
    assert all(e.page_url.startswith("https://example.com/anime/x/episode-") for e in episodes)


def test_generic_reads_jsonld() -> None:
    from selectolax.parser import HTMLParser

    from app.parsers.generic.adapter import GenericHtmlAdapter

    html = """
    <html><body><script type="application/ld+json">
    {"@type":"TVSeries","name":"Test Show","seasonNumber":2,
     "episode":[{"@type":"TVEpisode","episodeNumber":1,"name":"Пилот","datePublished":"2024-03-21"},
                {"@type":"TVEpisode","episodeNumber":2,"name":"Вторая","timeRequired":"24:00"}]}
    </script></body></html>
    """
    adapter = GenericHtmlAdapter(client=None)  # type: ignore[arg-type]
    episodes = list(
        adapter._episodes_from_jsonld(HTMLParser(html), "https://example.com/x", 1)  # noqa: SLF001
    )
    assert [e.number for e in episodes] == [1, 2]
    assert episodes[0].title == "Пилот"
    assert episodes[0].season == 2
    assert episodes[0].aired_at == datetime(2024, 3, 21, tzinfo=timezone.utc)
    assert episodes[1].duration_sec == 1440


def test_stream_ref_picks_best_quality() -> None:
    episode = EpisodeRef(
        number=1,
        streams=[
            StreamRef(url="a", quality="480p"),
            StreamRef(url="b", quality="1080p"),
            StreamRef(url="c", quality="720p"),
        ],
    )
    assert episode.quality_max == "1080p"
