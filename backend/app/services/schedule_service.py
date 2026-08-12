"""Расписание выхода серий: неделя ПН–ВС, сегодня, ближайшая серия.

Здесь же живут общие форматтеры (часовой пояс пользователя, склонения, относительные
подписи). Они нужны спискам, прогрессу и персональной главной, а расписание —
самый требовательный к ним экран, поэтому единственная копия лежит рядом с ним:
одна и та же дата обязана подписываться одинаково во всех блоках интерфейса.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.api.errors import ApiError
from app.db.types import utcnow
from app.models import (
    Anime,
    AnimeSource,
    EpisodeSource,
    ScheduleEntry,
    SourceSite,
    User,
    UserAnimeList,
)

DEFAULT_TZ = "Europe/Moscow"
SCOPES = ("all", "my", "watching")

WEEKDAYS_SHORT = ("ПН", "ВТ", "СР", "ЧТ", "ПТ", "СБ", "ВС")
WEEKDAYS_FULL = (
    "понедельник",
    "вторник",
    "среда",
    "четверг",
    "пятница",
    "суббота",
    "воскресенье",
)
MONTHS_GEN = (
    "января",
    "февраля",
    "марта",
    "апреля",
    "мая",
    "июня",
    "июля",
    "августа",
    "сентября",
    "октября",
    "ноября",
    "декабря",
)

# короткие имена поясов для подписи «время МСК»; для остальных считаем смещение
TZ_LABELS = {
    "Europe/Kaliningrad": "КЛД",
    "Europe/Moscow": "МСК",
    "Europe/Samara": "САМ",
    "Asia/Yekaterinburg": "ЕКБ",
    "Asia/Omsk": "ОМС",
    "Asia/Krasnoyarsk": "КРС",
    "Asia/Irkutsk": "ИРК",
    "Asia/Yakutsk": "ЯКТ",
    "Asia/Vladivostok": "ВЛД",
    "Asia/Magadan": "МАГ",
    "Asia/Kamchatka": "КАМ",
    "UTC": "UTC",
}


# --------------------------------------------------------------------------- #
# Часовой пояс и форматтеры
# --------------------------------------------------------------------------- #


def resolve_tz(user: User | None, tz_param: str | None = None) -> ZoneInfo:
    """Пояс всегда из настроек пользователя; параметр tz принимается только от гостя."""
    if user is not None:
        name = str(user.settings.get("tz") or DEFAULT_TZ)
        try:
            return ZoneInfo(name)
        except (ZoneInfoNotFoundError, ValueError):
            # мусор в настройках не должен ронять экран — молча откатываемся к умолчанию
            return ZoneInfo(DEFAULT_TZ)

    if not tz_param:
        return ZoneInfo(DEFAULT_TZ)
    try:
        return ZoneInfo(tz_param)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ApiError(
            422,
            "invalid_tz",
            "Неизвестный часовой пояс",
            fields={"tz": "Неизвестный часовой пояс"},
        ) from exc


def tz_label(tz: ZoneInfo, at: datetime | None = None) -> str:
    name = str(tz)
    known = TZ_LABELS.get(name)
    if known:
        return known
    offset = (at or utcnow()).astimezone(tz).utcoffset() or timedelta(0)
    hours = int(offset.total_seconds() // 3600)
    return f"UTC{hours:+d}"


def plural(n: int, one: str, few: str, many: str) -> str:
    """Русское склонение по числу: 1 серия, 2 серии, 5 серий."""
    n = abs(int(n))
    if n % 10 == 1 and n % 100 != 11:
        return one
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return few
    return many


def fmt_int(n: int) -> str:
    return f"{int(n):,}".replace(",", " ")


def hhmm(dt: datetime, tz: ZoneInfo) -> str:
    return dt.astimezone(tz).strftime("%H:%M")


def clock_label(seconds: int) -> str:
    """Позиция плеера: 09:41, для длинных серий 1:09:41."""
    seconds = max(0, int(seconds))
    hours, rest = divmod(seconds, 3600)
    minutes, sec = divmod(rest, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{sec:02d}"
    return f"{minutes:02d}:{sec:02d}"


def minutes_label(seconds: int | None) -> str:
    if not seconds:
        return ""
    return f"{max(1, round(seconds / 60))} мин"


def relative_past(dt: datetime | None, now: datetime | None = None) -> str:
    """«12 мин назад», «вчера», «2 недели назад» — подписи колонки «обновлено»."""
    if dt is None:
        return ""
    now = now or utcnow()
    seconds = max(0, int((now - dt).total_seconds()))
    if seconds < 90:
        return "только что"
    minutes = seconds // 60
    if minutes < 60:
        return f"{minutes} мин назад"
    hours = minutes // 60
    if hours < 24:
        return f"{hours} ч назад"
    days = hours // 24
    if days == 1:
        return "вчера"
    if days < 7:
        return f"{days} {plural(days, 'день', 'дня', 'дней')} назад"
    weeks = days // 7
    if weeks == 1:
        return "неделю назад"
    if weeks < 5:
        return f"{weeks} {plural(weeks, 'неделю', 'недели', 'недель')} назад"
    months = days // 30
    if months <= 1:
        return "месяц назад"
    if months < 12:
        return f"{months} {plural(months, 'месяц', 'месяца', 'месяцев')} назад"
    years = max(1, days // 365)
    return f"{years} {plural(years, 'год', 'года', 'лет')} назад"


def relative_future(dt: datetime, now: datetime | None = None) -> str:
    """«через 6 ч», «через 1 д» — подпись под таймером."""
    now = now or utcnow()
    seconds = int((dt - now).total_seconds())
    if seconds <= 0:
        return "вышла"
    if seconds < 60:
        return "меньше минуты"
    minutes = seconds // 60
    if minutes < 60:
        return f"через {minutes} мин"
    hours = minutes // 60
    if hours < 24:
        return f"через {hours} ч"
    days = hours // 24
    return f"через {days} д"


def day_label(dt: datetime | None, tz: ZoneInfo, now: datetime | None = None) -> str:
    """Календарная подпись «сегодня» / «вчера» — считается по дате в поясе пользователя."""
    if dt is None:
        return ""
    now = now or utcnow()
    delta = (now.astimezone(tz).date() - dt.astimezone(tz).date()).days
    if delta <= 0:
        return "сегодня"
    if delta == 1:
        return "вчера"
    if delta < 7:
        return f"{delta} {plural(delta, 'день', 'дня', 'дней')} назад"
    return relative_past(dt, now)


def when_label(dt: datetime, tz: ZoneInfo, now: datetime | None = None) -> str:
    """«сегодня, 19:30» / «суббота, 22:00» / «22 марта, 12:00»."""
    now = now or utcnow()
    local = dt.astimezone(tz)
    delta = (local.date() - now.astimezone(tz).date()).days
    stamp = local.strftime("%H:%M")
    if delta == 0:
        return f"сегодня, {stamp}"
    if delta == 1:
        return f"завтра, {stamp}"
    if 0 < delta < 7:
        return f"{WEEKDAYS_FULL[local.weekday()]}, {stamp}"
    return f"{local.day} {MONTHS_GEN[local.month - 1]}, {stamp}"


def date_header(dt: datetime, tz: ZoneInfo) -> str:
    """Шапка личной главной: «ПЯТНИЦА, 22 МАРТА»."""
    local = dt.astimezone(tz)
    return f"{WEEKDAYS_FULL[local.weekday()].upper()}, {local.day} {MONTHS_GEN[local.month - 1].upper()}"


def day_part(dt: datetime, tz: ZoneInfo) -> str:
    hour = dt.astimezone(tz).hour
    if 5 <= hour < 12:
        return "утром"
    if 12 <= hour < 17:
        return "днём"
    if 17 <= hour < 23:
        return "вечером"
    return "ночью"


def sources_label(count: int) -> str:
    if not count:
        return ""
    return f"{count} {plural(count, 'источник', 'источника', 'источников')}"


def episodes_label(count: int) -> str:
    return f"{fmt_int(count)} {plural(count, 'серия', 'серии', 'серий')}"


def _range_label(start: date, end: date) -> str:
    """«18 — 24 марта», на стыке месяцев — «28 февраля — 5 марта»."""
    if start.month == end.month:
        return f"{start.day} — {end.day} {MONTHS_GEN[end.month - 1]}"
    return (
        f"{start.day} {MONTHS_GEN[start.month - 1]} — "
        f"{end.day} {MONTHS_GEN[end.month - 1]}"
    )


def local_midnight(day: date, tz: ZoneInfo) -> datetime:
    return datetime.combine(day, time.min, tzinfo=tz).astimezone(timezone.utc)


def countdown(seconds: int) -> dict:
    """Разбивка для таймера обратного отсчёта: клиент тикает от неё локально."""
    seconds = max(0, int(seconds))
    return {
        "days": seconds // 86400,
        "hours": seconds // 3600 % 24,
        "minutes": seconds // 60 % 60,
        "seconds": seconds % 60,
        "total_sec": seconds,
    }


# --------------------------------------------------------------------------- #
# Выборка записей расписания
# --------------------------------------------------------------------------- #


def _scope_filter(stmt: Select, user: User | None, scope: str) -> Select:
    if scope not in SCOPES:
        raise ApiError(
            422,
            "invalid_scope",
            "Неизвестная выборка расписания",
            fields={"scope": "допустимо all, my или watching"},
        )
    if scope == "all":
        return stmt
    if user is None:
        raise ApiError(401, "unauthorized", "Выборка по вашим спискам доступна после входа")

    sub = select(UserAnimeList.anime_id).where(UserAnimeList.user_id == user.id)
    if scope == "watching":
        sub = sub.where(UserAnimeList.status == "watching")
    else:
        sub = sub.where(UserAnimeList.status != "dropped")
    return stmt.where(ScheduleEntry.anime_id.in_(sub))


def _entry_rows(
    db: Session,
    *,
    user: User | None,
    scope: str,
    start_utc: datetime,
    end_utc: datetime | None = None,
    limit: int | None = None,
) -> list[tuple[ScheduleEntry, Anime]]:
    stmt = (
        select(ScheduleEntry, Anime)
        .join(Anime, Anime.id == ScheduleEntry.anime_id)
        .where(ScheduleEntry.status != "cancelled", ScheduleEntry.airs_at >= start_utc)
    )
    if end_utc is not None:
        stmt = stmt.where(ScheduleEntry.airs_at < end_utc)
    stmt = _scope_filter(stmt, user, scope)
    stmt = stmt.order_by(ScheduleEntry.airs_at, ScheduleEntry.id)
    if limit is not None:
        stmt = stmt.limit(limit)
    return [(entry, anime) for entry, anime in db.execute(stmt).all()]


def _load_context(db: Session, entries: list[ScheduleEntry]) -> dict[str, Any]:
    """Одним заходом достаём всё, что нужно строкам: зеркала, сайты тайтлов, справочник сайтов."""
    anime_ids = {e.anime_id for e in entries}
    episode_ids = {e.episode_id for e in entries if e.episode_id}

    live_mirrors: dict[int, int] = {}
    if episode_ids:
        live_mirrors = {
            episode_id: count
            for episode_id, count in db.execute(
                select(EpisodeSource.episode_id, func.count())
                .where(EpisodeSource.episode_id.in_(episode_ids))
                .group_by(EpisodeSource.episode_id)
            ).all()
        }

    anime_sites: dict[int, list[int]] = {}
    if anime_ids:
        for anime_id, site_id in db.execute(
            select(AnimeSource.anime_id, AnimeSource.site_id)
            .where(AnimeSource.anime_id.in_(anime_ids))
            .distinct()
        ).all():
            anime_sites.setdefault(anime_id, []).append(site_id)

    sites = {s.id: s for s in db.scalars(select(SourceSite)).all()}
    return {"live_mirrors": live_mirrors, "anime_sites": anime_sites, "sites": sites}


def site_brief(site: SourceSite) -> dict:
    return {
        "id": site.id,
        "slug": site.slug,
        "name": site.name,
        "logo_letter": site.logo_letter or site.name[:1].upper(),
        "accent_color": site.accent_color,
    }


def _build_item(
    entry: ScheduleEntry,
    anime: Anime,
    tz: ZoneInfo,
    now: datetime,
    today_local: date,
    ctx: dict[str, Any],
) -> dict:
    local = entry.airs_at.astimezone(tz)
    aired = entry.status == "aired" or entry.airs_at <= now

    # факт: сколько зеркал уже есть; прогноз: где серия появится
    mirrors = ctx["live_mirrors"].get(entry.episode_id or -1)
    if mirrors is None:
        mirrors = entry.sources_count

    expected_ids = entry.expected_site_ids_json or ctx["anime_sites"].get(anime.id, [])
    expected_count = entry.expected_sites_count or len(expected_ids)
    sites = [site_brief(ctx["sites"][sid]) for sid in expected_ids if sid in ctx["sites"]]

    shown = mirrors if aired else max(expected_count, mirrors)
    label = sources_label(shown)
    relative = "вышла" if aired else relative_future(entry.airs_at, now)

    if aired:
        note = f"вышла · {label}" if label else "вышла"
    elif local.date() == today_local:
        note = f"{relative} · {label}" if label else relative
    else:
        note = label or relative

    return {
        "anime_id": anime.id,
        "slug": anime.slug,
        "title": anime.display_title,
        "poster_url": anime.poster_url,
        "episode_id": entry.episode_id,
        "season_no": entry.season_no,
        "episode_no": entry.episode_no,
        "episode_label": f"EP {entry.episode_no}",
        "airs_at": entry.airs_at,
        "date": local.date().isoformat(),
        "time_label": local.strftime("%H:%M"),
        "when_label": when_label(entry.airs_at, tz, now),
        "is_aired": aired,
        "status": "aired" if aired else "expected",
        "status_label": "вышла" if aired else "ожидается",
        "relative_label": relative,
        "sources_count": mirrors,
        "expected_sites_count": expected_count,
        "sources_label": label,
        "note": note,
        "sites": sites,
        "airs_in_sec": max(0, int((entry.airs_at - now).total_seconds())),
    }


def _items(
    db: Session,
    rows: list[tuple[ScheduleEntry, Anime]],
    tz: ZoneInfo,
    now: datetime,
    today_local: date,
) -> list[dict]:
    ctx = _load_context(db, [entry for entry, _ in rows])
    return [_build_item(entry, anime, tz, now, today_local, ctx) for entry, anime in rows]


# --------------------------------------------------------------------------- #
# Публичные выборки
# --------------------------------------------------------------------------- #


def week(
    db: Session,
    user: User | None,
    *,
    tz_param: str | None = None,
    from_date: date | None = None,
    scope: str = "all",
) -> dict:
    """Семь дней ПН–ВС вокруг указанной даты, каждый день — со своими сериями."""
    tz = resolve_tz(user, tz_param)
    now = utcnow()
    today_local = now.astimezone(tz).date()
    anchor = from_date or today_local
    start = anchor - timedelta(days=anchor.weekday())
    last = start + timedelta(days=6)

    rows = _entry_rows(
        db,
        user=user,
        scope=scope,
        start_utc=local_midnight(start, tz),
        end_utc=local_midnight(start + timedelta(days=7), tz),
    )
    items = _items(db, rows, tz, now, today_local)

    buckets: dict[str, list[dict]] = {}
    for item in items:
        buckets.setdefault(item["date"], []).append(item)

    days: list[dict] = []
    for offset in range(7):
        day = start + timedelta(days=offset)
        day_items = buckets.get(day.isoformat(), [])
        days.append(
            {
                "date": day.isoformat(),
                "weekday": WEEKDAYS_SHORT[day.weekday()],
                "weekday_full": WEEKDAYS_FULL[day.weekday()],
                "day": day.day,
                "is_today": day == today_local,
                "is_past": day < today_local,
                "count": len(day_items),
                "empty_label": "" if day_items else "нет релизов",
                "items": day_items,
            }
        )

    return {
        "from": start.isoformat(),
        "to": last.isoformat(),
        "range_label": _range_label(start, last),
        "tz": str(tz),
        "tz_label": tz_label(tz, now),
        "scope": scope,
        "total": len(items),
        "total_label": episodes_label(len(items)),
        "days": days,
        "server_time": now,
    }


def today(
    db: Session,
    user: User | None,
    *,
    tz_param: str | None = None,
    scope: str = "all",
) -> dict:
    """«Сегодня в эфире»: вышедшие и ожидаемые серии текущих суток пользователя."""
    tz = resolve_tz(user, tz_param)
    now = utcnow()
    today_local = now.astimezone(tz).date()

    rows = _entry_rows(
        db,
        user=user,
        scope=scope,
        start_utc=local_midnight(today_local, tz),
        end_utc=local_midnight(today_local + timedelta(days=1), tz),
    )
    items = _items(db, rows, tz, now, today_local)
    return {
        "date": today_local.isoformat(),
        "date_label": date_header(now, tz),
        "tz": str(tz),
        "tz_label": tz_label(tz, now),
        "scope": scope,
        "total": len(items),
        "total_label": episodes_label(len(items)),
        "aired_count": sum(1 for i in items if i["is_aired"]),
        "items": items,
        "server_time": now,
    }


def upcoming(
    db: Session,
    user: User | None,
    *,
    tz_param: str | None = None,
    scope: str = "all",
    limit: int = 10,
) -> dict:
    """«Дальше в ваших тайтлах»: ближайшие ещё не вышедшие серии."""
    tz = resolve_tz(user, tz_param)
    now = utcnow()
    today_local = now.astimezone(tz).date()

    rows = _entry_rows(db, user=user, scope=scope, start_utc=now, limit=limit)
    items = _items(db, rows, tz, now, today_local)
    return {
        "tz": str(tz),
        "tz_label": tz_label(tz, now),
        "scope": scope,
        "total": len(items),
        "total_label": episodes_label(len(items)),
        "items": items,
        "server_time": now,
    }


def next_episode(
    db: Session,
    user: User | None,
    *,
    tz_param: str | None = None,
    scope: str = "all",
) -> dict:
    """Ближайшая серия для таймера.

    server_time обязателен: клиент один раз считает смещение своих часов относительно
    сервера и дальше тикает локально — без этого таймер уплывает на разнице часов.
    """
    tz = resolve_tz(user, tz_param)
    now = utcnow()
    today_local = now.astimezone(tz).date()

    rows = _entry_rows(db, user=user, scope=scope, start_utc=now, limit=1)
    items = _items(db, rows, tz, now, today_local)
    item = items[0] if items else None

    return {
        "server_time": now,
        "tz": str(tz),
        "tz_label": tz_label(tz, now),
        "scope": scope,
        "item": item,
        "countdown": countdown(item["airs_in_sec"]) if item else None,
    }
