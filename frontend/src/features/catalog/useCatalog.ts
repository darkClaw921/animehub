import { keepPreviousData, useQuery } from '@tanstack/react-query'

import { api } from '@/shared/api/client'
import { qk } from '@/shared/api/queryKeys'
import type { MetaSummary } from '@/shared/types/domain'

import { queryFilters, toApiQuery } from './params'
import type {
  CatalogFilters,
  CatalogPageResponse,
  FacetsResponse,
  FiltersResponse,
} from './types'

/** Сетка каталога. keepPreviousData — чтобы при смене страницы сетка не мигала. */
export function useCatalogQuery(filters: CatalogFilters) {
  return useQuery({
    queryKey: qk.catalog.list(queryFilters(filters)),
    queryFn: () => {
      const query = toApiQuery(filters)
      return api.get<CatalogPageResponse>(query ? `/catalog?${query}` : '/catalog')
    },
    placeholderData: keepPreviousData,
    staleTime: 30_000,
  })
}

/** Справочники панели фильтров: меняются редко, поэтому лежат в кеше долго. */
export function useCatalogFilters() {
  return useQuery({
    queryKey: qk.catalog.filters,
    queryFn: () => api.get<FiltersResponse>('/catalog/filters'),
    staleTime: 10 * 60_000,
  })
}

/** Глобальные счётчики «Точной настройки» — считаются ночью, от выбранных фильтров не зависят. */
export function useCatalogFacets() {
  return useQuery({
    queryKey: qk.catalog.facets,
    queryFn: () => api.get<FacetsResponse>('/catalog/facets'),
    staleTime: 10 * 60_000,
  })
}

export function useMetaSummary() {
  return useQuery({
    queryKey: qk.meta.summary,
    queryFn: () => api.get<MetaSummary>('/meta/summary'),
    staleTime: 5 * 60_000,
  })
}
