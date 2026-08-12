/** Запросы карточки тайтла. Все ручки принимают ref — это id либо slug из адреса. */

import { useQuery } from '@tanstack/react-query'

import { api } from '@/shared/api/client'
import { qk } from '@/shared/api/queryKeys'
import type {
  AnimeDetail,
  AnimeSourcesResponse,
  EpisodeSort,
  EpisodesPage,
  SeasonsResponse,
  SimilarResponse,
} from '@/features/anime/types'

export interface EpisodesParams {
  season: number | null
  category: string
  sort: EpisodeSort
  page: number
  per_page: number
}

export function useAnimeDetail(ref: string) {
  return useQuery({
    queryKey: qk.anime.detail(ref),
    queryFn: () => api.get<AnimeDetail>(`/anime/${encodeURIComponent(ref)}`),
    enabled: Boolean(ref),
  })
}

export function useAnimeSeasons(ref: string) {
  return useQuery({
    queryKey: qk.anime.seasons(ref),
    queryFn: () => api.get<SeasonsResponse>(`/anime/${encodeURIComponent(ref)}/seasons`),
    enabled: Boolean(ref),
  })
}

export function useAnimeEpisodes(ref: string, params: EpisodesParams) {
  return useQuery({
    queryKey: qk.anime.episodes(ref, params as unknown as Record<string, unknown>),
    queryFn: () =>
      api.get<EpisodesPage>(`/anime/${encodeURIComponent(ref)}/episodes`, {
        season: params.season ?? undefined,
        category: params.category,
        sort: params.sort,
        page: params.page,
        per_page: params.per_page,
      }),
    enabled: Boolean(ref),
    placeholderData: (previous) => previous,
  })
}

export function useAnimeSources(ref: string) {
  return useQuery({
    queryKey: qk.anime.sources(ref),
    queryFn: () => api.get<AnimeSourcesResponse>(`/anime/${encodeURIComponent(ref)}/sources`),
    enabled: Boolean(ref),
  })
}

export function useAnimeSimilar(ref: string) {
  return useQuery({
    queryKey: qk.anime.similar(ref),
    queryFn: () => api.get<SimilarResponse>(`/anime/${encodeURIComponent(ref)}/similar`),
    enabled: Boolean(ref),
  })
}
