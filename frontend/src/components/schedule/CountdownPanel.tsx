import BellRing from 'lucide-react/dist/esm/icons/bell-ring'
import Check from 'lucide-react/dist/esm/icons/check'
import Moon from 'lucide-react/dist/esm/icons/moon'
import Play from 'lucide-react/dist/esm/icons/play'
import { Link } from 'react-router-dom'

import { CountdownTimer } from '@/components/schedule/CountdownTimer'
import type { ScheduleNextResponse } from '@/features/schedule/types'
import { useNotifyNewEpisodes } from '@/features/schedule/useSchedule'
import { useServerCountdown } from '@/features/schedule/useServerCountdown'
import { cn } from '@/shared/lib/cn'
import { Button, ButtonLink } from '@/ui/Button'
import { PosterArt } from '@/ui/PosterArt'
import { ErrorPanel } from '@/ui/StatePanel'

interface CountdownPanelProps {
  data?: ScheduleNextResponse
  isLoading: boolean
  error: unknown
  onRetry: () => void
  authed: boolean
  className?: string
}

const SHELL = 'flex w-full overflow-hidden rounded-lg border border-border bg-surface'

/** Панель «до ближайшей серии»: постер, таймер, список сайтов и два действия. */
export function CountdownPanel({
  data,
  isLoading,
  error,
  onRetry,
  authed,
  className,
}: CountdownPanelProps) {
  const item = data?.item ?? null
  const parts = useServerCountdown(item?.airs_at, data?.server_time)
  const notify = useNotifyNewEpisodes()

  if (error) {
    return <ErrorPanel error={error} onRetry={onRetry} title="Расписание не загрузилось" className={className} />
  }

  if (isLoading) {
    return (
      <div className={cn(SHELL, className)}>
        <div className="hidden w-[232px] shrink-0 skeleton-shimmer md:block" />
        <div className="flex flex-1 flex-col gap-5 p-7">
          <div className="h-3 w-40 rounded skeleton-shimmer" />
          <div className="h-7 w-3/4 rounded skeleton-shimmer" />
          <div className="h-[86px] w-full rounded skeleton-shimmer" />
          <div className="h-9 w-56 rounded skeleton-shimmer" />
        </div>
      </div>
    )
  }

  if (!item) {
    return (
      <div className={cn(SHELL, 'flex-col items-center gap-3 px-6 py-14 text-center', className)}>
        <span className="flex h-11 w-11 items-center justify-center rounded-pill border border-border bg-surface-2 text-fg-dim">
          <Moon size={20} aria-hidden />
        </span>
        <p className="text-h6 font-semibold text-fg">Ближайших релизов нет</p>
        <p className="max-w-[420px] text-body-sm text-fg-muted">
          Расписание пополняется, когда тайтл попадает в каталог: импортируйте его по ссылке — и
          серии начнут появляться здесь.
        </p>
        <ButtonLink to="/import" variant="ghost" className="mt-1">
          Импорт по ссылке
        </ButtonLink>
      </div>
    )
  }

  const dayWord = item.when_label.split(',')[0]
  const shownSites = item.sites.slice(0, 3)
  const extraSites = Math.max(item.expected_sites_count, item.sites.length) - shownSites.length
  const previousEpisode = item.episode_no > 1 ? item.episode_no - 1 : null

  return (
    <section className={cn(SHELL, className)}>
      <PosterArt
        title={item.title}
        src={item.poster_url}
        className="hidden w-[232px] shrink-0 md:flex"
        letterClassName="text-display"
      />

      <div className="flex min-w-0 flex-1 flex-col gap-[22px] p-6 lg:p-7">
        <div className="flex flex-col gap-2.5">
          <p className="flex items-center gap-2 font-mono text-mono-xs uppercase tracking-[1px] text-accent-3">
            <span className="h-[7px] w-[7px] shrink-0 animate-pulse-dot rounded-full bg-accent-3" />
            Ближайший выход · {dayWord}
          </p>
          <Link
            to={`/anime/${item.slug || item.anime_id}`}
            className="text-stat font-semibold text-fg transition-colors hover:text-accent-3"
          >
            {item.title}
          </Link>
          <p className="font-mono text-mono text-fg-muted">
            Серия {item.episode_no} · Сезон {item.season_no} · {item.when_label}{' '}
            {data?.tz_label ?? ''}
          </p>
        </div>

        <CountdownTimer parts={parts} />

        {item.sites.length > 0 && (
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-mono text-mono-sm text-fg-dim">Появится на:</span>
            {shownSites.map((site) => (
              <span
                key={site.id}
                className="flex items-center gap-1.5 rounded-pill border border-border bg-surface-2 px-2.5 py-1"
              >
                <span
                  aria-hidden
                  className="h-1.5 w-1.5 shrink-0 rounded-full"
                  style={{ background: site.accent_color || 'rgb(var(--ah-accent-3))' }}
                />
                <span className="font-mono text-mono-sm tracking-[0.4px] text-fg-muted">
                  {site.name}
                </span>
              </span>
            ))}
            {extraSites > 0 && (
              <span className="font-mono text-mono-sm text-fg-dim">+{extraSites}</span>
            )}
          </div>
        )}

        <div className="flex flex-wrap items-center gap-2.5">
          {authed ? (
            <Button
              leftIcon={notify.isSuccess ? <Check size={15} /> : <BellRing size={15} />}
              variant={notify.isSuccess ? 'ghost' : 'primary'}
              loading={notify.isPending}
              disabled={notify.isSuccess}
              onClick={() => notify.mutate(item.anime_id)}
            >
              {notify.isSuccess ? 'Напомним о выходе' : 'Напомнить о выходе'}
            </Button>
          ) : (
            <ButtonLink to="/login" leftIcon={<BellRing size={15} />}>
              Напомнить о выходе
            </ButtonLink>
          )}

          {previousEpisode !== null && (
            <ButtonLink
              variant="ghost"
              to={`/watch/${item.anime_id}/s${item.season_no}/e${previousEpisode}`}
              leftIcon={<Play size={15} />}
            >
              Смотреть серию {previousEpisode}
            </ButtonLink>
          )}
        </div>

        {notify.isError && (
          <p className="text-ui-sm text-danger" role="alert">
            Не удалось включить напоминание — попробуйте ещё раз
          </p>
        )}
      </div>
    </section>
  )
}
