/** Ключи кеша react-query в одном месте, чтобы инвалидация не расползалась по файлам. */

export const qk = {
  auth: {
    me: ['auth', 'me'] as const,
    policy: ['auth', 'policy'] as const,
  },
  meta: {
    features: ['meta', 'features'] as const,
    summary: ['meta', 'summary'] as const,
    sites: ['meta', 'sites'] as const,
  },
  home: {
    landing: ['home', 'landing'] as const,
    feed: ['home', 'feed'] as const,
  },
  catalog: {
    list: (filters: Record<string, unknown>) => ['catalog', 'list', filters] as const,
    facets: ['catalog', 'facets'] as const,
    filters: ['catalog', 'filters'] as const,
  },
  anime: {
    detail: (id: string | number) => ['anime', 'detail', String(id)] as const,
    episodes: (id: string | number, params: Record<string, unknown>) =>
      ['anime', 'episodes', String(id), params] as const,
    sources: (id: string | number) => ['anime', 'sources', String(id)] as const,
    similar: (id: string | number) => ['anime', 'similar', String(id)] as const,
    seasons: (id: string | number) => ['anime', 'seasons', String(id)] as const,
  },
  episode: {
    detail: (id: number) => ['episode', 'detail', id] as const,
    mirrors: (id: number) => ['episode', 'mirrors', id] as const,
    stream: (id: number, mirrorId?: number, quality?: string) =>
      ['episode', 'stream', id, mirrorId ?? null, quality ?? null] as const,
    next: (id: number) => ['episode', 'next', id] as const,
    // длительность в ключе не для порядка: тайминги верны для конкретного рипа,
    // и у другого зеркала они другие
    skips: (id: number, durationSec: number, mirrorId?: number) =>
      ['episode', 'skips', id, durationSec, mirrorId ?? null] as const,
    lookup: (animeId: string | number, season: number, number: number) =>
      ['episode', 'lookup', String(animeId), season, number] as const,
  },
  lists: {
    counts: ['lists', 'counts'] as const,
    page: (params: Record<string, unknown>) => ['lists', 'page', params] as const,
    stats: ['lists', 'stats'] as const,
    history: ['lists', 'history'] as const,
    newEpisodes: ['lists', 'new-episodes'] as const,
    sources: ['lists', 'sources'] as const,
    continueWatching: ['lists', 'continue'] as const,
  },
  schedule: {
    week: (from: string, scope: string) => ['schedule', 'week', from, scope] as const,
    today: ['schedule', 'today'] as const,
    upcoming: ['schedule', 'upcoming'] as const,
    next: ['schedule', 'next'] as const,
  },
  importing: {
    detect: (url: string) => ['import', 'detect', url] as const,
    job: (publicId: string) => ['import', 'job', publicId] as const,
    episodesRoot: (publicId: string) => ['import', 'episodes', publicId] as const,
    episodes: (publicId: string, filter: string, page: number) =>
      ['import', 'episodes', publicId, filter, page] as const,
    candidates: (publicId: string) => ['import', 'candidates', publicId] as const,
    sites: ['import', 'sites'] as const,
  },
} as const
