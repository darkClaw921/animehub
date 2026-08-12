import { useEffect } from 'react'
import X from 'lucide-react/dist/esm/icons/x'

import { cn } from '@/shared/lib/cn'

/**
 * Тост с отменой действия: живёт внизу экрана, сам закрывается по таймеру.
 * Общий примитив — им пользуются массовые действия («Отметить всё просмотренным» и подобные).
 */
export interface UndoToastProps {
  message: string
  actionLabel?: string
  onAction?: () => void
  onClose: () => void
  busy?: boolean
  tone?: 'default' | 'danger'
  timeoutMs?: number
}

export function UndoToast({
  message,
  actionLabel,
  onAction,
  onClose,
  busy,
  tone = 'default',
  timeoutMs = 8000,
}: UndoToastProps) {
  useEffect(() => {
    if (!timeoutMs) return
    const id = window.setTimeout(onClose, timeoutMs)
    return () => window.clearTimeout(id)
  }, [onClose, timeoutMs, message])

  return (
    <div
      role="status"
      aria-live="polite"
      className="pointer-events-none fixed inset-x-0 bottom-6 z-50 flex justify-center px-4"
    >
      <div
        className={cn(
          'pointer-events-auto flex max-w-[560px] items-center gap-4 rounded-lg border bg-surface px-4 py-3 shadow-panel',
          tone === 'danger' ? 'border-danger' : 'border-border',
        )}
      >
        <span className="text-ui-sm text-fg">{message}</span>
        {actionLabel && onAction && (
          <button
            type="button"
            onClick={onAction}
            disabled={busy}
            className="whitespace-nowrap font-mono text-mono-sm uppercase tracking-[0.4px] text-accent-3 transition-opacity hover:opacity-80 disabled:opacity-45"
          >
            {actionLabel}
          </button>
        )}
        <button
          type="button"
          onClick={onClose}
          aria-label="Закрыть уведомление"
          className="rounded p-1 text-fg-dim transition-colors hover:text-fg"
        >
          <X size={14} aria-hidden />
        </button>
      </div>
    </div>
  )
}
