import { Link } from 'react-router-dom'
import ListVideo from 'lucide-react/dist/esm/icons/list-video'
import Play from 'lucide-react/dist/esm/icons/play'

import type { NextEpisode, NextEpisodesResponse } from '@/features/player/types'
import { cn } from '@/shared/lib/cn'
import { EpisodeThumb } from '@/ui/EpisodeThumb'
import { StatePanel } from '@/ui/StatePanel'
import { Switch } from '@/ui/Switch'

interface NextEpisodesPanelProps {
  data?: NextEpisodesResponse
  animeId: number
  seasonNo: number
  isLoading: boolean
  autoplay: boolean
  onAutoplay: (value: boolean) => void
  /** Секунды до перехода: показываются, когда серия доиграла и включён автоплей. */
  countdown: number | null
  className?: string
}

export function NextEpisodesPanel({
  data,
  animeId,
  seasonNo,
  isLoading,
  autoplay,
  onAutoplay,
  countdown,
  className,
}: NextEpisodesPanelProps) {
  return (
    <aside className={cn('flex w-full flex-col gap-4 lg:w-[360px] lg:shrink-0', className)}>
      <header className="flex items-center justify-between gap-3">
        <h2 className="text-lead font-semibold text-fg">Следующие эпизоды</h2>
        {data && (
          <span className="font-mono text-mono-sm text-fg-dim">
            {data.current_number} / {data.total}
          </span>
        )}
      </header>

      <div className="flex flex-col gap-1 rounded-lg border border-border bg-surface px-3.5 py-3">
        <Switch checked={autoplay} onChange={onAutoplay} label="Автовоспроизведение" />
        <span className="font-mono text-mono-sm text-fg-dim">
          {countdown !== null
            ? `Следующая серия через ${countdown} сек`
            : autoplay
              ? 'Следующая серия включится сама'
              : 'Переход вручную'}
        </span>
      </div>

      {isLoading ? (
        <div className="flex flex-col gap-2.5">
          {[0, 1, 2, 3].map((i) => (
            <div key={i} className="h-[82px] w-full rounded-lg skeleton-shimmer" />
          ))}
        </div>
      ) : !data?.items.length ? (
        <StatePanel
          icon={<ListVideo size={18} aria-hidden />}
          title="Это последняя серия"
          description="Дальше в этом сезоне ничего нет."
        />
      ) : (
        <ul className="flex flex-col gap-2.5">
          {data.items.map((item) => (
            <li key={item.id}>
              <NextRow item={item} animeId={animeId} seasonNo={seasonNo} />
            </li>
          ))}
        </ul>
      )}
    </aside>
  )
}

function NextRow({
  item,
  animeId,
  seasonNo,
}: {
  item: NextEpisode
  animeId: number
  seasonNo: number
}) {
  return (
    <Link
      to={`/watch/${animeId}/s${seasonNo}/e${item.number}`}
      className={cn(
        'group flex w-full items-center gap-4 rounded-lg border border-transparent bg-surface p-3 transition-colors hover:border-border hover:bg-surface-2 focus-visible:border-border focus-visible:bg-surface-2',
        item.is_watched && 'opacity-60',
      )}
    >
      <span className="relative flex h-[58px] w-[104px] shrink-0 items-center justify-center overflow-hidden rounded bg-grad-thumb">
        <EpisodeThumb episodeId={item.id} alt="" />
        <Play
          size={16}
          className="relative text-fg/90 drop-shadow transition-transform group-hover:scale-110 group-focus-visible:scale-110"
          aria-hidden
        />
      </span>

      <span className="flex min-w-0 flex-1 flex-col gap-[7px]">
        <span className="flex items-center gap-2.5">
          <span className="font-mono text-mono-sm uppercase tracking-[0.5px] text-accent-3">
            EP {item.display_number}
          </span>
          <span className="truncate text-ui-sm text-fg">
            {item.title || `Серия ${item.display_number}`}
          </span>
        </span>

        {item.sites.length > 0 && (
          <span className="flex flex-wrap items-center gap-1.5">
            {item.sites.slice(0, 2).map((site) => (
              <span
                key={site}
                className="flex items-center gap-1.5 rounded-pill bg-surface-2 px-2.5 py-[5px]"
              >
                <span aria-hidden className="h-1.5 w-1.5 rounded-full bg-accent-3" />
                <span className="font-mono text-mono-sm text-fg-muted">{site}</span>
              </span>
            ))}
          </span>
        )}
      </span>
    </Link>
  )
}
