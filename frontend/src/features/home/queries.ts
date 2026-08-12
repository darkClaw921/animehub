/** Данные персональной главной. */

import { useQuery } from '@tanstack/react-query'

import { api } from '@/shared/api/client'
import { qk } from '@/shared/api/queryKeys'
import type { MyHomeResponse, WeekResponse } from '@/features/home/types'

export function useMyHome() {
  return useQuery({
    queryKey: qk.home.feed,
    queryFn: () => api.get<MyHomeResponse>('/me/home'),
    staleTime: 60_000,
  })
}

/** Неделя расписания за пределами текущей: в /me/home лежит только неделя «сейчас». */
export function useScheduleWeek(from: string | null, scope: string, enabled: boolean) {
  return useQuery({
    queryKey: qk.schedule.week(from ?? 'current', scope),
    queryFn: () => api.get<WeekResponse>('/schedule/week', { from: from ?? undefined, scope }),
    enabled,
    staleTime: 60_000,
  })
}
