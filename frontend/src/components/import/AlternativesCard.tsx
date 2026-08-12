import { Link } from 'react-router-dom'

import type { JobCandidate } from '@/features/import/types'
import { cn } from '@/shared/lib/cn'
import { Spinner } from '@/ui/Button'

interface AlternativesCardProps {
  candidates: JobCandidate[]
  isLoading?: boolean
  isError?: boolean
  onSelect: (candidateId: number) => void
  pendingId?: number | null
  disabled?: boolean
}

const KIND_LABELS: Record<string, string> = {
  tv: 'TV',
  movie: 'Movie',
  ova: 'OVA',
  ona: 'ONA',
  special: 'Special',
  music: 'Music',
}

export function AlternativesCard({
  candidates,
  isLoading,
  isError,
  onSelect,
  pendingId,
  disabled,
}: AlternativesCardProps) {
  return (
    <section className="panel flex w-full flex-col gap-3 p-5">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex flex-col gap-1">
          <h3 className="text-body font-semibold text-fg">Не тот тайтл?</h3>
          <p className="font-mono text-mono-sm text-fg-dim">
            Выберите правильное совпадение — эпизоды привяжутся к нему
          </p>
        </div>
        <Link
          to="/catalog"
          className="rounded font-mono text-mono-sm text-accent-3 transition-colors hover:text-fg"
        >
          Найти вручную
        </Link>
      </header>

      {isLoading ? (
        <div className="flex flex-col gap-2">
          {[0, 1, 2].map((row) => (
            <div key={row} className="h-[68px] w-full rounded skeleton-shimmer" />
          ))}
        </div>
      ) : isError ? (
        <p className="rounded border border-border bg-surface-2 p-3 text-ui-sm text-fg-muted">
          Не удалось загрузить варианты. Обновите страницу — состояние импорта не потеряется.
        </p>
      ) : candidates.length === 0 ? (
        <p className="rounded border border-border bg-surface-2 p-3 text-ui-sm text-fg-muted">
          Похожих тайтлов в базе нет. Если распознан не тот тайтл — найдите нужный в каталоге и
          повторите импорт с его страницы.
        </p>
      ) : (
        <div role="radiogroup" aria-label="Варианты тайтла" className="flex flex-col gap-2">
          {candidates.map((candidate) => {
            const meta = [
              candidate.year ? String(candidate.year) : null,
              KIND_LABELS[candidate.kind] ?? candidate.kind,
              candidate.episodes_total ? `${candidate.episodes_total} эп` : null,
            ].filter(Boolean)

            return (
              <button
                key={candidate.id}
                type="button"
                role="radio"
                aria-checked={candidate.is_selected}
                disabled={disabled || pendingId === candidate.id}
                onClick={() => onSelect(candidate.id)}
                className={cn(
                  'flex w-full items-center gap-3 rounded border bg-surface-2 p-2.5 text-left transition-colors',
                  candidate.is_selected
                    ? 'border-accent'
                    : 'border-border hover:border-fg-dim disabled:hover:border-border',
                  'disabled:cursor-not-allowed disabled:opacity-60',
                )}
              >
                <span
                  className={cn(
                    'flex h-4 w-4 shrink-0 items-center justify-center rounded-pill border',
                    candidate.is_selected ? 'border-accent' : 'border-fg-dim',
                  )}
                  aria-hidden
                >
                  {pendingId === candidate.id ? (
                    <Spinner className="h-2.5 w-2.5 border-[1.5px] text-accent" />
                  ) : (
                    candidate.is_selected && (
                      <span className="h-2 w-2 rounded-pill bg-accent" />
                    )
                  )}
                </span>

                <span className="h-12 w-[34px] shrink-0 rounded-[3px] bg-grad-thumb" aria-hidden />

                <span className="flex min-w-0 flex-1 flex-col gap-1">
                  <span className="truncate text-ui-sm font-medium text-fg">{candidate.title}</span>
                  <span className="font-mono text-mono-sm text-fg-dim">{meta.join(' · ')}</span>
                </span>

                <span className="shrink-0 rounded-pill border border-border bg-surface px-2.5 py-1 font-mono text-mono-sm text-fg-muted">
                  {candidate.confidence_pct}%
                </span>
              </button>
            )
          })}
        </div>
      )}
    </section>
  )
}
