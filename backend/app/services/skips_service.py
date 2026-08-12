"""Отрезки, которые зритель может пропустить: опенинг, эндинг, повтор прошлой серии, анонс.

Границы одного и того же опенинга называют сразу несколько источников: сайт вместе со списком
серий, внешний каталог AniSkip и сам зритель, отметивший их в плеере. Друг другу они не
противоречат — они измеряли разные рипы. Длина серии у разных озвучек отличается на секунды,
а иногда и на полминуты (вставка логотипа студии в начале), и вместе с ней уезжают границы.

Отсюда два правила, на которых держится весь модуль:

- отрезок хранится вместе с длиной серии, для которой он верен (`ref_duration_sec`);
- если эта длина расходится с тем, что реально играет, отрезок считается неточным: кнопку
  показать можно, а вырезать кусок молча — нет. Промахнувшийся автопропуск отнимает у зрителя
  начало сцены, и он даже не понимает, что произошло.

Строка в таблице — последний известный ответ провайдера, а не архив: одновременно играет одно
зеркало, и матрица «длина рипа → отрезок» никому не нужна.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.types import utcnow
from app.models import AnimeExternalId, Episode, EpisodeSkip, EpisodeSource, SourceSite
from app.net.client import SafeAsyncClient

log = logging.getLogger(__name__)

# насколько длина рипа может разойтись с тем, что играет, чтобы отрезок остался применимым
DURATION_TOLERANCE_SEC = 3
# самый короткий осмысленный отрезок: всё, что меньше, — мусор от источника
MIN_SPAN_SEC = 3
# хвост, после которого «дальше только титры»: эндинг, упирающийся в конец файла, перематывать
# некуда — вместо пропуска зрителю предлагается следующая серия
EOF_TAIL_SEC = 5
# как скоро возвращаемся к каталогу, если он промолчал: у свежих серий тайминги появляются позже
EXTERNAL_RECHECK = timedelta(days=7)

ANISKIP_URL = "https://api.aniskip.com/v2/skip-times"
# «mixed» у каталога означает заставку, склеенную с началом сцены; для зрителя это тот же отрезок
ANISKIP_KINDS = {
    "op": "opening",
    "mixed-op": "opening",
    "ed": "ending",
    "mixed-ed": "ending",
    "recap": "recap",
}
PROVIDER_LABELS = {"site": "источник", "aniskip": "AniSkip", "user": "ваша отметка"}
KIND_LABELS = {
    "opening": "Пропустить опенинг",
    "ending": "Пропустить эндинг",
    "recap": "Пропустить вступление",
    "preview": "Пропустить анонс",
}
NEXT_LABEL = "Следующая серия"


@dataclass(slots=True)
class SkipSegment:
    """Отрезок в том виде, в каком его получает плеер."""

    kind: str
    start_sec: int
    end_sec: int
    provider: str
    source_slug: str
    # можно ли перематывать без спроса: у неточного отрезка остаётся только кнопка
    auto_ok: bool
    # seek — перемотать внутри файла, next — предложить следующую серию
    action: str
    label: str


def segments_for(
    db: Session,
    episode: Episode,
    *,
    mirror: EpisodeSource | None = None,
    duration_sec: int = 0,
) -> list[SkipSegment]:
    """Лучший вариант каждого отрезка серии — по одному на тип."""
    rows = db.scalars(select(EpisodeSkip).where(EpisodeSkip.episode_id == episode.id)).all()
    return choose(rows, mirror_slug=_slug_of(mirror), duration_sec=duration_sec)


def choose(
    rows: list[EpisodeSkip], *, mirror_slug: str = "", duration_sec: int = 0
) -> list[SkipSegment]:
    """Выбор варианта и решение, что с ним делать. Без базы — вся политика фичи здесь."""
    best: dict[str, tuple[tuple, EpisodeSkip]] = {}
    for row in rows:
        key = _rank(row, mirror_slug=mirror_slug, duration_sec=duration_sec)
        current = best.get(row.kind)
        if current is None or key < current[0]:
            best[row.kind] = (key, row)

    out: list[SkipSegment] = []
    for _, row in best.values():
        exact = _is_exact(row, mirror_slug=mirror_slug, duration_sec=duration_sec)
        to_the_end = (
            row.kind == "ending"
            and duration_sec > 0
            and row.end_sec >= duration_sec - EOF_TAIL_SEC
        )
        # эндинг, отсчитанный от конца чужого рипа, вслепую резать нельзя вдвойне:
        # ошибка в длине смещает границу ровно туда, где идёт сцена после титров
        auto_ok = exact and not (row.kind == "ending" and row.ref_duration_sec <= 0)
        out.append(
            SkipSegment(
                kind=row.kind,
                start_sec=row.start_sec,
                end_sec=row.end_sec,
                provider=row.provider,
                source_slug=row.source_slug,
                auto_ok=auto_ok,
                action="next" if to_the_end else "seek",
                label=NEXT_LABEL if to_the_end else KIND_LABELS.get(row.kind, "Пропустить"),
            )
        )
    out.sort(key=lambda seg: seg.start_sec)
    return out


def projection(db: Session, episode_id: int) -> dict[str, int | None]:
    """Три поля карточки серии, оставшиеся от прежней схемы с колонками у `episodes`."""
    rows = db.scalars(select(EpisodeSkip).where(EpisodeSkip.episode_id == episode_id)).all()
    segments = choose(rows)
    opening = next((s for s in segments if s.kind == "opening"), None)
    ending = next((s for s in segments if s.kind == "ending"), None)
    return {
        "intro_start_sec": opening.start_sec if opening else None,
        "intro_end_sec": opening.end_sec if opening else None,
        "outro_start_sec": ending.start_sec if ending else None,
    }


def store_from_source(
    db: Session,
    episode_id: int,
    *,
    opening: tuple[int, int] | None = None,
    ending: tuple[int, int] | None = None,
    source_slug: str,
    ref_duration_sec: int | None = None,
) -> bool:
    """Тайминги, пришедшие вместе со списком серий сайта."""
    if not source_slug:
        return False
    changed = False
    for kind, span in (("opening", opening), ("ending", ending)):
        if span is None:
            continue
        changed |= _upsert(
            db,
            episode_id=episode_id,
            kind=kind,
            span=span,
            provider="site",
            source_slug=source_slug,
            ref_duration_sec=ref_duration_sec or 0,
        )
    return changed


def set_manual(
    db: Session,
    episode: Episode,
    *,
    kind: str,
    start_sec: int,
    end_sec: int,
    duration_sec: int = 0,
    user_id: int | None = None,
) -> bool:
    """Разметка зрителя. Общая для всех: границы опенинга — свойство серии, а не человека.

    Так же устроена жалоба на зеркало: один зритель нажал — недоступным оно стало для всех.
    """
    return _upsert(
        db,
        episode_id=episode.id,
        kind=kind,
        span=(start_sec, end_sec),
        provider="user",
        source_slug="",
        ref_duration_sec=duration_sec,
        user_id=user_id,
    )


def clear_manual(db: Session, episode_id: int, kind: str = "") -> int:
    """Снимает разметку зрителя: одного типа или всю. Возвращает число снятых отрезков."""
    query = select(EpisodeSkip).where(
        EpisodeSkip.episode_id == episode_id, EpisodeSkip.provider == "user"
    )
    if kind:
        query = query.where(EpisodeSkip.kind == kind)
    rows = db.scalars(query).all()
    for row in rows:
        db.delete(row)
    return len(rows)


async def fetch_external(
    db: Session,
    episode: Episode,
    *,
    client: SafeAsyncClient,
    duration_sec: int,
) -> bool:
    """Спрашивает каталог AniSkip. True — что-то новое записали.

    Наружу ходим не всегда: каталог знает серии в нумерации MyAnimeList, то есть внутри
    одного сезона, а внешний идентификатор у тайтла один и относится к первому. Спросить про
    вторую серию третьего сезона значит получить тайминги второй серии первого — неверные,
    но выглядящие настоящими. Это единственное место фичи, где ошибка вырезает кусок сюжета.
    """
    if not external_due(episode) or duration_sec <= 0:
        return False

    mal_id = db.scalar(
        select(AnimeExternalId.external_id).where(
            AnimeExternalId.anime_id == episode.anime_id,
            AnimeExternalId.provider == "mal",
        )
    )
    if not mal_id:
        return False

    results = await _ask_aniskip(
        client, mal_id=str(mal_id), number=episode.number, duration=duration_sec
    )
    if results is None:
        # каталог не ответил: отметку не ставим, иначе пятиминутная авария закроет серию
        # от повторной попытки на неделю
        return False

    episode.skips_checked_at = utcnow()
    changed = False
    for raw in results:
        kind = ANISKIP_KINDS.get(str(raw.get("skipType") or ""))
        interval = raw.get("interval") or {}
        start, stop = interval.get("startTime"), interval.get("endTime")
        if kind is None or start is None or stop is None:
            continue
        changed |= _upsert(
            db,
            episode_id=episode.id,
            kind=kind,
            span=(int(float(start)), round(float(stop))),
            provider="aniskip",
            source_slug="",
            ref_duration_sec=round(float(raw.get("episodeLength") or 0)),
        )
    return changed


def external_due(episode: Episode) -> bool:
    """Пора ли снова спрашивать каталог: пустой ответ не должен гонять нас туда каждый заход."""
    if episode.season_no > 1 or episode.category != "regular" or episode.sub_number:
        return False
    if episode.skips_checked_at is None:
        return True
    return utcnow() - episode.skips_checked_at >= EXTERNAL_RECHECK


async def _ask_aniskip(
    client: SafeAsyncClient, *, mal_id: str, number: int, duration: int
) -> list[dict] | None:
    """Ответ каталога. Пустой список — «данных нет», None — каталог недоступен."""
    params: dict[str, object] = {
        "types": list(ANISKIP_KINDS),
        # без длины каталог отдаёт вариант для рипа произвольной длины — а он может быть чужим
        "episodeLength": max(0, int(duration)),
    }
    try:
        payload = await client.get_json(f"{ANISKIP_URL}/{mal_id}/{number}", params=params)
    except Exception as exc:  # noqa: BLE001
        # 404 у каталога означает «таких таймингов нет» — это штатный ответ, а не сбой,
        # и отличить его от сбоя нужно: только по нему можно ставить отметку «спрашивали»
        if getattr(getattr(exc, "response", None), "status_code", None) == 404:
            return []
        log.debug("каталог таймингов недоступен для %s/%s: %s", mal_id, number, exc)
        return None
    if not isinstance(payload, dict) or not payload.get("found"):
        return []
    results = payload.get("results")
    return [item for item in results if isinstance(item, dict)] if isinstance(results, list) else []


def _upsert(
    db: Session,
    *,
    episode_id: int,
    kind: str,
    span: tuple[int, int],
    provider: str,
    source_slug: str,
    ref_duration_sec: int = 0,
    user_id: int | None = None,
) -> bool:
    start, end = int(span[0]), int(span[1])
    if start < 0 or end - start < MIN_SPAN_SEC:
        return False

    row = db.scalar(
        select(EpisodeSkip).where(
            EpisodeSkip.episode_id == episode_id,
            EpisodeSkip.kind == kind,
            EpisodeSkip.provider == provider,
            EpisodeSkip.source_slug == source_slug,
        )
    )
    ref = max(0, int(ref_duration_sec))
    if row is None:
        db.add(
            EpisodeSkip(
                episode_id=episode_id,
                kind=kind,
                start_sec=start,
                end_sec=end,
                provider=provider,
                source_slug=source_slug,
                ref_duration_sec=ref,
                user_id=user_id,
            )
        )
        return True

    if (row.start_sec, row.end_sec, row.ref_duration_sec) == (start, end, ref):
        return False
    row.start_sec, row.end_sec, row.ref_duration_sec = start, end, ref
    if user_id is not None:
        row.user_id = user_id
    return True


def _slug_of(mirror: EpisodeSource | None) -> str:
    if mirror is None:
        return ""
    site = mirror.site
    return site.slug if site is not None else ""


def _is_exact(row: EpisodeSkip, *, mirror_slug: str, duration_sec: int) -> bool:
    """Можно ли резать по этому отрезку, не спрашивая зрителя."""
    if row.provider == "user":
        return True
    if row.ref_duration_sec > 0 and duration_sec > 0:
        return abs(row.ref_duration_sec - duration_sec) <= DURATION_TOLERANCE_SEC
    # длину не назвал никто: верим только сайту, чьё зеркало сейчас и играет — там отрезок
    # измерен ровно на этом файле
    return row.provider == "site" and bool(mirror_slug) and row.source_slug == mirror_slug


def _rank(row: EpisodeSkip, *, mirror_slug: str, duration_sec: int) -> tuple[int, int, int]:
    """Порядок доверия: зритель → сайт играющего зеркала → другой сайт → каталог."""
    if row.provider == "user":
        return (0, 0, 0)
    exact = _is_exact(row, mirror_slug=mirror_slug, duration_sec=duration_sec)
    if row.provider == "site":
        trust = 1 if mirror_slug and row.source_slug == mirror_slug else 2
    else:
        trust = 3
    return (1, 0 if exact else 1, trust)


def site_slug_of(db: Session, site_id: int | None) -> str:
    """Slug сайта по идентификатору — источникам он нужен, чтобы подписать свои тайминги."""
    if not site_id:
        return ""
    return db.scalar(select(SourceSite.slug).where(SourceSite.id == site_id)) or ""
