import { formatEta, plural } from '@/features/import/messages'
import type { ImportJob, JobStatus } from '@/features/import/types'
import { cn } from '@/shared/lib/cn'
import { Button } from '@/ui/Button'

interface BadgeStyle {
  label: string
  className: string
  dot: string
  pulse: boolean
}

const BADGES: Record<JobStatus, BadgeStyle> = {
  draft: { label: 'Черновик', className: 'border-border text-fg-dim', dot: 'bg-fg-dim', pulse: false },
  validating: {
    label: 'Проверяем ссылку',
    className: 'border-accent-3/25 bg-accent-3/[0.08] text-accent-3',
    dot: 'bg-accent-3',
    pulse: true,
  },
  matching: {
    label: 'Распознаём тайтл',
    className: 'border-accent-3/25 bg-accent-3/[0.08] text-accent-3',
    dot: 'bg-accent-3',
    pulse: true,
  },
  parsing: {
    label: 'Идёт разбор',
    className: 'border-accent-3/25 bg-accent-3/[0.08] text-accent-3',
    dot: 'bg-accent-3',
    pulse: true,
  },
  awaiting_confirm: {
    label: 'Готово к подтверждению',
    className: 'border-success/25 bg-success/[0.08] text-success',
    dot: 'bg-success',
    pulse: false,
  },
  applying: {
    label: 'Сохраняем',
    className: 'border-accent/40 bg-accent/15 text-fg',
    dot: 'bg-accent-2',
    pulse: true,
  },
  completed: {
    label: 'Импорт завершён',
    className: 'border-success/25 bg-success/[0.08] text-success',
    dot: 'bg-success',
    pulse: false,
  },
  failed: {
    label: 'Ошибка',
    className: 'border-danger/40 bg-danger/[0.08] text-danger',
    dot: 'bg-danger',
    pulse: false,
  },
  cancelled: {
    label: 'Отменён',
    className: 'border-border text-fg-dim',
    dot: 'bg-fg-dim',
    pulse: false,
  },
}

interface StatTile {
  value: number
  label: string
  tone: string
}

interface ParseProgressCardProps {
  job: ImportJob
  onStop: () => void
  stopping?: boolean
  live: boolean
}

export function ParseProgressCard({ job, onStop, stopping, live }: ParseProgressCardProps) {
  const badge = BADGES[job.status] ?? BADGES.draft
  const total = job.episodes_expected || job.episodes_processed
  const percent = Math.min(100, Math.max(0, job.progress_pct))
  const eta = live ? formatEta(job.eta_sec) : ''

  const tiles: StatTile[] = [
    { value: job.found_count, label: 'найдено', tone: 'text-success' },
    { value: job.duplicate_count, label: 'дубликаты', tone: 'text-warning' },
    { value: job.error_count, label: 'ошибки', tone: 'text-danger' },
  ]
  if (job.needs_review_count > 0) {
    tiles.push({ value: job.needs_review_count, label: 'на проверке', tone: 'text-accent-2' })
  }

  return (
    <section className="panel flex w-full flex-col gap-4 p-5">
      <header className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-[16px] font-semibold text-fg">Разбор эпизодов</h2>
        <span
          className={cn(
            'flex items-center gap-1.5 rounded-pill border px-2.5 py-1',
            badge.className,
          )}
        >
          <span
            className={cn(
              'h-1.5 w-1.5 rounded-pill shadow-glow-dot',
              badge.dot,
              badge.pulse && 'animate-pulse-dot',
            )}
            aria-hidden
          />
          <span className="font-mono text-mono-sm uppercase tracking-[0.6px]">{badge.label}</span>
        </span>
      </header>

      <div className="flex items-end gap-2.5">
        <span className="text-[38px] font-semibold leading-none tracking-[-1.4px] text-fg">
          {job.episodes_processed}
        </span>
        <span className="pb-1 font-mono text-ui-sm text-fg-muted">
          / {total || '—'} {plural(total, ['эпизод', 'эпизода', 'эпизодов'])}
        </span>
      </div>

      <div
        className="h-1.5 w-full overflow-hidden rounded-pill bg-surface-2"
        role="progressbar"
        aria-valuenow={percent}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-label="Прогресс разбора"
      >
        <div
          className="h-full rounded-pill bg-grad-progress transition-[width] duration-500"
          style={{ width: `${percent}%` }}
        />
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="font-mono text-mono-sm text-fg-dim">
          {percent}%
          {job.pages_total > 1 && ` · страница ${Math.max(1, job.pages_done)} из ${job.pages_total}`}
        </span>
        {eta && <span className="font-mono text-mono-sm text-fg-dim">{eta}</span>}
      </div>

      <div className="flex flex-wrap gap-2 pt-3.5">
        {tiles.map((tile) => (
          <div
            key={tile.label}
            className="flex min-w-[86px] flex-1 flex-col gap-1 rounded border border-border bg-surface-2 px-3 py-2.5"
          >
            <span className={cn('text-h6 font-semibold', tile.tone)}>{tile.value}</span>
            <span className="font-mono text-mono-sm text-fg-dim">{tile.label}</span>
          </div>
        ))}
      </div>

      {live ? (
        <>
          <Button variant="ghost" fullWidth loading={stopping} onClick={onStop}>
            Остановить разбор
          </Button>
          <p className="font-mono text-mono-sm text-fg-dim">
            Разбор идёт на сервере — вкладку можно закрыть и вернуться по этой же ссылке.
          </p>
        </>
      ) : (
        job.status === 'awaiting_confirm' && (
          <p className="font-mono text-mono-sm text-fg-dim">
            Разбор завершён — проверьте список серий и подтвердите импорт.
          </p>
        )
      )}
    </section>
  )
}
