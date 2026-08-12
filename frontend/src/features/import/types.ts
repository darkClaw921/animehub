/** Типы раздела импорта — повторяют app/schemas/importing.py на бэкенде. */

export interface ImportSite {
  slug: string
  name: string
  domain: string
  logo_letter: string
  accent_color: string
  support_level: 'api' | 'profile' | 'generic' | 'drm_blocked' | 'unsupported'
  provides_video: boolean
}

export interface DetectResponse {
  site: ImportSite | null
  url_kind: string
  normalized_url: string
  supported: boolean
  support_level: string
  message: string
}

export interface ImportSitesResponse {
  items: ImportSite[]
  total: number
  supported_count: number
}

export type JobStatus =
  | 'draft'
  | 'validating'
  | 'matching'
  | 'parsing'
  | 'awaiting_confirm'
  | 'applying'
  | 'completed'
  | 'failed'
  | 'cancelled'

export type StepKey = 'link' | 'recognize' | 'episodes' | 'confirm'
export type StepState = 'pending' | 'active' | 'done' | 'error'

export type EpisodeStatus = 'found' | 'duplicate' | 'error' | 'needs_review'
export type EpisodeFilter = 'all' | 'new' | 'duplicates' | 'errors' | 'needs_review'

export interface JobEvent {
  seq: number
  ts: string
  level: 'info' | 'warn' | 'error' | string
  event: string
  code: string
  params: Record<string, unknown>
}

export interface JobLink {
  id: number
  url: string
  site_name: string
  is_primary: boolean
  status: 'pending' | 'validating' | 'valid' | 'parsing' | 'done' | 'error' | 'removed'
  note: string
  error_code: string
  error_message: string
  episodes_listed: number
  actions: string[]
}

export interface JobCandidate {
  id: number
  anime_id: number | null
  title: string
  year: number | null
  kind: string
  episodes_total: number
  poster_url: string
  confidence_pct: number
  is_selected: boolean
}

export interface JobEpisode {
  id: number
  number: number
  sub_number: number
  season_no: number
  category: string
  display_number: string
  title: string
  source_labels: string
  duration_sec: number | null
  aired_at: string | null
  status: EpisodeStatus
  status_label: string
  error_message: string
  quality: string
  selected: boolean
}

export interface IntegrityReport {
  gaps: number[]
  out_of_range: number[]
  dup_titles: string[]
  streams_ok: number
  total: number
  ok: boolean
}

export interface ImportJob {
  public_id: string
  status: JobStatus
  current_step: StepKey
  step_states: Partial<Record<StepKey, StepState>>
  progress_pct: number
  eta_sec: number | null
  episodes_expected: number
  episodes_processed: number
  pages_done: number
  pages_total: number
  found_count: number
  duplicate_count: number
  error_count: number
  needs_review_count: number
  selected_count: number
  existing_episodes_count: number
  will_add_count: number
  will_total_count: number
  integrity_ok: boolean
  integrity_report: IntegrityReport | null
  match_confidence_pct: number | null
  anime_id: number | null
  anime_title: string
  candidate_poster_url: string
  target_mode: 'new' | 'existing'
  detected_site: ImportSite | null
  error_code: string
  error_message: string
  draft_saved_at: string | null
  created_at: string
  is_owner: boolean
  requires_login: boolean
  links: JobLink[]
  candidates: JobCandidate[]
  events: JobEvent[]
  last_event_seq: number
}

export interface JobEpisodesResponse {
  items: JobEpisode[]
  total: number
  page: number
  per_page: number
  counts: {
    all: number
    new: number
    duplicates: number
    errors: number
    needs_review: number
  }
}

/** Пока статус в этом наборе, работа живёт: состояние опрашивается, лог дописывается. */
const ACTIVE_STATUSES: ReadonlySet<string> = new Set([
  'draft',
  'validating',
  'matching',
  'parsing',
  'applying',
])

export function isJobActive(status: string | undefined): boolean {
  return status !== undefined && ACTIVE_STATUSES.has(status)
}

/** Тайтл карточки: минимум полей из AnimeDetail, нужный экрану импорта. */
export interface ImportAnimePreview {
  id: number
  slug: string
  title: string
  title_secondary: string
  poster_url: string
  kind_label: string
  year: number | null
  episodes_total: number
  duration_min: number | null
  studios: string[]
  genres: { slug: string; name: string }[]
}
