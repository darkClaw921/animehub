/** Типы экрана плеера — один в один со схемами app/schemas/episode.py и stream.py. */

export interface SiteRef {
  slug: string
  name: string
  domain: string
  logo_letter: string
  accent_color: string
}

export interface AnimeRef {
  id: number
  slug: string
  title: string
  poster_url: string
  episodes_total: number
  episodes_aired: number
}

export interface EpisodeNeighbour {
  id: number
  season_no: number
  number: number
  display_number: string
  title: string
  duration_sec: number | null
  aired_at: string | null
}

export interface WatchProgress {
  position_sec: number
  duration_sec: number | null
  percent: number
  is_watched: boolean
  audio_label: string
  quality: string
  last_mirror_id: number | null
  updated_at: string | null
}

export interface EpisodeDetail {
  id: number
  anime: AnimeRef
  season_no: number
  number: number
  sub_number: number
  display_number: string
  category: string
  title: string
  description: string
  duration_sec: number | null
  aired_at: string | null
  thumbnail_url: string
  intro_start_sec: number | null
  intro_end_sec: number | null
  outro_start_sec: number | null
  mirrors_count: number
  status: string
  meta_updated_at: string | null
  prev_episode: EpisodeNeighbour | null
  next_episode: EpisodeNeighbour | null
  progress: WatchProgress | null
}

/** Отрезок, который плеер предлагает пропустить. */
export interface SkipSegment {
  kind: 'opening' | 'ending' | 'recap' | 'preview'
  start_sec: number
  end_sec: number
  provider: 'site' | 'aniskip' | 'user'
  source_label: string
  /** seek — перемотать внутри файла, next — предложить следующую серию. */
  action: 'seek' | 'next'
  label: string
  /** Можно ли перематывать без спроса: у неточного отрезка остаётся только кнопка. */
  auto_ok: boolean
  is_user: boolean
}

export interface SkipsResponse {
  episode_id: number
  duration_sec: number
  items: SkipSegment[]
}

export interface Mirror {
  id: number
  site: SiteRef
  quality_max: string

  audio_label: string
  audio_kind: string
  audio_lang: string
  reliability_pct: number | null
  latency_ms: number | null
  health: string
  block_reason: string
  role: string
  role_label: string
  stability_label: string
  is_playable: boolean
  supports_range: boolean
  report_count: number
  filesize_bytes: number | null
  filesize_is_estimate: boolean
  duration_sec: number | null
  last_ok_at: string | null
}

export interface AudioOption {
  label: string
  kind: string
  lang: string
  mirror_ids: number[]
  is_current: boolean
}

export interface SubtitleOption {
  id: number
  mirror_id: number
  label: string
  lang: string
  format: string
  is_supported: boolean
  is_default: boolean
}

export interface MirrorsResponse {
  items: Mirror[]
  audio_options: AudioOption[]
  subtitle_options: SubtitleOption[]
  total: number
  playable_count: number
  selected_mirror_id: number | null
}

export interface SubtitleTrack {
  id: number
  label: string
  lang: string
  format: string
  url: string
  is_default: boolean
}

export interface StreamTicket {
  ctx_token: string
  playback_url: string
  kind: string
  duration_sec: number | null
  quality: string
  /** Качества, которые зеркало отдаёт отдельными ссылками; уровни внутри потока сюда не попадают. */
  qualities: string[]
  audio_label: string
  subtitle_tracks: SubtitleTrack[]
  expires_at: string
  mirror_id: number
  site_slug: string
  site_name: string
  supports_range: boolean
  position_sec: number
  download_enabled: boolean
  proxy_mode: string
}

export interface NextEpisode {
  id: number
  number: number
  display_number: string
  title: string
  duration_sec: number | null
  thumbnail_url: string
  sites: string[]
  mirrors_count: number
  is_watched: boolean
}

export interface NextEpisodesResponse {
  items: NextEpisode[]
  total: number
  watched_count: number
  autoplay: boolean
  autoplay_delay_sec: number
  current_number: number
}

export interface EpisodeLookup {
  anime_id: number
  anime_slug: string
  episode: {
    id: number
    season_no: number
    number: number
    sub_number: number
    display_number: string
    category: string
    title: string
    duration_sec: number | null
    aired_at: string | null
    mirrors_total: number
  }
  prev_id: number | null
  next_id: number | null
}

export interface ProgressSaveResponse {
  episode_id: number
  anime_id: number
  episode_number: number
  position_sec: number
  position_label: string
  duration_sec: number | null
  percent: number
  is_watched: boolean
  skipped: boolean
  saved_at: string
  saved_at_label: string
  server_time: string
  remaining_sec: number
  remaining_label: string
  episodes_watched: number
  episodes_total: number
  list_status: string | null
}
