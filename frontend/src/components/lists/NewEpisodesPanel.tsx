import { Link } from 'react-router-dom'
import Check from 'lucide-react/dist/esm/icons/check'
import Play from 'lucide-react/dist/esm/icons/play'

import { CountBadge, SectionHead, Skeleton } from '@/components/lists/Blocks'
import { SourceChipRow } from '@/components/lists/SourceChips'
import { watchPath } from '@/features/lists/format'
import type { NewEpisodeItem } from '@/features/lists/types'
import { Spinner } from '@/ui/Button'
import { EpisodeThumb } from '@/ui/EpisodeThumb'
import { ErrorPanel } from '@/ui/StatePanel'

interface NewEpisodesPanelProps {
  title: string
  items: NewEpisodeItem[]
  badgeLabel?: string
  hint?: string
  emptyText?: string
  onMarkAll?: () => void
  marking?: boolean
  isLoading?: boolean
  error?: unknown
  onRetry?: () => void
  headingSize?: 'md' | 'lg'
}

/** «Новые серии в ваших тайтлах» и «Вышло, пока вас не было» — одна и та же лента. */
export function NewEpisodesPanel({
  title,
  items,
  badgeLabel,
  hint,
  emptyText = 'Новых серий пока нет — как только источники их выложат, они появятся здесь.',
  onMarkAll,
  marking,
  isLoading,
  error,
  onRetry,
  headingSize = 'md',
}: NewEpisodesPanelProps) {
  return (
    <section className="flex w-full flex-col gap-3.5">
      <SectionHead
        title={title}
        size={headingSize}
        badge={badgeLabel && items.length ? <CountBadge>{badgeLabel}</CountBadge> : undefined}
        action={
          onMarkAll && items.length ? (
            <button
              type="button"
              onClick={onMarkAll}
              disabled={marking}
              className="flex items-center gap-1.5 font-mono text-mono-sm text-fg-muted transition-colors hover:text-fg disabled:opacity-45"
            >
              {marking ? <Spinner className="h-3 w-3" /> : <Check size={13} aria-hidden />}
              Отметить всё просмотренным
            </button>
          ) : undefined
        }
      />

      {error ? (
        <ErrorPanel error={error} title="Не удалось получить новые серии" onRetry={onRetry} />
      ) : isLoading ? (
        <div className="flex flex-col gap-2.5">
          {Array.from({ length: 3 }).map((_, index) => (
            <Skeleton key={index} className="h-[98px] w-full rounded-lg" />
          ))}
        </div>
      ) : items.length ? (
        <ul className="flex flex-col gap-2.5">
          {items.map((item) => (
            <li key={item.episode_id}>
              <EpisodeRow item={item} />
            </li>
          ))}
        </ul>
      ) : (
        <p className="rounded-lg border border-dashed border-border px-4 py-8 text-center text-ui-sm text-fg-muted">
          {emptyText}
        </p>
      )}

      {hint && items.length > 0 && (
        <p className="text-mono leading-[18px] text-fg-dim">{hint}</p>
      )}
    </section>
  )
}

function EpisodeRow({ item }: { item: NewEpisodeItem }) {
  const to = watchPath(item.anime_id, item.episode_number)

  return (
    <article className="flex flex-wrap items-center gap-4 rounded-lg border border-border bg-surface p-3 transition-colors hover:border-fg-dim">
      <Link
        to={to}
        tabIndex={-1}
        aria-hidden
        className="relative hidden h-[74px] w-[132px] shrink-0 items-center justify-center overflow-hidden rounded bg-grad-thumb sm:flex"
      >
        <EpisodeThumb episodeId={item.episode_id} alt="" />
        <Play size={18} className="relative text-fg/90 drop-shadow" aria-hidden />
      </Link>

      <div className="flex min-w-[200px] flex-1 flex-col gap-[7px]">
        <div className="flex flex-wrap items-center gap-2.5">
          <span className="font-mono text-mono-sm tracking-[0.6px] text-accent-3">
            {item.episode_label}
          </span>
          <Link
            to={to}
            className="line-clamp-1 text-card font-semibold text-fg transition-colors hover:text-accent-2"
          >
            {item.headline}
          </Link>
        </div>
        <SourceChipRow sites={item.sites} />
      </div>

      <div className="flex shrink-0 flex-col items-end gap-1.5">
        <span className="font-mono text-mono-sm text-fg-dim">{item.duration_label}</span>
        <span className="font-mono text-mono-sm text-fg-dim">{item.when_label}</span>
      </div>

      <Link
        to={to}
        className="flex shrink-0 items-center gap-1.5 rounded border border-border bg-surface-2 px-3.5 py-2.5 text-ui-sm font-medium text-fg transition-colors hover:border-fg-dim"
      >
        <Play size={13} aria-hidden />
        Смотреть
      </Link>
    </article>
  )
}
