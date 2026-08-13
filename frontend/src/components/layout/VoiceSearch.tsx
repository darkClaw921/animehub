import { useCallback, useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import Mic from 'lucide-react/dist/esm/icons/mic'
import { useNavigate } from 'react-router-dom'

import { useVoiceInput } from '@/shared/hooks/useVoiceInput'
import { cn } from '@/shared/lib/cn'
import { TV_KEY } from '@/shared/lib/density'
import { isVoiceInputSupported } from '@/shared/lib/speech'
import { Button } from '@/ui/Button'

/**
 * Голосовой поиск во весь экран — вход в каталог для тех, у кого в руках пульт.
 *
 * Поле поиска в шапке на телевизоре скрыто: набирать текст пультом безнадёжно
 * (см. Header). Микрофон возвращает поиск на телевизор целиком, и это единственный
 * способ ввести произвольный текст, не выводя экранную клавиатуру.
 *
 * Собран так, чтобы каждое состояние отвечало на нажатие OK чем-то осмысленным:
 * слушаем — «Готово», услышали — «Искать», не получилось — «Повторить». Поэтому
 * главная кнопка каждого состояния получает фокус, а не просто рисуется.
 */
export function VoiceSearchButton({ className }: { className?: string }) {
  const [supported] = useState(isVoiceInputSupported)
  const [open, setOpen] = useState(false)
  const triggerRef = useRef<HTMLButtonElement>(null)

  if (!supported) return null

  return (
    <>
      <Button
        ref={triggerRef}
        variant="ghost"
        size="sm"
        aria-label="Найти голосом"
        aria-haspopup="dialog"
        aria-expanded={open}
        onClick={() => setOpen(true)}
        className={cn('px-2.5', className)}
      >
        <Mic size={15} aria-hidden />
      </Button>
      {open && (
        <VoiceSearchOverlay
          onClose={() => {
            setOpen(false)
            // Фокус возвращается на кнопку: с пульта уйти из «никуда» невозможно
            triggerRef.current?.focus()
          }}
        />
      )}
    </>
  )
}

type Stage = 'listening' | 'ready' | 'empty' | 'failed'

function VoiceSearchOverlay({ onClose }: { onClose: () => void }) {
  const navigate = useNavigate()
  const [phrase, setPhrase] = useState('')
  const { listening, transcript, error, start, stop, cancel } = useVoiceInput(setPhrase)
  const panelRef = useRef<HTMLDivElement>(null)
  const primaryRef = useRef<HTMLButtonElement>(null)

  // Итоговая фраза, а если распознавание закрылось по тишине, не дав итога, —
  // последняя догадка. Выбрасывать её только потому, что не пришёл флаг isFinal, жалко:
  // на экране она уже написана, и человек видит, что услышали именно это.
  const text = (phrase || transcript).trim()
  // Итоговая фраза важнее флага «слушаю»: она означает, что распознавание уже
  // отработало, а событие о закрытии сессии на части прошивок приходит с задержкой
  // или не приходит вовсе. Ждать его — значит требовать от зрителя лишнее нажатие.
  const stage: Stage = error
    ? 'failed'
    : phrase
      ? 'ready'
      : listening
        ? 'listening'
        : text
          ? 'ready'
          : 'empty'

  const close = useCallback(() => {
    cancel()
    onClose()
  }, [cancel, onClose])

  // Прошлая фраза стирается вместе с началом новой попытки: иначе «Сказать заново»,
  // после которого ничего не услышали, оставил бы на экране прежний результат.
  const listen = useCallback(() => {
    setPhrase('')
    start()
  }, [start])

  // Слушаем сразу: оверлей открыт нажатием, то есть жест пользователя уже есть,
  // а «нажмите ещё раз, чтобы говорить» на пульте — лишний шаг.
  useEffect(() => {
    listen()
  }, [listen])

  // Фокус на главной кнопке текущего состояния. Через ref, а не autoFocus: при смене
  // состояния React переиспользует ту же кнопку, и autoFocus второй раз не срабатывает.
  useEffect(() => {
    primaryRef.current?.focus()
  }, [stage])

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      const back =
        event.key === 'Escape' ||
        event.keyCode === TV_KEY.backWebOs ||
        event.keyCode === TV_KEY.backTizen
      if (!back) return
      event.preventDefault()
      // Гасим всплытие: «Назад» закрывает верхний слой, и только его
      event.stopPropagation()
      close()
    }

    window.addEventListener('keydown', onKey, true)
    return () => window.removeEventListener('keydown', onKey, true)
  }, [close])

  // Держим фокус внутри диалога. Проверять Tab недостаточно: на телевизоре фокус
  // двигает ещё и shim пространственной навигации, который ходит по геометрии и про
  // оверлеи не знает, — поэтому ловим сам факт ухода фокуса, а не способ.
  useEffect(() => {
    function onFocusIn(event: FocusEvent) {
      const panel = panelRef.current
      if (!panel || panel.contains(event.target as Node)) return
      primaryRef.current?.focus()
    }

    document.addEventListener('focusin', onFocusIn)
    return () => document.removeEventListener('focusin', onFocusIn)
  }, [])

  function runSearch() {
    if (!text) return
    cancel()
    onClose()
    // Ссылку голосом не диктуют, поэтому ветки looksLikeUrl здесь нет — только поиск
    navigate(`/catalog?q=${encodeURIComponent(text)}`)
  }

  const TITLE: Record<Stage, string> = {
    listening: 'Слушаю',
    ready: 'Похоже, вы сказали',
    empty: 'Не расслышал',
    failed: 'Не получилось',
  }

  const HINT: Record<Stage, string> = {
    listening: transcript || 'Скажите название тайтла',
    ready: text,
    empty: 'Скажите название тайтла ещё раз',
    failed: error ?? '',
  }

  // Через портал в body, и это обязательно: кнопка живёт в шапке, а у шапки
  // backdrop-filter. Он делает её containing block для position: fixed, и оверлей
  // накрывал бы не экран, а полосу шапки — замерено 1636×137 вместо 1636×1013.
  return createPortal(
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Голосовой поиск"
      className="fixed inset-0 z-50 grid place-items-center bg-bg/95 px-safe-x py-safe-y"
    >
      <div
        ref={panelRef}
        className="panel mx-4 flex w-full max-w-[560px] flex-col items-center gap-6 p-8 text-center shadow-panel"
      >
        <span
          aria-hidden
          className={cn(
            'grid h-[88px] w-[88px] place-items-center rounded-pill border',
            stage === 'listening'
              ? 'border-accent-3 text-accent-3 motion-safe:animate-pulse-dot'
              : 'border-border text-fg-dim',
          )}
        >
          <Mic size={36} />
        </span>

        <span className="flex flex-col gap-2">
          {/* Живая область — только на названии состояния. Промежуточная догадка меняется
              на каждом слове, и в live-области она превратилась бы в поток бормотания;
              распознанную фразу скринридер получит из подписи кнопки, на которую
              сразу уходит фокус. */}
          <span className="text-h4 font-semibold text-fg" role="status" aria-live="polite">
            {TITLE[stage]}
          </span>
          <span className="min-h-[27px] text-lead text-fg-muted">{HINT[stage]}</span>
        </span>

        <span className="flex flex-wrap items-center justify-center gap-3">
          {stage === 'listening' && (
            <Button ref={primaryRef} onClick={stop}>
              Готово
            </Button>
          )}
          {stage === 'ready' && (
            <Button ref={primaryRef} onClick={runSearch} aria-label={`Искать: ${text}`}>
              Искать
            </Button>
          )}
          {(stage === 'empty' || stage === 'failed') && (
            <Button ref={primaryRef} onClick={listen}>
              Повторить
            </Button>
          )}
          {stage === 'ready' && (
            <Button variant="ghost" onClick={listen}>
              Сказать заново
            </Button>
          )}
          <Button variant="ghost" onClick={close}>
            {stage === 'listening' ? 'Отмена' : 'Закрыть'}
          </Button>
        </span>
      </div>
    </div>,
    document.body,
  )
}
