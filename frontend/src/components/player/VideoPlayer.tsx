import { useCallback, useEffect, useRef, useState } from 'react'
import Captions from 'lucide-react/dist/esm/icons/captions'
import ChevronsRight from 'lucide-react/dist/esm/icons/chevrons-right'
import Maximize from 'lucide-react/dist/esm/icons/maximize'
import Pause from 'lucide-react/dist/esm/icons/pause'
import PictureInPicture2 from 'lucide-react/dist/esm/icons/picture-in-picture-2'
import Play from 'lucide-react/dist/esm/icons/play'
import SkipBack from 'lucide-react/dist/esm/icons/skip-back'
import SkipForward from 'lucide-react/dist/esm/icons/skip-forward'
import Volume2 from 'lucide-react/dist/esm/icons/volume-2'
import VolumeX from 'lucide-react/dist/esm/icons/volume-x'

import { PlayerMenu } from '@/components/player/PlayerMenu'
import type { PlayerMenuOption } from '@/components/player/PlayerMenu'
import type { StreamTicket } from '@/features/player/types'
import { cn } from '@/shared/lib/cn'
import { Button } from '@/ui/Button'

export interface VideoPlayerProps {
  ticket: StreamTicket
  /** Постер показывается, пока не пришёл первый кадр. */
  poster?: string
  introEndSec?: number | null
  startAtSec: number
  onProgress: (positionSec: number, durationSec: number) => void
  onEnded: () => void
  onFatalError: () => void
  onPrev?: () => void
  onNext?: () => void
  /**
   * Качество отдельной ссылкой: у таких источников выбор — это новый билет,
   * поэтому решение принимает страница, а не плеер. Позиция передаётся с ним,
   * чтобы вернуться ровно туда, где смотрели.
   */
  onQualityChange?: (quality: string, positionSec: number) => void
  /**
   * Запустить сразу после готовности. Нужно там, где плеер пересоздаётся не по воле
   * зрителя: смена качества на источниках с отдельными ссылками уносит его вместе
   * с билетом, и без этого флага видео молча вставало бы на паузу.
   */
  autoStart?: boolean
  className?: string
}

/** Ступени скорости: до трёхкратной, с половинным шагом на быстром конце. */
const SPEEDS = [0.5, 0.75, 1, 1.25, 1.5, 1.75, 2, 2.5, 3]
const SPEED_KEY = 'ah:playback-rate'
const AUTO_LEVEL = 'auto'

function speedLabel(rate: number): string {
  return `${rate}×`.replace('.', ',')
}

function storedSpeed(): number {
  const raw = Number(window.localStorage.getItem(SPEED_KEY))
  return SPEEDS.includes(raw) ? raw : 1
}

interface Level {
  index: number
  label: string
}

function timeLabel(sec: number): string {
  if (!Number.isFinite(sec) || sec < 0) return '0:00'
  const total = Math.floor(sec)
  const h = Math.floor(total / 3600)
  const m = Math.floor((total % 3600) / 60)
  const s = total % 60
  const mm = h > 0 ? String(m).padStart(2, '0') : String(m)
  return `${h > 0 ? `${h}:` : ''}${mm}:${String(s).padStart(2, '0')}`
}

const ICON_BTN = 'text-fg/90 transition-opacity hover:opacity-70 disabled:opacity-30'

export function VideoPlayer({
  ticket,
  poster,
  introEndSec,
  startAtSec,
  onProgress,
  onEnded,
  onFatalError,
  onPrev,
  onNext,
  onQualityChange,
  autoStart = false,
  className,
}: VideoPlayerProps) {
  const videoRef = useRef<HTMLVideoElement>(null)
  const wrapRef = useRef<HTMLDivElement>(null)
  const seekedOnce = useRef(false)
  const hlsRef = useRef<import('hls.js').default | undefined>(undefined)

  const [playing, setPlaying] = useState(false)
  const [current, setCurrent] = useState(startAtSec)
  const [duration, setDuration] = useState(ticket.duration_sec ?? 0)
  const [buffered, setBuffered] = useState(0)
  const [volume, setVolume] = useState(1)
  const [muted, setMuted] = useState(false)
  const [waiting, setWaiting] = useState(true)
  const [subsOn, setSubsOn] = useState(false)
  const [controlsShown, setControlsShown] = useState(true)
  const [speed, setSpeed] = useState(storedSpeed)
  // уровни мастер-плейлиста: их видит только плеер, сервер о них не знает
  const [levels, setLevels] = useState<Level[]>([])
  const [levelChoice, setLevelChoice] = useState(AUTO_LEVEL)
  const [autoLevelLabel, setAutoLevelLabel] = useState('')

  const hideTimer = useRef<number | undefined>(undefined)

  // Позицию отдаём наружу через ref-колбэк, чтобы таймер сохранения не пересоздавался
  const progressRef = useRef(onProgress)
  progressRef.current = onProgress

  /**
   * Обработчик фатальной ошибки тоже держим в ref. Иначе он попадает в зависимости
   * эффекта ниже, а приходит он новой функцией на каждый рендер — и любая мелочь
   * вроде автоскрытия панели управления пересоздавала бы hls.js, сбрасывая
   * воспроизведение на нулевую секунду.
   */
  const fatalRef = useRef(onFatalError)
  fatalRef.current = onFatalError

  // выбранная скорость нужна обработчику метаданных, но пересоздавать его из-за неё незачем
  const speedRef = useRef(speed)
  speedRef.current = speed

  /**
   * Смена качества или зеркала меняет источник, а вместе с ним останавливает
   * воспроизведение. Если до подмены смотрели — продолжаем с той же секунды сами.
   */
  const resumeRef = useRef(autoStart)

  /** hls.js подключается только там, где нет родного HLS (Safari умеет сам). */
  useEffect(() => {
    const video = videoRef.current
    if (!video) return

    seekedOnce.current = false
    setWaiting(true)
    setLevels([])
    setLevelChoice(AUTO_LEVEL)
    setAutoLevelLabel('')

    let destroyed = false
    let hls: import('hls.js').default | undefined

    async function attach() {
      if (!video) return
      if (ticket.kind !== 'hls') {
        video.src = ticket.playback_url
        return
      }

      /**
       * Сначала hls.js и только потом родной HLS: Chrome отвечает на canPlayType
       * для m3u8 «maybe», но проигрывать его не умеет — по этой проверке плеер
       * молча вставал бы с пустым кадром. Родной путь остаётся для Safari.
       */
      const { default: Hls } = await import('hls.js')
      if (destroyed) return
      if (!Hls.isSupported()) {
        video.src = ticket.playback_url
        return
      }

      hls = new Hls({ enableWorker: true, lowLatencyMode: false })
      hlsRef.current = hls
      hls.loadSource(ticket.playback_url)
      hls.attachMedia(video)

      // Уровни известны только после разбора мастер-плейлиста, а какой из них
      // выбрала автоматика — только после переключения; и то и другое нужно меню
      hls.on(Hls.Events.MANIFEST_PARSED, (_event, data) => {
        if (destroyed) return
        setLevels(
          data.levels.map((level, index) => ({
            index,
            label: level.height ? `${level.height}p` : `${Math.round(level.bitrate / 1000)} кбит`,
          })),
        )
      })
      hls.on(Hls.Events.LEVEL_SWITCHED, (_event, data) => {
        if (destroyed) return
        const height = hls?.levels[data.level]?.height
        setAutoLevelLabel(height ? `${height}p` : '')
      })

      hls.on(Hls.Events.ERROR, (_event, data) => {
        if (!data.fatal) return
        if (data.type === Hls.ErrorTypes.NETWORK_ERROR) hls?.startLoad()
        else if (data.type === Hls.ErrorTypes.MEDIA_ERROR) hls?.recoverMediaError()
        else fatalRef.current()
      })
    }

    void attach()

    return () => {
      destroyed = true
      resumeRef.current = !video.paused && !video.ended
      hls?.destroy()
      hlsRef.current = undefined
      video.removeAttribute('src')
      video.load()
    }
  }, [ticket.playback_url, ticket.kind])

  /**
   * Скорость переживает и смену серии, и перезагрузку страницы.
   *
   * Вместе с playbackRate задаём defaultPlaybackRate: загрузка нового источника
   * возвращает скорость именно к нему, а hls.js подменяет источник уже после того,
   * как этот эффект отработал, — иначе выбранная скорость молча сбрасывалась бы на «1×».
   */
  useEffect(() => {
    const video = videoRef.current
    if (video) {
      video.defaultPlaybackRate = speed
      video.playbackRate = speed
    }
    window.localStorage.setItem(SPEED_KEY, String(speed))
  }, [speed, ticket.playback_url])

  // Позиция восстанавливается один раз на билет: при смене зеркала кадр не должен прыгать
  const handleLoadedMetadata = useCallback(() => {
    const video = videoRef.current
    if (!video) return
    // источник только что сменился, а вместе с ним сбросилась и скорость
    if (video.playbackRate !== speedRef.current) video.playbackRate = speedRef.current
    if (Number.isFinite(video.duration) && video.duration > 0) setDuration(video.duration)
    if (!seekedOnce.current && startAtSec > 0 && startAtSec < (video.duration || Infinity)) {
      video.currentTime = startAtSec
    }
    seekedOnce.current = true

    if (resumeRef.current) {
      resumeRef.current = false
      void video.play().catch(() => undefined)
    }
  }, [startAtSec])

  const handleTimeUpdate = useCallback(() => {
    const video = videoRef.current
    if (!video) return
    setCurrent(video.currentTime)
    if (video.buffered.length) {
      setBuffered(video.buffered.end(video.buffered.length - 1))
    }
    progressRef.current(video.currentTime, video.duration || duration)
  }, [duration])

  const togglePlay = useCallback(() => {
    const video = videoRef.current
    if (!video) return
    if (video.paused) void video.play().catch(() => undefined)
    else video.pause()
  }, [])

  const seekTo = useCallback((sec: number) => {
    const video = videoRef.current
    if (!video) return
    video.currentTime = Math.max(0, sec)
  }, [])

  const revealControls = useCallback(() => {
    setControlsShown(true)
    window.clearTimeout(hideTimer.current)
    hideTimer.current = window.setTimeout(() => setControlsShown(false), 2800)
  }, [])

  useEffect(() => () => window.clearTimeout(hideTimer.current), [])

  useEffect(() => {
    const video = videoRef.current
    if (video) video.volume = volume
  }, [volume])

  // Пробелом и стрелками управляют, только когда фокус не в поле ввода
  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      const tag = (event.target as HTMLElement | null)?.tagName
      if (tag === 'INPUT' || tag === 'TEXTAREA') return
      if (event.code === 'Space') {
        event.preventDefault()
        togglePlay()
      } else if (event.code === 'ArrowRight') {
        seekTo((videoRef.current?.currentTime ?? 0) + 10)
      } else if (event.code === 'ArrowLeft') {
        seekTo((videoRef.current?.currentTime ?? 0) - 10)
      }
      revealControls()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [togglePlay, seekTo, revealControls])

  /**
   * Качество приходит двумя разными способами. Мастер-плейлист несёт уровни внутри
   * себя — их переключает hls.js, мгновенно и без нового запроса. Источники вроде
   * AniLibria дают на каждое качество свою ссылку, и там выбор означает новый билет.
   */
  const byLevels = levels.length > 1
  const qualityOptions: PlayerMenuOption[] = byLevels
    ? [
        { value: AUTO_LEVEL, label: 'Авто', note: autoLevelLabel },
        ...[...levels].reverse().map((level) => ({
          value: String(level.index),
          label: level.label,
        })),
      ]
    : ticket.qualities.map((quality) => ({ value: quality, label: quality }))

  const hasQualityChoice = byLevels || (ticket.qualities.length > 1 && Boolean(onQualityChange))
  const qualityValue = byLevels ? levelChoice : ticket.quality
  const qualityTrigger = byLevels
    ? levelChoice === AUTO_LEVEL
      ? autoLevelLabel || 'Авто'
      : (levels.find((level) => String(level.index) === levelChoice)?.label ?? 'Авто')
    : ticket.quality

  const chooseQuality = (value: string) => {
    if (byLevels) {
      const hls = hlsRef.current
      if (!hls) return
      hls.currentLevel = value === AUTO_LEVEL ? -1 : Number(value)
      setLevelChoice(value)
      return
    }
    onQualityChange?.(value, videoRef.current?.currentTime ?? 0)
  }

  const showSkipIntro =
    Boolean(introEndSec) && current > 1 && current < (introEndSec ?? 0) && playing

  const pct = duration > 0 ? (current / duration) * 100 : 0
  const bufPct = duration > 0 ? (buffered / duration) * 100 : 0
  const hasSubs = ticket.subtitle_tracks.length > 0

  return (
    <div
      ref={wrapRef}
      onMouseMove={revealControls}
      onMouseLeave={() => setControlsShown(false)}
      className={cn(
        'group relative aspect-video w-full overflow-hidden rounded-lg bg-black',
        className,
      )}
    >
      <video
        ref={videoRef}
        poster={poster || undefined}
        playsInline
        preload="metadata"
        className="h-full w-full bg-black"
        onLoadedMetadata={handleLoadedMetadata}
        onTimeUpdate={handleTimeUpdate}
        onPlay={() => setPlaying(true)}
        onPause={() => setPlaying(false)}
        onWaiting={() => setWaiting(true)}
        onPlaying={() => setWaiting(false)}
        onCanPlay={() => setWaiting(false)}
        onEnded={onEnded}
        onClick={togglePlay}
        onVolumeChange={(e) => setMuted((e.target as HTMLVideoElement).muted)}
      >
        {ticket.subtitle_tracks.map((track) => (
          <track
            key={track.id}
            kind="subtitles"
            src={track.url}
            srcLang={track.lang}
            label={track.label}
            default={track.is_default && subsOn}
          />
        ))}
      </video>

      <span className="pointer-events-none absolute left-6 top-6 flex items-center gap-2 rounded-pill bg-scrim/80 px-3 py-1.5">
        <span className="h-1.5 w-1.5 rounded-full bg-accent-3" aria-hidden />
        <span className="font-mono text-mono-sm text-fg/80">
          {ticket.site_name}
          {ticket.quality && ` · ${ticket.quality}`}
        </span>
      </span>

      {(waiting || !playing) && (
        <button
          type="button"
          onClick={togglePlay}
          aria-label={playing ? 'Пауза' : 'Смотреть'}
          className="absolute left-1/2 top-1/2 flex h-[76px] w-[76px] -translate-x-1/2 -translate-y-1/2 items-center justify-center rounded-pill bg-scrim/60 text-fg transition-transform hover:scale-105"
        >
          {waiting ? (
            <span className="h-7 w-7 animate-spin rounded-full border-2 border-fg/30 border-t-fg" />
          ) : playing ? (
            <Pause size={28} />
          ) : (
            <Play size={28} className="ml-1" />
          )}
        </button>
      )}

      {showSkipIntro && (
        <Button
          size="sm"
          variant="subtle"
          onClick={() => seekTo(introEndSec ?? 0)}
          rightIcon={<ChevronsRight size={14} />}
          className="absolute bottom-[92px] right-6 bg-scrim/85 backdrop-blur-sm"
        >
          Пропустить опенинг
        </Button>
      )}

      <div
        className={cn(
          'absolute inset-x-0 bottom-0 flex flex-col gap-3.5 bg-gradient-to-t from-black/90 to-transparent px-6 pb-5 pt-16 transition-opacity',
          controlsShown || !playing ? 'opacity-100' : 'opacity-0',
        )}
      >
        <div className="relative h-[5px] w-full">
          <div className="absolute inset-0 rounded-pill bg-fg/20" />
          <div
            className="absolute inset-y-0 left-0 rounded-pill bg-fg/30"
            style={{ width: `${bufPct}%` }}
          />
          <div
            className="absolute inset-y-0 left-0 rounded-pill bg-grad-progress"
            style={{ width: `${pct}%` }}
          />
          <input
            type="range"
            min={0}
            max={duration || 0}
            step={1}
            value={current}
            aria-label="Позиция воспроизведения"
            onChange={(e) => {
              const next = Number(e.target.value)
              setCurrent(next)
              seekTo(next)
            }}
            className="absolute inset-0 h-full w-full cursor-pointer opacity-0"
          />
          <span
            aria-hidden
            className="pointer-events-none absolute top-1/2 h-[13px] w-[13px] -translate-x-1/2 -translate-y-1/2 rounded-full bg-fg"
            style={{ left: `${pct}%` }}
          />
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-[18px]">
            <button type="button" onClick={togglePlay} aria-label={playing ? 'Пауза' : 'Смотреть'} className={ICON_BTN}>
              {playing ? <Pause size={20} /> : <Play size={20} />}
            </button>
            <button
              type="button"
              onClick={onPrev}
              disabled={!onPrev}
              aria-label="Предыдущая серия"
              className={ICON_BTN}
            >
              <SkipBack size={18} />
            </button>
            <button
              type="button"
              onClick={onNext}
              disabled={!onNext}
              aria-label="Следующая серия"
              className={ICON_BTN}
            >
              <SkipForward size={18} />
            </button>

            <span className="flex items-center gap-2.5">
              <button
                type="button"
                aria-label={muted ? 'Включить звук' : 'Выключить звук'}
                onClick={() => {
                  const video = videoRef.current
                  if (video) video.muted = !video.muted
                }}
                className={ICON_BTN}
              >
                {muted || volume === 0 ? <VolumeX size={18} /> : <Volume2 size={18} />}
              </button>
              <input
                type="range"
                min={0}
                max={1}
                step={0.05}
                value={muted ? 0 : volume}
                aria-label="Громкость"
                onChange={(e) => {
                  const next = Number(e.target.value)
                  setVolume(next)
                  const video = videoRef.current
                  if (video) video.muted = next === 0
                }}
                className="h-1 w-[74px] cursor-pointer appearance-none rounded-pill bg-fg/20 accent-fg"
              />
            </span>

            <span className="font-mono text-mono tabular-nums text-fg/80">
              {timeLabel(current)} / {timeLabel(duration)}
            </span>
          </div>

          <div className="flex items-center gap-4">
            <PlayerMenu
              trigger={speedLabel(speed)}
              title="Скорость"
              options={SPEEDS.map((rate) => ({
                value: String(rate),
                label: speedLabel(rate),
                note: rate === 1 ? 'обычная' : undefined,
              }))}
              value={String(speed)}
              onSelect={(value) => setSpeed(Number(value))}
            />

            {hasQualityChoice ? (
              <PlayerMenu
                trigger={qualityTrigger || 'Качество'}
                title="Качество"
                options={qualityOptions}
                value={qualityValue}
                onSelect={chooseQuality}
              />
            ) : (
              ticket.quality && (
                <span className="rounded border border-fg/20 px-2 py-1 font-mono text-mono-sm text-fg">
                  {ticket.quality}
                </span>
              )
            )}
            {hasSubs && (
              <button
                type="button"
                onClick={() => {
                  setSubsOn((prev) => {
                    const next = !prev
                    const tracks = videoRef.current?.textTracks
                    if (tracks) {
                      for (let i = 0; i < tracks.length; i += 1) {
                        tracks[i].mode = next && i === 0 ? 'showing' : 'disabled'
                      }
                    }
                    return next
                  })
                }}
                aria-pressed={subsOn}
                className="flex items-center gap-1.5"
              >
                <Captions size={17} className={subsOn ? 'text-accent-3' : 'text-fg/90'} />
                <span
                  className={cn(
                    'font-mono text-mono-sm uppercase',
                    subsOn ? 'text-accent-3' : 'text-fg/70',
                  )}
                >
                  {ticket.subtitle_tracks[0]?.lang || 'sub'}
                </span>
              </button>
            )}
            <button
              type="button"
              aria-label="Картинка в картинке"
              onClick={() => {
                const video = videoRef.current
                if (video && document.pictureInPictureEnabled) {
                  void (document.pictureInPictureElement
                    ? document.exitPictureInPicture()
                    : video.requestPictureInPicture()
                  ).catch(() => undefined)
                }
              }}
              className={ICON_BTN}
            >
              <PictureInPicture2 size={17} />
            </button>
            <button
              type="button"
              aria-label="На весь экран"
              onClick={() => {
                const wrap = wrapRef.current
                if (!wrap) return
                void (document.fullscreenElement
                  ? document.exitFullscreen()
                  : wrap.requestFullscreen()
                ).catch(() => undefined)
              }}
              className={ICON_BTN}
            >
              <Maximize size={17} />
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
