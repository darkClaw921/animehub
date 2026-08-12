import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import Check from 'lucide-react/dist/esm/icons/check'
import ChevronLeft from 'lucide-react/dist/esm/icons/chevron-left'
import Download from 'lucide-react/dist/esm/icons/download'
import Flag from 'lucide-react/dist/esm/icons/flag'
import History from 'lucide-react/dist/esm/icons/history'

import { PageShell } from '@/components/layout/PageShell'
import { MirrorTable } from '@/components/player/MirrorTable'
import { NextEpisodesPanel } from '@/components/player/NextEpisodesPanel'
import { VideoPlayer } from '@/components/player/VideoPlayer'
import {
  useDeleteSkips,
  useEpisodeDetail,
  useEpisodeLookup,
  useEpisodeMirrors,
  useEpisodeSkips,
  useMarkSkip,
  useMarkWatched,
  useNextEpisodes,
  useReportMirror,
  useSaveProgress,
  useStreamTicket,
  saveProgressBeacon,
} from '@/features/player/queries'
import type { SkipSegment } from '@/features/player/types'
import { useMe, useSaveSettings } from '@/features/auth/useAuth'
import { ApiError } from '@/shared/api/client'
import { cn } from '@/shared/lib/cn'
import { sourcesLabelGenitive } from '@/shared/lib/ruFormat'
import type { SkipMode } from '@/shared/types/domain'
import { Button } from '@/ui/Button'
import { episodePreview } from '@/ui/PosterArt'
import { ErrorPanel } from '@/ui/StatePanel'

/** Позиция уходит на сервер не чаще, чем раз в 15 секунд. */
const SAVE_EVERY_MS = 15_000

function positionLabel(sec: number): string {
  const m = Math.floor(sec / 60)
  const s = Math.floor(sec % 60)
  return `${m}:${String(s).padStart(2, '0')}`
}

export default function PlayerPage() {
  const { animeId = '', season = '1', number = '1' } = useParams()
  const navigate = useNavigate()

  // адрес вида /watch/1/s1/e12 — цифры лежат за буквенным префиксом сегмента
  const seasonNo = Number(season.replace(/^s/i, '')) || 1
  const episodeNo = Number(number.replace(/^e/i, '')) || 1

  const lookup = useEpisodeLookup(animeId, seasonNo, episodeNo)
  const episodeId = lookup.data?.episode.id

  const detail = useEpisodeDetail(episodeId)
  const mirrors = useEpisodeMirrors(episodeId)
  const next = useNextEpisodes(episodeId)

  const [mirrorId, setMirrorId] = useState<number | undefined>(undefined)
  const [autoplay, setAutoplay] = useState(true)
  const [countdown, setCountdown] = useState<number | null>(null)
  const [savedAt, setSavedAt] = useState<string>('')
  const [quality, setQuality] = useState<string | undefined>(undefined)
  // куда вернуться после нового билета: прогресс сохраняется раз в десять секунд
  // и на момент смены качества успевает отстать на эти же десять секунд
  const [resumeAt, setResumeAt] = useState<number | null>(null)
  // фактическая длительность файла: её знает только плеер, а тайминги пропуска верны
  // именно под неё — у другой озвучки границы заставки уже другие
  const [playedDuration, setPlayedDuration] = useState(0)

  const ticket = useStreamTicket(episodeId, mirrorId, quality)
  const saveProgress = useSaveProgress()
  const markWatched = useMarkWatched()
  const reportMirror = useReportMirror()

  const me = useMe()
  const saveSettings = useSaveSettings()
  const skipMode = (me.data?.settings.skip_mode ?? 'button') as SkipMode
  const skips = useEpisodeSkips(episodeId, Math.round(playedDuration), ticket.data?.mirror_id)
  const markSkip = useMarkSkip()
  const clearSkips = useDeleteSkips()

  // Смена серии сбрасывает выбранное зеркало — у новой серии свои id
  useEffect(() => {
    setMirrorId(undefined)
    setCountdown(null)
    setSavedAt('')
    setQuality(undefined)
    setResumeAt(null)
    setPlayedDuration(0)
  }, [episodeId])

  useEffect(() => {
    if (next.data) setAutoplay(next.data.autoplay)
  }, [next.data])

  const lastPos = useRef({ position: 0, duration: 0 })
  const lastSent = useRef(0)

  const handleProgress = useCallback(
    (position: number, duration: number) => {
      lastPos.current = { position, duration }
      const now = Date.now()
      if (now - lastSent.current < SAVE_EVERY_MS || !episodeId || position < 1) return
      lastSent.current = now
      saveProgress.mutate(
        {
          episodeId,
          position_sec: Math.floor(position),
          duration_sec: duration > 0 ? Math.floor(duration) : undefined,
          mirror_id: ticket.data?.mirror_id,
          quality: ticket.data?.quality || undefined,
          audio_label: ticket.data?.audio_label || undefined,
        },
        { onSuccess: (res) => setSavedAt(res.position_label) },
      )
    },
    [episodeId, saveProgress, ticket.data],
  )

  // Закрытие вкладки: догоняем позицию keepalive-запросом, иначе она теряется
  useEffect(() => {
    function flush() {
      const { position, duration } = lastPos.current
      if (!episodeId || position < 1) return
      saveProgressBeacon({
        episodeId,
        position_sec: Math.floor(position),
        duration_sec: duration > 0 ? Math.floor(duration) : undefined,
        mirror_id: ticket.data?.mirror_id,
      })
    }
    window.addEventListener('pagehide', flush)
    return () => {
      window.removeEventListener('pagehide', flush)
      flush()
    }
  }, [episodeId, ticket.data?.mirror_id])

  const goToEpisode = useCallback(
    (n: number) => navigate(`/watch/${animeId}/s${seasonNo}/e${n}`),
    [navigate, animeId, seasonNo],
  )

  const nextNumber = detail.data?.next_episode?.number
  const prevNumber = detail.data?.prev_episode?.number

  // Обратный отсчёт до следующей серии после конца текущей
  useEffect(() => {
    if (countdown === null) return
    if (countdown <= 0) {
      setCountdown(null)
      if (nextNumber) goToEpisode(nextNumber)
      return
    }
    const timer = window.setTimeout(() => setCountdown((v) => (v === null ? null : v - 1)), 1000)
    return () => window.clearTimeout(timer)
  }, [countdown, nextNumber, goToEpisode])

  const handleEnded = useCallback(() => {
    if (episodeId) markWatched.mutate({ episodeId, watched: true })
    if (autoplay && nextNumber) setCountdown(next.data?.autoplay_delay_sec ?? 10)
  }, [episodeId, markWatched, autoplay, nextNumber, next.data?.autoplay_delay_sec])

  const startAt = useMemo(() => {
    if (resumeAt !== null) return resumeAt
    const fromTicket = ticket.data?.position_sec ?? 0
    const fromProgress = detail.data?.progress?.position_sec ?? 0
    return Math.max(fromTicket, fromProgress)
  }, [resumeAt, ticket.data?.position_sec, detail.data?.progress?.position_sec])

  const handleQualityChange = useCallback((next: string, positionSec: number) => {
    setResumeAt(positionSec)
    setQuality(next)
  }, [])

  const handleMarkSkip = useCallback(
    (
      kind: SkipSegment['kind'],
      edge: 'start' | 'end',
      positionSec: number,
      durationSec: number,
    ) => {
      if (!episodeId) return
      const at = Math.round(positionSec)
      markSkip.mutate({
        episodeId,
        kind,
        // отмечается одна граница за нажатие: вторую сервер берёт из прошлой отметки
        ...(edge === 'start' ? { start_sec: at } : { end_sec: at }),
        duration_sec: Math.round(durationSec),
      })
    },
    [episodeId, markSkip],
  )

  const handleClearSkips = useCallback(() => {
    if (episodeId) clearSkips.mutate({ episodeId, kind: 'all' })
  }, [episodeId, clearSkips])

  const handleSkipMode = useCallback(
    (mode: SkipMode) => saveSettings.mutate({ skip_mode: mode }),
    [saveSettings],
  )

  /**
   * Пропуск — это перемотка, и она должна дойти до сервера сразу: иначе перезагрузка
   * страницы через пару секунд вернёт зрителя ровно туда, откуда он только что ушёл.
   */
  const handleSkipped = useCallback(
    (positionSec: number, durationSec: number) => {
      if (!episodeId || positionSec < 1) return
      lastSent.current = Date.now()
      saveProgress.mutate(
        {
          episodeId,
          position_sec: Math.floor(positionSec),
          duration_sec: durationSec > 0 ? Math.floor(durationSec) : undefined,
          mirror_id: ticket.data?.mirror_id,
        },
        { onSuccess: (res) => setSavedAt(res.position_label) },
      )
    },
    [episodeId, saveProgress, ticket.data?.mirror_id],
  )

  // качество меняют во время просмотра, поэтому новый билет должен продолжить,
  // а не встать на паузу. Признак живёт до конца серии: дальше решает автозапуск
  const resumePlayback = quality !== undefined

  if (lookup.isLoading || (detail.isLoading && !detail.data)) return <PlayerSkeleton />

  if (lookup.error || !lookup.data) {
    const notFound = lookup.error instanceof ApiError && lookup.error.status === 404
    return (
      <PageShell withFooter>
        <div className="page-shell py-20">
          <ErrorPanel
            error={lookup.error}
            onRetry={notFound ? undefined : () => lookup.refetch()}
            title={notFound ? 'Такой серии нет' : 'Серия не загрузилась'}
          />
        </div>
      </PageShell>
    )
  }

  const episode = detail.data
  const anime = episode?.anime
  const watched = episode?.progress?.is_watched ?? false

  const meta = [
    episode?.duration_sec ? `${Math.round(episode.duration_sec / 60)} мин` : '',
    episode?.aired_at
      ? `Вышел ${new Date(episode.aired_at).toLocaleDateString('ru-RU', {
          day: 'numeric',
          month: 'long',
        })}`
      : '',
    mirrors.data?.total ? `Собрано из ${sourcesLabelGenitive(mirrors.data.total)}` : '',
  ].filter(Boolean)

  return (
    <PageShell withFooter withStreaks={false} bareOnTv>
      <div className="page-shell flex flex-col gap-9 pb-24 pt-[52px]">
        {/* Всё вокруг плеера на телевизоре скрыто: сам плеер уходит в кинозал
            (fixed inset-0), а крошки, заголовок и таблица зеркал остались бы за ним
            и лишь давали пульту десятки бесполезных остановок фокуса. */}
        <nav className="flex flex-wrap items-center gap-2.5 font-mono text-mono text-fg-dim tv:hidden">
          <Link
            to={`/anime/${anime?.slug || animeId}`}
            className="flex items-center gap-2 text-fg-muted transition-colors hover:text-fg"
          >
            <ChevronLeft size={14} aria-hidden />
            {anime?.title ?? 'К тайтлу'}
          </Link>
          <span aria-hidden>/</span>
          <span>Сезон {seasonNo}</span>
          <span aria-hidden>/</span>
          <span className="text-accent-3">Эпизод {episode?.display_number ?? episodeNo}</span>
        </nav>

        <div className="flex flex-wrap items-end justify-between gap-6 tv:hidden">
          <div className="flex flex-col gap-2.5">
            <h1 className="text-h4 font-semibold text-fg lg:text-stat-lg">
              Эпизод {episode?.display_number ?? episodeNo}
              {episode?.title ? ` · ${episode.title}` : ''}
            </h1>
            <p className="flex flex-wrap items-center gap-3.5 font-mono text-mono text-fg-muted">
              {meta.map((part, index) => (
                <span key={part} className="flex items-center gap-3.5">
                  {index > 0 && <span className="text-fg-dim">·</span>}
                  {part}
                </span>
              ))}
            </p>
          </div>

          {ticket.data && (
            <span className="flex items-center gap-2 rounded-pill bg-surface px-3.5 py-[7px]">
              <span className="h-[7px] w-[7px] rounded-full bg-success" aria-hidden />
              <span className="font-mono text-mono-sm text-fg-muted">
                Поток стабилен{ticket.data.quality && ` · ${ticket.data.quality}`}
              </span>
            </span>
          )}
        </div>

        <div className="flex w-full flex-col gap-6 lg:flex-row lg:items-start">
          <div className="flex min-w-0 flex-1 flex-col gap-[30px]">
            {ticket.error ? (
              <ErrorPanel
                error={ticket.error}
                onRetry={() => ticket.refetch()}
                title="Поток не запустился"
              />
            ) : ticket.isLoading || !ticket.data ? (
              <div className="aspect-video w-full rounded-lg skeleton-shimmer" />
            ) : (
              <VideoPlayer
                ticket={ticket.data}
                poster={episodePreview(episodeId) ?? undefined}
                skips={skips.data?.items}
                skipMode={skipMode}
                onSkipModeChange={handleSkipMode}
                onMarkSkip={handleMarkSkip}
                onClearSkips={handleClearSkips}
                hasUserSkips={Boolean(skips.data?.items.some((item) => item.is_user))}
                onSkipped={handleSkipped}
                onDurationKnown={setPlayedDuration}
                startAtSec={startAt}
                onProgress={handleProgress}
                onEnded={handleEnded}
                onFatalError={() => ticket.refetch()}
                onPrev={prevNumber ? () => goToEpisode(prevNumber) : undefined}
                onNext={nextNumber ? () => goToEpisode(nextNumber) : undefined}
                onQualityChange={handleQualityChange}
                autoStart={resumePlayback}
                onExit={() => navigate(-1)}
                countdown={countdown}
                onCountdownCancel={() => setCountdown(null)}
              />
            )}

            <MirrorTable
              className="tv:hidden"
              data={mirrors.data}
              selectedId={ticket.data?.mirror_id ?? mirrors.data?.selected_mirror_id ?? undefined}
              onSelect={setMirrorId}
              isLoading={mirrors.isLoading}
              isFetching={mirrors.isFetching}
              error={mirrors.error}
              onRescan={() => mirrors.refetch()}
            />

            <div className="flex flex-wrap items-center gap-3 tv:hidden">
              <Button
                onClick={() =>
                  episodeId && markWatched.mutate({ episodeId, watched: !watched })
                }
                loading={markWatched.isPending}
                variant={watched ? 'ghost' : 'primary'}
                leftIcon={<Check size={15} />}
              >
                {watched ? 'Просмотрено' : 'Отметить просмотренным'}
              </Button>

              {ticket.data?.download_enabled && (
                <a
                  href={ticket.data.playback_url}
                  download
                  className="inline-flex items-center gap-2 rounded border border-border px-5 py-3 text-ui font-medium text-fg transition-colors hover:border-fg-dim hover:bg-surface-2"
                >
                  <Download size={15} aria-hidden />
                  Скачать
                </a>
              )}

              <Button
                variant="ghost"
                onClick={() =>
                  episodeId &&
                  ticket.data &&
                  reportMirror.mutate({ episodeId, mirrorId: ticket.data.mirror_id })
                }
                loading={reportMirror.isPending}
                disabled={!ticket.data}
                leftIcon={<Flag size={15} />}
                className={cn(!reportMirror.isSuccess && 'text-danger')}
              >
                {reportMirror.isSuccess ? 'Жалоба отправлена' : 'Источник не работает'}
              </Button>

              <span className="ml-auto flex items-center gap-[7px] font-mono text-mono-sm text-fg-dim">
                <History size={13} aria-hidden />
                {savedAt
                  ? `Прогресс сохранён · ${savedAt}`
                  : startAt > 0
                    ? `Продолжаем с ${positionLabel(startAt)}`
                    : 'Прогресс сохраняется автоматически'}
              </span>
            </div>
          </div>

          <NextEpisodesPanel
            data={next.data}
            animeId={anime?.id ?? Number(animeId)}
            seasonNo={seasonNo}
            isLoading={next.isLoading}
            autoplay={autoplay}
            onAutoplay={setAutoplay}
            countdown={countdown}
            className="tv:hidden"
          />
        </div>
      </div>
    </PageShell>
  )
}

function PlayerSkeleton() {
  return (
    <PageShell withFooter withStreaks={false} bareOnTv>
      <div className="page-shell flex flex-col gap-9 pb-24 pt-[52px]">
        <div className="h-4 w-64 rounded skeleton-shimmer" />
        <div className="h-9 w-[520px] max-w-full rounded skeleton-shimmer" />
        <div className="flex flex-col gap-6 lg:flex-row">
          <div className="flex min-w-0 flex-1 flex-col gap-[30px]">
            <div className="aspect-video w-full rounded-lg skeleton-shimmer" />
            <div className="h-52 w-full rounded-lg skeleton-shimmer" />
          </div>
          <div className="flex w-full flex-col gap-2.5 lg:w-[360px]">
            <div className="h-14 w-full rounded-lg skeleton-shimmer" />
            {[0, 1, 2, 3].map((i) => (
              <div key={i} className="h-[82px] w-full rounded-lg skeleton-shimmer" />
            ))}
          </div>
        </div>
      </div>
    </PageShell>
  )
}
