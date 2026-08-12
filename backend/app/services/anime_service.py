"""Тайтл: запись (upsert, счётчики, поисковый индекс) и чтение карточки.

Модуль импорта работает с тремя функциями: upsert_anime() создаёт или обновляет тайтл,
дальше импорт сохраняет свои серии и источники и в конце зовёт recount() — только он
пересчитывает денормализованные счётчики, по которым фильтрует каталог. reindex_fts()
вызывать отдельно не нужно: upsert_anime() уже обновляет поисковый индекс.

Здесь же живут словари подписей и форматирование: статус источника превращается
в «Ошибка парсинга» на сервере, чтобы на клиенте не было своей копии маппинга.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping, Sequence
from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import func, or_, select, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.db.session import has_fts5
from app.db.types import utcnow
from app.models import (
    Anime,
    AnimeAlias,
    AnimeExternalId,
    AnimeGenre,
    AnimeSource,
    Episode,
    EpisodeSource,
    EpisodeSourceTrack,
    Genre,
    SourceSite,
    User,
    UserAnimeList,
    WatchProgress,
)
from app.models.anime import KINDS, PROVIDERS, STATUSES
from app.security.sanitize import clean_description, clean_title

# --------------------------------------------------------------------------------------
# подписи (единственное место, где коды превращаются в русский текст)
# --------------------------------------------------------------------------------------

# короткая подпись для карточки: «2024 · TV · 28 эп»
KIND_LABELS: dict[str, str] = {
    "tv": "TV",
    "movie": "Фильм",
    "ova": "OVA",
    "ona": "ONA",
    "special": "Спешл",
    "music": "Клип",
}

STATUS_LABELS: dict[str, str] = {
    "announced": "Анонс",
    "ongoing": "Онгоинг",
    "released": "Вышло",
    "paused": "Приостановлено",
}

SOURCE_STATUS_LABELS: dict[str, str] = {
    "synced": "Синхронизировано",
    "syncing": "Обновляется",
    "stale": "Устарело",
    "error": "Ошибка парсинга",
    "disabled": "Отключено",
}

SOURCE_STATUS_TONES: dict[str, str] = {
    "synced": "ok",
    "syncing": "info",
    "stale": "warn",
    "error": "error",
    "disabled": "muted",
}

SOURCE_ROLE_LABELS: dict[str, str] = {
    "video": "серии и видео",
    "metadata": "метаданные",
    "both": "серии и метаданные",
}

EPISODE_CATEGORY_LABELS: dict[str, str] = {
    "regular": "Серии",
    "movie": "Фильмы",
    "special": "Спешлы",
    "ova": "OVA",
}

WEEKDAY_SHORT = ("ПН", "ВТ", "СР", "ЧТ", "ПТ", "СБ", "ВС")

# порядок качеств: max_quality хранит лучшее найденное, отсюда же считается фильтр «Качество»
QUALITY_RANK: dict[str, int] = {"360p": 1, "480p": 2, "720p": 3, "1080p": 4, "1440p": 5, "2160p": 6}

ACTIVE_SOURCE_STATUSES = ("synced", "syncing", "stale")

# Серия считается досмотренной с этого процента: дальше идут титры, возвращаться туда незачем.
# Единая планка на весь бэкенд — по ней progress_service проставляет is_watched, а карточка
# тайтла решает, предлагать «Пересмотреть» или «Продолжить». Расхождение этих двух чисел давало
# «серых зон», где серия уже отмечена просмотренной, но кнопка всё ещё звала продолжить.
WATCHED_THRESHOLD_PCT = 90.0

DEFAULT_EPISODE_MIN = 24


def plural(n: int, one: str, few: str, many: str) -> str:
    """Русское склонение числительного: 1 источник, 3 источника, 7 источников."""
    n = abs(int(n))
    if n % 10 == 1 and n % 100 != 11:
        return one
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return few
    return many


def humanize_ago(moment: datetime | None, *, now: datetime | None = None) -> str:
    """«5 минут назад» — относительное время не зависит от часового пояса клиента."""
    if moment is None:
        return "не синхронизировался"
    seconds = int(((now or utcnow()) - moment).total_seconds())
    if seconds < 60:
        return "только что"
    minutes = seconds // 60
    if minutes < 60:
        return f"{minutes} {plural(minutes, 'минуту', 'минуты', 'минут')} назад"
    hours = minutes // 60
    if hours < 24:
        return f"{hours} {plural(hours, 'час', 'часа', 'часов')} назад"
    days = hours // 24
    if days < 30:
        return f"{days} {plural(days, 'день', 'дня', 'дней')} назад"
    months = days // 30
    if months < 12:
        return f"{months} {plural(months, 'месяц', 'месяца', 'месяцев')} назад"
    years = max(1, days // 365)
    return f"{years} {plural(years, 'год', 'года', 'лет')} назад"


def kind_label(kind: str) -> str:
    return KIND_LABELS.get(kind, kind.upper())


def status_label(status: str) -> str:
    return STATUS_LABELS.get(status, status)


# --------------------------------------------------------------------------------------
# нормализация названий и слаги
# --------------------------------------------------------------------------------------

_TRANSLIT = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e", "ж": "zh",
    "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o",
    "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "h", "ц": "ts",
    "ч": "ch", "ш": "sh", "щ": "sch", "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu",
    "я": "ya",
}

_NON_WORD = re.compile(r"[^0-9a-zа-я]+")
_NON_SLUG = re.compile(r"[^0-9a-z]+")

SLUG_MAX = 140


def normalize_title(raw: str | None) -> str:
    """Форма для сравнения названий: регистр, ё/е, пунктуация и лишние пробелы не различаются."""
    # NFKD + отбрасывание диакритики: «Pokémon» и «Pokemon» должны совпасть, «№» станет «No»
    value = "".join(
        ch
        for ch in unicodedata.normalize("NFKD", clean_title(raw))
        if not unicodedata.combining(ch)
    )
    value = _NON_WORD.sub(" ", value.casefold().replace("ё", "е"))
    return re.sub(r"\s+", " ", value).strip()[:300]


def slugify(title: str | None) -> str:
    """Слаг для адреса тайтла: кириллица транслитерируется, остальное схлопывается в дефисы."""
    value = normalize_title(title)
    value = "".join(_TRANSLIT.get(ch, ch) for ch in value)
    value = _NON_SLUG.sub("-", value).strip("-")
    return value[:SLUG_MAX].strip("-")


def unique_slug(db: Session, title: str | None, *, anime_id: int | None = None) -> str:
    """Свободный слаг: при коллизии добавляется числовой суффикс (frieren, frieren-2, …)."""
    base = slugify(title) or "anime"
    candidate = base
    suffix = 2
    while True:
        owner = db.scalar(select(Anime.id).where(Anime.slug == candidate))
        if owner is None or owner == anime_id:
            return candidate
        candidate = f"{base[: SLUG_MAX - 6]}-{suffix}"
        suffix += 1


# --------------------------------------------------------------------------------------
# полнотекстовый индекс
# --------------------------------------------------------------------------------------

FTS_TABLE = "anime_fts"

_CREATE_FTS = (
    f"CREATE VIRTUAL TABLE IF NOT EXISTS {FTS_TABLE} "
    "USING fts5(title, aliases, tokenize='unicode61 remove_diacritics 2')"
)


def ensure_fts(db: Session) -> bool:
    """Создаёт таблицу поиска, если SQLite собран с FTS5.

    Таблица обычная, а не external content: её наполняют upsert_anime()/reindex_fts().
    Триггеров нет намеренно — импорт правит тайтл несколькими запросами, и триггеры
    переиндексировали бы недособранную строку.
    """
    if not has_fts5():
        return False
    db.execute(text(_CREATE_FTS))
    return True


def fts_ready(db: Session) -> bool:
    """Индексом можно пользоваться, только если таблица существует и уже наполнена."""
    if not has_fts5():
        return False
    try:
        row = db.execute(text(f"SELECT rowid FROM {FTS_TABLE} LIMIT 1")).fetchone()
    except OperationalError:
        return False
    return row is not None


def reindex_fts(db: Session, anime_id: int) -> None:
    """Переписывает строку индекса для одного тайтла (или убирает её, если тайтл удалён)."""
    if not ensure_fts(db):
        return

    db.execute(text(f"DELETE FROM {FTS_TABLE} WHERE rowid = :id"), {"id": anime_id})
    anime = db.get(Anime, anime_id)
    if anime is None:
        return

    titles = [anime.title_ru, anime.title_romaji, anime.title_en, anime.title_native]
    aliases = list(
        db.scalars(select(AnimeAlias.alias_norm).where(AnimeAlias.anime_id == anime_id)).all()
    )
    # в индекс кладём и исходные, и нормализованные формы: запрос «фрирен» и «Frieren» ловятся одинаково
    alias_blob = " ".join(
        dict.fromkeys(
            [*(normalize_title(t) for t in titles if t), *aliases, *(anime.synonyms_json or [])]
        )
    )
    db.execute(
        text(f"INSERT INTO {FTS_TABLE}(rowid, title, aliases) VALUES (:id, :title, :aliases)"),
        {"id": anime_id, "title": " ".join(t for t in titles if t), "aliases": alias_blob},
    )


def rebuild_fts(db: Session) -> int:
    """Полная пересборка индекса — после массового импорта или смены схемы индекса."""
    if not ensure_fts(db):
        return 0
    db.execute(text(f"DELETE FROM {FTS_TABLE}"))
    ids = list(db.scalars(select(Anime.id)).all())
    for anime_id in ids:
        reindex_fts(db, anime_id)
    return len(ids)


# --------------------------------------------------------------------------------------
# upsert
# --------------------------------------------------------------------------------------


def _find_existing(
    db: Session,
    *,
    anime_id: int | None,
    titles: Mapping[str, str],
    external_ids: Mapping[str, str] | None,
) -> Anime | None:
    """Порядок поиска: явный id → внешний идентификатор → нормализованное название → алиас."""
    if anime_id is not None:
        return db.get(Anime, anime_id)

    for provider, external in (external_ids or {}).items():
        if not external or provider not in PROVIDERS:
            continue
        row = db.scalar(
            select(AnimeExternalId).where(
                AnimeExternalId.provider == provider,
                AnimeExternalId.external_id == str(external),
            )
        )
        if row is not None:
            return db.get(Anime, row.anime_id)

    norms = [normalize_title(v) for v in titles.values() if v]
    norms = [n for n in dict.fromkeys(norms) if n]
    if not norms:
        return None

    found = db.scalar(select(Anime).where(Anime.title_norm.in_(norms)))
    if found is not None:
        return found

    alias = db.scalar(select(AnimeAlias).where(AnimeAlias.alias_norm.in_(norms)))
    return db.get(Anime, alias.anime_id) if alias is not None else None


def _sync_aliases(db: Session, anime: Anime, extra: Sequence[str]) -> None:
    """Алиасы только добавляются: чужой источник не должен стирать написание, найденное другим."""
    known = set(
        db.scalars(select(AnimeAlias.alias_norm).where(AnimeAlias.anime_id == anime.id)).all()
    )
    candidates = [
        anime.title_ru,
        anime.title_romaji,
        anime.title_en,
        anime.title_native,
        *(anime.synonyms_json or []),
        *extra,
    ]
    for raw in candidates:
        norm = normalize_title(raw)
        if norm and norm not in known:
            known.add(norm)
            db.add(AnimeAlias(anime_id=anime.id, alias_norm=norm))


def _resolve_genre(db: Session, ref: str) -> Genre | None:
    """Жанр ищется по слагу, затем по русскому/английскому названию; неизвестный заводится."""
    ref = clean_title(ref)
    if not ref:
        return None
    slug = slugify(ref)
    genre = db.scalar(select(Genre).where(Genre.slug.in_({ref.lower(), slug})))
    if genre is not None:
        return genre
    lowered = ref.casefold()
    genre = db.scalar(
        select(Genre).where(
            or_(func.lower(Genre.name_ru) == lowered, func.lower(Genre.name_en) == lowered)
        )
    )
    if genre is not None:
        return genre
    genre = Genre(slug=slug or f"genre-{abs(hash(ref)) % 10**6}", name_ru=ref, name_en="")
    db.add(genre)
    db.flush()
    return genre


def _sync_genres(db: Session, anime: Anime, genres: Sequence[str]) -> None:
    """Порядок списка становится rank: он фиксирует, какой жанр попадёт в хлебную крошку."""
    resolved: list[Genre] = []
    for ref in genres:
        genre = _resolve_genre(db, ref)
        if genre is not None and genre.id not in {g.id for g in resolved}:
            resolved.append(genre)
    if not resolved:
        return

    existing = {
        row.genre_id: row
        for row in db.scalars(select(AnimeGenre).where(AnimeGenre.anime_id == anime.id)).all()
    }
    keep: set[int] = set()
    for rank, genre in enumerate(resolved):
        keep.add(genre.id)
        link = existing.get(genre.id)
        if link is None:
            db.add(
                AnimeGenre(
                    anime_id=anime.id,
                    genre_id=genre.id,
                    rank=rank,
                    is_primary=1 if rank == 0 else 0,
                )
            )
        else:
            link.rank = rank
            link.is_primary = 1 if rank == 0 else 0
    for genre_id, link in existing.items():
        if genre_id not in keep:
            db.delete(link)


def _sync_external_ids(
    db: Session,
    anime: Anime,
    external_ids: Mapping[str, str],
    external_urls: Mapping[str, str] | None,
) -> None:
    urls = external_urls or {}
    for provider, external in external_ids.items():
        if provider not in PROVIDERS or not external:
            continue
        external = str(external)
        taken = db.scalar(
            select(AnimeExternalId).where(
                AnimeExternalId.provider == provider,
                AnimeExternalId.external_id == external,
            )
        )
        if taken is not None and taken.anime_id != anime.id:
            # идентификатор уже занят другим тайтлом — не перевешиваем его молча
            continue
        row = taken or db.scalar(
            select(AnimeExternalId).where(
                AnimeExternalId.anime_id == anime.id, AnimeExternalId.provider == provider
            )
        )
        if row is None:
            db.add(
                AnimeExternalId(
                    anime_id=anime.id,
                    provider=provider,
                    external_id=external,
                    url=urls.get(provider, ""),
                )
            )
        else:
            row.external_id = external
            if urls.get(provider):
                row.url = urls[provider]


def set_airing(
    anime: Anime,
    *,
    next_episode_at: datetime | None,
    next_episode_no: int | None = None,
) -> None:
    """Проставляет дату следующей серии и выводит из неё день недели и время эфира.

    День недели считается в поясе самого тайтла, а не в UTC: японский эфир в 01:00
    среды — это 16:00 вторника по UTC, и подпись «ОНГОИНГ · ВТ» назвала бы зрителю
    не тот день. Пустая дата — не пропуск значения, а снятие: у завершившегося тайтла
    следующей серии нет, и подпись обязана исчезнуть вместе с ней.
    """
    anime.next_episode_at = next_episode_at
    anime.next_episode_no = next_episode_no if next_episode_at is not None else None

    if next_episode_at is None:
        anime.airing_day_of_week = None
        anime.airing_time_local = None
        return

    try:
        local = next_episode_at.astimezone(ZoneInfo(anime.airing_tz or "Asia/Tokyo"))
    except (ZoneInfoNotFoundError, ValueError):
        # мусор в поясе тайтла не должен ронять обновление расписания
        local = next_episode_at
    anime.airing_day_of_week = local.weekday()
    anime.airing_time_local = local.strftime("%H:%M")


def upsert_anime(
    db: Session,
    *,
    anime_id: int | None = None,
    title_ru: str = "",
    title_romaji: str = "",
    title_en: str = "",
    title_native: str = "",
    kind: str | None = None,
    status: str | None = None,
    season_year: int | None = None,
    season_code: str | None = None,
    aired_on: date | None = None,
    released_on: date | None = None,
    episodes_total: int | None = None,
    episodes_aired: int | None = None,
    duration_min: int | None = None,
    description: str = "",
    poster_url: str = "",
    backdrop_url: str = "",
    poster_source_slug: str = "",
    rating_score: float | None = None,
    rating_votes: int | None = None,
    age_rating: str = "",
    studios: Sequence[str] | None = None,
    genres: Sequence[str] | None = None,
    aliases: Sequence[str] | None = None,
    synonyms: Sequence[str] | None = None,
    external_ids: Mapping[str, str] | None = None,
    external_urls: Mapping[str, str] | None = None,
    next_episode_no: int | None = None,
    next_episode_at: datetime | None = None,
    created_by_user_id: int | None = None,
) -> Anime:
    """Создаёт или обновляет тайтл и возвращает его (без commit — коммитит вызывающий).

    Пустые строки и None игнорируются: источник, который знает только название, не должен
    затирать постер и описание, добытые другим источником. Счётчики здесь не трогаются —
    для них есть recount().
    """
    titles = {
        "title_ru": clean_title(title_ru),
        "title_romaji": clean_title(title_romaji),
        "title_en": clean_title(title_en),
        "title_native": clean_title(title_native),
    }

    anime = _find_existing(db, anime_id=anime_id, titles=titles, external_ids=external_ids)
    if anime is None:
        anime = Anime(created_by_user_id=created_by_user_id)
        db.add(anime)

    for field, value in titles.items():
        if value:
            setattr(anime, field, value)

    if kind in KINDS:
        anime.kind = kind
    if status in STATUSES:
        anime.status = status
    if season_year is not None:
        anime.season_year = season_year
    if season_code:
        anime.season_code = season_code
    if aired_on is not None:
        anime.aired_on = aired_on
    if released_on is not None:
        anime.released_on = released_on
    if episodes_total is not None:
        anime.episodes_total = max(0, episodes_total)
    if episodes_aired is not None:
        anime.episodes_aired = max(0, episodes_aired)
    if duration_min is not None:
        anime.duration_min = duration_min
    if description:
        anime.description = clean_description(description)
    if poster_url:
        anime.poster_url = poster_url
        if poster_source_slug:
            anime.poster_source_slug = poster_source_slug
    if backdrop_url:
        anime.backdrop_url = backdrop_url
    if rating_score is not None:
        anime.rating_score = rating_score
    if rating_votes is not None:
        anime.rating_votes = max(0, rating_votes)
    if age_rating:
        anime.age_rating = clean_title(age_rating)[:16]
    if next_episode_at is not None:
        set_airing(anime, next_episode_at=next_episode_at, next_episode_no=next_episode_no)
    if studios:
        anime.studios_json = [clean_title(s) for s in studios if clean_title(s)]
    if synonyms:
        merged = [*(anime.synonyms_json or []), *(clean_title(s) for s in synonyms)]
        anime.synonyms_json = [s for s in dict.fromkeys(merged) if s]

    display = anime.display_title
    anime.title_norm = normalize_title(display)
    if not anime.slug:
        anime.slug = unique_slug(db, display, anime_id=anime.id)
    anime.meta_synced_at = utcnow()
    db.flush()

    _sync_aliases(db, anime, [clean_title(a) for a in (aliases or [])])
    if genres:
        _sync_genres(db, anime, list(genres))
    if external_ids:
        _sync_external_ids(db, anime, external_ids, external_urls)

    db.flush()
    reindex_fts(db, anime.id)
    return anime


# --------------------------------------------------------------------------------------
# пересчёт денормализованных счётчиков
# --------------------------------------------------------------------------------------


def _best_quality(values: Sequence[str]) -> str:
    best = ""
    for value in values:
        if QUALITY_RANK.get(value, 0) > QUALITY_RANK.get(best, 0):
            best = value
    return best


def recount(db: Session, anime_id: int) -> Anime | None:
    """Пересчитывает счётчики тайтла по фактическим сериям, зеркалам и источникам.

    Вызывать после любого изменения серий/источников: каталог фильтрует и сортирует
    только по этим полям, отдельных JOIN-ов в горячем пути нет.
    """
    anime = db.get(Anime, anime_id)
    if anime is None:
        return None

    now = utcnow()
    episode_ids = select(Episode.id).where(Episode.anime_id == anime_id)

    anime.sources_count = (
        db.scalar(
            select(func.count()).select_from(AnimeSource).where(AnimeSource.anime_id == anime_id)
        )
        or 0
    )
    anime.episodes_count = (
        db.scalar(
            select(func.count())
            .select_from(Episode)
            .where(Episode.anime_id == anime_id, Episode.status == "published")
        )
        or 0
    )
    regular_total = (
        db.scalar(
            select(func.count())
            .select_from(Episode)
            .where(
                Episode.anime_id == anime_id,
                Episode.status == "published",
                Episode.category == "regular",
            )
        )
        or 0
    )
    anime.episodes_aired = (
        db.scalar(
            select(func.count())
            .select_from(Episode)
            .where(
                Episode.anime_id == anime_id,
                Episode.status == "published",
                Episode.category == "regular",
                or_(Episode.aired_at.is_(None), Episode.aired_at <= now),
            )
        )
        or 0
    )

    audio_labels = db.scalars(
        select(func.distinct(EpisodeSource.audio_label)).where(
            EpisodeSource.episode_id.in_(episode_ids),
            EpisodeSource.audio_kind != "none",
            EpisodeSource.audio_label != "",
        )
    ).all()
    anime.audio_tracks_count = len(audio_labels)

    # саб-трек считаем уникальным по паре язык+подпись: одна и та же дорожка повторяется на каждом зеркале
    sub_rows = db.execute(
        select(EpisodeSourceTrack.label, EpisodeSourceTrack.lang)
        .join(EpisodeSource, EpisodeSource.id == EpisodeSourceTrack.episode_source_id)
        .where(EpisodeSource.episode_id.in_(episode_ids), EpisodeSourceTrack.kind == "sub")
        .distinct()
    ).all()
    anime.sub_tracks_count = len({(label, lang) for label, lang in sub_rows})

    anime.max_quality = _best_quality(
        list(
            db.scalars(
                select(func.distinct(EpisodeSource.quality_max)).where(
                    EpisodeSource.episode_id.in_(episode_ids)
                )
            ).all()
        )
    )

    anime.has_ru_dub = (
        1
        if db.scalar(
            select(EpisodeSource.id)
            .where(
                EpisodeSource.episode_id.in_(episode_ids),
                EpisodeSource.audio_kind.in_(("dub", "voiceover")),
                EpisodeSource.audio_lang == "ru",
            )
            .limit(1)
        )
        else 0
    )
    anime.has_ru_sub = (
        1
        if db.scalar(
            select(EpisodeSourceTrack.id)
            .join(EpisodeSource, EpisodeSource.id == EpisodeSourceTrack.episode_source_id)
            .where(
                EpisodeSource.episode_id.in_(episode_ids),
                EpisodeSourceTrack.kind == "sub",
                EpisodeSourceTrack.lang == "ru",
            )
            .limit(1)
        )
        else 0
    )
    # «Оригинал + сабы» — это японская дорожка и хоть какие-то субтитры к ней
    has_any_sub = bool(
        db.scalar(
            select(EpisodeSourceTrack.id)
            .join(EpisodeSource, EpisodeSource.id == EpisodeSourceTrack.episode_source_id)
            .where(EpisodeSource.episode_id.in_(episode_ids), EpisodeSourceTrack.kind == "sub")
            .limit(1)
        )
    )
    has_original_audio = bool(
        db.scalar(
            select(EpisodeSource.id)
            .where(
                EpisodeSource.episode_id.in_(episode_ids),
                or_(
                    EpisodeSource.audio_kind == "original",
                    EpisodeSource.audio_lang.in_(("ja", "jp")),
                ),
            )
            .limit(1)
        )
    )
    anime.has_orig_sub = 1 if has_any_sub and has_original_audio else 0

    anime.is_complete = (
        1 if anime.episodes_total > 0 and regular_total >= anime.episodes_total else 0
    )

    db.flush()
    return anime


# --------------------------------------------------------------------------------------
# чтение карточки тайтла
# --------------------------------------------------------------------------------------


def badges(anime: Anime) -> list[dict[str, str]]:
    """Плашки карточки: число источников, полнота коллекции, дорожки и качество."""
    items: list[dict[str, str]] = [
        {
            "code": "sources",
            "label": (
                f"{anime.sources_count} "
                f"{plural(anime.sources_count, 'источник', 'источника', 'источников')}"
            ),
            "tone": "accent",
        }
    ]
    if anime.is_complete:
        items.append({"code": "complete", "label": "Полная коллекция", "tone": "ok"})
    if anime.status == "ongoing":
        items.append({"code": "ongoing", "label": STATUS_LABELS["ongoing"], "tone": "info"})
    if anime.has_ru_dub:
        items.append({"code": "ru_dub", "label": "Озвучка RU", "tone": "neutral"})
    elif anime.has_ru_sub:
        items.append({"code": "ru_sub", "label": "Субтитры RU", "tone": "neutral"})
    if anime.max_quality:
        items.append({"code": "quality", "label": anime.max_quality, "tone": "neutral"})
    return items


def card(anime: Anime) -> dict[str, Any]:
    """Карточка тайтла в сетке каталога, в подсказках поиска и в блоке «Похожие»."""
    return {
        "id": anime.id,
        "slug": anime.slug,
        "title": anime.display_title,
        "title_secondary": _secondary_title(anime),
        "poster_url": anime.poster_url,
        "year": anime.season_year or (anime.aired_on.year if anime.aired_on else None),
        "kind": anime.kind,
        "kind_label": kind_label(anime.kind),
        "episodes_total": anime.episodes_total or anime.episodes_count,
        "sources_count": anime.sources_count,
        "rating_score": anime.rating_score,
        "is_complete": bool(anime.is_complete),
        "badges": badges(anime),
    }


def resolve(db: Session, ref: str) -> Anime | None:
    """Тайтл по числовому id или по слагу — адрес карточки принимает и то, и другое."""
    ref = (ref or "").strip()
    if not ref:
        return None
    if ref.isdigit():
        return db.get(Anime, int(ref))
    return db.scalar(select(Anime).where(Anime.slug == ref))


def genres_of(db: Session, anime_id: int) -> list[dict[str, Any]]:
    """Жанры в порядке anime_genres.rank — от него зависит хлебная крошка карточки."""
    rows = db.execute(
        select(Genre.slug, Genre.name_ru, AnimeGenre.rank, AnimeGenre.is_primary)
        .join(AnimeGenre, AnimeGenre.genre_id == Genre.id)
        .where(AnimeGenre.anime_id == anime_id)
        .order_by(AnimeGenre.rank, Genre.name_ru)
    ).all()
    return [
        {"slug": slug, "name": name, "rank": rank, "is_primary": bool(is_primary)}
        for slug, name, rank, is_primary in rows
    ]


def _episode_minutes(db: Session, anime: Anime) -> int:
    if anime.duration_min:
        return anime.duration_min
    avg = db.scalar(
        select(func.avg(EpisodeSource.duration_sec)).where(
            EpisodeSource.episode_id.in_(select(Episode.id).where(Episode.anime_id == anime.id))
        )
    )
    if not avg:
        avg = db.scalar(
            select(func.avg(Episode.duration_sec)).where(Episode.anime_id == anime.id)
        )
    return int(avg // 60) if avg else DEFAULT_EPISODE_MIN


def _list_row(db: Session, anime_id: int, user: User | None) -> UserAnimeList | None:
    if user is None:
        return None
    return db.scalar(
        select(UserAnimeList).where(
            UserAnimeList.user_id == user.id, UserAnimeList.anime_id == anime_id
        )
    )


def _watched_count(db: Session, anime_id: int, user: User | None) -> int:
    if user is None:
        return 0
    by_progress = (
        db.scalar(
            select(func.count())
            .select_from(WatchProgress)
            .where(
                WatchProgress.user_id == user.id,
                WatchProgress.anime_id == anime_id,
                WatchProgress.is_watched == 1,
            )
        )
        or 0
    )
    row = _list_row(db, anime_id, user)
    # берём максимум: список мог быть заполнен переносом извне, без отметок прогресса
    return max(by_progress, row.episodes_watched if row else 0)


def source_counts(db: Session, anime_id: int) -> dict[str, int]:
    rows = db.execute(
        select(AnimeSource.status, func.count())
        .where(AnimeSource.anime_id == anime_id)
        .group_by(AnimeSource.status)
    ).all()
    by_status = {status: count for status, count in rows}
    return {
        "total": sum(by_status.values()),
        "active": sum(by_status.get(s, 0) for s in ACTIVE_SOURCE_STATUSES),
        "syncing": by_status.get("syncing", 0),
        "stale": by_status.get("stale", 0),
        "error": by_status.get("error", 0),
        "disabled": by_status.get("disabled", 0),
    }


def metrics(db: Session, anime: Anime, user: User | None) -> dict[str, Any]:
    """Четыре плитки карточки: собрано серий, источники, дорожки, прогресс просмотра."""
    collected = (
        db.scalar(
            select(func.count())
            .select_from(Episode)
            .where(Episode.anime_id == anime.id, Episode.status == "published")
        )
        or 0
    )
    announced = max(anime.episodes_total, anime.episodes_aired, collected)
    sources = source_counts(db, anime.id)
    watched = _watched_count(db, anime.id, user)
    progress = int(round(watched * 100 / collected)) if collected else 0
    remaining = max(0, collected - watched) * _episode_minutes(db, anime)

    return {
        "episodes_collected": collected,
        "episodes_announced": announced,
        "sources_total": sources["total"],
        "sources_active": sources["active"],
        "sources_error": sources["error"],
        "audio_tracks": anime.audio_tracks_count,
        "sub_tracks": anime.sub_tracks_count,
        "progress_pct": min(100, progress),
        "episodes_watched": watched,
        "remaining_minutes": remaining,
    }


def _continue_point(db: Session, anime: Anime, user: User) -> dict[str, Any] | None:
    """Место, с которого предлагается продолжить: последняя незавершённая серия, иначе следующая."""
    last = db.scalar(
        select(WatchProgress)
        .where(WatchProgress.user_id == user.id, WatchProgress.anime_id == anime.id)
        .order_by(WatchProgress.updated_at.desc(), WatchProgress.id.desc())
        .limit(1)
    )
    if last is None:
        return None

    episode = db.get(Episode, last.episode_id)
    position = last.position_sec
    if episode is not None and (last.is_watched or last.percent >= WATCHED_THRESHOLD_PCT):
        following = db.scalar(
            select(Episode)
            .where(
                Episode.anime_id == anime.id,
                Episode.status == "published",
                Episode.category == episode.category,
                _order_tuple_after(episode),
            )
            .order_by(Episode.season_no, Episode.number, Episode.sub_number)
            .limit(1)
        )
        if following is not None:
            episode, position = following, 0
    if episode is None:
        return None

    site = db.get(SourceSite, last.last_site_id) if last.last_site_id else None
    return {
        "episode_id": episode.id,
        "number": episode.number,
        "sub_number": episode.sub_number,
        "season_no": episode.season_no,
        "position_sec": position,
        "site": site.slug if site else "",
        "site_name": site.name if site else "",
        "audio_label": last.audio_label,
        "percent": round(last.percent, 1) if episode.id == last.episode_id else 0.0,
    }


def _order_tuple_after(episode: Episode):  # noqa: ANN202
    """Условие «идёт строго позже» в порядке (сезон, номер, подномер)."""
    return (
        (Episode.season_no > episode.season_no)
        | (
            (Episode.season_no == episode.season_no)
            & (Episode.number > episode.number)
        )
        | (
            (Episode.season_no == episode.season_no)
            & (Episode.number == episode.number)
            & (Episode.sub_number > episode.sub_number)
        )
    )


def user_block(db: Session, anime: Anime, user: User | None) -> dict[str, Any] | None:
    """Блок «мой список + продолжить». Для гостя его нет вовсе — не пустой объект, а null."""
    if user is None:
        return None
    row = _list_row(db, anime.id, user)
    return {
        "list_status": row.status if row else None,
        "score": row.score if row else None,
        "is_favorite": bool(row.is_favorite) if row else False,
        "episodes_watched": _watched_count(db, anime.id, user),
        "continue": _continue_point(db, anime, user),
    }


def airing_label(anime: Anime) -> str:
    """«ОНГОИНГ · СР» — статус и день выхода одной строкой."""
    label = status_label(anime.status).upper()
    if anime.status == "ongoing" and anime.airing_day_of_week is not None:
        index = anime.airing_day_of_week % 7
        return f"{label} · {WEEKDAY_SHORT[index]}"
    return label


def detail(db: Session, anime: Anime, user: User | None) -> dict[str, Any]:
    """Полная карточка тайтла."""
    genres = genres_of(db, anime.id)
    primary = next((g for g in genres if g["is_primary"]), genres[0] if genres else None)
    year = anime.season_year or (anime.aired_on.year if anime.aired_on else None)

    return {
        "id": anime.id,
        "slug": anime.slug,
        "title": anime.display_title,
        "title_ru": anime.title_ru,
        "title_romaji": anime.title_romaji,
        "title_en": anime.title_en,
        "title_native": anime.title_native,
        "title_secondary": _secondary_title(anime),
        "synonyms": anime.synonyms_json or [],
        "description": anime.description,
        "poster_url": anime.poster_url,
        "backdrop_url": anime.backdrop_url,
        "poster_source_slug": anime.poster_source_slug,
        "poster_source_label": (
            f"постер из {_site_name(db, anime.poster_source_slug)}"
            if anime.poster_source_slug
            else ""
        ),
        "kind": anime.kind,
        "kind_label": kind_label(anime.kind),
        "status": anime.status,
        "status_label": status_label(anime.status),
        "airing_label": airing_label(anime),
        "year": year,
        "season_year": anime.season_year,
        "season_code": anime.season_code,
        "aired_on": anime.aired_on,
        "released_on": anime.released_on,
        "episodes_total": anime.episodes_total,
        "episodes_aired": anime.episodes_aired,
        "duration_min": anime.duration_min,
        "rating_score": anime.rating_score,
        "rating_votes": anime.rating_votes,
        "age_rating": anime.age_rating,
        "studios": anime.studios_json or [],
        "genres": genres,
        "primary_genre": primary,
        "sources_count": anime.sources_count,
        "episodes_count": anime.episodes_count,
        "audio_tracks_count": anime.audio_tracks_count,
        "sub_tracks_count": anime.sub_tracks_count,
        "max_quality": anime.max_quality,
        "has_ru_dub": bool(anime.has_ru_dub),
        "has_ru_sub": bool(anime.has_ru_sub),
        "has_orig_sub": bool(anime.has_orig_sub),
        "is_complete": bool(anime.is_complete),
        "popularity": anime.popularity,
        "favorites": anime.favorites,
        "next_episode_no": anime.next_episode_no,
        "next_episode_at": anime.next_episode_at,
        "updated_at": anime.updated_at,
        "meta_synced_at": anime.meta_synced_at,
        "metrics": metrics(db, anime, user),
        "user": user_block(db, anime, user),
    }


def _secondary_title(anime: Anime) -> str:
    """Вторая строка заголовка: «Sousou no Frieren · 葬送のフリーレン»."""
    primary = anime.display_title
    parts = [
        t
        for t in (anime.title_romaji, anime.title_en, anime.title_native)
        if t and t != primary
    ]
    return " · ".join(dict.fromkeys(parts))


def _site_name(db: Session, slug: str) -> str:
    site = db.scalar(select(SourceSite).where(SourceSite.slug == slug))
    return site.name if site else slug


# --------------------------------------------------------------------------------------
# сезоны, серии, источники
# --------------------------------------------------------------------------------------


def seasons(db: Session, anime: Anime) -> dict[str, Any]:
    """Вкладки блока «Серии»: сезоны обычных серий плюс отдельная вкладка «Фильмы»."""
    rows = db.execute(
        select(Episode.season_no, func.count())
        .where(
            Episode.anime_id == anime.id,
            Episode.status == "published",
            Episode.category == "regular",
        )
        .group_by(Episode.season_no)
        .order_by(Episode.season_no)
    ).all()
    items = [
        {
            "season_no": season_no,
            "label": f"Сезон {season_no}",
            "episodes_count": count,
            "category": "regular",
        }
        for season_no, count in rows
    ]

    extra: list[dict[str, Any]] = []
    for category in ("movie", "special", "ova"):
        count = (
            db.scalar(
                select(func.count())
                .select_from(Episode)
                .where(
                    Episode.anime_id == anime.id,
                    Episode.status == "published",
                    Episode.category == category,
                )
            )
            or 0
        )
        if count:
            extra.append(
                {
                    "season_no": None,
                    "label": EPISODE_CATEGORY_LABELS[category],
                    "episodes_count": count,
                    "category": category,
                }
            )

    tabs = [
        {"code": f"season:{i['season_no']}", "label": i["label"], "episodes_count": i["episodes_count"]}
        for i in items
    ] + [
        {"code": i["category"], "label": i["label"], "episodes_count": i["episodes_count"]}
        for i in extra
    ]
    total = sum(i["episodes_count"] for i in items) + sum(i["episodes_count"] for i in extra)
    return {
        "items": items,
        "extra": extra,
        "tabs": tabs,
        "total": total,
        "subtitle": (
            f"{total} {plural(total, 'серия', 'серии', 'серий')}, "
            f"собранных из {anime.sources_count} "
            f"{plural(anime.sources_count, 'источника', 'источников', 'источников')} — "
            "дубли объединены автоматически"
        ),
    }


EPISODE_SORTS = ("number", "-number", "aired", "-aired")
MIRRORS_PREVIEW = 2


def _mirrors_for(db: Session, episode_ids: Sequence[int]) -> dict[int, list[dict[str, Any]]]:
    if not episode_ids:
        return {}
    rows = db.execute(
        select(EpisodeSource, SourceSite)
        .join(SourceSite, SourceSite.id == EpisodeSource.site_id)
        .where(EpisodeSource.episode_id.in_(episode_ids))
        .order_by(EpisodeSource.episode_id, EpisodeSource.priority, EpisodeSource.id)
    ).all()
    grouped: dict[int, list[dict[str, Any]]] = {}
    for mirror, site in rows:
        grouped.setdefault(mirror.episode_id, []).append(
            {
                "id": mirror.id,
                "site_slug": site.slug,
                "site_name": site.name,
                "logo_letter": site.logo_letter or site.name[:1].upper(),
                "accent_color": site.accent_color,
                "audio_label": mirror.audio_label,
                "audio_kind": mirror.audio_kind,
                "quality_max": mirror.quality_max,
                "health": mirror.health,
                "is_playable": bool(mirror.is_playable),
            }
        )
    return grouped


def _episode_action(progress: WatchProgress | None) -> tuple[str, int]:
    if progress is None:
        return "watch", 0
    percent = int(round(min(100.0, max(0.0, progress.percent))))
    if progress.is_watched or progress.percent >= WATCHED_THRESHOLD_PCT:
        return "rewatch", 100
    if progress.position_sec > 0 or progress.percent > 0:
        return "continue", percent
    return "watch", percent


def _episode_title(episode: Episode) -> str:
    return episode.title_ru or episode.title_romaji or episode.title_en


def episodes_page(
    db: Session,
    anime: Anime,
    *,
    season: int | None = None,
    category: str = "regular",
    sort: str = "number",
    page: int = 1,
    per_page: int = 12,
    user: User | None = None,
) -> dict[str, Any]:
    """Страница таблицы серий с зеркалами и действием кнопки для конкретного пользователя."""
    conditions = [Episode.anime_id == anime.id, Episode.status == "published"]
    if category:
        conditions.append(Episode.category == category)
    if season is not None:
        conditions.append(Episode.season_no == season)

    total = db.scalar(select(func.count()).select_from(Episode).where(*conditions)) or 0

    if sort == "-number":
        order = (Episode.season_no.desc(), Episode.number.desc(), Episode.sub_number.desc())
    elif sort == "aired":
        order = (Episode.aired_at.asc().nulls_last(), Episode.number.asc())
    elif sort == "-aired":
        order = (Episode.aired_at.desc().nulls_last(), Episode.number.desc())
    else:
        order = (Episode.season_no.asc(), Episode.number.asc(), Episode.sub_number.asc())

    rows = list(
        db.scalars(
            select(Episode)
            .where(*conditions)
            .order_by(*order)
            .offset((page - 1) * per_page)
            .limit(per_page)
        ).all()
    )
    ids = [e.id for e in rows]
    mirrors = _mirrors_for(db, ids)

    progress: dict[int, WatchProgress] = {}
    if user is not None and ids:
        progress = {
            p.episode_id: p
            for p in db.scalars(
                select(WatchProgress).where(
                    WatchProgress.user_id == user.id, WatchProgress.episode_id.in_(ids)
                )
            ).all()
        }

    items = []
    for episode in rows:
        chips = mirrors.get(episode.id, [])
        action, percent = _episode_action(progress.get(episode.id))
        items.append(
            {
                "id": episode.id,
                "season_no": episode.season_no,
                "number": episode.number,
                "sub_number": episode.sub_number,
                "display_number": episode.display_number,
                "category": episode.category,
                "title": _episode_title(episode),
                "duration_sec": episode.duration_sec,
                "aired_at": episode.aired_at,
                "mirrors": chips[:MIRRORS_PREVIEW],
                "mirrors_more": max(0, len(chips) - MIRRORS_PREVIEW),
                "mirrors_total": len(chips),
                "action": action,
                "progress_pct": percent,
            }
        )

    pages = (total + per_page - 1) // per_page if total else 0
    return {
        "items": items,
        "page": page,
        "per_page": per_page,
        "total": total,
        "pages": pages,
        "season": season,
        "category": category,
        "sort": sort,
    }


def episode_lookup(
    db: Session,
    anime: Anime,
    *,
    season: int = 1,
    number: int,
    sub_number: int = 0,
    category: str = "regular",
) -> dict[str, Any] | None:
    """Резолвер адреса плеера /watch/:animeId/s:season/e:number в конкретную серию.

    prev/next считаются внутри той же категории: переход из серий в фильмы по стрелке
    «дальше» был бы сюрпризом.
    """
    episode = db.scalar(
        select(Episode).where(
            Episode.anime_id == anime.id,
            Episode.season_no == season,
            Episode.category == category,
            Episode.number == number,
            Episode.sub_number == sub_number,
        )
    )
    if episode is None:
        return None

    base = [
        Episode.anime_id == anime.id,
        Episode.status == "published",
        Episode.category == category,
    ]
    next_id = db.scalar(
        select(Episode.id)
        .where(*base, _order_tuple_after(episode))
        .order_by(Episode.season_no.asc(), Episode.number.asc(), Episode.sub_number.asc())
        .limit(1)
    )
    prev_id = db.scalar(
        select(Episode.id)
        .where(*base, ~_order_tuple_after(episode), Episode.id != episode.id)
        .order_by(Episode.season_no.desc(), Episode.number.desc(), Episode.sub_number.desc())
        .limit(1)
    )

    mirrors = _mirrors_for(db, [episode.id]).get(episode.id, [])
    return {
        "anime_id": anime.id,
        "anime_slug": anime.slug,
        "episode": {
            "id": episode.id,
            "season_no": episode.season_no,
            "number": episode.number,
            "sub_number": episode.sub_number,
            "display_number": episode.display_number,
            "category": episode.category,
            "title": _episode_title(episode),
            "duration_sec": episode.duration_sec,
            "aired_at": episode.aired_at,
            "mirrors_total": len(mirrors),
        },
        "prev_id": prev_id,
        "next_id": next_id,
    }


def _episodes_note(source: AnimeSource) -> str:
    if source.role == "metadata":
        return SOURCE_ROLE_LABELS["metadata"]
    if source.episodes_expected <= 0:
        return ""
    missing = source.episodes_expected - source.episodes_found
    if missing <= 0:
        return "все серии"
    return f"нет {missing} серий"


def _tracks_note(source: AnimeSource) -> str:
    parts = []
    if source.audio_tracks_count:
        n = source.audio_tracks_count
        parts.append(f"{n} {plural(n, 'озвучка', 'озвучки', 'озвучек')} RU")
    if source.sub_tracks_count:
        n = source.sub_tracks_count
        parts.append(f"{n} {plural(n, 'саб-трек', 'саб-трека', 'саб-треков')}")
    return " · ".join(parts)


def sources_rows(db: Session, anime: Anime) -> dict[str, Any]:
    """Таблица «Подключённые источники» — с готовыми русскими подписями статусов."""
    rows = db.execute(
        select(AnimeSource, SourceSite)
        .join(SourceSite, SourceSite.id == AnimeSource.site_id)
        .where(AnimeSource.anime_id == anime.id)
        # свежесинхронизированные сверху: так таблица читается как лента обновлений
        .order_by(AnimeSource.last_synced_at.desc().nulls_last(), SourceSite.name)
    ).all()

    now = utcnow()
    items = [
        {
            "id": source.id,
            "site": {
                "slug": site.slug,
                "name": site.name,
                "domain": site.domain,
                "logo_letter": site.logo_letter or site.name[:1].upper(),
                "accent_color": site.accent_color,
                "support_level": site.support_level,
            },
            "url": source.url,
            "role": source.role,
            "role_label": SOURCE_ROLE_LABELS.get(source.role, source.role),
            "episodes_found": source.episodes_found,
            "episodes_expected": source.episodes_expected,
            "episodes_label": f"{source.episodes_found} / {source.episodes_expected}",
            "episodes_note": _episodes_note(source),
            "missing_numbers": source.missing_numbers_json or [],
            "tracks_summary": source.tracks_summary,
            "tracks_note": _tracks_note(source),
            "audio_tracks_count": source.audio_tracks_count,
            "sub_tracks_count": source.sub_tracks_count,
            "last_synced_at": source.last_synced_at,
            "last_synced_label": humanize_ago(source.last_synced_at, now=now),
            "next_sync_at": source.next_sync_at,
            "status": source.status,
            "status_label": SOURCE_STATUS_LABELS.get(source.status, source.status),
            "status_tone": SOURCE_STATUS_TONES.get(source.status, "muted"),
            "error_code": source.error_code,
            "error_message": source.error_message,
        }
        for source, site in rows
    ]

    counts = source_counts(db, anime.id)
    parts = []
    if counts["active"]:
        parts.append(
            f"{counts['active']} {plural(counts['active'], 'активный', 'активных', 'активных')}"
        )
    if counts["error"]:
        parts.append(f"{counts['error']} с ошибкой")
    counts["label"] = " · ".join(parts)
    return {"items": items, "summary": counts, "checked_at": now}


def sources_status(db: Session, anime: Anime) -> dict[str, Any]:
    """Лёгкий ответ для опроса: только то, что меняется при синхронизации."""
    rows = db.scalars(
        select(AnimeSource).where(AnimeSource.anime_id == anime.id).order_by(AnimeSource.id)
    ).all()
    now = utcnow()
    return {
        "items": [
            {
                "id": s.id,
                "status": s.status,
                "status_label": SOURCE_STATUS_LABELS.get(s.status, s.status),
                "status_tone": SOURCE_STATUS_TONES.get(s.status, "muted"),
                "episodes_found": s.episodes_found,
                "episodes_expected": s.episodes_expected,
                "last_synced_at": s.last_synced_at,
                "last_synced_label": humanize_ago(s.last_synced_at, now=now),
                "error_message": s.error_message,
            }
            for s in rows
        ],
        "summary": source_counts(db, anime.id),
        "checked_at": now,
    }
