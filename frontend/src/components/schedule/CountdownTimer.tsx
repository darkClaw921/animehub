import type { CountdownParts } from '@/features/schedule/types'
import { cn } from '@/shared/lib/cn'
import { pad2 } from '@/shared/lib/ruFormat'

interface CountdownTimerProps {
  parts: CountdownParts
  /** lg — панель на всю ширину (30px), md — узкая колонка (26px). */
  size?: 'md' | 'lg'
  className?: string
}

/** Четыре ячейки обратного отсчёта: ДНЕЙ / ЧАСОВ / МИНУТ / СЕКУНД. */
export function CountdownTimer({ parts, size = 'lg', className }: CountdownTimerProps) {
  const cells = [
    { value: parts.days, label: 'дней' },
    { value: parts.hours, label: 'часов' },
    { value: parts.minutes, label: 'минут' },
    { value: parts.seconds, label: 'секунд' },
  ]

  return (
    <div
      className={cn('flex w-full gap-2.5', className)}
      role="timer"
      aria-live="off"
      aria-label={`До выхода: ${parts.days} д ${parts.hours} ч ${parts.minutes} мин`}
    >
      {cells.map((cell) => (
        <div
          key={cell.label}
          className={cn(
            'flex flex-1 flex-col items-center gap-[5px] rounded border border-border bg-surface-2',
            size === 'lg' ? 'px-2.5 py-3.5' : 'px-2 py-3',
          )}
        >
          <span
            className={cn(
              'font-mono font-semibold tabular-nums text-fg',
              size === 'lg' ? 'text-timer' : 'text-stat',
            )}
          >
            {pad2(cell.value)}
          </span>
          <span className="font-mono text-mono-2xs uppercase tracking-[1px] text-fg-dim">
            {cell.label}
          </span>
        </div>
      ))}
    </div>
  )
}
