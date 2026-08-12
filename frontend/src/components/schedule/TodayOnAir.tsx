import type { ReactNode } from 'react'
import ChevronRight from 'lucide-react/dist/esm/icons/chevron-right'
import Moon from 'lucide-react/dist/esm/icons/moon'
import { Link } from 'react-router-dom'

import { ScheduleEpisodeRow } from '@/components/schedule/ScheduleEpisodeRow'
import type { ScheduleItem } from '@/features/schedule/types'
import { cn } from '@/shared/lib/cn'
import { ApiError } from '@/shared/api/client'
import { Button } from '@/ui/Button'

interface PanelProps {
  title: string
  countLabel?: string
  isLoading: boolean
  error: unknown
  onRetry: () => void
  emptyText: string
  children?: ReactNode
  footer?: ReactNode
  isEmpty: boolean
}

function Panel({
  title,
  countLabel,
  isLoading,
  error,
  onRetry,
  emptyText,
  children,
  footer,
  isEmpty,
}: PanelProps) {
  return (
    <section className="flex w-full flex-col overflow-hidden rounded-lg border border-border bg-surface">
      <header className="flex items-center justify-between gap-3 border-b border-border px-4 py-3.5">
        <h2 className="text-ui font-semibold text-fg">{title}</h2>
        {countLabel && <span className="font-mono text-mono-sm text-fg-dim">{countLabel}</span>}
      </header>

      {error ? (
        <div className="flex flex-col items-start gap-3 px-4 py-6">
          <p className="text-ui-sm text-danger">
            {error instanceof ApiError ? error.message : 'Не удалось загрузить'}
          </p>
          <Button variant="ghost" size="sm" onClick={onRetry}>
            Повторить
          </Button>
        </div>
      ) : isLoading ? (
        <div className="flex flex-col gap-3 p-4">
          {[0, 1, 2].map((index) => (
            <div key={index} className="h-[34px] w-full rounded skeleton-shimmer" />
          ))}
        </div>
      ) : isEmpty ? (
        <div className="flex flex-col items-center gap-2 px-4 py-10 text-center">
          <Moon size={18} aria-hidden className="text-fg-dim" />
          <p className="text-ui-sm text-fg-muted">{emptyText}</p>
        </div>
      ) : (
        children
      )}

      {footer}
    </section>
  )
}

interface TodayOnAirProps {
  items: ScheduleItem[]
  totalLabel?: string
  isLoading: boolean
  error: unknown
  onRetry: () => void
}

/** «Сегодня в эфире»: вышедшие и ожидаемые серии текущих суток. */
export function TodayOnAir({ items, totalLabel, isLoading, error, onRetry }: TodayOnAirProps) {
  return (
    <Panel
      title="Сегодня в эфире"
      countLabel={totalLabel}
      isLoading={isLoading}
      error={error}
      onRetry={onRetry}
      emptyText="Сегодня релизов нет"
      isEmpty={!items.length}
    >
      <div className="flex flex-col">
        {items.map((item) => (
          <ScheduleEpisodeRow
            key={`${item.anime_id}-${item.episode_no}`}
            item={item}
            variant="row"
          />
        ))}
      </div>
    </Panel>
  )
}

interface UpcomingPanelProps {
  items: ScheduleItem[]
  totalLabel?: string
  isLoading: boolean
  error: unknown
  onRetry: () => void
  onMore?: () => void
  hasMore?: boolean
}

/** «Дальше в ваших тайтлах»: ближайшие серии с относительной подписью. */
export function UpcomingPanel({
  items,
  totalLabel,
  isLoading,
  error,
  onRetry,
  onMore,
  hasMore = false,
}: UpcomingPanelProps) {
  return (
    <Panel
      title="Дальше в ваших тайтлах"
      countLabel={totalLabel}
      isLoading={isLoading}
      error={error}
      onRetry={onRetry}
      emptyText="Ожидаемых серий пока нет"
      isEmpty={!items.length}
      footer={
        items.length > 0 && hasMore && onMore ? (
          <button
            type="button"
            onClick={onMore}
            className="flex items-center justify-center gap-[7px] border-t border-border px-4 py-3.5 font-mono text-mono-sm text-accent-3 transition-colors hover:bg-surface-2"
          >
            Все ожидаемые серии
            <ChevronRight size={13} aria-hidden />
          </button>
        ) : null
      }
    >
      <div className="flex flex-col">
        {items.map((item) => (
          <Link
            key={`${item.anime_id}-${item.episode_no}`}
            to={`/anime/${item.slug || item.anime_id}`}
            className="flex items-center gap-3.5 border-b border-border px-4 py-3.5 transition-colors last:border-b-0 hover:bg-surface-2"
          >
            <span className="flex w-[66px] shrink-0 flex-col gap-[3px]">
              <span
                className={cn(
                  'font-mono text-mono-sm',
                  item.airs_in_sec < 86400 ? 'text-accent-3' : 'text-fg-muted',
                )}
              >
                {item.relative_label}
              </span>
              <span className="font-mono text-mono-xs text-fg-dim">{item.episode_label}</span>
            </span>
            <span className="flex min-w-0 flex-1 flex-col gap-1">
              <span className="truncate text-ui-sm font-medium text-fg">{item.title}</span>
              <span className="font-mono text-mono-xs text-fg-dim">{item.when_label}</span>
            </span>
            <span
              aria-hidden
              className="flex h-7 w-7 shrink-0 items-center justify-center rounded-pill border border-border bg-surface-2 text-fg-dim"
            >
              <ChevronRight size={13} />
            </span>
          </Link>
        ))}
      </div>
    </Panel>
  )
}
