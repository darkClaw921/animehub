/** Сервер шлёт код события и параметры, а текст строки лога собирается здесь. */

import { hostOf } from '@/shared/lib/url'
import type { EpisodeStatus, JobEvent } from './types'

export type LogTone = 'muted' | 'accent' | 'success' | 'warning' | 'danger'

export interface LogLine {
  seq: number
  time: string
  text: string
  tone: LogTone
}

function str(params: Record<string, unknown>, key: string): string {
  const value = params[key]
  return typeof value === 'string' ? value : ''
}

function num(params: Record<string, unknown>, key: string): number | null {
  const value = params[key]
  return typeof value === 'number' && Number.isFinite(value) ? value : null
}

/** Названия серий приходят уже в кавычках-ёлочках — второй раз оборачивать не надо. */
function bareTitle(value: string): string {
  return value.replace(/^[«"'\s]+|[»"'\s]+$/g, '')
}

function epNumber(params: Record<string, unknown>): string {
  const value = num(params, 'number')
  if (value === null) return '—'
  return String(value).padStart(2, '0')
}

export function formatEventTime(ts: string): string {
  const date = new Date(ts)
  if (Number.isNaN(date.getTime())) return '--:--:--'
  return date.toLocaleTimeString('ru-RU', {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false,
  })
}

/** Человеческий текст отказа источника: коды приходят из парсеров. */
const LINK_ERRORS: Record<string, string> = {
  http_403: 'сайт закрыл доступ',
  http_404: 'страница не найдена',
  http_410: 'страница удалена',
  http_429: 'слишком много запросов, попробуйте позже',
  http_500: 'сайт отвечает ошибкой',
  cloudflare_challenge: 'страницу закрывает проверка Cloudflare',
  ddos_guard: 'страницу закрывает DDoS-Guard',
  timeout: 'сайт не ответил вовремя',
  blocked_host: 'адрес запрещён правилами безопасности',
  bad_scheme: 'поддерживаются только адреса http и https',
  link_invalid: 'ссылка не похожа на страницу тайтла',
  unsupported_site: 'сайт не поддерживается',
  drm_blocked: 'видео закрыто DRM — забрать серии нельзя',
}

/** Короткая метка кода ошибки для пилюли в строке источника. */
export function linkErrorTag(code: string): string {
  if (!code) return 'ОШИБКА'
  const http = /^http_(\d{3})$/.exec(code)
  if (http) return `HTTP ${http[1]}`
  return code.replace(/_/g, ' ').toUpperCase()
}

export function linkErrorText(code: string, message: string): string {
  return message || LINK_ERRORS[code] || 'источник недоступен'
}

const EPISODE_STATUS_LABELS: Record<EpisodeStatus, string> = {
  found: 'найден',
  duplicate: 'дубликат',
  error: 'ошибка',
  needs_review: 'нужна проверка',
}

export function episodeStatusLabel(status: EpisodeStatus, fallback: string): string {
  return EPISODE_STATUS_LABELS[status] ?? fallback
}

/**
 * Событие → строка лога. null означает «в логе не показываем»:
 * счётчики дублируют панель прогресса и только зашумили бы вывод.
 */
export function formatLogEvent(event: JobEvent): LogLine | null {
  if (event.event === 'counters') return null

  const p = event.params
  const time = formatEventTime(event.ts)
  const line = (text: string, tone: LogTone): LogLine => ({ seq: event.seq, time, text, tone })

  const message = str(p, 'message')
  const site = str(p, 'site')
  const title = bareTitle(str(p, 'title'))

  switch (event.code) {
    case 'link_started':
      return line(`проверяем ссылку · ${hostOf(str(p, 'url')) || 'источник'}`, 'muted')
    case 'link_valid':
      return line(message || `${site || 'источник'} · ссылка проверена`, 'muted')
    case 'recognize_started':
      return line('распознаём тайтл…', 'accent')
    case 'title_not_recognized':
      return line(message || 'не удалось определить тайтл по ссылке', 'danger')
    case 'match_auto':
      return line(
        `тайтл найден: ${title || 'без названия'} · совпадение ${num(p, 'confidence') ?? 0}%`,
        'success',
      )
    case 'match_suggest':
      return line(
        `похоже на «${title}» · ${num(p, 'confidence') ?? 0}% — проверьте выбор`,
        'warning',
      )
    case 'match_manual':
      return line('точного совпадения нет — выберите тайтл вручную', 'warning')
    case 'episodes_started':
      return line('чтение списка серий…', 'accent')
    case 'episode_found':
      return line(
        title ? `EP ${epNumber(p)} «${title}» найден` : `EP ${epNumber(p)} найден`,
        'success',
      )
    case 'episode_duplicate':
      return line(`EP ${epNumber(p)} — ${message || 'дубликат, уже в библиотеке'}`, 'warning')
    case 'episode_error':
      return line(`EP ${epNumber(p)} — ${message || 'плеер не отдал ссылку'}`, 'danger')
    case 'episode_needs_review':
      // причину присылает сервер: «без названия» — лишь одна из них, и подставлять
      // её всем подряд значит врать про серии, отложенные совсем по другому поводу
      return line(
        `EP ${epNumber(p)}${title ? ` «${title}»` : ''} — ${message || 'нужна проверка'}`,
        'warning',
      )
    case 'parse_failed':
      return line(message || 'разбор прерван', 'danger')
    case 'awaiting_confirm':
      return line(
        `разбор завершён · +${num(p, 'will_add') ?? 0} новых, ${num(p, 'existing') ?? 0} уже есть`,
        'accent',
      )
    case 'apply_failed':
      return line(message || 'не удалось сохранить серии', 'danger')
    case 'completed':
      return line(
        `импорт применён · добавлено ${num(p, 'added') ?? 0}, всего серий ${num(p, 'total') ?? 0}`,
        'success',
      )
    default:
      break
  }

  // остальное — отказы источника: код известен парсеру, текст собираем здесь
  if (event.event === 'source_state') {
    const host = hostOf(str(p, 'url')) || site || 'источник'
    return line(`${host} — ${linkErrorText(event.code, message)}`, 'danger')
  }

  if (event.level === 'error') return line(message || event.code || 'ошибка', 'danger')
  if (event.level === 'warn') return line(message || event.code, 'warning')
  return message ? line(message, 'muted') : null
}

export function plural(count: number, forms: [string, string, string]): string {
  const abs = Math.abs(count) % 100
  const tail = abs % 10
  if (abs > 10 && abs < 20) return forms[2]
  if (tail > 1 && tail < 5) return forms[1]
  if (tail === 1) return forms[0]
  return forms[2]
}

export function formatEta(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined || seconds <= 0) return ''
  if (seconds < 60) return `~${seconds} сек`
  const minutes = Math.round(seconds / 60)
  return `~${minutes} ${plural(minutes, ['минута', 'минуты', 'минут'])}`
}

export function formatDuration(seconds: number | null | undefined): string {
  if (!seconds || seconds <= 0) return '—'
  const minutes = Math.floor(seconds / 60)
  const rest = seconds % 60
  return `${String(minutes).padStart(2, '0')}:${String(rest).padStart(2, '0')}`
}

const DATE_FORMAT = new Intl.DateTimeFormat('ru-RU', { day: '2-digit', month: 'long' })

export function formatAirDate(value: string | null | undefined): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  return DATE_FORMAT.format(date)
}

export function formatDraftTime(value: string | null | undefined): string {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return ''
  return date.toLocaleTimeString('ru-RU', { hour: '2-digit', minute: '2-digit', hour12: false })
}
