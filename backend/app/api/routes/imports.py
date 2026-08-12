"""Импорт по ссылке — центральная функция продукта.

Шаги «ссылка → распознавание → эпизоды» доступны без входа: лендинг обещает
«без регистрации: вставьте адрес тайтла». Вход требуется только на сохранении,
и уже созданная гостевая работа привязывается к аккаунту после входа.
"""

from __future__ import annotations

import secrets
from datetime import timedelta
from typing import Any

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy import func, select
from starlette.concurrency import run_in_threadpool

from app.api.deps import (
    CsrfProtected,
    CurrentIdentity,
    CurrentUser,
    DbSession,
    ensure_anon_key,
    rate_limit,
)
from app.api.errors import ApiError
from app.config import settings
from app.db.types import utcnow
from app.models import (
    Anime,
    ImportJob,
    ImportJobCandidate,
    ImportJobEpisode,
    ImportJobEvent,
    ImportJobLink,
    SourceSite,
)
from app.net.client import SafeAsyncClient
from app.net.ssrf import BlockedUrl, validate_and_pin
from app.parsers.registry import AdapterRegistry
from app.schemas.importing import (
    AddLinkRequest,
    ConfirmRequest,
    CreateJobRequest,
    DetectRequest,
    DetectResponse,
    JobCandidateOut,
    JobEpisodeOut,
    JobEventOut,
    JobLinkOut,
    JobOut,
    MatchRequest,
    SelectOneRequest,
    SelectRequest,
)
from app.workers.queue import enqueue

router = APIRouter(prefix="/import", tags=["import"])

JOB_TTL = timedelta(hours=24)
EVENTS_LIMIT = 300

STATUS_LABELS = {
    "found": "найден",
    "duplicate": "дубликат",
    "error": "ошибка",
    "needs_review": "нужна проверка",
}


# --------------------------------------------------------------------------------------
# распознавание ссылки без создания работы
# --------------------------------------------------------------------------------------


def _check_url(raw: str) -> str:
    """Полная проверка пользовательской ссылки: форма плюс результат резолва.

    Проверять только форму адреса недостаточно: `http://127.0.0.1/` и `http://10.0.0.1/`
    синтаксически безупречны. Отказ должен приходить сразу, а не после того, как задача
    упрётся в защиту на уровне HTTP-клиента.
    """
    try:
        return str(validate_and_pin(raw).url)
    except BlockedUrl as exc:
        raise ApiError(400, exc.code, exc.message, fields={"url": exc.message}) from exc


@router.post("/detect")
async def detect(payload: DetectRequest, db: DbSession, _csrf: CsrfProtected = None) -> DetectResponse:
    # резолв обращается к DNS и блокирует поток, поэтому уводим его из цикла событий
    url = await run_in_threadpool(_check_url, payload.url)

    async with SafeAsyncClient() as client:
        registry = AdapterRegistry(client)
        adapter = registry.for_url(url)

    site = None
    if adapter.site_slug:
        site = db.scalar(select(SourceSite).where(SourceSite.slug == adapter.site_slug))

    return DetectResponse(
        site=_site_dict(site) if site else None,
        url_kind="title",
        normalized_url=url,
        supported=site is not None and site.support_level in ("api", "profile"),
        support_level=site.support_level if site else "generic",
        message=(
            f"{site.name} · определён"
            if site
            else "Сайт незнаком — попробуем разобрать страницу универсальным способом"
        ),
    )


@router.get("/sites")
def sites(db: DbSession) -> dict:
    rows = db.scalars(select(SourceSite).order_by(SourceSite.name)).all()
    supported = [s for s in rows if s.support_level in ("api", "profile")]
    return {
        "items": [_site_dict(s) for s in rows],
        "total": len(rows),
        "supported_count": len(supported),
    }


# --------------------------------------------------------------------------------------
# работа импорта
# --------------------------------------------------------------------------------------


@router.post("/jobs", status_code=status.HTTP_202_ACCEPTED)
def create_job(
    payload: CreateJobRequest,
    request: Request,
    response: Response,
    db: DbSession,
    identity: CurrentIdentity,
    _csrf: CsrfProtected = None,
    _limit: None = Depends(rate_limit("import_user", per_user=True)),
) -> JobOut:
    if not settings.import_enabled:
        raise ApiError(503, "import_disabled", "Импорт временно отключён")

    urls = [u for u in ([payload.url] if payload.url else []) + (payload.urls or []) if u]
    if not urls:
        raise ApiError(422, "no_url", "Укажите ссылку на страницу тайтла", fields={"url": "Обязательное поле"})

    normalized = [_check_url(raw) for raw in urls[:5]]

    anon_key = "" if identity.user else ensure_anon_key(request, response)

    job = ImportJob(
        public_id=secrets.token_urlsafe(9),
        user_id=identity.user.id if identity.user else None,
        anon_key=anon_key,
        status="validating",
        current_step="link",
        step_states_json={"link": "active"},
        anime_id=payload.anime_id,
        target_mode="existing" if payload.anime_id else "new",
        expires_at=utcnow() + JOB_TTL,
    )
    db.add(job)
    db.flush()

    first_link_id: int | None = None
    for index, url in enumerate(normalized):
        link = ImportJobLink(
            job_id=job.id, url=url, is_primary=1 if index == 0 else 0, status="pending"
        )
        db.add(link)
        db.flush()
        if index == 0:
            first_link_id = link.id

    db.commit()

    enqueue("import.validate_link", {"job_id": job.id, "link_id": first_link_id}, priority=10)
    for link in db.scalars(
        select(ImportJobLink).where(ImportJobLink.job_id == job.id, ImportJobLink.is_primary == 0)
    ).all():
        enqueue("import.validate_link", {"job_id": job.id, "link_id": link.id}, priority=20)

    response.status_code = status.HTTP_202_ACCEPTED
    return _job_out(db, job, identity, after_seq=0)


@router.get("/jobs/{public_id}")
def get_job(
    public_id: str,
    db: DbSession,
    identity: CurrentIdentity,
    after_seq: int = 0,
) -> JobOut:
    """Единственный канал состояния: интерфейс дочитывает события по номеру."""
    job = _require_job(db, public_id, identity)
    return _job_out(db, job, identity, after_seq=after_seq)


@router.get("/jobs/{public_id}/episodes")
def job_episodes(
    public_id: str,
    db: DbSession,
    identity: CurrentIdentity,
    filter: str = "all",
    page: int = 1,
    per_page: int = 50,
) -> dict:
    job = _require_job(db, public_id, identity)

    query = select(ImportJobEpisode).where(ImportJobEpisode.job_id == job.id)
    if filter == "new":
        query = query.where(ImportJobEpisode.status == "found")
    elif filter == "duplicates":
        query = query.where(ImportJobEpisode.status == "duplicate")
    elif filter == "errors":
        query = query.where(ImportJobEpisode.status == "error")
    elif filter == "needs_review":
        query = query.where(ImportJobEpisode.status == "needs_review")

    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.scalars(
        query.order_by(
            ImportJobEpisode.season_no, ImportJobEpisode.number, ImportJobEpisode.sub_number
        )
        .offset(max(0, (page - 1)) * per_page)
        .limit(min(per_page, 200))
    ).all()

    counts = dict(
        db.execute(
            select(ImportJobEpisode.status, func.count())
            .where(ImportJobEpisode.job_id == job.id)
            .group_by(ImportJobEpisode.status)
        ).all()
    )

    return {
        "items": [_episode_out(row) for row in rows],
        "total": total,
        "page": page,
        "per_page": per_page,
        "counts": {
            "all": sum(counts.values()),
            "new": counts.get("found", 0),
            "duplicates": counts.get("duplicate", 0),
            "errors": counts.get("error", 0),
            "needs_review": counts.get("needs_review", 0),
        },
    }


@router.patch("/jobs/{public_id}/episodes/{episode_id}")
def toggle_episode(
    public_id: str,
    episode_id: int,
    payload: SelectOneRequest,
    db: DbSession,
    identity: CurrentIdentity,
    _csrf: CsrfProtected = None,
) -> dict:
    job = _require_job(db, public_id, identity)
    row = db.get(ImportJobEpisode, episode_id)
    if row is None or row.job_id != job.id:
        raise ApiError(404, "not_found", "Серия не найдена в этом импорте")

    if payload.selected and row.status in ("error",):
        raise ApiError(422, "not_selectable", "Эту серию нельзя импортировать: нет рабочей ссылки")

    row.selected = 1 if payload.selected else 0
    _recount_selection(db, job)
    db.commit()
    return {"id": row.id, "selected": bool(row.selected), "selected_count": job.selected_count}


@router.post("/jobs/{public_id}/episodes/select")
def select_episodes(
    public_id: str,
    payload: SelectRequest,
    db: DbSession,
    identity: CurrentIdentity,
    _csrf: CsrfProtected = None,
) -> dict:
    job = _require_job(db, public_id, identity)
    rows = db.scalars(
        select(ImportJobEpisode).where(ImportJobEpisode.job_id == job.id)
    ).all()

    for row in rows:
        if payload.ids is not None:
            row.selected = 1 if row.id in payload.ids else 0
        elif payload.mode == "all":
            row.selected = 0 if row.status == "error" else 1
        elif payload.mode == "new":
            row.selected = 1 if row.status == "found" else 0
        else:
            row.selected = 0

    _recount_selection(db, job)
    db.commit()
    return {"selected_count": job.selected_count, "will_total": job.will_total_count}


@router.get("/jobs/{public_id}/candidates")
def job_candidates(public_id: str, db: DbSession, identity: CurrentIdentity) -> dict:
    job = _require_job(db, public_id, identity)
    rows = db.scalars(
        select(ImportJobCandidate)
        .where(ImportJobCandidate.job_id == job.id)
        .order_by(ImportJobCandidate.rank)
    ).all()
    return {"items": [_candidate_out(row) for row in rows]}


@router.post("/jobs/{public_id}/match")
def set_match(
    public_id: str,
    payload: MatchRequest,
    db: DbSession,
    identity: CurrentIdentity,
    _csrf: CsrfProtected = None,
) -> JobOut:
    job = _require_job(db, public_id, identity)

    anime_id = payload.anime_id
    if anime_id is None and payload.candidate_id is not None:
        candidate = db.get(ImportJobCandidate, payload.candidate_id)
        if candidate is None or candidate.job_id != job.id:
            raise ApiError(404, "not_found", "Вариант не найден")
        anime_id = candidate.anime_id

    if anime_id is None:
        raise ApiError(422, "no_target", "Укажите тайтл, к которому привязать серии")

    anime = db.get(Anime, anime_id)
    if anime is None:
        raise ApiError(404, "not_found", "Тайтл не найден")

    job.anime_id = anime.id
    job.target_mode = "existing"
    job.match_confidence = 1.0
    states = dict(job.step_states_json or {})
    states["recognize"] = "done"
    job.step_states_json = states

    for row in db.scalars(
        select(ImportJobCandidate).where(ImportJobCandidate.job_id == job.id)
    ).all():
        row.is_selected = 1 if row.anime_id == anime.id else 0

    db.commit()
    return _job_out(db, job, identity, after_seq=0)


@router.post("/jobs/{public_id}/links", status_code=status.HTTP_202_ACCEPTED)
def add_link(
    public_id: str,
    payload: AddLinkRequest,
    db: DbSession,
    identity: CurrentIdentity,
    _csrf: CsrfProtected = None,
) -> JobOut:
    job = _require_job(db, public_id, identity)
    url = _check_url(payload.url)

    existing = db.scalar(
        select(ImportJobLink).where(ImportJobLink.job_id == job.id, ImportJobLink.url == url)
    )
    if existing is not None:
        raise ApiError(409, "link_exists", "Эта ссылка уже добавлена в импорт")

    link = ImportJobLink(job_id=job.id, url=url, is_primary=0, status="pending")
    db.add(link)
    db.commit()

    enqueue("import.validate_link", {"job_id": job.id, "link_id": link.id}, priority=20)
    return _job_out(db, job, identity, after_seq=0)


@router.post("/jobs/{public_id}/links/{link_id}/retry", status_code=status.HTTP_202_ACCEPTED)
def retry_link(
    public_id: str,
    link_id: int,
    db: DbSession,
    identity: CurrentIdentity,
    _csrf: CsrfProtected = None,
) -> JobOut:
    job = _require_job(db, public_id, identity)
    link = db.get(ImportJobLink, link_id)
    if link is None or link.job_id != job.id:
        raise ApiError(404, "not_found", "Ссылка не найдена")

    link.status = "pending"
    link.retry_count += 1
    link.error_code = ""
    link.error_message = ""
    db.commit()

    enqueue("import.validate_link", {"job_id": job.id, "link_id": link.id}, priority=15)
    return _job_out(db, job, identity, after_seq=0)


@router.delete("/jobs/{public_id}/links/{link_id}")
def remove_link(
    public_id: str,
    link_id: int,
    db: DbSession,
    identity: CurrentIdentity,
    _csrf: CsrfProtected = None,
) -> dict:
    job = _require_job(db, public_id, identity)
    link = db.get(ImportJobLink, link_id)
    if link is None or link.job_id != job.id:
        raise ApiError(404, "not_found", "Ссылка не найдена")
    if link.is_primary:
        raise ApiError(422, "primary_link", "Основную ссылку убрать нельзя — отмените импорт")

    link.status = "removed"
    db.commit()
    return {"removed": link_id}


@router.get("/jobs/{public_id}/report")
def job_report(public_id: str, db: DbSession, identity: CurrentIdentity) -> dict:
    job = _require_job(db, public_id, identity)
    return {
        "integrity_ok": bool(job.integrity_ok),
        "report": job.integrity_report_json or {},
        "checked_at": job.updated_at,
    }


@router.post("/jobs/{public_id}/stop")
def stop_job(
    public_id: str,
    db: DbSession,
    identity: CurrentIdentity,
    _csrf: CsrfProtected = None,
) -> JobOut:
    """Останавливает разбор и переводит работу к подтверждению с тем, что успели найти."""
    job = _require_job(db, public_id, identity)
    if job.status in ("completed", "failed", "cancelled"):
        return _job_out(db, job, identity, after_seq=0)

    job.status = "awaiting_confirm"
    job.progress_pct = 100
    states = dict(job.step_states_json or {})
    states["episodes"] = "done"
    job.step_states_json = states
    job.current_step = "confirm"
    _recount_selection(db, job)
    db.commit()
    return _job_out(db, job, identity, after_seq=0)


@router.post("/jobs/{public_id}/claim")
def claim_job(
    public_id: str,
    request: Request,
    db: DbSession,
    user: CurrentUser,
    identity: CurrentIdentity,
    _csrf: CsrfProtected = None,
) -> JobOut:
    """Привязывает гостевую работу к аккаунту после входа."""
    job = db.scalar(select(ImportJob).where(ImportJob.public_id == public_id))
    if job is None:
        raise ApiError(404, "not_found", "Импорт не найден")
    if job.user_id and job.user_id != user.id:
        raise ApiError(403, "forbidden", "Этот импорт принадлежит другому пользователю")

    anon_key = request.cookies.get("ah_anon", "")
    if job.user_id is None and job.anon_key and job.anon_key != anon_key:
        raise ApiError(403, "forbidden", "Не удалось подтвердить владение импортом")

    job.user_id = user.id
    job.anon_key = ""
    db.commit()
    return _job_out(db, job, identity, after_seq=0)


@router.post("/jobs/{public_id}/confirm", status_code=status.HTTP_202_ACCEPTED)
def confirm_job(
    public_id: str,
    payload: ConfirmRequest,
    db: DbSession,
    identity: CurrentIdentity,
    _csrf: CsrfProtected = None,
) -> dict:
    job = _require_job(db, public_id, identity)

    if identity.user is None:
        # гостю показываем предложение войти, не теряя проделанную работу
        raise ApiError(
            401,
            "login_required",
            "Войдите, чтобы сохранить найденные серии",
            extra={"job_public_id": job.public_id},
        )

    if job.user_id is None:
        job.user_id = identity.user.id
        job.anon_key = ""

    if job.status not in ("awaiting_confirm", "parsing"):
        raise ApiError(422, "not_ready", "Импорт ещё не готов к подтверждению")

    _recount_selection(db, job)
    if not job.selected_count:
        raise ApiError(422, "nothing_selected", "Не выбрано ни одной серии для импорта")

    job.status = "applying"
    db.commit()

    enqueue(
        "import.apply",
        {"job_id": job.id, "add_to_list": payload.add_to_list},
        priority=5,
        dedup_key=f"apply-{job.id}",
    )
    return {
        "status": "applying",
        "public_id": job.public_id,
        "will_add": job.will_add_count,
        "will_total": job.will_total_count,
    }


@router.post("/jobs/{public_id}/cancel", status_code=status.HTTP_204_NO_CONTENT)
def cancel_job(
    public_id: str,
    response: Response,
    db: DbSession,
    identity: CurrentIdentity,
    _csrf: CsrfProtected = None,
) -> Response:
    job = _require_job(db, public_id, identity)
    job.status = "cancelled"
    job.finished_at = utcnow()
    db.commit()
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


# --------------------------------------------------------------------------------------
# вспомогательное
# --------------------------------------------------------------------------------------


def _require_job(db: DbSession, public_id: str, identity: CurrentIdentity) -> ImportJob:
    job = db.scalar(select(ImportJob).where(ImportJob.public_id == public_id))
    if job is None:
        raise ApiError(404, "not_found", "Импорт не найден или устарел")

    if job.user_id is not None:
        if identity.user is None or identity.user.id != job.user_id:
            raise ApiError(403, "forbidden", "Этот импорт принадлежит другому пользователю")
    return job


def _recount_selection(db: DbSession, job: ImportJob) -> None:
    job.selected_count = (
        db.scalar(
            select(func.count())
            .select_from(ImportJobEpisode)
            .where(ImportJobEpisode.job_id == job.id, ImportJobEpisode.selected == 1)
        )
        or 0
    )
    job.will_add_count = (
        db.scalar(
            select(func.count())
            .select_from(ImportJobEpisode)
            .where(
                ImportJobEpisode.job_id == job.id,
                ImportJobEpisode.selected == 1,
                ImportJobEpisode.status == "found",
            )
        )
        or 0
    )
    job.will_total_count = job.existing_episodes_count + job.will_add_count


def _site_dict(site: SourceSite) -> dict[str, Any]:
    return {
        "slug": site.slug,
        "name": site.name,
        "domain": site.domain,
        "logo_letter": site.logo_letter or site.name[:1].upper(),
        "accent_color": site.accent_color,
        "support_level": site.support_level,
        "provides_video": bool(site.provides_video),
    }


def _episode_out(row: ImportJobEpisode) -> JobEpisodeOut:
    return JobEpisodeOut(
        id=row.id,
        number=row.number,
        sub_number=row.sub_number,
        season_no=row.season_no,
        category=row.category,
        display_number=(
            f"{row.number:02d}" if not row.sub_number else f"{row.number}.{row.sub_number}"
        ),
        title=row.title,
        source_labels=row.source_labels,
        duration_sec=row.duration_sec,
        aired_at=row.aired_at,
        status=row.status,
        status_label=STATUS_LABELS.get(row.status, row.status),
        error_message=row.error_message,
        quality=row.quality,
        selected=bool(row.selected),
    )


def _candidate_out(row: ImportJobCandidate) -> JobCandidateOut:
    return JobCandidateOut(
        id=row.id,
        anime_id=row.anime_id,
        title=row.title,
        year=row.year,
        kind=row.kind,
        episodes_total=row.episodes_total,
        poster_url=row.poster_url,
        confidence_pct=int(round((row.confidence or 0) * 100)),
        is_selected=bool(row.is_selected),
    )


def _job_out(db: DbSession, job: ImportJob, identity: CurrentIdentity, *, after_seq: int) -> JobOut:
    links = db.scalars(
        select(ImportJobLink)
        .where(ImportJobLink.job_id == job.id, ImportJobLink.status != "removed")
        .order_by(ImportJobLink.is_primary.desc(), ImportJobLink.id)
    ).all()

    candidates = db.scalars(
        select(ImportJobCandidate)
        .where(ImportJobCandidate.job_id == job.id)
        .order_by(ImportJobCandidate.rank)
    ).all()

    events = db.scalars(
        select(ImportJobEvent)
        .where(ImportJobEvent.job_id == job.id, ImportJobEvent.seq > after_seq)
        .order_by(ImportJobEvent.seq)
        .limit(EVENTS_LIMIT)
    ).all()

    site = db.get(SourceSite, job.detected_site_id) if job.detected_site_id else None
    anime = db.get(Anime, job.anime_id) if job.anime_id else None

    return JobOut(
        public_id=job.public_id,
        status=job.status,
        current_step=job.current_step,
        step_states=job.step_states_json or {},
        progress_pct=job.progress_pct,
        eta_sec=job.eta_sec,
        episodes_expected=job.episodes_expected,
        episodes_processed=job.episodes_processed,
        pages_done=job.pages_done,
        pages_total=job.pages_total,
        found_count=job.found_count,
        duplicate_count=job.duplicate_count,
        error_count=job.error_count,
        needs_review_count=job.needs_review_count,
        selected_count=job.selected_count,
        existing_episodes_count=job.existing_episodes_count,
        will_add_count=job.will_add_count,
        will_total_count=job.will_total_count,
        integrity_ok=bool(job.integrity_ok),
        integrity_report=job.integrity_report_json,
        match_confidence_pct=(
            int(round(job.match_confidence * 100)) if job.match_confidence is not None else None
        ),
        anime_id=job.anime_id,
        anime_title=anime.display_title if anime else "",
        # постер распознанного тайтла: у нового тайтла карточки в базе ещё нет
        candidate_poster_url=(
            (job.candidate_json or {}).get("poster_url", "")
            if job.candidate_json
            else (anime.poster_url if anime else "")
        ),
        target_mode=job.target_mode,
        detected_site=_site_dict(site) if site else None,
        error_code=job.error_code,
        error_message=job.error_message,
        draft_saved_at=job.draft_saved_at,
        created_at=job.created_at,
        is_owner=bool(identity.user and job.user_id == identity.user.id),
        requires_login=job.user_id is None,
        links=[
            JobLinkOut(
                id=link.id,
                url=link.url,
                site_name=link.detected_site_name,
                is_primary=bool(link.is_primary),
                status=link.status,
                note=link.validation_note,
                error_code=link.error_code,
                error_message=link.error_message,
                episodes_listed=link.episodes_listed,
                actions=["retry", "remove"] if link.status == "error" and not link.is_primary else
                (["retry"] if link.status == "error" else []),
            )
            for link in links
        ],
        candidates=[_candidate_out(c) for c in candidates],
        events=[
            JobEventOut(
                seq=event.seq,
                ts=event.ts,
                level=event.level,
                event=event.event,
                code=event.code,
                params=event.params_json or {},
            )
            for event in events
        ],
        last_event_seq=job.last_event_seq,
    )
