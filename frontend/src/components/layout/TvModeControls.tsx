import { useState } from 'react'
import Tv from 'lucide-react/dist/esm/icons/tv'
import X from 'lucide-react/dist/esm/icons/x'

import { isTvDensity } from '@/shared/lib/density'
import { Button } from '@/ui/Button'

const DENSITY_KEY = 'ah_density'
const PROMPT_KEY = 'ah_density_asked'

function readStore(key: string): string | null {
  try {
    return localStorage.getItem(key)
  } catch {
    return null
  }
}

function writeStore(key: string, value: string): void {
  try {
    localStorage.setItem(key, value)
  } catch {
    /* приватный режим: решение не запомнится, но текущий заход отработает */
  }
}

/**
 * Плотность меняется только вместе с перезагрузкой. Так задумано: её выставляет
 * public/density.js до первой отрисовки, и половина решений (установка shim'а
 * пространственной навигации, автофокус кнопок плеера) принимается один раз при
 * старте. Переключать это на живой странице означало бы держать две ветки кода
 * ради экрана, который включают один раз и навсегда.
 */
function applyDensity(next: 'tv' | 'desktop'): void {
  writeStore(DENSITY_KEY, next)
  const url = new URL(location.href)
  url.searchParams.delete('tv')
  location.replace(url.toString())
}

/**
 * Похоже ли устройство на телевизор настолько, чтобы предложить режим.
 *
 * Отдельно от density.js: там список однозначных маркеров, по которым режим включается
 * сам. Здесь — заведомо неточный случай Android TV и Google TV, чей User-Agent часто
 * не отличим от обычного Android. Молча переключать по такому признаку нельзя: ложное
 * срабатывание на планшете или 4K-мониторе раздражает, — поэтому спрашиваем.
 */
function looksLikeTv(): boolean {
  const ua = navigator.userAgent
  if (!/android/i.test(ua)) return false
  if (/Mobile/.test(ua)) return false
  return window.innerWidth >= 1280
}

export function TvModeToggle() {
  const [tv] = useState(isTvDensity)
  // Кнопка не мешается обычному пользователю: она появляется только если режим уже
  // включён или про него хотя бы раз спрашивали. У ТВ-зрителя при этом всегда есть
  // видимый способ выйти — иначе положение безвыходное.
  const relevant = tv || readStore(DENSITY_KEY) !== null || readStore(PROMPT_KEY) !== null
  if (!relevant) return null

  return (
    <Button
      variant="ghost"
      size="sm"
      aria-label={tv ? 'Выключить режим телевизора' : 'Включить режим телевизора'}
      aria-pressed={tv}
      onClick={() => applyDensity(tv ? 'desktop' : 'tv')}
      className="px-2.5"
    >
      <Tv size={15} className={tv ? 'text-accent-3' : undefined} />
    </Button>
  )
}

export function TvModePrompt() {
  const [dismissed, setDismissed] = useState(
    () => isTvDensity() || readStore(DENSITY_KEY) !== null || readStore(PROMPT_KEY) !== null,
  )
  const [fits] = useState(looksLikeTv)

  if (dismissed || !fits) return null

  function close() {
    writeStore(PROMPT_KEY, '1')
    setDismissed(true)
  }

  return (
    <div
      role="dialog"
      aria-label="Режим телевизора"
      className="panel fixed bottom-6 right-6 z-50 flex max-w-[420px] flex-col gap-3 p-5 shadow-panel"
    >
      <span className="flex items-start justify-between gap-4">
        <span className="text-lead font-semibold text-fg">Похоже, это телевизор</span>
        <button
          type="button"
          onClick={close}
          aria-label="Не показывать это предложение"
          className="rounded p-1 -m-1 text-fg-dim transition-colors hover:text-fg"
        >
          <X size={15} />
        </button>
      </span>
      <span className="text-ui-sm text-fg-muted">
        Включить режим телевизора? Крупный текст, увеличенные кнопки, плеер на весь экран
        и управление пультом.
      </span>
      <span className="flex items-center gap-2.5">
        <Button size="sm" autoFocus onClick={() => applyDensity('tv')}>
          Включить
        </Button>
        <Button size="sm" variant="ghost" onClick={close}>
          Не сейчас
        </Button>
      </span>
    </div>
  )
}
