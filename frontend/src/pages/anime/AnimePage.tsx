import { useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import ArrowRight from 'lucide-react/dist/esm/icons/arrow-right'

import { AnimeCard } from '@/components/anime/AnimeCard'
import { AnimeHero } from '@/components/anime/AnimeHero'
import { AnimeSourcesTable } from '@/components/anime/AnimeSourcesTable'
import { AnimeStatStrip } from '@/components/anime/AnimeStatStrip'
import { EpisodesSection } from '@/components/anime/EpisodesSection'
import { PageShell } from '@/components/layout/PageShell'
import {
  useAnimeDetail,
  useAnimeEpisodes,
  useAnimeSeasons,
  useAnimeSimilar,
  useAnimeSources,
} from '@/features/anime/queries'
import type { EpisodeSort } from '@/features/anime/types'
import { useMe } from '@/features/auth/useAuth'
import { useUpsertListEntry } from '@/features/lists/mutations'
import { ApiError } from '@/shared/api/client'
import { ErrorPanel } from '@/ui/StatePanel'

const COLLAPSED = 12
const EXPANDED = 100

/** Код таба «season:1» / «category:movie» → параметры запроса серий. */
function parseTab(code: string): { season: number | null; category: string } {
  if (code.startsWith('season:')) return { season: Number(code.slice(7)), category: 'regular' }
  if (code.startsWith('category:')) return { season: null, category: code.slice(9) }
  return { season: null, category: 'regular' }
}

export default function AnimePage() {
  const { animeId = '' } = useParams()
  const { data: me } = useMe()

  const [tab, setTab] = useState('')
  const [sort, setSort] = useState<EpisodeSort>('number')
  const [expanded, setExpanded] = useState(false)
  const [page, setPage] = useState(1)

  const detail = useAnimeDetail(animeId)
  const seasons = useAnimeSeasons(animeId)
  const sources = useAnimeSources(animeId)
  const similar = useAnimeSimilar(animeId)

  const tabs = seasons.data?.tabs ?? []
  const activeTab = tab || tabs[0]?.code || ''
  const selection = useMemo(() => parseTab(activeTab), [activeTab])

  const episodes = useAnimeEpisodes(animeId, {
    ...selection,
    sort,
    page,
    per_page: expanded ? EXPANDED : COLLAPSED,
  })

  const upsert = useUpsertListEntry()

  if (detail.isLoading) return <AnimeSkeleton />

  if (detail.error || !detail.data) {
    const notFound = detail.error instanceof ApiError && detail.error.status === 404
    return (
      <PageShell withFooter>
        <div className="page-shell py-20">
          <ErrorPanel
            error={detail.error}
            onRetry={notFound ? undefined : () => detail.refetch()}
            title={notFound ? 'Такого тайтла нет' : 'Тайтл не загрузился'}
          />
        </div>
      </PageShell>
    )
  }

  const anime = detail.data

  return (
    <PageShell withFooter withStreaks={false}>
      <AnimeHero
        anime={anime}
        authed={Boolean(me)}
        addPending={upsert.isPending}
        onAddToList={() =>
          upsert.mutate({
            animeId: anime.id,
            patch: { status: anime.user?.list_status ? 'watching' : 'planned' },
          })
        }
      />

      <div className="page-shell flex flex-col gap-[52px] pb-20 pt-[52px]">
        <AnimeStatStrip metrics={anime.metrics} />

        <AnimeSourcesTable
          data={sources.data}
          isLoading={sources.isLoading}
          isFetching={sources.isFetching}
          error={sources.error}
          onRefresh={() => sources.refetch()}
        />

        <EpisodesSection
          animeId={anime.id}
          subtitle={seasons.data?.subtitle ?? ''}
          tabs={tabs}
          activeTab={activeTab}
          onTab={(code) => {
            setTab(code)
            setPage(1)
            setExpanded(false)
          }}
          sort={sort}
          onSort={() => {
            setSort((prev) => (prev === 'number' ? '-number' : 'number'))
            setPage(1)
          }}
          expanded={expanded}
          onExpand={() => {
            setExpanded(true)
            setPage(1)
          }}
          page={episodes.data}
          isLoading={episodes.isLoading}
          isFetching={episodes.isFetching}
          error={episodes.error}
          onRetry={() => episodes.refetch()}
          onPage={setPage}
        />

        {similar.data && similar.data.items.length > 0 && (
          <section className="flex w-full flex-col gap-5">
            <header className="flex flex-wrap items-center justify-between gap-4">
              <div className="flex flex-col gap-1.5">
                <h2 className="text-h4 font-semibold text-fg">Похожие тайтлы</h2>
                <p className="text-ui text-fg-muted">{similar.data.subtitle}</p>
              </div>
              <Link
                to="/catalog"
                className="flex items-center gap-1.5 font-mono text-mono-sm text-accent-3 transition-opacity hover:opacity-80"
              >
                Смотреть все
                <ArrowRight size={13} aria-hidden />
              </Link>
            </header>

            <div className="grid grid-cols-2 gap-5 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-6">
              {similar.data.items.map((item) => (
                <AnimeCard key={item.id} item={item} />
              ))}
            </div>
          </section>
        )}
      </div>
    </PageShell>
  )
}

function AnimeSkeleton() {
  return (
    <PageShell withFooter withStreaks={false}>
      <div className="page-shell flex flex-col gap-11 py-14 lg:flex-row">
        <div className="h-[382px] w-[268px] max-w-full shrink-0 rounded-lg skeleton-shimmer" />
        <div className="flex min-w-0 flex-1 flex-col gap-4">
          <div className="h-4 w-48 rounded skeleton-shimmer" />
          <div className="h-12 w-[520px] max-w-full rounded skeleton-shimmer" />
          <div className="h-4 w-72 rounded skeleton-shimmer" />
          <div className="h-24 w-full max-w-[700px] rounded skeleton-shimmer" />
          <div className="h-12 w-80 rounded skeleton-shimmer" />
        </div>
      </div>
      <div className="page-shell flex flex-col gap-[52px] pb-20">
        <div className="h-[156px] w-full rounded-lg skeleton-shimmer" />
        <div className="h-64 w-full rounded-lg skeleton-shimmer" />
      </div>
    </PageShell>
  )
}
