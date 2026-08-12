import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useBlocker, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import CircleCheck from 'lucide-react/dist/esm/icons/circle-check'
import CircleX from 'lucide-react/dist/esm/icons/circle-x'
import Clipboard from 'lucide-react/dist/esm/icons/clipboard'
import GitMerge from 'lucide-react/dist/esm/icons/git-merge'
import History from 'lucide-react/dist/esm/icons/history'
import ScanLine from 'lucide-react/dist/esm/icons/scan-line'
import TriangleAlert from 'lucide-react/dist/esm/icons/triangle-alert'

import { AlternativesCard } from '@/components/import/AlternativesCard'
import { DetectedTitleCard } from '@/components/import/DetectedTitleCard'
import { ImportEpisodesTable } from '@/components/import/ImportEpisodesTable'
import { ImportFilters } from '@/components/import/ImportFilters'
import { LinkInputCard } from '@/components/import/LinkInputCard'
import { LogConsole } from '@/components/import/LogConsole'
import { ParseProgressCard } from '@/components/import/ParseProgressCard'
import { Stepper } from '@/components/import/Stepper'
import { SummaryBar } from '@/components/import/SummaryBar'
import { PageShell } from '@/components/layout/PageShell'
import { useMe } from '@/features/auth/useAuth'
import { formatDraftTime, plural } from '@/features/import/messages'
import type { EpisodeFilter, ImportJob, StepKey } from '@/features/import/types'
import {
  useCreateImportJob,
  useDetectUrl,
  useImportAnimePreview,
  useImportJob,
  useImportSites,
  useJobActions,
  useJobCandidates,
  useJobEpisodes,
} from '@/features/import/useImportJob'
import { ApiError } from '@/shared/api/client'
import { cn } from '@/shared/lib/cn'
import { normalizeUrl } from '@/shared/lib/url'
import { Button, ButtonLink } from '@/ui/Button'

/** Гость нажал «Подтвердить импорт» и ушёл на вход — после возврата сохранение продолжится. */
const CONFIRM_INTENT_KEY = 'ah:import-confirm-intent'

const STEP_ORDER: StepKey[] = ['link', 'recognize', 'episodes', 'confirm']

const HOW_IT_WORKS = [
  {
    icon: Clipboard,
    title: 'Ссылка',
    text: 'Подойдёт адрес страницы тайтла с любого сайта — мы проверим, что она открывается.',
  },
  {
    icon: ScanLine,
    title: 'Распознавание',
    text: 'Находим тайтл в библиотеке или заводим новую карточку — процент совпадения виден сразу.',
  },
  {
    icon: GitMerge,
    title: 'Эпизоды',
    text: 'Разбираем список серий, помечаем дубликаты и ошибки, показываем ход разбора в логе.',
  },
  {
    icon: CircleCheck,
    title: 'Подтверждение',
    text: 'Выбранные серии добавляются в библиотеку, тайтл попадает в список «Смотрю».',
  },
]

function currentStepIndex(job: ImportJob | undefined): number {
  if (!job) return 1
  // на подтверждении и после него шаг всегда четвёртый, каким бы ни было состояние распознавания
  if (['awaiting_confirm', 'applying', 'completed'].includes(job.status)) return 4
  if (job.status === 'parsing') return 3
  const done = STEP_ORDER.filter((step) => job.step_states[step] === 'done').length
  const active = STEP_ORDER.findIndex((step) => job.step_states[step] === 'active')
  return Math.min(4, Math.max(1, active >= 0 ? active + 1 : done + 1))
}

/**
 * Сервер оставляет шаг «Распознавание» активным, когда тайтл заводится новый, — на визарде
 * это читается как незавершённый шаг, хотя серии уже разобраны. Достраиваем цепочку.
 */
function normalizeSteps(job: ImportJob): Partial<Record<StepKey, 'pending' | 'active' | 'done' | 'error'>> {
  if (job.status === 'completed') {
    return { link: 'done', recognize: 'done', episodes: 'done', confirm: 'done' }
  }
  const states = { ...job.step_states }
  let lastDone = -1
  STEP_ORDER.forEach((step, index) => {
    if (states[step] === 'done') lastDone = index
  })
  STEP_ORDER.forEach((step, index) => {
    if (index < lastDone && states[step] !== 'error') states[step] = 'done'
  })
  return states
}

function PageHeading({
  job,
  helpOpen,
  onToggleHelp,
}: {
  job: ImportJob | undefined
  helpOpen: boolean
  onToggleHelp: () => void
}) {
  const draft = formatDraftTime(job?.draft_saved_at)

  return (
    <header className="flex w-full flex-wrap items-end justify-between gap-4">
      <div className="flex flex-col gap-2.5">
        <span className="font-mono text-mono-sm uppercase tracking-[1.2px] text-accent-3">
          Импорт / шаг {currentStepIndex(job)} из 4
        </span>
        <h1 className="text-[40px] font-semibold leading-tight tracking-[-1px] text-fg">
          Импорт по ссылке
        </h1>
        <p className="max-w-[620px] text-body-sm text-fg-muted">
          Вставьте ссылку на аниме с любого внешнего сайта — мы распознаем тайтл и разберём список
          эпизодов.
        </p>
      </div>

      <div className="flex flex-wrap items-center gap-2.5">
        {draft && (
          <span className="flex items-center gap-1.5 rounded-pill border border-border bg-surface px-3 py-1.5">
            <History size={13} className="text-fg-dim" aria-hidden />
            <span className="font-mono text-mono-sm text-fg-dim">Черновик сохранён {draft}</span>
          </span>
        )}
        <Button variant="ghost" onClick={onToggleHelp} aria-expanded={helpOpen}>
          Как это работает
        </Button>
      </div>
    </header>
  )
}

function HowItWorks() {
  return (
    <section className="grid w-full gap-3 sm:grid-cols-2 xl:grid-cols-4">
      {HOW_IT_WORKS.map((step, index) => {
        const Icon = step.icon
        return (
          <article key={step.title} className="panel flex flex-col gap-2.5 p-5">
            <span className="flex items-center gap-2.5">
              <span className="flex h-8 w-8 items-center justify-center rounded-pill bg-surface-2 text-accent-3">
                <Icon size={15} aria-hidden />
              </span>
              <span className="font-mono text-mono-sm uppercase tracking-[0.8px] text-fg-dim">
                Шаг {index + 1}
              </span>
            </span>
            <h3 className="text-ui font-semibold text-fg">{step.title}</h3>
            <p className="text-ui-sm text-fg-muted">{step.text}</p>
          </article>
        )
      })}
    </section>
  )
}

function StatusPanel({
  tone,
  icon,
  title,
  text,
  actions,
}: {
  tone: 'success' | 'danger' | 'muted'
  icon: React.ReactNode
  title: string
  text: string
  actions?: React.ReactNode
}) {
  return (
    <section
      className={cn(
        'flex w-full flex-wrap items-center gap-4 rounded-lg border p-5',
        tone === 'success' && 'border-success/25 bg-success/[0.07]',
        tone === 'danger' && 'border-danger/40 bg-danger/[0.07]',
        tone === 'muted' && 'border-border bg-surface',
      )}
    >
      <span
        className={cn(
          'flex h-11 w-11 shrink-0 items-center justify-center rounded-pill',
          tone === 'success' && 'bg-success/[0.12] text-success',
          tone === 'danger' && 'bg-danger/[0.12] text-danger',
          tone === 'muted' && 'bg-surface-2 text-fg-dim',
        )}
      >
        {icon}
      </span>
      <div className="flex min-w-[220px] flex-1 flex-col gap-1">
        <h2 className="text-[16px] font-semibold text-fg">{title}</h2>
        <p className="text-ui-sm text-fg-muted">{text}</p>
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2.5">{actions}</div>}
    </section>
  )
}

function LoadingSkeleton() {
  return (
    <div className="flex w-full flex-col gap-9">
      <div className="h-[74px] w-full rounded-lg skeleton-shimmer" />
      <div className="h-[168px] w-full rounded-lg skeleton-shimmer" />
      <div className="flex w-full flex-col gap-6 xl:flex-row">
        <div className="flex min-w-0 flex-1 flex-col gap-4">
          <div className="h-[268px] w-full rounded-lg skeleton-shimmer" />
          <div className="h-[220px] w-full rounded-lg skeleton-shimmer" />
        </div>
        <div className="flex w-full flex-col gap-4 xl:w-[420px] xl:shrink-0">
          <div className="h-[300px] w-full rounded-lg skeleton-shimmer" />
          <div className="h-[260px] w-full rounded-lg skeleton-shimmer" />
        </div>
      </div>
      <div className="h-[320px] w-full rounded-lg skeleton-shimmer" />
    </div>
  )
}

export default function ImportPage() {
  const { jobId } = useParams<{ jobId: string }>()
  const [searchParams] = useSearchParams()
  const navigate = useNavigate()
  const { data: me } = useMe()

  const [url, setUrl] = useState(() => searchParams.get('url') ?? '')
  const [helpOpen, setHelpOpen] = useState(false)
  const [filter, setFilter] = useState<EpisodeFilter>('all')
  const [page, setPage] = useState(1)
  const [needsLogin, setNeedsLogin] = useState(false)

  const sites = useImportSites()
  const { detected, detecting, stale } = useDetectUrl(url)
  const createJob = useCreateImportJob()

  const { job, isLoading, isError, error, logLines, live, applied, matchTitle } =
    useImportJob(jobId)
  const actions = useJobActions(jobId ?? '')
  const preview = useImportAnimePreview(job?.anime_id)
  const candidates = useJobCandidates(
    jobId,
    Boolean(job) && job?.step_states.recognize !== undefined,
  )
  const episodes = useJobEpisodes(jobId, filter, page, live)

  const confirmMutate = actions.confirm.mutate
  const claimMutate = actions.claim.mutate

  // уход со страницы во время разбора: работа не теряется, но об этом надо сказать
  const blocker = useBlocker(
    ({ currentLocation, nextLocation }) =>
      live && currentLocation.pathname !== nextLocation.pathname,
  )

  useEffect(() => {
    if (!live) return
    const handler = (event: BeforeUnloadEvent) => {
      event.preventDefault()
      event.returnValue = ''
    }
    window.addEventListener('beforeunload', handler)
    return () => window.removeEventListener('beforeunload', handler)
  }, [live])

  const handleConfirm = useCallback(() => {
    confirmMutate(undefined, {
      onError: (mutationError) => {
        if (mutationError instanceof ApiError && mutationError.code === 'login_required') {
          if (jobId) sessionStorage.setItem(CONFIRM_INTENT_KEY, jobId)
          setNeedsLogin(true)
        }
      },
    })
  }, [confirmMutate, jobId])

  // гостевая работа после входа привязывается к аккаунту, и подтверждение повторяется
  const claimedRef = useRef(false)
  useEffect(() => {
    if (!jobId || !me || !job?.requires_login || claimedRef.current) return
    claimedRef.current = true
    claimMutate(undefined, {
      onSuccess: (claimed) => {
        setNeedsLogin(false)
        if (sessionStorage.getItem(CONFIRM_INTENT_KEY) !== jobId) return
        sessionStorage.removeItem(CONFIRM_INTENT_KEY)
        if (claimed.status === 'awaiting_confirm' && claimed.selected_count > 0) handleConfirm()
      },
    })
  }, [jobId, me, job?.requires_login, claimMutate, handleConfirm])

  const createError = createJob.error
  const linkError =
    createError instanceof ApiError
      ? (createError.fields.url ?? createError.message)
      : createError
        ? 'Не удалось начать импорт. Попробуйте ещё раз.'
        : actions.addLink.error instanceof ApiError
          ? actions.addLink.error.message
          : null

  function handleSubmitUrl() {
    const value = normalizeUrl(url.trim())
    if (!value) return

    if (jobId) {
      actions.addLink.mutate(value, { onSuccess: () => setUrl('') })
      return
    }
    createJob.mutate(value, {
      onSuccess: (created) => navigate(`/import/${created.public_id}`, { replace: true }),
    })
  }

  const counts = episodes.data?.counts
  const totalPages = episodes.data ? Math.max(1, Math.ceil(episodes.data.total / episodes.data.per_page)) : 1
  const remaining = job ? Math.max(0, job.episodes_expected - job.episodes_processed) : 0

  const footerNote = useMemo(() => {
    if (!job) return ''
    if (live) {
      return remaining
        ? `Разбираем оставшиеся ${remaining} ${plural(remaining, ['эпизод', 'эпизода', 'эпизодов'])}…`
        : 'Разбор идёт…'
    }
    if (job.status === 'awaiting_confirm') {
      return `Разбор завершён · найдено ${job.found_count} ${plural(job.found_count, ['новая серия', 'новые серии', 'новых серий'])}`
    }
    if (job.status === 'completed') return 'Импорт применён — серии уже в библиотеке'
    if (job.status === 'cancelled') return 'Импорт отменён'
    if (job.status === 'failed') return 'Разбор прерван'
    return ''
  }, [job, live, remaining])

  const selectionLocked =
    !job || job.status === 'completed' || job.status === 'cancelled' || job.status === 'applying'

  const showEpisodes =
    job !== undefined &&
    ['parsing', 'awaiting_confirm', 'applying', 'completed', 'failed', 'cancelled'].includes(
      job.status,
    )

  const showSummary = job !== undefined && ['awaiting_confirm', 'applying'].includes(job.status)

  const loginHref = `/login?next=${encodeURIComponent(`/import/${jobId ?? ''}`)}`

  return (
    <PageShell withFooter>
      {blocker.state === 'blocked' && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-scrim/80 p-6"
          role="dialog"
          aria-modal="true"
          aria-labelledby="import-leave-title"
        >
          <div className="panel flex w-full max-w-[420px] flex-col gap-3 p-6 shadow-panel">
            <h2 id="import-leave-title" className="text-[16px] font-semibold text-fg">
              Разбор продолжится в фоне
            </h2>
            <p className="text-ui-sm text-fg-muted">
              Мы сохранили черновик — вернуться к импорту можно по этой же ссылке. Уйти со страницы?
            </p>
            <div className="flex flex-wrap justify-end gap-2.5 pt-1">
              <Button variant="ghost" onClick={() => blocker.reset?.()}>
                Остаться
              </Button>
              <Button onClick={() => blocker.proceed?.()}>Уйти</Button>
            </div>
          </div>
        </div>
      )}

      <div className="page-shell flex flex-col gap-9 pb-14 pt-11">
        <PageHeading job={job} helpOpen={helpOpen} onToggleHelp={() => setHelpOpen((v) => !v)} />

        {jobId && isLoading && !job ? (
          <LoadingSkeleton />
        ) : jobId && isError ? (
          <StatusPanel
            tone="danger"
            icon={<CircleX size={20} aria-hidden />}
            title="Импорт недоступен"
            text={
              error instanceof ApiError
                ? error.message
                : 'Не удалось загрузить состояние импорта. Возможно, ссылка устарела.'
            }
            actions={<ButtonLink to="/import">Начать заново</ButtonLink>}
          />
        ) : (
          <>
            <Stepper
              states={job ? normalizeSteps(job) : { link: 'active' }}
              captions={job ? undefined : { link: 'Вставьте ссылку' }}
            />

            <LinkInputCard
              value={url}
              onChange={(value) => {
                setUrl(value)
                // правка ссылки снимает прошлую ошибку: иначе она висит над валидным адресом
                if (createJob.isError) createJob.reset()
                if (actions.addLink.isError) actions.addLink.reset()
              }}
              onSubmit={handleSubmitUrl}
              submitLabel={jobId ? 'Добавить источник' : 'Разобрать'}
              submitting={createJob.isPending || actions.addLink.isPending}
              error={linkError}
              detected={stale ? null : detected}
              detecting={detecting}
              sites={sites.data}
              links={job?.links}
              onRetryLink={(linkId) => actions.retryLink.mutate(linkId)}
              onRemoveLink={(linkId) => actions.removeLink.mutate(linkId)}
              linkBusy={actions.retryLink.isPending || actions.removeLink.isPending}
              disabled={Boolean(job) && !live && job?.status !== 'awaiting_confirm'}
            />

            {(helpOpen || (!jobId && !createJob.isPending)) && <HowItWorks />}

            {job?.status === 'completed' && (
              <StatusPanel
                tone="success"
                icon={<CircleCheck size={20} aria-hidden />}
                title={`Импорт завершён — добавлено ${applied?.added ?? job.will_add_count} ${plural(
                  applied?.added ?? job.will_add_count,
                  ['серия', 'серии', 'серий'],
                )}`}
                text={
                  job.anime_title
                    ? `«${job.anime_title}» · всего серий в карточке: ${applied?.total ?? job.will_total_count}`
                    : `Всего серий в карточке: ${applied?.total ?? job.will_total_count}`
                }
                actions={
                  <>
                    {job.anime_id && (
                      <ButtonLink to={`/anime/${job.anime_id}`}>Открыть тайтл</ButtonLink>
                    )}
                    <ButtonLink to="/import" variant="ghost">
                      Импортировать ещё
                    </ButtonLink>
                  </>
                }
              />
            )}

            {job?.status === 'failed' && (
              <StatusPanel
                tone="danger"
                icon={<TriangleAlert size={20} aria-hidden />}
                title="Импорт не удался"
                text={job.error_message || 'Источник не отдал данные. Попробуйте повторить разбор.'}
                actions={
                  <>
                    {job.links[0] && (
                      <Button
                        variant="ghost"
                        loading={actions.retryLink.isPending}
                        onClick={() => actions.retryLink.mutate(job.links[0].id)}
                      >
                        Повторить разбор
                      </Button>
                    )}
                    <ButtonLink to="/import">Начать заново</ButtonLink>
                  </>
                }
              />
            )}

            {job?.status === 'cancelled' && (
              <StatusPanel
                tone="muted"
                icon={<CircleX size={20} aria-hidden />}
                title="Импорт отменён"
                text="Ничего не сохранено. Можно начать заново с той же или другой ссылки."
                actions={<ButtonLink to="/import">Начать заново</ButtonLink>}
              />
            )}

            {job && (
              <div className="flex w-full flex-col gap-6 xl:flex-row">
                <div className="flex min-w-0 flex-1 flex-col gap-4">
                  <DetectedTitleCard
                    job={job}
                    anime={preview.data}
                    fallbackTitle={matchTitle}
                    loading={preview.isLoading || job.status === 'matching'}
                  />
                  {job.status !== 'completed' && (
                    <AlternativesCard
                      candidates={candidates.data?.items ?? job.candidates}
                      isLoading={candidates.isLoading && job.candidates.length === 0}
                      isError={candidates.isError}
                      onSelect={(candidateId) => actions.setMatch.mutate(candidateId)}
                      pendingId={
                        actions.setMatch.isPending ? (actions.setMatch.variables ?? null) : null
                      }
                      disabled={selectionLocked || actions.setMatch.isPending}
                    />
                  )}
                </div>

                <div className="flex w-full flex-col gap-4 xl:w-[420px] xl:shrink-0">
                  <ParseProgressCard
                    job={job}
                    live={live}
                    stopping={actions.stop.isPending}
                    onStop={() => actions.stop.mutate()}
                  />
                  <LogConsole lines={logLines} live={live} loading={isLoading} />
                </div>
              </div>
            )}

            {showEpisodes && job && (
              <section className="flex w-full flex-col gap-3.5">
                <header className="flex w-full flex-wrap items-center justify-between gap-3">
                  <div className="flex items-center gap-3">
                    <h2 className="text-[16px] font-semibold text-fg">Найденные эпизоды</h2>
                    <span className="font-mono text-mono-sm uppercase tracking-[0.6px] text-fg-dim">
                      {job.episodes_processed} из {job.episodes_expected || job.episodes_processed}{' '}
                      обработано
                    </span>
                  </div>
                  <ImportFilters
                    value={filter}
                    counts={counts}
                    onChange={(next) => {
                      setFilter(next)
                      setPage(1)
                    }}
                  />
                </header>

                <ImportEpisodesTable
                  episodes={episodes.data?.items ?? []}
                  isLoading={episodes.isLoading}
                  isError={episodes.isError}
                  selectedCount={job.selected_count}
                  shownCount={counts?.all ?? job.episodes_processed}
                  live={live}
                  disabled={selectionLocked}
                  footerNote={footerNote}
                  onToggle={(episode, selected) =>
                    actions.toggleEpisode.mutate({ id: episode.id, selected })
                  }
                  onSelectAll={() => actions.selectAll.mutate('all')}
                  onSelectNone={() => actions.selectAll.mutate('none')}
                />

                {totalPages > 1 && (
                  <div className="flex w-full items-center justify-between gap-3">
                    <Button
                      variant="ghost"
                      size="sm"
                      disabled={page <= 1}
                      onClick={() => setPage((value) => Math.max(1, value - 1))}
                    >
                      Назад
                    </Button>
                    <span className="font-mono text-mono-sm text-fg-dim">
                      Страница {page} из {totalPages}
                    </span>
                    <Button
                      variant="ghost"
                      size="sm"
                      disabled={page >= totalPages}
                      onClick={() => setPage((value) => Math.min(totalPages, value + 1))}
                    >
                      Дальше
                    </Button>
                  </div>
                )}
              </section>
            )}

            {showSummary && job && (
              <SummaryBar
                job={job}
                needsLogin={needsLogin || (job.requires_login && !me)}
                loginHref={loginHref}
                confirming={actions.confirm.isPending}
                cancelling={actions.cancel.isPending}
                onConfirm={handleConfirm}
                onCancel={() => actions.cancel.mutate()}
              />
            )}
          </>
        )}
      </div>
    </PageShell>
  )
}
