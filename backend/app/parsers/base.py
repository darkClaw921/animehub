"""Интерфейс адаптера источника и общий реестр."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator

from app.net.client import SafeAsyncClient
from app.parsers.types import Capability, EpisodeRef, LinkVerdict, TitleCandidate


class SourceAdapter(ABC):
    """Базовый адаптер. Один адаптер — один способ получить данные о тайтле и сериях."""

    slug: str = ""
    site_slug: str = ""
    domains: tuple[str, ...] = ()
    capabilities: frozenset[Capability] = frozenset()
    priority: int = 100  # меньше — раньше проверяется

    def __init__(self, client: SafeAsyncClient) -> None:
        self.client = client

    def can_handle(self, host: str) -> bool:
        host = host.lower().removeprefix("www.")
        return any(host == d or host.endswith("." + d) for d in self.domains)

    @abstractmethod
    async def inspect_link(self, url: str) -> LinkVerdict:
        """Быстрая проверка ссылки: наш ли это сайт, страница тайтла или серии."""

    @abstractmethod
    async def fetch_title(self, url: str) -> TitleCandidate | None:
        """Метаданные тайтла по ссылке."""

    @abstractmethod
    def fetch_episodes(self, url: str, title: TitleCandidate | None) -> AsyncIterator[EpisodeRef]:
        """Асинхронный генератор серий — интерфейс потоковый, чтобы лог импорта шёл вживую."""

    async def search(self, query: str, *, limit: int = 10) -> list[TitleCandidate]:
        """Поиск тайтла по названию. Поддерживают не все источники."""
        del query, limit
        return []
