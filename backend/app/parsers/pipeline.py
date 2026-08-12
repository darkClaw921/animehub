"""Конвейер импорта по ссылке: проверка → распознавание → разбор серий → применение.

Каждый шаг — отдельная задача очереди, поэтому разбор переживает перезапуск контейнера,
а интерфейс дочитывает события по номеру и показывает лог вживую.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.retry import retry_on_locked
from app.db.session import session_scope
from app.db.types import utcnow
from app.models import (
    Anime,
    AnimeSource,
    Episode,
    EpisodeEvent,
    EpisodeSource,
    EpisodeSourceTrack,
    ImportJob,
    ImportJobCandidate,
    ImportJobEpisode,
    ImportJobEvent,
    ImportJobLink,
    SourceSite,
    UserAnimeList,
)
from app.net.client import SafeAsyncClient
from app.net.ssrf import BlockedUrl, validate_url_shape
from app.parsers.dedup import (
    DedupDecision,
    Outcome,
    build_report,
    classify,
    load_existing_keys,
)
from app.parsers.matching import match_title
from app.parsers.normalize import quality_from_label
from app.parsers.registry import AdapterRegistry
from app.parsers.types import EpisodeRef, SourceRef, StreamRef, TitleCandidate
from app.resolvers.registry import mirror_is_playable
from app.security.sanitize import clean_log, clean_title
from app.services import anime_service, skips_service
from app.workers.queue import enqueue, register

log = logging.getLogger(__name__)

BLOCK_CODES = {"cloudflare_challenge", "ddos_guard", "http_403", "http_429"}
PROGRESS_EVERY = 3


# --------------------------------------------------------------------------------------
# события лога
# --------------------------------------------------------------------------------------


@retry_on_locked()
def emit(
    job_id: int,
    event: str,
    *,
    code: str = "",
    level: str = "info",
    **params: Any,
) -> None:
    """Добавляет строку в лог разбора. Номер выдаётся в той же транзакции, что и запись."""
    with session_scope() as db:
        job = db.get(ImportJob, job_id)
        if job is None:
            return
        job.last_event_seq += 1
        db.add(
            ImportJobEvent(
                job_id=job_id,
                seq=job.last_event_seq,
                ts=utcnow(),
                level=level,
                event=event,
                code=code,
                params_json={k: v for k, v in params.items() if v is not None},
            )
        )


def _set_step(db: Session, job: ImportJob, step: str, state: str) -> None:
    states = dict(job.step_states_json or {})
    states[step] = state
    job.step_states_json = states
    job.current_step = step


# --------------------------------------------------------------------------------------
# шаг 1 — проверка ссылки
# --------------------------------------------------------------------------------------


@register("import.validate_link")
async def validate_link_task(payload: dict[str, Any]) -> None:
    job_id = int(payload["job_id"])
    link_id = int(payload["link_id"])

    with session_scope() as db:
        job = db.get(ImportJob, job_id)
        link = db.get(ImportJobLink, link_id)
        if job is None or link is None or job.status == "cancelled":
            return
        url = link.url
        is_primary = bool(link.is_primary)
        job.status = "validating"
        job.started_at = job.started_at or utcnow()
        _set_step(db, job, "link", "active")

    emit(job_id, "step_changed", code="link_started", url=url)

    try:
        validate_url_shape(url)
    except BlockedUrl as exc:
        _fail_link(job_id, link_id, exc.code, exc.message)
        if is_primary:
            _fail_job(job_id, exc.code, exc.message)
        return

    async with SafeAsyncClient() as client:
        registry = AdapterRegistry(client)
        adapter = registry.for_url(url)
        verdict = await adapter.inspect_link(url)

    with session_scope() as db:
        link = db.get(ImportJobLink, link_id)
        job = db.get(ImportJob, job_id)
        if link is None or job is None:
            return

        site = _site_by_slug(db, verdict.site_slug) if verdict.site_slug else None
        link.site_id = site.id if site else None
        link.detected_site_name = verdict.site_name or (site.name if site else "")
        link.validation_note = clean_log(verdict.note)
        link.error_code = verdict.error_code
        link.error_message = clean_log(verdict.error_message)

        if verdict.error_code in BLOCK_CODES or not verdict.supported:
            link.status = "error"
        else:
            link.status = "valid"
            if is_primary:
                job.detected_site_id = link.site_id
                _set_step(db, job, "link", "done")

        blocked = link.status == "error"

    if blocked:
        emit(
            job_id,
            "source_state",
            code=verdict.error_code or "link_invalid",
            level="error",
            url=url,
            site=verdict.site_name,
            message=verdict.error_message or verdict.note,
            actions=["retry", "remove"],
        )
        if not is_primary:
            # дополнительная ссылка не должна валить весь импорт
            return
        _fail_job(job_id, verdict.error_code or "link_invalid", verdict.error_message or verdict.note)
        return

    emit(
        job_id,
        "source_state",
        code="link_valid",
        url=url,
        site=verdict.site_name,
        message=verdict.note,
    )

    if is_primary:
        enqueue("import.match_title", {"job_id": job_id, "link_id": link_id}, priority=50)
    else:
        enqueue("import.parse_episodes", {"job_id": job_id, "link_id": link_id}, priority=60)


# --------------------------------------------------------------------------------------
# шаг 2 — распознавание тайтла
# --------------------------------------------------------------------------------------


@register("import.match_title")
async def match_title_task(payload: dict[str, Any]) -> None:
    job_id = int(payload["job_id"])
    link_id = int(payload["link_id"])

    with session_scope() as db:
        job = db.get(ImportJob, job_id)
        link = db.get(ImportJobLink, link_id)
        if job is None or link is None or job.status == "cancelled":
            return
        job.status = "matching"
        _set_step(db, job, "recognize", "active")
        url = link.url

    emit(job_id, "step_changed", code="recognize_started")

    async with SafeAsyncClient() as client:
        registry = AdapterRegistry(client)
        adapter = registry.for_url(url)
        candidate = await adapter.fetch_title(url)
        candidate = await _enrich(candidate, registry) if candidate else None

    if candidate is None:
        _fail_job(job_id, "title_not_recognized", "Не удалось определить тайтл по ссылке")
        emit(
            job_id,
            "error",
            code="title_not_recognized",
            level="error",
            message="Не удалось определить тайтл по этой ссылке",
        )
        return

    with session_scope() as db:
        job = db.get(ImportJob, job_id)
        if job is None:
            return

        result = match_title(db, candidate)
        job.match_confidence = result.confidence
        db.query(ImportJobCandidate).filter(ImportJobCandidate.job_id == job_id).delete()

        for rank, (anime, score) in enumerate(result.alternatives):
            db.add(
                ImportJobCandidate(
                    job_id=job_id,
                    anime_id=anime.id,
                    title=anime.display_title,
                    year=anime.season_year,
                    kind=anime.kind,
                    episodes_total=anime.episodes_total,
                    poster_url=anime.poster_url,
                    confidence=score,
                    rank=rank,
                    is_selected=1 if result.anime is not None and anime.id == result.anime.id else 0,
                )
            )

        if result.decision == "auto" and result.anime is not None:
            job.anime_id = result.anime.id
            job.target_mode = "existing"
            job.episodes_expected = result.anime.episodes_total or candidate.episodes_total
            job.existing_episodes_count = (
                db.scalar(
                    select(func.count())
                    .select_from(Episode)
                    .where(Episode.anime_id == result.anime.id)
                )
                or 0
            )
            _set_step(db, job, "recognize", "done")
        else:
            # тайтла в базе нет или совпадение неуверенное — создадим новый при применении
            job.target_mode = "new"
            job.episodes_expected = candidate.episodes_total
            _set_step(db, job, "recognize", "done" if result.decision != "manual" else "active")

        job.step_states_json = dict(job.step_states_json or {})
        decision = result.decision
        confidence_pct = result.confidence_pct
        title_text = candidate.display_title

    emit(
        job_id,
        "match_result",
        code=f"match_{decision}",
        title=title_text,
        confidence=confidence_pct,
        decision=decision,
    )

    _store_candidate(job_id, candidate)
    enqueue("import.parse_episodes", {"job_id": job_id, "link_id": link_id}, priority=60)


async def _enrich(candidate: TitleCandidate, registry: AdapterRegistry) -> TitleCandidate:
    """Дополняет карточку данными из справочных источников.

    Русское название и жанры чаще всего есть только на одном сайте, а точные даты
    и номер следующей серии — на другом, поэтому карточку собираем из нескольких.
    """
    from app.parsers.adapters.anilist import AniListAdapter

    anilist = registry.by_slug("anilist")
    if not isinstance(anilist, AniListAdapter):
        return candidate

    extra: TitleCandidate | None = None
    if candidate.external_ids.get("anilist"):
        extra = await anilist.fetch_by_id(candidate.external_ids["anilist"])
    elif candidate.external_ids.get("mal"):
        extra = await anilist.fetch_by_mal_id(candidate.external_ids["mal"])
    elif candidate.title_romaji or candidate.title_en or candidate.title_ru:
        query = candidate.title_romaji or candidate.title_en or candidate.title_ru
        found = await anilist.search(query, limit=1)
        extra = found[0] if found else None

    if extra is None:
        return candidate

    candidate.title_romaji = candidate.title_romaji or extra.title_romaji
    candidate.title_en = candidate.title_en or extra.title_en
    candidate.title_native = candidate.title_native or extra.title_native
    candidate.year = candidate.year or extra.year
    candidate.episodes_total = candidate.episodes_total or extra.episodes_total
    candidate.duration_min = candidate.duration_min or extra.duration_min
    candidate.poster_url = candidate.poster_url or extra.poster_url
    candidate.description = candidate.description or extra.description
    candidate.rating_score = candidate.rating_score or extra.rating_score
    candidate.genres = candidate.genres or extra.genres
    candidate.studios = candidate.studios or extra.studios
    candidate.next_episode_no = candidate.next_episode_no or extra.next_episode_no
    candidate.next_episode_at = candidate.next_episode_at or extra.next_episode_at
    candidate.airing_day_of_week = candidate.airing_day_of_week or extra.airing_day_of_week

    # Статус берём у каталога, когда он говорит, что тайтл ещё выходит. Плееры и
    # разборщики по профилю статуса не знают вовсе и оставляют значение по умолчанию —
    # «вышло», — из-за чего выходящий тайтл выглядел завершённым. Обратное понижение
    # здесь не делаем: сайт может заливать серии, о которых каталог ещё не знает.
    if extra.status in ("ongoing", "announced") and candidate.status == "released":
        candidate.status = extra.status
    if extra.next_episode_at is not None and candidate.status == "released":
        candidate.status = "ongoing"
    candidate.synonyms = list({*candidate.synonyms, *extra.synonyms})
    candidate.external_ids = {**extra.external_ids, **candidate.external_ids}
    return candidate


def _candidate_to_dict(candidate: TitleCandidate) -> dict[str, Any]:
    return {
        "site_slug": candidate.source.site_slug,
        "url": candidate.source.url,
        "external_key": candidate.source.external_key,
        "title_ru": candidate.title_ru,
        "title_romaji": candidate.title_romaji,
        "title_en": candidate.title_en,
        "title_native": candidate.title_native,
        "synonyms": candidate.synonyms,
        "year": candidate.year,
        "season_code": candidate.season_code,
        "kind": candidate.kind,
        "status": candidate.status,
        "episodes_total": candidate.episodes_total,
        "episodes_aired": candidate.episodes_aired,
        "duration_min": candidate.duration_min,
        "poster_url": candidate.poster_url,
        "description": candidate.description,
        "genres": candidate.genres,
        "studios": candidate.studios,
        "rating_score": candidate.rating_score,
        "rating_votes": candidate.rating_votes,
        "age_rating": candidate.age_rating,
        "external_ids": candidate.external_ids,
        "next_episode_no": candidate.next_episode_no,
        # снапшот уезжает в JSON-колонку, где datetime не переживёт сериализацию
        "next_episode_at": (
            candidate.next_episode_at.isoformat() if candidate.next_episode_at else ""
        ),
        "airing_day_of_week": candidate.airing_day_of_week,
    }


def _candidate_from_dict(data: dict[str, Any]) -> TitleCandidate:
    return TitleCandidate(
        source=SourceRef(
            site_slug=data.get("site_slug", ""),
            url=data.get("url", ""),
            external_key=data.get("external_key", ""),
        ),
        **{
            key: data.get(key, default)
            for key, default in (
                ("title_ru", ""),
                ("title_romaji", ""),
                ("title_en", ""),
                ("title_native", ""),
                ("synonyms", []),
                ("year", None),
                ("season_code", ""),
                ("kind", "tv"),
                ("status", "released"),
                ("episodes_total", 0),
                ("episodes_aired", 0),
                ("duration_min", None),
                ("poster_url", ""),
                ("description", ""),
                ("genres", []),
                ("studios", []),
                ("rating_score", None),
                ("rating_votes", 0),
                ("age_rating", ""),
                ("external_ids", {}),
                ("next_episode_no", None),
                ("airing_day_of_week", None),
            )
        },
        next_episode_at=_parse_moment(data.get("next_episode_at")),
    )


def _parse_moment(raw: Any) -> datetime | None:
    """Дата из снапшота задания. Битую отметку молча пропускаем: без неё тайтл
    просто останется без расписания, а вот исключение похоронило бы весь импорт."""
    if not raw:
        return None
    try:
        parsed = datetime.fromisoformat(str(raw))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


@retry_on_locked()
def _store_candidate(job_id: int, candidate: TitleCandidate) -> None:
    """Кладём распознанную карточку в базу вместе с работой.

    Между разбором и подтверждением проходит время, за которое контейнер может быть
    перезапущен, — а интерфейс в это время обещает сохранённый черновик.
    """
    with session_scope() as db:
        job = db.get(ImportJob, job_id)
        if job is not None:
            job.candidate_json = _candidate_to_dict(candidate)


def get_candidate(job_id: int) -> TitleCandidate | None:
    with session_scope() as db:
        job = db.get(ImportJob, job_id)
        data = job.candidate_json if job is not None else None
    return _candidate_from_dict(data) if data else None


# --------------------------------------------------------------------------------------
# шаг 3 — разбор серий
# --------------------------------------------------------------------------------------


@dataclass(slots=True)
class ParseCounters:
    found: int = 0
    duplicate: int = 0
    error: int = 0
    needs_review: int = 0


@register("import.parse_episodes")
async def parse_episodes_task(payload: dict[str, Any]) -> None:
    job_id = int(payload["job_id"])
    link_id = int(payload["link_id"])

    with session_scope() as db:
        job = db.get(ImportJob, job_id)
        link = db.get(ImportJobLink, link_id)
        if job is None or link is None or job.status == "cancelled":
            return
        job.status = "parsing"
        _set_step(db, job, "episodes", "active")
        link.status = "parsing"
        url = link.url
        anime_id = job.anime_id
        episodes_total = job.episodes_expected
        site_id = link.site_id

    emit(job_id, "step_changed", code="episodes_started")

    candidate = get_candidate(job_id)
    started = time.monotonic()
    counters = ParseCounters()
    processed = 0

    with session_scope() as db:
        existing_keys = load_existing_keys(db, anime_id) if anime_id else {}
        site_name = ""
        if site_id:
            site = db.get(SourceSite, site_id)
            site_name = site.name if site else ""
    seen_keys: set[tuple[int, str, int, int]] = set()

    async with SafeAsyncClient() as client:
        registry = AdapterRegistry(client)
        adapter = registry.for_url(url)

        try:
            async for episode in adapter.fetch_episodes(url, candidate):
                decision = classify(
                    episode,
                    existing_keys=existing_keys,
                    seen_keys=seen_keys,
                    episodes_total=episodes_total,
                )
                seen_keys.add(episode.key)
                processed += 1

                if decision.outcome == Outcome.FOUND:
                    counters.found += 1
                elif decision.outcome == Outcome.DUPLICATE:
                    counters.duplicate += 1
                elif decision.outcome == Outcome.ERROR:
                    counters.error += 1
                else:
                    counters.needs_review += 1

                _save_job_episode(job_id, link_id, decision, site_id, site_name)

                emit(
                    job_id,
                    "episode",
                    code=f"episode_{decision.outcome.value}",
                    level="warn" if decision.outcome in (Outcome.ERROR, Outcome.NEEDS_REVIEW) else "info",
                    number=episode.number,
                    title=episode.title,
                    message=decision.message,
                )

                if processed % PROGRESS_EVERY == 0:
                    _update_progress(job_id, counters, processed, started)
        except Exception as exc:  # noqa: BLE001
            log.exception("разбор серий сорвался")
            emit(
                job_id,
                "error",
                code="parse_failed",
                level="error",
                message=f"Разбор прерван: {exc.__class__.__name__}",
            )

    _update_progress(job_id, counters, processed, started)
    _finish_parsing(job_id, link_id, counters, processed)


@retry_on_locked()
def _save_job_episode(
    job_id: int, link_id: int, decision, site_id: int | None, site_name: str  # noqa: ANN001
) -> None:
    episode = decision.episode
    with session_scope() as db:
        exists = db.scalar(
            select(ImportJobEpisode.id).where(
                ImportJobEpisode.job_id == job_id,
                ImportJobEpisode.link_id == link_id,
                ImportJobEpisode.season_no == episode.season,
                ImportJobEpisode.category == episode.category,
                ImportJobEpisode.number == episode.number,
                ImportJobEpisode.sub_number == episode.sub_number,
            )
        )
        if exists:
            return

        db.add(
            ImportJobEpisode(
                job_id=job_id,
                link_id=link_id,
                season_no=episode.season,
                number=episode.number,
                sub_number=episode.sub_number,
                category=episode.category,
                title=clean_title(episode.title),
                source_labels=site_name,
                site_ids_json=[site_id] if site_id else [],
                duration_sec=episode.duration_sec,
                aired_at=episode.aired_at,
                status=decision.outcome.value,
                error_message=clean_log(decision.message),
                matched_episode_id=decision.matched_episode_id,
                page_url=episode.page_url,
                embed_url=episode.embed_url,
                quality=quality_from_label(episode.quality_max),
                audio_label=episode.audio_label,
                streams_json=[
                    {"url": s.url, "quality": s.quality, "kind": s.kind} for s in episode.streams
                ],
                tracks_json=[
                    {
                        "kind": t.kind,
                        "label": t.label,
                        "lang": t.lang,
                        "url": t.url,
                        "format": t.format,
                        "is_default": t.is_default,
                    }
                    for t in episode.tracks
                ],
                intro_start_sec=episode.opening[0] if episode.opening else None,
                intro_end_sec=episode.opening[1] if episode.opening else None,
                outro_start_sec=episode.ending[0] if episode.ending else None,
                outro_end_sec=episode.ending[1] if episode.ending else None,
                # Выбраны и новые серии, и уже известные библиотеке: по второй
                # серия не заведётся заново, но к ней подключится зеркало этого
                # источника — ради того сюда и приносят вторую ссылку на тот же
                # тайтл. Счётчик «+N добавится» по-прежнему считает только новые.
                selected=1 if decision.outcome in (Outcome.FOUND, Outcome.DUPLICATE) else 0,
            )
        )


@retry_on_locked()
def _update_progress(
    job_id: int, counters: ParseCounters, processed: int, started: float
) -> None:
    with session_scope() as db:
        job = db.get(ImportJob, job_id)
        if job is None:
            return
        job.episodes_processed = processed
        job.found_count = counters.found
        job.duplicate_count = counters.duplicate
        job.error_count = counters.error
        job.needs_review_count = counters.needs_review

        total = job.episodes_expected or processed or 1
        job.progress_pct = min(99, int(processed / total * 100)) if processed < total else 99

        elapsed = time.monotonic() - started
        if processed and processed < total:
            per_item = elapsed / processed
            job.eta_sec = int(per_item * (total - processed))

    emit(
        job_id,
        "counters",
        found=counters.found,
        duplicates=counters.duplicate,
        errors=counters.error,
        needs_review=counters.needs_review,
        processed=processed,
    )


@retry_on_locked()
def _finish_parsing(
    job_id: int, link_id: int, counters: ParseCounters, processed: int
) -> None:
    with session_scope() as db:
        job = db.get(ImportJob, job_id)
        link = db.get(ImportJobLink, link_id)
        if job is None:
            return
        if link is not None:
            link.status = "done"
            link.episodes_listed = processed
        # сессия работает без автосброса: без flush следующий запрос увидел бы
        # прежний статус ссылки и решил, что разбор ещё идёт
        db.flush()

        pending = db.scalar(
            select(func.count())
            .select_from(ImportJobLink)
            .where(
                ImportJobLink.job_id == job_id,
                ImportJobLink.status.in_(("pending", "validating", "valid", "parsing")),
            )
        )
        if pending:
            return

        selected = (
            db.scalar(
                select(func.count())
                .select_from(ImportJobEpisode)
                .where(ImportJobEpisode.job_id == job_id, ImportJobEpisode.selected == 1)
            )
            or 0
        )

        # «Добавится» — только новые серии. Выбранных бывает больше: среди них те, что
        # библиотеке уже известны и принесут лишь зеркало нового источника, а размер
        # библиотеки не изменят.
        will_add = (
            db.scalar(
                select(func.count())
                .select_from(ImportJobEpisode)
                .where(
                    ImportJobEpisode.job_id == job_id,
                    ImportJobEpisode.selected == 1,
                    ImportJobEpisode.status == "found",
                )
            )
            or 0
        )

        job.selected_count = selected
        job.will_add_count = will_add
        job.will_total_count = job.existing_episodes_count + will_add
        job.progress_pct = 100
        job.eta_sec = 0
        job.status = "awaiting_confirm"
        _set_step(db, job, "confirm", "active")
        states = dict(job.step_states_json or {})
        states["episodes"] = "done"
        job.step_states_json = states
        job.draft_saved_at = utcnow()

        decisions = [
            DedupDecision(
                episode=EpisodeRef(
                    number=row.number,
                    sub_number=row.sub_number,
                    season=row.season_no,
                    category=row.category,
                    title=row.title,
                    streams=[
                        StreamRef(url=s.get("url", ""), quality=s.get("quality", ""))
                        for s in (row.streams_json or [])
                    ],
                ),
                outcome=Outcome(row.status),
            )
            for row in db.scalars(
                select(ImportJobEpisode).where(ImportJobEpisode.job_id == job_id)
            ).all()
        ]
        report = build_report(decisions, episodes_total=job.episodes_expected)
        job.integrity_report_json = report.to_dict()
        job.integrity_ok = 1 if report.ok else 0

        will_add = job.will_add_count
        existing = job.existing_episodes_count
        will_total = job.will_total_count

    emit(
        job_id,
        "summary",
        code="awaiting_confirm",
        will_add=will_add,
        existing=existing,
        will_total=will_total,
        found=counters.found,
        duplicates=counters.duplicate,
        errors=counters.error,
        needs_review=counters.needs_review,
    )

    if not processed:
        # частый случай: ссылка на справочник вроде AniList или MyAnimeList —
        # тайтл он опознаёт, а списка серий у него нет вовсе
        _explain_empty_result(job_id)


@retry_on_locked()
def _explain_empty_result(job_id: int) -> None:
    with session_scope() as db:
        job = db.get(ImportJob, job_id)
        if job is None:
            return
        site = db.get(SourceSite, job.detected_site_id) if job.detected_site_id else None
        gives_episodes = bool(site and site.provides_episodes)
        site_name = site.name if site else "Этот сайт"

    message = (
        f"{site_name} не отдаёт список серий — он полезен как источник описания и обложки. "
        "Добавьте ещё одну ссылку на сайт, где выложены сами серии."
        if not gives_episodes
        else "На странице не нашлось списка серий. Проверьте, что ссылка ведёт на страницу тайтла, "
        "а не на отдельную серию или раздел каталога."
    )
    emit(job_id, "log", code="no_episodes_found", level="warn", message=message)


# --------------------------------------------------------------------------------------
# шаг 4 — применение
# --------------------------------------------------------------------------------------


@register("import.apply")
async def apply_task(payload: dict[str, Any]) -> None:
    job_id = int(payload["job_id"])
    add_to_list = payload.get("add_to_list")

    with session_scope() as db:
        job = db.get(ImportJob, job_id)
        if job is None or job.status not in ("awaiting_confirm", "applying"):
            return
        job.status = "applying"

    try:
        result = _apply_now(job_id, add_to_list)
    except Exception as exc:  # noqa: BLE001
        log.exception("применение импорта сорвалось")
        _fail_job(job_id, "apply_failed", f"Не удалось сохранить: {exc.__class__.__name__}")
        emit(job_id, "error", code="apply_failed", level="error", message=str(exc)[:200])
        return

    emit(job_id, "done", code="completed", **result)

    # счётчики фильтров каталога иначе останутся нулевыми до ночной пересборки,
    # а импортированный тайтл уже должен в них попасть
    from app.workers.tasks.facets_rebuild import schedule as schedule_facets

    schedule_facets(delay_sec=5)

    # кадры для превью: к первому открытию тайтла список серий уже с картинками
    from app.workers.tasks.previews import request_anime_previews

    if result.get("anime_id"):
        request_anime_previews(int(result["anime_id"]))

    # дату следующей серии импорт уже принёс, но в расписание она попадёт только
    # очередным часовым прогоном — а зритель ждёт её сразу после импорта
    from app.workers.tasks.schedule_refresh import enqueue_refresh

    enqueue_refresh(delay_sec=5)


@retry_on_locked()
def _apply_now(job_id: int, add_to_list: str | None) -> dict[str, int]:
    """Одна короткая транзакция: тайтл, серии, зеркала, источник и список пользователя."""
    with session_scope() as db:
        job = db.get(ImportJob, job_id)
        if job is None:
            return {}

        candidate = get_candidate(job_id)
        anime = db.get(Anime, job.anime_id) if job.anime_id else None
        if anime is None and candidate is None:
            raise RuntimeError("карточка тайтла потеряна, повторите разбор")

        if candidate is not None:
            # тот же вызов и создаёт тайтл, и дополняет существующий, не затирая заполненное
            anime = _upsert_from_candidate(
                db, candidate, anime_id=anime.id if anime else None, user_id=job.user_id
            )
            job.anime_id = anime.id

        primary_link = db.scalar(
            select(ImportJobLink).where(
                ImportJobLink.job_id == job_id, ImportJobLink.is_primary == 1
            )
        )

        rows = db.scalars(
            select(ImportJobEpisode).where(
                ImportJobEpisode.job_id == job_id,
                ImportJobEpisode.selected == 1,
                ImportJobEpisode.status.in_(("found", "duplicate")),
            )
        ).all()

        added = 0
        mirrors_added = 0
        sources_cache: dict[int, AnimeSource] = {}

        for row in rows:
            link = db.get(ImportJobLink, row.link_id)
            site_ids = row.site_ids_json or []
            site_id = (site_ids[0] if site_ids else None) or (link.site_id if link else None)
            if site_id is None:
                continue

            source = sources_cache.get(site_id)
            if source is None:
                source = _upsert_anime_source(
                    db,
                    anime_id=anime.id,
                    site_id=site_id,
                    url=(link.url if link else ""),
                    user_id=job.user_id,
                )
                sources_cache[site_id] = source

            episode = db.scalar(
                select(Episode).where(
                    Episode.anime_id == anime.id,
                    Episode.season_no == row.season_no,
                    Episode.category == row.category,
                    Episode.number == row.number,
                    Episode.sub_number == row.sub_number,
                )
            )
            if episode is None:
                episode = Episode(
                    anime_id=anime.id,
                    season_no=row.season_no,
                    number=row.number,
                    sub_number=row.sub_number,
                    category=row.category,
                    title_ru=row.title,
                    duration_sec=row.duration_sec,
                    aired_at=row.aired_at,
                    status="published" if row.status == "found" else "needs_review",
                )
                db.add(episode)
                db.flush()
                added += 1
                db.add(
                    EpisodeEvent(anime_id=anime.id, episode_id=episode.id, kind="new_episode")
                )
            else:
                if not episode.title_ru and row.title:
                    episode.title_ru = row.title
                if not episode.duration_sec and row.duration_sec:
                    episode.duration_sec = row.duration_sec

            _store_skips(db, episode, row, site_id=site_id)

            if _upsert_episode_source(db, episode, source, row):
                mirrors_added += 1

        # Сайт, давший название, описание и обложку, тоже подключается к тайтлу — просто
        # ролью «метаданные». Иначе в карточке не видно, откуда взялось описание, а
        # источник, ради которого ссылку и принесли, нигде не значится.
        for link in db.scalars(
            select(ImportJobLink).where(ImportJobLink.job_id == job_id)
        ).all():
            if link.site_id is None or link.site_id in sources_cache or not link.url:
                continue
            if link.status != "done":
                continue
            _upsert_anime_source(
                db,
                anime_id=anime.id,
                site_id=link.site_id,
                url=link.url,
                user_id=job.user_id,
                role="metadata",
            )

        anime_service.recount(db, anime.id)

        if add_to_list and job.user_id:
            _ensure_list_entry(db, job.user_id, anime.id, add_to_list)

        job.status = "completed"
        job.finished_at = utcnow()
        job.progress_pct = 100
        states = dict(job.step_states_json or {})
        states["confirm"] = "done"
        job.step_states_json = states

        # Ставить фоновую задачу отсюда нельзя: постановка открывает ВТОРОЕ соединение,
        # которое будет ждать блокировку записи, удерживаемую этой же транзакцией.
        # Пересборка счётчиков каталога запускается после выхода из транзакции.

        return {
            "anime_id": anime.id,
            "added": added,
            "mirrors": mirrors_added,
            "skipped": len(rows) - added,
            "total": db.scalar(
                select(func.count()).select_from(Episode).where(Episode.anime_id == anime.id)
            )
            or 0,
        }


def _upsert_from_candidate(
    db: Session, candidate: TitleCandidate, *, anime_id: int | None, user_id: int | None
) -> Anime:
    """Разворачивает распознанную карточку в аргументы службы каталога."""
    return anime_service.upsert_anime(
        db,
        anime_id=anime_id,
        title_ru=candidate.title_ru,
        title_romaji=candidate.title_romaji,
        title_en=candidate.title_en,
        title_native=candidate.title_native,
        kind=candidate.kind,
        status=candidate.status,
        season_year=candidate.year,
        season_code=candidate.season_code or None,
        episodes_total=candidate.episodes_total or None,
        episodes_aired=candidate.episodes_aired or None,
        duration_min=candidate.duration_min,
        description=candidate.description,
        poster_url=candidate.poster_url,
        poster_source_slug=candidate.source.site_slug,
        rating_score=candidate.rating_score,
        rating_votes=candidate.rating_votes or None,
        age_rating=candidate.age_rating,
        studios=candidate.studios,
        genres=candidate.genres,
        synonyms=candidate.synonyms,
        external_ids=candidate.external_ids,
        next_episode_no=candidate.next_episode_no,
        next_episode_at=candidate.next_episode_at,
        created_by_user_id=user_id,
    )


def _upsert_anime_source(
    db: Session,
    *,
    anime_id: int,
    site_id: int,
    url: str,
    user_id: int | None,
    role: str = "both",
) -> AnimeSource:
    source = db.scalar(
        select(AnimeSource).where(AnimeSource.anime_id == anime_id, AnimeSource.url == url)
    )
    if source is None:
        source = AnimeSource(
            anime_id=anime_id,
            site_id=site_id,
            url=url,
            role=role,
            status="synced",
            last_synced_at=utcnow(),
            last_success_at=utcnow(),
            next_sync_at=utcnow() + timedelta(hours=3),
            added_by_user_id=user_id,
        )
        db.add(source)
        db.flush()
    else:
        source.status = "synced"
        source.last_synced_at = utcnow()
        source.last_success_at = utcnow()
        source.error_code = ""
        source.error_message = ""
        source.fail_count = 0
    return source


def _store_skips(
    db: Session, episode: Episode, row: ImportJobEpisode, *, site_id: int | None
) -> None:
    """Тайминги пропуска от источника. Подписаны сайтом: границы верны для его рипа, не вообще."""
    if row.intro_start_sec is None and row.outro_start_sec is None:
        return
    opening = (
        (row.intro_start_sec, row.intro_end_sec)
        if row.intro_start_sec is not None and row.intro_end_sec is not None
        else None
    )
    ending = (
        (row.outro_start_sec, row.outro_end_sec)
        if row.outro_start_sec is not None and row.outro_end_sec is not None
        else None
    )
    skips_service.store_from_source(
        db,
        episode.id,
        opening=opening,
        ending=ending,
        source_slug=skips_service.site_slug_of(db, site_id),
        ref_duration_sec=row.duration_sec or episode.duration_sec or 0,
    )


def _upsert_episode_source(
    db: Session, episode: Episode, source: AnimeSource, row: ImportJobEpisode
) -> bool:
    """Добавляет зеркало серии. Возвращает True, если зеркало новое."""
    external_key = row.page_url or f"{source.id}-{row.number}"
    existing = db.scalar(
        select(EpisodeSource).where(
            EpisodeSource.episode_id == episode.id,
            EpisodeSource.site_id == source.site_id,
            EpisodeSource.external_key == external_key,
        )
    )
    streams_existing = row.streams_json or []
    if existing is not None:
        # зеркало могло быть записано до того, как мы научились раскрывать его плеер:
        # повторный импорт той же ссылки — законный способ это исправить
        if not existing.is_playable and mirror_is_playable(streams_existing, row.embed_url):
            existing.is_playable = 1
            existing.priority = min(existing.priority, 10)
        return False

    streams = row.streams_json or []
    qualities = {s.get("quality", ""): s.get("url", "") for s in streams if s.get("url")}
    stream_kind = (streams[0].get("kind") if streams else "hls") or "hls"
    playable = mirror_is_playable(qualities, row.embed_url)

    mirror = EpisodeSource(
        episode_id=episode.id,
        anime_source_id=source.id,
        site_id=source.site_id,
        page_url=row.page_url,
        embed_url=row.embed_url,
        external_key=external_key,
        title_on_source=row.title,
        quality_max=row.quality or (max(qualities) if qualities else ""),
        qualities_json=qualities or None,
        audio_label=row.audio_label,
        audio_lang="ru" if row.audio_label else "",
        audio_kind="voiceover" if row.audio_label else "none",
        duration_sec=row.duration_sec,
        stream_kind=stream_kind,
        is_playable=1 if playable else 0,
        health="unknown",
        priority=10 if playable else 100,
        last_seen_at=utcnow(),
    )
    db.add(mirror)
    db.flush()

    for track in row.tracks_json or []:
        db.add(
            EpisodeSourceTrack(
                episode_source_id=mirror.id,
                kind=track.get("kind", "audio"),
                lang=track.get("lang", ""),
                label=track.get("label", ""),
                url=track.get("url", ""),
                format=track.get("format", "embedded"),
                is_default=1 if track.get("is_default") else 0,
                # формат ASS браузер не отображает, помечаем неподдерживаемым сразу
                is_supported=0 if track.get("format") == "ass" else 1,
            )
        )

    episode.mirrors_count = (
        db.scalar(
            select(func.count()).select_from(EpisodeSource).where(
                EpisodeSource.episode_id == episode.id
            )
        )
        or 1
    )
    source.episodes_found = (
        db.scalar(
            select(func.count(func.distinct(EpisodeSource.episode_id))).where(
                EpisodeSource.anime_source_id == source.id
            )
        )
        or 0
    )
    return True


def _ensure_list_entry(db: Session, user_id: int, anime_id: int, status: str) -> None:
    entry = db.scalar(
        select(UserAnimeList).where(
            UserAnimeList.user_id == user_id, UserAnimeList.anime_id == anime_id
        )
    )
    if entry is None:
        db.add(UserAnimeList(user_id=user_id, anime_id=anime_id, status=status))


# --------------------------------------------------------------------------------------
# вспомогательное
# --------------------------------------------------------------------------------------


def _site_by_slug(db: Session, slug: str) -> SourceSite | None:
    if not slug:
        return None
    return db.scalar(select(SourceSite).where(SourceSite.slug == slug))


@retry_on_locked()
def _fail_link(job_id: int, link_id: int, code: str, message: str) -> None:
    with session_scope() as db:
        link = db.get(ImportJobLink, link_id)
        if link is None:
            return
        link.status = "error"
        link.error_code = code
        link.error_message = clean_log(message)
    del job_id


@retry_on_locked()
def _fail_job(job_id: int, code: str, message: str) -> None:
    with session_scope() as db:
        job = db.get(ImportJob, job_id)
        if job is None:
            return
        job.status = "failed"
        job.error_code = code
        job.error_message = clean_log(message)
        job.finished_at = utcnow()
