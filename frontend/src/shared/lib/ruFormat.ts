/** Русские подписи и числа. Сервер отдаёт готовый текст там, где может, — здесь остаток. */

/** Склонение по числу: 1 тайтл, 2 тайтла, 5 тайтлов. */
export function plural(n: number, one: string, few: string, many: string): string {
  const abs = Math.abs(Math.trunc(n))
  if (abs % 10 === 1 && abs % 100 !== 11) return one
  if (abs % 10 >= 2 && abs % 10 <= 4 && !(abs % 100 >= 12 && abs % 100 <= 14)) return few
  return many
}

/** 12847 → «12 847»: в макете разряды разделены неразрывным пробелом. */
export function formatInt(n: number): string {
  return Math.trunc(n)
    .toString()
    .replace(/\B(?=(\d{3})+(?!\d))/g, ' ')
}

export function titlesLabel(n: number): string {
  return `${formatInt(n)} ${plural(n, 'тайтл', 'тайтла', 'тайтлов')}`
}

export function sourcesLabel(n: number): string {
  return `${formatInt(n)} ${plural(n, 'источник', 'источника', 'источников')}`
}

/** Родительный падеж после предлога: «собрано из 1 источника», «из 9 источников». */
export function sourcesLabelGenitive(n: number): string {
  const abs = Math.abs(Math.trunc(n))
  const word = abs % 10 === 1 && abs % 100 !== 11 ? 'источника' : 'источников'
  return `${formatInt(n)} ${word}`
}

export function episodesLabel(n: number): string {
  return `${formatInt(n)} ${plural(n, 'серия', 'серии', 'серий')}`
}

export function pad2(n: number): string {
  return String(Math.max(0, Math.trunc(n))).padStart(2, '0')
}

/** «только что» / «4 мин назад» / «вчера» — подпись «обновлено» в шапке каталога. */
export function relativePast(iso: string | null | undefined): string {
  if (!iso) return ''
  const at = Date.parse(iso)
  if (Number.isNaN(at)) return ''
  const seconds = Math.max(0, Math.round((Date.now() - at) / 1000))
  if (seconds < 90) return 'только что'
  const minutes = Math.floor(seconds / 60)
  if (minutes < 60) return `${minutes} мин назад`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `${hours} ч назад`
  const days = Math.floor(hours / 24)
  if (days === 1) return 'вчера'
  if (days < 7) return `${days} ${plural(days, 'день', 'дня', 'дней')} назад`
  const weeks = Math.floor(days / 7)
  if (weeks < 5) return `${weeks} ${plural(weeks, 'неделю', 'недели', 'недель')} назад`
  const months = Math.floor(days / 30)
  if (months < 12) return `${months} ${plural(months, 'месяц', 'месяца', 'месяцев')} назад`
  const years = Math.max(1, Math.floor(days / 365))
  return `${years} ${plural(years, 'год', 'года', 'лет')} назад`
}

/** 9 → «9.0», 9.15 → «9.2»: оценка всегда с одним знаком. */
export function formatScore(value: number): string {
  return value.toFixed(1)
}
