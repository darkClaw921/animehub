import Moon from 'lucide-react/dist/esm/icons/moon'

import { ScheduleEpisodeRow } from '@/components/schedule/ScheduleEpisodeRow'
import type { ScheduleDayData } from '@/features/schedule/types'
import { cn } from '@/shared/lib/cn'

/** Колонка одного дня недели: шапка с числом и плитки серий. */
export function ScheduleDay({ day }: { day: ScheduleDayData }) {
  return (
    <div
      className={cn(
        'flex h-full min-h-[240px] flex-col gap-2.5 rounded-lg border p-3',
        day.is_today ? 'border-accent bg-today' : 'border-border bg-surface',
      )}
    >
      <div className="flex items-center gap-[7px]">
        <span
          className={cn(
            'font-mono text-mono-xs uppercase tracking-[1px]',
            day.is_today ? 'text-accent-3' : 'text-fg-dim',
          )}
        >
          {day.weekday}
        </span>
        <span
          className={cn(
            'text-[15px] font-semibold',
            day.is_past && !day.is_today ? 'text-fg-dim' : 'text-fg',
          )}
        >
          {day.day}
        </span>
        {day.is_today && (
          <span aria-hidden className="h-[5px] w-[5px] rounded-full bg-accent-3 shadow-glow-dot" />
        )}
        <span className="sr-only">{day.weekday_full}</span>
      </div>

      {day.items.length ? (
        <div className="flex flex-col gap-2.5">
          {day.items.map((item) => (
            <ScheduleEpisodeRow
              key={`${item.anime_id}-${item.season_no}-${item.episode_no}`}
              item={item}
              dimmed={day.is_past && item.is_aired}
              highlighted={day.is_today && !item.is_aired}
            />
          ))}
        </div>
      ) : (
        <div className="flex flex-1 flex-col items-center justify-center gap-1.5 py-6 text-fg-dim">
          <Moon size={16} aria-hidden />
          <span className="font-mono text-mono-xs">{day.empty_label || 'нет релизов'}</span>
        </div>
      )}
    </div>
  )
}
