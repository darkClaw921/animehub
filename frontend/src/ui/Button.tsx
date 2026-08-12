import { forwardRef } from 'react'
import type { ButtonHTMLAttributes, ReactNode } from 'react'
import { Link } from 'react-router-dom'

import { cn } from '@/shared/lib/cn'

/** Варианты повторяют компоненты дизайна Button/Primary и Button/Ghost. */
export type ButtonVariant = 'primary' | 'ghost' | 'subtle' | 'danger'
export type ButtonSize = 'sm' | 'md'

const VARIANTS: Record<ButtonVariant, string> = {
  primary: 'bg-accent text-fg-on-accent hover:bg-accent/90 active:bg-accent/80',
  ghost: 'border border-border text-fg hover:border-fg-dim hover:bg-surface-2',
  subtle: 'bg-surface-2 text-fg hover:bg-surface-2/70',
  danger: 'bg-danger text-fg-on-accent hover:bg-danger/90',
}

const SIZES: Record<ButtonSize, string> = {
  sm: 'px-3 py-2 text-ui-sm gap-1.5',
  md: 'px-5 py-3 text-ui gap-2',
}

const BASE =
  'inline-flex shrink-0 items-center justify-center whitespace-nowrap rounded font-medium ' +
  'transition-colors disabled:cursor-not-allowed disabled:opacity-45'

interface CommonProps {
  variant?: ButtonVariant
  size?: ButtonSize
  fullWidth?: boolean
  leftIcon?: ReactNode
  rightIcon?: ReactNode
  loading?: boolean
}

export interface ButtonProps
  extends CommonProps,
    Omit<ButtonHTMLAttributes<HTMLButtonElement>, 'children'> {
  children?: ReactNode
}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  {
    variant = 'primary',
    size = 'md',
    fullWidth,
    leftIcon,
    rightIcon,
    loading,
    className,
    children,
    disabled,
    ...rest
  },
  ref,
) {
  return (
    <button
      ref={ref}
      className={cn(BASE, VARIANTS[variant], SIZES[size], fullWidth && 'w-full', className)}
      disabled={disabled || loading}
      {...rest}
    >
      {loading ? <Spinner /> : leftIcon}
      {children}
      {rightIcon}
    </button>
  )
})

export interface ButtonLinkProps extends CommonProps {
  to: string
  children?: ReactNode
  className?: string
  title?: string
}

export function ButtonLink({
  to,
  variant = 'primary',
  size = 'md',
  fullWidth,
  leftIcon,
  rightIcon,
  className,
  children,
  ...rest
}: ButtonLinkProps) {
  return (
    <Link
      to={to}
      className={cn(BASE, VARIANTS[variant], SIZES[size], fullWidth && 'w-full', className)}
      {...rest}
    >
      {leftIcon}
      {children}
      {rightIcon}
    </Link>
  )
}

export function Spinner({ className }: { className?: string }) {
  return (
    <span
      aria-hidden
      className={cn(
        'h-3.5 w-3.5 animate-spin rounded-pill border-2 border-current border-t-transparent',
        className,
      )}
    />
  )
}
