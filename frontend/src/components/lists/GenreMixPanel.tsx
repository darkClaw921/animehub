import { useMemo } from 'react'

import type { ListRow } from '@/features/lists/types'

const BAR_COLORS = ['bg-accent-3', 'bg-accent', 'bg-accent-2', 'bg-fg-muted', 'bg-fg-dim']

/**
 * «Что вы смотрите»: доли жанров считаются по уже загруженным строкам таблицы,
 * отдельного эндпоинта под это нет — поэтому подпись честно называет выборку.
 */
export function GenreMixPanel({ rows, scopeLabel }: { rows: ListRow[]; scopeLabel: string }) {
  const genres = useMemo(() => {
    const counts = new Map<string, number>()
    for (const row of rows) {
      if (!row.genre) continue
      counts.set(row.genre, (counts.get(row.genre) ?? 0) + 1)
    }
    const total = [...counts.values()].reduce((sum, value) => sum + value, 0)
    if (!total) return []
    return [...counts.entries()]
      .sort((a, b) => b[1] - a[1])
      .slice(0, 5)
      .map(([name, count]) => ({ name, percent: Math.round((count / total) * 100) }))
  }, [rows])

  if (rows.length < 3 || !genres.length) return null

  return (
    <section className="flex w-full flex-col gap-4 rounded-lg border border-border bg-surface p-4 pb-[18px]">
      <div className="flex items-center justify-between gap-3">
        <h3 className="text-ui font-semibold text-fg">Что вы смотрите</h3>
        <span className="font-mono text-mono-xs text-fg-dim">{scopeLabel}</span>
      </div>

      <ul className="flex flex-col gap-3">
        {genres.map((genre, index) => (
          <li key={genre.name} className="flex items-center gap-3">
            <span className="w-[78px] shrink-0 truncate text-mono text-fg-muted">{genre.name}</span>
            <span className="h-1.5 flex-1 overflow-hidden rounded-pill bg-veil/8">
              <span
                className={`block h-full rounded-pill ${BAR_COLORS[index % BAR_COLORS.length]}`}
                style={{ width: `${Math.max(4, genre.percent)}%` }}
              />
            </span>
            <span className="w-[34px] shrink-0 text-right font-mono text-mono-sm text-fg-dim">
              {genre.percent}%
            </span>
          </li>
        ))}
      </ul>
    </section>
  )
}
