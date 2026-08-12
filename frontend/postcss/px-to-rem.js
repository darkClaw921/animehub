/**
 * Переводит пиксели в rem в уже собранном стилевом файле.
 *
 * Зачем плагин, а не правка исходников. Масштаб под телевизор задаётся одним числом —
 * font-size на корне. Чтобы от него ехало всё, а не только кегли, в rem должны быть
 * выражены и отступы, и ширины, и высоты. Шкала spacing у Tailwind и так в rem, но
 * fontSize в конфиге — жёсткие пиксели, плюс в разметке 410 произвольных значений вида
 * h-[164px] и min-w-[760px]. Руками это не переписать, а полумасштабированная вёрстка
 * хуже немасштабированной.
 *
 * Почему это безопасно для десктопа. Все пиксельные значения в проекте целые, а n/16
 * представимо в десятичной записи точно (16 = 2⁴): 13/16 = 0.8125, 9/16 = 0.5625.
 * При корне 16px преобразование тождественно, то есть совпадение вёрстки 1:1 с
 * экспортом из animehub.pen сохраняется.
 */

const ROOT_PX = 16

/** Значения тоньше двух пикселей — хайрлайны: рамки, разделители, полоски прогресса.
 *  В rem они дают дробные доли пикселя и мылятся, а масштабировать их незачем. */
const MIN_PX = 2

/** Толщина рамок и контуров: до трёх пикселей это тоже хайрлайн. */
const HAIRLINE_PROP = /^(border(-(top|right|bottom|left))?-width|outline-width)$/

/** Корневой кегль обязан остаться в пикселях, иначе rem считался бы от самого себя.
 *  Запас под overscan — тоже: это доля физического экрана (2,5% от 1080), а не
 *  типографская величина, и растягиваться вместе с текстом он не должен. */
const KEEP_PX_SELECTOR = /^\s*(html|:root|\[data-density)/
const KEEP_PX_PROP = /^--ah-overscan-/

const PX = /(-?\d*\.?\d+)px/g

function selectorOf(decl) {
  return decl.parent && decl.parent.selector ? decl.parent.selector : ''
}

function keepAsPx(decl) {
  if (KEEP_PX_PROP.test(decl.prop)) return true
  return decl.prop === 'font-size' && KEEP_PX_SELECTOR.test(selectorOf(decl))
}

function convert(value, prop) {
  // В url() пиксели не ищем: внутри может оказаться base64, где «12px» — просто байты
  if (value.includes('url(')) return value
  const hairline = HAIRLINE_PROP.test(prop)
  return value.replace(PX, (match, num) => {
    const px = parseFloat(num)
    if (!Number.isFinite(px)) return match
    if (Math.abs(px) < MIN_PX) return match
    if (hairline && Math.abs(px) < 3) return match
    return `${+(px / ROOT_PX).toFixed(6)}rem`
  })
}

/**
 * @param {{ assert?: boolean }} [options] assert (по умолчанию включён) — падать, если
 *   после прохода остался кегль в пикселях. Так инвариант «кегли только в rem» нельзя
 *   сломать незаметно: любой новый жёсткий px в шкале роняет сборку.
 */
export default function pxToRem(options = {}) {
  const assert = options.assert !== false
  return {
    postcssPlugin: 'ah-px-to-rem',
    OnceExit(root) {
      root.walkDecls((decl) => {
        if (keepAsPx(decl)) return
        const next = convert(decl.value, decl.prop)
        if (next !== decl.value) decl.value = next
      })

      if (!assert) return

      const leftovers = []
      root.walkDecls('font-size', (decl) => {
        if (keepAsPx(decl)) return
        const found = decl.value.match(PX)
        if (found && found.some((v) => Math.abs(parseFloat(v)) >= MIN_PX)) {
          leftovers.push(`${selectorOf(decl)} { font-size: ${decl.value} }`)
        }
      })

      if (leftovers.length) {
        const shown = leftovers.slice(0, 10).join('\n  ')
        const more = leftovers.length > 10 ? `\n  …и ещё ${leftovers.length - 10}` : ''
        throw new Error(
          'ah-px-to-rem: кегль остался в пикселях и не будет масштабироваться на телевизоре.\n' +
            `  ${shown}${more}\n` +
            'Задайте размер токеном fontSize или переменной --ah-fs-*.',
        )
      }
    },
  }
}

pxToRem.postcss = true
