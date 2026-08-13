import { Link } from 'react-router-dom'
import Play from 'lucide-react/dist/esm/icons/play'

import { Skeleton } from '@/components/lists/Blocks'
import { SourceChip } from '@/components/lists/SourceChips'
import { watchPath } from '@/features/lists/format'
import type { ContinueItem } from '@/features/lists/types'
import { EpisodeThumb } from '@/ui/EpisodeThumb'

/** Компактная карточка «Продолжить просмотр»: превью с прогрессом, название, источник. */
export function ContinueCard({ item }: { item: ContinueItem }) {
  return (
    <Link
      to={watchPath(item.anime_id, item.episode_number)}
      className="group flex flex-col gap-3 rounded-lg"
      aria-label={`${item.title}, ${item.short_label}`}
    >
      <div className="relative flex h-[164px] w-full flex-col justify-between overflow-hidden rounded-lg border border-border bg-grad-thumb p-2.5 transition-colors group-hover:border-accent group-focus-visible:border-accent">
        <EpisodeThumb episodeId={item.episode_id} alt="" />
        <div className="relative flex items-start justify-between">
          <span className="rounded-pill bg-scrim/85 px-2 py-1 font-mono text-mono-xs tracking-[0.3px] text-fg">
            {item.short_label}
          </span>
          <span className="flex h-[34px] w-[34px] items-center justify-center rounded-pill border border-veil/20 bg-scrim/85 text-fg transition-colors group-hover:bg-accent group-focus-visible:bg-accent">
            <Play size={14} aria-hidden />
          </span>
        </div>

        <div className="relative flex flex-col gap-2">
          {item.remaining_label && (
            <span className="w-fit rounded-pill bg-scrim/85 px-2 py-1 font-mono text-mono-xs text-fg/70">
              {item.remaining_label}
            </span>
          )}
          <span className="block h-[3px] w-full overflow-hidden rounded-pill bg-veil/20">
            <span
              className="block h-full rounded-pill bg-accent-3"
              style={{ width: `${Math.min(100, Math.max(2, item.percent))}%` }}
            />
          </span>
        </div>
      </div>

      <span className="line-clamp-2 text-body font-semibold text-fg">{item.title}</span>

      <span className="flex flex-wrap items-center gap-2">
        {item.source_label && (
          <SourceChip label={item.source_label} color={item.site?.accent_color} />
        )}
        <span className="font-mono text-mono-sm text-fg-dim">{item.when_label}</span>
      </span>
    </Link>
  )
}

export function ContinueCardSkeleton() {
  return (
    <div className="flex flex-col gap-3">
      <Skeleton className="h-[164px] w-full rounded-lg" />
      <Skeleton className="h-4 w-3/4" />
      <Skeleton className="h-6 w-1/2 rounded-pill" />
    </div>
  )
}
