import type { ReactNode } from 'react'
import { useMemo } from 'react'

import { SCORE_MAX, SCORE_MIN, sidebarActiveCount } from '@/features/catalog/params'
import type { CatalogFilters, FacetsResponse, FiltersResponse } from '@/features/catalog/types'
import { cn } from '@/shared/lib/cn'
import { formatInt, formatScore } from '@/shared/lib/ruFormat'
import { Checkbox } from '@/ui/Checkbox'
import { RangeSlider } from '@/ui/RangeSlider'
import { Switch } from '@/ui/Switch'

interface CatalogSidebarProps {
  filters: CatalogFilters
  reference?: FiltersResponse
  facets?: FacetsResponse
  loading?: boolean
  /** Значение ползунка до задержки — состоянием владеет страница. */
  score: [number, number]
  onScoreChange: (value: [number, number]) => void
  onChange: (patch: Partial<CatalogFilters>) => void
  className?: string
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="flex w-full flex-col gap-[11px]">
      <p className="font-mono text-mono-xs uppercase tracking-[1.2px] text-fg-dim">{title}</p>
      {children}
    </div>
  )
}

function useCounts(facets: FacetsResponse | undefined, dimension: string): Map<string, number> {
  return useMemo(() => {
    const map = new Map<string, number>()
    for (const item of facets?.facets[dimension] ?? []) map.set(item.code, item.count)
    return map
  }, [facets, dimension])
}

function toggle(values: string[], code: string): string[] {
  return values.includes(code) ? values.filter((value) => value !== code) : [...values, code]
}

export function CatalogSidebar({
  filters,
  reference,
  facets,
  loading = false,
  score,
  onScoreChange,
  onChange,
  className,
}: CatalogSidebarProps) {
  const bucketCounts = useCounts(facets, 'sources_bucket')
  const kindCounts = useCounts(facets, 'kind')
  const audioCounts = useCounts(facets, 'audio')

  const buckets = reference?.sources_buckets ?? []
  const activeCount = sidebarActiveCount(filters, buckets)
  const scoreActive = filters.scoreMin !== null || filters.scoreMax !== null

  return (
    <aside
      className={cn(
        'flex h-fit w-full flex-col rounded-lg border border-border bg-surface',
        className,
      )}
    >
      <div className="flex items-center justify-between border-b border-border px-4 py-3.5">
        <h2 className="text-ui font-semibold text-fg">Точная настройка</h2>
        {activeCount > 0 && (
          <span className="font-mono text-mono-sm text-accent-3">{activeCount}</span>
        )}
      </div>

      {loading ? (
        <div className="flex flex-col gap-5 p-4">
          {[0, 1, 2, 3].map((index) => (
            <div key={index} className="flex flex-col gap-2.5">
              <div className="h-3 w-32 rounded skeleton-shimmer" />
              <div className="h-4 w-full rounded skeleton-shimmer" />
              <div className="h-4 w-full rounded skeleton-shimmer" />
              <div className="h-4 w-2/3 rounded skeleton-shimmer" />
            </div>
          ))}
        </div>
      ) : (
        <div className="flex flex-col gap-[22px] p-4">
          <Section title="Количество источников">
            {buckets.map((bucket) => {
              // порог один: выбрав «3 — 4», автоматически попадаешь и в «5 и больше»
              const checked =
                filters.minSources !== null && bucket.min_sources >= filters.minSources
              return (
                <Checkbox
                  key={bucket.code}
                  checked={checked}
                  onChange={() =>
                    onChange({
                      minSources:
                        filters.minSources === bucket.min_sources ? null : bucket.min_sources,
                    })
                  }
                  label={bucket.label}
                  hint={formatInt(bucketCounts.get(bucket.code) ?? 0)}
                />
              )
            })}
          </Section>

          <Section title="Тип">
            {(reference?.kinds ?? []).map((kind) => (
              <Checkbox
                key={kind.code}
                checked={filters.kind.includes(kind.code)}
                onChange={() => onChange({ kind: toggle(filters.kind, kind.code) })}
                label={kind.label}
                hint={formatInt(kindCounts.get(kind.code) ?? 0)}
              />
            ))}
          </Section>

          <Section title="Озвучка и субтитры">
            {(reference?.audio ?? []).map((audio) => (
              // выбор один: бэкенд принимает единственное значение audio
              <Checkbox
                key={audio.code}
                checked={filters.audio === audio.code}
                onChange={() =>
                  onChange({ audio: filters.audio === audio.code ? '' : audio.code })
                }
                label={audio.label}
                hint={formatInt(audioCounts.get(audio.code) ?? 0)}
              />
            ))}
          </Section>

          <Section title="Качество">
            <div className="flex w-full gap-1.5">
              {(reference?.qualities ?? []).map((quality) => {
                const checked = filters.quality.includes(quality.code)
                return (
                  <button
                    key={quality.code}
                    type="button"
                    aria-pressed={checked}
                    onClick={() => onChange({ quality: toggle(filters.quality, quality.code) })}
                    className={cn(
                      'flex-1 rounded border py-[7px] text-center font-mono text-mono-sm transition-colors',
                      checked
                        ? 'border-accent/60 bg-chip-violet text-fg'
                        : 'border-border bg-surface-2 text-fg-dim hover:text-fg',
                    )}
                  >
                    {quality.label}
                  </button>
                )
              })}
            </div>
          </Section>

          <Section title="Рейтинг">
            <div className="flex w-full items-center gap-1.5">
              <span
                className={cn(
                  'font-mono text-mono',
                  scoreActive ? 'text-fg' : 'text-fg-muted',
                )}
              >
                от {formatScore(score[0])} до {formatScore(score[1])}
              </span>
              <span className="font-mono text-mono-sm text-fg-dim">/ 10</span>
              {scoreActive && (
                <button
                  type="button"
                  onClick={() => {
                    onScoreChange([SCORE_MIN, SCORE_MAX])
                    onChange({ scoreMin: null, scoreMax: null })
                  }}
                  className="ml-auto font-mono text-mono-sm text-accent-3 hover:opacity-80"
                >
                  сбросить
                </button>
              )}
            </div>
            <RangeSlider
              min={SCORE_MIN}
              max={SCORE_MAX}
              step={0.1}
              value={score}
              onChange={onScoreChange}
              labelMin="Оценка от"
              labelMax="Оценка до"
            />
          </Section>

          <div className="border-t border-border pt-3">
            <Switch
              checked={filters.completeOnly}
              onChange={(checked) => onChange({ completeOnly: checked })}
              label="Только полные коллекции"
            />
          </div>
        </div>
      )}
    </aside>
  )
}
