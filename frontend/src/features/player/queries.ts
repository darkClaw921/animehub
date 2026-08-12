/** Запросы плеера: резолв адреса в серию, зеркала, билет потока и сохранение позиции. */

import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, apiFetch } from '@/shared/api/client'
import { qk } from '@/shared/api/queryKeys'
import type {
  EpisodeDetail,
  EpisodeLookup,
  MirrorsResponse,
  NextEpisodesResponse,
  ProgressSaveResponse,
  StreamTicket,
} from '@/features/player/types'

/**
 * Пока грузятся данные соседней серии, на экране остаются прежние.
 *
 * Иначе блоки под плеером на долю секунды схлопываются в скелетоны, страница
 * становится короче, браузер подрезает прокрутку — и переключение серии выглядит
 * рывком, даже если новые данные пришли мгновенно.
 */
const KEEP_WHILE_LOADING = { placeholderData: keepPreviousData } as const

/** /watch/:animeId/s1/e12 → episode_id. Без него остальные запросы не стартуют. */
export function useEpisodeLookup(animeRef: string, season: number, number: number) {
  return useQuery({
    queryKey: qk.episode.lookup(animeRef, season, number),
    queryFn: () =>
      api.get<EpisodeLookup>(`/anime/${encodeURIComponent(animeRef)}/episodes/lookup`, {
        season,
        number,
      }),
    enabled: Boolean(animeRef) && Number.isFinite(number),
    ...KEEP_WHILE_LOADING,
  })
}

export function useEpisodeDetail(episodeId: number | undefined) {
  return useQuery({
    queryKey: qk.episode.detail(episodeId ?? 0),
    queryFn: () => api.get<EpisodeDetail>(`/episodes/${episodeId}`),
    enabled: Boolean(episodeId),
    ...KEEP_WHILE_LOADING,
  })
}

export function useEpisodeMirrors(episodeId: number | undefined) {
  return useQuery({
    queryKey: qk.episode.mirrors(episodeId ?? 0),
    queryFn: () => api.get<MirrorsResponse>(`/episodes/${episodeId}/mirrors`),
    enabled: Boolean(episodeId),
    ...KEEP_WHILE_LOADING,
  })
}

/**
 * Билет живёт ограниченное время, поэтому кеш короткий: по истечении срока
 * плеер перезапрашивает ссылку и продолжает с сохранённой позиции.
 */
export function useStreamTicket(
  episodeId: number | undefined,
  mirrorId: number | undefined,
  quality: string | undefined,
) {
  return useQuery({
    queryKey: qk.episode.stream(episodeId ?? 0, mirrorId, quality),
    queryFn: () =>
      api.get<StreamTicket>(`/episodes/${episodeId}/stream`, {
        mirror_id: mirrorId,
        quality,
      }),
    enabled: Boolean(episodeId),
    staleTime: 60_000,
    retry: false,
  })
}

export function useNextEpisodes(episodeId: number | undefined) {
  return useQuery({
    queryKey: qk.episode.next(episodeId ?? 0),
    queryFn: () => api.get<NextEpisodesResponse>(`/episodes/${episodeId}/next`),
    enabled: Boolean(episodeId),
    ...KEEP_WHILE_LOADING,
  })
}

export interface SaveProgressVars {
  episodeId: number
  position_sec: number
  duration_sec?: number
  mirror_id?: number
  quality?: string
  audio_label?: string
}

export function useSaveProgress() {
  return useMutation({
    mutationFn: ({ episodeId, ...body }: SaveProgressVars) =>
      api.put<ProgressSaveResponse>(`/progress/episodes/${episodeId}`, body),
  })
}

/** Финальное сохранение при закрытии вкладки — обычный запрос не успевает уйти. */
export function saveProgressBeacon(vars: SaveProgressVars): void {
  const { episodeId, ...body } = vars
  void apiFetch(`/progress/episodes/${episodeId}`, {
    method: 'PUT',
    body,
    keepalive: true,
  }).catch(() => undefined)
}

export function useMarkWatched() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ episodeId, watched }: { episodeId: number; watched: boolean }) =>
      api.post<ProgressSaveResponse>(`/progress/episodes/${episodeId}/watched`, { watched }),
    onSuccess: (_data, vars) => {
      queryClient.invalidateQueries({ queryKey: qk.episode.detail(vars.episodeId) })
      queryClient.invalidateQueries({ queryKey: qk.episode.next(vars.episodeId) })
      queryClient.invalidateQueries({ queryKey: ['anime'] })
      queryClient.invalidateQueries({ queryKey: ['lists'] })
    },
  })
}

/** Жалоба на зеркало: сервер понижает его health и отзывает выданные билеты. */
export function useReportMirror() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ episodeId, mirrorId }: { episodeId: number; mirrorId: number }) =>
      api.post(`/episodes/${episodeId}/mirrors/${mirrorId}/report`, {}),
    onSuccess: (_data, vars) => {
      queryClient.invalidateQueries({ queryKey: qk.episode.mirrors(vars.episodeId) })
    },
  })
}
