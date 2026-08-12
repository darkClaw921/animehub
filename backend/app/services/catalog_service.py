"""Каталог: фильтры, сортировки, пагинация и подсказка «Ослабить фильтры».

Всё, что нужно сетке каталога, лежит в денормализованных полях anime (их держит в
актуальном состоянии anime_service.recount), поэтому обычный запрос каталога не
джойнит ни серии, ни зеркала. Джойны появляются только у фильтров по жанру и сайту.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.models import Anime, AnimeGenre, AnimeSource, Genre, SourceSite
from app.models.anime import KINDS, STATUSES
from app.services import search_service
from app.services.anime_service import (
    KIND_LABELS,
    QUALITY_RANK,
    STATUS_LABELS,
    card,
    plural,
    resolve,
)

MAX_PAGE = 200
PER_PAGE_OPTIONS = (12, 24, 48)
DEFAULT_PER_PAGE = 12
SIMILAR_LIMIT = 6
# ниже этого числа находок каталог предлагает ослабить фильтр
HINT_THRESHOLD = 20

# в дизайне OVA и ONA живут одной строкой фильтра, а в базе это разные kind
KIND_GROUPS: dict[str, tuple[str, ...]] = {"ova_ona": ("ova", "ona")}
KIND_FACET_LABELS: dict[str, str] = {
    "tv": "TV-сериал",
    "movie": "Фильм",
    "ova_ona": "OVA / ONA",
    "special": "Спешл",
    "music": "Клип",
}

AUDIO_LABELS: dict[str, str] = {
    "ru_dub": "Русская озвучка",
    "ru_sub": "Русские субтитры",
    "orig_sub": "Оригинал + сабы",
}
AUDIO_COLUMNS = {
    "ru_dub": Anime.has_ru_dub,
    "ru_sub": Anime.has_ru_sub,
    "orig_sub": Anime.has_orig_sub,
}

SOURCE_BUCKETS: tuple[tuple[str, str, int, int | None], ...] = (
    ("5plus", "5 и больше", 5, None),
    ("3_4", "3 — 4", 3, 4),
    ("1_2", "1 — 2", 1, 2),
)

SORT_LABELS: dict[str, str] = {
    "sources": "По числу источников",
    "score": "По оценке",
    "updated": "По обновлению",
    "year": "По году",
    "title": "По названию",
    "popularity": "По популярности",
}
SORT_COLUMNS = {
    "sources": Anime.sources_count,
    "score": Anime.rating_score,
    "updated": Anime.updated_at,
    "year": Anime.season_year,
    "title": Anime.title_norm,
    "popularity": Anime.popularity,
}
DEFAULT_SORT = "sources"

DIMENSION_LABELS: dict[str, str] = {
    "q": "Поиск",
    "genre": "Жанр",
    "year": "Год",
    "status": "Статус",
    "kind": "Тип",
    "site": "Источник",
    "min_sources": "Количество источников",
    "audio": "Озвучка",
    "quality": "Качество",
    "score": "Рейтинг",
    "complete": "Полные коллекции",
}
# подпись в дательном падеже — из неё собирается «Снимите фильтр по озвучке…»
DIMENSION_DATIVE: dict[str, str] = {
    "q": "поисковому запросу",
    "genre": "жанру",
    "year": "году",
    "status": "статусу",
    "kind": "типу",
    "site": "источникам",
    "min_sources": "числу источников",
    "audio": "озвучке",
    "quality": "качеству",
    "score": "рейтингу",
    "complete": "полноте коллекции",
}


@dataclass(slots=True)
class CatalogFilters:
    """Разобранные параметры запроса каталога."""

    q: str = ""
    genre: tuple[str, ...] = ()
    year_from: int | None = None
    year_to: int | None = None
    status: str = ""
    kind: tuple[str, ...] = ()
    site: tuple[str, ...] = ()
    min_sources: int | None = None
    audio: str = ""
    quality: tuple[str, ...] = ()
    score_min: float | None = None
    score_max: float | None = None
    complete_only: bool = False
    sort: str = DEFAULT_SORT
    order: str = "desc"
    page: int = 1
    per_page: int = DEFAULT_PER_PAGE
    similar_to: str = ""
    # id тайтлов, найденных текстовым поиском, и id тайтла из similar_to — считаются один раз
    match_ids: list[int] | None = field(default=None, repr=False)
    similar_id: int | None = field(default=None, repr=False)

    def active_dimensions(self) -> list[str]:
        active: list[str] = []
        if self.q:
            active.append("q")
        if self.genre:
            active.append("genre")
        if self.year_from is not None or self.year_to is not None:
            active.append("year")
        if self.status:
            active.append("status")
        if self.kind:
            active.append("kind")
        if self.site:
            active.append("site")
        if self.min_sources:
            active.append("min_sources")
        if self.audio:
            active.append("audio")
        if self.quality:
            active.append("quality")
        if self.score_min is not None or self.score_max is not None:
            active.append("score")
        if self.complete_only:
            active.append("complete")
        return active


def expand_kinds(values: Sequence[str]) -> list[str]:
    """Коды фильтра «Тип» в реальные kind: ova_ona → ova, ona."""
    result: list[str] = []
    for value in values:
        for kind in KIND_GROUPS.get(value, (value,)):
            if kind in KINDS and kind not in result:
                result.append(kind)
    return result


def qualities_at_least(values: Sequence[str]) -> list[str]:
    """«Доступно в 720p» значит max_quality не ниже 720p — иначе фильтр отсекал бы 1080p."""
    ranks = [QUALITY_RANK[v] for v in values if v in QUALITY_RANK]
    if not ranks:
        return []
    threshold = min(ranks)
    return [code for code, rank in QUALITY_RANK.items() if rank >= threshold]


def _apply(stmt: Select, f: CatalogFilters, *, skip: str = "") -> Select:
    """Навешивает условия фильтров; skip исключает одно измерение (нужно для подсказки)."""
    if f.similar_id is not None:
        genre_ids = select(AnimeGenre.genre_id).where(AnimeGenre.anime_id == f.similar_id)
        similar_ids = select(AnimeGenre.anime_id).where(AnimeGenre.genre_id.in_(genre_ids))
        stmt = stmt.where(Anime.id != f.similar_id, Anime.id.in_(similar_ids))

    if f.q and skip != "q":
        stmt = stmt.where(Anime.id.in_(f.match_ids or []))

    if f.genre and skip != "genre":
        wanted = set(f.genre)
        matched = (
            select(func.count(func.distinct(AnimeGenre.genre_id)))
            .select_from(AnimeGenre)
            .join(Genre, Genre.id == AnimeGenre.genre_id)
            .where(AnimeGenre.anime_id == Anime.id, Genre.slug.in_(wanted))
            .scalar_subquery()
        )
        # несколько жанров — это «и», как в макете: активные чипы сужают выборку
        stmt = stmt.where(matched == len(wanted))

    if skip != "year":
        if f.year_from is not None:
            stmt = stmt.where(Anime.season_year >= f.year_from)
        if f.year_to is not None:
            stmt = stmt.where(Anime.season_year <= f.year_to)

    if f.status and skip != "status":
        stmt = stmt.where(Anime.status == f.status)

    if f.kind and skip != "kind":
        stmt = stmt.where(Anime.kind.in_(expand_kinds(f.kind)))

    if f.site and skip != "site":
        has_site = (
            select(AnimeSource.id)
            .join(SourceSite, SourceSite.id == AnimeSource.site_id)
            .where(AnimeSource.anime_id == Anime.id, SourceSite.slug.in_(set(f.site)))
            .exists()
        )
        stmt = stmt.where(has_site)

    if f.min_sources and skip != "min_sources":
        stmt = stmt.where(Anime.sources_count >= f.min_sources)

    if f.audio and skip != "audio":
        column = AUDIO_COLUMNS.get(f.audio)
        if column is not None:
            stmt = stmt.where(column == 1)

    if f.quality and skip != "quality":
        stmt = stmt.where(Anime.max_quality.in_(qualities_at_least(f.quality)))

    if skip != "score":
        if f.score_min is not None:
            stmt = stmt.where(Anime.rating_score >= f.score_min)
        if f.score_max is not None:
            stmt = stmt.where(Anime.rating_score <= f.score_max)

    if f.complete_only and skip != "complete":
        stmt = stmt.where(Anime.is_complete == 1)

    return stmt


def _order_by(stmt: Select, f: CatalogFilters) -> Select:
    column = SORT_COLUMNS.get(f.sort, SORT_COLUMNS[DEFAULT_SORT])
    direction = column.asc() if f.order == "asc" else column.desc()
    # NULLS LAST в обе стороны: тайтлы без оценки не должны занимать первую страницу
    return stmt.order_by(direction.nulls_last(), Anime.id.desc())


def count_matching(db: Session, f: CatalogFilters, *, skip: str = "") -> int:
    stmt = _apply(select(func.count()).select_from(Anime), f, skip=skip)
    return db.scalar(stmt) or 0


def _genre_names(db: Session, slugs: Sequence[str]) -> list[str]:
    if not slugs:
        return []
    rows = db.execute(
        select(Genre.slug, Genre.name_ru).where(Genre.slug.in_(set(slugs)))
    ).all()
    by_slug = {slug: name for slug, name in rows}
    return [by_slug.get(s, s) for s in slugs]


def _site_names(db: Session, slugs: Sequence[str]) -> list[str]:
    if not slugs:
        return []
    rows = db.execute(
        select(SourceSite.slug, SourceSite.name).where(SourceSite.slug.in_(set(slugs)))
    ).all()
    by_slug = {slug: name for slug, name in rows}
    return [by_slug.get(s, s) for s in slugs]


def _dimension_value(db: Session, f: CatalogFilters, dimension: str) -> str:
    """Человеческое описание конкретного фильтра — из него собирается текст подсказки."""
    if dimension == "q":
        return f"«{f.q}»"
    if dimension == "genre":
        return ", ".join(_genre_names(db, f.genre))
    if dimension == "year":
        if f.year_from is not None and f.year_to is not None:
            return f"{f.year_from} — {f.year_to}"
        return f"с {f.year_from}" if f.year_from is not None else f"по {f.year_to}"
    if dimension == "status":
        return STATUS_LABELS.get(f.status, f.status)
    if dimension == "kind":
        return ", ".join(KIND_FACET_LABELS.get(k, KIND_LABELS.get(k, k)) for k in f.kind)
    if dimension == "site":
        return ", ".join(_site_names(db, f.site))
    if dimension == "min_sources":
        n = f.min_sources or 0
        return f"{n} {plural(n, 'источник', 'источника', 'источников')}"
    if dimension == "audio":
        return AUDIO_LABELS.get(f.audio, f.audio)
    if dimension == "quality":
        return ", ".join(f.quality)
    if dimension == "score":
        if f.score_min is not None and f.score_max is not None:
            return f"от {f.score_min} до {f.score_max}"
        return f"от {f.score_min}" if f.score_min is not None else f"до {f.score_max}"
    if dimension == "complete":
        return "Только полные коллекции"
    return DIMENSION_LABELS.get(dimension, dimension)


def build_hint(db: Session, f: CatalogFilters, total: int) -> dict[str, Any] | None:
    """Блок «Ослабить фильтры»: ищет один фильтр, который сильнее всех сузил выборку.

    Считаем ровно то, что обещает текст на экране: сколько тайтлов вернётся, если снять
    именно этот фильтр, а остальные оставить.
    """
    dimensions = f.active_dimensions()
    if total >= HINT_THRESHOLD or not dimensions:
        return None

    best: tuple[str, int] | None = None
    for dimension in dimensions:
        without = count_matching(db, f, skip=dimension)
        extra = without - total
        if extra > 0 and (best is None or extra > best[1]):
            best = (dimension, extra)

    summary = " + ".join(
        value for value in (_dimension_value(db, f, d) for d in dimensions) if value
    )
    hint: dict[str, Any] = {
        "total": total,
        "filters_summary": summary,
        "message": (
            f"По связке «{summary}» найдено только {total} "
            f"{plural(total, 'тайтл', 'тайтла', 'тайтлов')}"
        ),
        "relax": None,
    }
    if best is not None:
        dimension, extra = best
        hint["relax"] = {
            "dimension": dimension,
            "label": DIMENSION_LABELS.get(dimension, dimension),
            "extra_count": extra,
            "message": (
                f"Снимите фильтр по {DIMENSION_DATIVE.get(dimension, dimension)}, "
                f"чтобы увидеть ещё {extra} "
                f"{plural(extra, 'совпадение', 'совпадения', 'совпадений')}"
            ),
        }
    return hint


def prepare(db: Session, f: CatalogFilters) -> CatalogFilters:
    """Разрешает то, что требует обращения к БД: текстовый поиск и тайтл из similar_to."""
    if f.q and f.match_ids is None:
        f.match_ids = search_service.matching_ids(db, f.q)
    if f.similar_to and f.similar_id is None:
        target = resolve(db, f.similar_to)
        # несуществующий similar_to не должен молча превращаться в «весь каталог»
        f.similar_id = target.id if target is not None else 0
    return f


def search_catalog(db: Session, f: CatalogFilters) -> dict[str, Any]:
    """Страница каталога: элементы, тотал, число страниц и подсказка при узкой выборке."""
    prepare(db, f)
    total = count_matching(db, f)
    pages = (total + f.per_page - 1) // f.per_page if total else 0

    items: list[dict[str, Any]] = []
    if total and f.page <= max(pages, 1):
        stmt = _order_by(_apply(select(Anime), f), f)
        rows = db.scalars(stmt.offset((f.page - 1) * f.per_page).limit(f.per_page)).all()
        items = [card(a) for a in rows]

    return {
        "items": items,
        "page": f.page,
        "per_page": f.per_page,
        "total": total,
        "pages": pages,
        "hint": build_hint(db, f, total),
    }


def similar_titles(db: Session, anime: Anime, *, limit: int = SIMILAR_LIMIT) -> list[dict[str, Any]]:
    """«Похожие тайтлы»: сначала по числу общих жанров, потом по близости оценки."""
    genre_ids = select(AnimeGenre.genre_id).where(AnimeGenre.anime_id == anime.id)
    shared = func.count(AnimeGenre.genre_id).label("shared")

    stmt = (
        select(Anime)
        .join(AnimeGenre, AnimeGenre.anime_id == Anime.id)
        .where(AnimeGenre.genre_id.in_(genre_ids), Anime.id != anime.id)
        .group_by(Anime.id)
        .order_by(shared.desc())
    )
    if anime.rating_score is not None:
        stmt = stmt.order_by(func.abs(Anime.rating_score - anime.rating_score).asc().nulls_last())
    stmt = stmt.order_by(Anime.rating_score.desc().nulls_last(), Anime.sources_count.desc())

    rows = list(db.scalars(stmt.limit(limit)).all())
    if not rows:
        # у тайтла ещё нет жанров — показываем соседей того же типа с лучшей оценкой
        rows = list(
            db.scalars(
                select(Anime)
                .where(Anime.id != anime.id, Anime.kind == anime.kind)
                .order_by(Anime.rating_score.desc().nulls_last(), Anime.sources_count.desc())
                .limit(limit)
            ).all()
        )
    return [card(a) for a in rows]


def parse_filters(
    *,
    q: str = "",
    genre: Sequence[str] = (),
    year_from: int | None = None,
    year_to: int | None = None,
    status: str = "",
    kind: Sequence[str] = (),
    site: Sequence[str] = (),
    min_sources: int | None = None,
    audio: str = "",
    quality: Sequence[str] = (),
    score_min: float | None = None,
    score_max: float | None = None,
    complete_only: bool = False,
    sort: str = DEFAULT_SORT,
    order: str = "desc",
    page: int = 1,
    per_page: int = DEFAULT_PER_PAGE,
    similar_to: str = "",
) -> CatalogFilters:
    """Приводит сырые query-параметры к CatalogFilters, отбрасывая незнакомые значения."""
    return CatalogFilters(
        q=(q or "").strip()[:200],
        genre=tuple(dict.fromkeys(g for g in genre if g)),
        year_from=year_from,
        year_to=year_to,
        status=status if status in STATUSES else "",
        kind=tuple(dict.fromkeys(k for k in kind if k in KINDS or k in KIND_GROUPS)),
        site=tuple(dict.fromkeys(s for s in site if s)),
        min_sources=min_sources if min_sources and min_sources > 0 else None,
        audio=audio if audio in AUDIO_LABELS else "",
        quality=tuple(dict.fromkeys(q_ for q_ in quality if q_ in QUALITY_RANK)),
        score_min=score_min,
        score_max=score_max,
        complete_only=bool(complete_only),
        sort=sort if sort in SORT_COLUMNS else DEFAULT_SORT,
        order="asc" if order == "asc" else "desc",
        page=page,
        per_page=per_page,
        similar_to=(similar_to or "").strip(),
    )
