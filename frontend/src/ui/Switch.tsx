import type { ReactNode } from 'react'

import { cn } from '@/shared/lib/cn'

/** Переключатель 32×18 из макета: «Только полные коллекции». */
export interface SwitchProps {
  checked: boolean
  onChange: (checked: boolean) => void
  label: ReactNode
  disabled?: boolean
  className?: string
}

export function Switch({ checked, onChange, label, disabled, className }: SwitchProps) {
  return (
    <label
      className={cn(
        'flex w-full cursor-pointer items-center justify-between gap-2.5',
        disabled && 'cursor-not-allowed opacity-50',
        className,
      )}
    >
      <span className={cn('text-ui-sm', checked ? 'text-fg' : 'text-fg-muted')}>{label}</span>
      <input
        type="checkbox"
        role="switch"
        checked={checked}
        disabled={disabled}
        onChange={(event) => onChange(event.target.checked)}
        className="peer sr-only"
      />
      <span
        aria-hidden
        className={cn(
          'flex h-[18px] w-8 shrink-0 items-center rounded-pill p-0.5 transition-colors',
          'peer-focus-visible:ring-2 peer-focus-visible:ring-accent peer-focus-visible:ring-offset-2 peer-focus-visible:ring-offset-bg',
          checked ? 'justify-end bg-accent' : 'justify-start bg-surface-2 ring-1 ring-inset ring-border',
        )}
      >
        <span className={cn('block h-[14px] w-[14px] rounded-full', checked ? 'bg-fg' : 'bg-fg-dim')} />
      </span>
    </label>
  )
}
