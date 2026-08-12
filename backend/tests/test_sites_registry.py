"""Справочник источников обязан совпадать с тем, что проект умеет на самом деле.

Цифра «поддерживается N сайтов» показывается пользователю на главной и на экране
импорта. Она считается из этой таблицы, поэтому запись в ней — обещание: у каждого
поддерживаемого сайта есть чем его разобрать, а недоступный назван недоступным и
объясняет причину.
"""

from __future__ import annotations

from app.api.routes.meta import SUPPORTED_LEVELS
from app.models.source import ADAPTERS
from app.parsers.generic.profile_runner import PROFILES_DIR
from app.seed import SITES

BUILTIN_ADAPTERS = {"anilist", "anilibria", "shikimori", "jikan", "anime365", "animelib", "yummyanime"}


def test_every_supported_site_has_a_parser() -> None:
    """Обещание «поддерживается» подкреплено адаптером или файлом профиля."""
    profiles = {p.stem for p in PROFILES_DIR.glob("*.yaml")}

    for site in SITES:
        if site["support_level"] not in SUPPORTED_LEVELS:
            continue
        adapter = site["adapter"]
        assert adapter in ADAPTERS, f"{site['slug']}: адаптер {adapter} вне списка допустимых"

        if adapter == "profile":
            assert site.get("profile_key") in profiles, f"{site['slug']}: нет файла профиля"
        else:
            assert adapter in BUILTIN_ADAPTERS, f"{site['slug']}: адаптер не написан"


def test_unavailable_sites_explain_themselves() -> None:
    """Сайт, до которого не достучаться, выключен и объясняет причину."""
    dead = [s for s in SITES if s.get("health_status") == "down"]
    assert dead, "справочник обязан честно отражать недоступные источники"

    for site in dead:
        assert site["support_level"] not in SUPPORTED_LEVELS, f"{site['slug']}: обещан рабочим"
        assert not site.get("is_enabled"), f"{site['slug']}: выключен только на словах"
        assert site.get("last_error"), f"{site['slug']}: причина не названа"


def test_profiles_all_belong_to_a_site() -> None:
    """Профиль без записи в справочнике — мёртвый файл, который никто не выберет."""
    declared = {s.get("profile_key") for s in SITES if s["adapter"] == "profile"}

    for path in PROFILES_DIR.glob("*.yaml"):
        assert path.stem in declared, f"профиль {path.name} не привязан ни к одному сайту"


def test_video_is_promised_only_where_the_player_opens_it() -> None:
    """Отметка «даёт видео» — обещание проигрывания, а не наличия плеера на сайте."""
    with_video = {s["slug"] for s in SITES if s.get("provides_video")}

    # AniLibria отдаёт готовые HLS-ссылки, amd.online — плеер, который мы раскрываем
    assert with_video == {"anilibria", "amdonline"}
    for site in SITES:
        if site.get("provides_video"):
            assert "streams" in (site.get("capabilities_json") or [])
