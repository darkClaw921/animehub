"""Карточка тайтла: описание, метрики, сезоны, серии, источники и похожие."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.deps import DbSession, OptionalUser, rate_limit
from app.api.errors import ApiError
from app.models import Anime
from app.schemas.anime import (
    AnimeDetail,
    EpisodeLookupResponse,
    EpisodesPage,
    SeasonsResponse,
    SimilarResponse,
    SourcesResponse,
    SourcesStatusResponse,
)
from app.services import anime_service, catalog_service

router = APIRouter(prefix="/anime", tags=["anime"], dependencies=[Depends(rate_limit("api_ip"))])

EPISODES_PER_PAGE = 12
EPISODES_PER_PAGE_MAX = 100
CATEGORIES = ("regular", "movie", "special", "ova")


def _resolve(db: DbSession, ref: str) -> Anime:
    """Карточка открывается и по id, и по слагу — оба варианта живут в одном маршруте."""
    anime = anime_service.resolve(db, ref)
    if anime is None:
        raise ApiError(404, "not_found", "Тайтл не найден")
    return anime


@router.get("/{ref}", response_model=AnimeDetail)
def detail(db: DbSession, user: OptionalUser, ref: str) -> dict:
    """Полная карточка. Блок user заполняется, только если пользователь вошёл."""
    return anime_service.detail(db, _resolve(db, ref), user)


@router.get("/{ref}/seasons", response_model=SeasonsResponse)
def seasons(db: DbSession, ref: str) -> dict:
    """Вкладки блока «Серии»: сезоны и отдельная вкладка «Фильмы»."""
    return anime_service.seasons(db, _resolve(db, ref))


@router.get("/{ref}/episodes", response_model=EpisodesPage)
def episodes(
    db: DbSession,
    user: OptionalUser,
    ref: str,
    season: Annotated[int | None, Query(ge=0, le=100)] = None,
    category: Annotated[str, Query(max_length=10)] = "regular",
    sort: Annotated[str, Query(max_length=10)] = "number",
    page: Annotated[int, Query(ge=1, le=catalog_service.MAX_PAGE)] = 1,
    per_page: Annotated[int, Query(ge=1, le=EPISODES_PER_PAGE_MAX)] = EPISODES_PER_PAGE,
) -> dict:
    """Таблица серий с зеркалами; действие кнопки считается по прогрессу пользователя."""
    if category not in CATEGORIES:
        raise ApiError(
            422,
            "validation_error",
            "Неизвестная категория серий",
            fields={"category": "regular, movie, special или ova"},
        )
    return anime_service.episodes_page(
        db,
        _resolve(db, ref),
        season=season,
        category=category,
        sort=sort if sort in anime_service.EPISODE_SORTS else "number",
        page=page,
        per_page=per_page,
        user=user,
    )


@router.get("/{ref}/episodes/lookup", response_model=EpisodeLookupResponse)
def episode_lookup(
    db: DbSession,
    ref: str,
    number: Annotated[int, Query(ge=0)],
    season: Annotated[int, Query(ge=0, le=100)] = 1,
    sub_number: Annotated[int, Query(ge=0, le=99)] = 0,
    category: Annotated[str, Query(max_length=10)] = "regular",
) -> dict:
    """Адрес плеера /watch/:animeId/s:season/e:number → конкретная серия и её соседи."""
    anime = _resolve(db, ref)
    found = anime_service.episode_lookup(
        db,
        anime,
        season=season,
        number=number,
        sub_number=sub_number,
        category=category if category in CATEGORIES else "regular",
    )
    if found is None:
        raise ApiError(
            404,
            "episode_not_found",
            "Такой серии нет — возможно, её ещё не собрали из источников",
            extra={"anime_id": anime.id, "season": season, "number": number},
        )
    return found


@router.get("/{ref}/sources", response_model=SourcesResponse)
def sources(db: DbSession, ref: str) -> dict:
    """Подключённые источники с готовыми подписями статуса синхронизации."""
    return anime_service.sources_rows(db, _resolve(db, ref))


@router.get("/{ref}/sources/status", response_model=SourcesStatusResponse)
def sources_status(db: DbSession, ref: str) -> dict:
    """Лёгкий вариант для опроса, пока идёт синхронизация."""
    return anime_service.sources_status(db, _resolve(db, ref))


@router.get("/{ref}/similar", response_model=SimilarResponse)
def similar(
    db: DbSession,
    ref: str,
    limit: Annotated[int, Query(ge=1, le=24)] = catalog_service.SIMILAR_LIMIT,
) -> dict:
    """Похожие тайтлы: общие жанры плюс близость оценки."""
    anime = _resolve(db, ref)
    items = catalog_service.similar_titles(db, anime, limit=limit)
    return {
        "items": items,
        "total": len(items),
        "subtitle": f"Подобраны по жанрам и оценкам зрителей {anime.display_title}",
    }
