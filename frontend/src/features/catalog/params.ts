/** Фильтры каталога ↔ адресная строка. Единственное место, где живут имена параметров. */

import { formatScore, sourcesLabel } from '@/shared/lib/ruFormat'

import type { CatalogFilters, FiltersResponse } from './types'

export const DEFAULT_SORT = 'sources'
export const DEFAULT_PER_PAGE = 12
export const PER_PAGE_OPTIONS = [12, 24, 48]
export const SCORE_MIN = 0
export const SCORE_MAX = 10

export const EMPTY_FILTERS: CatalogFilters = {
  q: '',
  genre: [],
  yearFrom: null,
  yearTo: null,
  status: '',
  kind: [],
  site: [],
  minSources: null,
  audio: '',
  quality: [],
  scoreMin: null,
  scoreMax: null,
  completeOnly: false,
  sort: DEFAULT_SORT,
  order: 'desc',
  page: 1,
  perPage: DEFAULT_PER_PAGE,
  similarTo: '',
  view: 'grid',
}

function list(raw: string | null): string[] {
  if (!raw) return []
  return [...new Set(raw.split(',').map((v) => v.trim()).filter(Boolean))]
}

function int(raw: string | null): number | null {
  if (!raw) return null
  const value = Number.parseInt(raw, 10)
  return Number.isFinite(value) ? value : null
}

function float(raw: string | null): number | null {
  if (!raw) return null
  const value = Number.parseFloat(raw)
  return Number.isFinite(value) ? value : null
}

export function parseFilters(params: URLSearchParams): CatalogFilters {
  const page = int(params.get('page')) ?? 1
  const perPage = int(params.get('per_page')) ?? DEFAULT_PER_PAGE

  return {
    q: params.get('q') ?? '',
    genre: list(params.get('genre')),
    yearFrom: int(params.get('year_from')),
    yearTo: int(params.get('year_to')),
    status: params.get('status') ?? '',
    kind: list(params.get('kind')),
    site: list(params.get('site')),
    minSources: int(params.get('min_sources')),
    audio: params.get('audio') ?? '',
    quality: list(params.get('quality')),
    scoreMin: float(params.get('score_min')),
    scoreMax: float(params.get('score_max')),
    completeOnly: params.get('complete') === '1',
    sort: params.get('sort') || DEFAULT_SORT,
    order: params.get('order') === 'asc' ? 'asc' : 'desc',
    page: page > 0 ? page : 1,
    perPage: PER_PAGE_OPTIONS.includes(perPage) ? perPage : DEFAULT_PER_PAGE,
    similarTo: params.get('similar_to') ?? '',
    view: params.get('view') === 'wide' ? 'wide' : 'grid',
  }
}

/** Значения по умолчанию в адрес не пишутся — ссылка на каталог остаётся читаемой. */
export function writeFilters(filters: CatalogFilters): URLSearchParams {
  const params = new URLSearchParams()
  const put = (key: string, value: string) => {
    if (value) params.set(key, value)
  }

  put('q', filters.q.trim())
  put('genre', filters.genre.join(','))
  if (filters.yearFrom !== null) put('year_from', String(filters.yearFrom))
  if (filters.yearTo !== null) put('year_to', String(filters.yearTo))
  put('status', filters.status)
  put('kind', filters.kind.join(','))
  put('site', filters.site.join(','))
  if (filters.minSources !== null) put('min_sources', String(filters.minSources))
  put('audio', filters.audio)
  put('quality', filters.quality.join(','))
  if (filters.scoreMin !== null) put('score_min', String(filters.scoreMin))
  if (filters.scoreMax !== null) put('score_max', String(filters.scoreMax))
  if (filters.completeOnly) params.set('complete', '1')
  if (filters.sort !== DEFAULT_SORT) params.set('sort', filters.sort)
  if (filters.order !== 'desc') params.set('order', filters.order)
  if (filters.page > 1) params.set('page', String(filters.page))
  if (filters.perPage !== DEFAULT_PER_PAGE) params.set('per_page', String(filters.perPage))
  put('similar_to', filters.similarTo)
  if (filters.view !== 'grid') params.set('view', filters.view)

  return params
}

/**
 * Запрос к API. Массивы уходят повторяющимися параметрами (genre=a&genre=b) —
 * FastAPI склеенные запятой значения не разбирает.
 */
export function toApiQuery(filters: CatalogFilters): string {
  const params = new URLSearchParams()
  const q = filters.q.trim()
  if (q) params.set('q', q)
  for (const value of filters.genre) params.append('genre', value)
  if (filters.yearFrom !== null) params.set('year_from', String(filters.yearFrom))
  if (filters.yearTo !== null) params.set('year_to', String(filters.yearTo))
  if (filters.status) params.set('status', filters.status)
  for (const value of filters.kind) params.append('kind', value)
  for (const value of filters.site) params.append('site', value)
  if (filters.minSources !== null) params.set('min_sources', String(filters.minSources))
  if (filters.audio) params.set('audio', filters.audio)
  for (const value of filters.quality) params.append('quality', value)
  if (filters.scoreMin !== null) params.set('score_min', String(filters.scoreMin))
  if (filters.scoreMax !== null) params.set('score_max', String(filters.scoreMax))
  if (filters.completeOnly) params.set('complete_only', 'true')
  params.set('sort', filters.sort)
  params.set('order', filters.order)
  params.set('page', String(filters.page))
  params.set('per_page', String(filters.perPage))
  if (filters.similarTo) params.set('similar_to', filters.similarTo)
  return params.toString()
}

/** Ключ кеша react-query: тот же набор, что уходит в запрос. */
export function queryFilters(filters: CatalogFilters): Record<string, unknown> {
  return Object.fromEntries(new URLSearchParams(toApiQuery(filters)))
}

export type Dimension =
  | 'q'
  | 'genre'
  | 'year'
  | 'status'
  | 'kind'
  | 'site'
  | 'min_sources'
  | 'audio'
  | 'quality'
  | 'score'
  | 'complete'

/** Патч, снимающий одно измерение целиком, — им пользуется подсказка «Ослабить фильтры». */
export function clearDimension(dimension: string): Partial<CatalogFilters> {
  switch (dimension as Dimension) {
    case 'q':
      return { q: '' }
    case 'genre':
      return { genre: [] }
    case 'year':
      return { yearFrom: null, yearTo: null }
    case 'status':
      return { status: '' }
    case 'kind':
      return { kind: [] }
    case 'site':
      return { site: [] }
    case 'min_sources':
      return { minSources: null }
    case 'audio':
      return { audio: '' }
    case 'quality':
      return { quality: [] }
    case 'score':
      return { scoreMin: null, scoreMax: null }
    case 'complete':
      return { completeOnly: false }
    default:
      return {}
  }
}

export function hasActiveFilters(filters: CatalogFilters): boolean {
  return (
    Boolean(filters.q) ||
    filters.genre.length > 0 ||
    filters.yearFrom !== null ||
    filters.yearTo !== null ||
    Boolean(filters.status) ||
    filters.kind.length > 0 ||
    filters.site.length > 0 ||
    filters.minSources !== null ||
    Boolean(filters.audio) ||
    filters.quality.length > 0 ||
    filters.scoreMin !== null ||
    filters.scoreMax !== null ||
    filters.completeOnly ||
    Boolean(filters.similarTo)
  )
}

/** Сколько флажков отмечено в боковой панели — число в её шапке. */
export function sidebarActiveCount(
  filters: CatalogFilters,
  buckets: { min_sources: number }[],
): number {
  const bucketsChecked =
    filters.minSources === null
      ? 0
      : buckets.filter((bucket) => bucket.min_sources >= (filters.minSources ?? 0)).length

  return (
    bucketsChecked +
    filters.kind.length +
    (filters.audio ? 1 : 0) +
    filters.quality.length +
    (filters.scoreMin !== null || filters.scoreMax !== null ? 1 : 0) +
    (filters.completeOnly ? 1 : 0)
  )
}

export interface FilterChip {
  key: string
  label: string
  patch: Partial<CatalogFilters>
}

function labelOf(options: { code: string; label: string }[], code: string): string {
  return options.find((option) => option.code === code)?.label ?? code
}

/** Чипы «активные» под панелью фильтров: подпись + патч, который снимает именно этот фильтр. */
export function activeChips(
  filters: CatalogFilters,
  reference: FiltersResponse | undefined,
): FilterChip[] {
  const chips: FilterChip[] = []

  if (filters.q) {
    chips.push({ key: 'q', label: `«${filters.q}»`, patch: { q: '' } })
  }

  for (const slug of filters.genre) {
    chips.push({
      key: `genre:${slug}`,
      label: reference ? labelOf(reference.genres, slug) : slug,
      patch: { genre: filters.genre.filter((value) => value !== slug) },
    })
  }

  if (filters.yearFrom !== null || filters.yearTo !== null) {
    const from = filters.yearFrom ?? reference?.years.min ?? ''
    const to = filters.yearTo ?? reference?.years.max ?? ''
    chips.push({
      key: 'year',
      label: `${from} — ${to}`,
      patch: { yearFrom: null, yearTo: null },
    })
  }

  if (filters.status) {
    chips.push({
      key: 'status',
      label: reference ? labelOf(reference.statuses, filters.status) : filters.status,
      patch: { status: '' },
    })
  }

  for (const code of filters.kind) {
    chips.push({
      key: `kind:${code}`,
      label: reference ? labelOf(reference.kinds, code) : code,
      patch: { kind: filters.kind.filter((value) => value !== code) },
    })
  }

  for (const slug of filters.site) {
    chips.push({
      key: `site:${slug}`,
      label: reference?.sites.find((site) => site.slug === slug)?.name ?? slug,
      patch: { site: filters.site.filter((value) => value !== slug) },
    })
  }

  if (filters.minSources !== null) {
    chips.push({
      key: 'min_sources',
      label: `от ${sourcesLabel(filters.minSources)}`,
      patch: { minSources: null },
    })
  }

  if (filters.audio) {
    chips.push({
      key: 'audio',
      label: reference ? labelOf(reference.audio, filters.audio) : filters.audio,
      patch: { audio: '' },
    })
  }

  for (const code of filters.quality) {
    chips.push({
      key: `quality:${code}`,
      label: code,
      patch: { quality: filters.quality.filter((value) => value !== code) },
    })
  }

  if (filters.scoreMin !== null || filters.scoreMax !== null) {
    const from = formatScore(filters.scoreMin ?? SCORE_MIN)
    const to = formatScore(filters.scoreMax ?? SCORE_MAX)
    chips.push({
      key: 'score',
      label: `оценка ${from} — ${to}`,
      patch: { scoreMin: null, scoreMax: null },
    })
  }

  if (filters.completeOnly) {
    chips.push({
      key: 'complete',
      label: 'Только полные коллекции',
      patch: { completeOnly: false },
    })
  }

  if (filters.similarTo) {
    chips.push({ key: 'similar', label: 'Похожие тайтлы', patch: { similarTo: '' } })
  }

  return chips
}
