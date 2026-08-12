import { useCallback, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import EllipsisVertical from 'lucide-react/dist/esm/icons/ellipsis-vertical'
import Play from 'lucide-react/dist/esm/icons/play'
import Star from 'lucide-react/dist/esm/icons/star'
import Trash2 from 'lucide-react/dist/esm/icons/trash-2'

import { PosterBox, ProgressTrack } from '@/components/lists/Blocks'
import { PortalMenu } from '@/components/lists/PortalMenu'
import { SourceChip } from '@/components/lists/SourceChips'
import { LIST_STATUSES, LIST_STATUS_LABELS, animePath, watchPath } from '@/features/lists/format'
import type { ListRow, ListStatus } from '@/features/lists/types'
import { cn } from '@/shared/lib/cn'

const SCORES = [10, 9.5, 9, 8.5, 8, 7.5, 7, 6, 5, 4, 3]

interface WatchlistRowProps {
  row: ListRow
  onStatusChange: (status: ListStatus) => void
  onScoreChange: (score: number | null) => void
  onRemove: () => void
  busy?: boolean
}

export function WatchlistRow({
  row,
  onStatusChange,
  onScoreChange,
  onRemove,
  busy,
}: WatchlistRowProps) {
  return (
    <tr
      className={cn(
        'border-b border-border transition-colors hover:bg-surface-2/60',
        busy && 'opacity-60',
      )}
    >
      <td className="px-4 py-3">
        <div className="flex items-center gap-3">
          <PosterBox className="h-[58px] w-[42px]" />
          <div className="flex min-w-0 flex-col gap-1">
            <Link
              to={animePath(row.slug)}
              className="line-clamp-2 text-card font-semibold text-fg transition-colors hover:text-accent-2"
            >
              {row.title}
            </Link>
            <span className="font-mono text-mono-sm text-fg-dim">{row.meta_label}</span>
          </div>
        </div>
      </td>

      <td className="w-[170px] px-4 py-3 align-middle">
        <div className="flex flex-col gap-[7px]">
          <div className="flex items-center justify-between gap-2">
            <span className="font-mono text-mono text-fg">{row.progress_label}</span>
            <span className="font-mono text-mono-sm text-fg-dim">{row.percent_label}</span>
          </div>
          <ProgressTrack percent={row.percent} className="h-1" />
        </div>
      </td>

      <td className="w-[146px] px-4 py-3 align-middle">
        {row.sources.length ? (
          <div className="flex items-center gap-1.5">
            <SourceChip label={row.source_label} color={row.sources[0]?.accent_color} />
            {row.sources_extra > 0 && (
              <span
                className="font-mono text-mono-sm text-fg-dim"
                title={row.sources.map((site) => site.name).join(', ')}
              >
                {row.sources_extra_label}
              </span>
            )}
          </div>
        ) : (
          <span className="font-mono text-mono-sm text-fg-dim">нет</span>
        )}
      </td>

      <td className="w-[74px] px-4 py-3 align-middle">
        <ScoreMenu score={row.score} onChange={onScoreChange} title={row.title} />
      </td>

      <td className="w-[92px] px-4 py-3 align-middle">
        <span className="whitespace-nowrap font-mono text-mono-sm text-fg-dim">
          {row.updated_label}
        </span>
      </td>

      <td className="w-[44px] px-2 py-3 text-center align-middle">
        <RowMenu row={row} onStatusChange={onStatusChange} onRemove={onRemove} />
      </td>
    </tr>
  )
}

function ScoreMenu({
  score,
  onChange,
  title,
}: {
  score: number | null
  onChange: (score: number | null) => void
  title: string
}) {
  const [open, setOpen] = useState(false)
  const anchorRef = useRef<HTMLButtonElement>(null)
  const close = useCallback(() => setOpen(false), [])

  return (
    <>
      <button
        ref={anchorRef}
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label={`Оценка тайтла «${title}»`}
        className="flex items-center gap-1.5 rounded px-1 py-1 transition-colors hover:bg-surface-2"
      >
        <Star size={12} className={score == null ? 'text-fg-dim' : 'text-warning'} aria-hidden />
        <span className={cn('font-mono text-mono', score == null ? 'text-fg-dim' : 'text-fg')}>
          {score == null ? '—' : String(score)}
        </span>
      </button>

      <PortalMenu
        anchorRef={anchorRef}
        open={open}
        onClose={close}
        width={180}
        label={`Оценка тайтла «${title}»`}
        className="grid grid-cols-3 gap-1"
      >
        {SCORES.map((value) => (
          <button
            key={value}
            type="button"
            role="menuitem"
            onClick={() => {
              onChange(value)
              close()
            }}
            className={cn(
              'rounded px-2 py-1.5 font-mono text-mono transition-colors hover:bg-surface-2',
              score === value ? 'bg-accent/20 text-accent-3' : 'text-fg',
            )}
          >
            {value}
          </button>
        ))}
        <button
          type="button"
          role="menuitem"
          onClick={() => {
            onChange(null)
            close()
          }}
          className="col-span-3 rounded px-2 py-1.5 text-left text-ui-sm text-fg-muted transition-colors hover:bg-surface-2"
        >
          Снять оценку
        </button>
      </PortalMenu>
    </>
  )
}

function RowMenu({
  row,
  onStatusChange,
  onRemove,
}: {
  row: ListRow
  onStatusChange: (status: ListStatus) => void
  onRemove: () => void
}) {
  const [open, setOpen] = useState(false)
  const anchorRef = useRef<HTMLButtonElement>(null)
  const close = useCallback(() => setOpen(false), [])

  return (
    <>
      <button
        ref={anchorRef}
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label={`Действия с тайтлом «${row.title}»`}
        className="rounded p-1 text-fg-dim transition-colors hover:bg-surface-2 hover:text-fg"
      >
        <EllipsisVertical size={16} aria-hidden />
      </button>

      <PortalMenu
        anchorRef={anchorRef}
        open={open}
        onClose={close}
        width={224}
        label={`Действия с тайтлом «${row.title}»`}
        className="flex flex-col"
      >
        <span className="px-2.5 py-1.5 font-mono text-mono-xs uppercase tracking-[0.6px] text-fg-dim">
          Переместить в
        </span>
        {LIST_STATUSES.map((value) => (
          <button
            key={value}
            type="button"
            role="menuitem"
            disabled={value === row.status}
            onClick={() => {
              onStatusChange(value)
              close()
            }}
            className={cn(
              'rounded px-2.5 py-2 text-left text-ui-sm transition-colors hover:bg-surface-2',
              value === row.status ? 'text-accent-3' : 'text-fg',
              'disabled:cursor-default disabled:hover:bg-transparent',
            )}
          >
            {LIST_STATUS_LABELS[value]}
          </button>
        ))}

        <span className="my-1 h-px bg-border" aria-hidden />

        <Link
          to={watchPath(row.anime_id, Math.min(row.episodes_watched + 1, row.episodes_total || 1))}
          role="menuitem"
          className="flex items-center gap-2 rounded px-2.5 py-2 text-ui-sm text-fg transition-colors hover:bg-surface-2"
        >
          <Play size={13} aria-hidden />
          Смотреть дальше
        </Link>
        <button
          type="button"
          role="menuitem"
          onClick={() => {
            onRemove()
            close()
          }}
          className="flex items-center gap-2 rounded px-2.5 py-2 text-left text-ui-sm text-danger transition-colors hover:bg-danger/10"
        >
          <Trash2 size={13} aria-hidden />
          Убрать из списка
        </button>
      </PortalMenu>
    </>
  )
}
