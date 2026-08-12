"""Серия и её зеркала: всё, из чего собран экран плеера.

Главное обещание модели данных здесь и держится: прогресс привязан к канонической
серии, а не к зеркалу, поэтому смена озвучки или сайта не теряет позицию просмотра.
Роль зеркала (Выбран / Резерв / Медленно / Недоступен) — вычисляемая величина,
а не колонка: она зависит от свежих замеров и от того, какое зеркало выбрано сейчас.
"""

from __future__ import annotations

import logging

from urllib.parse import quote

from fastapi import APIRouter, Depends, Path, Query, Request
from fastapi.responses import FileResponse, RedirectResponse, Response
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.api.deps import CsrfProtected, CurrentUser, DbSession, OptionalUser, rate_limit
from app.api.errors import ApiError
from app.config import settings
from app.db.types import utcnow
from app.media import preview
from app.models import (
    Anime,
    Episode,
    EpisodeSource,
    User,
    UserAnimeList,
    WatchProgress,
)
from app.resolvers.base import (
    ResolvedStreamData,
    is_safe_url,
    quality_label,
    quality_table,
    quality_value,
)
from app.resolvers.registry import resolve_stream
from app.schemas.episode import (
    AnimeRefOut,
    AudioOptionOut,
    EpisodeDetailOut,
    EpisodeRefOut,
    MirrorOut,
    MirrorReportOut,
    MirrorsOut,
    NextEpisodeOut,
    NextEpisodesOut,
    ProgressOut,
    SiteRefOut,
    SkipMarkIn,
    SkipSegmentOut,
    SkipsOut,
    SubtitleOptionOut,
)
from app.schemas.stream import StreamTicketOut, SubtitleTrackOut
from app.services import skips_service
from app.stream import health
from app.stream.context import ContextFactory, host_of, revoke_for_source
from app.stream.proxy import ensure_proxy_enabled, get_client
from app.workers.tasks import previews

log = logging.getLogger(__name__)

router = APIRouter(prefix="/episodes", tags=["episodes"])

ROLE_LABELS = {
    "selected": "Выбран",
    "fallback": "Резерв",
    "slow": "Медленно",
    "unavailable": "Недоступен",
}
BLOCK_LABELS = {
    "geo": "гео-блок",
    "geo_blocked": "гео-блок",
    "drm": "DRM",
    "user_report": "жалоба",
}
NEXT_LIMIT_DEFAULT = 8
AUTOPLAY_DELAY_SEC = 10
# длина заставки, когда вторую границу отметки взять неоткуда: полторы минуты — типичный опенинг
TYPICAL_SKIP_SEC = 90


# --- вспомогательные выборки -------------------------------------------------


def _episode_or_404(db: Session, episode_id: int) -> Episode:
    episode = db.get(Episode, episode_id)
    if episode is None:
        raise ApiError(404, "episode_not_found", "Серия не найдена")
    return episode


def _episode_title(episode: Episode) -> str:
    return episode.title_ru or episode.title_romaji or episode.title_en


def _mirrors(db: Session, episode_id: int) -> list[EpisodeSource]:
    return list(
        db.scalars(
            select(EpisodeSource)
            .options(joinedload(EpisodeSource.site), selectinload(EpisodeSource.tracks))
            .where(EpisodeSource.episode_id == episode_id)
            .order_by(EpisodeSource.priority, EpisodeSource.id)
        )
        .unique()
        .all()
    )


def _progress(db: Session, user: User | None, episode_id: int) -> WatchProgress | None:
    if user is None:
        return None
    return db.scalars(
        select(WatchProgress).where(
            WatchProgress.user_id == user.id, WatchProgress.episode_id == episode_id
        )
    ).first()


def _neighbour(db: Session, episode: Episode, *, forward: bool) -> Episode | None:
    """Соседняя серия в порядке (сезон, номер, подномер) внутри той же категории."""
    if forward:
        condition = or_(
            Episode.season_no > episode.season_no,
            and_(Episode.season_no == episode.season_no, Episode.number > episode.number),
            and_(
                Episode.season_no == episode.season_no,
                Episode.number == episode.number,
                Episode.sub_number > episode.sub_number,
            ),
        )
        order = (Episode.season_no, Episode.number, Episode.sub_number)
    else:
        condition = or_(
            Episode.season_no < episode.season_no,
            and_(Episode.season_no == episode.season_no, Episode.number < episode.number),
            and_(
                Episode.season_no == episode.season_no,
                Episode.number == episode.number,
                Episode.sub_number < episode.sub_number,
            ),
        )
        order = (Episode.season_no.desc(), Episode.number.desc(), Episode.sub_number.desc())

    return db.scalars(
        select(Episode)
        .where(
            Episode.anime_id == episode.anime_id,
            Episode.category == episode.category,
            Episode.id != episode.id,
            condition,
        )
        .order_by(*order)
        .limit(1)
    ).first()


# --- представление зеркал ----------------------------------------------------


def _is_available(mirror: EpisodeSource) -> bool:
    if not mirror.is_playable or mirror.health in ("unavailable", "geo_blocked"):
        return False
    site = mirror.site
    return not (site is not None and site.support_level == "drm_blocked")


def _sort_key(mirror: EpisodeSource) -> tuple:
    reliability, latency = health.effective(mirror)
    return (
        0 if _is_available(mirror) else 1,
        -(reliability if reliability is not None else 50.0),
        latency if latency is not None else 9_999,
        mirror.priority,
        mirror.id,
    )


def _role(mirror: EpisodeSource, *, selected_id: int | None) -> str:
    if not _is_available(mirror):
        return "unavailable"
    if mirror.id == selected_id:
        return "selected"
    reliability, latency = health.effective(mirror)
    if mirror.health == "slow":
        return "slow"
    if latency is not None and latency >= health.SLOW_LATENCY_MS:
        return "slow"
    if reliability is not None and reliability < health.LOW_RELIABILITY_PCT:
        return "slow"
    return "fallback"


def _stability_label(mirror: EpisodeSource) -> str:
    """«98% · 42 мс», «63% · гео-блок» либо прочерк, если замеров ещё нет."""
    reliability, latency = health.effective(mirror)
    left = f"{reliability:.0f}%" if reliability is not None else "—"
    if not _is_available(mirror):
        right = BLOCK_LABELS.get(mirror.block_reason or mirror.health, "недоступно")
    elif latency is not None:
        right = f"{latency} мс"
    else:
        right = "—"
    return f"{left} · {right}"


def _site_ref(mirror: EpisodeSource) -> SiteRefOut:
    site = mirror.site
    if site is None:
        return SiteRefOut(slug="", name="", domain="")
    return SiteRefOut(
        slug=site.slug,
        name=site.name,
        domain=site.domain,
        logo_letter=site.logo_letter or site.name[:1].upper(),
        accent_color=site.accent_color,
    )


def _qualities(mirror: EpisodeSource) -> list[str]:
    table = quality_table(mirror.qualities_json)
    return [quality_label(height) for height in sorted(table, reverse=True)]


def _mirror_out(mirror: EpisodeSource, *, selected_id: int | None) -> MirrorOut:
    reliability, latency = health.effective(mirror)
    role = _role(mirror, selected_id=selected_id)
    return MirrorOut(
        id=mirror.id,
        site=_site_ref(mirror),
        quality_max=mirror.quality_max,
        qualities=_qualities(mirror),
        audio_label=mirror.audio_label,
        audio_kind=mirror.audio_kind,
        audio_lang=mirror.audio_lang,
        reliability_pct=round(reliability, 1) if reliability is not None else None,
        latency_ms=latency,
        health=mirror.health,
        block_reason=mirror.block_reason,
        role=role,
        role_label=ROLE_LABELS[role],
        stability_label=_stability_label(mirror),
        is_playable=bool(mirror.is_playable),
        supports_range=bool(mirror.supports_range),
        report_count=mirror.report_count,
        filesize_bytes=mirror.filesize_bytes,
        filesize_is_estimate=bool(mirror.filesize_is_estimate),
        duration_sec=mirror.duration_sec,
        last_ok_at=mirror.last_ok_at,
    )


def _progress_out(progress: WatchProgress | None) -> ProgressOut | None:
    if progress is None:
        return None
    return ProgressOut(
        position_sec=progress.position_sec,
        duration_sec=progress.duration_sec,
        percent=progress.percent,
        is_watched=bool(progress.is_watched),
        audio_label=progress.audio_label,
        quality=progress.quality,
        last_mirror_id=progress.last_episode_source_id,
        updated_at=progress.updated_at,
    )


def _episode_ref(episode: Episode | None) -> EpisodeRefOut | None:
    if episode is None:
        return None
    return EpisodeRefOut(
        id=episode.id,
        season_no=episode.season_no,
        number=episode.number,
        display_number=episode.display_number,
        title=_episode_title(episode),
        duration_sec=episode.duration_sec,
        aired_at=episode.aired_at,
    )


# --- маршруты ----------------------------------------------------------------


@router.get("/{episode_id}")
def episode_detail(
    db: DbSession,
    user: OptionalUser,
    episode_id: int = Path(ge=1),
) -> EpisodeDetailOut:
    episode = _episode_or_404(db, episode_id)
    anime = db.get(Anime, episode.anime_id)
    if anime is None:
        raise ApiError(404, "anime_not_found", "Тайтл серии не найден")

    return EpisodeDetailOut(
        id=episode.id,
        anime=AnimeRefOut(
            id=anime.id,
            slug=anime.slug,
            title=anime.display_title,
            poster_url=anime.poster_url,
            episodes_total=anime.episodes_total,
            episodes_aired=anime.episodes_aired,
        ),
        season_no=episode.season_no,
        number=episode.number,
        sub_number=episode.sub_number,
        display_number=episode.display_number,
        category=episode.category,
        title=_episode_title(episode),
        description=episode.description,
        duration_sec=episode.duration_sec,
        aired_at=episode.aired_at,
        thumbnail_url=episode.thumbnail_url,
        # тайминги живут в episode_skips, у карточки же они остались тремя полями:
        # это вариант по умолчанию, без оглядки на то, какое зеркало сейчас играет
        **skips_service.projection(db, episode.id),
        mirrors_count=episode.mirrors_count,
        status=episode.status,
        meta_updated_at=episode.meta_updated_at,
        prev_episode=_episode_ref(_neighbour(db, episode, forward=False)),
        next_episode=_episode_ref(_neighbour(db, episode, forward=True)),
        progress=_progress_out(_progress(db, user, episode.id)),
    )


@router.get("/{episode_id}/preview.jpg", include_in_schema=False)
def episode_preview(db: DbSession, episode_id: int = Path(ge=1)) -> Response:
    """Превью серии одним адресом на нашем домене.

    Плееру нужна картинка, а не логика выбора: этот адрес сам решает, что показать —
    вырезанный из потока кадр, превью от источника или обложку тайтла. Пока кадра нет,
    он ставится в очередь, а ответ отдаётся с коротким сроком жизни, чтобы посчитанный
    кадр появился у пользователя со следующим открытием страницы.
    """
    episode = _episode_or_404(db, episode_id)

    path = preview.preview_path(episode_id)
    if path.is_file():
        return FileResponse(
            path,
            media_type="image/jpeg",
            headers={
                "Cache-Control": "public, max-age=604800",
                "Cross-Origin-Resource-Policy": "same-origin",
            },
        )

    previews.request_episode_preview(episode_id)

    anime = db.get(Anime, episode.anime_id)
    fallback = episode.thumbnail_url or (anime.poster_url if anime is not None else "")
    if fallback and is_safe_url(fallback):
        return RedirectResponse(
            f"/api/v1/img?u={quote(fallback, safe='')}",
            status_code=307,
            headers={"Cache-Control": "public, max-age=120"},
        )

    raise ApiError(404, "no_preview", "Для этой серии пока нет превью")


@router.get("/{episode_id}/mirrors")
def episode_mirrors(
    db: DbSession,
    user: OptionalUser,
    episode_id: int = Path(ge=1),
) -> MirrorsOut:
    """Таблица «Источник потока» вместе с вариантами озвучки и субтитров."""
    episode = _episode_or_404(db, episode_id)
    mirrors = _mirrors(db, episode.id)
    progress = _progress(db, user, episode.id)

    ordered = sorted(mirrors, key=_sort_key)
    selected_id = None
    if progress is not None and progress.last_episode_source_id:
        selected_id = next(
            (m.id for m in ordered if m.id == progress.last_episode_source_id and _is_available(m)),
            None,
        )
    if selected_id is None:
        selected_id = next((m.id for m in ordered if _is_available(m)), None)

    items = [_mirror_out(m, selected_id=selected_id) for m in ordered]

    audio: dict[str, AudioOptionOut] = {}
    for mirror in ordered:
        label = mirror.audio_label or (mirror.site.name if mirror.site else "")
        if not label:
            continue
        option = audio.get(label)
        if option is None:
            option = AudioOptionOut(
                label=label,
                kind=mirror.audio_kind,
                lang=mirror.audio_lang,
                mirror_ids=[],
                is_current=bool(progress and progress.audio_label == label),
            )
            audio[label] = option
        option.mirror_ids.append(mirror.id)

    subtitles = [
        SubtitleOptionOut(
            id=track.id,
            mirror_id=mirror.id,
            label=track.label or track.lang or "Субтитры",
            lang=track.lang,
            format=track.format,
            is_supported=bool(track.is_supported),
            is_default=bool(track.is_default),
        )
        for mirror in ordered
        for track in mirror.tracks
        if track.kind == "sub"
    ]

    return MirrorsOut(
        items=items,
        audio_options=list(audio.values()),
        subtitle_options=subtitles,
        total=len(items),
        playable_count=sum(1 for m in ordered if _is_available(m)),
        selected_mirror_id=selected_id,
    )


def _preferred_quality(user: User, progress: WatchProgress | None, requested: str | None) -> str | None:
    if requested:
        return requested
    if progress is not None and progress.quality:
        return progress.quality
    preferred = user.settings.get("preferred_quality")
    return preferred if isinstance(preferred, str) and preferred else None


def _candidates(
    mirrors: list[EpisodeSource],
    *,
    mirror_id: int | None,
    progress: WatchProgress | None,
    preferred_site_id: int | None,
) -> list[EpisodeSource]:
    """Порядок перебора зеркал: явный выбор, затем прошлый, затем лучший по замерам."""
    ordered = sorted(mirrors, key=_sort_key)
    head: list[EpisodeSource] = []

    def promote(source_id: int | None) -> None:
        if source_id is None:
            return
        found = next((m for m in ordered if m.id == source_id and m not in head), None)
        if found is not None:
            head.append(found)

    promote(mirror_id)
    if progress is not None:
        promote(progress.last_episode_source_id)
    if preferred_site_id is not None:
        promote(next((m.id for m in ordered if m.site_id == preferred_site_id), None))

    return head + [m for m in ordered if m not in head]


@router.get("/{episode_id}/stream", dependencies=[Depends(rate_limit("stream_ticket", per_user=True))])
async def episode_stream(
    db: DbSession,
    user: CurrentUser,
    episode_id: int = Path(ge=1),
    mirror_id: int | None = Query(None, ge=1),
    quality: str | None = Query(None, max_length=8),
) -> StreamTicketOut:
    """Билет воспроизведения. Метод GET и идемпотентен — фронт префетчит им следующую серию."""
    ensure_proxy_enabled()
    episode = _episode_or_404(db, episode_id)
    mirrors = _mirrors(db, episode.id)
    if not mirrors:
        raise ApiError(
            409, "no_playable_mirror", "У серии нет ни одного зеркала", extra={"tried": []}
        )

    progress = _progress(db, user, episode.id)
    listing = db.scalars(
        select(UserAnimeList).where(
            UserAnimeList.user_id == user.id, UserAnimeList.anime_id == episode.anime_id
        )
    ).first()

    wanted = _preferred_quality(user, progress, quality)
    candidates = _candidates(
        mirrors,
        mirror_id=mirror_id,
        progress=progress,
        preferred_site_id=listing.preferred_site_id if listing else None,
    )

    tried: list[dict] = []
    for mirror in candidates:
        site = mirror.site
        entry = {
            "mirror_id": mirror.id,
            "site": site.slug if site else "",
            "site_name": site.name if site else "",
        }
        if not _is_available(mirror):
            if site is not None and site.support_level == "drm_blocked":
                reason = "drm"
            elif mirror.health in ("unavailable", "geo_blocked"):
                reason = mirror.health
            else:
                reason = "not_playable"
            tried.append({**entry, "reason": reason})
            continue

        data = await resolve_stream(db, mirror, wanted)
        if data is None:
            tried.append({**entry, "reason": "no_direct_link"})
            continue

        ticket = _build_ticket(
            db,
            user=user,
            episode=episode,
            mirror=mirror,
            data=data,
            progress=progress,
        )
        db.commit()
        return ticket

    raise ApiError(
        409,
        "no_playable_mirror",
        "Ни одно зеркало серии сейчас не играет",
        extra={"tried": tried},
    )


def _build_ticket(
    db: Session,
    *,
    user: User,
    episode: Episode,
    mirror: EpisodeSource,
    data: ResolvedStreamData,
    progress: WatchProgress | None,
) -> StreamTicketOut:
    site = mirror.site
    duration = data.duration_sec or mirror.duration_sec or episode.duration_sec

    if settings.proxy_mode == "redirect":
        # режим без прокси: сервер честно отдаёт прямую ссылку, контекст не заводится
        return StreamTicketOut(
            ctx_token="",
            playback_url=data.stream_url,
            kind=data.stream_kind,
            duration_sec=duration,
            quality=data.quality,
            qualities=_qualities(mirror),
            audio_label=mirror.audio_label,
            subtitle_tracks=[],
            expires_at=utcnow(),
            mirror_id=mirror.id,
            site_slug=site.slug if site else "",
            site_name=site.name if site else "",
            supports_range=bool(mirror.supports_range),
            position_sec=progress.position_sec if progress else 0,
            download_enabled=settings.download_enabled,
            proxy_mode=settings.proxy_mode,
        )

    hosts = set(data.extra_hosts) | {host_of(data.stream_url)}
    factory = ContextFactory(
        db=db,
        user_id=user.id,
        episode_source_id=mirror.id,
        hosts={h for h in hosts if h},
        headers=dict(data.req_headers),
        stream_kind=data.stream_kind,
        depth=0,
    )
    link = factory.link(data.stream_url)
    playback_url = link.playlist_url() if data.stream_kind == "hls" else link.asset_url()

    tracks: list[SubtitleTrackOut] = []
    for track in mirror.tracks:
        if track.kind != "sub" or not track.is_supported or not track.url:
            continue
        if not is_safe_url(track.url):
            continue
        try:
            sub_link = factory.link(track.url)
        except ApiError:
            log.debug("субтитры #%s пропущены: неподходящий адрес", track.id)
            continue
        tracks.append(
            SubtitleTrackOut(
                id=track.id,
                label=track.label or track.lang or "Субтитры",
                lang=track.lang,
                format="vtt",
                url=sub_link.subtitle_url(),
                is_default=bool(track.is_default),
            )
        )

    return StreamTicketOut(
        ctx_token=link.token,
        playback_url=playback_url,
        kind=data.stream_kind,
        duration_sec=duration,
        quality=data.quality or quality_label(quality_value(mirror.quality_max)),
        qualities=_qualities(mirror),
        audio_label=mirror.audio_label,
        subtitle_tracks=tracks,
        expires_at=link.ctx.expires_at,
        mirror_id=mirror.id,
        site_slug=site.slug if site else "",
        site_name=site.name if site else "",
        supports_range=bool(mirror.supports_range),
        position_sec=progress.position_sec if progress else 0,
        download_enabled=settings.download_enabled,
        proxy_mode=settings.proxy_mode,
    )


@router.post("/{episode_id}/mirrors/{mirror_id}/report")
def report_mirror(
    db: DbSession,
    user: CurrentUser,
    episode_id: int = Path(ge=1),
    mirror_id: int = Path(ge=1),
    _csrf: CsrfProtected = None,
) -> MirrorReportOut:
    """Кнопка «Источник не работает»: зеркало уходит в «Недоступен», билеты гаснут."""
    episode = _episode_or_404(db, episode_id)
    mirror = db.scalars(
        select(EpisodeSource)
        .options(joinedload(EpisodeSource.site))
        .where(EpisodeSource.id == mirror_id, EpisodeSource.episode_id == episode.id)
    ).first()
    if mirror is None:
        raise ApiError(404, "mirror_not_found", "Зеркало серии не найдено")

    mirror.report_count += 1
    mirror.health = "unavailable"
    if not mirror.block_reason:
        mirror.block_reason = "user_report"
    revoked = revoke_for_source(db, user_id=user.id, episode_source_id=mirror.id)
    db.commit()

    health.record_fail(mirror.id, reason="user_report")
    role = _role(mirror, selected_id=None)
    return MirrorReportOut(
        mirror_id=mirror.id,
        health=mirror.health,
        role=role,
        role_label=ROLE_LABELS[role],
        report_count=mirror.report_count,
        revoked_contexts=revoked,
    )


def _skips_out(episode: Episode, segments: list, duration_sec: int) -> SkipsOut:
    return SkipsOut(
        episode_id=episode.id,
        duration_sec=duration_sec,
        items=[
            SkipSegmentOut(
                kind=seg.kind,
                start_sec=seg.start_sec,
                end_sec=seg.end_sec,
                provider=seg.provider,
                source_label=skips_service.PROVIDER_LABELS.get(seg.provider, ""),
                action=seg.action,
                label=seg.label,
                auto_ok=seg.auto_ok,
                is_user=seg.provider == "user",
            )
            for seg in segments
        ],
    )


@router.get("/{episode_id}/skips")
async def episode_skips(
    request: Request,
    db: DbSession,
    user: CurrentUser,
    episode_id: int = Path(ge=1),
    duration_sec: int = Query(0, ge=0, le=24 * 3600),
    mirror_id: int | None = Query(None, ge=1),
) -> SkipsOut:
    """Отрезки для пропуска.

    Длительность приходит от плеера, а не берётся из базы: у зеркал она заполнена редко,
    а внешний каталог отдаёт тайминги именно под длину рипа — с чужой длиной он вернёт
    отрезок, который промахнётся мимо заставки.
    """
    episode = _episode_or_404(db, episode_id)
    mirror = None
    if mirror_id is not None:
        mirror = db.scalars(
            select(EpisodeSource)
            .options(joinedload(EpisodeSource.site))
            .where(EpisodeSource.id == mirror_id, EpisodeSource.episode_id == episode.id)
        ).first()

    if skips_service.external_due(episode) and duration_sec > 0:
        try:
            if await skips_service.fetch_external(
                db, episode, client=get_client(request), duration_sec=duration_sec
            ):
                log.info("тайминги серии #%s дополнены каталогом", episode.id)
            db.commit()
        except Exception:  # noqa: BLE001
            # каталог — приятное дополнение, а не условие работы плеера: своё отдаём всегда
            log.exception("каталог таймингов не отработал для серии #%s", episode.id)
            db.rollback()

    segments = skips_service.segments_for(
        db, episode, mirror=mirror, duration_sec=duration_sec
    )
    return _skips_out(episode, segments, duration_sec)


@router.put("/{episode_id}/skips", dependencies=[Depends(rate_limit("skip_mark", per_user=True))])
def mark_skip(
    payload: SkipMarkIn,
    db: DbSession,
    user: CurrentUser,
    episode_id: int = Path(ge=1),
    _csrf: CsrfProtected = None,
) -> SkipsOut:
    """Отметка зрителя. Общая для всех — границы заставки это свойство серии, а не вкус.

    Границы отмечаются по одной: зритель нажимает кнопку там, где заставка началась, и
    там, где кончилась, — в любом порядке. Недостающая берётся из его же прошлой отметки.
    """
    episode = _episode_or_404(db, episode_id)
    if payload.start_sec is None and payload.end_sec is None:
        raise ApiError(422, "skip_no_bound", "Не указана ни одна граница отрезка")

    duration = payload.duration_sec or episode.duration_sec or 0
    start, end = _mark_span(db, episode, payload, duration=duration)

    if end - start < skips_service.MIN_SPAN_SEC:
        raise ApiError(422, "skip_too_short", "Отрезок слишком короткий")
    if duration and end > duration:
        raise ApiError(422, "skip_out_of_range", "Отрезок выходит за пределы серии")
    if duration and end - start > duration // 2:
        raise ApiError(422, "skip_too_long", "Отрезок длиннее половины серии")

    skips_service.set_manual(
        db,
        episode,
        kind=payload.kind,
        start_sec=start,
        end_sec=end,
        duration_sec=duration,
        user_id=user.id,
    )
    db.commit()
    return _skips_out(
        episode, skips_service.segments_for(db, episode, duration_sec=duration), duration
    )


def _mark_span(
    db: Session, episode: Episode, payload: SkipMarkIn, *, duration: int
) -> tuple[int, int]:
    """Границы отметки. Названа одна — вторую достраиваем, чтобы отрезок остался целым.

    Опорой служит прошлая отметка того же типа: зритель ставит начало и конец разными
    нажатиями и в любом порядке, поэтому второе нажатие обязано подхватить первое, а не
    начать разметку заново. Если опоры нет, берётся типичная длина заставки.
    """
    known = {
        seg.kind: seg for seg in skips_service.segments_for(db, episode, duration_sec=duration)
    }
    previous = known.get(payload.kind)
    start, end = payload.start_sec, payload.end_sec

    if start is None:
        if previous is not None and previous.start_sec < (end or 0):
            start = previous.start_sec
        else:
            start = max(0, (end or 0) - TYPICAL_SKIP_SEC)
    if end is None:
        if previous is not None and previous.end_sec > start:
            end = previous.end_sec
        elif payload.kind == "ending":
            # титры почти всегда идут до конца файла — если это не так, зритель отметит конец
            end = duration or start + TYPICAL_SKIP_SEC
        else:
            end = start + TYPICAL_SKIP_SEC
    return start, min(end, duration) if duration else end


@router.delete("/{episode_id}/skips/{kind}")
def delete_skip(
    db: DbSession,
    user: CurrentUser,
    episode_id: int = Path(ge=1),
    kind: str = Path(max_length=10),
    _csrf: CsrfProtected = None,
) -> SkipsOut:
    """Снимает отметку зрителя — под ней снова оказываются данные сайта или каталога."""
    episode = _episode_or_404(db, episode_id)
    skips_service.clear_manual(db, episode.id, "" if kind == "all" else kind)
    db.commit()
    duration = episode.duration_sec or 0
    return _skips_out(
        episode, skips_service.segments_for(db, episode, duration_sec=duration), duration
    )


@router.get("/{episode_id}/next")
def next_episodes(
    db: DbSession,
    user: OptionalUser,
    episode_id: int = Path(ge=1),
    limit: int = Query(NEXT_LIMIT_DEFAULT, ge=1, le=24),
) -> NextEpisodesOut:
    """Панель «Следующие эпизоды» с автовоспроизведением."""
    episode = _episode_or_404(db, episode_id)

    rows = list(
        db.scalars(
            select(Episode)
            .where(
                Episode.anime_id == episode.anime_id,
                Episode.category == episode.category,
                or_(
                    Episode.season_no > episode.season_no,
                    and_(Episode.season_no == episode.season_no, Episode.number > episode.number),
                    and_(
                        Episode.season_no == episode.season_no,
                        Episode.number == episode.number,
                        Episode.sub_number > episode.sub_number,
                    ),
                ),
            )
            .order_by(Episode.season_no, Episode.number, Episode.sub_number)
            .limit(limit)
        ).all()
    )

    ids = [row.id for row in rows]
    sites: dict[int, list[str]] = {row_id: [] for row_id in ids}
    if ids:
        sources = (
            db.scalars(
                select(EpisodeSource)
                .options(joinedload(EpisodeSource.site))
                .where(EpisodeSource.episode_id.in_(ids), EpisodeSource.is_playable == 1)
                .order_by(EpisodeSource.priority, EpisodeSource.id)
            )
            .unique()
            .all()
        )
        for source in sources:
            name = source.site.name if source.site is not None else ""
            if name and name not in sites[source.episode_id]:
                sites[source.episode_id].append(name)

    watched: set[int] = set()
    if user is not None and ids:
        watched = {
            row
            for row in db.scalars(
                select(WatchProgress.episode_id).where(
                    WatchProgress.user_id == user.id,
                    WatchProgress.episode_id.in_(ids),
                    WatchProgress.is_watched == 1,
                )
            ).all()
        }

    total = (
        db.scalar(
            select(func.count())
            .select_from(Episode)
            .where(Episode.anime_id == episode.anime_id, Episode.category == episode.category)
        )
        or 0
    )

    autoplay = True
    if user is not None:
        autoplay = bool(user.settings.get("autoplay", True))

    return NextEpisodesOut(
        items=[
            NextEpisodeOut(
                id=row.id,
                number=row.number,
                display_number=row.display_number,
                title=_episode_title(row),
                duration_sec=row.duration_sec,
                thumbnail_url=row.thumbnail_url,
                sites=sites.get(row.id, []),
                mirrors_count=row.mirrors_count,
                is_watched=row.id in watched,
            )
            for row in rows
        ],
        total=total,
        watched_count=len(watched),
        autoplay=autoplay,
        autoplay_delay_sec=AUTOPLAY_DELAY_SEC,
        current_number=episode.number,
    )
