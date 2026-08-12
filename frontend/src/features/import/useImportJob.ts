/**
 * Живое состояние работы импорта.
 *
 * Единственный канал — GET /import/jobs/{pid}?after_seq=N: ответ отдаёт события ПОСЛЕ
 * переданного номера, поэтому копия лога накапливается на клиенте, а не перекачивается
 * целиком. Опрос идёт, пока статус активен; после awaiting_confirm/completed/failed он
 * прекращается сам.
 */

import { useCallback, useEffect, useMemo, useReducer, useRef, useState } from 'react'
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api } from '@/shared/api/client'
import { qk } from '@/shared/api/queryKeys'
import { looksLikeUrl, normalizeUrl } from '@/shared/lib/url'
import { formatLogEvent } from './messages'
import type { LogLine } from './messages'
import type {
  DetectResponse,
  EpisodeFilter,
  ImportAnimePreview,
  ImportJob,
  ImportSitesResponse,
  JobCandidate,
  JobEpisodesResponse,
  JobEvent,
} from './types'
import { isJobActive } from './types'

const POLL_ACTIVE_MS = 1000
const POLL_HIDDEN_MS = 5000
/** Кольцевой буфер лога: длинные сериалы дают тысячи строк, в памяти держим последние. */
const LOG_LIMIT = 500

interface LogState {
  entries: JobEvent[]
  lastSeq: number
}

type LogAction = { type: 'append'; events: JobEvent[] } | { type: 'reset' }

const EMPTY_LOG: LogState = { entries: [], lastSeq: 0 }

function logReducer(state: LogState, action: LogAction): LogState {
  if (action.type === 'reset') return EMPTY_LOG

  const fresh = action.events.filter((event) => event.seq > state.lastSeq)
  if (!fresh.length) return state

  const merged = state.entries.concat(fresh)
  const entries = merged.length > LOG_LIMIT ? merged.slice(merged.length - LOG_LIMIT) : merged
  const lastSeq = fresh.reduce((max, event) => Math.max(max, event.seq), state.lastSeq)
  return { entries, lastSeq }
}

/** Список поддерживаемых сайтов — для подписи «поддерживается N сайтов» и чипов. */
export function useImportSites() {
  return useQuery({
    queryKey: qk.importing.sites,
    queryFn: () => api.get<ImportSitesResponse>('/import/sites'),
    staleTime: 5 * 60_000,
  })
}

/** Распознавание ссылки на вводе: запрос уходит через 500 мс после последнего нажатия. */
export function useDetectUrl(rawUrl: string) {
  const [debounced, setDebounced] = useState('')

  useEffect(() => {
    const value = rawUrl.trim()
    if (!looksLikeUrl(value)) {
      setDebounced('')
      return
    }
    const timer = window.setTimeout(() => setDebounced(normalizeUrl(value)), 500)
    return () => window.clearTimeout(timer)
  }, [rawUrl])

  const query = useQuery({
    queryKey: qk.importing.detect(debounced),
    queryFn: () => api.post<DetectResponse>('/import/detect', { url: debounced }),
    enabled: debounced.length > 4,
    staleTime: 5 * 60_000,
    retry: false,
  })

  return {
    detected: debounced ? (query.data ?? null) : null,
    detecting: Boolean(debounced) && query.isFetching,
    // сравниваем с текущим вводом: пока пользователь печатает, старый ответ не показываем
    stale: debounced !== normalizeUrl(rawUrl.trim()),
  }
}

export function useCreateImportJob() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (url: string) => api.post<ImportJob>('/import/jobs', { url }),
    onSuccess: (job) => {
      queryClient.setQueryData(qk.importing.job(job.public_id), job)
    },
  })
}

export interface ImportJobState {
  job: ImportJob | undefined
  error: unknown
  isLoading: boolean
  isError: boolean
  /** Строки лога, собранные из накопленных событий. */
  logLines: LogLine[]
  /** Работа ещё выполняется — от этого зависят опрос, каретка в логе и предупреждение об уходе. */
  live: boolean
  /** Итог применения из события completed: сколько серий реально добавилось. */
  applied: { added: number; total: number; animeId: number | null } | null
  /** Что распознал сервер, когда карточки тайтла в базе ещё нет. */
  matchTitle: string
  refetch: () => void
}

export function useImportJob(publicId: string | undefined): ImportJobState {
  const [log, dispatch] = useReducer(logReducer, EMPTY_LOG)
  const seqRef = useRef(0)
  const [hidden, setHidden] = useState(() => document.hidden)

  useEffect(() => {
    seqRef.current = 0
    dispatch({ type: 'reset' })
  }, [publicId])

  useEffect(() => {
    const onVisibility = () => setHidden(document.hidden)
    document.addEventListener('visibilitychange', onVisibility)
    return () => document.removeEventListener('visibilitychange', onVisibility)
  }, [])

  const query = useQuery({
    queryKey: qk.importing.job(publicId ?? ''),
    enabled: Boolean(publicId),
    retry: false,
    staleTime: 0,
    // кеш не переживает уход со страницы: вернувшись, лог перечитываем с нуля
    gcTime: 0,
    queryFn: async () => {
      const job = await api.get<ImportJob>(`/import/jobs/${publicId}`, {
        after_seq: seqRef.current,
      })
      if (job.events.length) dispatch({ type: 'append', events: job.events })
      // сервер отдаёт события пачками: сдвигаемся по последнему полученному,
      // иначе хвост длинного лога потерялся бы вместе с пропущенными номерами
      const received = job.events.length
        ? job.events[job.events.length - 1].seq
        : job.last_event_seq
      seqRef.current = Math.max(seqRef.current, received)
      return job
    },
    refetchIntervalInBackground: true,
    refetchInterval: (q) => {
      const data = q.state.data
      if (!data) return false
      // остаток лога дочитываем даже у завершённой работы
      if (data.last_event_seq > seqRef.current) return 250
      if (!isJobActive(data.status)) return false
      return hidden ? POLL_HIDDEN_MS : POLL_ACTIVE_MS
    },
  })

  // Список серий — отдельный запрос со своим ключом, и сам по себе он не узнает,
  // что разбор нашёл новые строки. Без этого таблица оставалась пустой до перезагрузки.
  const jobClient = useQueryClient()
  const processed = query.data?.episodes_processed ?? 0
  const jobStatus = query.data?.status
  useEffect(() => {
    if (!publicId) return
    void jobClient.invalidateQueries({ queryKey: qk.importing.episodesRoot(publicId) })
  }, [jobClient, publicId, processed, jobStatus])

  const logLines = useMemo(() => {
    const lines: LogLine[] = []
    for (const event of log.entries) {
      const line = formatLogEvent(event)
      if (line) lines.push(line)
    }
    return lines
  }, [log.entries])

  const applied = useMemo(() => {
    const done = [...log.entries].reverse().find((event) => event.code === 'completed')
    if (!done) return null
    const params = done.params
    return {
      added: typeof params.added === 'number' ? params.added : 0,
      total: typeof params.total === 'number' ? params.total : 0,
      animeId: typeof params.anime_id === 'number' ? params.anime_id : null,
    }
  }, [log.entries])

  const matchTitle = useMemo(() => {
    const match = [...log.entries].reverse().find((event) => event.event === 'match_result')
    const title = match?.params.title
    return typeof title === 'string' ? title : ''
  }, [log.entries])

  const refetch = useCallback(() => {
    void query.refetch()
  }, [query])

  return {
    job: query.data,
    error: query.error,
    isLoading: query.isLoading,
    isError: query.isError,
    logLines,
    live: isJobActive(query.data?.status),
    applied,
    matchTitle,
    refetch,
  }
}

/** Карточка тайтла нужна ради постера, жанров и оригинальных названий — их нет в JobOut. */
export function useImportAnimePreview(animeId: number | null | undefined) {
  return useQuery({
    queryKey: qk.anime.detail(animeId ?? 0),
    queryFn: () => api.get<ImportAnimePreview>(`/anime/${animeId}`),
    enabled: Boolean(animeId),
    staleTime: 60_000,
    retry: false,
  })
}

export function useJobCandidates(publicId: string | undefined, enabled: boolean) {
  return useQuery({
    queryKey: qk.importing.candidates(publicId ?? ''),
    queryFn: () => api.get<{ items: JobCandidate[] }>(`/import/jobs/${publicId}/candidates`),
    enabled: Boolean(publicId) && enabled,
    staleTime: 30_000,
    retry: false,
  })
}

export function useJobEpisodes(
  publicId: string | undefined,
  filter: EpisodeFilter,
  page: number,
  live: boolean,
) {
  return useQuery({
    queryKey: qk.importing.episodes(publicId ?? '', filter, page),
    queryFn: () =>
      api.get<JobEpisodesResponse>(`/import/jobs/${publicId}/episodes`, {
        filter,
        page,
        per_page: 50,
      }),
    enabled: Boolean(publicId),
    placeholderData: keepPreviousData,
    // во время разбора таблица догоняет лог, после — обновляется только по действиям
    refetchInterval: live ? 2000 : false,
    retry: false,
  })
}

/** Общая инвалидация: и состояние работы, и все страницы таблицы серий. */
function useJobInvalidate(publicId: string) {
  const queryClient = useQueryClient()
  return useCallback(() => {
    void queryClient.invalidateQueries({ queryKey: qk.importing.job(publicId) })
    void queryClient.invalidateQueries({ queryKey: qk.importing.episodesRoot(publicId) })
  }, [queryClient, publicId])
}

export function useJobActions(publicId: string) {
  const queryClient = useQueryClient()
  const invalidate = useJobInvalidate(publicId)
  const base = `/import/jobs/${publicId}`

  const setJob = (job: ImportJob) => {
    queryClient.setQueryData(qk.importing.job(publicId), job)
    void queryClient.invalidateQueries({ queryKey: qk.importing.episodesRoot(publicId) })
  }

  const addLink = useMutation({
    mutationFn: (url: string) => api.post<ImportJob>(`${base}/links`, { url }),
    onSuccess: setJob,
  })

  const retryLink = useMutation({
    mutationFn: (linkId: number) => api.post<ImportJob>(`${base}/links/${linkId}/retry`),
    onSuccess: setJob,
  })

  const removeLink = useMutation({
    mutationFn: (linkId: number) => api.delete<{ removed: number }>(`${base}/links/${linkId}`),
    onSuccess: invalidate,
  })

  const setMatch = useMutation({
    mutationFn: (candidateId: number) =>
      api.post<ImportJob>(`${base}/match`, { candidate_id: candidateId }),
    onSuccess: (job) => {
      setJob(job)
      void queryClient.invalidateQueries({ queryKey: qk.importing.candidates(publicId) })
    },
  })

  const stop = useMutation({
    mutationFn: () => api.post<ImportJob>(`${base}/stop`),
    onSuccess: setJob,
  })

  const cancel = useMutation({
    mutationFn: () => api.post<void>(`${base}/cancel`),
    onSuccess: invalidate,
  })

  const claim = useMutation({
    mutationFn: () => api.post<ImportJob>(`${base}/claim`),
    onSuccess: setJob,
  })

  const confirm = useMutation({
    mutationFn: () =>
      api.post<{ status: string; public_id: string; will_add: number; will_total: number }>(
        `${base}/confirm`,
        { add_to_list: 'watching' },
      ),
    onSuccess: invalidate,
  })

  const selectAll = useMutation({
    mutationFn: (mode: 'all' | 'new' | 'none') =>
      api.post<{ selected_count: number }>(`${base}/episodes/select`, { mode }),
    onSuccess: invalidate,
  })

  const toggleEpisode = useMutation({
    mutationFn: (vars: { id: number; selected: boolean }) =>
      api.patch<{ id: number; selected: boolean; selected_count: number }>(
        `${base}/episodes/${vars.id}`,
        { selected: vars.selected },
      ),
    // галочка должна отзываться мгновенно, счётчики подтянет ответ работы
    onMutate: async (vars) => {
      await queryClient.cancelQueries({ queryKey: qk.importing.episodesRoot(publicId) })
      const snapshot = queryClient.getQueriesData<JobEpisodesResponse>({
        queryKey: qk.importing.episodesRoot(publicId),
      })
      queryClient.setQueriesData<JobEpisodesResponse>(
        { queryKey: qk.importing.episodesRoot(publicId) },
        (old) =>
          old
            ? {
                ...old,
                items: old.items.map((item) =>
                  item.id === vars.id ? { ...item, selected: vars.selected } : item,
                ),
              }
            : old,
      )
      return { snapshot }
    },
    onError: (_error, _vars, context) => {
      context?.snapshot.forEach(([key, data]) => queryClient.setQueryData(key, data))
    },
    onSettled: invalidate,
  })

  return {
    addLink,
    retryLink,
    removeLink,
    setMatch,
    stop,
    cancel,
    claim,
    confirm,
    selectAll,
    toggleEpisode,
  }
}
