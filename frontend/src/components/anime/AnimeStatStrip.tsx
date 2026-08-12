import type { AnimeMetrics } from '@/features/anime/types'
import { cn } from '@/shared/lib/cn'
import { plural } from '@/shared/lib/ruFormat'

/** Четыре плитки под описанием: собрано, источники, дорожки, прогресс. */
export function AnimeStatStrip({ metrics }: { metrics: AnimeMetrics }) {
  const sourcesCaption = [
    metrics.sources_active > 0 ? `${metrics.sources_active} активных` : '',
    metrics.sources_error > 0 ? `${metrics.sources_error} с ошибкой` : '',
  ]
    .filter(Boolean)
    .join(' · ')

  const tracksCaption = [
    `${metrics.audio_tracks} ${plural(metrics.audio_tracks, 'озвучка', 'озвучки', 'озвучек')}`,
    `${metrics.sub_tracks} ${plural(metrics.sub_tracks, 'саб-трек', 'саб-трека', 'саб-треков')}`,
  ].join(' · ')

  const hours = Math.round(metrics.remaining_minutes / 60)
  const progressCaption = [
    `${metrics.episodes_watched} из ${metrics.episodes_collected} серий`,
    metrics.remaining_minutes > 0
      ? hours > 0
        ? `осталось ${hours} ч`
        : `осталось ${metrics.remaining_minutes} мин`
      : '',
  ]
    .filter(Boolean)
    .join(' · ')

  return (
    <section className="grid w-full grid-cols-1 gap-px overflow-hidden rounded-lg border border-border bg-border sm:grid-cols-2 xl:grid-cols-4">
      <Cell
        label="Эпизодов собрано"
        value={String(metrics.episodes_collected)}
        caption={
          metrics.episodes_announced
            ? `из ${metrics.episodes_announced} анонсированных`
            : 'сезон ещё выходит'
        }
      />
      <Cell
        label="Подключено источников"
        value={String(metrics.sources_total)}
        caption={sourcesCaption || 'нет активных'}
      />
      <Cell
        label="Озвучек и сабов"
        value={String(metrics.audio_tracks + metrics.sub_tracks)}
        caption={tracksCaption}
      />
      <Cell
        label="Прогресс просмотра"
        value={`${metrics.progress_pct}%`}
        valueAccent
        caption={progressCaption}
        progress={metrics.progress_pct}
      />
    </section>
  )
}

interface CellProps {
  label: string
  value: string
  caption: string
  valueAccent?: boolean
  progress?: number
}

function Cell({ label, value, caption, valueAccent, progress }: CellProps) {
  return (
    <div className="flex min-h-[156px] flex-col gap-[9px] bg-surface px-7 py-[26px]">
      <span className="kicker tracking-[1px]">{label}</span>
      <span
        className={cn(
          'font-semibold tabular-nums text-stat-lg',
          valueAccent ? 'text-accent-3' : 'text-fg',
        )}
      >
        {value}
      </span>
      {progress !== undefined && (
        <div className="h-1 w-full overflow-hidden rounded-pill bg-veil/10">
          <div
            className="h-full rounded-pill bg-accent-3"
            style={{ width: `${Math.min(100, Math.max(0, progress))}%` }}
          />
        </div>
      )}
      <span className="font-mono text-mono-sm text-fg-dim">{caption}</span>
    </div>
  )
}
