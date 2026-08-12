/**
 * Перемещение фокуса стрелками — для пультов, которые этого не умеют сами.
 *
 * Зачем. На Android TV и Google TV Chrome двигает фокус геометрически сам, и своего кода
 * не нужно. LG WebOS и Samsung Tizen водят по экрану виртуальный курсор, то есть ведут
 * себя как мышь, — но стоит зрителю отложить указку и взяться за пятипозиционную качалку,
 * приходят обычные keydown со стрелками, и фокус не двигается ничем. Приложение в этот
 * момент становится непроходимым.
 *
 * Как это не мешает платформе, умеющей всё сама. Вместо определения устройства по
 * User-Agent — самоуступка: на первое нажатие стрелки запоминаем активный элемент и
 * проверяем в requestAnimationFrame, сменился ли он. Сменился — платформа справляется,
 * и мы навсегда выключаемся. Не сменился — защёлкиваем режим работы и дальше гасим
 * действие стрелок по умолчанию, иначе страница прокручивалась бы вместо перехода фокуса.
 */

const FOCUSABLE = [
  'a[href]',
  'button:not([disabled])',
  'input:not([type="hidden"]):not([disabled])',
  'select:not([disabled])',
  'textarea:not([disabled])',
  '[tabindex]:not([tabindex="-1"])',
].join(',')

/** Насколько сильнее расхождение по поперечной оси, чем расстояние по главной. */
const CROSS_AXIS_WEIGHT = 2

type Direction = 'up' | 'down' | 'left' | 'right'

const DIRECTIONS: Record<string, Direction> = {
  ArrowUp: 'up',
  ArrowDown: 'down',
  ArrowLeft: 'left',
  ArrowRight: 'right',
}

function visible(el: HTMLElement): boolean {
  if (el.offsetParent === null && getComputedStyle(el).position !== 'fixed') return false
  const rect = el.getBoundingClientRect()
  if (rect.width <= 0 || rect.height <= 0) return false
  const cs = getComputedStyle(el)
  return cs.visibility !== 'hidden' && cs.opacity !== '0'
}

function candidates(): HTMLElement[] {
  return [...document.querySelectorAll<HTMLElement>(FOCUSABLE)].filter(visible)
}

/** Центр элемента — по нему считается и направление, и расстояние. */
function centre(rect: DOMRect): { x: number; y: number } {
  return { x: rect.left + rect.width / 2, y: rect.top + rect.height / 2 }
}

function pick(from: HTMLElement, dir: Direction): HTMLElement | null {
  const origin = centre(from.getBoundingClientRect())
  let best: HTMLElement | null = null
  let bestScore = Infinity

  for (const el of candidates()) {
    if (el === from) continue
    const to = centre(el.getBoundingClientRect())
    const dx = to.x - origin.x
    const dy = to.y - origin.y

    // Главная ось: насколько элемент впереди в запрошенном направлении.
    // Поперечная: насколько он при этом сбоку.
    const main = dir === 'up' ? -dy : dir === 'down' ? dy : dir === 'left' ? -dx : dx
    const cross = dir === 'up' || dir === 'down' ? Math.abs(dx) : Math.abs(dy)
    if (main <= 0) continue

    const score = main + CROSS_AXIS_WEIGHT * cross
    if (score < bestScore) {
      bestScore = score
      best = el
    }
  }

  return best
}

function isTextEntry(el: Element | null): boolean {
  if (!el) return false
  const tag = el.tagName
  if (tag === 'TEXTAREA' || (el as HTMLElement).isContentEditable) return true
  if (tag !== 'INPUT') return false
  const type = (el as HTMLInputElement).type
  // range и checkbox стрелками не редактируются как текст, но range ими двигают
  return type !== 'checkbox' && type !== 'radio' && type !== 'button' && type !== 'range'
}

export function installSpatialNav(): void {
  let needsShim = false
  let probing = false

  function move(dir: Direction): boolean {
    const from = (document.activeElement as HTMLElement | null) ?? document.body
    const target = pick(from === document.body ? document.body : from, dir)
    if (!target) return false
    // Прокрутку делаем сами и отдельно: глобальный scroll-margin (index.css) держит
    // элемент из-под sticky-шапки и из полосы overscan
    target.focus({ preventScroll: true })
    target.scrollIntoView({ block: 'nearest', inline: 'nearest' })
    return true
  }

  function onKey(event: KeyboardEvent) {
    const dir = DIRECTIONS[event.key]
    if (!dir) return
    /**
     * Единственный признак, что стрелку уже забрал компонент, — defaultPrevented.
     * Плеер гасит стрелки, когда панель скрыта (там они перематывают и меняют громкость),
     * и намеренно не гасит, когда фокус стоит на кнопке панели, — тогда ход за нами.
     * Меню и слайдеры гасят всплытие ещё раньше и сюда не доходят.
     */
    if (event.defaultPrevented) return
    if (isTextEntry(document.activeElement)) return

    if (needsShim) {
      event.preventDefault()
      move(dir)
      return
    }

    if (probing) return
    probing = true
    const before = document.activeElement
    // Первое нажатие не гасим: пока неизвестно, справится ли платформа сама, а отменять
    // прокрутку страницы вслепую нельзя. Цена — одна лишняя прокрутка за сеанс.
    //
    // Проверка отложена в макрозадачу, а не в requestAnimationFrame: пространственная
    // навигация платформы переносит фокус как действие по умолчанию, то есть сразу после
    // обработчиков, — и к моменту setTimeout это уже видно. requestAnimationFrame здесь
    // был бы хуже: в скрытой или придушенной вкладке он не вызывается вовсе, и режим
    // не включился бы никогда.
    window.setTimeout(() => {
      probing = false
      if (document.activeElement !== before) {
        // Платформа двигает фокус сама (Android TV / Google TV) — больше не мешаем
        window.removeEventListener('keydown', onKey)
        return
      }
      needsShim = true
      move(dir)
    }, 0)
  }

  window.addEventListener('keydown', onKey)
}
