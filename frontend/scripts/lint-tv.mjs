#!/usr/bin/env node
/**
 * Статические проверки ТВ-режима. Без зависимостей: в проекте нет JS-раннера, а заводить
 * его ради пяти правил дороже, чем сами правила.
 *
 * Ловит ровно те регрессии, которые случаются сами: кто-то вписывает жёсткий мелкий
 * кегль, глушит контур фокуса, не заводит фокусного двойника к hover-раскрытию или
 * оставляет прозрачный, но фокусируемый элемент.
 *
 * Запуск: npm run lint:tv
 */

import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join, relative } from 'node:path'

const ROOT = new URL('..', import.meta.url).pathname
const SRC = join(ROOT, 'src')

/** Ниже этого кегля на телевизоре текст не читается с трёх метров. */
const MIN_TV_PX = 20

const problems = []

function walk(dir) {
  const out = []
  for (const name of readdirSync(dir)) {
    const full = join(dir, name)
    if (statSync(full).isDirectory()) out.push(...walk(full))
    else if (/\.tsx?$/.test(full)) out.push(full)
  }
  return out
}

function report(file, line, message) {
  problems.push(`${relative(ROOT, file)}:${line}  ${message}`)
}

for (const file of walk(SRC)) {
  const text = readFileSync(file, 'utf8')
  const lines = text.split('\n')

  lines.forEach((line, index) => {
    const at = index + 1

    // 1. Жёсткий кегль ниже порога: масштабирование его не спасёт, потому что arbitrary
    //    значение уедет в rem, но пропорция останется мелкой.
    for (const match of line.matchAll(/\btext-\[(\d+(?:\.\d+)?)px\]/g)) {
      const px = Number(match[1])
      if (px < 14) {
        report(file, at, `кегль text-[${match[1]}px] — задайте токеном fontSize или --ah-fs-*`)
      }
    }

    // 2. Заглушённый контур фокуса без замены на том же элементе.
    if (/focus(-visible)?:outline-none/.test(line) && !/ring|shadow|outline-|border-/.test(line)) {
      report(file, at, 'focus:outline-none без замены индикатора фокуса')
    }

    // 3. Прозрачный, но фокусируемый: элемент остаётся в порядке табуляции.
    if (/\bopacity-0\b/.test(line) && !/invisible|pointer-events-none|sr-only|aria-hidden/.test(line)) {
      const near = lines.slice(Math.max(0, index - 4), index + 5).join(' ')
      if (/<(button|a|input|select|textarea)\b|tabIndex/.test(near)) {
        report(file, at, 'opacity-0 рядом с фокусируемым: добавьте invisible или pointer-events-none')
      }
    }
  })

  // 4. Раскрытие по hover без фокусного двойника: с пультом такой подсказки не увидеть.
  const hovers = [...text.matchAll(/group-hover:([\w[\]./-]+)/g)].map((m) => m[1])
  for (const utility of new Set(hovers)) {
    if (!text.includes(`group-focus-visible:${utility}`) && !text.includes(`group-focus-within:${utility}`)) {
      const at = lines.findIndex((l) => l.includes(`group-hover:${utility}`)) + 1
      report(file, at, `group-hover:${utility} без двойника group-focus-visible:`)
    }
  }
}

// 5. Шкала кеглей: всё, что не в переменных, обязано быть выше порога на телевизоре.
const tokens = readFileSync(join(ROOT, 'src/styles/tokens.css'), 'utf8')
const tvBlock = tokens.split("[data-density='tv']")[1] ?? ''
for (const match of tvBlock.matchAll(/--ah-fs-[\w-]+:\s*([\d.]+)rem/g)) {
  const px = Number(match[1]) * 24
  if (px < MIN_TV_PX) {
    problems.push(`src/styles/tokens.css  ТВ-кегль ${match[0]} = ${px.toFixed(1)}px < ${MIN_TV_PX}px`)
  }
}

/**
 * Жёсткий пиксель в шкале допустим, только если множителя корня (×1.5) уже хватает,
 * чтобы перевалить порог: 20 / 1.5 ≈ 13.4, то есть от 14px и выше. Всё, что мельче,
 * обязано идти через переменную — иначе на телевизоре останется нечитаемым.
 */
const MIN_HARD_PX = 14
const config = readFileSync(join(ROOT, 'tailwind.config.ts'), 'utf8')
const fontSizeBlock = config.split('fontSize:')[1]?.split('borderRadius:')[0] ?? ''
for (const match of fontSizeBlock.matchAll(/'?[\w-]+'?:\s*\['(\d+)px'/g)) {
  if (Number(match[1]) < MIN_HARD_PX) {
    problems.push(`tailwind.config.ts  кегль ${match[1]}px задан жёстко — переведите в --ah-fs-*`)
  }
}

if (problems.length) {
  console.error(`lint-tv: найдено ${problems.length} замечаний\n`)
  for (const problem of problems) console.error('  ' + problem)
  process.exit(1)
}

console.log('lint-tv: замечаний нет')
