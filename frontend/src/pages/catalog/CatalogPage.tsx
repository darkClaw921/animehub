import { useCallback, useEffect, useMemo, useState } from 'react'
import LayoutGrid from 'lucide-react/dist/esm/icons/layout-grid'
import Rows3 from 'lucide-react/dist/esm/icons/rows-3'
import SearchX from 'lucide-react/dist/esm/icons/search-x'
import { useSearchParams } from 'react-router-dom'

import { AnimeCard } from '@/components/anime/AnimeCard'
import { ActiveFilterChips } from '@/components/catalog/ActiveFilterChips'
import { CatalogFilterBar } from '@/components/catalog/CatalogFilterBar'
import { CatalogSidebar } from '@/components/catalog/CatalogSidebar'
import { NoResultsHint } from '@/components/catalog/NoResultsHint'
import { Pagination } from '@/components/catalog/Pagination'
import { PromoImportTile } from '@/components/catalog/PromoImportTile'
import { PageShell } from '@/components/layout/PageShell'
import {
  EMPTY_FILTERS,
  PER_PAGE_OPTIONS,
  SCORE_MAX,
  SCORE_MIN,
  activeChips,
  clearDimension,
  hasActiveFilters,
  parseFilters,
  writeFilters,
} from '@/features/catalog/params'
import type { CatalogFilters } from '@/features/catalog/types'
import {
  useCatalogFacets,
  useCatalogFilters,
  useCatalogQuery,
  useMetaSummary,
} from '@/features/catalog/useCatalog'
import { ApiError } from '@/shared/api/client'
import { useDebouncedValue } from '@/shared/hooks/useDebouncedValue'
import { cn } from '@/shared/lib/cn'
import { relativePast, sourcesLabelGenitive, titlesLabel } from '@/shared/lib/ruFormat'
import { Button, ButtonLink } from '@/ui/Button'
import { ErrorPanel, StatePanel } from '@/ui/StatePanel'

function round1(value: number): number {
  return Math.round(value * 10) / 10
}

function CardSkeleton() {
  return (
    <div className="flex flex-col gap-2.5">
      <div className="aspect-[5/7] w-full rounded-lg skeleton-shimmer" />
      <div className="h-4 w-3/4 rounded skeleton-shimmer" />
      <div className="h-3 w-1/2 rounded skeleton-shimmer" />
    </div>
  )
}

export default function CatalogPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const filters = useMemo(() => parseFilters(searchParams), [searchParams])

  const reference = useCatalogFilters()
  const facets = useCatalogFacets()
  const summary = useMetaSummary()
  const catalog = useCatalogQuery(filters)

  /** Любая правка фильтра возвращает на первую страницу, если страница не задана явно. */
  const update = useCallback(
    (patch: Partial<CatalogFilters>) => {
      const next: CatalogFilters = { ...filters, page: 1, ...patch }
      setSearchParams(writeFilters(next))
    },
    [filters, setSearchParams],
  )

  // текстовый поиск и ползунок рейтинга уезжают в адрес с задержкой
  const [search, setSearch] = useState(filters.q)
  const debouncedSearch = useDebouncedValue(search, 300)
  useEffect(() => setSearch(filters.q), [filters.q])
  useEffect(() => {
    if (debouncedSearch !== filters.q) update({ q: debouncedSearch })
  }, [debouncedSearch, filters.q, update])

  const [score, setScore] = useState<[number, number]>([
    filters.scoreMin ?? SCORE_MIN,
    filters.scoreMax ?? SCORE_MAX,
  ])
  const debouncedScore = useDebouncedValue(score, 300)
  useEffect(() => {
    setScore([filters.scoreMin ?? SCORE_MIN, filters.scoreMax ?? SCORE_MAX])
  }, [filters.scoreMin, filters.scoreMax])
  useEffect(() => {
    const min = debouncedScore[0] <= SCORE_MIN ? null : round1(debouncedScore[0])
    const max = debouncedScore[1] >= SCORE_MAX ? null : round1(debouncedScore[1])
    if (min !== filters.scoreMin || max !== filters.scoreMax) {
      update({ scoreMin: min, scoreMax: max })
    }
  }, [debouncedScore, filters.scoreMin, filters.scoreMax, update])

  const chips = useMemo(() => activeChips(filters, reference.data), [filters, reference.data])
  const totalTitles = facets.data?.total_titles ?? summary.data?.titles_total ?? 0
  const collectedSites =
    reference.data?.sites.filter((site) => site.titles_count > 0).length ??
    summary.data?.sources_active ??
    0
  const updatedLabel = relativePast(facets.data?.rebuilt_at)

  const page = catalog.data
  const items = page?.items ?? []
  const tooDeep = catalog.error instanceof ApiError && catalog.error.code === 'too_deep'
  // страница уже показана, а данные обновляются — приглушаем сетку вместо мигания скелетоном
  const refreshing = catalog.isFetching && !catalog.isPending

  return (
    <PageShell>
      <div className="page-shell flex flex-col gap-[26px] pb-11 pt-9">
        <header className="flex flex-wrap items-end justify-between gap-4">
          <div className="flex flex-col gap-2">
            <h1 className="text-title-lg font-semibold text-fg">Каталог аниме</h1>
            <div className="flex flex-wrap items-center gap-2.5 font-mono text-mono">
              <span className="tracking-[0.4px] text-fg-muted">{titlesLabel(totalTitles)}</span>
              <span className="text-fg-dim">/</span>
              <span className="tracking-[0.4px] text-fg-muted">
                собрано из {sourcesLabelGenitive(collectedSites)}
              </span>
              {updatedLabel && (
                <>
                  <span className="text-fg-dim">/</span>
                  <span className="flex items-center gap-1.5 tracking-[0.4px] text-success">
                    <span aria-hidden className="h-1.5 w-1.5 rounded-full bg-success" />
                    обновлено {updatedLabel}
                  </span>
                </>
              )}
            </div>
          </div>

          <div
            className="flex items-center gap-0.5 rounded border border-border bg-surface p-[3px]"
            role="group"
            aria-label="Плотность сетки"
          >
            {(
              [
                { code: 'grid', label: 'Компактно', icon: <LayoutGrid size={14} /> },
                { code: 'wide', label: 'Крупно', icon: <Rows3 size={14} /> },
              ] as const
            ).map((option) => (
              <button
                key={option.code}
                type="button"
                title={option.label}
                aria-label={option.label}
                aria-pressed={filters.view === option.code}
                onClick={() => update({ view: option.code, page: filters.page })}
                className={cn(
                  'rounded px-2.5 py-[7px] transition-colors',
                  filters.view === option.code
                    ? 'bg-surface-2 text-fg'
                    : 'text-fg-dim hover:text-fg-muted',
                )}
              >
                {option.icon}
              </button>
            ))}
          </div>
        </header>

        <CatalogFilterBar
          filters={filters}
          reference={reference.data}
          facets={facets.data}
          search={search}
          onSearchChange={setSearch}
          onChange={update}
        />

        <ActiveFilterChips
          chips={chips}
          onChange={update}
          onReset={() => setSearchParams(writeFilters({ ...EMPTY_FILTERS, view: filters.view }))}
        />

        <div className="flex flex-col gap-8 lg:flex-row">
          {/* Сайдбар точной настройки скрыт на телевизоре. Он идёт в разметке до сетки,
              и с пультом путь «вниз от фильтров к первому постеру» проходил бы через
              двадцать с лишним чекбоксов и ползунок — худший маршрут фокуса в приложении.
              Базовые фильтры остаются доступны в верхней панели. */}
          <CatalogSidebar
            className="lg:w-sidebar lg:shrink-0 tv:hidden"
            filters={filters}
            reference={reference.data}
            facets={facets.data}
            loading={reference.isPending}
            score={score}
            onScoreChange={setScore}
            onChange={update}
          />

          <div className="flex min-w-0 flex-1 flex-col gap-6">
            {catalog.isError ? (
              <ErrorPanel
                error={catalog.error}
                onRetry={() => (tooDeep ? update({ page: 1 }) : catalog.refetch())}
                title={tooDeep ? 'Слишком глубокая страница' : 'Каталог не загрузился'}
                retryLabel={tooDeep ? 'Вернуться на первую' : 'Повторить'}
              />
            ) : catalog.isPending ? (
              <div
                className={cn(
                  'grid grid-cols-1 gap-x-5 gap-y-6 sm:grid-cols-2 lg:grid-cols-3',
                  filters.view === 'grid' ? 'xl:grid-cols-4 tv:grid-cols-5' : 'xl:grid-cols-3 tv:grid-cols-4',
                )}
              >
                {Array.from({ length: filters.perPage }).map((_, index) => (
                  <CardSkeleton key={index} />
                ))}
              </div>
            ) : items.length ? (
              <div
                aria-busy={refreshing}
                className={cn(
                  'grid grid-cols-1 gap-x-5 gap-y-6 transition-opacity sm:grid-cols-2 lg:grid-cols-3',
                  filters.view === 'grid' ? 'xl:grid-cols-4 tv:grid-cols-5' : 'xl:grid-cols-3 tv:grid-cols-4',
                  refreshing && 'opacity-60',
                )}
              >
                {items.map((item) => (
                  <AnimeCard key={item.id} item={item} />
                ))}
                <PromoImportTile supportedSites={summary.data?.sites_supported} />
              </div>
            ) : (
              <StatePanel
                icon={<SearchX size={20} aria-hidden />}
                title="Ничего не найдено"
                description={
                  hasActiveFilters(filters)
                    ? 'Снимите часть фильтров или импортируйте нужный тайтл по ссылке — он появится в каталоге через пару минут.'
                    : 'В каталоге пока нет тайтлов. Добавьте первый импортом по ссылке.'
                }
                action={
                  <>
                    {hasActiveFilters(filters) && (
                      <Button
                        variant="ghost"
                        onClick={() =>
                          setSearchParams(writeFilters({ ...EMPTY_FILTERS, view: filters.view }))
                        }
                      >
                        Сбросить фильтры
                      </Button>
                    )}
                    <ButtonLink to="/import">Импорт по ссылке</ButtonLink>
                  </>
                }
              />
            )}

            {page?.hint && (
              <NoResultsHint
                hint={page.hint}
                onRelax={(dimension) => update(clearDimension(dimension))}
              />
            )}

            {page && page.total > 0 && !catalog.isError && (
              <Pagination
                page={page.page}
                pages={page.pages}
                total={page.total}
                perPage={page.per_page}
                perPageOptions={reference.data?.per_page_options ?? PER_PAGE_OPTIONS}
                onPageChange={(value) => {
                  update({ page: value })
                  window.scrollTo({ top: 0, behavior: 'smooth' })
                }}
                onPerPageChange={(value) => update({ perPage: value })}
              />
            )}
          </div>
        </div>
      </div>
    </PageShell>
  )
}
