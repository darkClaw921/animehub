import { Link } from 'react-router-dom'
import Check from 'lucide-react/dist/esm/icons/check'
import Play from 'lucide-react/dist/esm/icons/play'

import { PanelHead, Skeleton } from '@/components/lists/Blocks'
import { animePath, watchPath } from '@/features/lists/format'
import type { HistoryItem } from '@/features/lists/types'
import { Button } from '@/ui/Button'
import { ErrorPanel } from '@/ui/StatePanel'

interface ActivityPanelProps {
  items: HistoryItem[]
  isLoading?: boolean
  error?: unknown
  onRetry?: () => void
  onShowAll?: () => void
  expanded?: boolean
}

/** «Последняя активность» — лента /me/history в правой колонке. */
export function ActivityPanel({
  items,
  isLoading,
  error,
  onRetry,
  onShowAll,
  expanded,
}: ActivityPanelProps) {
  if (error) return <ErrorPanel error={error} title="История не загрузилась" onRetry={onRetry} />

  return (
    <section className="w-full overflow-hidden rounded-lg border border-border bg-surface">
      <PanelHead
        title="Последняя активность"
        action={
          onShowAll && (
            <button
              type="button"
              onClick={onShowAll}
              className="font-mono text-mono-sm text-accent-3 transition-opacity hover:opacity-80"
            >
              {expanded ? 'свернуть' : 'всё'}
            </button>
          )
        }
      />

      {isLoading ? (
        <div className="flex flex-col gap-4 p-4">
          {Array.from({ length: 4 }).map((_, index) => (
            <div key={index} className="flex items-start gap-3">
              <Skeleton className="h-[26px] w-[26px] rounded-pill" />
              <div className="flex flex-1 flex-col gap-1.5">
                <Skeleton className="h-3 w-2/3" />
                <Skeleton className="h-3 w-1/2" />
              </div>
            </div>
          ))}
        </div>
      ) : items.length ? (
        <ul className="flex flex-col gap-4 p-4">
          {items.map((item) => (
            <ActivityRow key={`${item.episode_id}-${item.updated_at}`} item={item} />
          ))}
        </ul>
      ) : (
        <p className="px-4 py-8 text-center text-ui-sm text-fg-muted">
          Здесь появится история просмотра: серии, оценки и переносы между списками.
        </p>
      )}
    </section>
  )
}

function ActivityRow({ item }: { item: HistoryItem }) {
  return (
    <li className="flex items-start gap-2.5">
      <span
        className="flex h-[26px] w-[26px] shrink-0 items-center justify-center rounded-pill border border-border bg-surface-2 text-fg-muted"
        aria-hidden
      >
        {item.is_watched ? <Check size={12} /> : <Play size={12} />}
      </span>
      <div className="flex min-w-0 flex-1 flex-col gap-1">
        <Link
          to={watchPath(item.anime_id, item.episode_number)}
          className="text-mono font-medium leading-[17px] text-fg transition-colors hover:text-accent-2"
        >
          {item.action_label}
        </Link>
        <Link
          to={animePath(item.slug)}
          className="truncate font-mono text-mono-xs leading-[14px] text-fg-dim transition-colors hover:text-fg-muted"
        >
          {item.source_label}
        </Link>
      </div>
      <span className="shrink-0 font-mono text-mono-xs text-fg-dim">{item.when_label}</span>
    </li>
  )
}

interface HistoryTimelineProps {
  items: HistoryItem[]
  hasMore: boolean
  loadingMore: boolean
  onLoadMore: () => void
  isLoading?: boolean
}

/** Развёрнутая история под блоком «Продолжить просмотр» — по кнопке «Вся история». */
export function HistoryTimeline({
  items,
  hasMore,
  loadingMore,
  onLoadMore,
  isLoading,
}: HistoryTimelineProps) {
  if (isLoading) {
    return (
      <div className="flex flex-col gap-3 rounded-lg border border-border bg-surface p-4">
        {Array.from({ length: 4 }).map((_, index) => (
          <Skeleton key={index} className="h-8 w-full" />
        ))}
      </div>
    )
  }

  if (!items.length) {
    return (
      <p className="rounded-lg border border-dashed border-border px-4 py-8 text-center text-ui-sm text-fg-muted">
        История пуста — она заполнится, как только вы начнёте смотреть.
      </p>
    )
  }

  return (
    <div className="flex flex-col rounded-lg border border-border bg-surface">
      <ul className="flex flex-col">
        {items.map((item) => (
          <li
            key={`${item.episode_id}-${item.updated_at}`}
            className="flex flex-wrap items-center gap-3 border-b border-border px-4 py-3 last:border-b-0"
          >
            <span className="w-[92px] shrink-0 font-mono text-mono-sm text-fg-dim">
              {item.day_label}
            </span>
            <Link
              to={watchPath(item.anime_id, item.episode_number)}
              className="min-w-0 flex-1 truncate text-ui-sm text-fg transition-colors hover:text-accent-2"
            >
              {item.action_label} · {item.title}
            </Link>
            {item.site_name && (
              <span className="shrink-0 font-mono text-mono-sm text-fg-dim">{item.site_name}</span>
            )}
            <span className="shrink-0 font-mono text-mono-sm text-fg-dim">{item.when_label}</span>
          </li>
        ))}
      </ul>
      {hasMore && (
        <div className="flex justify-center px-4 py-3">
          <Button variant="subtle" size="sm" onClick={onLoadMore} loading={loadingMore}>
            Показать ещё
          </Button>
        </div>
      )}
    </div>
  )
}
