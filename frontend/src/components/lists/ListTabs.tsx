import ArrowUpDown from 'lucide-react/dist/esm/icons/arrow-up-down'
import ChevronDown from 'lucide-react/dist/esm/icons/chevron-down'

import { cn } from '@/shared/lib/cn'
import { LIST_SORTS, LIST_STATUSES, LIST_STATUS_LABELS } from '@/features/lists/format'
import type { ListCounts, ListSort, ListStatus } from '@/features/lists/types'

interface ListTabsProps {
  status: ListStatus
  counts?: ListCounts
  onStatusChange: (status: ListStatus) => void
  sort: ListSort
  onSortChange: (sort: ListSort) => void
}

export function ListTabs({
  status,
  counts,
  onStatusChange,
  sort,
  onSortChange,
}: ListTabsProps) {
  return (
    <div className="flex w-full flex-wrap items-center justify-between gap-3 border-b border-border">
      <div role="tablist" aria-label="Списки" className="-mb-px flex max-w-full gap-1 overflow-x-auto">
        {LIST_STATUSES.map((value) => {
          const active = value === status
          return (
            <button
              key={value}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => onStatusChange(value)}
              className={cn(
                // focus-ring-inset: закладки лежат в overflow-x-auto и занимают его
                // высоту целиком, поэтому внешнее кольцо срезалось бы со всех сторон
                'focus-ring-inset flex shrink-0 items-center gap-[7px] whitespace-nowrap border-b-2 px-3.5 py-3 transition-colors',
                active ? 'border-accent-3' : 'border-transparent hover:border-border',
              )}
            >
              <span
                className={cn(
                  'text-ui-sm',
                  active ? 'font-semibold text-fg' : 'text-fg-muted',
                )}
              >
                {LIST_STATUS_LABELS[value]}
              </span>
              <span
                className={cn('font-mono text-mono-sm', active ? 'text-accent-3' : 'text-fg-dim')}
              >
                {counts ? counts[value] : '—'}
              </span>
            </button>
          )
        })}
      </div>

      <label className="relative mb-2 flex shrink-0 items-center gap-1.5 rounded border border-border bg-surface px-3 py-2">
        <ArrowUpDown size={13} className="shrink-0 text-fg-dim" aria-hidden />
        <span className="sr-only">Сортировка</span>
        <select
          value={sort}
          onChange={(event) => onSortChange(event.target.value as ListSort)}
          className="appearance-none bg-transparent pr-5 font-mono text-mono-sm tracking-[0.2px] text-fg-muted outline-none"
        >
          {LIST_SORTS.map((option) => (
            <option key={option.value} value={option.value} className="bg-surface text-fg">
              {option.label}
            </option>
          ))}
        </select>
        <ChevronDown
          size={13}
          className="pointer-events-none absolute right-2.5 text-fg-dim"
          aria-hidden
        />
      </label>
    </div>
  )
}
