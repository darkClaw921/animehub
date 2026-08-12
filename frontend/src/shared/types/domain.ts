/** Типы, общие для всего приложения. Соответствуют схемам бэкенда. */

/** Пропуск заставок: эндинг вынесен отдельно — его музыку многие досматривают намеренно. */
export type SkipMode = 'off' | 'button' | 'auto_opening' | 'auto_all'

export interface UserSettings {
  tz: string
  autoplay: boolean
  preferred_quality: string | null
  preferred_audio: string | null
  list_sort: string
  per_page: number
  skip_mode: SkipMode
}

export interface User {
  id: number
  username: string
  display_name: string
  avatar_initials: string
  plan_badge: string | null
  settings: UserSettings
  sources_connected: number
  titles_in_lists: number
  created_at: string
}

export interface AuthPolicy {
  username: { min: number; max: number; pattern: string }
  password: { min: number; max: number; deny_common: boolean }
  invite_required: boolean
  registration_enabled: boolean
}

export interface Features {
  proxy: 'proxy' | 'redirect' | 'off'
  download: boolean
  import: boolean
  registration: boolean
  invite_required: boolean
}

export type SupportLevel = 'api' | 'profile' | 'generic' | 'drm_blocked' | 'unsupported'

export interface SiteInfo {
  slug: string
  name: string
  domain: string
  logo_letter: string
  accent_color: string
  support_level: SupportLevel
  support_label: string
  capabilities: string[]
  provides_video: boolean
  provides_episodes: boolean
  provides_metadata: boolean
  health_status: 'ok' | 'degraded' | 'down'
  is_enabled: boolean
  titles_count: number
  episodes_count: number
  last_error: string
}

export interface MetaSummary {
  titles_total: number
  sites_known: number
  sites_supported: number
  sources_active: number
  parsers_health: 'ok' | 'degraded' | 'down'
}

export type ListStatus = 'watching' | 'planned' | 'completed' | 'on_hold' | 'dropped'
