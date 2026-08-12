"""Разбор сайта по декларативному описанию.

Профиль — это yaml-файл с селекторами. Добавление нового сайта не требует кода:
достаточно положить файл в parsers/profiles и завести строку в справочнике источников.
"""

from __future__ import annotations

import logging
import re
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlsplit

import yaml
from selectolax.parser import HTMLParser

from app.net.client import LIMIT_HTML, detect_block
from app.net.encoding import decode_body
from app.parsers.base import SourceAdapter
from app.parsers.generic.adapter import GenericHtmlAdapter
from app.parsers.normalize import (
    clean_display_title,
    detect_category,
    parse_episode_number,
    parse_season,
)
from app.parsers.types import (
    Capability,
    EpisodeRef,
    LinkVerdict,
    SourceRef,
    TitleCandidate,
)
from app.security.sanitize import clean_description, clean_title

log = logging.getLogger(__name__)

PROFILES_DIR = Path(__file__).parent.parent / "profiles"


class ProfileAdapter(SourceAdapter):
    """Адаптер, целиком описанный данными профиля."""

    capabilities = frozenset(
        {Capability.TITLE, Capability.EPISODE_LIST, Capability.EPISODE_TITLES}
    )
    priority = 50

    def __init__(self, client, profile: dict[str, Any]) -> None:  # noqa: ANN001
        super().__init__(client)
        self.profile = profile
        self.slug = profile["slug"]
        self.site_slug = profile.get("site_slug", profile["slug"])
        self.domains = tuple(profile.get("domains", ()))
        self.encoding: str = profile.get("encoding", "")

    @classmethod
    def load_all(cls, client) -> list[ProfileAdapter]:  # noqa: ANN001
        adapters: list[ProfileAdapter] = []
        if not PROFILES_DIR.is_dir():
            return adapters
        for path in sorted(PROFILES_DIR.glob("*.yaml")):
            try:
                data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
            except yaml.YAMLError:
                log.warning("Профиль %s не разобран", path.name)
                continue
            if data.get("slug") and data.get("domains"):
                adapters.append(cls(client, data))
        return adapters

    # --- загрузка страницы с учётом кодировки сайта ---

    async def _load(self, url: str) -> tuple[HTMLParser | None, str, str]:
        try:
            result = await self.client.fetch(url, max_bytes=LIMIT_HTML)
        except Exception:  # noqa: BLE001
            return None, url, "fetch_failed"

        blocked = detect_block(result.status_code, result.headers, result.content)
        if blocked:
            return None, result.url, blocked
        if result.status_code >= 400:
            return None, result.url, f"http_{result.status_code}"

        # у части сайтов страницы до сих пор в windows-1251; профиль лишь подсказывает
        # её на случай, когда сайт кодировку не объявил
        text = decode_body(
            result.content, result.headers.get("content-type"), fallback=self.encoding
        )
        return HTMLParser(text), result.url, ""

    # --- вспомогательное ---

    def _select_text(self, tree: HTMLParser, key: str) -> str:
        spec = self.profile.get(key) or {}
        selector = spec.get("selector") if isinstance(spec, dict) else spec
        if not selector:
            return ""
        node = tree.css_first(selector)
        if node is None:
            return ""

        # значение может лежать в атрибуте: og:image и подобное текстом не отдаётся
        attr = spec.get("attr") if isinstance(spec, dict) else None
        text = (node.attributes.get(attr) or "") if attr else node.text(strip=True)

        if isinstance(spec, dict):
            for junk in spec.get("strip") or []:
                text = re.sub(re.escape(junk), "", text, flags=re.IGNORECASE)
            # для того, что меняется от тайтла к тайтлу: счётчик серий, пометка озвучки
            if spec.get("strip_regex"):
                text = re.sub(spec["strip_regex"], " ", text, flags=re.IGNORECASE)
            # заголовок вида «Русское название / Romaji» — две записи в одной строке
            if spec.get("split") and spec["split"] in text:
                parts = [p.strip() for p in text.split(spec["split"]) if p.strip()]
                if parts:
                    text = parts[-1] if spec.get("take") == "last" else parts[0]

        return text.strip() if attr else clean_display_title(text)

    def _select_year(self, tree: HTMLParser) -> int | None:
        raw = self._select_text(tree, "year")
        match = re.search(r"(19|20)\d{2}", raw)
        if match is None:
            return None
        year = int(match.group(0))
        return year if 1950 <= year <= 2100 else None

    async def inspect_link(self, url: str) -> LinkVerdict:
        host = (urlsplit(url).hostname or "").removeprefix("www.")
        verdict = LinkVerdict(
            url=url,
            normalized_url=url,
            site_slug=self.site_slug,
            site_name=self.profile.get("name", host),
            support_level="profile",
            supported=True,
        )

        tree, final_url, error = await self._load(url)
        verdict.normalized_url = final_url
        if tree is None:
            verdict.supported = False
            verdict.error_code = error
            verdict.error_message = (
                "Дополнительный источник недоступен — сайт закрыл доступ. "
                "Импорт продолжится без него."
                if error in ("cloudflare_challenge", "ddos_guard", "http_403")
                else "Страница не открылась"
            )
            return verdict

        episodes = await self._collect(tree, final_url)
        verdict.url_kind = "title" if episodes else "unknown"
        verdict.note = (
            f"Ссылка валидна · страница тайтла · в списке источника {len(episodes)} эпизодов"
            if episodes
            else "Страница открылась, но список серий по профилю сайта не найден"
        )
        return verdict

    async def fetch_title(self, url: str) -> TitleCandidate | None:
        tree, final_url, _ = await self._load(url)
        if tree is None:
            return None

        title = self._select_text(tree, "title")
        if not title:
            generic = GenericHtmlAdapter(self.client)
            title = generic._title_from_meta(tree)  # noqa: SLF001
        if not title:
            return None

        description = self._select_text(tree, "description")
        poster = self._select_text(tree, "poster")
        return TitleCandidate(
            source=SourceRef(site_slug=self.site_slug, url=final_url),
            title_ru=clean_title(title),
            title_romaji=clean_title(self._select_text(tree, "title_romaji")),
            year=self._select_year(tree),
            poster_url=urljoin(final_url, poster) if poster else "",
            description=clean_description(description),
            kind="tv",
        )

    async def _collect(self, tree: HTMLParser, base: str) -> list[EpisodeRef]:
        """Список серий тайтла — тем способом, каким его хранит конкретный сайт.

        Разметка со ссылками — самый частый случай, но далеко не единственный: список
        бывает и строкой javascript, и вовсе не на этой странице, а внутри плеера.
        """
        spec = self.profile.get("episodes") or {}
        if spec.get("script_map"):
            return self._episodes_from_script(tree, base)
        if spec.get("player"):
            return await self._episodes_from_player(tree, base)
        return self._episodes(tree, base)

    def _episodes_from_script(self, tree: HTMLParser, base: str) -> list[EpisodeRef]:
        """Серии, перечисленные javascript-объектом вида var data = {"1 серия": "id"}.

        Разбираем парами ключ-значение, а не json.loads: в таких объектах регулярно
        встречается запятая перед закрывающей скобкой, на которой строгий разбор падает.
        """
        spec = (self.profile.get("episodes") or {}).get("script_map") or {}
        variable = spec.get("var")
        if not variable:
            return []

        source = ""
        for node in tree.css("script"):
            text = node.text()
            if f"{variable}" in text and "{" in text:
                match = re.search(
                    rf"\b{re.escape(variable)}\s*=\s*\{{(.*?)\}}\s*;", text, re.DOTALL
                )
                if match:
                    source = match.group(1)
                    break
        if not source:
            return []

        number_re = re.compile(spec["number_regex"], re.IGNORECASE) if spec.get("number_regex") else None
        episodes: list[EpisodeRef] = []
        seen: set[tuple[int, str, int, int]] = set()

        for key, value in re.findall(r'"([^"]+)"\s*:\s*"([^"]*)"', source):
            number = sub_number = None
            if number_re:
                match = number_re.search(key)
                if match:
                    number, sub_number = int(match.group(1)), 0
            if number is None:
                parsed = parse_episode_number(key)
                if parsed:
                    number, sub_number = parsed
            if number is None:
                continue

            episode = EpisodeRef(
                number=number,
                sub_number=sub_number or 0,
                season=parse_season(self._select_text(tree, "title")) or 1,
                category=detect_category(key),
                title="",
                page_url=base,
                external_key=value,
                confidence=0.8,
                issues=["no_title"],
            )
            if episode.key in seen:
                continue
            seen.add(episode.key)
            episodes.append(episode)
        return episodes

    async def _episodes_from_player(self, tree: HTMLParser, base: str) -> list[EpisodeRef]:
        """Серии со страницы встроенного плеера.

        Часть сайтов на своей странице тайтла списка вообще не держит — там стоит один
        плеер, а перечень серий отдаёт уже он сам, отдельным документом.
        """
        spec = (self.profile.get("episodes") or {}).get("player") or {}
        frame_selector = spec.get("iframe")
        if not frame_selector:
            return []

        node = tree.css_first(frame_selector)
        raw = (node.attributes.get("src") or "") if node is not None else ""
        if not raw:
            return []

        player_url = urljoin(base, raw)
        player_tree, player_final, error = await self._load(player_url)
        if player_tree is None:
            log.info("Профиль %s: плеер %s не открылся (%s)", self.slug, player_url, error)
            return []

        # номера и названия берём из плеера, а страницей серии остаётся сам тайтл:
        # адрес внутри плеера живёт недолго и ссылкой для пользователя быть не может
        nested = dict(self.profile.get("episodes") or {})
        nested.pop("player", None)
        return self._episodes(
            player_tree, player_final, spec={**nested, **spec}, page_url_override=base
        )

    def _episodes(
        self,
        tree: HTMLParser,
        base: str,
        *,
        spec: dict[str, Any] | None = None,
        page_url_override: str = "",
    ) -> list[EpisodeRef]:
        spec = spec if spec is not None else (self.profile.get("episodes") or {})
        link_selector = spec.get("link")
        if not link_selector:
            return []

        container = spec.get("container")
        roots = tree.css(container) if container else [tree.body or tree.root]
        number_re = re.compile(spec["number_regex"], re.IGNORECASE) if spec.get("number_regex") else None
        season_re = re.compile(spec["season_regex"], re.IGNORECASE) if spec.get("season_regex") else None
        number_attr = spec.get("number_attr") or ""
        embed_attr = spec.get("embed_attr") or ""
        require_embed = bool(spec.get("require_embed"))
        page_host = (urlsplit(base).hostname or "").lower()

        page_season = parse_season(self._select_text(tree, "title"))
        episodes: list[EpisodeRef] = []
        seen: set[tuple[int, str, int, int]] = set()

        for root in roots:
            if root is None:
                continue
            for node in root.css(link_selector):
                href = node.attributes.get("href") or ""
                text = node.text(strip=True)
                haystack = f"{text} {href}"

                number = sub_number = None
                if number_attr:
                    raw_number = (node.attributes.get(number_attr) or "").strip()
                    if raw_number.isdigit():
                        number = int(raw_number)
                        sub_number = 0
                if number is None and number_re:
                    match = number_re.search(haystack)
                    if match:
                        number = int(match.group(1))
                        sub_number = 0
                if number is None:
                    parsed = parse_episode_number(text) or parse_episode_number(href)
                    if parsed:
                        number, sub_number = parsed
                if number is None:
                    continue

                season = page_season
                if season_re:
                    season_match = season_re.search(haystack)
                    if season_match:
                        season = int(season_match.group(1))

                embed = self._embed_url(node, embed_attr, base, page_host)
                # ссылка на плеер обязательна там, где список серий на сайте длиннее
                # вышедшего: у ещё не вышедших серий вместо плеера стоит «уведомить»
                if require_embed and not embed:
                    continue

                title = ""
                if spec.get("title_from") == "anchor_text_minus_number":
                    title = clean_display_title(re.sub(r"\d+", " ", text))

                episode = EpisodeRef(
                    number=number,
                    sub_number=sub_number or 0,
                    season=season or 1,
                    category=detect_category(text),
                    title=clean_title(title),
                    page_url=page_url_override or (urljoin(base, href) if href else base),
                    embed_url=embed,
                    confidence=0.8,
                    issues=["no_title"] if not title else [],
                )
                if episode.key in seen:
                    continue
                seen.add(episode.key)
                episodes.append(episode)

        return episodes

    @staticmethod
    def _embed_url(node, attr: str, base: str, page_host: str) -> str:  # noqa: ANN001
        """Адрес встраиваемого плеера из атрибута ссылки.

        Плеер всегда живёт на отдельном хосте. Адрес внутри самого сайта — это не поток,
        а служебная страница вроде «сообщить о выходе», и потоком считаться не должен.
        """
        if not attr:
            return ""
        raw = (node.attributes.get(attr) or "").strip()
        if not raw:
            return ""
        absolute = urljoin(base, raw)
        parts = urlsplit(absolute)
        if parts.scheme not in ("http", "https"):
            return ""
        host = (parts.hostname or "").lower()
        return absolute if host and host != page_host else ""

    async def fetch_episodes(
        self, url: str, title: TitleCandidate | None
    ) -> AsyncIterator[EpisodeRef]:
        del title
        tree, final_url, _ = await self._load(url)
        if tree is None:
            return
        for episode in await self._collect(tree, final_url):
            yield episode
