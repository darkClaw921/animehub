import X from 'lucide-react/dist/esm/icons/x'

import type { CatalogFilters } from '@/features/catalog/types'
import type { FilterChip } from '@/features/catalog/params'

interface ActiveFilterChipsProps {
  chips: FilterChip[]
  onChange: (patch: Partial<CatalogFilters>) => void
  onReset: () => void
}

export function ActiveFilterChips({ chips, onChange, onReset }: ActiveFilterChipsProps) {
  if (!chips.length) return null

  return (
    <div className="flex w-full flex-wrap items-center gap-2">
      <span className="font-mono text-mono-xs uppercase tracking-[1px] text-fg-dim">Активные</span>

      {chips.map((chip) => (
        <button
          key={chip.key}
          type="button"
          onClick={() => onChange(chip.patch)}
          className="group flex items-center gap-[7px] rounded-pill border border-border bg-surface-2 px-2.5 py-1.5 text-mono text-fg-muted transition-colors hover:border-fg-dim hover:text-fg focus-visible:border-fg-dim focus-visible:text-fg"
        >
          <span className="max-w-[220px] truncate">{chip.label}</span>
          <X
            size={11}
            aria-hidden
            className="shrink-0 text-fg-dim group-hover:text-fg group-focus-visible:text-fg"
          />
          <span className="sr-only">снять фильтр</span>
        </button>
      ))}

      <button
        type="button"
        onClick={onReset}
        className="rounded px-1 py-1.5 text-mono font-medium text-accent-3 transition-opacity hover:opacity-80"
      >
        Сбросить всё
      </button>
    </div>
  )
}
