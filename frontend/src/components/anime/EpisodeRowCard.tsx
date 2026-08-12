import { Link } from 'react-router-dom'
import Play from 'lucide-react/dist/esm/icons/play'

import type { EpisodeRow, MirrorChip } from '@/features/anime/types'
import { cn } from '@/shared/lib/cn'
import { EpisodeThumb } from '@/ui/EpisodeThumb'

/**
 * Строка серии. Один компонент на два места: широкая — на карточке тайтла,
 * compact — в боковой колонке плеера («Следующие эпизоды»).
 */
export interface EpisodeRowCardProps {
  episode: EpisodeRow
  animeId: number
  current?: boolean
  compact?: boolean
}

const ACTION_LABEL: Record<string, string> = {
  watch: 'Смотреть',
  continue: 'Продолжить',
  rewatch: 'Пересмотреть',
}

function durationLabel(sec: number | null): string {
  if (!sec) return ''
  return `${Math.round(sec / 60)} мин`
}

function airedLabel(iso: string | null): string {
  if (!iso) return ''
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return ''
  return date.toLocaleDateString('ru-RU', { day: 'numeric', month: 'long' })
}

export function EpisodeRowCard({ episode, animeId, current, compact }: EpisodeRowCardProps) {
  const href = `/watch/${animeId}/s${episode.season_no}/e${episode.number}`
  const watched = episode.progress_pct >= 95

  return (
    <Link
      to={href}
      className={cn(
        'group flex w-full items-center gap-4 rounded-lg border p-3 transition-colors',
        current
          ? 'border-accent bg-accent/12'
          : 'border-transparent bg-surface hover:border-border hover:bg-surface-2 focus-visible:border-border focus-visible:bg-surface-2',
      )}
    >
      <span
        className={cn(
          'relative flex shrink-0 items-center justify-center overflow-hidden rounded bg-grad-thumb',
          compact ? 'h-[58px] w-[104px]' : 'h-[74px] w-[132px]',
        )}
      >
        <EpisodeThumb episodeId={episode.id} alt="" />
        <Play
          size={compact ? 16 : 18}
          className="relative text-fg/90 drop-shadow transition-transform group-hover:scale-110 group-focus-visible:scale-110"
          aria-hidden
        />
        {episode.progress_pct > 0 && (
          <span className="absolute inset-x-0 bottom-0 h-[3px] bg-veil/20">
            <span
              className="block h-full bg-accent-3"
              style={{ width: `${Math.min(100, episode.progress_pct)}%` }}
            />
          </span>
        )}
      </span>

      <span className="flex min-w-0 flex-1 flex-col gap-[7px]">
        <span className="flex flex-wrap items-center gap-2.5">
          <span
            className={cn(
              'font-mono text-mono-sm uppercase tracking-[0.5px]',
              current ? 'text-accent-2' : watched ? 'text-fg-dim' : 'text-accent-3',
            )}
          >
            EP {episode.display_number}
          </span>
          <span
            className={cn(
              'truncate',
              compact ? 'text-ui-sm' : 'text-ui',
              current || !watched ? 'text-fg' : 'text-fg-muted',
            )}
          >
            {episode.title || `Серия ${episode.display_number}`}
          </span>
        </span>

        {episode.mirrors.length > 0 && (
          <span className="flex flex-wrap items-center gap-1.5">
            {episode.mirrors.slice(0, compact ? 2 : 3).map((mirror) => (
              <MirrorPill key={mirror.id} mirror={mirror} />
            ))}
            {episode.mirrors_more > 0 && (
              <span className="rounded-pill bg-surface-2 px-2.5 py-[5px] font-mono text-mono-sm text-fg-dim">
                +{episode.mirrors_more} ещё
              </span>
            )}
          </span>
        )}
      </span>

      {!compact && (
        <>
          <span className="hidden shrink-0 flex-col items-end gap-1.5 sm:flex">
            <span className="font-mono text-mono-sm text-fg-dim">
              {durationLabel(episode.duration_sec)}
            </span>
            <span className="font-mono text-mono-sm text-fg-dim">
              {airedLabel(episode.aired_at)}
            </span>
          </span>

          <span
            className={cn(
              'hidden shrink-0 items-center gap-1.5 rounded px-3.5 py-2 text-ui-sm font-medium md:inline-flex',
              episode.action === 'continue' || current
                ? 'bg-accent text-fg-on-accent'
                : 'bg-surface-2 text-fg',
            )}
          >
            <Play size={13} aria-hidden />
            {ACTION_LABEL[episode.action] ?? 'Смотреть'}
          </span>
        </>
      )}
    </Link>
  )
}

function MirrorPill({ mirror }: { mirror: MirrorChip }) {
  return (
    <span className="flex items-center gap-1.5 rounded-pill bg-surface-2 px-2.5 py-[5px]">
      <span
        aria-hidden
        className="h-1.5 w-1.5 rounded-full"
        style={{ backgroundColor: mirror.is_playable ? mirror.accent_color : undefined }}
      />
      <span className="font-mono text-mono-sm text-fg-muted">{mirror.site_name}</span>
    </span>
  )
}
