"""Сопоставление распознанного тайтла с базой.

Именно отсюда берётся «СОВПАДЕНИЕ 96%» на экране импорта и список альтернатив
с процентами под ним.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from rapidfuzz import fuzz
from sqlalchemy import or_, select, text
from sqlalchemy.orm import Session

from app.db.session import has_fts5
from app.models import Anime, AnimeAlias, AnimeExternalId
from app.parsers.normalize import normalize_title
from app.parsers.types import TitleCandidate

log = logging.getLogger(__name__)

AUTO_THRESHOLD = 0.90
SUGGEST_THRESHOLD = 0.70
# если первые два кандидата почти неразличимы, выбирать за пользователя нельзя
AMBIGUITY_GAP = 0.05
RECALL_LIMIT = 50


@dataclass(slots=True)
class MatchResult:
    anime: Anime | None
    confidence: float
    decision: str  # auto | suggest | manual
    alternatives: list[tuple[Anime, float]]

    @property
    def confidence_pct(self) -> int:
        return int(round(self.confidence * 100))


def _kind_score(left: str, right: str) -> float:
    if left == right:
        return 1.0
    pair = {left, right}
    if pair == {"tv", "ona"}:
        return 0.3
    if pair & {"movie"} and pair & {"tv", "ona"}:
        return 0.0
    return 0.2


def _episodes_score(left: int, right: int) -> float:
    if not left or not right:
        return 0.5
    if left == right:
        return 1.0
    return 0.7 if abs(left - right) <= 2 else 0.0


def _year_score(left: int | None, right: int | None) -> float:
    if not left or not right:
        return 0.5
    if left == right:
        return 1.0
    return 0.6 if abs(left - right) <= 1 else 0.0


def title_similarity(candidate: TitleCandidate, anime: Anime, aliases: list[str]) -> float:
    """Максимальное сходство по всем парам названий и алиасов."""
    left_titles = [
        normalize_title(t)
        for t in (
            candidate.title_ru,
            candidate.title_romaji,
            candidate.title_en,
            candidate.title_native,
            *candidate.synonyms,
        )
        if t
    ]
    right_titles = [
        normalize_title(t)
        for t in (anime.title_ru, anime.title_romaji, anime.title_en, anime.title_native, *aliases)
        if t
    ]
    if not left_titles or not right_titles:
        return 0.0

    best = 0.0
    for left in left_titles:
        for right in right_titles:
            score = 0.6 * fuzz.token_set_ratio(left, right) + 0.4 * fuzz.partial_ratio(left, right)
            best = max(best, score / 100)
    return best


def score_pair(candidate: TitleCandidate, anime: Anime, aliases: list[str]) -> float:
    title = title_similarity(candidate, anime, aliases)
    score = (
        0.55 * title
        + 0.15 * _year_score(candidate.year, anime.season_year)
        + 0.10 * _kind_score(candidate.kind, anime.kind)
        + 0.10 * _episodes_score(candidate.episodes_total, anime.episodes_total)
        + 0.10  # базовая доля за совпадение сезона: у нас сезон уже разложен в номерах серий
    )

    # фильм с одной серией и сериал на два десятка — почти всегда разные вещи
    if candidate.kind == "movie" and anime.episodes_total > 3:
        score -= 0.25
    if anime.kind == "movie" and candidate.episodes_total > 3:
        score -= 0.25
    if candidate.year and anime.season_year and abs(candidate.year - anime.season_year) > 2:
        score -= 0.15

    return max(0.0, min(1.0, score))


def _by_external_id(db: Session, candidate: TitleCandidate) -> Anime | None:
    for provider, external_id in candidate.external_ids.items():
        if not external_id:
            continue
        anime_id = db.scalar(
            select(AnimeExternalId.anime_id).where(
                AnimeExternalId.provider == provider,
                AnimeExternalId.external_id == str(external_id),
            )
        )
        if anime_id:
            return db.get(Anime, anime_id)
    return None


def _fts_ids(db: Session, expression: str) -> list[int]:
    """Идентификаторы из виртуальной таблицы поиска — она не описана моделями."""
    try:
        rows = db.execute(
            text("SELECT anime_id FROM anime_fts WHERE anime_fts MATCH :q LIMIT :limit"),
            {"q": expression, "limit": RECALL_LIMIT},
        )
        return [int(row[0]) for row in rows]
    except Exception:  # noqa: BLE001
        # таблицы может не быть, если SQLite собран без полнотекстового поиска
        return []


def _recall(db: Session, candidate: TitleCandidate) -> list[Anime]:
    """Кандидаты для сравнения: сначала полнотекстовый поиск, затем поиск по алиасам."""
    queries = [
        normalize_title(t)
        for t in (candidate.title_ru, candidate.title_romaji, candidate.title_en)
        if t
    ]
    if not queries:
        return []

    found: dict[int, Anime] = {}

    if has_fts5():
        ids: set[int] = set()
        for query in queries:
            tokens = [t for t in query.split() if len(t) > 1][:6]
            if tokens:
                ids.update(_fts_ids(db, " OR ".join(f'"{t}"' for t in tokens)))
        if ids:
            for anime in db.scalars(select(Anime).where(Anime.id.in_(ids))).all():
                found[anime.id] = anime

    if len(found) < RECALL_LIMIT:
        for query in queries:
            prefix = query[:24]
            if not prefix:
                continue
            rows = db.scalars(
                select(Anime)
                .join(AnimeAlias, AnimeAlias.anime_id == Anime.id, isouter=True)
                .where(
                    or_(
                        Anime.title_norm.like(f"%{prefix}%"),
                        AnimeAlias.alias_norm.like(f"%{prefix}%"),
                    )
                )
                .limit(RECALL_LIMIT)
            ).all()
            for anime in rows:
                found[anime.id] = anime

    return list(found.values())


def match_title(db: Session, candidate: TitleCandidate) -> MatchResult:
    """Ищет тайтл в базе и решает: привязывать автоматически, предложить или спросить."""
    exact = _by_external_id(db, candidate)
    if exact is not None:
        return MatchResult(anime=exact, confidence=1.0, decision="auto", alternatives=[])

    scored: list[tuple[Anime, float]] = []
    for anime in _recall(db, candidate):
        aliases = db.scalars(
            select(AnimeAlias.alias_norm).where(AnimeAlias.anime_id == anime.id)
        ).all()
        scored.append((anime, score_pair(candidate, anime, list(aliases))))

    scored.sort(key=lambda pair: pair[1], reverse=True)
    if not scored:
        return MatchResult(anime=None, confidence=0.0, decision="manual", alternatives=[])

    best_anime, best_score = scored[0]
    runner_up = scored[1][1] if len(scored) > 1 else 0.0

    if best_score >= AUTO_THRESHOLD and (best_score - runner_up) >= AMBIGUITY_GAP:
        decision = "auto"
    elif best_score >= SUGGEST_THRESHOLD:
        decision = "suggest"
    else:
        decision = "manual"

    return MatchResult(
        anime=best_anime if decision == "auto" else None,
        confidence=best_score,
        decision=decision,
        alternatives=scored[:5],
    )
