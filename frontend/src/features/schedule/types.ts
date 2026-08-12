/** Типы расписания — один в один со схемами app/schemas/schedule.py и schedule_service. */

export type ScheduleScope = 'all' | 'my' | 'watching'

export interface ScheduleSite {
  id: number
  slug: string
  name: string
  logo_letter: string
  accent_color: string
}

export interface ScheduleItem {
  anime_id: number
  slug: string
  title: string
  poster_url: string | null
  episode_id: number | null
  season_no: number
  episode_no: number
  episode_label: string
  airs_at: string
  date: string
  time_label: string
  when_label: string
  is_aired: boolean
  status: 'aired' | 'expected'
  status_label: string
  relative_label: string
  sources_count: number
  expected_sites_count: number
  sources_label: string
  note: string
  sites: ScheduleSite[]
  airs_in_sec: number
}

export interface ScheduleDayData {
  date: string
  weekday: string
  weekday_full: string
  day: number
  is_today: boolean
  is_past: boolean
  count: number
  empty_label: string
  items: ScheduleItem[]
}

export interface ScheduleWeekResponse {
  from: string
  to: string
  range_label: string
  tz: string
  tz_label: string
  scope: ScheduleScope
  total: number
  total_label: string
  days: ScheduleDayData[]
  server_time: string
}

export interface ScheduleTodayResponse {
  date: string
  date_label: string
  tz: string
  tz_label: string
  scope: ScheduleScope
  total: number
  total_label: string
  aired_count: number
  items: ScheduleItem[]
  server_time: string
}

export interface ScheduleUpcomingResponse {
  tz: string
  tz_label: string
  scope: ScheduleScope
  total: number
  total_label: string
  items: ScheduleItem[]
  server_time: string
}

export interface CountdownParts {
  days: number
  hours: number
  minutes: number
  seconds: number
  total_sec: number
}

export interface ScheduleNextResponse {
  server_time: string
  tz: string
  tz_label: string
  scope: ScheduleScope
  item: ScheduleItem | null
  countdown: CountdownParts | null
}
