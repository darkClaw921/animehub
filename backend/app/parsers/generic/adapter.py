"""Универсальный разбор произвольной страницы.

Работает каскадом: сначала пробуем машиночитаемую разметку, и только если её нет —
эвристику по ссылкам. Именно этот адаптер отвечает за обещание «ссылка с любого сайта»,
и он же честно возвращает пустой результат, когда серий на странице не видно.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import AsyncIterator, Iterable
from collections import defaultdict
from typing import Any
from urllib.parse import urljoin, urlsplit

from selectolax.parser import HTMLParser

from app.net.client import LIMIT_HTML, detect_block
from app.parsers.base import SourceAdapter
from app.parsers.normalize import (
    clean_display_title,
    detect_category,
    parse_air_date,
    parse_duration,
    parse_episode_number,
    parse_season,
)
from app.parsers.types import (
    Capability,
    EpisodeRef,
    LinkVerdict,
    SourceRef,
    StreamRef,
    TitleCandidate,
)
from app.security.sanitize import clean_description, clean_title

log = logging.getLogger(__name__)

MAX_PAGES = 20
MAX_EPISODES = 2000

# встраиваемые плееры, которые встречаются на страницах серий
PLAYER_HOSTS = (
    "aniboom",
    "sibnet",
    "sovetromantica",
    "vk.com/video_ext",
    "mail.ru/video",
    "ok.ru/videoembed",
    "dzen.ru/embed",
)

_DIRECT_STREAM_RE = re.compile(r"https?://[^\s\"'<>]+?\.(?:m3u8|mp4)(?:\?[^\s\"'<>]*)?", re.I)
_NEXT_PAGE_SELECTORS = ("link[rel=next]", ".pagination a", ".pager a", "a.next", "a[rel=next]")


class GenericHtmlAdapter(SourceAdapter):
    slug = "generic"
    site_slug = ""
    domains = ()  # подходит для любого домена, выбирается последним
    capabilities = frozenset({Capability.TITLE, Capability.EPISODE_LIST})
    priority = 1000

    # --- загрузка ---

    async def _load(self, url: str) -> tuple[HTMLParser | None, str, str]:
        """Возвращает (дерево, итоговый URL, код ошибки)."""
        try:
            result = await self.client.fetch(url, max_bytes=LIMIT_HTML)
        except Exception as exc:  # noqa: BLE001
            log.info("Универсальный разбор: %s не загружен (%s)", url, exc.__class__.__name__)
            return None, url, "fetch_failed"

        blocked = detect_block(result.status_code, result.headers, result.content)
        if blocked:
            return None, result.url, blocked
        if result.status_code >= 400:
            return None, result.url, f"http_{result.status_code}"

        return HTMLParser(result.text), result.url, ""

    # --- проверка ссылки ---

    async def inspect_link(self, url: str) -> LinkVerdict:
        host = (urlsplit(url).hostname or "").removeprefix("www.")
        verdict = LinkVerdict(
            url=url,
            normalized_url=url,
            site_slug="",
            site_name=host,
            support_level="generic",
            supported=True,
        )

        tree, final_url, error = await self._load(url)
        verdict.normalized_url = final_url

        if error:
            verdict.supported = False
            verdict.error_code = error
            verdict.error_message = (
                "Дополнительный источник недоступен — сайт закрыл доступ. "
                "Импорт продолжится без него."
                if error in ("cloudflare_challenge", "ddos_guard", "http_403")
                else "Страница не открылась"
            )
            return verdict

        assert tree is not None
        episodes = list(self._collect_episode_links(tree, final_url))
        verdict.url_kind = "title" if len(episodes) >= 2 else "unknown"
        verdict.note = (
            f"Ссылка валидна · страница разобрана · найдено ссылок на серии: {len(episodes)}"
            if episodes
            else "Страница открылась, но список серий на ней не найден"
        )
        return verdict

    # --- метаданные ---

    async def fetch_title(self, url: str) -> TitleCandidate | None:
        tree, final_url, error = await self._load(url)
        if tree is None:
            del error
            return None

        jsonld = self._jsonld_objects(tree)
        title = self._title_from_jsonld(jsonld) or self._title_from_meta(tree)
        if not title:
            return None

        host = (urlsplit(final_url).hostname or "").removeprefix("www.")
        candidate = TitleCandidate(
            source=SourceRef(site_slug="", url=final_url),
            title_ru=clean_title(title),
            title_romaji="",
            description=clean_description(self._description(tree, jsonld)),
            poster_url=self._poster(tree, jsonld, final_url),
            kind=detect_category(title) if detect_category(title) != "regular" else "tv",
        )
        year = self._year(tree, jsonld)
        if year:
            candidate.year = year
        candidate.external_ids = {}
        log.debug("Универсальный разбор: %s → %s", host, candidate.display_title)
        return candidate

    # --- серии ---

    async def fetch_episodes(
        self, url: str, title: TitleCandidate | None
    ) -> AsyncIterator[EpisodeRef]:
        seen: set[tuple[int, str, int, int]] = set()
        page_url = url
        pages = 0
        emitted = 0

        while page_url and pages < MAX_PAGES and emitted < MAX_EPISODES:
            tree, final_url, error = await self._load(page_url)
            if tree is None:
                log.info("Универсальный разбор: страница %s пропущена (%s)", page_url, error)
                return

            pages += 1
            season_hint = parse_season(self._page_title(tree))

            from_markup = list(self._episodes_from_jsonld(tree, final_url, season_hint))
            candidates = from_markup or list(
                self._episodes_from_anchors(tree, final_url, season_hint)
            )

            for episode in candidates:
                if episode.key in seen:
                    continue
                seen.add(episode.key)
                if title and title.year and not episode.aired_at:
                    pass
                emitted += 1
                yield episode
                if emitted >= MAX_EPISODES:
                    return

            next_url = self._next_page(tree, final_url)
            page_url = next_url if next_url and next_url != final_url else ""

    # --- разметка ---

    @staticmethod
    def _jsonld_objects(tree: HTMLParser) -> list[dict[str, Any]]:
        objects: list[dict[str, Any]] = []
        for node in tree.css('script[type="application/ld+json"]'):
            raw = node.text(strip=True)
            if not raw:
                continue
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                continue

            stack: list[Any] = [data]
            while stack:
                item = stack.pop()
                if isinstance(item, list):
                    stack.extend(item)
                elif isinstance(item, dict):
                    objects.append(item)
                    if "@graph" in item:
                        stack.append(item["@graph"])
        return objects

    @staticmethod
    def _types(obj: dict[str, Any]) -> set[str]:
        raw = obj.get("@type") or obj.get("type") or ""
        if isinstance(raw, list):
            return {str(t).lower() for t in raw}
        return {str(raw).lower()}

    def _title_from_jsonld(self, objects: Iterable[dict[str, Any]]) -> str:
        for obj in objects:
            if self._types(obj) & {"tvseries", "tvseason", "movie", "videoobject", "creativework"}:
                name = obj.get("name") or obj.get("headline")
                if isinstance(name, str) and name.strip():
                    return clean_display_title(name)
        return ""

    @staticmethod
    def _meta(tree: HTMLParser, *names: str) -> str:
        for name in names:
            node = tree.css_first(f'meta[property="{name}"]') or tree.css_first(
                f'meta[name="{name}"]'
            )
            if node:
                content = node.attributes.get("content") or ""
                if content.strip():
                    return content.strip()
        return ""

    def _title_from_meta(self, tree: HTMLParser) -> str:
        title = self._meta(tree, "og:title", "twitter:title")
        if not title:
            node = tree.css_first("h1") or tree.css_first("title")
            title = node.text(strip=True) if node else ""
        return clean_display_title(title)

    def _page_title(self, tree: HTMLParser) -> str:
        node = tree.css_first("h1") or tree.css_first("title")
        return node.text(strip=True) if node else ""

    def _description(self, tree: HTMLParser, objects: list[dict[str, Any]]) -> str:
        for obj in objects:
            if isinstance(obj.get("description"), str) and obj["description"].strip():
                return obj["description"]
        return self._meta(tree, "og:description", "description")

    def _poster(self, tree: HTMLParser, objects: list[dict[str, Any]], base: str) -> str:
        for obj in objects:
            image = obj.get("image")
            if isinstance(image, dict):
                image = image.get("url")
            if isinstance(image, list) and image:
                image = image[0] if isinstance(image[0], str) else None
            if isinstance(image, str) and image.strip():
                return urljoin(base, image)
        og = self._meta(tree, "og:image")
        return urljoin(base, og) if og else ""

    def _year(self, tree: HTMLParser, objects: list[dict[str, Any]]) -> int | None:
        for obj in objects:
            for key in ("datePublished", "startDate", "dateCreated"):
                parsed = parse_air_date(obj.get(key))
                if parsed:
                    return parsed.year
        text = self._page_title(tree)
        match = re.search(r"\b(19[7-9]\d|20[0-4]\d)\b", text)
        return int(match.group(1)) if match else None

    def _episodes_from_jsonld(
        self, tree: HTMLParser, base: str, season_hint: int
    ) -> Iterable[EpisodeRef]:
        for obj in self._jsonld_objects(tree):
            episodes = obj.get("episode")
            if isinstance(episodes, dict):
                episodes = [episodes]
            if not isinstance(episodes, list):
                continue

            season_no = int(obj.get("seasonNumber") or season_hint or 1)
            for raw in episodes:
                if not isinstance(raw, dict):
                    continue
                number = raw.get("episodeNumber")
                if number is None:
                    parsed = parse_episode_number(str(raw.get("name", "")))
                    number = parsed[0] if parsed else None
                if number is None:
                    continue

                url_value = raw.get("url") or ""
                yield EpisodeRef(
                    number=int(float(number)),
                    season=season_no,
                    title=clean_title(raw.get("name")),
                    description=clean_description(raw.get("description")),
                    duration_sec=parse_duration(raw.get("timeRequired") or raw.get("duration")),
                    aired_at=parse_air_date(raw.get("datePublished")),
                    page_url=urljoin(base, url_value) if url_value else base,
                    confidence=0.95,
                    issues=["no_stream"],
                )

    def _collect_episode_links(
        self, tree: HTMLParser, base: str
    ) -> list[tuple[str, str, tuple[int, int]]]:
        """Ссылки, похожие на серии: (текст, абсолютный адрес, разобранный номер)."""
        found: list[tuple[str, str, tuple[int, int]]] = []
        for node in tree.css("a[href]"):
            href = node.attributes.get("href") or ""
            if not href or href.startswith(("#", "javascript:", "mailto:")):
                continue
            text = node.text(strip=True)
            parsed = parse_episode_number(text) or parse_episode_number(href)
            if parsed:
                found.append((text, urljoin(base, href), parsed))
        return found

    def _episodes_from_anchors(
        self, tree: HTMLParser, base: str, season_hint: int
    ) -> Iterable[EpisodeRef]:
        """Основная рабочая эвристика: ищем самую крупную группу однотипных ссылок.

        Ссылки группируются по «форме» адреса — номер серии в пути заменяется на #.
        Настоящий список серий почти всегда даёт самую большую группу с растущими номерами,
        а меню, реклама и «похожее» рассыпаются по мелким группам.
        """
        groups: dict[str, list[tuple[str, str, tuple[int, int]]]] = defaultdict(list)
        for text, href, parsed in self._collect_episode_links(tree, base):
            shape = re.sub(r"\d+", "#", urlsplit(href).path)
            groups[shape].append((text, href, parsed))

        if not groups:
            return

        best = max(groups.values(), key=len)
        if len(best) < 2:
            return

        numbers = sorted({p[0] for _, _, p in best})
        if len(numbers) < 2:
            return

        for text, href, (number, sub_number) in best:
            title = clean_display_title(re.sub(r"\d+", " ", text)) if text else ""
            yield EpisodeRef(
                number=number,
                sub_number=sub_number,
                season=parse_season(text) or season_hint or 1,
                category=detect_category(text),
                title=clean_title(title),
                page_url=href,
                confidence=0.5,
                issues=["no_title"] if not title else [],
            )

    def _next_page(self, tree: HTMLParser, base: str) -> str:
        for selector in _NEXT_PAGE_SELECTORS:
            for node in tree.css(selector):
                text = node.text(strip=True).lower()
                href = node.attributes.get("href") or ""
                if not href:
                    continue
                if selector in ("link[rel=next]", "a[rel=next]", "a.next") or text in (
                    "»",
                    "→",
                    "вперёд",
                    "вперед",
                    "далее",
                    "next",
                ):
                    return urljoin(base, href)
        return ""

    @staticmethod
    def find_players(html: str, base: str) -> list[StreamRef]:
        """Прямые ссылки на поток и встроенные плееры на странице серии."""
        streams: list[StreamRef] = []
        for match in _DIRECT_STREAM_RE.finditer(html):
            url = match.group(0)
            streams.append(
                StreamRef(url=url, kind="hls" if ".m3u8" in url else "mp4")
            )

        tree = HTMLParser(html)
        for node in tree.css("iframe[src], iframe[data-src]"):
            src = node.attributes.get("src") or node.attributes.get("data-src") or ""
            if src and any(host in src for host in PLAYER_HOSTS):
                streams.append(StreamRef(url=urljoin(base, src), kind="hls"))
        return streams
