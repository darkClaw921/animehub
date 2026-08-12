import { useCallback, useState } from 'react'
import { useSearchParams } from 'react-router-dom'

import { PageShell } from '@/components/layout/PageShell'
import { CountdownPanel } from '@/components/schedule/CountdownPanel'
import { ScheduleWeek } from '@/components/schedule/ScheduleWeek'
import { TodayOnAir, UpcomingPanel } from '@/components/schedule/TodayOnAir'
import { useMe } from '@/features/auth/useAuth'
import {
  SCOPES,
  parseScope,
  shiftWeek,
  useScheduleNext,
  useScheduleToday,
  useScheduleUpcoming,
  useScheduleWeek,
} from '@/features/schedule/useSchedule'
import { cn } from '@/shared/lib/cn'

const SCOPE_NOTES: Record<string, string> = {
  all: 'все тайтлы каталога',
  my: 'только тайтлы из ваших списков',
  watching: 'только тайтлы со статусом «Смотрю»',
}

const UPCOMING_LIMIT = 5
const UPCOMING_LIMIT_MORE = 20

export default function SchedulePage() {
  const { data: user, isPending: userPending } = useMe()
  const authed = Boolean(user)
  const [params, setParams] = useSearchParams()
  const [upcomingLimit, setUpcomingLimit] = useState(UPCOMING_LIMIT)

  const scope = parseScope(params.get('scope'), authed)
  const from = params.get('from') ?? ''

  const week = useScheduleWeek(from, scope)
  const today = useScheduleToday(scope)
  const upcoming = useScheduleUpcoming(scope, upcomingLimit)
  const next = useScheduleNext(scope)

  const patch = useCallback(
    (updates: Record<string, string | null>) => {
      const nextParams = new URLSearchParams(params)
      for (const [key, value] of Object.entries(updates)) {
        if (value) nextParams.set(key, value)
        else nextParams.delete(key)
      }
      setParams(nextParams, { replace: true })
    },
    [params, setParams],
  )

  // сдвиг недели считаем от того, что реально показано, а не от пустого параметра
  const anchor = week.data?.from ?? from

  return (
    <PageShell>
      <div className="page-shell flex flex-col gap-9 pb-16 pt-9">
        <header className="flex flex-wrap items-end justify-between gap-4">
          <div className="flex flex-col gap-3">
            <p className="font-mono text-mono-sm uppercase tracking-[1.2px] text-accent-3">
              Расписание выхода
            </p>
            <h1 className="text-title font-semibold text-fg">
              Знаете точно, когда выйдет следующая серия
            </h1>
          </div>

          <div
            className="flex flex-wrap items-center gap-1 rounded border border-border bg-surface p-[3px]"
            role="group"
            aria-label="Охват расписания"
          >
            {SCOPES.map((item) => {
              const disabled = item.authOnly && !authed && !userPending
              return (
                <button
                  key={item.code}
                  type="button"
                  disabled={disabled}
                  title={disabled ? 'Доступно после входа' : undefined}
                  aria-pressed={scope === item.code}
                  onClick={() => patch({ scope: item.code === 'all' ? null : item.code })}
                  className={cn(
                    'rounded px-2.5 py-[7px] font-mono text-mono-sm transition-colors',
                    scope === item.code
                      ? 'bg-surface-2 text-fg'
                      : 'text-fg-dim hover:text-fg-muted',
                    disabled && 'cursor-not-allowed opacity-40 hover:text-fg-dim',
                  )}
                >
                  {item.label}
                </button>
              )
            })}
          </div>
        </header>

        <div className="flex flex-col gap-6 xl:flex-row">
          <CountdownPanel
            className="xl:flex-1"
            data={next.data}
            isLoading={next.isPending}
            error={next.error}
            onRetry={() => next.refetch()}
            authed={authed}
          />

          <div className="flex w-full flex-col gap-5 xl:w-panel xl:shrink-0">
            <TodayOnAir
              items={today.data?.items ?? []}
              totalLabel={today.data?.total_label}
              isLoading={today.isPending}
              error={today.error}
              onRetry={() => today.refetch()}
            />
            <UpcomingPanel
              items={upcoming.data?.items ?? []}
              totalLabel={upcoming.data?.total_label}
              isLoading={upcoming.isPending}
              error={upcoming.error}
              onRetry={() => upcoming.refetch()}
              hasMore={upcomingLimit === UPCOMING_LIMIT && (upcoming.data?.total ?? 0) >= UPCOMING_LIMIT}
              onMore={() => setUpcomingLimit(UPCOMING_LIMIT_MORE)}
            />
          </div>
        </div>

        <ScheduleWeek
          week={week.data}
          isLoading={week.isPending}
          isFetching={week.isFetching && !week.isPending}
          error={week.error}
          scopeNote={SCOPE_NOTES[scope] ?? ''}
          onPrev={() => patch({ from: shiftWeek(anchor, -1) })}
          onNext={() => patch({ from: shiftWeek(anchor, 1) })}
          onToday={() => patch({ from: null })}
          onRetry={() => week.refetch()}
        />
      </div>
    </PageShell>
  )
}
