/** Чтение данных экрана «Мои списки». */

import { useInfiniteQuery, useQuery } from '@tanstack/react-query'

import { api } from '@/shared/api/client'
import { qk } from '@/shared/api/queryKeys'
import type {
  ContinueResponse,
  HistoryResponse,
  ListCounts,
  ListSort,
  ListStats,
  ListStatus,
  ListsPageResponse,
  NewEpisodesResponse,
  UserSourcesResponse,
} from '@/features/lists/types'

export function useListCounts() {
  return useQuery({
    queryKey: qk.lists.counts,
    queryFn: () => api.get<ListCounts>('/me/lists/counts'),
    staleTime: 30_000,
  })
}

export function useListStats() {
  return useQuery({
    queryKey: qk.lists.stats,
    queryFn: () => api.get<ListStats>('/me/stats'),
    staleTime: 60_000,
  })
}

export function useContinueWatching(limit = 4) {
  return useQuery({
    queryKey: [...qk.lists.continueWatching, limit],
    queryFn: () => api.get<ContinueResponse>('/progress/continue', { limit }),
    staleTime: 30_000,
  })
}

export function useNewEpisodes(limit = 6) {
  return useQuery({
    queryKey: [...qk.lists.newEpisodes, limit],
    queryFn: () => api.get<NewEpisodesResponse>('/me/new-episodes', { limit }),
    staleTime: 30_000,
  })
}

export function useMySources() {
  return useQuery({
    queryKey: qk.lists.sources,
    queryFn: () => api.get<UserSourcesResponse>('/me/sources'),
    staleTime: 60_000,
  })
}

export interface WatchlistParams {
  status: ListStatus
  sort: ListSort
  q?: string
}

/** Ключ страниц таблицы: строится и здесь, и в оптимистичных правках — только через него. */
export function watchlistKey(params: WatchlistParams) {
  return qk.lists.page({ status: params.status, sort: params.sort, q: params.q ?? '' })
}

export function useWatchlist(params: WatchlistParams) {
  return useInfiniteQuery({
    queryKey: watchlistKey(params),
    queryFn: ({ pageParam }) =>
      api.get<ListsPageResponse>('/me/lists', {
        status: params.status,
        sort: params.sort,
        q: params.q,
        page: pageParam,
      }),
    initialPageParam: 1,
    getNextPageParam: (last) => (last.has_more ? last.page + 1 : undefined),
    staleTime: 15_000,
  })
}

export function useHistory(limit = 12) {
  return useInfiniteQuery({
    queryKey: [...qk.lists.history, limit],
    queryFn: ({ pageParam }) =>
      api.get<HistoryResponse>('/me/history', { limit, cursor: pageParam ?? undefined }),
    initialPageParam: null as string | null,
    getNextPageParam: (last) => last.next_cursor ?? undefined,
    staleTime: 30_000,
  })
}
