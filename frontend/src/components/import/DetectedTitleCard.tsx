import { Link } from 'react-router-dom'
import GitMerge from 'lucide-react/dist/esm/icons/git-merge'
import ScanLine from 'lucide-react/dist/esm/icons/scan-line'
import Sparkles from 'lucide-react/dist/esm/icons/sparkles'

import { plural } from '@/features/import/messages'
import type { ImportAnimePreview, ImportJob } from '@/features/import/types'
import { cn } from '@/shared/lib/cn'
import { PosterArt } from '@/ui/PosterArt'

interface DetectedTitleCardProps {
  job: ImportJob
  anime?: ImportAnimePreview
  /** Название из события распознавания: карточки в базе может ещё не быть. */
  fallbackTitle: string
  loading?: boolean
}

export function DetectedTitleCard({ job, anime, fallbackTitle, loading }: DetectedTitleCardProps) {
  const title = anime?.title || job.anime_title || fallbackTitle
  const recognized = Boolean(title)
  // у нового тайтла совпадения не с чем считать — процент 0 в карточке только путает
  const confidence = job.match_confidence_pct && job.match_confidence_pct > 0 ? job.match_confidence_pct : null

  const meta = [
    anime?.year ? String(anime.year) : null,
    anime?.kind_label || null,
    anime?.episodes_total
      ? `${anime.episodes_total} ${plural(anime.episodes_total, ['эпизод', 'эпизода', 'эпизодов'])}`
      : job.episodes_expected
        ? `${job.episodes_expected} ${plural(job.episodes_expected, ['эпизод', 'эпизода', 'эпизодов'])}`
        : null,
    anime?.duration_min ? `${anime.duration_min} мин` : null,
    anime?.studios?.[0] || null,
  ].filter(Boolean)

  return (
    <section className="flex w-full flex-col gap-4">
      <header className="flex items-center justify-between gap-3">
        <h2 className="text-[16px] font-semibold text-fg">Распознанный тайтл</h2>
        <span
          className={cn(
            'font-mono text-mono-sm uppercase tracking-[0.5px]',
            job.step_states.recognize === 'done' ? 'text-accent-3' : 'text-fg-dim',
          )}
        >
          {job.step_states.recognize === 'done'
            ? 'Шаг 2 · подтверждён'
            : recognized
              ? 'Шаг 2 · проверьте выбор'
              : 'Шаг 2 · идёт'}
        </span>
      </header>

      {loading && !recognized ? (
        <div className="panel flex w-full gap-5 p-5">
          <div className="h-[212px] w-[150px] shrink-0 rounded skeleton-shimmer" />
          <div className="flex flex-1 flex-col gap-3">
            <div className="h-5 w-40 rounded skeleton-shimmer" />
            <div className="h-7 w-3/4 rounded skeleton-shimmer" />
            <div className="h-4 w-1/2 rounded skeleton-shimmer" />
            <div className="h-4 w-2/3 rounded skeleton-shimmer" />
            <div className="mt-2 h-12 w-full rounded skeleton-shimmer" />
          </div>
        </div>
      ) : !recognized ? (
        <div className="panel flex w-full items-center gap-4 p-5">
          <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-pill bg-surface-2 text-fg-dim">
            <ScanLine size={20} aria-hidden />
          </span>
          <p className="text-ui-sm text-fg-muted">
            Тайтл ещё не распознан. Как только страница откроется, здесь появится карточка с
            названием, годом и числом серий.
          </p>
        </div>
      ) : (
        <article className="flex w-full flex-col gap-5 rounded-lg border border-accent bg-surface p-5 shadow-[0_8px_32px_0_rgb(var(--ah-accent)/0.16)] sm:flex-row">
          <PosterArt
            title={title}
            src={job.candidate_poster_url || anime?.poster_url}
            className="h-[212px] w-[150px] shrink-0 rounded"
            letterClassName="text-h4"
          />

          <div className="flex min-w-0 flex-1 flex-col gap-3">
            <div className="flex flex-wrap items-center gap-2">
              {confidence !== null && (
                <span className="flex items-center gap-1.5 rounded-pill bg-success/[0.12] px-2.5 py-1">
                  <Sparkles size={12} className="text-success" aria-hidden />
                  <span className="font-mono text-mono-sm uppercase tracking-[0.6px] text-success">
                    Совпадение {confidence}%
                  </span>
                </span>
              )}
              {job.detected_site && (
                <span className="flex items-center gap-1.5 rounded-pill border border-border bg-surface-2 px-2.5 py-1">
                  <span
                    className="h-1.5 w-1.5 rounded-pill"
                    style={{ backgroundColor: job.detected_site.accent_color || undefined }}
                    aria-hidden
                  />
                  <span className="font-mono text-mono-sm tracking-[0.4px] text-fg-muted">
                    {job.detected_site.name}
                  </span>
                </span>
              )}
              {job.anime_id && (
                <span className="rounded-pill border border-border bg-surface-2 px-2.5 py-1 font-mono text-mono-sm tracking-[0.4px] text-fg-muted">
                  ID {job.anime_id}
                </span>
              )}
            </div>

            <h3 className="text-h4 font-semibold text-fg">{title}</h3>

            {anime?.title_secondary && (
              <p className="font-mono text-mono text-fg-muted">{anime.title_secondary}</p>
            )}

            {meta.length > 0 && (
              <p className="font-mono text-mono-sm tracking-[0.4px] text-fg-dim">
                {meta.join(' · ')}
              </p>
            )}

            {anime?.genres?.length ? (
              <div className="flex flex-wrap items-center gap-2">
                {anime.genres.slice(0, 5).map((genre) => (
                  <span
                    key={genre.slug}
                    className="rounded border border-border bg-surface-2 px-2.5 py-1 text-mono text-fg-muted"
                  >
                    {genre.name}
                  </span>
                ))}
              </div>
            ) : null}

            {job.anime_id ? (
              <div className="flex flex-wrap items-center gap-2.5 rounded border border-accent-3/25 bg-accent-3/[0.06] p-3">
                <GitMerge size={15} className="shrink-0 text-accent-3" aria-hidden />
                <p className="min-w-0 flex-1 text-mono leading-[17px] text-fg-muted">
                  {job.target_mode === 'existing'
                    ? `Тайтл уже есть в вашей библиотеке — ${job.existing_episodes_count} ${plural(job.existing_episodes_count, ['эпизод', 'эпизода', 'эпизодов'])}. Новые серии добавятся в существующую запись.`
                    : 'Карточка тайтла заведена в библиотеке — серии привяжутся к ней.'}
                </p>
                <Link
                  to={`/anime/${job.anime_id}`}
                  className="rounded font-mono text-mono-sm text-accent-3 transition-colors hover:text-fg"
                >
                  Открыть
                </Link>
              </div>
            ) : (
              <div className="flex items-center gap-2.5 rounded border border-border bg-surface-2 p-3">
                <Sparkles size={15} className="shrink-0 text-accent-2" aria-hidden />
                <p className="min-w-0 flex-1 text-mono leading-[17px] text-fg-muted">
                  Тайтла ещё нет в библиотеке — при подтверждении будет создана новая карточка.
                </p>
              </div>
            )}
          </div>
        </article>
      )}
    </section>
  )
}
