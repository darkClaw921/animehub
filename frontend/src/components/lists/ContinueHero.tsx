import { Link } from 'react-router-dom'
import Play from 'lucide-react/dist/esm/icons/play'

import { Skeleton } from '@/components/lists/Blocks'
import { SourceChip } from '@/components/lists/SourceChips'
import { animePath, watchPath } from '@/features/lists/format'
import type { ContinueItem } from '@/features/lists/types'
import { ButtonLink } from '@/ui/Button'
import { EpisodeThumb } from '@/ui/EpisodeThumb'

/** Крупная карточка «Продолжить просмотр» на персональной главной. */
export function ContinueHero({ item }: { item: ContinueItem }) {
  const resumeTo = watchPath(item.anime_id, item.episode_number)

  return (
    <article className="flex min-h-[268px] w-full flex-col overflow-hidden rounded-lg border border-border bg-surface md:flex-row">
      <Link
        to={resumeTo}
        tabIndex={-1}
        aria-hidden
        className="relative flex h-[168px] shrink-0 flex-col justify-end overflow-hidden bg-grad-poster p-3 md:h-auto md:w-[360px]"
      >
        <EpisodeThumb episodeId={item.episode_id} alt="" />
        {item.stopped_label && (
          <span className="relative flex w-fit items-center gap-1.5 rounded-pill bg-scrim/85 px-2.5 py-[5px]">
            <Play size={11} className="text-accent-3" aria-hidden />
            <span className="font-mono text-mono-xs text-fg">{item.stopped_label}</span>
          </span>
        )}
      </Link>

      <div className="flex flex-1 flex-col justify-center gap-[18px] p-6">
        <div className="flex flex-col gap-2.5">
          <span className="font-mono text-mono-xs uppercase tracking-[1.2px] text-accent-3">
            Продолжить просмотр
          </span>
          <h2 className="text-h4 font-semibold tracking-[-0.5px]">
            <Link to={animePath(item.slug)} className="transition-colors hover:text-accent-2">
              {item.title}
            </Link>
          </h2>
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-mono text-mono text-fg-muted">{item.episode_label}</span>
            {item.source_label && (
              <SourceChip label={item.source_label} color={item.site?.accent_color} />
            )}
          </div>
        </div>

        <div className="flex flex-col gap-2">
          <span className="block h-[5px] w-full overflow-hidden rounded-pill bg-veil/12">
            <span
              className="block h-full rounded-pill bg-accent-3"
              style={{ width: `${Math.min(100, Math.max(2, item.percent))}%` }}
            />
          </span>
          <div className="flex items-center justify-between gap-3">
            <span className="font-mono text-mono-sm text-fg-muted">{item.remaining_label}</span>
            <span className="font-mono text-mono-sm text-fg-dim">{item.percent_label}</span>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <ButtonLink to={resumeTo} leftIcon={<Play size={15} />}>
            {item.resume_label}
          </ButtonLink>
          <ButtonLink to={`${animePath(item.slug)}#sources`} variant="ghost">
            Сменить источник
          </ButtonLink>
        </div>
      </div>
    </article>
  )
}

export function ContinueHeroSkeleton() {
  return (
    <div className="flex min-h-[268px] w-full flex-col overflow-hidden rounded-lg border border-border bg-surface md:flex-row">
      <Skeleton className="h-[168px] shrink-0 rounded-none md:h-auto md:w-[360px]" />
      <div className="flex flex-1 flex-col justify-center gap-4 p-6">
        <Skeleton className="h-3 w-40" />
        <Skeleton className="h-7 w-2/3" />
        <Skeleton className="h-4 w-1/2" />
        <Skeleton className="h-[5px] w-full rounded-pill" />
        <Skeleton className="h-11 w-72 max-w-full" />
      </div>
    </div>
  )
}
