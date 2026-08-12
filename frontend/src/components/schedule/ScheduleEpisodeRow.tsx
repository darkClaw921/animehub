import { Link } from 'react-router-dom'

import type { ScheduleItem } from '@/features/schedule/types'
import { cn } from '@/shared/lib/cn'

interface ScheduleEpisodeRowProps {
  item: ScheduleItem
  /** cell — плитка в колонке дня, row — строка в боковой панели. */
  variant?: 'cell' | 'row'
  /** День уже прошёл: карточка приглушается, как в макете. */
  dimmed?: boolean
  /** Серия сегодня и ещё не вышла — подсвечиваем бирюзовым. */
  highlighted?: boolean
  className?: string
}

/** Вышедшую серию открываем сразу в плеере, ожидаемую — на карточке тайтла. */
function targetOf(item: ScheduleItem): string {
  if (item.is_aired && item.episode_id) {
    return `/watch/${item.anime_id}/s${item.season_no}/e${item.episode_no}`
  }
  return `/anime/${item.slug || item.anime_id}`
}

export function ScheduleEpisodeRow({
  item,
  variant = 'cell',
  dimmed = false,
  highlighted = false,
  className,
}: ScheduleEpisodeRowProps) {
  if (variant === 'row') {
    return (
      <Link
        to={targetOf(item)}
        className={cn(
          'flex items-center gap-3.5 border-b border-border px-4 py-3.5 transition-colors last:border-b-0 hover:bg-surface-2',
          className,
        )}
      >
        <span className="w-[46px] shrink-0 font-mono text-mono tabular-nums text-fg">
          {item.time_label}
        </span>
        <span className="flex min-w-0 flex-1 flex-col gap-1">
          <span className="truncate text-ui-sm font-medium text-fg">{item.title}</span>
          <span
            className={cn(
              'font-mono text-mono-xs',
              item.is_aired ? 'text-success' : 'text-accent-3',
            )}
          >
            {item.is_aired
              ? item.sources_label
                ? `уже вышла · ${item.sources_label}`
                : 'уже вышла'
              : item.relative_label}
          </span>
        </span>
        <span className="shrink-0 font-mono text-mono-xs text-fg-dim">{item.episode_label}</span>
      </Link>
    )
  }

  return (
    <Link
      to={targetOf(item)}
      className={cn(
        'flex w-full flex-col gap-2 rounded border p-2.5 transition-colors',
        highlighted
          ? 'border-accent-3 bg-accent-3/[0.08] hover:bg-accent-3/[0.14]'
          : 'border-border bg-surface-2 hover:border-fg-dim',
        dimmed && 'opacity-[0.55] hover:opacity-100',
        className,
      )}
    >
      <span className="flex items-center justify-between gap-2">
        <span
          className={cn(
            'font-mono text-mono-sm tabular-nums tracking-[0.3px]',
            item.is_aired ? 'text-fg-dim' : 'text-accent-3',
          )}
        >
          {item.time_label}
        </span>
        <span className="font-mono text-mono-xs text-fg-dim">{item.episode_label}</span>
      </span>
      <span className="line-clamp-2 text-mono font-semibold leading-4 text-fg">{item.title}</span>
      <span
        className={cn(
          'font-mono text-mono-xs leading-[14px]',
          highlighted ? 'text-accent-3' : 'text-fg-dim',
        )}
      >
        {item.note}
      </span>
    </Link>
  )
}
