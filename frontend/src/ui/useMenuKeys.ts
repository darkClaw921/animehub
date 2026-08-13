import { useCallback, useEffect, useRef } from 'react'
import type { KeyboardEvent as ReactKeyboardEvent, RefObject } from 'react'

const ITEM_SELECTOR = '[role="menuitem"],[role="menuitemradio"],[role="menuitemcheckbox"]'

function items(root: HTMLElement | null): HTMLElement[] {
  if (!root) return []
  return [...root.querySelectorAll<HTMLElement>(ITEM_SELECTOR)].filter(
    (el) => !el.hasAttribute('disabled'),
  )
}

export interface MenuKeysOptions {
  open: boolean
  /** Контейнер списка: по нему ищутся пункты. */
  menuRef: RefObject<HTMLElement | null>
  /** Кнопка, открывшая меню: на неё возвращается фокус при закрытии. */
  triggerRef: RefObject<HTMLElement | null>
  onClose: () => void
}

/**
 * Клавиатурная навигация по меню с настоящим перемещением фокуса (не aria-activedescendant).
 *
 * Разметка у меню плеера и так правильная — role="menu", menuitemradio, aria-checked, —
 * не хватало только поведения: пункты можно было выбрать лишь мышью, а закрытие
 * оставляло фокус на исчезнувшем элементе, после чего браузер сбрасывал его в body.
 * Для пульта это тупик: идти оттуда некуда.
 *
 * Возвращает обработчик для контейнера меню. Он намеренно гасит всплытие: у плеера
 * висит глобальный слушатель на window, и без этого стрелки в открытом списке заодно
 * меняли бы громкость, а пробел ставил бы видео на паузу.
 */
export function useMenuKeys({ open, menuRef, triggerRef, onClose }: MenuKeysOptions) {
  const wasOpen = useRef(false)

  useEffect(() => {
    if (!open) {
      if (wasOpen.current) triggerRef.current?.focus()
      wasOpen.current = false
      return
    }
    wasOpen.current = true
    const list = items(menuRef.current)
    const checked = list.find((el) => el.getAttribute('aria-checked') === 'true')
    ;(checked ?? list[0])?.focus()
  }, [open, menuRef, triggerRef])

  return useCallback(
    (event: ReactKeyboardEvent) => {
      const list = items(menuRef.current)
      if (!list.length) return
      const index = list.indexOf(document.activeElement as HTMLElement)

      const focusAt = (next: number) => {
        event.preventDefault()
        event.stopPropagation()
        list[((next % list.length) + list.length) % list.length].focus()
      }

      switch (event.key) {
        case 'ArrowDown':
          return focusAt(index + 1)
        case 'ArrowUp':
          return focusAt(index - 1)
        case 'Home':
          return focusAt(0)
        case 'End':
          return focusAt(list.length - 1)
        case 'ArrowLeft':
        case 'Escape':
          event.preventDefault()
          event.stopPropagation()
          onClose()
          return
        case 'Tab':
          // По рекомендациям ARIA меню не запирает Tab: закрываемся и отпускаем фокус дальше
          onClose()
          return
        default:
          event.stopPropagation()
      }
    },
    [menuRef, onClose],
  )
}
