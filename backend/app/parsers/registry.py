"""Реестр адаптеров: по домену ссылки выбирается способ разбора."""

from __future__ import annotations

from urllib.parse import urlsplit

from app.net.client import SafeAsyncClient
from app.parsers.base import SourceAdapter


def _build_adapters(client: SafeAsyncClient) -> list[SourceAdapter]:
    # импорт внутри функции, чтобы не ловить циклические зависимости модулей
    from app.parsers.adapters.anilibria import AniLibriaAdapter
    from app.parsers.adapters.anilist import AniListAdapter
    from app.parsers.adapters.anime365 import Anime365Adapter
    from app.parsers.adapters.animelib import AnimeLibAdapter
    from app.parsers.adapters.jikan import JikanAdapter
    from app.parsers.adapters.shikimori import ShikimoriAdapter
    from app.parsers.adapters.yummyanime import YummyAnimeAdapter
    from app.parsers.generic.adapter import GenericHtmlAdapter
    from app.parsers.generic.profile_runner import ProfileAdapter

    adapters: list[SourceAdapter] = [
        AniLibriaAdapter(client),
        AniListAdapter(client),
        ShikimoriAdapter(client),
        JikanAdapter(client),
        # сайты, чью разметку разобрать нельзя — она рисуется в браузере или закрыта
        # формой входа, — но чьё собственное API отвечает и отдаёт список серий
        Anime365Adapter(client),
        AnimeLibAdapter(client),
        YummyAnimeAdapter(client),
    ]
    adapters.extend(ProfileAdapter.load_all(client))
    # универсальный разбор — последний рубеж, поэтому наибольший приоритет-число
    adapters.append(GenericHtmlAdapter(client))
    return sorted(adapters, key=lambda a: a.priority)


class AdapterRegistry:
    def __init__(self, client: SafeAsyncClient) -> None:
        self.client = client
        self._adapters = _build_adapters(client)

    @property
    def adapters(self) -> list[SourceAdapter]:
        return list(self._adapters)

    def for_url(self, url: str) -> SourceAdapter:
        """Специализированный адаптер, если домен знаком, иначе универсальный разбор."""
        host = (urlsplit(url).hostname or "").lower().removeprefix("www.")
        for adapter in self._adapters:
            if adapter.domains and adapter.can_handle(host):
                return adapter
        return self._adapters[-1]

    def by_slug(self, slug: str) -> SourceAdapter | None:
        for adapter in self._adapters:
            if adapter.slug == slug:
                return adapter
        return None

    def metadata_adapters(self) -> list[SourceAdapter]:
        """Источники метаданных для распознавания тайтла, в порядке надёжности."""
        order = ("anilist", "anilibria", "shikimori", "jikan")
        found = []
        for slug in order:
            adapter = self.by_slug(slug)
            if adapter is not None:
                found.append(adapter)
        return found
