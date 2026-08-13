/**
 * Голосовой ввод: тонкий слой над Web Speech API.
 *
 * Вынесено отдельно, потому что у API три особенности, на каждой из которых легко
 * ошибиться, и решать их надо одинаково во всех точках вызова:
 *
 * 1. Распознавание не стандартизовано. В Chromium и Safari оно есть только под
 *    приставкой webkit, в Firefox отсутствует (dom.webspeech.recognition.enable
 *    выключен по умолчанию). Поэтому кнопку не рисуем вовсе — отключённая кнопка
 *    обещает то, чего не будет.
 * 2. Нужен защищённый контекст. Микрофон доступен только на localhost и по HTTPS,
 *    но конструктор существует и на http://192.168.x.x — то есть по обычной ссылке
 *    из локальной сети (README, домашний сервер) кнопка нарисовалась бы, а падало
 *    бы уже после нажатия. Отсюда проверка isSecureContext в детекте.
 * 3. Permissions-Policy приложения обязан содержать microphone=(self)
 *    (app/security/headers.py). При пустом списке браузер не спрашивает разрешение
 *    и не пишет в консоль — молча приходит ошибка not-allowed.
 *
 * Речь распознают серверы браузера, не наши: звук уходит к вендору (в Chrome — в Google).
 * Своего ключа и своего трафика здесь нет, бэкенд не участвует.
 */

/**
 * lib.dom.d.ts описывает только результаты распознавания — SpeechRecognitionResultList
 * и ниже. Сам SpeechRecognition в стандартную библиотеку не переехал, так что интерфейс
 * объявляем сами, минимально: только то, что вызываем.
 */
export interface SpeechResultEvent extends Event {
  readonly resultIndex: number
  readonly results: SpeechRecognitionResultList
}

export interface SpeechErrorEvent extends Event {
  /** Код из спецификации: no-speech, aborted, audio-capture, network, not-allowed, … */
  readonly error: string
}

export interface Recognition {
  lang: string
  continuous: boolean
  interimResults: boolean
  maxAlternatives: number
  start(): void
  /** Закончить и отдать распознанное. */
  stop(): void
  /** Прервать без результата. */
  abort(): void
  onresult: ((event: SpeechResultEvent) => void) | null
  onerror: ((event: SpeechErrorEvent) => void) | null
  onend: (() => void) | null
}

type RecognitionCtor = new () => Recognition

function recognitionCtor(): RecognitionCtor | null {
  const scope = window as unknown as {
    SpeechRecognition?: RecognitionCtor
    webkitSpeechRecognition?: RecognitionCtor
  }
  return scope.SpeechRecognition ?? scope.webkitSpeechRecognition ?? null
}

/**
 * Язык распознавания. Интерфейс русский, названия тайтлов в каталоге тоже
 * (`title_ru`), поэтому ru-RU. Ограничение честное: одна сессия распознавания знает
 * ровно один язык, и продиктованное латиницей название распознается как звучит.
 */
export const VOICE_LANG = 'ru-RU'

export function isVoiceInputSupported(): boolean {
  return Boolean(recognitionCtor()) && window.isSecureContext
}

export function createRecognition(lang: string = VOICE_LANG): Recognition | null {
  const Ctor = recognitionCtor()
  if (!Ctor) return null

  const recognition = new Ctor()
  recognition.lang = lang
  // Одна фраза за раз. С continuous микрофон остаётся открытым и после того, как
  // человек замолчал, а поисковому запросу нужна ровно одна фраза.
  recognition.continuous = false
  // Промежуточные догадки — единственная обратная связь, что тебя слышат. Без них
  // кнопка в состоянии «слушаю» неотличима от зависшей, особенно на телевизоре,
  // где до микрофона три метра.
  recognition.interimResults = true
  recognition.maxAlternatives = 1
  return recognition
}

/**
 * Человеческий текст ошибки или null, если это не ошибка.
 *
 * `aborted` приходит на каждое штатное прерывание — закрыли оверлей, ушли со страницы,
 * нажали кнопку второй раз. Показывать его нельзя: это ответ на действие пользователя.
 */
export function voiceErrorText(code: string): string | null {
  switch (code) {
    case 'aborted':
      return null
    case 'no-speech':
      return 'Не расслышал. Скажите ещё раз.'
    case 'not-allowed':
    case 'service-not-allowed':
      return 'Нет доступа к микрофону. Разрешите его для сайта в настройках браузера.'
    case 'audio-capture':
      return 'Микрофон не найден.'
    case 'network':
      return 'Распознавание речи не работает без интернета.'
    case 'language-not-supported':
      return 'Это устройство не распознаёт русскую речь.'
    default:
      return 'Голосовой ввод не сработал.'
  }
}

/**
 * Распознанное — во поисковый запрос.
 *
 * Chrome дописывает фразе точку, а поиск в каталоге сопоставляет подстроку: «Фрирен.»
 * не найдёт «Фрирен». Заодно схлопываются двойные пробелы между кусками фразы.
 */
export function cleanTranscript(raw: string): string {
  return raw
    .replace(/\s+/gu, ' ')
    .replace(/[.,!?;:]+$/u, '')
    .trim()
}
