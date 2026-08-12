import { Link } from 'react-router-dom'
import ArrowRight from 'lucide-react/dist/esm/icons/arrow-right'
import Plus from 'lucide-react/dist/esm/icons/plus'

import { PanelHead, Skeleton } from '@/components/lists/Blocks'
import { cn } from '@/shared/lib/cn'
import type { SourceSyncStatus, UserSource } from '@/features/lists/types'
import { ErrorPanel } from '@/ui/StatePanel'

const STATUS_TONE: Record<SourceSyncStatus, string> = {
  synced: 'text-success',
  syncing: 'text-accent-3',
  stale: 'text-warning',
  error: 'text-danger',
  disabled: 'text-fg-dim',
}

const STATUS_DOT: Record<SourceSyncStatus, string> = {
  synced: 'bg-success',
  syncing: 'bg-accent-3 animate-pulse-dot',
  stale: 'bg-warning',
  error: 'bg-danger',
  disabled: 'bg-fg-dim',
}

interface ConnectedSourcesPanelProps {
  items: UserSource[]
  totalLabel: string
  variant?: 'detailed' | 'compact'
  isLoading?: boolean
  error?: unknown
  onRetry?: () => void
  limit?: number
}

/** Подключённые источники со статусом синхронизации: подробный вид и компактный. */
export function ConnectedSourcesPanel({
  items,
  totalLabel,
  variant = 'detailed',
  isLoading,
  error,
  onRetry,
  limit = 6,
}: ConnectedSourcesPanelProps) {
  if (error) return <ErrorPanel error={error} title="Источники не загрузились" onRetry={onRetry} />

  if (isLoading) {
    return (
      <div className="w-full overflow-hidden rounded-lg border border-border bg-surface">
        <div className="h-[46px] border-b border-border" />
        {Array.from({ length: 4 }).map((_, index) => (
          <div key={index} className="flex items-center gap-3 border-b border-border px-4 py-3">
            <Skeleton className="h-8 w-8" />
            <Skeleton className="h-4 flex-1" />
            <Skeleton className="h-3 w-20" />
          </div>
        ))}
      </div>
    )
  }

  const shown = items.slice(0, limit)

  return (
    <section className="w-full overflow-hidden rounded-lg border border-border bg-surface">
      <PanelHead
        title={variant === 'compact' ? 'Ваши источники' : 'Подключённые источники'}
        meta={totalLabel}
      />

      {shown.length ? (
        <ul>
          {shown.map((source) =>
            variant === 'compact' ? (
              <CompactRow key={source.id} source={source} />
            ) : (
              <DetailedRow key={source.id} source={source} />
            ),
          )}
        </ul>
      ) : (
        <p className="px-4 py-8 text-center text-ui-sm text-fg-muted">
          Источники появятся после первого импорта по ссылке.
        </p>
      )}

      {variant === 'compact' ? (
        <Link
          to="/sources"
          className="flex items-center justify-center gap-1.5 px-4 py-3.5 font-mono text-mono-sm text-accent-3 transition-opacity hover:opacity-80"
        >
          Управлять источниками
          <ArrowRight size={12} aria-hidden />
        </Link>
      ) : (
        <Link
          to="/import"
          // focus-ring-inset: ссылка прижата к нижней кромке section с overflow-hidden
          className="focus-ring-inset flex items-center justify-center gap-1.5 px-4 py-3.5 font-mono text-mono-sm tracking-[0.2px] text-accent-3 transition-opacity hover:opacity-80"
        >
          <Plus size={13} aria-hidden />
          Подключить новый источник
        </Link>
      )}
    </section>
  )
}

function DetailedRow({ source }: { source: UserSource }) {
  return (
    <li className="flex items-center gap-3 border-b border-border px-4 py-3">
      <span
        className="flex h-8 w-8 shrink-0 items-center justify-center rounded border border-border bg-surface-2 font-mono text-ui-sm font-semibold text-fg-muted"
        aria-hidden
      >
        {source.logo_letter}
      </span>
      <div className="flex min-w-0 flex-1 flex-col gap-1">
        <span className="truncate text-ui-sm font-medium text-fg">{source.name}</span>
        <span className="truncate font-mono text-mono-xs text-fg-dim">{source.counts_label}</span>
      </div>
      <div className="flex shrink-0 flex-col items-end gap-1.5">
        <span className="flex items-center gap-1.5">
          <span className={cn('h-1.5 w-1.5 rounded-pill', STATUS_DOT[source.status])} aria-hidden />
          <span className={cn('font-mono text-mono-xs', STATUS_TONE[source.status])}>
            {source.status_label}
          </span>
        </span>
        <span className="max-w-[110px] text-right font-mono text-mono-xs text-fg-dim">
          {source.last_label}
        </span>
      </div>
    </li>
  )
}

function CompactRow({ source }: { source: UserSource }) {
  return (
    <li className="flex items-center gap-3 border-b border-border px-4 py-3">
      <span className={cn('h-1.5 w-1.5 shrink-0 rounded-pill', STATUS_DOT[source.status])} aria-hidden />
      <div className="flex min-w-0 flex-1 items-center gap-2">
        <span className="truncate text-ui-sm font-medium text-fg">{source.name}</span>
        <span className="truncate font-mono text-mono-xs text-fg-dim">{source.counts_label}</span>
      </div>
      <span className={cn('shrink-0 font-mono text-mono-xs', STATUS_TONE[source.status])}>
        {source.last_label}
      </span>
    </li>
  )
}
