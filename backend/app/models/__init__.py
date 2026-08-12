"""Реэкспорт моделей: Alembic и приложение импортируют их отсюда."""

from app.db.base import Base
from app.models.anime import (
    Anime,
    AnimeAlias,
    AnimeExternalId,
    AnimeGenre,
    FacetCount,
    Genre,
)
from app.models.episode import Episode, EpisodeSkip, EpisodeSource, EpisodeSourceTrack
from app.models.importing import (
    ImportJob,
    ImportJobCandidate,
    ImportJobEpisode,
    ImportJobEvent,
    ImportJobLink,
)
from app.models.schedule import ScheduleEntry, SyncRun
from app.models.source import AnimeSource, DomainBlocklist, SourceSite
from app.models.system import ParseCache, ResolvedStream, StreamContext, TaskQueue
from app.models.user import AuthSession, User
from app.models.userdata import EpisodeEvent, UserAnimeList, WatchProgress

__all__ = [
    "Anime",
    "AnimeAlias",
    "AnimeExternalId",
    "AnimeGenre",
    "AnimeSource",
    "AuthSession",
    "Base",
    "DomainBlocklist",
    "Episode",
    "EpisodeEvent",
    "EpisodeSkip",
    "EpisodeSource",
    "EpisodeSourceTrack",
    "FacetCount",
    "Genre",
    "ImportJob",
    "ImportJobCandidate",
    "ImportJobEpisode",
    "ImportJobEvent",
    "ImportJobLink",
    "ParseCache",
    "ResolvedStream",
    "ScheduleEntry",
    "SourceSite",
    "StreamContext",
    "SyncRun",
    "TaskQueue",
    "User",
    "UserAnimeList",
    "WatchProgress",
]
