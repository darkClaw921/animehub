"""Поиск в шапке: либо ссылка на источник, либо запрос по каталогу.

Одна строка ввода решает две задачи из дизайна («Поиск аниме или ссылка»), поэтому
сначала проверяется гипотеза «это URL» — только она даёт кнопку «Импорт по ссылке».

Поиск по названиям идёт через FTS5, если SQLite её поддерживает и индекс наполнен,
иначе — LIKE по anime_alias. Второй путь не «на всякий случай»: сборки SQLite без FTS5
встречаются, и каталог обязан работать и на них.
"""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlsplit

from sqlalchemy import or_, select, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.models import Anime, AnimeAlias, SourceSite
from app.services.anime_service import FTS_TABLE, card, fts_ready, normalize_title

DEFAULT_LIMIT = 10
MAX_LIMIT = 25
# верхняя граница выборки id для фильтра каталога: больше страница всё равно не покажет
CATALOG_MATCH_LIMIT = 500

_SCHEME_RE = re.compile(r"^[a-z][a-z0-9+.-]*://", re.IGNORECASE)
# «animego.org/anime/…» без схемы тоже ссылка: домен с точкой, без пробелов, с TLD из букв
_BARE_HOST_RE = re.compile(r"^[a-z0-9-]+(\.[a-z0-9-]+)*\.[a-z]{2,24}(?::\d+)?(/|$)", re.IGNORECASE)

_FTS_TOKEN_RE = re.compile(r"[0-9a-zа-я]+")

SUPPORT_LABELS = {
    "api": "Официальное API",
    "profile": "Поддерживается",
    "generic": "Универсальный разбор",
    "drm_blocked": "Защищено DRM",
    "unsupported": "Не поддерживается",
}


def looks_like_url(query: str) -> bool:
    """Похоже ли на ссылку. Схема необязательна — пользователи копируют адрес без http://."""
    value = (query or "").strip()
    if not value or " " in value or "\n" in value:
        return False
    if _SCHEME_RE.match(value):
        return True
    return bool(_BARE_HOST_RE.match(value))


def _host_of(query: str) -> str:
    value = query.strip()
    if not _SCHEME_RE.match(value):
        value = f"http://{value}"
    host = (urlsplit(value).hostname or "").lower().rstrip(".")
    return host[4:] if host.startswith("www.") else host


def detect_site(db: Session, query: str) -> SourceSite | None:
    """Сайт ищется и по source_sites.domain, и по domains_json — у зеркал разные домены."""
    host = _host_of(query)
    if not host:
        return None
    for site in db.scalars(select(SourceSite)).all():
        for domain in site.all_domains:
            domain = (domain or "").lower().lstrip(".")
            if not domain:
                continue
            if host == domain or host.endswith("." + domain):
                return site
    return None


def site_payload(site: SourceSite | None) -> dict[str, Any] | None:
    if site is None:
        return None
    return {
        "slug": site.slug,
        "name": site.name,
        "domain": site.domain,
        "logo_letter": site.logo_letter or site.name[:1].upper(),
        "accent_color": site.accent_color,
        "support_level": site.support_level,
        "support_label": SUPPORT_LABELS.get(site.support_level, site.support_level),
        "is_enabled": bool(site.is_enabled),
        "provides_episodes": bool(site.provides_episodes),
        "provides_video": bool(site.provides_video),
        "last_error": site.last_error,
    }


def _fts_expression(normalized: str) -> str:
    """Запрос пользователя в синтаксис FTS5: префиксный поиск по каждому слову, все слова обязательны."""
    tokens = _FTS_TOKEN_RE.findall(normalized)
    return " AND ".join(f'"{token}"*' for token in tokens)


def matching_ids(db: Session, query: str, *, limit: int = CATALOG_MATCH_LIMIT) -> list[int]:
    """id тайтлов по текстовому запросу, в порядке релевантности."""
    normalized = normalize_title(query)
    if not normalized:
        return []

    if fts_ready(db):
        expression = _fts_expression(normalized)
        if expression:
            try:
                rows = db.execute(
                    # bm25 отдаёт меньшие значения более релевантным строкам,
                    # вес колонки title выше веса алиасов
                    text(
                        f"SELECT rowid FROM {FTS_TABLE} WHERE {FTS_TABLE} MATCH :q "
                        f"ORDER BY bm25({FTS_TABLE}, 4.0, 1.0) LIMIT :limit"
                    ),
                    {"q": expression, "limit": limit},
                ).all()
                return [row[0] for row in rows]
            except OperationalError:
                # индекс сломан или недоступен — не роняем каталог, идём по LIKE
                pass

    pattern = f"%{normalized}%"
    alias_ids = select(AnimeAlias.anime_id).where(AnimeAlias.alias_norm.like(pattern))
    rows = db.scalars(
        select(Anime.id)
        .where(or_(Anime.title_norm.like(pattern), Anime.id.in_(alias_ids)))
        .order_by(Anime.sources_count.desc(), Anime.rating_score.desc().nulls_last())
        .limit(limit)
    ).all()
    return list(rows)


def suggest(db: Session, query: str, *, limit: int = DEFAULT_LIMIT) -> list[dict[str, Any]]:
    """Подсказки выпадающего списка поиска."""
    ids = matching_ids(db, query, limit=limit)
    if not ids:
        return []
    found = {a.id: a for a in db.scalars(select(Anime).where(Anime.id.in_(ids))).all()}
    # порядок релевантности задаёт FTS, поэтому восстанавливаем его по списку id
    return [card(found[i]) for i in ids if i in found]


def search(db: Session, query: str, *, limit: int = DEFAULT_LIMIT) -> dict[str, Any]:
    """Ответ строки поиска: kind='url' с распознанным сайтом либо kind='query' со списком тайтлов."""
    query = (query or "").strip()
    limit = max(1, min(limit, MAX_LIMIT))

    if looks_like_url(query):
        site = detect_site(db, query)
        return {
            "kind": "url",
            "query": query,
            "url": query,
            "host": _host_of(query),
            "detected_site": site_payload(site),
            "items": [],
            "total": 0,
        }

    items = suggest(db, query, limit=limit) if query else []
    return {
        "kind": "query",
        "query": query,
        "url": None,
        "host": "",
        "detected_site": None,
        "items": items,
        "total": len(items),
    }
