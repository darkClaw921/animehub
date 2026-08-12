import type { ReactNode } from 'react'
import Check from 'lucide-react/dist/esm/icons/check'
import Plus from 'lucide-react/dist/esm/icons/plus'
import RefreshCw from 'lucide-react/dist/esm/icons/refresh-cw'
import TriangleAlert from 'lucide-react/dist/esm/icons/triangle-alert'

import type { AnimeSourcesResponse, SourceRow } from '@/features/anime/types'
import { cn } from '@/shared/lib/cn'
import { Button, ButtonLink } from '@/ui/Button'
import { ErrorPanel, StatePanel } from '@/ui/StatePanel'

interface AnimeSourcesTableProps {
  data?: AnimeSourcesResponse
  isLoading: boolean
  isFetching: boolean
  error: unknown
  onRefresh: () => void
}

const TONE: Record<string, string> = {
  ok: 'bg-success/12 text-success',
  warn: 'bg-warning/12 text-warning',
  danger: 'bg-danger/12 text-danger',
  muted: 'bg-veil/10 text-fg-dim',
}

export function AnimeSourcesTable({
  data,
  isLoading,
  isFetching,
  error,
  onRefresh,
}: AnimeSourcesTableProps) {
  return (
    <section className="flex w-full flex-col gap-5">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex flex-col gap-1.5">
          <h2 className="text-h4 font-semibold text-fg">Подключённые источники</h2>
          <p className="text-ui text-fg-muted">
            Сайты, с которых AnimeHub собрал серии этого тайтла
          </p>
        </div>
        <div className="flex items-center gap-2.5">
          <Button
            variant="ghost"
            size="sm"
            onClick={onRefresh}
            loading={isFetching}
            leftIcon={<RefreshCw size={14} />}
          >
            Обновить все
          </Button>
          <ButtonLink to="/import" size="sm" leftIcon={<Plus size={14} />}>
            Добавить источник
          </ButtonLink>
        </div>
      </header>

      {error ? (
        <ErrorPanel error={error} onRetry={onRefresh} title="Источники не загрузились" />
      ) : isLoading ? (
        <div className="flex flex-col gap-2">
          {[0, 1, 2].map((i) => (
            <div key={i} className="h-[66px] w-full rounded-lg skeleton-shimmer" />
          ))}
        </div>
      ) : !data?.items.length ? (
        <StatePanel
          title="Источников пока нет"
          description="Добавьте ссылку на страницу тайтла — AnimeHub разберёт её и подтянет серии."
          action={<ButtonLink to="/import">Добавить источник</ButtonLink>}
        />
      ) : (
        <div className="w-full overflow-x-auto rounded-lg border border-border bg-surface">
          <table className="w-full min-w-[900px] border-collapse text-left">
            <thead>
              <tr className="bg-surface-2">
                <Th>Источник</Th>
                <Th className="w-[150px]">Эпизоды</Th>
                <Th className="w-[250px]">Дорожка</Th>
                <Th className="w-[210px]">Последняя синхронизация</Th>
                <Th className="w-[180px]">Статус</Th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((row) => (
                <Row key={row.id} row={row} />
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}

function Th({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <th
      scope="col"
      className={cn(
        'px-[22px] py-3 font-mono text-mono-xs font-normal uppercase tracking-[1px] text-fg-dim',
        className,
      )}
    >
      {children}
    </th>
  )
}

function Row({ row }: { row: SourceRow }) {
  const failing = row.status_tone === 'danger'

  return (
    <>
      <tr className="border-t border-border align-middle">
        <td className="px-[22px] py-4">
          <div className="flex items-center gap-3">
            <span
              aria-hidden
              className="h-2 w-2 shrink-0 rounded-full"
              style={{ backgroundColor: row.site.accent_color }}
            />
            <span className="flex flex-col gap-[3px]">
              <a
                href={row.url}
                target="_blank"
                rel="noreferrer noopener"
                className="text-ui font-medium text-fg transition-colors hover:text-accent-2"
              >
                {row.site.name}
              </a>
              <span className="font-mono text-mono-sm text-fg-dim">{row.site.domain}</span>
            </span>
          </div>
        </td>
        {/* сколько серий анонсировано, источник знает не всегда — тогда «28 / 0» лишнее */}
        <Cell
          primary={row.episodes_expected > 0 ? row.episodes_label : String(row.episodes_found)}
          secondary={row.episodes_note || row.role_label}
        />
        <Cell primary={row.tracks_summary || '—'} secondary={row.tracks_note} muted />
        <Cell primary={row.last_synced_label || '—'} secondary={row.role_label} muted />
        <td className="px-[22px] py-4">
          <span
            className={cn(
              'inline-flex items-center gap-1.5 rounded-pill px-2.5 py-[5px]',
              TONE[row.status_tone] ?? TONE.muted,
            )}
          >
            {failing ? <TriangleAlert size={12} aria-hidden /> : <Check size={12} aria-hidden />}
            <span className="font-mono text-mono-sm">{row.status_label}</span>
          </span>
        </td>
      </tr>

      {failing && row.error_message && (
        <tr className="border-t border-border">
          <td colSpan={5} className="bg-danger/10 px-[22px] py-3">
            <span className="flex flex-wrap items-center gap-2.5 text-ui-sm text-fg-muted">
              <TriangleAlert size={13} className="shrink-0 text-danger" aria-hidden />
              {row.error_message}
            </span>
          </td>
        </tr>
      )}
    </>
  )
}

function Cell({
  primary,
  secondary,
  muted,
}: {
  primary: string
  secondary?: string
  muted?: boolean
}) {
  return (
    <td className="px-[22px] py-4">
      <span className="flex flex-col gap-[3px]">
        <span className={cn('text-ui-sm', muted ? 'text-fg-muted' : 'text-fg')}>{primary}</span>
        {secondary && (
          <span className="font-mono text-mono-xs text-fg-dim">{secondary}</span>
        )}
      </span>
    </td>
  )
}
