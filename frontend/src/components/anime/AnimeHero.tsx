import { Link } from 'react-router-dom'
import Bookmark from 'lucide-react/dist/esm/icons/bookmark'
import Check from 'lucide-react/dist/esm/icons/check'
import History from 'lucide-react/dist/esm/icons/history'
import Layers from 'lucide-react/dist/esm/icons/layers'
import Play from 'lucide-react/dist/esm/icons/play'
import Plus from 'lucide-react/dist/esm/icons/plus'
import Star from 'lucide-react/dist/esm/icons/star'

import type { AnimeDetail } from '@/features/anime/types'
import { cn } from '@/shared/lib/cn'
import { formatInt, formatScore, plural } from '@/shared/lib/ruFormat'
import { Button, ButtonLink } from '@/ui/Button'
import { PosterArt } from '@/ui/PosterArt'

interface AnimeHeroProps {
  anime: AnimeDetail
  onAddToList: () => void
  addPending: boolean
  authed: boolean
}

/** Тон плашки статуса: онгоинг зелёный, вышедшее нейтральное, анонс фиолетовый. */
const STATUS_TONE: Record<string, string> = {
  ongoing: 'bg-success/12 text-success',
  released: 'bg-veil/10 text-fg-muted',
  announced: 'bg-accent/16 text-accent-2',
}

function mmss(sec: number): string {
  const m = Math.floor(sec / 60)
  const s = Math.floor(sec % 60)
  return `${m}:${String(s).padStart(2, '0')}`
}

export function AnimeHero({ anime, onAddToList, addPending, authed }: AnimeHeroProps) {
  const cont = anime.user?.continue ?? null
  const inList = Boolean(anime.user?.list_status)

  const facts = [
    anime.year,
    anime.kind_label,
    anime.episodes_total ? `${anime.episodes_total} эп` : '',
    anime.duration_min ? `${anime.duration_min} мин` : '',
  ]
    .filter(Boolean)
    .join(' · ')

  const watchHref = cont
    ? `/watch/${anime.id}/s${cont.season_no}/e${cont.number}`
    : `/watch/${anime.id}/s1/e1`

  return (
    <section className="relative flex w-full flex-col justify-center overflow-hidden py-12 lg:min-h-[640px] lg:py-0">
      <div className="absolute inset-0 bg-grad-poster opacity-60" />
      <div className="absolute inset-0 bg-grad-hero-scrim" />

      <div className="page-shell relative flex flex-col gap-9 lg:flex-row lg:gap-11">
        <div className="flex w-[268px] max-w-full shrink-0 flex-col gap-3">
          <PosterArt
            title={anime.title}
            src={anime.poster_url}
            loading="eager"
            className="aspect-[268/382] w-full rounded-lg border border-border shadow-poster"
            letterClassName="text-display"
          />
          {anime.poster_source_label && (
            <p className="flex items-center justify-center gap-1.5 font-mono text-mono-sm text-fg-dim">
              <Layers size={12} aria-hidden />
              {anime.poster_source_label}
            </p>
          )}
        </div>

        <div className="flex min-w-0 flex-col gap-[18px]">
          <nav className="flex flex-wrap items-center gap-2 font-mono text-mono-sm text-fg-dim">
            <Link to="/catalog" className="transition-colors hover:text-fg">
              Каталог
            </Link>
            {anime.primary_genre && (
              <>
                <span aria-hidden>/</span>
                <Link
                  to={`/catalog?genres=${anime.primary_genre.slug}`}
                  className="transition-colors hover:text-fg"
                >
                  {anime.primary_genre.name}
                </Link>
              </>
            )}
            <span aria-hidden>/</span>
            <span className="text-fg-muted">{anime.title_romaji || anime.title}</span>
          </nav>

          <div className="flex flex-col gap-2">
            <h1 className="max-w-[760px] text-title lg:text-title-xl font-bold text-fg">
              {anime.title}
            </h1>
            {anime.title_secondary && (
              <p className="font-mono text-mono text-fg-dim">{anime.title_secondary}</p>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-3.5">
            {anime.rating_score !== null && (
              <span className="flex items-center gap-1.5">
                <Star size={15} className="text-accent-3" aria-hidden />
                <span className="text-lead font-semibold text-fg">
                  {formatScore(anime.rating_score)}
                </span>
                {anime.rating_votes > 0 && (
                  <span className="font-mono text-mono-sm text-fg-dim">
                    {formatInt(anime.rating_votes)}{' '}
                    {plural(anime.rating_votes, 'оценка', 'оценки', 'оценок')}
                  </span>
                )}
              </span>
            )}
            <span aria-hidden className="h-3.5 w-px bg-border" />
            <span className="font-mono text-mono text-fg-muted">{facts}</span>
            {anime.airing_label && (
              <>
                <span aria-hidden className="h-3.5 w-px bg-border" />
                <span
                  className={cn(
                    'flex items-center gap-1.5 rounded-pill px-2.5 py-1',
                    STATUS_TONE[anime.status] ?? 'bg-veil/10 text-fg-muted',
                  )}
                >
                  <span className="h-1.5 w-1.5 rounded-full bg-current" aria-hidden />
                  <span className="font-mono text-mono-sm uppercase tracking-[0.4px]">
                    {anime.airing_label}
                  </span>
                </span>
              </>
            )}
          </div>

          {anime.genres.length > 0 && (
            <ul className="flex flex-wrap items-center gap-2">
              {anime.genres.map((genre) => (
                <li key={genre.slug}>
                  <Link
                    to={`/catalog?genres=${genre.slug}`}
                    className="block rounded-pill border border-border px-3 py-[5px] font-mono text-mono text-fg-muted transition-colors hover:border-fg-dim hover:text-fg"
                  >
                    {genre.name}
                  </Link>
                </li>
              ))}
            </ul>
          )}

          {anime.description && (
            <p className="max-w-[700px] text-body text-fg-muted">{anime.description}</p>
          )}

          <div className="flex flex-col gap-3 pt-2">
            <div className="flex flex-wrap items-center gap-3">
              <ButtonLink to={watchHref} leftIcon={<Play size={16} />}>
                {cont ? `Продолжить · Серия ${cont.number}` : 'Смотреть · Серия 1'}
              </ButtonLink>
              {authed && (
                <Button
                  variant="ghost"
                  onClick={onAddToList}
                  loading={addPending}
                  leftIcon={inList ? <Check size={15} /> : <Plus size={15} />}
                >
                  {inList ? 'В списке' : 'В мой список'}
                </Button>
              )}
              <ButtonLink to="/import" variant="ghost" leftIcon={<Bookmark size={15} />}>
                Добавить источник
              </ButtonLink>
            </div>

            {cont && cont.position_sec > 0 && (
              <p className="flex items-center gap-2.5 font-mono text-mono-sm text-fg-dim">
                <History size={13} aria-hidden />
                Вы остановились на {mmss(cont.position_sec)}
                {cont.site_name && ` — источник ${cont.site_name}`}
                {cont.audio_label && `, озвучка ${cont.audio_label}`}
              </p>
            )}
          </div>
        </div>
      </div>
    </section>
  )
}
