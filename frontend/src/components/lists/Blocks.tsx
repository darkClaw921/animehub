import type { ReactNode } from 'react'

import { cn } from '@/shared/lib/cn'

/** Заголовок секции: крупный заголовок, подпись и действие справа. */
export function SectionHead({
  title,
  subtitle,
  action,
  size = 'md',
  badge,
}: {
  title: string
  subtitle?: string
  action?: ReactNode
  size?: 'md' | 'lg'
  badge?: ReactNode
}) {
  return (
    <div className="flex w-full flex-wrap items-end justify-between gap-3">
      <div className="flex flex-col gap-1.5">
        <div className="flex items-center gap-2.5">
          <h2
            className={cn(
              'font-semibold',
              size === 'lg' ? 'text-h5 tracking-[-0.4px]' : 'text-h6 tracking-[-0.3px]',
            )}
          >
            {title}
          </h2>
          {badge}
        </div>
        {subtitle && <p className="text-ui-sm text-fg-muted">{subtitle}</p>}
      </div>
      {action}
    </div>
  )
}

/** Шапка панели-карточки: полоска с названием и счётчиком. */
export function PanelHead({
  title,
  meta,
  action,
}: {
  title: string
  meta?: ReactNode
  action?: ReactNode
}) {
  return (
    <div className="flex items-center justify-between gap-3 border-b border-border px-4 py-3.5">
      <h3 className="text-ui font-semibold text-fg">{title}</h3>
      {action ?? (meta ? <span className="font-mono text-mono-sm text-fg-dim">{meta}</span> : null)}
    </div>
  )
}

export function CountBadge({ children }: { children: ReactNode }) {
  return (
    <span className="rounded-pill border border-accent-3 bg-accent-3/12 px-2 py-[3px] font-mono text-mono-xs tracking-[0.3px] text-accent-3">
      {children}
    </span>
  )
}

/** Постер в таблице и списках: обложки не грузятся из-за CSP, поэтому градиент макета. */
export function PosterBox({ className }: { className?: string }) {
  return (
    <span
      aria-hidden
      className={cn('block shrink-0 rounded border border-border bg-grad-poster', className)}
    />
  )
}

export function ProgressTrack({
  percent,
  className,
  fillClassName,
}: {
  percent: number
  className?: string
  fillClassName?: string
}) {
  const width = Math.min(100, Math.max(0, percent))
  return (
    <span className={cn('block w-full overflow-hidden rounded-pill bg-veil/12', className)}>
      <span
        className={cn('block h-full rounded-pill bg-accent-3', fillClassName)}
        style={{ width: `${width}%` }}
      />
    </span>
  )
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={cn('rounded skeleton-shimmer', className)} aria-hidden />
}
