import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api } from '@/shared/api/client'
import { qk } from '@/shared/api/queryKeys'

import type {
  ScheduleNextResponse,
  ScheduleScope,
  ScheduleTodayResponse,
  ScheduleUpcomingResponse,
  ScheduleWeekResponse,
} from './types'

export const SCOPES: { code: ScheduleScope; label: string; authOnly: boolean }[] = [
  { code: 'all', label: 'Все', authOnly: false },
  { code: 'my', label: 'Только мои тайтлы', authOnly: true },
  { code: 'watching', label: 'Только «Смотрю»', authOnly: true },
]

export function parseScope(raw: string | null, authed: boolean): ScheduleScope {
  const scope = SCOPES.find((item) => item.code === raw)
  // выборка по спискам требует входа: гостю бэкенд ответит 401, поэтому откатываемся к «Все»
  if (!scope || (scope.authOnly && !authed)) return 'all'
  return scope.code
}

/** Понедельник недели, в которую попадает дата (или текущая неделя при пустом значении). */
export function shiftWeek(fromIso: string, weeks: number): string {
  const base = fromIso ? new Date(`${fromIso}T00:00:00`) : new Date()
  if (Number.isNaN(base.getTime())) return ''
  base.setDate(base.getDate() + weeks * 7)
  const month = String(base.getMonth() + 1).padStart(2, '0')
  const day = String(base.getDate()).padStart(2, '0')
  return `${base.getFullYear()}-${month}-${day}`
}

export function useScheduleWeek(from: string, scope: ScheduleScope) {
  return useQuery({
    queryKey: qk.schedule.week(from || 'current', scope),
    queryFn: () => {
      const params = new URLSearchParams({ scope })
      if (from) params.set('from', from)
      return api.get<ScheduleWeekResponse>(`/schedule/week?${params.toString()}`)
    },
    staleTime: 60_000,
  })
}

export function useScheduleToday(scope: ScheduleScope) {
  return useQuery({
    queryKey: [...qk.schedule.today, scope],
    queryFn: () => api.get<ScheduleTodayResponse>(`/schedule/today?scope=${scope}`),
    staleTime: 60_000,
  })
}

export function useScheduleUpcoming(scope: ScheduleScope, limit: number) {
  return useQuery({
    queryKey: [...qk.schedule.upcoming, scope, limit],
    queryFn: () =>
      api.get<ScheduleUpcomingResponse>(`/schedule/upcoming?scope=${scope}&limit=${limit}`),
    staleTime: 60_000,
  })
}

export function useScheduleNext(scope: ScheduleScope) {
  return useQuery({
    queryKey: [...qk.schedule.next, scope],
    queryFn: () => api.get<ScheduleNextResponse>(`/schedule/next?scope=${scope}`),
    // ответ несёт server_time, от которого тикает таймер: обновляем чаще остальных блоков
    staleTime: 30_000,
  })
}

/** «Напомнить о выходе» — флаг уведомлений в списке пользователя. */
export function useNotifyNewEpisodes() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (animeId: number) =>
      api.put<unknown>(`/me/lists/${animeId}`, { notify_new_episodes: true }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: qk.lists.counts })
    },
  })
}
