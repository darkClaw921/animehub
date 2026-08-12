import { cn } from '@/shared/lib/cn'
import { Skeleton } from '@/components/lists/Blocks'

export interface StatItem {
  value: string
  label: string
  accent?: boolean
}

/**
 * Полоса метрик профиля: ячейки одинаковой ширины с волосяными разделителями.
 * Разделители сделаны зазором в 1px на фоне цвета границы — так они не ломаются при переносе.
 */
export function StatStrip({ items, className }: { items: StatItem[]; className?: string }) {
  return (
    <div
      className={cn(
        'grid w-full grid-cols-2 gap-px overflow-hidden rounded-lg border border-border bg-border sm:grid-cols-3 xl:grid-cols-5',
        className,
      )}
    >
      {items.map((item) => (
        <div key={item.label} className="flex flex-col gap-1.5 bg-surface px-6 py-5">
          <span
            className={cn(
              'text-stat font-semibold',
              item.accent ? 'text-accent-3' : 'text-fg',
            )}
          >
            {item.value}
          </span>
          <span className="font-mono text-mono-sm tracking-[0.3px] text-fg-dim">{item.label}</span>
        </div>
      ))}
    </div>
  )
}

export function StatStripSkeleton() {
  return (
    <div className="grid w-full grid-cols-2 gap-px overflow-hidden rounded-lg border border-border bg-border sm:grid-cols-3 xl:grid-cols-5">
      {Array.from({ length: 5 }).map((_, index) => (
        <div key={index} className="flex flex-col gap-2 bg-surface px-6 py-5">
          <Skeleton className="h-7 w-20" />
          <Skeleton className="h-3 w-28" />
        </div>
      ))}
    </div>
  )
}
