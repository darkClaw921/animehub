"""Дедупликация серий и проверка целостности списка.

Одна серия тайтла может прийти с нескольких сайтов — она должна остаться одной строкой
с несколькими зеркалами, иначе список серий превратится в кашу из повторов.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Episode
from app.parsers.types import EpisodeRef


class Outcome(StrEnum):
    FOUND = "found"
    DUPLICATE = "duplicate"
    ERROR = "error"
    NEEDS_REVIEW = "needs_review"


# чьим данным верить, если поле пришло из нескольких источников
FIELD_TRUST = {
    "title": ("anilibria", "jikan", "anilist", "profile", "generic"),
    "aired_at": ("anilist", "anilibria", "generic"),
    "duration_sec": ("anilibria", "generic"),
    "intro": ("anilibria",),
}


@dataclass(slots=True)
class DedupDecision:
    episode: EpisodeRef
    outcome: Outcome
    matched_episode_id: int | None = None
    message: str = ""


@dataclass(slots=True)
class IntegrityReport:
    gaps: list[int] = field(default_factory=list)
    out_of_range: list[int] = field(default_factory=list)
    dup_titles: list[str] = field(default_factory=list)
    streams_ok: int = 0
    total: int = 0

    @property
    def ok(self) -> bool:
        return not self.gaps and not self.out_of_range

    def to_dict(self) -> dict:
        return {
            "gaps": self.gaps,
            "out_of_range": self.out_of_range,
            "dup_titles": self.dup_titles,
            "streams_ok": self.streams_ok,
            "total": self.total,
            "ok": self.ok,
        }


def classify(
    episode: EpisodeRef,
    *,
    existing_keys: dict[tuple[int, str, int, int], int],
    seen_keys: set[tuple[int, str, int, int]],
    episodes_total: int = 0,
) -> DedupDecision:
    """Определяет судьбу серии до записи в базу."""
    if "no_stream" in episode.issues and not episode.page_url:
        return DedupDecision(episode, Outcome.ERROR, message="плеер не отдал ссылку")

    if episode.key in existing_keys:
        return DedupDecision(
            episode,
            Outcome.DUPLICATE,
            matched_episode_id=existing_keys[episode.key],
            message="уже есть в библиотеке",
        )

    if episode.key in seen_keys:
        return DedupDecision(episode, Outcome.DUPLICATE, message="повтор внутри этого разбора")

    if not episode.title or "no_title" in episode.issues:
        # На множестве сайтов серии просто пронумерованы, названий у них нет вообще,
        # и отправлять такие на ручную проверку — значит блокировать импорт целиком.
        # Проверки требует лишь серия, существование которой ничем не подтверждено:
        # без своей страницы и без плеера остаётся только вычисленный номер.
        if not (episode.page_url or episode.embed_url):
            return DedupDecision(
                episode, Outcome.NEEDS_REVIEW, message="без названия — нужна проверка"
            )

    if episodes_total and episode.number > episodes_total + 1:
        return DedupDecision(
            episode,
            Outcome.NEEDS_REVIEW,
            message=f"номер больше заявленных {episodes_total} серий",
        )

    if "synthetic" in episode.issues:
        return DedupDecision(episode, Outcome.NEEDS_REVIEW, message="номер восстановлен по порядку")

    return DedupDecision(episode, Outcome.FOUND)


def load_existing_keys(db: Session, anime_id: int) -> dict[tuple[int, str, int, int], int]:
    rows = db.execute(
        select(
            Episode.season_no, Episode.category, Episode.number, Episode.sub_number, Episode.id
        ).where(Episode.anime_id == anime_id)
    ).all()
    return {(r[0], r[1], r[2], r[3]): r[4] for r in rows}


def build_report(decisions: list[DedupDecision], *, episodes_total: int = 0) -> IntegrityReport:
    """Отчёт о целостности: дыры в нумерации, выбросы и наличие рабочих ссылок."""
    report = IntegrityReport(total=len(decisions))

    numbers = sorted(
        d.episode.number
        for d in decisions
        if d.outcome in (Outcome.FOUND, Outcome.DUPLICATE) and d.episode.category == "regular"
    )
    if numbers:
        expected = set(range(min(numbers), max(numbers) + 1))
        report.gaps = sorted(expected - set(numbers))

    if episodes_total:
        report.out_of_range = sorted({n for n in numbers if n > episodes_total})

    titles: dict[str, int] = {}
    for decision in decisions:
        title = decision.episode.title.strip().lower()
        if title:
            titles[title] = titles.get(title, 0) + 1
    report.dup_titles = sorted(t for t, count in titles.items() if count > 1)[:10]

    report.streams_ok = sum(
        1 for d in decisions if d.outcome == Outcome.FOUND and d.episode.streams
    )
    return report


def merge_episode_fields(target: EpisodeRef, extra: EpisodeRef, source_slug: str) -> EpisodeRef:
    """Дополняет серию данными другого источника, не затирая более достоверные поля."""
    if not target.title and extra.title:
        target.title = extra.title
    if not target.title_ru and extra.title_ru:
        target.title_ru = extra.title_ru
    if not target.duration_sec and extra.duration_sec:
        target.duration_sec = extra.duration_sec
    if not target.aired_at and extra.aired_at:
        target.aired_at = extra.aired_at
    if not target.opening and extra.opening and source_slug in FIELD_TRUST["intro"]:
        target.opening = extra.opening
    target.streams.extend(extra.streams)
    target.tracks.extend(extra.tracks)
    return target
