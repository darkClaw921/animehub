import { forwardRef, useId, useState } from 'react'
import type { InputHTMLAttributes, ReactNode } from 'react'
import { Eye, EyeOff } from 'lucide-react'

import { cn } from '@/shared/lib/cn'

export interface TextFieldProps extends Omit<InputHTMLAttributes<HTMLInputElement>, 'size'> {
  label?: string
  hint?: ReactNode
  error?: string | null
  leftIcon?: ReactNode
  rightSlot?: ReactNode
}

const FIELD =
  'w-full rounded border bg-surface px-3 py-2.5 text-ui text-fg placeholder:text-fg-dim ' +
  'transition-colors focus:border-accent focus:outline-none'

export const TextField = forwardRef<HTMLInputElement, TextFieldProps>(function TextField(
  { label, hint, error, leftIcon, rightSlot, className, id, ...rest },
  ref,
) {
  const generatedId = useId()
  const fieldId = id ?? generatedId
  const describedBy = error || hint ? `${fieldId}-help` : undefined

  return (
    <div className="flex flex-col gap-2">
      {label && (
        <label htmlFor={fieldId} className="font-mono text-mono-sm uppercase text-fg-dim">
          {label}
        </label>
      )}
      <div className="relative flex items-center">
        {leftIcon && (
          <span className="pointer-events-none absolute left-3 text-fg-dim" aria-hidden>
            {leftIcon}
          </span>
        )}
        <input
          ref={ref}
          id={fieldId}
          aria-invalid={error ? true : undefined}
          aria-describedby={describedBy}
          className={cn(
            FIELD,
            error ? 'border-danger' : 'border-border',
            leftIcon && 'pl-9',
            rightSlot && 'pr-11',
            className,
          )}
          {...rest}
        />
        {rightSlot && <span className="absolute right-2 flex items-center">{rightSlot}</span>}
      </div>
      {(error || hint) && (
        <p
          id={describedBy}
          className={cn('text-ui-sm', error ? 'text-danger' : 'text-fg-dim')}
          role={error ? 'alert' : undefined}
        >
          {error || hint}
        </p>
      )}
    </div>
  )
})

export const PasswordField = forwardRef<HTMLInputElement, TextFieldProps>(function PasswordField(
  props,
  ref,
) {
  const [visible, setVisible] = useState(false)
  return (
    <TextField
      ref={ref}
      type={visible ? 'text' : 'password'}
      rightSlot={
        <button
          type="button"
          onClick={() => setVisible((v) => !v)}
          className="rounded p-1.5 text-fg-dim transition-colors hover:text-fg"
          aria-label={visible ? 'Скрыть пароль' : 'Показать пароль'}
        >
          {visible ? <EyeOff size={16} /> : <Eye size={16} />}
        </button>
      }
      {...props}
    />
  )
})
