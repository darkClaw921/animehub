import Check from 'lucide-react/dist/esm/icons/check'
import TriangleAlert from 'lucide-react/dist/esm/icons/triangle-alert'

import { cn } from '@/shared/lib/cn'
import type { StepKey, StepState } from '@/features/import/types'

interface StepDef {
  key: StepKey
  title: string
  captions: Record<StepState, string>
}

const STEPS: StepDef[] = [
  {
    key: 'link',
    title: 'Ссылка',
    captions: { pending: 'Ожидание', active: 'Проверяем', done: 'Проверена', error: 'Не открылась' },
  },
  {
    key: 'recognize',
    title: 'Распознавание',
    captions: {
      pending: 'Ожидание',
      active: 'Ищем тайтл',
      done: 'Тайтл найден',
      error: 'Не распознан',
    },
  },
  {
    key: 'episodes',
    title: 'Эпизоды',
    captions: {
      pending: 'Ожидание',
      active: 'Разбор идёт',
      done: 'Разобрано',
      error: 'Разбор прерван',
    },
  },
  {
    key: 'confirm',
    title: 'Подтверждение',
    captions: { pending: 'Ожидание', active: 'Ожидание', done: 'Готово', error: 'Не сохранено' },
  },
]

const MARKER: Record<StepState, string> = {
  done: 'border-accent bg-accent/20 text-accent-3',
  active: 'border-accent-2 bg-accent text-fg shadow-[0_0_18px_2px_rgb(var(--ah-accent)/0.4)]',
  error: 'border-danger bg-danger/20 text-danger',
  pending: 'border-border bg-surface-2 text-fg-dim',
}

const TITLE: Record<StepState, string> = {
  done: 'text-fg',
  active: 'text-fg',
  error: 'text-fg',
  pending: 'text-fg-dim',
}

const CAPTION: Record<StepState, string> = {
  done: 'text-fg-dim',
  active: 'text-accent-3',
  error: 'text-danger',
  pending: 'text-fg-dim',
}

function stateOf(states: Partial<Record<StepKey, StepState>>, key: StepKey): StepState {
  const value = states[key]
  return value === 'done' || value === 'active' || value === 'error' ? value : 'pending'
}

interface StepperProps {
  states: Partial<Record<StepKey, StepState>>
  /** Подписи, которые перебивают штатные: на пустом экране шаг «Ссылка» ещё ничего не проверяет. */
  captions?: Partial<Record<StepKey, string>>
  className?: string
}

export function Stepper({ states, captions, className }: StepperProps) {
  return (
    <ol
      className={cn(
        'panel flex w-full flex-col gap-5 px-5 py-4 sm:grid sm:grid-cols-2 sm:gap-6',
        'lg:flex lg:flex-row lg:items-center lg:gap-0 lg:px-[26px] lg:py-[18px]',
        className,
      )}
    >
      {STEPS.map((step, index) => {
        const state = stateOf(states, step.key)
        const previous = index === 0 ? null : stateOf(states, STEPS[index - 1].key)

        return (
          <li
            key={step.key}
            className="contents"
            aria-current={state === 'active' ? 'step' : undefined}
          >
            {index > 0 && (
              <span
                aria-hidden
                className={cn(
                  'hidden h-px flex-1 lg:block',
                  previous === 'done' ? 'bg-accent/50' : 'bg-border',
                )}
              />
            )}
            <div className="flex shrink-0 items-center gap-3">
              <span
                className={cn(
                  'flex h-[30px] w-[30px] shrink-0 items-center justify-center rounded-pill border',
                  MARKER[state],
                )}
              >
                {state === 'done' ? (
                  <Check size={15} aria-hidden />
                ) : state === 'error' ? (
                  <TriangleAlert size={14} aria-hidden />
                ) : (
                  <span className="font-mono text-mono font-semibold">{index + 1}</span>
                )}
              </span>
              <span className="flex flex-col gap-[3px]">
                <span className={cn('text-ui font-semibold', TITLE[state])}>{step.title}</span>
                <span className={cn('font-mono text-mono-sm tracking-[0.3px]', CAPTION[state])}>
                  {captions?.[step.key] ?? step.captions[state]}
                </span>
              </span>
            </div>
          </li>
        )
      })}
    </ol>
  )
}
