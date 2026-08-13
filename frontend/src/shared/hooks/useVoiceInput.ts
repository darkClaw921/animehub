import { useCallback, useEffect, useRef, useState } from 'react'

import type { Recognition } from '@/shared/lib/speech'
import {
  cleanTranscript,
  createRecognition,
  isVoiceInputSupported,
  VOICE_LANG,
  voiceErrorText,
} from '@/shared/lib/speech'

/**
 * Предел одной сессии. Распознавание закрывает микрофон само, когда человек замолчал,
 * но не на всех прошивках приходит `onend` — без страховки кнопка навсегда остаётся
 * в состоянии «слушаю», и второе нажатие уже ничего не даёт.
 */
const MAX_LISTEN_MS = 15_000

export interface VoiceInput {
  /** Есть ли распознавание в этом браузере и этом контексте. Если нет — кнопку не рисуем. */
  supported: boolean
  listening: boolean
  /** Что слышно прямо сейчас: промежуточная догадка, потом итоговая фраза. */
  transcript: string
  error: string | null
  start: () => void
  /** Закончить и отдать распознанное. */
  stop: () => void
  /** Прервать без результата: закрыли оверлей, ушли со страницы. */
  cancel: () => void
  toggle: () => void
}

/**
 * Одна сессия распознавания речи, привязанная к жизни компонента.
 *
 * `onResult` вызывается один раз на фразу — уже вычищенной (см. cleanTranscript).
 * Промежуточные догадки в него не идут: подставлять их в поле означало бы искать
 * по недослушанному запросу.
 */
export function useVoiceInput(onResult: (text: string) => void, lang: string = VOICE_LANG): VoiceInput {
  // Поддержка не меняется за время жизни страницы, читаем один раз.
  const [supported] = useState(isVoiceInputSupported)
  const [listening, setListening] = useState(false)
  const [transcript, setTranscript] = useState('')
  const [error, setError] = useState<string | null>(null)

  const recognitionRef = useRef<Recognition | null>(null)
  const guardRef = useRef(0)
  // Колбэк через ref: обработчики распознавания переживают рендеры, и замыкание
  // на onResult из первого рендера отдавало бы результат в устаревшую функцию.
  const resultRef = useRef(onResult)
  useEffect(() => {
    resultRef.current = onResult
  }, [onResult])

  const start = useCallback(() => {
    // start() у уже запущенного распознавания бросает InvalidStateError
    if (recognitionRef.current) return
    const recognition = createRecognition(lang)
    if (!recognition) return

    setTranscript('')
    setError(null)

    recognition.onresult = (event) => {
      let text = ''
      let final = false
      for (let index = 0; index < event.results.length; index += 1) {
        const result = event.results[index]
        text += result[0]?.transcript ?? ''
        if (result.isFinal) final = true
      }
      const phrase = cleanTranscript(text)
      setTranscript(phrase)
      if (!final) return
      if (phrase) resultRef.current(phrase)
      // Фраза дослушана — закрываем микрофон сами, не дожидаясь, пока платформа
      // пришлёт `end`. При continuous = false распознавание всё равно закончено,
      // а индикатор записи гореть не должен ни лишней секунды.
      recognition.stop()
    }

    recognition.onerror = (event) => {
      setError(voiceErrorText(event.error))
    }

    recognition.onend = () => {
      recognitionRef.current = null
      window.clearTimeout(guardRef.current)
      setListening(false)
    }

    try {
      recognition.start()
    } catch {
      // Микрофон занят другой сессией распознавания на этой же странице
      setError(voiceErrorText('unknown'))
      return
    }

    recognitionRef.current = recognition
    setListening(true)
    guardRef.current = window.setTimeout(() => recognition.stop(), MAX_LISTEN_MS)
  }, [lang])

  const stop = useCallback(() => {
    recognitionRef.current?.stop()
  }, [])

  const cancel = useCallback(() => {
    const recognition = recognitionRef.current
    recognitionRef.current = null
    window.clearTimeout(guardRef.current)
    // abort вместо stop: прерванная фраза не должна уехать в поиск
    recognition?.abort()
    setListening(false)
    setTranscript('')
    setError(null)
  }, [])

  const toggle = useCallback(() => {
    if (recognitionRef.current) stop()
    else start()
  }, [start, stop])

  useEffect(
    () => () => {
      const recognition = recognitionRef.current
      recognitionRef.current = null
      window.clearTimeout(guardRef.current)
      recognition?.abort()
    },
    [],
  )

  return { supported, listening, transcript, error, start, stop, cancel, toggle }
}
