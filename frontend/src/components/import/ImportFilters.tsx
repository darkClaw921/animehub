import type { EpisodeFilter, JobEpisodesResponse } from '@/features/import/types'
import { cn } from '@/shared/lib/cn'

type Counts = JobEpisodesResponse['counts']

const FILTERS: { key: EpisodeFilter; label: string; count: (counts: Counts) => number }[] = [
  { key: 'all', label: 'Все', count: (c) => c.all },
  { key: 'new', label: 'Новые', count: (c) => c.new },
  { key: 'duplicates', label: 'Дубликаты', count: (c) => c.duplicates },
  { key: 'errors', label: 'Ошибки', count: (c) => c.errors },
  { key: 'needs_review', label: 'Проверка', count: (c) => c.needs_review },
]

interface ImportFiltersProps {
  value: EpisodeFilter
  counts?: Counts
  onChange: (filter: EpisodeFilter) => void
}

export function ImportFilters({ value, counts, onChange }: ImportFiltersProps) {
  const data: Counts = counts ?? { all: 0, new: 0, duplicates: 0, errors: 0, needs_review: 0 }

  return (
    <div className="flex flex-wrap items-center gap-2">
      {FILTERS.map((filter) => {
        const count = filter.count(data)
        // «проверка» появляется только когда такие серии есть — в макете фильтров четыре
        if (filter.key === 'needs_review' && count === 0 && value !== 'needs_review') return null
        const active = value === filter.key

        return (
          <button
            key={filter.key}
            type="button"
            aria-pressed={active}
            onClick={() => onChange(filter.key)}
            className={cn(
              'rounded border px-3 py-1.5 font-mono text-mono-sm transition-colors',
              active
                ? 'border-accent bg-surface-2 text-fg'
                : 'border-border text-fg-dim hover:text-fg',
            )}
          >
            {filter.label} · {count}
          </button>
        )
      })}
    </div>
  )
}
