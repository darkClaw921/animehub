/** Типы карточки тайтла — один в один со схемами app/schemas/anime.py. */

import type { AnimeCardData } from '@/features/catalog/types'

export interface GenreRef {
  slug: string
  name: string
  rank: number
  is_primary: boolean
}

export interface AnimeMetrics {
  episodes_collected: number
  episodes_announced: number
  sources_total: number
  sources_active: number
  sources_error: number
  audio_tracks: number
  sub_tracks: number
  progress_pct: number
  episodes_watched: number
  remaining_minutes: number
}

export interface ContinuePoint {
  episode_id: number
  number: number
  sub_number: number
  season_no: number
  position_sec: number
  site: string
  site_name: string
  audio_label: string
  percent: number
}

/** У гостя всего блока нет — сервер отдаёт user: null. */
export interface AnimeUserBlock {
  list_status: string | null
  score: number | null
  is_favorite: boolean
  episodes_watched: number
  continue: ContinuePoint | null
}

export interface AnimeDetail {
  id: number
  slug: string
  title: string
  title_ru: string
  title_romaji: string
  title_en: string
  title_native: string
  title_secondary: string
  synonyms: string[]
  description: string
  poster_url: string
  backdrop_url: string
  poster_source_slug: string
  poster_source_label: string
  kind: string
  kind_label: string
  status: string
  status_label: string
  airing_label: string
  year: number | null
  season_year: number | null
  season_code: string | null
  aired_on: string | null
  released_on: string | null
  episodes_total: number
  episodes_aired: number
  duration_min: number | null
  rating_score: number | null
  rating_votes: number
  age_rating: string
  studios: string[]
  genres: GenreRef[]
  primary_genre: GenreRef | null
  sources_count: number
  episodes_count: number
  audio_tracks_count: number
  sub_tracks_count: number
  max_quality: string
  has_ru_dub: boolean
  has_ru_sub: boolean
  has_orig_sub: boolean
  is_complete: boolean
  popularity: number
  favorites: number
  next_episode_no: number | null
  next_episode_at: string | null
  updated_at: string
  meta_synced_at: string | null
  metrics: AnimeMetrics
  user: AnimeUserBlock | null
}

export interface SeasonTab {
  code: string
  label: string
  episodes_count: number
}

export interface SeasonItem {
  season_no: number | null
  label: string
  episodes_count: number
  category: string
}

export interface SeasonsResponse {
  items: SeasonItem[]
  extra: SeasonItem[]
  tabs: SeasonTab[]
  total: number
  subtitle: string
}

export interface MirrorChip {
  id: number
  site_slug: string
  site_name: string
  logo_letter: string
  accent_color: string
  audio_label: string
  audio_kind: string
  quality_max: string
  health: string
  is_playable: boolean
}

export interface EpisodeRow {
  id: number
  season_no: number
  number: number
  sub_number: number
  display_number: string
  category: string
  title: string
  duration_sec: number | null
  aired_at: string | null
  mirrors: MirrorChip[]
  mirrors_more: number
  mirrors_total: number
  action: string
  progress_pct: number
}

export interface EpisodesPage {
  items: EpisodeRow[]
  page: number
  per_page: number
  total: number
  pages: number
  season: number | null
  category: string
  sort: string
}

export interface SourceSiteRef {
  slug: string
  name: string
  domain: string
  logo_letter: string
  accent_color: string
  support_level: string
}

export interface SourceRow {
  id: number
  site: SourceSiteRef
  url: string
  role: string
  role_label: string
  episodes_found: number
  episodes_expected: number
  episodes_label: string
  episodes_note: string
  missing_numbers: number[]
  tracks_summary: string
  tracks_note: string
  audio_tracks_count: number
  sub_tracks_count: number
  last_synced_at: string | null
  last_synced_label: string
  next_sync_at: string | null
  status: string
  status_label: string
  status_tone: string
  error_code: string
  error_message: string
}

export interface SourcesSummary {
  total: number
  active: number
  syncing: number
  stale: number
  error: number
  disabled: number
  label: string
}

export interface AnimeSourcesResponse {
  items: SourceRow[]
  summary: SourcesSummary
  checked_at: string
}

export interface SimilarResponse {
  items: AnimeCardData[]
  total: number
  subtitle: string
}

export type EpisodeSort = 'number' | '-number'
