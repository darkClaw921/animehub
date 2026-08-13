import { Link } from 'react-router-dom'
import Layers from 'lucide-react/dist/esm/icons/layers'
import Star from 'lucide-react/dist/esm/icons/star'

import type { AnimeCardData } from '@/features/catalog/types'
import { cn } from '@/shared/lib/cn'
import { formatScore, sourcesLabel } from '@/shared/lib/ruFormat'
import { PosterArt } from '@/ui/PosterArt'

/** Карточка тайтла для сеток каталога и блока «Похожие тайтлы». */
export interface AnimeCardProps {
  item: AnimeCardData
  className?: string
}

export function AnimeCard({ item, className }: AnimeCardProps) {
  const meta = [item.year, item.kind_label, item.episodes_total ? `${item.episodes_total} эп` : '']
    .filter(Boolean)
    .join(' · ')

  return (
    <Link
      to={`/anime/${item.slug || item.id}`}
      className={cn('group flex flex-col gap-2.5', className)}
    >
      <div className="relative flex aspect-[5/7] w-full flex-col justify-between overflow-hidden rounded-lg border border-border bg-grad-poster p-2.5">
        <PosterArt
          title={item.title}
          src={item.poster_url}
          className="absolute inset-0 h-full w-full transition-transform duration-300 group-hover:scale-[1.03] group-focus-visible:scale-[1.03]"
          letterClassName="text-title"
        />

        <div className="relative flex items-start justify-between gap-2">
          {item.sources_count > 0 && (
            <span className="flex items-center gap-1 rounded-pill bg-scrim/80 px-2 py-1 font-mono text-mono-xs text-fg">
              <Layers size={10} aria-hidden />
              {sourcesLabel(item.sources_count)}
            </span>
          )}
          {item.rating_score !== null && (
            <span className="flex items-center gap-1 rounded-pill bg-scrim/80 px-2 py-1 font-mono text-mono-xs text-fg">
              <Star size={10} className="text-accent-3" aria-hidden />
              {formatScore(item.rating_score)}
            </span>
          )}
        </div>

        {item.is_complete && (
          <div className="relative h-[3px] w-full rounded-pill bg-veil/20">
            <div className="h-full w-full rounded-pill bg-accent-3" />
          </div>
        )}
      </div>

      <p className="text-card font-semibold text-fg transition-colors group-hover:text-accent-3 group-focus-visible:text-accent-3">
        {item.title}
      </p>
      <p className="font-mono text-mono-sm tracking-[0.3px] text-fg-dim">{meta}</p>
    </Link>
  )
}

export default AnimeCard
