import { useEffect, useState } from 'react'
import Mic from 'lucide-react/dist/esm/icons/mic'

import { useVoiceInput } from '@/shared/hooks/useVoiceInput'
import { cn } from '@/shared/lib/cn'

/** Сколько держать сообщение об ошибке, прежде чем оно уйдёт само. */
const ERROR_MS = 6000

interface VoiceButtonProps {
  /** Получает готовую фразу — по одному вызову на сказанное. */
  onResult: (text: string) => void
  /** Подпись для скринридера и подсказки. */
  label?: string
  className?: string
}

/**
 * Микрофон внутри поля ввода: сказал — попало в поле.
 *
 * Без поддержки распознавания не рендерится вовсе (см. isVoiceInputSupported): поле
 * при этом выглядит ровно как раньше, а не обзаводится мёртвой кнопкой.
 */
export function VoiceButton({ onResult, label = 'Голосовой ввод', className }: VoiceButtonProps) {
  const { supported, listening, transcript, error, toggle } = useVoiceInput(onResult)
  const [showError, setShowError] = useState(false)

  // Ошибка живёт своим таймером, а не до следующего нажатия: «нет доступа к микрофону»,
  // повисшее в шапке навсегда, закрывает содержимое и ничего уже не сообщает.
  useEffect(() => {
    if (!error) {
      setShowError(false)
      return
    }
    setShowError(true)
    const id = window.setTimeout(() => setShowError(false), ERROR_MS)
    return () => window.clearTimeout(id)
  }, [error])

  if (!supported) return null

  return (
    <span className="relative flex shrink-0 items-center">
      <button
        type="button"
        onClick={toggle}
        aria-pressed={listening}
        aria-label={listening ? 'Остановить голосовой ввод' : label}
        title={listening ? 'Говорите' : label}
        // Паддинг с равным отрицательным отступом: цель вырастает с 14px до 26px
        // (39px в ТВ-режиме), а поле не разъезжается
        className={cn(
          'relative rounded p-1.5 -m-1.5 transition-colors tv:p-2.5 tv:-m-2.5',
          listening ? 'text-accent-3' : 'text-fg-dim hover:text-fg',
          className,
        )}
      >
        <Mic size={14} aria-hidden />
        {listening && (
          <span
            aria-hidden
            className="absolute right-0 top-0 h-1.5 w-1.5 rounded-pill bg-danger motion-safe:animate-pulse-dot"
          />
        )}
      </button>

      {showError && error && (
        <span
          role="alert"
          className="panel absolute right-0 top-full z-30 mt-2 w-max max-w-[260px] px-3 py-2 text-left text-ui-sm text-fg-muted"
        >
          {error}
        </span>
      )}

      {/* Состояние передаётся не только цветом иконки: то же самое словами */}
      <span role="status" aria-live="polite" className="sr-only">
        {listening ? 'Слушаю' : transcript ? `Распознано: ${transcript}` : ''}
      </span>
    </span>
  )
}
