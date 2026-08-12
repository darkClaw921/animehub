import ChevronLeft from 'lucide-react/dist/esm/icons/chevron-left'
import ChevronRight from 'lucide-react/dist/esm/icons/chevron-right'

import { ScheduleDay } from '@/components/schedule/ScheduleDay'
import type { ScheduleWeekResponse } from '@/features/schedule/types'
import { cn } from '@/shared/lib/cn'
import { ErrorPanel } from '@/ui/StatePanel'

interface ScheduleWeekProps {
  week?: ScheduleWeekResponse
  isLoading: boolean
  isFetching: boolean
  error: unknown
  scopeNote: string
  onPrev: () => void
  onNext: () => void
  onToday: () => void
  onRetry: () => void
}

const NAV_BUTTON =
  'flex h-[30px] w-[30px] items-center justify-center rounded border border-border bg-surface-2 text-fg-muted transition-colors hover:border-fg-dim hover:text-fg'

/** Неделя ПН—ВС: шапка с диапазоном, семь колонок и легенда под ними. */
export function ScheduleWeek({
  week,
  isLoading,
  isFetching,
  error,
  scopeNote,
  onPrev,
  onNext,
  onToday,
  onRetry,
}: ScheduleWeekProps) {
  return (
    <section className="flex w-full flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-3">
          <h2 className="text-lead font-semibold text-fg">
            {week?.range_label ?? 'Неделя выхода серий'}
          </h2>
          <span className="font-mono text-mono-sm text-fg-dim">
            {week ? `время ${week.tz_label} · ${scopeNote}` : scopeNote}
          </span>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={onToday}
            className="rounded border border-border bg-surface-2 px-3 py-[7px] font-mono text-mono-sm text-fg-muted transition-colors hover:border-fg-dim hover:text-fg"
          >
            Сегодня
          </button>
          <button type="button" aria-label="Предыдущая неделя" onClick={onPrev} className={NAV_BUTTON}>
            <ChevronLeft size={15} aria-hidden />
          </button>
          <button type="button" aria-label="Следующая неделя" onClick={onNext} className={NAV_BUTTON}>
            <ChevronRight size={15} aria-hidden />
          </button>
        </div>
      </div>

      {error ? (
        <ErrorPanel error={error} onRetry={onRetry} title="Неделя не загрузилась" />
      ) : isLoading ? (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4 xl:grid-cols-7">
          {Array.from({ length: 7 }).map((_, index) => (
            <div key={index} className="h-[264px] rounded-lg skeleton-shimmer" />
          ))}
        </div>
      ) : (
        <div
          aria-busy={isFetching}
          className={cn(
            'grid grid-cols-1 gap-3 transition-opacity sm:grid-cols-2 lg:grid-cols-4 xl:grid-cols-7',
            isFetching && 'opacity-60',
          )}
        >
          {(week?.days ?? []).map((day) => (
            <ScheduleDay key={day.date} day={day} />
          ))}
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-x-5 gap-y-2">
        <span className="flex items-center gap-[7px] font-mono text-mono-xs text-fg-dim">
          <span aria-hidden className="h-1.5 w-1.5 rounded-full bg-accent-3" />
          сегодня — таймер идёт
        </span>
        <span className="flex items-center gap-[7px] font-mono text-mono-xs text-fg-dim">
          <span aria-hidden className="h-1.5 w-1.5 rounded-full bg-fg-dim" />
          серия уже вышла и доступна
        </span>
        <span className="font-mono text-mono-xs text-fg-faint">
          Расписание собирается из всех подключённых источников — серия появляется, как только её
          выложил хотя бы один.
        </span>
      </div>
    </section>
  )
}
