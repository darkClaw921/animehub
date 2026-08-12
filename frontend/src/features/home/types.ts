/** Ответ GET /me/home — весь экран персональной главной одним запросом. */

import type {
  ContinueItem,
  ListCounts,
  ListStats,
  NewEpisodeItem,
  UserSourcesResponse,
} from '@/features/lists/types'

/**
 * Блоки расписания внутри /me/home — те же схемы, что и у /schedule/*, поэтому типы
 * не дублируются, а переименовываются под названия полей этого ответа.
 */
export type {
  CountdownParts,
  ScheduleItem,
  ScheduleSite,
} from '@/features/schedule/types'
export type {
  ScheduleDayData as ScheduleDay,
  ScheduleNextResponse as NextReleaseResponse,
  ScheduleTodayResponse as TodayResponse,
  ScheduleWeekResponse as WeekResponse,
} from '@/features/schedule/types'

import type {
  ScheduleNextResponse,
  ScheduleTodayResponse,
  ScheduleWeekResponse,
} from '@/features/schedule/types'

export interface MyHomeResponse {
  server_time: string
  tz: string
  tz_label: string
  date_label: string
  greeting: string
  user: {
    id: number
    username: string
    display_name: string
    avatar_initials: string
    plan_badge: string | null
  }
  summary: string
  metrics: {
    new_episodes: number
    new_episodes_label: string
    in_progress: number
    in_progress_label: string
    sources: number
    sources_label: string
  }
  continue_watching: {
    featured: ContinueItem | null
    items: ContinueItem[]
    total: number
  }
  next_release: ScheduleNextResponse
  today: ScheduleTodayResponse
  week: ScheduleWeekResponse
  missed: {
    items: NewEpisodeItem[]
    total: number
    total_label: string
    episode_ids: number[]
  }
  counts: ListCounts
  stats: ListStats
  sources: UserSourcesResponse
}
