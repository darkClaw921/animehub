import type { ReactNode } from 'react'
import ArrowDownNarrowWide from 'lucide-react/dist/esm/icons/arrow-down-narrow-wide'
import ArrowUpNarrowWide from 'lucide-react/dist/esm/icons/arrow-up-narrow-wide'
import ChevronDown from 'lucide-react/dist/esm/icons/chevron-down'
import ChevronLeft from 'lucide-react/dist/esm/icons/chevron-left'
import ChevronRight from 'lucide-react/dist/esm/icons/chevron-right'
import Film from 'lucide-react/dist/esm/icons/film'

import { EpisodeRowCard } from '@/components/anime/EpisodeRowCard'
import type { EpisodeSort, EpisodesPage, SeasonTab } from '@/features/anime/types'
import { cn } from '@/shared/lib/cn'
import { episodesLabel } from '@/shared/lib/ruFormat'
import { ErrorPanel, StatePanel } from '@/ui/StatePanel'

interface EpisodesSectionProps {
  animeId: number
  subtitle: string
  tabs: SeasonTab[]
  activeTab: string
  onTab: (code: string) => void
  sort: EpisodeSort
  onSort: () => void
  expanded: boolean
  onExpand: () => void
  page: EpisodesPage | undefined
  isLoading: boolean
  isFetching: boolean
  error: unknown
  onRetry: () => void
  onPage: (page: number) => void
  currentEpisodeId?: number
}

export function EpisodesSection({
  animeId,
  subtitle,
  tabs,
  activeTab,
  onTab,
  sort,
  onSort,
  expanded,
  onExpand,
  page,
  isLoading,
  isFetching,
  error,
  onRetry,
  onPage,
  currentEpisodeId,
}: EpisodesSectionProps) {
  const canExpand = !expanded && Boolean(page && page.total > page.items.length)

  return (
    <section className="flex w-full flex-col gap-5">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex flex-col gap-1.5">
          <h2 className="text-h4 font-semibold text-fg">Серии</h2>
          <p className="text-ui text-fg-muted">{subtitle}</p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {tabs.length > 1 && (
            <div className="flex items-center gap-[3px] rounded bg-surface p-[3px]">
              {tabs.map((tab) => (
                <button
                  key={tab.code}
                  type="button"
                  onClick={() => onTab(tab.code)}
                  aria-pressed={tab.code === activeTab}
                  className={cn(
                    'rounded px-3.5 py-2 text-ui-sm transition-colors',
                    tab.code === activeTab
                      ? 'bg-accent text-fg-on-accent'
                      : 'text-fg-muted hover:text-fg',
                  )}
                >
                  {tab.label}
                </button>
              ))}
            </div>
          )}

          <button
            type="button"
            onClick={onSort}
            className="flex items-center gap-2 rounded border border-border px-3.5 py-2.5 text-ui-sm text-fg-muted transition-colors hover:border-fg-dim hover:text-fg"
          >
            {sort === '-number' ? (
              <ArrowDownNarrowWide size={14} aria-hidden />
            ) : (
              <ArrowUpNarrowWide size={14} aria-hidden />
            )}
            {sort === '-number' ? 'Сначала новые' : 'Сначала старые'}
          </button>
        </div>
      </header>

      {error ? (
        <ErrorPanel error={error} onRetry={onRetry} title="Серии не загрузились" />
      ) : isLoading ? (
        <div className="flex flex-col gap-2.5">
          {Array.from({ length: 6 }).map((_, i) => (
            <div key={i} className="h-[98px] w-full rounded-lg skeleton-shimmer" />
          ))}
        </div>
      ) : !page?.items.length ? (
        <StatePanel
          icon={<Film size={20} aria-hidden />}
          title="Серий пока нет"
          description="Ни один из подключённых источников не отдал серии для этой выборки."
        />
      ) : (
        <>
          <div
            aria-busy={isFetching}
            className={cn('flex flex-col gap-2.5 transition-opacity', isFetching && 'opacity-60')}
          >
            {page.items.map((episode) => (
              <EpisodeRowCard
                key={episode.id}
                episode={episode}
                animeId={animeId}
                current={episode.id === currentEpisodeId}
              />
            ))}
          </div>

          {canExpand && (
            <div className="flex justify-center pt-1.5">
              <button
                type="button"
                onClick={onExpand}
                className="flex items-center gap-2 rounded border border-border px-[22px] py-3 text-ui-sm text-fg transition-colors hover:border-fg-dim hover:bg-surface-2"
              >
                <ChevronDown size={14} aria-hidden />
                Показать все {episodesLabel(page.total)}
              </button>
            </div>
          )}

          {/* Сотня серий на странице — предел бэкенда, у длинных тайтлов остаётся перелистывание */}
          {expanded && page.pages > 1 && (
            <div className="flex items-center justify-center gap-3 pt-1.5">
              <PageNav
                label="Предыдущие серии"
                disabled={page.page <= 1}
                onClick={() => onPage(page.page - 1)}
              >
                <ChevronLeft size={15} aria-hidden />
              </PageNav>
              <span className="font-mono text-mono-sm text-fg-dim">
                {page.page} / {page.pages}
              </span>
              <PageNav
                label="Следующие серии"
                disabled={page.page >= page.pages}
                onClick={() => onPage(page.page + 1)}
              >
                <ChevronRight size={15} aria-hidden />
              </PageNav>
            </div>
          )}
        </>
      )}
    </section>
  )
}

function PageNav({
  label,
  disabled,
  onClick,
  children,
}: {
  label: string
  disabled: boolean
  onClick: () => void
  children: ReactNode
}) {
  return (
    <button
      type="button"
      aria-label={label}
      disabled={disabled}
      onClick={onClick}
      className="flex h-[34px] w-[34px] items-center justify-center rounded border border-border text-fg-muted transition-colors hover:border-fg-dim hover:text-fg disabled:opacity-40"
    >
      {children}
    </button>
  )
}
