import type { ReactNode } from 'react'
import Check from 'lucide-react/dist/esm/icons/check'

import { cn } from '@/shared/lib/cn'

/**
 * Сам квадрат флажка без подписи — для ячеек таблиц, где подпись только для
 * скринридера. Общий с Checkbox, чтобы вид галочки не разъезжался по экранам.
 */
export function CheckboxBox({
  checked,
  onChange,
  label,
  disabled,
  className,
}: {
  checked: boolean
  onChange: (checked: boolean) => void
  label: string
  disabled?: boolean
  className?: string
}) {
  return (
    <span className={cn('relative flex h-[14px] w-[14px] items-center justify-center', className)}>
      <input
        type="checkbox"
        checked={checked}
        disabled={disabled}
        aria-label={label}
        onChange={(event) => onChange(event.target.checked)}
        className={cn(
          'peer h-[14px] w-[14px] shrink-0 cursor-pointer appearance-none rounded-[3px] border transition-colors',
          'focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-bg',
          checked ? 'border-accent bg-accent' : 'border-border hover:border-fg-dim',
          'disabled:cursor-not-allowed disabled:opacity-40',
        )}
      />
      {checked && (
        <Check
          size={10}
          strokeWidth={3}
          className="pointer-events-none absolute text-fg-on-accent"
          aria-hidden
        />
      )}
    </span>
  )
}

/** Флажок панели фильтров: подпись слева, счётчик справа (квадрат 14×14 из макета). */
export interface CheckboxProps {
  checked: boolean
  onChange: (checked: boolean) => void
  label: ReactNode
  hint?: ReactNode
  disabled?: boolean
  className?: string
}

export function Checkbox({ checked, onChange, label, hint, disabled, className }: CheckboxProps) {
  return (
    <label
      className={cn(
        'flex w-full cursor-pointer items-center justify-between gap-2 py-0.5',
        disabled && 'cursor-not-allowed opacity-50',
        className,
      )}
    >
      <span className="flex min-w-0 items-center gap-[9px]">
        <input
          type="checkbox"
          checked={checked}
          disabled={disabled}
          onChange={(event) => onChange(event.target.checked)}
          className="peer sr-only"
        />
        <span
          aria-hidden
          className={cn(
            'flex h-[14px] w-[14px] shrink-0 items-center justify-center rounded-[3px] border transition-colors',
            'peer-focus-visible:ring-2 peer-focus-visible:ring-accent peer-focus-visible:ring-offset-2 peer-focus-visible:ring-offset-bg',
            checked ? 'border-accent bg-accent text-fg-on-accent' : 'border-border',
          )}
        >
          {checked && <Check size={10} strokeWidth={3} />}
        </span>
        <span className={cn('truncate text-ui-sm', checked ? 'text-fg' : 'text-fg-muted')}>
          {label}
        </span>
      </span>
      {hint !== undefined && (
        <span className="shrink-0 font-mono text-mono-sm text-fg-dim">{hint}</span>
      )}
    </label>
  )
}
