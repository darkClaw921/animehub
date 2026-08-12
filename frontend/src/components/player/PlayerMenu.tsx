import { useEffect, useId, useRef, useState } from 'react'
import Check from 'lucide-react/dist/esm/icons/check'

import { cn } from '@/shared/lib/cn'

/**
 * Меню панели управления плеером — качество, скорость.
 *
 * Живёт внутри контейнера плеера, а не в портале: в полноэкранном режиме браузер
 * показывает только сам контейнер, и меню, отрисованное в body, было бы не видно.
 */
export interface PlayerMenuOption {
  value: string
  label: string
  /** Правая приписка: например, реальная высота, выбранная автоматикой. */
  note?: string
}

export interface PlayerMenuProps {
  /** Что написано на кнопке. */
  trigger: string
  /** Заголовок списка и подпись кнопки для скринридера. */
  title: string
  options: PlayerMenuOption[]
  value: string
  onSelect: (value: string) => void
  className?: string
}

export function PlayerMenu({
  trigger,
  title,
  options,
  value,
  onSelect,
  className,
}: PlayerMenuProps) {
  const [open, setOpen] = useState(false)
  const boxRef = useRef<HTMLDivElement>(null)
  const menuId = useId()

  useEffect(() => {
    if (!open) return

    function onPointerDown(event: PointerEvent) {
      if (!boxRef.current?.contains(event.target as Node)) setOpen(false)
    }
    function onKey(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        event.stopPropagation()
        setOpen(false)
      }
    }

    document.addEventListener('pointerdown', onPointerDown)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('pointerdown', onPointerDown)
      document.removeEventListener('keydown', onKey)
    }
  }, [open])

  return (
    <div ref={boxRef} className={cn('relative', className)}>
      <button
        type="button"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={open ? menuId : undefined}
        aria-label={title}
        onClick={() => setOpen((prev) => !prev)}
        className={cn(
          'rounded border px-2 py-1 font-mono text-mono-sm tabular-nums transition-colors',
          open ? 'border-accent-3 text-accent-3' : 'border-fg/20 text-fg hover:border-fg/50',
        )}
      >
        {trigger}
      </button>

      {open && (
        <div
          id={menuId}
          role="menu"
          aria-label={title}
          className="absolute bottom-full right-0 z-20 mb-2 min-w-[148px] overflow-hidden rounded-lg border border-fg/15 bg-scrim/95 py-1 shadow-poster backdrop-blur-sm"
        >
          <div className="px-3 py-1.5 font-mono text-mono-xs uppercase tracking-[1px] text-fg/45">
            {title}
          </div>
          {options.map((option) => {
            const active = option.value === value
            return (
              <button
                key={option.value}
                type="button"
                role="menuitemradio"
                aria-checked={active}
                onClick={() => {
                  onSelect(option.value)
                  setOpen(false)
                }}
                className={cn(
                  'flex w-full items-center gap-2 px-3 py-1.5 text-left text-ui-sm transition-colors hover:bg-veil/10',
                  active ? 'text-accent-3' : 'text-fg/85',
                )}
              >
                <Check size={13} className={active ? 'opacity-100' : 'opacity-0'} aria-hidden />
                <span className="flex-1">{option.label}</span>
                {option.note && (
                  <span className="font-mono text-mono-xs text-fg/45">{option.note}</span>
                )}
              </button>
            )
          })}
        </div>
      )}
    </div>
  )
}
