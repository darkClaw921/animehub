import ChevronDown from 'lucide-react/dist/esm/icons/chevron-down'
import Inbox from 'lucide-react/dist/esm/icons/inbox'

import { Skeleton } from '@/components/lists/Blocks'
import { WatchlistRow } from '@/components/lists/WatchlistRow'
import { LIST_STATUS_LABELS, listSummary } from '@/features/lists/format'
import type { ListRow, ListStatus } from '@/features/lists/types'
import { Button, ButtonLink } from '@/ui/Button'
import { ErrorPanel, StatePanel } from '@/ui/StatePanel'

const HEAD = [
  { label: 'Тайтл', className: '' },
  { label: 'Прогресс', className: 'w-[170px]' },
  { label: 'Источники', className: 'w-[146px]' },
  { label: 'Оценка', className: 'w-[74px]' },
  { label: 'Обновлено', className: 'w-[92px]' },
  { label: '', className: 'w-[44px]' },
]

interface WatchlistTableProps {
  rows: ListRow[]
  status: ListStatus
  total: number
  hasMore: boolean
  loadingMore: boolean
  onLoadMore: () => void
  isLoading: boolean
  error: unknown
  onRetry: () => void
  onStatusChange: (row: ListRow, status: ListStatus) => void
  onScoreChange: (row: ListRow, score: number | null) => void
  onRemove: (row: ListRow) => void
  pendingIds: number[]
  /** У пользователя вообще нет тайтлов — пустое состояние другое, с призывом импортировать. */
  emptyLibrary: boolean
}

export function WatchlistTable({
  rows,
  status,
  total,
  hasMore,
  loadingMore,
  onLoadMore,
  isLoading,
  error,
  onRetry,
  onStatusChange,
  onScoreChange,
  onRemove,
  pendingIds,
  emptyLibrary,
}: WatchlistTableProps) {
  if (error) return <ErrorPanel error={error} title="Список не загрузился" onRetry={onRetry} />

  if (isLoading) return <WatchlistTableSkeleton />

  if (!rows.length) {
    return (
      <StatePanel
        icon={<Inbox size={20} aria-hidden />}
        title={
          emptyLibrary
            ? 'В ваших списках пока пусто'
            : `В списке «${LIST_STATUS_LABELS[status]}» пока пусто`
        }
        description={
          emptyLibrary
            ? 'Вставьте ссылку на тайтл с любого сайта — мы разберём серии и добавим их в ваш список.'
            : 'Перенесите сюда тайтлы из другого списка через меню строки или добавьте новый по ссылке.'
        }
        action={
          <>
            <ButtonLink to="/import" size="sm">
              Импортировать по ссылке
            </ButtonLink>
            <ButtonLink to="/catalog" size="sm" variant="ghost">
              Открыть каталог
            </ButtonLink>
          </>
        }
      />
    )
  }

  return (
    <div className="w-full overflow-hidden rounded-lg border border-border bg-surface">
      <div className="w-full overflow-x-auto">
        <table className="w-full min-w-[780px] border-collapse text-left">
          <thead className="bg-surface-2">
            <tr className="border-b border-border">
              {HEAD.map((cell, index) => (
                <th
                  key={cell.label || index}
                  scope="col"
                  className={`px-4 py-[11px] font-mono text-mono-xs font-normal uppercase tracking-[0.8px] text-fg-dim ${cell.className}`}
                >
                  {cell.label || <span className="sr-only">Действия</span>}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <WatchlistRow
                key={row.anime_id}
                row={row}
                busy={pendingIds.includes(row.anime_id)}
                onStatusChange={(next) => onStatusChange(row, next)}
                onScoreChange={(score) => onScoreChange(row, score)}
                onRemove={() => onRemove(row)}
              />
            ))}
          </tbody>
        </table>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3.5">
        <span className="font-mono text-mono-sm text-fg-dim">
          {listSummary(rows.length, total, status)}
        </span>
        {hasMore && (
          <Button
            variant="subtle"
            size="sm"
            onClick={onLoadMore}
            loading={loadingMore}
            rightIcon={loadingMore ? undefined : <ChevronDown size={13} />}
          >
            Показать ещё
          </Button>
        )}
      </div>
    </div>
  )
}

export function WatchlistTableSkeleton({ rows = 5 }: { rows?: number }) {
  return (
    <div className="w-full overflow-hidden rounded-lg border border-border bg-surface">
      <div className="h-[35px] border-b border-border bg-surface-2" />
      {Array.from({ length: rows }).map((_, index) => (
        <div key={index} className="flex items-center gap-4 border-b border-border px-4 py-3">
          <Skeleton className="h-[58px] w-[42px]" />
          <div className="flex flex-1 flex-col gap-2">
            <Skeleton className="h-4 w-2/5" />
            <Skeleton className="h-3 w-1/4" />
          </div>
          <Skeleton className="hidden h-4 w-[170px] sm:block" />
          <Skeleton className="hidden h-6 w-[110px] rounded-pill md:block" />
          <Skeleton className="hidden h-4 w-[60px] lg:block" />
        </div>
      ))}
      <div className="flex items-center justify-between px-4 py-3.5">
        <Skeleton className="h-3 w-56" />
      </div>
    </div>
  )
}
