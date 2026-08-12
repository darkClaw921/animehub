/** Подписи, которые считаются на клиенте: после оптимистичных правок серверные устаревают. */

import type { ListSort, ListStatus } from '@/features/lists/types'

export function plural(n: number, one: string, few: string, many: string): string {
  const value = Math.abs(Math.trunc(n))
  if (value % 10 === 1 && value % 100 !== 11) return one
  if (value % 10 >= 2 && value % 10 <= 4 && (value % 100 < 12 || value % 100 > 14)) return few
  return many
}

/** Разряды через неразрывный пробел — как в подписях бэкенда. */
export function fmtInt(n: number): string {
  return Math.trunc(n).toLocaleString('ru-RU').replace(/ /g, ' ')
}

export const LIST_STATUSES: ListStatus[] = [
  'watching',
  'planned',
  'completed',
  'on_hold',
  'dropped',
]

export const LIST_STATUS_LABELS: Record<ListStatus, string> = {
  watching: 'Смотрю',
  planned: 'Запланировано',
  completed: 'Просмотрено',
  on_hold: 'Отложено',
  dropped: 'Брошено',
}

export const LIST_SORTS: { value: ListSort; label: string }[] = [
  { value: 'last_watched', label: 'По дате просмотра' },
  { value: 'updated', label: 'По обновлению' },
  { value: 'added', label: 'По добавлению' },
  { value: 'title', label: 'По названию' },
  { value: 'score', label: 'По оценке' },
  { value: 'progress', label: 'По прогрессу' },
]

export function listSummary(shown: number, total: number, status: ListStatus | null): string {
  const noun = plural(total, 'тайтла', 'тайтлов', 'тайтлов')
  const base = `Показано ${shown} из ${total} ${noun}`
  return status ? `${base} в списке «${LIST_STATUS_LABELS[status]}»` : base
}

/** «на AnimeHub с марта 2024»: Intl даёт родительный падеж только вместе с днём. */
export function monthYearGenitive(iso: string): string {
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return ''
  const full = new Intl.DateTimeFormat('ru-RU', {
    day: 'numeric',
    month: 'long',
    year: 'numeric',
  }).format(date)
  return full.replace(/^\d+\s/, '').replace(/\s*г\.$/, '')
}

export function sourcesConnectedLabel(count: number): string {
  return `${count} ${plural(count, 'подключённый источник', 'подключённых источника', 'подключённых источников')}`
}

/** Ссылка на плеер. Сезон в ответах прогресса не приходит — у сериалов он всегда первый. */
export function watchPath(animeId: number, episodeNumber: number, season = 1): string {
  return `/watch/${animeId}/s${season}/e${episodeNumber}`
}

export function animePath(ref: string | number): string {
  return `/anime/${ref}`
}

export function two(value: number): string {
  return String(Math.max(0, Math.trunc(value))).padStart(2, '0')
}
