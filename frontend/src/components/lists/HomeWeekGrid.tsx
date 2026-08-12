import { Link } from 'react-router-dom'
import ChevronLeft from 'lucide-react/dist/esm/icons/chevron-left'
import ChevronRight from 'lucide-react/dist/esm/icons/chevron-right'
import ListFilter from 'lucide-react/dist/esm/icons/list-filter'
import Moon from 'lucide-react/dist/esm/icons/moon'

import { Skeleton } from '@/components/lists/Blocks'
import { cn } from '@/shared/lib/cn'
import type { ScheduleDay, ScheduleItem, WeekResponse } from '@/features/home/types'
import { animePath } from '@/features/lists/format'

/**
 * Неделя на персональной главной (макет 07): заголовок «Ваша неделя · …» и
 * переключатель «Только "Смотрю"». Неделя экрана расписания — отдельный компонент
 * components/schedule/ScheduleWeek: там навигация «Сегодня» и легенда под сеткой.
 */
interface HomeWeekGridProps {
  week: WeekResponse
  watchingOnly: boolean
  onToggleScope: () => void
  onPrev: () => void
  onNext: () => void
  loading?: boolean
}

export function HomeWeekGrid({
  week,
  watchingOnly,
  onToggleScope,
  onPrev,
  onNext,
  loading,
}: HomeWeekGridProps) {
  return (
    <section className="flex w-full flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-col gap-1.5">
          <h2 className="text-h6 font-semibold tracking-[-0.4px]">
            Ваша неделя · {week.range_label}
          </h2>
          <p className="font-mono text-mono-sm text-fg-dim">
            {watchingOnly ? 'Только тайтлы из списка «Смотрю»' : 'Только тайтлы из ваших списков'} ·
            время {week.tz_label}
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={onToggleScope}
            aria-pressed={watchingOnly}
            className={cn(
              'flex items-center gap-1.5 rounded border px-3 py-[7px] font-mono text-mono-sm transition-colors',
              watchingOnly
                ? 'border-accent bg-accent/16 text-fg'
                : 'border-border bg-surface-2 text-fg-muted hover:text-fg',
            )}
          >
            <ListFilter size={12} aria-hidden />
            Только «Смотрю»
          </button>
          <button
            type="button"
            onClick={onPrev}
            aria-label="Предыдущая неделя"
            className="flex h-[30px] w-[30px] items-center justify-center rounded border border-border bg-surface-2 text-fg-muted transition-colors hover:text-fg"
          >
            <ChevronLeft size={14} aria-hidden />
          </button>
          <button
            type="button"
            onClick={onNext}
            aria-label="Следующая неделя"
            className="flex h-[30px] w-[30px] items-center justify-center rounded border border-border bg-surface-2 text-fg-muted transition-colors hover:text-fg"
          >
            <ChevronRight size={14} aria-hidden />
          </button>
        </div>
      </div>

      {loading ? (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-7">
          {Array.from({ length: 7 }).map((_, index) => (
            <Skeleton key={index} className="h-[264px] rounded-lg" />
          ))}
        </div>
      ) : (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-7">
          {week.days.map((day) => (
            <DayColumn key={day.date} day={day} />
          ))}
        </div>
      )}
    </section>
  )
}

function DayColumn({ day }: { day: ScheduleDay }) {
  return (
    <div
      className={cn(
        'flex min-h-[264px] flex-col gap-2.5 rounded-lg border p-3',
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
            'text-body font-semibold',
            day.is_past && !day.is_today ? 'text-fg-dim' : 'text-fg',
          )}
        >
          {day.day}
        </span>
        {day.is_today && <span className="h-[5px] w-[5px] rounded-pill bg-accent-3" aria-hidden />}
      </div>

      {day.items.length ? (
        day.items.map((item) => (
          <EpisodeCard key={`${item.anime_id}-${item.episode_no}`} item={item} today={day.is_today} />
        ))
      ) : (
        <div className="flex flex-1 flex-col items-center justify-center gap-1.5">
          <Moon size={16} className="text-fg-dim" aria-hidden />
          <span className="font-mono text-mono-xs text-fg-dim">нет релизов</span>
        </div>
      )}
    </div>
  )
}

function EpisodeCard({ item, today }: { item: ScheduleItem; today: boolean }) {
  const soon = today && !item.is_aired

  return (
    <Link
      to={animePath(item.slug)}
      className={cn(
        'flex w-full flex-col gap-2 rounded border p-2.5 transition-colors',
        soon ? 'border-accent-3 bg-accent-3/8' : 'border-border bg-surface-2 hover:border-fg-dim',
        item.is_aired && 'opacity-60',
      )}
    >
      <span className="flex items-center justify-between gap-2">
        <span
          className={cn(
            'font-mono text-mono-sm tracking-[0.3px] tabular-nums',
            item.is_aired ? 'text-fg-dim' : 'text-accent-3',
          )}
        >
          {item.time_label}
        </span>
        <span className="font-mono text-mono-xs text-fg-dim">{item.episode_label}</span>
      </span>
      <span className="line-clamp-2 text-mono font-semibold leading-4 text-fg">{item.title}</span>
      <span
        className={cn('font-mono text-mono-xs leading-[14px]', soon ? 'text-accent-3' : 'text-fg-dim')}
      >
        {item.note}
      </span>
    </Link>
  )
}
