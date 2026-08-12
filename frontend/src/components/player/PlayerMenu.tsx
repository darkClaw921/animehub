import { useCallback, useEffect, useId, useRef, useState } from 'react'
import Check from 'lucide-react/dist/esm/icons/check'

import { cn } from '@/shared/lib/cn'
import { useMenuKeys } from '@/ui/useMenuKeys'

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

/** Действие под списком: в отличие от выбора, ничего не «включает», а делает что-то сразу. */
export interface PlayerMenuAction {
  label: string
  onSelect: () => void
  disabled?: boolean
}

export interface PlayerMenuProps {
  /** Что написано на кнопке. */
  trigger: string
  /** Заголовок списка и подпись кнопки для скринридера. */
  title: string
  options: PlayerMenuOption[]
  value: string
  onSelect: (value: string) => void
  actions?: PlayerMenuAction[]
  className?: string
}

export function PlayerMenu({
  trigger,
  title,
  options,
  value,
  onSelect,
  actions,
  className,
}: PlayerMenuProps) {
  const [open, setOpen] = useState(false)
  const boxRef = useRef<HTMLDivElement>(null)
  const menuRef = useRef<HTMLDivElement>(null)
  const triggerRef = useRef<HTMLButtonElement>(null)
  const menuId = useId()
  const close = useCallback(() => setOpen(false), [])
  const onMenuKeyDown = useMenuKeys({ open, menuRef, triggerRef, onClose: close })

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
        ref={triggerRef}
        type="button"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={open ? menuId : undefined}
        aria-label={title}
        onClick={() => setOpen((prev) => !prev)}
        // ArrowUp/Down на кнопке открывают список — привычное поведение меню и
        // единственный способ войти в него с пульта, не нащупывая табами
        onKeyDown={(event) => {
          if (event.key === 'ArrowUp' || event.key === 'ArrowDown') {
            event.preventDefault()
            event.stopPropagation()
            setOpen(true)
          }
        }}
        className={cn(
          'rounded border px-2 py-1 font-mono text-mono-sm tabular-nums transition-colors tv:px-3 tv:py-2',
          open ? 'border-accent-3 text-accent-3' : 'border-fg/20 text-fg hover:border-fg/50',
        )}
      >
        {trigger}
      </button>

      {open && (
        <div
          ref={menuRef}
          id={menuId}
          role="menu"
          aria-label={title}
          onKeyDown={onMenuKeyDown}
          className={cn(
            'absolute bottom-full right-0 z-20 mb-2 overflow-hidden rounded-lg border border-fg/15 bg-scrim/95 py-1 shadow-poster backdrop-blur-sm',
            // подписи действий длиннее названий уровней качества и в узкое меню не влезают
            actions?.length ? 'min-w-[208px]' : 'min-w-[148px]',
          )}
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
                  'flex w-full items-center gap-2 px-3 py-1.5 text-left text-ui-sm transition-colors hover:bg-veil/10 focus-visible:bg-veil/15 tv:py-3',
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

          {actions && actions.length > 0 && (
            <div className="mt-1 border-t border-fg/12 pt-1">
              {actions.map((action) => (
                <button
                  key={action.label}
                  type="button"
                  role="menuitem"
                  disabled={action.disabled}
                  onClick={() => {
                    action.onSelect()
                    setOpen(false)
                  }}
                  className="flex w-full items-center whitespace-nowrap px-3 py-1.5 pl-[33px] text-left text-ui-sm text-fg/85 transition-colors hover:bg-veil/10 focus-visible:bg-veil/15 disabled:opacity-40 tv:py-3"
                >
                  {action.label}
                </button>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  )
}
