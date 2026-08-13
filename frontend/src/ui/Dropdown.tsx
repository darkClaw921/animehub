import { useEffect, useId, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import ChevronDown from 'lucide-react/dist/esm/icons/chevron-down'

import { cn } from '@/shared/lib/cn'

/**
 * Кнопка-фильтр с выпадающей панелью: «Жанр · Экшен, Фэнтези».
 * Цвет подписи в активном состоянии снят с макета — токена под него нет.
 */
const ACTIVE_LABEL = 'text-[#8A7ACC]'

export interface DropdownProps {
  label: string
  value: string
  active?: boolean
  disabled?: boolean
  /** Панель прижимается правым краем к кнопке — для крайних правых фильтров. */
  align?: 'left' | 'right'
  panelClassName?: string
  className?: string
  children: (close: () => void) => ReactNode
}

export function Dropdown({
  label,
  value,
  active = false,
  disabled = false,
  align = 'left',
  panelClassName,
  className,
  children,
}: DropdownProps) {
  const [open, setOpen] = useState(false)
  const rootRef = useRef<HTMLDivElement>(null)
  const triggerRef = useRef<HTMLButtonElement>(null)
  const wasOpen = useRef(false)
  const panelId = useId()

  /**
   * Закрылись — возвращаем фокус на кнопку. Пункты списка исчезают вместе с панелью,
   * фокус с них уходит в body, и для пульта это тупик: двигаться дальше не от чего.
   * Мышью этого не замечаешь, потому что курсор и так на своём месте.
   */
  useEffect(() => {
    if (open) {
      wasOpen.current = true
      return
    }
    if (!wasOpen.current) return
    wasOpen.current = false
    if (rootRef.current?.contains(document.activeElement) || document.activeElement === document.body) {
      triggerRef.current?.focus()
    }
  }, [open])

  useEffect(() => {
    if (!open) return
    function onPointerDown(event: MouseEvent) {
      if (!rootRef.current?.contains(event.target as Node)) setOpen(false)
    }
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === 'Escape') setOpen(false)
    }
    document.addEventListener('mousedown', onPointerDown)
    document.addEventListener('keydown', onKeyDown)
    return () => {
      document.removeEventListener('mousedown', onPointerDown)
      document.removeEventListener('keydown', onKeyDown)
    }
  }, [open])

  return (
    <div ref={rootRef} className={cn('relative', className)}>
      <button
        ref={triggerRef}
        type="button"
        disabled={disabled}
        aria-expanded={open}
        aria-controls={open ? panelId : undefined}
        onClick={() => setOpen((v) => !v)}
        className={cn(
          'flex w-full items-center gap-[7px] whitespace-nowrap rounded border px-[11px] py-2 transition-colors',
          'disabled:cursor-not-allowed disabled:opacity-50',
          active
            ? 'border-accent/60 bg-chip-violet'
            : 'border-border bg-surface-2 hover:border-fg-dim',
        )}
      >
        {label && (
          <span
            className={cn(
              'font-mono text-mono-sm tracking-[0.4px]',
              active ? ACTIVE_LABEL : 'text-fg-dim',
            )}
          >
            {label}
          </span>
        )}
        <span
          className={cn(
            'max-w-[180px] truncate text-ui-sm font-medium',
            active ? 'text-fg' : 'text-fg-muted',
          )}
        >
          {value}
        </span>
        <ChevronDown
          size={13}
          aria-hidden
          className={cn('shrink-0 text-fg-dim transition-transform', open && 'rotate-180')}
        />
      </button>

      {open && (
        <div
          id={panelId}
          className={cn(
            'absolute top-[calc(100%+6px)] z-30 min-w-[220px] rounded-lg border border-border',
            'bg-surface p-3 shadow-panel',
            align === 'right' ? 'right-0' : 'left-0',
            panelClassName,
          )}
        >
          {children(() => setOpen(false))}
        </div>
      )}
    </div>
  )
}

/** Строка выпадающего списка: одиночный выбор. */
export function DropdownOption({
  selected,
  onSelect,
  children,
  hint,
}: {
  selected: boolean
  onSelect: () => void
  children: ReactNode
  hint?: ReactNode
}) {
  return (
    <button
      type="button"
      onClick={onSelect}
      aria-pressed={selected}
      className={cn(
        'flex w-full items-center justify-between gap-3 rounded px-2 py-1.5 text-left text-ui-sm transition-colors',
        selected ? 'bg-chip-violet text-fg' : 'text-fg-muted hover:bg-surface-2 hover:text-fg',
      )}
    >
      <span className="truncate">{children}</span>
      {hint !== undefined && (
        <span className="shrink-0 font-mono text-mono-sm text-fg-dim">{hint}</span>
      )}
    </button>
  )
}
