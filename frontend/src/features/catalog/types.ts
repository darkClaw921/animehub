/** Типы каталога — один в один со схемами app/schemas/catalog.py. */

export interface Badge {
  code: string
  label: string
  tone: string
}

export interface AnimeCardData {
  id: number
  slug: string
  title: string
  title_secondary: string
  poster_url: string
  year: number | null
  kind: string
  kind_label: string
  episodes_total: number
  sources_count: number
  rating_score: number | null
  is_complete: boolean
  badges: Badge[]
}

export interface RelaxHint {
  dimension: string
  label: string
  extra_count: number
  message: string
}

export interface CatalogHint {
  total: number
  filters_summary: string
  message: string
  relax: RelaxHint | null
}

export interface CatalogPageResponse {
  items: AnimeCardData[]
  page: number
  per_page: number
  total: number
  pages: number
  hint: CatalogHint | null
}

export interface FacetItem {
  code: string
  label: string
  count: number
}

export interface FacetsResponse {
  facets: Record<string, FacetItem[]>
  rebuilt_at: string | null
  total_titles: number
}

export interface FilterOption {
  code: string
  label: string
  count: number | null
}

export interface SourceBucketOption {
  code: string
  label: string
  min_sources: number
  max_sources: number | null
}

export interface SiteOption {
  slug: string
  name: string
  domain: string
  logo_letter: string
  accent_color: string
  support_level: string
  is_enabled: boolean
  titles_count: number
}

export interface FiltersResponse {
  genres: FilterOption[]
  years: { min: number | null; max: number | null }
  statuses: FilterOption[]
  kinds: FilterOption[]
  sites: SiteOption[]
  sorts: FilterOption[]
  audio: FilterOption[]
  qualities: FilterOption[]
  sources_buckets: SourceBucketOption[]
  per_page_options: number[]
  orders: FilterOption[]
}

/** Разобранное состояние экрана: ровно то, что лежит в адресной строке. */
export interface CatalogFilters {
  q: string
  genre: string[]
  yearFrom: number | null
  yearTo: number | null
  status: string
  kind: string[]
  site: string[]
  minSources: number | null
  audio: string
  quality: string[]
  scoreMin: number | null
  scoreMax: number | null
  completeOnly: boolean
  sort: string
  order: 'asc' | 'desc'
  page: number
  perPage: number
  similarTo: string
  /** Плотность сетки — только вид, в запрос не уходит. */
  view: 'grid' | 'wide'
}
