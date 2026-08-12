import { useState } from 'react'
import Link2 from 'lucide-react/dist/esm/icons/link-2'

import { Skeleton } from '@/components/lists/Blocks'
import { ConnectedSourcesPanel } from '@/components/lists/ConnectedSourcesPanel'
import { ContinueCard, ContinueCardSkeleton } from '@/components/lists/ContinueCard'
import { ContinueHero, ContinueHeroSkeleton } from '@/components/lists/ContinueHero'
import { HomeCountdownPanel } from '@/components/lists/HomeCountdownPanel'
import { HomeTodayPanel } from '@/components/lists/HomeTodayPanel'
import { HomeWeekGrid } from '@/components/lists/HomeWeekGrid'
import { MissedEpisodesPanel } from '@/components/lists/MissedEpisodesPanel'
import { QuickImportCard } from '@/components/lists/QuickImportCard'
import { PageShell } from '@/components/layout/PageShell'
import { useMyHome, useScheduleWeek } from '@/features/home/queries'
import { plural } from '@/features/lists/format'
import { useMarkNewEpisodes, useUpsertListEntry } from '@/features/lists/mutations'
import { ButtonLink } from '@/ui/Button'
import { ErrorPanel } from '@/ui/StatePanel'
import { UndoToast } from '@/ui/UndoToast'

interface UndoState {
  message: string
  ids: number[]
}

export function MyHomePage() {
  const home = useMyHome()
  const [weekFrom, setWeekFrom] = useState<string | null>(null)
  const [watchingOnly, setWatchingOnly] = useState(false)
  const [undo, setUndo] = useState<UndoState | null>(null)
  const [remindedFor, setRemindedFor] = useState<number | null>(null)

  const markWatched = useMarkNewEpisodes()
  const upsert = useUpsertListEntry()

  const scope = watchingOnly ? 'watching' : 'my'
  // неделя «сейчас» уже пришла в /me/home — отдельный запрос нужен только при перелистывании и фильтре
  const useHomeWeek = weekFrom === null && !watchingOnly
  const weekQuery = useScheduleWeek(weekFrom, scope, !useHomeWeek)
  const week = useHomeWeek ? home.data?.week : weekQuery.data

  if (home.isPending) return <MyHomeSkeleton />

  if (home.isError || !home.data) {
    return (
      <PageShell withFooter>
        <div className="page-shell py-16">
          <ErrorPanel
            error={home.error}
            title="Главная не загрузилась"
            onRetry={() => home.refetch()}
          />
        </div>
      </PageShell>
    )
  }

  const data = home.data
  const featured = data.continue_watching.featured
  const emptyLibrary =
    data.counts.total === 0 && !featured && data.missed.items.length === 0 && data.today.total === 0

  function markMissedWatched() {
    const ids = data.missed.items.map((item) => item.episode_id)
    if (!ids.length) return
    markWatched.mutate(
      { ids, watched: true },
      {
        onSuccess: (result) =>
          setUndo({
            message: `Отмечено просмотренными: ${result.updated} ${plural(result.updated, 'серия', 'серии', 'серий')}`,
            ids: result.episode_ids,
          }),
      },
    )
  }

  function remind() {
    const item = data.next_release.item
    if (!item) return
    upsert.mutate(
      { animeId: item.anime_id, patch: { notify_new_episodes: true } },
      { onSuccess: () => setRemindedFor(item.anime_id) },
    )
  }

  return (
    <PageShell withFooter>
      <div className="page-shell flex flex-col gap-7 pb-16 pt-8">
        <section className="flex flex-wrap items-end justify-between gap-6">
          <div className="flex flex-col gap-2.5">
            <span className="font-mono text-mono-sm uppercase tracking-[1.2px] text-accent-3">
              {data.date_label}
            </span>
            <h1 className="text-title font-semibold tracking-[-0.8px]">{data.greeting}</h1>
            <p className="max-w-[720px] text-ui text-fg-muted">{data.summary}</p>
          </div>

          <div className="flex items-center gap-7">
            <GreetingStat
              value={data.metrics.new_episodes}
              label={data.metrics.new_episodes_label}
              accent
            />
            <GreetingStat value={data.metrics.in_progress} label={data.metrics.in_progress_label} />
            <GreetingStat value={data.metrics.sources} label={data.metrics.sources_label} />
          </div>
        </section>

        {emptyLibrary ? (
          <section className="flex flex-col gap-6 lg:flex-row">
            <div className="flex flex-1 flex-col gap-4 rounded-lg border border-border bg-grad-promo p-8">
              <h2 className="text-h4 font-semibold">Добавьте первый тайтл</h2>
              <p className="max-w-[520px] text-body text-fg-muted">
                Списков пока нет. Вставьте ссылку на страницу тайтла с любого сайта — мы разберём
                серии, соберём источники и заведём вам расписание выхода.
              </p>
              <div className="flex flex-wrap gap-2.5 pt-1">
                <ButtonLink to="/import" leftIcon={<Link2 size={15} />}>
                  Импортировать по ссылке
                </ButtonLink>
                <ButtonLink to="/catalog" variant="ghost">
                  Смотреть каталог
                </ButtonLink>
              </div>
            </div>
            <div className="w-full lg:w-[400px] lg:shrink-0">
              <QuickImportCard subtitle="Мы поддерживаем ссылки с десятков сайтов — от каталогов до жанровых блогов." />
            </div>
          </section>
        ) : (
          <>
            <section className="flex flex-col gap-6 xl:flex-row">
              <div className="flex min-w-0 flex-1 flex-col gap-5">
                {featured ? (
                  <ContinueHero item={featured} />
                ) : (
                  <div className="flex min-h-[200px] flex-col items-start justify-center gap-3 rounded-lg border border-dashed border-border p-8">
                    <h2 className="text-h5 font-semibold">Продолжать пока нечего</h2>
                    <p className="max-w-[520px] text-ui-sm text-fg-muted">
                      Как только вы начнёте смотреть, здесь появится крупная карточка с местом
                      остановки и кнопкой продолжения.
                    </p>
                    <ButtonLink to="/catalog" size="sm" variant="ghost">
                      Открыть каталог
                    </ButtonLink>
                  </div>
                )}

                {data.continue_watching.items.length > 0 && (
                  <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
                    {data.continue_watching.items.map((item) => (
                      <ContinueCard key={item.anime_id} item={item} />
                    ))}
                  </div>
                )}
              </div>

              <div className="flex w-full flex-col gap-5 xl:w-[400px] xl:shrink-0">
                <HomeCountdownPanel
                  item={data.next_release.item}
                  serverTime={data.next_release.server_time}
                  tzLabel={data.next_release.tz_label}
                  onRemind={remind}
                  reminding={upsert.isPending}
                  reminderOn={remindedFor === data.next_release.item?.anime_id}
                />
                <HomeTodayPanel today={data.today} />
              </div>
            </section>

            {week && (
              <HomeWeekGrid
                week={week}
                watchingOnly={watchingOnly}
                loading={!useHomeWeek && weekQuery.isPending}
                onToggleScope={() => setWatchingOnly((value) => !value)}
                onPrev={() => setWeekFrom(shiftIsoDate(week.from, -7))}
                onNext={() => setWeekFrom(shiftIsoDate(week.from, 7))}
              />
            )}

            <section className="flex flex-col gap-6 xl:flex-row">
              <div className="min-w-0 flex-1">
                <MissedEpisodesPanel
                  items={data.missed.items}
                  totalLabel={data.missed.total_label}
                  onMarkAll={markMissedWatched}
                  marking={markWatched.isPending}
                />
              </div>

              <div className="flex w-full flex-col gap-5 xl:w-[400px] xl:shrink-0">
                <QuickImportCard variant="plain" title="Не нашли тайтл? Вставьте ссылку" />
                <ConnectedSourcesPanel
                  variant="compact"
                  items={data.sources.items}
                  totalLabel={data.sources.total_label}
                  limit={4}
                />
              </div>
            </section>
          </>
        )}
      </div>

      {undo && (
        <UndoToast
          message={undo.message}
          actionLabel="Отменить"
          busy={markWatched.isPending}
          onAction={() =>
            markWatched.mutate({ ids: undo.ids, watched: false }, { onSuccess: () => setUndo(null) })
          }
          onClose={() => setUndo(null)}
        />
      )}
    </PageShell>
  )
}

function GreetingStat({
  value,
  label,
  accent,
}: {
  value: number
  label: string
  accent?: boolean
}) {
  return (
    <div className="flex flex-col items-end gap-1">
      <span
        className={`text-h4 font-semibold tracking-[-0.4px] ${accent ? 'text-accent-3' : 'text-fg'}`}
      >
        {value}
      </span>
      <span className="font-mono text-mono-xs tracking-[0.3px] text-fg-dim">{label}</span>
    </div>
  )
}

function MyHomeSkeleton() {
  return (
    <PageShell withFooter>
      <div className="page-shell flex flex-col gap-7 pb-16 pt-8">
        <div className="flex flex-col gap-3">
          <Skeleton className="h-3 w-48" />
          <Skeleton className="h-9 w-96 max-w-full" />
          <Skeleton className="h-4 w-[560px] max-w-full" />
        </div>
        <div className="flex flex-col gap-6 xl:flex-row">
          <div className="flex min-w-0 flex-1 flex-col gap-5">
            <ContinueHeroSkeleton />
            <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
              {Array.from({ length: 3 }).map((_, index) => (
                <ContinueCardSkeleton key={index} />
              ))}
            </div>
          </div>
          <div className="flex w-full flex-col gap-5 xl:w-[400px] xl:shrink-0">
            <Skeleton className="h-[320px] rounded-lg" />
            <Skeleton className="h-[260px] rounded-lg" />
          </div>
        </div>
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-7">
          {Array.from({ length: 7 }).map((_, index) => (
            <Skeleton key={index} className="h-[264px] rounded-lg" />
          ))}
        </div>
      </div>
    </PageShell>
  )
}

/** Сдвиг даты недели в формате YYYY-MM-DD без часовых поясов. */
function shiftIsoDate(iso: string, days: number): string {
  const base = new Date(`${iso}T00:00:00`)
  if (Number.isNaN(base.getTime())) return iso
  base.setDate(base.getDate() + days)
  const month = String(base.getMonth() + 1).padStart(2, '0')
  const day = String(base.getDate()).padStart(2, '0')
  return `${base.getFullYear()}-${month}-${day}`
}

export default MyHomePage
