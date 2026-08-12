import { useState } from 'react'
import CircleAlert from 'lucide-react/dist/esm/icons/circle-alert'
import CircleCheck from 'lucide-react/dist/esm/icons/circle-check'
import CircleX from 'lucide-react/dist/esm/icons/circle-x'
import Copy from 'lucide-react/dist/esm/icons/copy'
import Ellipsis from 'lucide-react/dist/esm/icons/ellipsis'

import { episodeStatusLabel, formatAirDate, formatDuration } from '@/features/import/messages'
import type { EpisodeStatus, JobEpisode } from '@/features/import/types'
import { cn } from '@/shared/lib/cn'
import { CheckboxBox } from '@/ui/Checkbox'

const STATUS_PILL: Record<EpisodeStatus, { className: string; icon: typeof CircleCheck }> = {
  found: { className: 'bg-success/[0.12] text-success', icon: CircleCheck },
  duplicate: { className: 'bg-accent-2/[0.12] text-accent-2', icon: Copy },
  error: { className: 'bg-danger/[0.12] text-danger', icon: CircleX },
  needs_review: { className: 'bg-warning/[0.12] text-warning', icon: CircleAlert },
}

interface ImportEpisodesTableProps {
  episodes: JobEpisode[]
  isLoading: boolean
  isError: boolean
  selectedCount: number
  shownCount: number
  live: boolean
  disabled?: boolean
  footerNote?: string
  onToggle: (episode: JobEpisode, selected: boolean) => void
  onSelectAll: () => void
  onSelectNone: () => void
}

function SkeletonRow() {
  return (
    <tr className="border-b border-border last:border-0">
      <td className="px-4 py-3">
        <span className="block h-[15px] w-[15px] rounded-[3px] border border-border" />
      </td>
      <td className="px-4 py-3">
        <span className="block h-2.5 w-6 rounded-[3px] skeleton-shimmer" />
      </td>
      <td className="px-4 py-3">
        <span className="block h-2.5 w-44 rounded-[3px] skeleton-shimmer" />
      </td>
      <td className="px-4 py-3">
        <span className="block h-2.5 w-[90px] rounded-[3px] skeleton-shimmer" />
      </td>
      <td className="px-4 py-3">
        <span className="block h-2.5 w-10 rounded-[3px] skeleton-shimmer" />
      </td>
      <td className="px-4 py-3">
        <span className="block h-2.5 w-14 rounded-[3px] skeleton-shimmer" />
      </td>
      <td className="px-4 py-3">
        <span className="block h-5 w-24 rounded-pill skeleton-shimmer" />
      </td>
      <td className="px-4 py-3" />
    </tr>
  )
}

export function ImportEpisodesTable({
  episodes,
  isLoading,
  isError,
  selectedCount,
  shownCount,
  live,
  disabled,
  footerNote,
  onToggle,
  onSelectAll,
  onSelectNone,
}: ImportEpisodesTableProps) {
  const [expanded, setExpanded] = useState<number | null>(null)

  const selectable = episodes.filter((episode) => episode.status !== 'error')
  const allSelected = selectable.length > 0 && selectable.every((episode) => episode.selected)

  return (
    <div className="w-full overflow-hidden rounded-lg border border-border bg-surface">
      <div className="w-full overflow-x-auto">
        <table className="w-full min-w-[880px] border-collapse text-left">
          <colgroup>
            <col className="w-[52px]" />
            <col className="w-[76px]" />
            <col />
            <col className="w-[176px]" />
            <col className="w-[86px]" />
            <col className="w-[106px]" />
            <col className="w-[176px]" />
            <col className="w-[56px]" />
          </colgroup>

          <thead>
            <tr className="border-b border-border bg-surface-2 font-mono text-mono-sm uppercase tracking-[0.7px] text-fg-dim">
              <th scope="col" className="px-4 py-3">
                <CheckboxBox
                  checked={allSelected}
                  disabled={disabled || selectable.length === 0}
                  onChange={(value) => (value ? onSelectAll() : onSelectNone())}
                  label={allSelected ? 'Снять выделение со всех серий' : 'Выбрать все серии'}
                />
              </th>
              <th scope="col" className="px-4 py-3 font-normal">
                EP
              </th>
              <th scope="col" className="px-4 py-3 font-normal">
                Название эпизода
              </th>
              <th scope="col" className="px-4 py-3 font-normal">
                Источник
              </th>
              <th scope="col" className="px-4 py-3 font-normal">
                Длит.
              </th>
              <th scope="col" className="px-4 py-3 font-normal">
                Дата
              </th>
              <th scope="col" className="px-4 py-3 font-normal">
                Статус
              </th>
              <th scope="col" className="px-4 py-3">
                <span className="sr-only">Подробности</span>
              </th>
            </tr>
          </thead>

          <tbody>
            {isLoading && episodes.length === 0 ? (
              [0, 1, 2, 3, 4].map((row) => <SkeletonRow key={row} />)
            ) : isError ? (
              <tr>
                <td colSpan={8} className="px-4 py-10 text-center text-ui-sm text-fg-muted">
                  Не удалось загрузить список серий. Разбор при этом продолжается — обновите
                  страницу.
                </td>
              </tr>
            ) : episodes.length === 0 ? (
              <tr>
                <td colSpan={8} className="px-4 py-10 text-center text-ui-sm text-fg-muted">
                  {live
                    ? 'Серии ещё не найдены — разбор идёт.'
                    : 'В этой выборке серий нет. Попробуйте другой фильтр.'}
                </td>
              </tr>
            ) : (
              episodes.map((episode) => {
                const pill = STATUS_PILL[episode.status]
                const PillIcon = pill.icon
                const isOpen = expanded === episode.id
                const details = [
                  episode.quality ? `качество ${episode.quality}` : '',
                  episode.source_labels ? `источник ${episode.source_labels}` : '',
                  episode.error_message,
                ]
                  .filter(Boolean)
                  .join(' · ')

                return (
                  <tr
                    key={episode.id}
                    className={cn(
                      'border-b border-border last:border-0',
                      episode.status === 'error' && 'bg-danger/[0.04]',
                    )}
                  >
                    <td className="px-4 py-3 align-middle">
                      <CheckboxBox
                        checked={episode.selected}
                        disabled={disabled || episode.status === 'error'}
                        onChange={(value) => onToggle(episode, value)}
                        label={`Серия ${episode.display_number}`}
                      />
                    </td>
                    <td className="px-4 py-3 align-middle">
                      <span
                        className={cn(
                          'font-mono text-mono',
                          episode.status === 'error' ? 'text-fg-dim' : 'text-accent-3',
                        )}
                      >
                        {episode.display_number}
                      </span>
                    </td>
                    <td className="px-4 py-3 align-middle">
                      <span
                        className={cn(
                          'block truncate text-ui-sm font-medium',
                          episode.title ? 'text-fg' : 'text-fg-dim',
                        )}
                      >
                        {episode.title || '—'}
                      </span>
                      {isOpen && details && (
                        <span className="mt-1 block font-mono text-mono-sm text-fg-dim">
                          {details}
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3 align-middle">
                      <span className="block truncate font-mono text-mono-sm text-fg-muted">
                        {episode.source_labels || '—'}
                      </span>
                    </td>
                    <td className="px-4 py-3 align-middle">
                      <span className="font-mono text-mono-sm text-fg-dim">
                        {formatDuration(episode.duration_sec)}
                      </span>
                    </td>
                    <td className="px-4 py-3 align-middle">
                      <span className="font-mono text-mono-sm text-fg-dim">
                        {formatAirDate(episode.aired_at)}
                      </span>
                    </td>
                    <td className="px-4 py-3 align-middle">
                      <span
                        className={cn(
                          'inline-flex items-center gap-1.5 rounded-pill px-2.5 py-1',
                          pill.className,
                        )}
                      >
                        <PillIcon size={12} aria-hidden />
                        <span className="font-mono text-mono-sm">
                          {episodeStatusLabel(episode.status, episode.status_label)}
                        </span>
                      </span>
                    </td>
                    <td className="px-4 py-3 align-middle">
                      <button
                        type="button"
                        onClick={() => setExpanded(isOpen ? null : episode.id)}
                        aria-expanded={isOpen}
                        aria-label={`Подробности серии ${episode.display_number}`}
                        className="rounded p-1 text-fg-dim transition-colors hover:text-fg"
                      >
                        <Ellipsis size={15} aria-hidden />
                      </button>
                    </td>
                  </tr>
                )
              })
            )}
          </tbody>
        </table>
      </div>

      <div className="flex flex-wrap items-center gap-2.5 bg-surface-2 px-4 py-3">
        {live && <span className="h-1.5 w-1.5 animate-pulse-dot rounded-pill bg-accent-3" aria-hidden />}
        <span
          className={cn(
            'min-w-0 flex-1 font-mono text-mono-sm',
            live ? 'text-accent-3' : 'text-fg-dim',
          )}
        >
          {footerNote}
        </span>
        <span className="font-mono text-mono-sm uppercase tracking-[0.6px] text-fg-dim">
          Выбрано {selectedCount} из {shownCount}
        </span>
      </div>
    </div>
  )
}
