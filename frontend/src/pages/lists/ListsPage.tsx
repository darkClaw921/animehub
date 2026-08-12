import { useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import ArrowRight from 'lucide-react/dist/esm/icons/arrow-right'
import Play from 'lucide-react/dist/esm/icons/play'

import { ActivityPanel, HistoryTimeline } from '@/components/lists/ActivityPanel'
import { SectionHead } from '@/components/lists/Blocks'
import { ConnectedSourcesPanel } from '@/components/lists/ConnectedSourcesPanel'
import { ContinueCard, ContinueCardSkeleton } from '@/components/lists/ContinueCard'
import { GenreMixPanel } from '@/components/lists/GenreMixPanel'
import { ListTabs } from '@/components/lists/ListTabs'
import { NewEpisodesPanel } from '@/components/lists/NewEpisodesPanel'
import { ProfileHeader, ProfileHeaderSkeleton } from '@/components/lists/ProfileHeader'
import { QuickImportCard } from '@/components/lists/QuickImportCard'
import { StatStrip, StatStripSkeleton } from '@/components/lists/StatStrip'
import { WatchlistTable } from '@/components/lists/WatchlistTable'
import { PageShell } from '@/components/layout/PageShell'
import { useMe } from '@/features/auth/useAuth'
import { LIST_SORTS, LIST_STATUSES, LIST_STATUS_LABELS, plural } from '@/features/lists/format'
import {
  useMarkNewEpisodes,
  useRemoveListEntry,
  useUpsertListEntry,
} from '@/features/lists/mutations'
import {
  useContinueWatching,
  useHistory,
  useListCounts,
  useListStats,
  useMySources,
  useNewEpisodes,
  useWatchlist,
} from '@/features/lists/queries'
import type { ListRow, ListSort, ListStatus } from '@/features/lists/types'
import { ButtonLink } from '@/ui/Button'
import { StatePanel } from '@/ui/StatePanel'
import { UndoToast } from '@/ui/UndoToast'

interface UndoState {
  message: string
  ids: number[]
}

export default function ListsPage() {
  const { data: user } = useMe()
  const [params, setParams] = useSearchParams()
  const [historyOpen, setHistoryOpen] = useState(false)
  const [undo, setUndo] = useState<UndoState | null>(null)

  const status = readStatus(params.get('status'))
  const sort = readSort(params.get('sort'), user?.settings.list_sort)
  const filters = { status, sort }

  const counts = useListCounts()
  const stats = useListStats()
  const continueWatching = useContinueWatching(4)
  const watchlist = useWatchlist(filters)
  const newEpisodes = useNewEpisodes(6)
  const sources = useMySources()
  const history = useHistory(12)

  const upsert = useUpsertListEntry(filters)
  const remove = useRemoveListEntry(filters)
  const markWatched = useMarkNewEpisodes()

  const rows = useMemo(
    () => watchlist.data?.pages.flatMap((page) => page.items) ?? [],
    [watchlist.data],
  )
  const total = watchlist.data?.pages[0]?.total ?? 0
  const historyItems = useMemo(
    () => history.data?.pages.flatMap((page) => page.items) ?? [],
    [history.data],
  )

  // строка, по которой идёт запрос, гасится до ответа сервера
  const pendingIds: number[] = []
  if (upsert.isPending && upsert.variables) pendingIds.push(upsert.variables.animeId)
  if (remove.isPending && remove.variables) pendingIds.push(remove.variables)

  function setFilter(next: Partial<{ status: ListStatus; sort: ListSort }>) {
    const merged = new URLSearchParams(params)
    if (next.status) merged.set('status', next.status)
    if (next.sort) merged.set('sort', next.sort)
    setParams(merged, { replace: true })
  }

  function markAllWatched() {
    const ids = newEpisodes.data?.items.map((item) => item.episode_id) ?? []
    if (!ids.length) return
    markWatched.mutate(
      { ids, watched: true },
      {
        onSuccess: (data) =>
          setUndo({
            message: `Отмечено просмотренными: ${data.updated} ${plural(data.updated, 'серия', 'серии', 'серий')}`,
            ids: data.episode_ids,
          }),
      },
    )
  }

  function undoMark() {
    if (!undo) return
    markWatched.mutate({ ids: undo.ids, watched: false }, { onSuccess: () => setUndo(null) })
  }

  const emptyLibrary = (counts.data?.total ?? 0) === 0
  const continueItems = continueWatching.data?.items ?? []

  return (
    <PageShell withFooter>
      <div className="page-shell flex flex-col gap-8 pb-[60px] pt-9">
        {user ? (
          <ProfileHeader user={user} sourcesCount={stats.data?.sources ?? user.sources_connected} />
        ) : (
          <ProfileHeaderSkeleton />
        )}

        {stats.data ? (
          <StatStrip
            items={[
              { value: stats.data.titles_label, label: 'Тайтлов в списках' },
              { value: stats.data.episodes_watched_label, label: 'Серий просмотрено' },
              { value: stats.data.hours_label, label: 'Часов' },
              { value: stats.data.sources_label, label: 'Источников подключено' },
              { value: stats.data.avg_score_label, label: 'Средняя оценка' },
            ]}
          />
        ) : (
          <StatStripSkeleton />
        )}

        {(!emptyLibrary || continueWatching.isPending) && (
          <section className="flex flex-col gap-[18px]">
            <SectionHead
              title="Продолжить просмотр"
              subtitle="Прогресс синхронизирован между всеми источниками"
              action={
                <button
                  type="button"
                  onClick={() => setHistoryOpen((open) => !open)}
                  className="flex items-center gap-1.5 font-mono text-mono text-accent-3 transition-opacity hover:opacity-80"
                  aria-expanded={historyOpen}
                >
                  {historyOpen ? 'Свернуть историю' : 'Вся история'}
                  <ArrowRight size={13} aria-hidden />
                </button>
              }
            />

            {continueWatching.isPending ? (
              <div className="grid gap-5 sm:grid-cols-2 xl:grid-cols-4">
                {Array.from({ length: 4 }).map((_, index) => (
                  <ContinueCardSkeleton key={index} />
                ))}
              </div>
            ) : continueItems.length ? (
              <div className="grid gap-5 sm:grid-cols-2 xl:grid-cols-4">
                {continueItems.map((item) => (
                  <ContinueCard key={item.anime_id} item={item} />
                ))}
              </div>
            ) : (
              <StatePanel
                icon={<Play size={20} aria-hidden />}
                title="Пока нечего продолжать"
                description="Начните смотреть любой тайтл из списка — карточка с местом остановки появится здесь."
                action={
                  <ButtonLink to="/catalog" size="sm" variant="ghost">
                    Открыть каталог
                  </ButtonLink>
                }
              />
            )}

            {historyOpen && (
              <HistoryTimeline
                items={historyItems}
                hasMore={Boolean(history.hasNextPage)}
                loadingMore={history.isFetchingNextPage}
                onLoadMore={() => history.fetchNextPage()}
                isLoading={history.isPending}
              />
            )}
          </section>
        )}

        <div className="flex flex-col gap-7 xl:flex-row">
          <div className="flex min-w-0 flex-1 flex-col gap-[18px]">
            <ListTabs
              status={status}
              counts={counts.data}
              onStatusChange={(next) => setFilter({ status: next })}
              sort={sort}
              onSortChange={(next) => setFilter({ sort: next })}
            />

            <WatchlistTable
              rows={rows}
              status={status}
              total={total}
              hasMore={Boolean(watchlist.hasNextPage)}
              loadingMore={watchlist.isFetchingNextPage}
              onLoadMore={() => watchlist.fetchNextPage()}
              isLoading={watchlist.isPending}
              error={watchlist.error}
              onRetry={() => watchlist.refetch()}
              pendingIds={pendingIds}
              emptyLibrary={emptyLibrary}
              onStatusChange={(row: ListRow, next) =>
                upsert.mutate({ animeId: row.anime_id, patch: { status: next }, fromStatus: row.status })
              }
              onScoreChange={(row: ListRow, score) =>
                upsert.mutate({ animeId: row.anime_id, patch: { score }, fromStatus: row.status })
              }
              onRemove={(row: ListRow) => remove.mutate(row.anime_id)}
            />

            <NewEpisodesPanel
              title="Новые серии в ваших тайтлах"
              items={newEpisodes.data?.items ?? []}
              badgeLabel={newEpisodes.data?.total_label}
              isLoading={newEpisodes.isPending}
              error={newEpisodes.error}
              onRetry={() => newEpisodes.refetch()}
              onMarkAll={markAllWatched}
              marking={markWatched.isPending}
              hint="Серии собраны автоматически из всех подключённых источников — если в одном не работает плеер, можно переключиться на другой прямо во время просмотра."
            />
          </div>

          <aside className="flex w-full flex-col gap-5 xl:w-panel xl:shrink-0">
            <QuickImportCard subtitle="Вставьте ссылку с любого сайта — мы распарсим серии и добавим их к уже подключённым источникам." />

            <ConnectedSourcesPanel
              items={sources.data?.items ?? []}
              totalLabel={String(sources.data?.total ?? 0)}
              isLoading={sources.isPending}
              error={sources.error}
              onRetry={() => sources.refetch()}
            />

            <ActivityPanel
              items={historyItems.slice(0, 5)}
              isLoading={history.isPending}
              error={history.error}
              onRetry={() => history.refetch()}
              onShowAll={() => setHistoryOpen((open) => !open)}
              expanded={historyOpen}
            />

            <GenreMixPanel rows={rows} scopeLabel={`список «${LIST_STATUS_LABELS[status]}»`} />
          </aside>
        </div>
      </div>

      {undo && (
        <UndoToast
          message={undo.message}
          actionLabel="Отменить"
          onAction={undoMark}
          busy={markWatched.isPending}
          onClose={() => setUndo(null)}
        />
      )}
    </PageShell>
  )
}

function readStatus(raw: string | null): ListStatus {
  return LIST_STATUSES.includes(raw as ListStatus) ? (raw as ListStatus) : 'watching'
}

function readSort(raw: string | null, fallback?: string): ListSort {
  const known = LIST_SORTS.map((option) => option.value)
  if (known.includes(raw as ListSort)) return raw as ListSort
  if (known.includes(fallback as ListSort)) return fallback as ListSort
  return 'last_watched'
}
