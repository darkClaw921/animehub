"""Каталог, фасеты, справочник панели фильтров и строка поиска в шапке."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.deps import DbSession, rate_limit
from app.api.errors import ApiError
from app.schemas.catalog import CatalogPage, FacetsResponse, FiltersResponse, SearchResponse
from app.services import catalog_service, facets_service, search_service

# импорт ради побочного эффекта: обработчик задачи регистрируется в очереди при старте приложения
from app.workers.tasks import facets_rebuild  # noqa: F401

router = APIRouter(tags=["catalog"], dependencies=[Depends(rate_limit("api_ip"))])


@router.get("/catalog", response_model=CatalogPage)
def catalog(
    db: DbSession,
    q: Annotated[str, Query(max_length=200)] = "",
    genre: Annotated[list[str] | None, Query()] = None,
    year_from: Annotated[int | None, Query(ge=1900, le=2200)] = None,
    year_to: Annotated[int | None, Query(ge=1900, le=2200)] = None,
    status: Annotated[str, Query(max_length=20)] = "",
    kind: Annotated[list[str] | None, Query()] = None,
    site: Annotated[list[str] | None, Query()] = None,
    min_sources: Annotated[int | None, Query(ge=1, le=50)] = None,
    audio: Annotated[str, Query(max_length=20)] = "",
    quality: Annotated[list[str] | None, Query()] = None,
    score_min: Annotated[float | None, Query(ge=0, le=10)] = None,
    score_max: Annotated[float | None, Query(ge=0, le=10)] = None,
    complete_only: bool = False,
    sort: Annotated[str, Query(max_length=20)] = catalog_service.DEFAULT_SORT,
    order: Annotated[str, Query(max_length=4)] = "desc",
    page: Annotated[int, Query(ge=1)] = 1,
    per_page: Annotated[int, Query(ge=1, le=48)] = catalog_service.DEFAULT_PER_PAGE,
    similar_to: Annotated[str, Query(max_length=160)] = "",
) -> dict:
    """Сетка каталога с фильтрами, сортировкой, пагинацией и подсказкой «Ослабить фильтры»."""
    if page > catalog_service.MAX_PAGE:
        # глубокая пагинация по SQLite стоит дорого и никому не нужна: там уточняют фильтры
        raise ApiError(
            422,
            "too_deep",
            "Слишком глубокая страница — уточните фильтры",
            fields={"page": f"максимум {catalog_service.MAX_PAGE}"},
            extra={"max_page": catalog_service.MAX_PAGE},
        )
    if per_page not in catalog_service.PER_PAGE_OPTIONS:
        raise ApiError(
            422,
            "validation_error",
            "Недопустимый размер страницы",
            fields={"per_page": "допустимы 12, 24 или 48"},
        )

    filters = catalog_service.parse_filters(
        q=q,
        genre=genre or (),
        year_from=year_from,
        year_to=year_to,
        status=status,
        kind=kind or (),
        site=site or (),
        min_sources=min_sources,
        audio=audio,
        quality=quality or (),
        score_min=score_min,
        score_max=score_max,
        complete_only=complete_only,
        sort=sort,
        order=order,
        page=page,
        per_page=per_page,
        similar_to=similar_to,
    )
    return catalog_service.search_catalog(db, filters)


@router.get("/catalog/facets", response_model=FacetsResponse)
def facets(db: DbSession) -> dict:
    """Глобальные счётчики блока «Точная настройка» — без учёта уже выбранных фильтров."""
    return facets_service.load_facets(db)


@router.get("/catalog/filters", response_model=FiltersResponse)
def filters(db: DbSession) -> dict:
    """Справочники для панели фильтров: жанры, годы, статусы, сайты, сортировки."""
    return facets_service.filters_reference(db)


@router.get("/search", response_model=SearchResponse)
def search(
    db: DbSession,
    q: Annotated[str, Query(max_length=300)] = "",
    limit: Annotated[int, Query(ge=1, le=search_service.MAX_LIMIT)] = search_service.DEFAULT_LIMIT,
) -> dict:
    """Одна строка на два сценария: ссылка на источник или поиск тайтла по названию."""
    return search_service.search(db, q, limit=limit)
