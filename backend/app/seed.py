"""Справочные данные: 18 сайтов-источников и жанры.

Уровень поддержки каждого сайта — честный: цифры «18 источников» и «поддерживается 14»
в интерфейсе считаются из этой таблицы, а не зашиты в вёрстку.
"""

from __future__ import annotations

import logging

from sqlalchemy import select

from app.db.session import session_scope
from app.models import Genre, SourceSite

log = logging.getLogger(__name__)

# slug, name, domain, домены-алиасы, adapter, support_level, метаданные/серии/видео, буква, цвет, rpm
SITES: list[dict] = [
    {
        "slug": "anilibria",
        "name": "AniLibria",
        "domain": "anilibria.top",
        "domains_json": ["anilibria.tv", "aniliberty.top", "www.anilibria.tv"],
        "adapter": "anilibria",
        "support_level": "api",
        "provides_metadata": 1,
        "provides_episodes": 1,
        "provides_video": 1,
        "logo_letter": "A",
        "accent_color": "#00F2FF",
        "rate_limit_rpm": 60,
        "capabilities_json": ["title", "episode_list", "episode_titles", "air_dates", "streams", "search", "schedule"],
    },
    {
        "slug": "anilist",
        "name": "AniList",
        "domain": "anilist.co",
        "domains_json": ["graphql.anilist.co"],
        "adapter": "anilist",
        "support_level": "api",
        "provides_metadata": 1,
        "provides_episodes": 0,
        "provides_video": 0,
        "logo_letter": "A",
        "accent_color": "#582CFF",
        "rate_limit_rpm": 25,
        "capabilities_json": ["title", "air_dates", "search", "schedule"],
    },
    {
        "slug": "shikimori",
        "name": "Shikimori",
        "domain": "shikimori.one",
        "domains_json": ["shikimori.me", "shikimori.org", "shikimori.io"],
        "adapter": "shikimori",
        "support_level": "api",
        "provides_metadata": 1,
        "provides_episodes": 0,
        "provides_video": 0,
        "logo_letter": "S",
        "accent_color": "#BF40FF",
        "rate_limit_rpm": 90,
        "capabilities_json": ["title", "air_dates", "search"],
    },
    {
        "slug": "myanimelist",
        "name": "MyAnimeList",
        "domain": "myanimelist.net",
        "domains_json": ["api.jikan.moe"],
        "adapter": "jikan",
        "support_level": "api",
        "provides_metadata": 1,
        "provides_episodes": 0,
        "provides_video": 0,
        "logo_letter": "M",
        "accent_color": "#2E51A2",
        "rate_limit_rpm": 60,
        "capabilities_json": ["title", "search"],
    },
]

# Сайты, разбираемые по yaml-профилю. Последнее поле — отдаёт ли сайт видео,
# которое наш плеер способен открыть.
_PROFILE_SITES = [
    ("jutsu", "Jut.su", "jut.su", [], "J", "#FF6B35", 0),
    ("animevost", "AnimeVost", "animevost.org", ["v2.vost.pw"], "A", "#4CAF50", 0),
    ("anidub", "AniDub", "online.anidub.com", ["anidub.com"], "A", "#FF9800", 0),
    ("amdonline", "AniMedia Online", "amd.online", [], "A", "#00BFA5", 1),
]

for _slug, _name, _domain, _aliases, _letter, _color, _video in _PROFILE_SITES:
    SITES.append(
        {
            "slug": _slug,
            "name": _name,
            "domain": _domain,
            "domains_json": _aliases,
            "adapter": "profile",
            "profile_key": _slug,
            "support_level": "profile",
            "provides_metadata": 1,
            "provides_episodes": 1,
            "provides_video": _video,
            "logo_letter": _letter,
            "accent_color": _color,
            "rate_limit_rpm": 30,
            "capabilities_json": (
                ["title", "episode_list", "episode_titles", "streams"]
                if _video
                else ["title", "episode_list", "episode_titles"]
            ),
            "is_enabled": 1,
            "health_status": "ok",
            "last_error": "",
        }
    )

# Сайты, чью страницу разобрать нельзя — она собирается в браузере или закрыта формой
# входа, — но чьё собственное API открыто и отдаёт список серий. Плееры у всех троих
# наш проигрыватель не открывает, поэтому видео они не дают.
_API_SITES = [
    ("anime365", "Anime365", "anime365.ru", ["smotret-anime.online", "smotret-anime.org"], "A", "#00BCD4"),
    ("animelib", "AnimeLib", "animelib.org", ["anilib.me", "anilib.top"], "A", "#9C27B0"),
    ("yummyanime", "Yummy Anime", "yummy-anime.ru", ["yummyani.me", "yummyanime.club"], "Y", "#FFC107"),
]

for _slug, _name, _domain, _aliases, _letter, _color in _API_SITES:
    SITES.append(
        {
            "slug": _slug,
            "name": _name,
            "domain": _domain,
            "domains_json": _aliases,
            "adapter": _slug,
            "support_level": "api",
            "provides_metadata": 1,
            "provides_episodes": 1,
            "provides_video": 0,
            "logo_letter": _letter,
            "accent_color": _color,
            "rate_limit_rpm": 30,
            "capabilities_json": ["title", "episode_list", "episode_titles", "air_dates"],
            "is_enabled": 1,
            "health_status": "ok",
            "last_error": "",
        }
    )

# Сайты, заявленные в дизайне, но недоступные по факту. Уровень поддержки — не обещание
# на будущее, а состояние на сегодня: витрина считает цифры отсюда, и приписывать
# источнику работоспособность, которой нет, значит врать пользователю на главной.
_DEAD_SITES = [
    (
        "animego",
        "AnimeGO",
        "animego.org",
        ["animego.one", "animego.me"],
        "A",
        "#7C4DFF",
        "Сайт отвечает только браузеру с проверкой DDoS-Guard — обход защиты в проект не заложен",
    ),
    (
        "animedia",
        "AniMedia",
        "animedia.tv",
        [],
        "A",
        "#03A9F4",
        "Сайт зациклил переадресацию на самого себя — страницы не открываются",
    ),
    (
        "sovetromantica",
        "Sovetromantica",
        "sovetromantica.com",
        [],
        "S",
        "#E91E63",
        "Домен сменил владельца: по адресу больше нет аниме-каталога",
    ),
    (
        "studioband",
        "Studio Band",
        "studioband.tv",
        [],
        "S",
        "#8BC34A",
        "Домен источника не разрешается в DNS",
    ),
]

for _slug, _name, _domain, _aliases, _letter, _color, _reason in _DEAD_SITES:
    SITES.append(
        {
            "slug": _slug,
            "name": _name,
            "domain": _domain,
            "domains_json": _aliases,
            "adapter": "generic",
            "support_level": "unsupported",
            "provides_metadata": 0,
            "provides_episodes": 0,
            "provides_video": 0,
            "logo_letter": _letter,
            "accent_color": _color,
            "rate_limit_rpm": 10,
            "capabilities_json": [],
            "is_enabled": 0,
            "health_status": "down",
            "last_error": _reason,
        }
    )

SITES += [
    {
        "slug": "hdrezka",
        "name": "HDrezka",
        "domain": "hdrezka.ag",
        "domains_json": ["rezka.ag"],
        "adapter": "generic",
        "support_level": "generic",
        "provides_metadata": 1,
        "provides_episodes": 1,
        "provides_video": 0,
        "logo_letter": "H",
        "accent_color": "#607D8B",
        "rate_limit_rpm": 20,
        "capabilities_json": ["title", "episode_list"],
    },
    {
        "slug": "amedia",
        "name": "Amedia",
        "domain": "amedia.site",
        "domains_json": [],
        "adapter": "generic",
        "support_level": "generic",
        "provides_metadata": 1,
        "provides_episodes": 1,
        "provides_video": 0,
        "logo_letter": "A",
        "accent_color": "#795548",
        "rate_limit_rpm": 20,
        "capabilities_json": ["title", "episode_list"],
    },
    {
        # Widevine DRM: расшифровать поток невозможно в принципе — в UI зеркало «Недоступен»
        "slug": "crunchyroll",
        "name": "Crunchyroll",
        "domain": "crunchyroll.com",
        "domains_json": ["www.crunchyroll.com"],
        "adapter": "generic",
        "support_level": "drm_blocked",
        "provides_metadata": 1,
        "provides_episodes": 1,
        "provides_video": 0,
        "logo_letter": "C",
        "accent_color": "#F47521",
        "rate_limit_rpm": 10,
        "capabilities_json": ["title"],
        "last_error": "Контент защищён DRM (Widevine) — воспроизведение через AnimeHub невозможно",
    },
    {
        # домены Kodik не резолвятся на уровне TLD-серверов — парсер писать не во что
        "slug": "kodik",
        "name": "Kodik",
        "domain": "kodik.info",
        "domains_json": ["kodik.cc", "aniqit.com", "kodik.biz"],
        "adapter": "generic",
        "support_level": "unsupported",
        "provides_metadata": 0,
        "provides_episodes": 0,
        "provides_video": 0,
        "logo_letter": "K",
        "accent_color": "#3F51B5",
        "rate_limit_rpm": 10,
        "capabilities_json": [],
        "is_enabled": 0,
        "health_status": "down",
        "last_error": "Домены источника не разрешаются в DNS",
    },
]

GENRES: list[tuple[str, str, str]] = [
    ("action", "Экшен", "Action"),
    ("adventure", "Приключения", "Adventure"),
    ("comedy", "Комедия", "Comedy"),
    ("drama", "Драма", "Drama"),
    ("fantasy", "Фэнтези", "Fantasy"),
    ("magic", "Магия", "Magic"),
    ("shounen", "Сёнэн", "Shounen"),
    ("shoujo", "Сёдзё", "Shoujo"),
    ("seinen", "Сэйнэн", "Seinen"),
    ("romance", "Романтика", "Romance"),
    ("sci-fi", "Sci-Fi", "Sci-Fi"),
    ("mystery", "Мистика", "Mystery"),
    ("psychological", "Психологическое", "Psychological"),
    ("historical", "Историческое", "Historical"),
    ("slice-of-life", "Повседневность", "Slice of Life"),
    ("sports", "Спорт", "Sports"),
    ("horror", "Ужасы", "Horror"),
    ("mecha", "Меха", "Mecha"),
    ("music", "Музыка", "Music"),
    ("thriller", "Триллер", "Thriller"),
    ("supernatural", "Сверхъестественное", "Supernatural"),
    ("school", "Школа", "School"),
]


def seed() -> None:
    with session_scope() as db:
        existing = {s.slug: s for s in db.scalars(select(SourceSite)).all()}
        for row in SITES:
            data = dict(row)
            slug = data.pop("slug")
            site = existing.get(slug)
            if site is None:
                db.add(SourceSite(slug=slug, **data))
            else:
                # Обновляем справочные поля, не трогая накопленные счётчики. Здоровье
                # обычно накапливается наблюдениями и переписывать его нельзя, но если
                # справочник называет сайт нерабочим — это решение о сайте, а не замер,
                # и оно должно доезжать до витрины.
                for field in (
                    "name",
                    "domain",
                    "domains_json",
                    "adapter",
                    "profile_key",
                    "support_level",
                    "capabilities_json",
                    "provides_metadata",
                    "provides_episodes",
                    "provides_video",
                    "logo_letter",
                    "accent_color",
                    "rate_limit_rpm",
                    "is_enabled",
                    "health_status",
                    "last_error",
                ):
                    if field in data:
                        setattr(site, field, data[field])

        known_genres = {g.slug for g in db.scalars(select(Genre)).all()}
        for slug, name_ru, name_en in GENRES:
            if slug not in known_genres:
                db.add(Genre(slug=slug, name_ru=name_ru, name_en=name_en))

    log.info("seed: %d сайтов, %d жанров", len(SITES), len(GENRES))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    seed()
    print(f"seed ok: {len(SITES)} сайтов, {len(GENRES)} жанров")
