import { cn } from '@/shared/lib/cn'

/** Декоративные неоновые полосы фона — они есть на всех экранах дизайна. */
const STREAKS = [
  { top: '8%', width: 900, height: 6, color: 'rgb(var(--ah-accent) / 0.55)', rotate: -14 },
  { top: '26%', width: 1000, height: 4, color: 'rgb(var(--ah-accent-2) / 0.4)', rotate: -9 },
  { top: '48%', width: 760, height: 8, color: 'rgb(var(--ah-accent-3) / 0.25)', rotate: -17 },
  { top: '68%', width: 1080, height: 5, color: 'rgb(var(--ah-accent) / 0.35)', rotate: -11 },
  { top: '86%', width: 820, height: 6, color: 'rgb(var(--ah-accent-2) / 0.3)', rotate: -15 },
]

export function NeonStreaks({ className }: { className?: string }) {
  return (
    <div
      aria-hidden
      // На телевизоре выключено: пять полос с blur(36px) — измеримая нагрузка на GPU
      // приставки, а украшение фона того не стоит.
      className={cn('pointer-events-none absolute inset-0 overflow-hidden tv:hidden', className)}
    >
      {STREAKS.map((streak, index) => (
        <span
          key={index}
          className="absolute left-1/2 block rounded-pill blur-[36px]"
          style={{
            top: streak.top,
            width: streak.width,
            height: streak.height,
            background: streak.color,
            transform: `translateX(-50%) rotate(${streak.rotate}deg)`,
          }}
        />
      ))}
    </div>
  )
}
