import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import type { ReactNode, RefObject } from 'react'
import { createPortal } from 'react-dom'

import { cn } from '@/shared/lib/cn'

/**
 * Выпадающее меню строки таблицы.
 *
 * Таблица прокручивается по горизонтали, а прокручиваемый контейнер обрезает всё,
 * что выходит за его границы, — поэтому меню рендерится в body и позиционируется
 * фиксированно относительно кнопки.
 */
interface PortalMenuProps {
  anchorRef: RefObject<HTMLElement>
  open: boolean
  onClose: () => void
  width: number
  children: ReactNode
  className?: string
  label?: string
}

export function PortalMenu({
  anchorRef,
  open,
  onClose,
  width,
  children,
  className,
  label,
}: PortalMenuProps) {
  const menuRef = useRef<HTMLDivElement>(null)
  const [position, setPosition] = useState<{ top: number; left: number } | null>(null)

  const place = useCallback(() => {
    const anchor = anchorRef.current
    if (!anchor) return
    const rect = anchor.getBoundingClientRect()
    const left = Math.max(8, Math.min(rect.right - width, window.innerWidth - width - 8))
    setPosition({ top: rect.bottom + 6, left })
  }, [anchorRef, width])

  useLayoutEffect(() => {
    if (open) place()
  }, [open, place])

  useEffect(() => {
    if (!open) return

    function onPointerDown(event: MouseEvent | TouchEvent) {
      const target = event.target as Node
      if (menuRef.current?.contains(target)) return
      if (anchorRef.current?.contains(target)) return
      onClose()
    }
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === 'Escape') onClose()
    }

    document.addEventListener('mousedown', onPointerDown)
    document.addEventListener('touchstart', onPointerDown)
    document.addEventListener('keydown', onKeyDown)
    // меню приклеено к странице, а не к кнопке — при прокрутке его нужно пересчитать
    window.addEventListener('scroll', place, true)
    window.addEventListener('resize', place)
    return () => {
      document.removeEventListener('mousedown', onPointerDown)
      document.removeEventListener('touchstart', onPointerDown)
      document.removeEventListener('keydown', onKeyDown)
      window.removeEventListener('scroll', place, true)
      window.removeEventListener('resize', place)
    }
  }, [open, onClose, place, anchorRef])

  if (!open || !position) return null

  return createPortal(
    <div
      ref={menuRef}
      role="menu"
      aria-label={label}
      style={{ top: position.top, left: position.left, width }}
      className={cn(
        'fixed z-50 rounded-lg border border-border bg-surface p-1.5 text-left shadow-panel',
        className,
      )}
    >
      {children}
    </div>,
    document.body,
  )
}
