"""Фасеты каталога и справочники панели фильтров.

Счётчики в макете глобальные, а не контекстные: «5 и больше — 1 284» не меняется от того,
какие чипы уже выбраны. Поэтому они считаются пачкой в фоне (задача facets_rebuild) и
лежат в facet_counts, а запрос каталога их не пересчитывает.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import delete, func, or_, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.db.types import utcnow
from app.models import Anime, AnimeGenre, AnimeSource, FacetCount, Genre, SourceSite
from app.models.anime import STATUSES
from app.services.anime_service import QUALITY_RANK, STATUS_LABELS
from app.services.catalog_service import (
    AUDIO_LABELS,
    KIND_FACET_LABELS,
    KIND_GROUPS,
    PER_PAGE_OPTIONS,
    SORT_LABELS,
    SOURCE_BUCKETS,
)

DIMENSIONS = ("genre", "kind", "sources_bucket", "audio", "quality", "year")

# в фильтрах предлагаем только те качества, которые реально встречаются в макете
QUALITY_CODES = ("2160p", "1080p", "720p", "480p")

AUDIO_CONDITIONS = {
    "ru_dub": Anime.has_ru_dub == 1,
    "ru_sub": Anime.has_ru_sub == 1,
    "orig_sub": Anime.has_orig_sub == 1,
}


def _count(db: Session, *conditions: Any) -> int:
    return db.scalar(select(func.count()).select_from(Anime).where(*conditions)) or 0


def rebuild_facets(db: Session) -> int:
    """Пересобирает facet_counts целиком и обновляет genres.anime_count. Возвращает число строк."""
    rows: list[FacetCount] = []
    now = utcnow()

    def add(dimension: str, code: str, label: str, count: int) -> None:
        rows.append(
            FacetCount(dimension=dimension, code=code, label=label, count=count, rebuilt_at=now)
        )

    # --- жанры ---
    genre_rows = db.execute(
        select(Genre.id, Genre.slug, Genre.name_ru, func.count(AnimeGenre.anime_id))
        .outerjoin(AnimeGenre, AnimeGenre.genre_id == Genre.id)
        .group_by(Genre.id)
        .order_by(func.count(AnimeGenre.anime_id).desc(), Genre.name_ru)
    ).all()
    for genre_id, slug, name, count in genre_rows:
        add("genre", slug, name, count)
        # anime_count в справочнике жанров держим в актуальном состоянии здесь же
        genre = db.get(Genre, genre_id)
        if genre is not None and genre.anime_count != count:
            genre.anime_count = count

    # --- тип ---
    by_kind = {
        kind: count
        for kind, count in db.execute(
            select(Anime.kind, func.count()).group_by(Anime.kind)
        ).all()
    }
    for code, label in KIND_FACET_LABELS.items():
        members = KIND_GROUPS.get(code, (code,))
        add("kind", code, label, sum(by_kind.get(k, 0) for k in members))

    # --- количество источников ---
    for code, label, low, high in SOURCE_BUCKETS:
        conditions = [Anime.sources_count >= low]
        if high is not None:
            conditions.append(Anime.sources_count <= high)
        add("sources_bucket", code, label, _count(db, *conditions))

    # --- озвучка и субтитры ---
    for code, label in AUDIO_LABELS.items():
        add("audio", code, label, _count(db, AUDIO_CONDITIONS[code]))

    # --- качество: «доступно в 720p» включает и 1080p ---
    for code in QUALITY_CODES:
        threshold = QUALITY_RANK[code]
        allowed = [c for c, rank in QUALITY_RANK.items() if rank >= threshold]
        add("quality", code, code, _count(db, Anime.max_quality.in_(allowed)))

    # --- год ---
    year_rows = db.execute(
        select(Anime.season_year, func.count())
        .where(Anime.season_year.is_not(None))
        .group_by(Anime.season_year)
        .order_by(Anime.season_year.desc())
    ).all()
    for year, count in year_rows:
        add("year", str(year), str(year), count)

    db.execute(delete(FacetCount))
    db.flush()
    db.add_all(rows)
    db.flush()
    return len(rows)


def load_facets(db: Session) -> dict[str, Any]:
    """Читает готовые счётчики. Пустая таблица — повод собрать их прямо сейчас."""
    rows = db.scalars(select(FacetCount)).all()
    data = [(r.dimension, r.code, r.label, r.count, r.rebuilt_at) for r in rows]
    if not data:
        # первый запрос после импорта прогревает кеш сам, чтобы каталог не ждал воркера
        rebuild_facets(db)
        data = [
            (r.dimension, r.code, r.label, r.count, r.rebuilt_at)
            for r in db.scalars(select(FacetCount)).all()
        ]
        try:
            db.commit()
        except OperationalError:
            # база занята записью — отдадим посчитанное, пересборку доделает задача
            db.rollback()

    facets: dict[str, list[dict[str, Any]]] = {d: [] for d in DIMENSIONS}
    rebuilt_at: datetime | None = None
    for dimension, code, label, count, stamp in data:
        facets.setdefault(dimension, []).append({"code": code, "label": label, "count": count})
        if rebuilt_at is None or stamp > rebuilt_at:
            rebuilt_at = stamp

    for dimension, items in facets.items():
        if dimension == "year":
            items.sort(key=lambda i: i["code"], reverse=True)
        elif dimension in ("kind", "sources_bucket", "audio", "quality"):
            # порядок этих измерений задан макетом, он уже соблюдён при сборке
            continue
        else:
            items.sort(key=lambda i: (-i["count"], i["label"]))

    return {
        "facets": facets,
        "rebuilt_at": rebuilt_at,
        "total_titles": db.scalar(select(func.count()).select_from(Anime)) or 0,
    }


def filters_reference(db: Session) -> dict[str, Any]:
    """Справочники панели фильтров: жанры, годы, статусы, сайты, сортировки."""
    genres = [
        {"code": slug, "label": name, "count": count}
        for slug, name, count in db.execute(
            select(Genre.slug, Genre.name_ru, func.count(AnimeGenre.anime_id))
            .outerjoin(AnimeGenre, AnimeGenre.genre_id == Genre.id)
            .group_by(Genre.id)
            .order_by(Genre.name_ru)
        ).all()
    ]

    year_min, year_max = db.execute(
        select(func.min(Anime.season_year), func.max(Anime.season_year))
    ).one()

    statuses = [
        {"code": code, "label": STATUS_LABELS.get(code, code), "count": _count(db, Anime.status == code)}
        for code in STATUSES
    ]

    titles_per_site = {
        site_id: count
        for site_id, count in db.execute(
            select(AnimeSource.site_id, func.count(func.distinct(AnimeSource.anime_id))).group_by(
                AnimeSource.site_id
            )
        ).all()
    }
    sites = [
        {
            "slug": site.slug,
            "name": site.name,
            "domain": site.domain,
            "logo_letter": site.logo_letter or site.name[:1].upper(),
            "accent_color": site.accent_color,
            "support_level": site.support_level,
            "is_enabled": bool(site.is_enabled),
            "titles_count": titles_per_site.get(site.id, 0),
        }
        for site in db.scalars(
            select(SourceSite)
            .where(or_(SourceSite.is_enabled == 1, SourceSite.id.in_(titles_per_site.keys())))
            .order_by(SourceSite.name)
        ).all()
    ]

    return {
        "genres": genres,
        "years": {"min": year_min, "max": year_max},
        "statuses": statuses,
        "kinds": [{"code": code, "label": label} for code, label in KIND_FACET_LABELS.items()],
        "sites": sites,
        "sorts": [{"code": code, "label": label} for code, label in SORT_LABELS.items()],
        "audio": [{"code": code, "label": label} for code, label in AUDIO_LABELS.items()],
        "qualities": [{"code": code, "label": code} for code in QUALITY_CODES],
        "sources_buckets": [
            {"code": code, "label": label, "min_sources": low, "max_sources": high}
            for code, label, low, high in SOURCE_BUCKETS
        ],
        "per_page_options": list(PER_PAGE_OPTIONS),
        "orders": [
            {"code": "desc", "label": "По убыванию"},
            {"code": "asc", "label": "По возрастанию"},
        ],
    }
