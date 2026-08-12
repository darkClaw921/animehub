/** Ответы эндпоинтов /me/* и /progress/continue. Поля сняты с сервисов бэкенда. */

import type { ListStatus } from '@/shared/types/domain'

export type { ListStatus }

export type ListSort = 'last_watched' | 'updated' | 'added' | 'title' | 'score' | 'progress'

export interface SiteBrief {
  id: number
  slug: string
  name: string
  logo_letter: string
  accent_color: string
}

export type ListCounts = Record<ListStatus, number> & { total: number }

export interface ListRow {
  anime_id: number
  slug: string
  title: string
  poster_url: string | null
  kind: string
  kind_label: string
  year: number | null
  genre: string
  meta_label: string
  status: ListStatus
  status_label: string
  episodes_watched: number
  episodes_total: number
  progress_label: string
  percent: number
  percent_label: string
  sources: SiteBrief[]
  sources_count: number
  source_label: string
  sources_extra: number
  sources_extra_label: string
  score: number | null
  score_label: string
  updated_at: string
  last_watched_at: string | null
  updated_label: string
  notify_new_episodes: boolean
  is_favorite: boolean
}

export interface ListsPageResponse {
  items: ListRow[]
  total: number
  page: number
  per_page: number
  pages: number
  has_more: boolean
  status: ListStatus | null
  sort: ListSort
  q: string
  summary_label: string
}

export interface ListStats {
  titles: number
  titles_label: string
  episodes_watched: number
  episodes_watched_label: string
  hours: number
  hours_label: string
  sources: number
  sources_label: string
  avg_score: number | null
  avg_score_label: string
}

export interface ContinueItem {
  anime_id: number
  slug: string
  title: string
  poster_url: string | null
  backdrop_url: string | null
  episode_id: number
  episode_number: number
  episode_display: string
  episode_title: string | null
  episodes_total: number
  episode_label: string
  short_label: string
  position_sec: number
  position_label: string
  resume_label: string
  stopped_label: string
  duration_sec: number | null
  percent: number
  percent_label: string
  remaining_sec: number
  remaining_label: string
  site: SiteBrief | null
  site_name: string
  audio_label: string | null
  quality: string | null
  source_label: string
  watched_at: string
  when_label: string
  list_status: ListStatus | null
}

export interface ContinueResponse {
  items: ContinueItem[]
  total: number
  total_label: string
  tz: string
  server_time: string
}

export interface NewEpisodeItem {
  event_id: number
  episode_id: number
  anime_id: number
  slug: string
  title: string
  poster_url: string | null
  episode_number: number
  episode_label: string
  episode_title: string | null
  headline: string
  duration_label: string
  sites: SiteBrief[]
  sources_count: number
  created_at: string
  when_label: string
}

export interface NewEpisodesResponse {
  items: NewEpisodeItem[]
  total: number
  total_label: string
  episode_ids: number[]
}

export type SourceSyncStatus = 'synced' | 'syncing' | 'stale' | 'error' | 'disabled'

export interface UserSource extends SiteBrief {
  titles_count: number
  episodes_count: number
  provides_video: boolean
  provides_episodes: boolean
  last_synced_at: string | null
  error_message: string
  status: SourceSyncStatus
  status_label: string
  counts_label: string
  last_label: string
}

export interface UserSourcesResponse {
  items: UserSource[]
  total: number
  total_label: string
  titles_total: number
  episodes_total: number
}

export interface HistoryItem {
  episode_id: number
  anime_id: number
  slug: string
  title: string
  poster_url: string | null
  episode_number: number
  episode_display: string
  episode_title: string | null
  action_label: string
  site_name: string
  source_label: string
  audio_label: string | null
  percent: number
  position_sec: number
  is_watched: boolean
  updated_at: string
  when_label: string
  day_label: string
}

export interface HistoryResponse {
  items: HistoryItem[]
  has_more: boolean
  next_cursor: string | null
  limit: number
}

/** Ответ PUT /me/lists/{anime_id} — состояние записи после правки. */
export interface ListEntryState {
  anime_id: number
  slug: string
  title: string
  in_list: boolean
  status: ListStatus
  status_label: string
  score: number | null
  episodes_watched: number
  episodes_total: number
  progress_label: string
  percent: number
  notify_new_episodes: boolean
  created?: boolean
}

export interface ListUpsertPayload {
  status?: ListStatus
  score?: number | null
  episodes_watched?: number
  notify_new_episodes?: boolean
}

export interface MarkWatchedResponse {
  updated: number
  episode_ids: number[]
  watched: boolean
  titles: ListEntryState[]
}
