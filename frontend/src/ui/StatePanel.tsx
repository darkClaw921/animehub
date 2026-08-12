import type { ReactNode } from 'react'
import TriangleAlert from 'lucide-react/dist/esm/icons/triangle-alert'

import { ApiError } from '@/shared/api/client'
import { cn } from '@/shared/lib/cn'
import { Button } from '@/ui/Button'

/** Пустое состояние и состояние ошибки одним блоком — их ждёт каждый экран. */
export interface StatePanelProps {
  icon?: ReactNode
  title: string
  description?: ReactNode
  action?: ReactNode
  tone?: 'neutral' | 'danger'
  className?: string
}

export function StatePanel({
  icon,
  title,
  description,
  action,
  tone = 'neutral',
  className,
}: StatePanelProps) {
  return (
    <div
      className={cn(
        'flex flex-col items-center gap-3 rounded-lg border px-6 py-12 text-center',
        tone === 'danger' ? 'border-danger/40 bg-danger-surface' : 'border-border bg-surface',
        className,
      )}
    >
      {icon && (
        <span
          className={cn(
            'flex h-11 w-11 items-center justify-center rounded-pill border',
            tone === 'danger'
              ? 'border-danger/40 text-danger'
              : 'border-border bg-surface-2 text-fg-dim',
          )}
        >
          {icon}
        </span>
      )}
      <p className="text-h6 font-semibold text-fg">{title}</p>
      {description && (
        <p className="max-w-[440px] text-body-sm text-fg-muted">{description}</p>
      )}
      {action && <div className="mt-1 flex flex-wrap justify-center gap-3">{action}</div>}
    </div>
  )
}

/** Ошибка запроса: текст из ApiError, если он есть, и кнопка «Повторить». */
export function ErrorPanel({
  error,
  onRetry,
  title = 'Не удалось загрузить данные',
  retryLabel = 'Повторить',
  className,
}: {
  error: unknown
  onRetry?: () => void
  title?: string
  retryLabel?: string
  className?: string
}) {
  const message =
    error instanceof ApiError
      ? error.message
      : error instanceof Error
        ? error.message
        : 'Проверьте соединение и попробуйте ещё раз'

  return (
    <StatePanel
      tone="danger"
      icon={<TriangleAlert size={20} aria-hidden />}
      title={title}
      description={message}
      action={
        onRetry ? (
          <Button variant="ghost" onClick={onRetry}>
            {retryLabel}
          </Button>
        ) : undefined
      }
      className={className}
    />
  )
}
