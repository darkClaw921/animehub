import { Link } from 'react-router-dom'
import Bell from 'lucide-react/dist/esm/icons/bell'
import Check from 'lucide-react/dist/esm/icons/check'

import { SourceChip } from '@/components/lists/SourceChips'
import type { ScheduleItem } from '@/features/home/types'
import { useServerCountdown } from '@/features/schedule/useServerCountdown'
import { animePath, two } from '@/features/lists/format'
import { Button } from '@/ui/Button'

/**
 * Узкая колонка обратного отсчёта из макета 07. Широкая панель того же смысла для
 * экрана расписания — components/schedule/CountdownPanel: там постер и кнопка
 * «Смотреть серию N», здесь градиент, ячейки таймера и «Напомнить о выходе».
 * Общий у них только счётчик — useServerCountdown.
 */
interface HomeCountdownPanelProps {
  item: ScheduleItem | null
  serverTime: string
  tzLabel: string
  onRemind: () => void
  reminding?: boolean
  reminderOn?: boolean
}

export function HomeCountdownPanel({
  item,
  serverTime,
  tzLabel,
  onRemind,
  reminding,
  reminderOn,
}: HomeCountdownPanelProps) {
  const parts = useServerCountdown(item?.airs_at ?? null, serverTime)

  if (!item) {
    return (
      <section className="flex w-full flex-col gap-3 rounded-lg border border-border bg-surface p-5">
        <span className="kicker">До ближайшей серии</span>
        <p className="text-ui-sm text-fg-muted">
          Ближайших релизов в ваших тайтлах нет. Добавьте выходящий тайтл — и здесь появится
          обратный отсчёт.
        </p>
        <Link
          to="/schedule"
          className="font-mono text-mono-sm text-accent-3 transition-opacity hover:opacity-80"
        >
          Открыть расписание
        </Link>
      </section>
    )
  }

  const cells = [
    ...(parts.days > 0 ? [{ value: parts.days, label: 'дней' }] : []),
    { value: parts.hours, label: 'часов' },
    { value: parts.minutes, label: 'минут' },
    { value: parts.seconds, label: 'секунд' },
  ]
  const aired = parts.total_sec <= 0

  return (
    <section className="flex w-full flex-col gap-4 rounded-lg border border-accent bg-grad-panel p-5">
      <div className="flex items-center gap-2">
        <span className="h-[7px] w-[7px] animate-pulse-dot rounded-pill bg-accent-3" aria-hidden />
        <span className="font-mono text-mono-xs uppercase tracking-[1px] text-accent-3">
          {aired ? 'Серия уже вышла' : 'До ближайшей серии'}
        </span>
      </div>

      <h2 className="text-h6 font-semibold leading-[25px] tracking-[-0.4px]">
        <Link to={animePath(item.slug)} className="transition-colors hover:text-accent-2">
          {item.title}
        </Link>
      </h2>

      <p className="font-mono text-mono-sm text-fg-muted">
        Серия {item.episode_no} · {item.when_label} {tzLabel}
      </p>

      <div className="flex w-full gap-2" role="timer" aria-live="off">
        {cells.map((cell) => (
          <div
            key={cell.label}
            className="flex flex-1 flex-col items-center gap-1 rounded border border-border bg-scrim/60 px-2 py-3"
          >
            <span className="font-mono text-stat font-semibold tabular-nums text-fg">
              {two(cell.value)}
            </span>
            <span className="font-mono text-mono-2xs uppercase tracking-[1px] text-fg-dim">
              {cell.label}
            </span>
          </div>
        ))}
      </div>

      {item.sites.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="font-mono text-mono-xs text-fg-dim">выйдет на</span>
          {item.sites.slice(0, 2).map((site) => (
            <SourceChip key={site.id} label={site.name} color={site.accent_color} />
          ))}
          {item.sites.length > 2 && (
            <span className="font-mono text-mono-xs text-fg-dim">+{item.sites.length - 2}</span>
          )}
        </div>
      )}

      <Button
        onClick={onRemind}
        loading={reminding}
        disabled={reminderOn}
        fullWidth
        leftIcon={reminderOn ? <Check size={15} /> : <Bell size={15} />}
      >
        {reminderOn ? 'Напоминание включено' : 'Напомнить о выходе'}
      </Button>
    </section>
  )
}
