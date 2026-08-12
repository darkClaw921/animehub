import { cn } from '@/shared/lib/cn'

/** Ползунок с двумя ручками: полоса 4px и заливка между значениями, как в «Рейтинге». */
export interface RangeSliderProps {
  min: number
  max: number
  step?: number
  value: [number, number]
  onChange: (value: [number, number]) => void
  labelMin?: string
  labelMax?: string
  className?: string
}

/**
 * Индикатор фокуса живёт на самой ручке, а не на элементе. Сам input — прозрачная
 * полоса во всю ширину поверх нарисованного трека, и общее кольцо обводило именно её:
 * получалась рамка вокруг всего слайдера, вдобавок накрывавшая вторую ручку. Поэтому
 * кольцо элемента гасим (ring-0 + ring-offset-0) и рисуем его на ::*-thumb.
 * Взят :focus, а не :focus-visible: у слайдера фокус всегда осмыслен, зато правило
 * работает и на старых движках телевизоров, где :focus-visible неизвестен.
 */
// Значение кольца выписано литералом дважды: сканер Tailwind читает исходник как текст
// и через интерполяцию шаблонной строки класс не увидит.
const THUMB =
  'pointer-events-none absolute left-0 top-1/2 h-4 w-full -translate-y-1/2 appearance-none bg-transparent ' +
  'focus:outline-none focus:ring-0 focus:ring-offset-0 ' +
  '[&:focus::-webkit-slider-thumb]:[box-shadow:0_0_0_var(--ah-focus-w)_rgb(var(--ah-focus-color))] ' +
  '[&:focus::-moz-range-thumb]:[box-shadow:0_0_0_var(--ah-focus-w)_rgb(var(--ah-focus-color))] ' +
  '[&::-webkit-slider-thumb]:pointer-events-auto [&::-webkit-slider-thumb]:h-3.5 [&::-webkit-slider-thumb]:w-3.5 ' +
  '[&::-webkit-slider-thumb]:appearance-none [&::-webkit-slider-thumb]:cursor-pointer ' +
  '[&::-webkit-slider-thumb]:rounded-full [&::-webkit-slider-thumb]:border-2 [&::-webkit-slider-thumb]:border-bg ' +
  '[&::-webkit-slider-thumb]:bg-accent-3 ' +
  '[&::-moz-range-thumb]:pointer-events-auto [&::-moz-range-thumb]:h-3.5 [&::-moz-range-thumb]:w-3.5 ' +
  '[&::-moz-range-thumb]:cursor-pointer [&::-moz-range-thumb]:rounded-full [&::-moz-range-thumb]:border-2 ' +
  '[&::-moz-range-thumb]:border-bg [&::-moz-range-thumb]:bg-accent-3'

export function RangeSlider({
  min,
  max,
  step = 1,
  value,
  onChange,
  labelMin = 'Минимум',
  labelMax = 'Максимум',
  className,
}: RangeSliderProps) {
  const span = max - min || 1
  const [low, high] = value
  const leftPct = ((low - min) / span) * 100
  const rightPct = ((high - min) / span) * 100

  return (
    <div className={cn('relative h-4 w-full', className)}>
      <div className="absolute left-0 top-1/2 h-1 w-full -translate-y-1/2 rounded-pill bg-surface-2" />
      <div
        className="absolute top-1/2 h-1 -translate-y-1/2 rounded-pill bg-accent-3"
        style={{ left: `${leftPct}%`, width: `${Math.max(0, rightPct - leftPct)}%` }}
      />
      <input
        type="range"
        aria-label={labelMin}
        min={min}
        max={max}
        step={step}
        value={low}
        // ручки не должны перепрыгивать друг друга — зажимаем на входе
        onChange={(event) => onChange([Math.min(Number(event.target.value), high), high])}
        className={THUMB}
      />
      <input
        type="range"
        aria-label={labelMax}
        min={min}
        max={max}
        step={step}
        value={high}
        onChange={(event) => onChange([low, Math.max(Number(event.target.value), low)])}
        className={THUMB}
      />
    </div>
  )
}
