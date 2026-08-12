import type { ReactNode } from 'react'
import Circle from 'lucide-react/dist/esm/icons/circle'
import CircleDot from 'lucide-react/dist/esm/icons/circle-dot'
import RefreshCw from 'lucide-react/dist/esm/icons/refresh-cw'

import type { Mirror, MirrorsResponse } from '@/features/player/types'
import { cn } from '@/shared/lib/cn'
import { plural } from '@/shared/lib/ruFormat'
import { ErrorPanel, StatePanel } from '@/ui/StatePanel'

interface MirrorTableProps {
  data?: MirrorsResponse
  selectedId?: number
  onSelect: (mirrorId: number) => void
  isLoading: boolean
  isFetching: boolean
  error: unknown
  onRescan: () => void
  className?: string
}

/** Цвет полосы стабильности: зелёный / жёлтый / красный по здоровью зеркала. */
const HEALTH_BAR: Record<string, string> = {
  ok: 'bg-success',
  good: 'bg-success',
  slow: 'bg-warning',
  degraded: 'bg-warning',
  blocked: 'bg-danger',
  dead: 'bg-danger',
  unknown: 'bg-fg-dim',
}

const ROLE_DOT: Record<string, string> = {
  selected: 'bg-accent-3',
  fallback: 'bg-fg-dim',
  blocked: 'bg-danger',
  slow: 'bg-warning',
}

export function MirrorTable({
  data,
  selectedId,
  onSelect,
  isLoading,
  isFetching,
  error,
  onRescan,
  className,
}: MirrorTableProps) {
  const total = data?.total ?? 0

  return (
    <section className={cn('flex w-full flex-col gap-3.5', className)}>
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-3">
          <h2 className="text-lead font-semibold text-fg">Источник потока</h2>
          {total > 0 && (
            <span className="font-mono text-mono-sm text-fg-dim">
              {total} {plural(total, 'зеркало', 'зеркала', 'зеркал')} найдено · переключение без
              потери позиции
            </span>
          )}
        </div>
        <button
          type="button"
          onClick={onRescan}
          className="flex items-center gap-[7px] font-mono text-mono-sm text-accent-3 transition-opacity hover:opacity-80"
        >
          <RefreshCw size={13} className={cn(isFetching && 'animate-spin')} aria-hidden />
          Пересканировать
        </button>
      </header>

      {error ? (
        <ErrorPanel error={error} onRetry={onRescan} title="Зеркала не загрузились" />
      ) : isLoading ? (
        <div className="flex flex-col gap-2">
          {[0, 1, 2].map((i) => (
            <div key={i} className="h-[73px] w-full rounded-lg skeleton-shimmer" />
          ))}
        </div>
      ) : !data?.items.length ? (
        <StatePanel
          title="Рабочих зеркал нет"
          description="Ни один источник не отдал поток для этой серии. Попробуйте пересканировать."
        />
      ) : (
        <div className="w-full overflow-x-auto rounded-lg border border-border bg-surface">
          <table className="w-full min-w-[760px] border-collapse text-left">
            <thead>
              <tr className="bg-surface-2">
                <th className="w-10" />
                <Th>Сайт</Th>
                <Th className="w-[86px]">Качество</Th>
                <Th className="w-[176px]">Озвучка</Th>
                <Th className="w-[158px]">Стабильность</Th>
                <Th className="w-[120px] text-right">Статус</Th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((mirror) => (
                <Row
                  key={mirror.id}
                  mirror={mirror}
                  selected={mirror.id === selectedId}
                  onSelect={onSelect}
                />
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}

function Th({ children, className }: { children?: ReactNode; className?: string }) {
  return (
    <th
      scope="col"
      className={cn(
        'px-[18px] py-2.5 font-mono text-mono-xs font-normal uppercase tracking-[1px] text-fg-dim',
        className,
      )}
    >
      {children}
    </th>
  )
}

function Row({
  mirror,
  selected,
  onSelect,
}: {
  mirror: Mirror
  selected: boolean
  onSelect: (id: number) => void
}) {
  const disabled = !mirror.is_playable
  const width = mirror.reliability_pct !== null ? Math.min(100, mirror.reliability_pct) : 0

  return (
    <tr
      onClick={() => !disabled && onSelect(mirror.id)}
      aria-selected={selected}
      className={cn(
        'border-t border-border transition-colors',
        selected ? 'bg-accent/12' : 'hover:bg-surface-2',
        disabled ? 'cursor-not-allowed opacity-55' : 'cursor-pointer',
      )}
    >
      <td className="pl-[18px]">
        <span className="flex items-center">
          {selected ? (
            <CircleDot size={16} className="text-accent-3" aria-hidden />
          ) : (
            <Circle size={16} className="text-fg-dim" aria-hidden />
          )}
        </span>
      </td>
      <td className="px-[18px] py-[19px]">
        <span className="flex flex-col gap-1">
          <span className={cn('text-ui', selected ? 'text-fg' : 'text-fg-muted')}>
            {mirror.site.name}
          </span>
          <span className="font-mono text-mono-sm text-fg-dim">{mirror.site.domain}</span>
        </span>
      </td>
      <td className="px-[18px] py-[19px] font-mono text-mono text-fg-muted">
        {mirror.quality_max || '—'}
      </td>
      <td className="px-[18px] py-[19px] text-ui-sm text-fg-muted">{mirror.audio_label || '—'}</td>
      <td className="px-[18px] py-[19px]">
        <span className="flex flex-col gap-[7px]">
          <span className="h-1 w-full overflow-hidden rounded-pill bg-fg/10">
            <span
              className={cn('block h-full rounded-pill', HEALTH_BAR[mirror.health] ?? 'bg-fg-dim')}
              style={{ width: `${width}%` }}
            />
          </span>
          <span className="font-mono text-mono-sm text-fg-dim">
            {mirror.stability_label || '—'}
          </span>
        </span>
      </td>
      <td className="px-[18px] py-[19px] text-right">
        <span className="inline-flex items-center gap-1.5 rounded-pill bg-surface-2 px-2.5 py-[5px]">
          <span
            aria-hidden
            className={cn('h-1.5 w-1.5 rounded-full', ROLE_DOT[mirror.role] ?? 'bg-fg-dim')}
          />
          <span className={cn('font-mono text-mono-sm', selected ? 'text-fg' : 'text-fg-muted')}>
            {mirror.role_label || (mirror.is_playable ? 'Резерв' : 'Недоступен')}
          </span>
        </span>
      </td>
    </tr>
  )
}
