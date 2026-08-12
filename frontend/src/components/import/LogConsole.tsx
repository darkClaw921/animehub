import { useCallback, useEffect, useRef, useState } from 'react'

import type { LogLine, LogTone } from '@/features/import/messages'
import { cn } from '@/shared/lib/cn'

const TONE_TEXT: Record<LogTone, string> = {
  muted: 'text-fg-muted',
  accent: 'text-accent-3',
  success: 'text-success',
  warning: 'text-warning',
  danger: 'text-danger',
}

const TONE_DOT: Record<LogTone, string> = {
  muted: 'bg-fg-dim',
  accent: 'bg-accent-3',
  success: 'bg-success',
  warning: 'bg-warning',
  danger: 'bg-danger',
}

/** Ниже этого расстояния до низа считаем, что пользователь «внизу» и хочет автопрокрутку. */
const BOTTOM_EPSILON = 24

interface LogConsoleProps {
  lines: LogLine[]
  live: boolean
  loading?: boolean
}

export function LogConsole({ lines, live, loading }: LogConsoleProps) {
  const bodyRef = useRef<HTMLDivElement>(null)
  const [autoscroll, setAutoscroll] = useState(true)

  const scrollToBottom = useCallback(() => {
    const node = bodyRef.current
    if (node) node.scrollTop = node.scrollHeight
  }, [])

  useEffect(() => {
    if (autoscroll) scrollToBottom()
  }, [lines.length, autoscroll, scrollToBottom])

  function handleScroll() {
    const node = bodyRef.current
    if (!node) return
    const atBottom = node.scrollHeight - node.scrollTop - node.clientHeight <= BOTTOM_EPSILON
    // ручная прокрутка вверх выключает автопрокрутку, возврат вниз — включает обратно
    setAutoscroll(atBottom)
  }

  function toggleAutoscroll() {
    setAutoscroll((value) => {
      if (!value) requestAnimationFrame(scrollToBottom)
      return !value
    })
  }

  return (
    <section className="panel flex w-full flex-col gap-3 p-5">
      <header className="flex items-center justify-between gap-3">
        <h2 className="text-body font-semibold text-fg">Лог разбора</h2>
        <button
          type="button"
          onClick={toggleAutoscroll}
          aria-pressed={autoscroll}
          className={cn(
            'rounded font-mono text-mono-sm uppercase tracking-[0.6px] transition-colors',
            autoscroll ? 'text-accent-3' : 'text-fg-dim hover:text-fg',
          )}
        >
          Автопрокрутка
        </button>
      </header>

      <div
        ref={bodyRef}
        onScroll={handleScroll}
        role="log"
        aria-live="polite"
        aria-label="Лог разбора"
        className="flex max-h-[320px] w-full flex-col gap-2.5 overflow-y-auto rounded border border-border bg-surface-sunken p-3.5"
      >
        {loading && lines.length === 0 ? (
          [0, 1, 2, 3].map((row) => (
            <div key={row} className="h-3 w-full rounded-[3px] skeleton-shimmer" />
          ))
        ) : lines.length === 0 ? (
          <p className="font-mono text-mono-sm text-fg-dim">
            Лог пуст — строки появятся, как только начнётся разбор.
          </p>
        ) : (
          lines.map((line, index) => {
            const isLast = index === lines.length - 1
            return (
              <div key={line.seq} className="flex w-full items-center gap-2.5">
                <span className="shrink-0 font-mono text-mono-sm text-fg-dim">{line.time}</span>
                {isLast && live ? (
                  <span
                    className="h-3 w-[7px] shrink-0 animate-caret bg-accent-3"
                    aria-hidden
                  />
                ) : (
                  <span
                    className={cn('h-[5px] w-[5px] shrink-0 rounded-pill', TONE_DOT[line.tone])}
                    aria-hidden
                  />
                )}
                <span className={cn('min-w-0 flex-1 font-mono text-mono-sm', TONE_TEXT[line.tone])}>
                  {line.text}
                </span>
              </div>
            )
          })
        )}
      </div>
    </section>
  )
}
