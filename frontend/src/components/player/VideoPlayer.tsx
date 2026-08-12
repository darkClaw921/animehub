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
import type { SkipSegment, StreamTicket } from '@/features/player/types'
import { cn } from '@/shared/lib/cn'
import { isTvDensity, TV_KEY } from '@/shared/lib/density'
import type { SkipMode } from '@/shared/types/domain'
import { Button } from '@/ui/Button'

export interface VideoPlayerProps {
  ticket: StreamTicket
  /** Постер показывается, пока не пришёл первый кадр. */
  poster?: string
  /** Отрезки для пропуска: опенинг, эндинг, вступление, анонс. */
  skips?: SkipSegment[]
  skipMode?: SkipMode
  onSkipModeChange?: (mode: SkipMode) => void
  /** Отметка зрителя: одна граница за нажатие, позиция берётся текущая. */
  onMarkSkip?: (
    kind: SkipSegment['kind'],
    edge: 'start' | 'end',
    positionSec: number,
    durationSec: number,
  ) => void
  onClearSkips?: () => void
  hasUserSkips?: boolean
  /** Пропуск состоялся: позицию стоит записать сразу, не дожидаясь очередного такта. */
  onSkipped?: (positionSec: number, durationSec: number) => void
  /**
   * Фактическая длительность файла. Известна только после метаданных, а нужна снаружи:
   * тайминги пропуска запрашиваются именно под неё.
   */
  onDurationKnown?: (durationSec: number) => void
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
  /** Кнопка «Назад» пульта, когда снимать больше нечего: ни полного экрана, ни панели. */
  onExit?: () => void
  /**
   * Отсчёт до следующей серии. Живёт он на странице, а показывать его обязан плеер:
   * боковая панель не видна ни в полном экране, ни в режиме кинозала на телевизоре,
   * то есть ровно тогда, когда серия и заканчивается.
   */
  countdown?: number | null
  onCountdownCancel?: () => void
  className?: string
}

/** Ступени скорости: до трёхкратной, с половинным шагом на быстром конце. */
const SPEEDS = [0.5, 0.75, 1, 1.25, 1.5, 1.75, 2, 2.5, 3]

const SKIPPED_LABELS: Record<string, string> = {
  opening: 'Опенинг пропущен',
  ending: 'Эндинг пропущен',
  recap: 'Вступление пропущено',
  preview: 'Анонс пропущен',
}

const SKIP_MODES: { value: SkipMode; label: string }[] = [
  { value: 'off', label: 'Не предлагать' },
  { value: 'button', label: 'Кнопкой' },
  { value: 'auto_opening', label: 'Опенинг — сам' },
  { value: 'auto_all', label: 'Всё — сам' },
]
const SPEED_KEY = 'ah:playback-rate'
const AUTO_LEVEL = 'auto'
/** Сколько панель управления живёт после последнего действия зрителя. */
const HIDE_AFTER_MS = 2800

/* Перемотка стрелками. Базовый шаг взят из docs/design-notes.md — там описан полный
   набор горячих клавиш, который до сих пор не был реализован. Разгон нужен пульту:
   одиночными пятисекундными шагами до нужной минуты пришлось бы нажать двенадцать раз,
   а серия быстрых нажатий увеличивает шаг втрое за каждый заход. */
const BASE_SEEK_SEC = 5
const MAX_SEEK_SEC = 60
const SEEK_RUN_MS = 400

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

/**
 * Паддинг с равным отрицательным отступом: хит-бокс вырастает, оптическая позиция и
 * расстояния между кнопками не меняются. Без него кнопка равна иконке — замер на
 * телевизоре давал 27×27 при норме 48, а на десктопе было 18×18.
 */
const ICON_BTN =
  'grid place-items-center rounded p-2 -m-2 text-fg/90 transition-opacity hover:opacity-70 disabled:opacity-30 tv:p-3 tv:-m-3'

export function VideoPlayer({
  ticket,
  poster,
  skips,
  skipMode = 'button',
  onSkipModeChange,
  onMarkSkip,
  onClearSkips,
  hasUserSkips = false,
  onSkipped,
  onDurationKnown,
  startAtSec,
  onProgress,
  onEnded,
  onFatalError,
  onPrev,
  onNext,
  onQualityChange,
  autoStart = false,
  onExit,
  countdown = null,
  onCountdownCancel,
  className,
}: VideoPlayerProps) {
  const hasSubs = ticket.subtitle_tracks.length > 0
  // Забирать фокус на кнопку уместно только с пультом: там это экономит навигацию,
  // а мышью работающему зрителю перехват фокуса только мешает.
  const [tvDensity] = useState(isTvDensity)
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
  // Полоса перемотки — прозрачный input поверх нарисованного трека, и в фокусе она
  // ничем себя не выдаёт. Состояние нужно, чтобы подсветить сам трек.
  const [seekFocused, setSeekFocused] = useState(false)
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

  const durationKnownRef = useRef(onDurationKnown)
  durationKnownRef.current = onDurationKnown
  const skippedRef = useRef(onSkipped)
  skippedRef.current = onSkipped

  /**
   * Отрезки и режим пропуска — тоже через ref: они меняются, когда приходит ответ сервера,
   * а эффект hls.js от них не зависит и пересоздаваться не должен.
   */
  const skipsRef = useRef(skips)
  skipsRef.current = skips
  const skipModeRef = useRef(skipMode)
  skipModeRef.current = skipMode

  /**
   * Отрезки, которые уже пропускались на этом билете. Нужны от двух бед сразу:
   * timeupdate приходит четыре раза в секунду и успел бы прыгнуть дважды, а зритель,
   * вернувшийся в заставку вручную, не должен быть выброшен из неё снова.
   */
  const consumedRef = useRef<Set<string>>(new Set())
  const lastTimeRef = useRef(0)
  const [skipped, setSkipped] = useState<{ label: string; back: number } | null>(null)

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
    consumedRef.current = new Set()
    setSkipped(null)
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
    if (Number.isFinite(video.duration) && video.duration > 0) {
      setDuration(video.duration)
      durationKnownRef.current?.(video.duration)
    }
    if (!seekedOnce.current && startAtSec > 0 && startAtSec < (video.duration || Infinity)) {
      video.currentTime = startAtSec
    }
    seekedOnce.current = true

    if (resumeRef.current) {
      resumeRef.current = false
      void video.play().catch(() => undefined)
    }
  }, [startAtSec])

  /** Пропуск без спроса — только по точному отрезку и только один раз на серию. */
  const autoSkip = useCallback((video: HTMLVideoElement) => {
    const mode = skipModeRef.current
    if (mode === 'off' || mode === 'button') return
    if (video.seeking || video.paused) return

    const at = video.currentTime
    const seg = (skipsRef.current ?? []).find((s) => at >= s.start_sec && at < s.end_sec - 1)
    if (!seg || !seg.auto_ok || consumedRef.current.has(seg.kind)) return
    // эндинг сам пропускается только в самом смелом режиме: его музыку слушают намеренно
    if (seg.kind === 'ending' && mode !== 'auto_all') return
    // «дальше только титры»: перематывать некуда, за переход отвечает автовоспроизведение
    if (seg.action === 'next') return

    // помечаем до перемотки: timeupdate приходит четыре раза в секунду и успел бы прыгнуть дважды
    consumedRef.current.add(seg.kind)
    video.currentTime = seg.end_sec
    setSkipped({ label: SKIPPED_LABELS[seg.kind] ?? 'Отрезок пропущен', back: seg.start_sec })
    skippedRef.current?.(seg.end_sec, video.duration || 0)
  }, [])

  // столько же живёт «Отменить» в списках: меньше — и зритель не успевает решить,
  // что пропуск был лишним, а плашка уже исчезла
  useEffect(() => {
    if (!skipped) return
    const timer = window.setTimeout(() => setSkipped(null), 8000)
    return () => window.clearTimeout(timer)
  }, [skipped])

  const handleTimeUpdate = useCallback(() => {
    const video = videoRef.current
    if (!video) return
    setCurrent(video.currentTime)
    if (video.buffered.length) {
      setBuffered(video.buffered.end(video.buffered.length - 1))
    }
    autoSkip(video)
    lastTimeRef.current = video.currentTime
    progressRef.current(video.currentTime, video.duration || duration)
  }, [autoSkip, duration])

  /**
   * Перемотка назад внутрь заставки — это просьба её посмотреть, а не промах.
   * Отрезок помечается пропущенным, чтобы автоматика не выбросила зрителя оттуда снова;
   * кнопка при этом остаётся, уйти можно вручную.
   */
  const handleSeeked = useCallback(() => {
    const video = videoRef.current
    if (!video || video.currentTime >= lastTimeRef.current) return
    const inside = (skipsRef.current ?? []).find(
      (seg) => video.currentTime >= seg.start_sec && video.currentTime < seg.end_sec,
    )
    if (inside) consumedRef.current.add(inside.kind)
    lastTimeRef.current = video.currentTime
  }, [])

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

  const toggleMute = useCallback(() => {
    const video = videoRef.current
    if (video) video.muted = !video.muted
  }, [])

  const nudgeVolume = useCallback((delta: number) => {
    setVolume((prev) => {
      const next = Math.min(1, Math.max(0, Math.round((prev + delta) * 20) / 20))
      const video = videoRef.current
      // Шаг громкости вверх заодно снимает mute: иначе кнопка «громче» на пульте
      // ничего не делает, и это выглядит поломкой
      if (video && next > 0) video.muted = false
      return next
    })
  }, [])

  const toggleSubs = useCallback(() => {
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
  }, [])

  const toggleFullscreen = useCallback(() => {
    const wrap = wrapRef.current
    if (!wrap) return
    void (
      document.fullscreenElement ? document.exitFullscreen() : wrap.requestFullscreen()
    ).catch(() => undefined)
  }, [])

  const seekRun = useRef({ at: 0, step: BASE_SEEK_SEC, dir: 0 })

  /** Шаг очередной перемотки с учётом разгона: подряд идущие нажатия в одну сторону
   *  утраивают его, пауза или смена направления сбрасывают к базовому. */
  const nextSeekStep = useCallback((dir: number) => {
    const now = performance.now()
    const run = seekRun.current
    const continues = now - run.at < SEEK_RUN_MS && run.dir === dir
    run.step = continues ? Math.min(run.step * 3, MAX_SEEK_SEC) : BASE_SEEK_SEC
    run.at = now
    run.dir = dir
    return run.step
  }, [])

  /**
   * Гасить панель только если внутри неё нет фокуса. Иначе автоскрытие и уход курсора
   * прячут элемент, на котором стоит фокус, браузер сбрасывает фокус в body — и зритель
   * с пульта остаётся ни на чём.
   */
  const hideUnlessFocused = useCallback(() => {
    const wrap = wrapRef.current
    if (wrap && wrap.contains(document.activeElement)) return
    setControlsShown(false)
  }, [])

  const armHide = useCallback(() => {
    window.clearTimeout(hideTimer.current)
    hideTimer.current = window.setTimeout(hideUnlessFocused, HIDE_AFTER_MS)
  }, [hideUnlessFocused])

  const revealControls = useCallback(() => {
    setControlsShown(true)
    armHide()
  }, [armHide])

  useEffect(() => () => window.clearTimeout(hideTimer.current), [])

  useEffect(() => {
    const video = videoRef.current
    if (video) video.volume = volume
  }, [volume])

  /**
   * Пробел и стрелки действуют, только когда фокус не в поле ввода и не на слайдере —
   * у перемотки и громкости своя раскладка, иначе шаг удвоился бы.
   *
   * А вот панель показываем почти при любом нажатии, до разбора самой клавиши. Раньше
   * проверка на INPUT стояла выше вызова и отсекала слайдеры вместе с текстовыми полями,
   * а полоса перемотки — первая остановка табуляции в плеере: встав на неё, зритель
   * с пульта уже никак не мог вернуть скрытую панель.
   * Исключение — «Назад»: это жест закрытия, и будить им интерфейс незачем.
   */
  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      const el = event.target as HTMLElement | null
      const tag = el?.tagName
      const slider = tag === 'INPUT' && (el as HTMLInputElement).type === 'range'
      if (tag === 'TEXTAREA' || el?.isContentEditable || (tag === 'INPUT' && !slider)) return

      const at = () => videoRef.current?.currentTime ?? 0
      const done = () => event.preventDefault()

      // «Назад» разбирается раньше показа панели: это жест закрытия, и будить им интерфейс
      // неправильно — иначе нажатие одновременно и показывало бы панель, и снимало слой.
      if (event.keyCode === TV_KEY.backWebOs || event.keyCode === TV_KEY.backTizen) {
        done()
        if (document.fullscreenElement) void document.exitFullscreen().catch(() => undefined)
        else if (controlsShown && playing) setControlsShown(false)
        else onExit?.()
        return
      }

      revealControls()

      // Остальные кнопки пульта приходят только числовым keyCode: имён в event.key у них нет
      switch (event.keyCode) {
        case TV_KEY.playPause:
        case TV_KEY.pause:
        case TV_KEY.playPauseTizen:
          done()
          togglePlay()
          return
        case TV_KEY.fastForward:
          done()
          seekTo(at() + 30)
          return
        case TV_KEY.rewind:
          done()
          seekTo(at() - 30)
          return
      }

      // Стрелки на слайдере не перехватываем: у перемотки и громкости своя раскладка,
      // иначе шаг удвоился бы
      if (slider && (event.key === 'ArrowLeft' || event.key === 'ArrowRight')) return

      /**
       * Две роли стрелок на телевизоре. Панель скрыта — они перематывают и меняют
       * громкость. Панель показана и фокус стоит на кнопке — они должны переносить фокус
       * по панели, поэтому мы их не трогаем и не гасим: дальше сработает либо
       * пространственная навигация платформы, либо наш shim.
       * На десктопе роль всегда одна: там стрелки не средство навигации.
       */
      const wrap = wrapRef.current
      const active = document.activeElement
      const yieldArrows =
        tvDensity &&
        controlsShown &&
        wrap !== null &&
        active !== null &&
        active !== document.body &&
        wrap.contains(active)

      switch (event.key) {
        case ' ':
        case 'k':
        case 'K':
        case 'MediaPlayPause':
          done()
          togglePlay()
          break
        case 'ArrowRight':
          if (yieldArrows) break
          done()
          seekTo(at() + nextSeekStep(1))
          break
        case 'ArrowLeft':
          if (yieldArrows) break
          done()
          seekTo(at() - nextSeekStep(-1))
          break
        case 'j':
        case 'J':
          done()
          seekTo(at() - 10)
          break
        case 'l':
        case 'L':
          done()
          seekTo(at() + 10)
          break
        case 'ArrowUp':
          if (yieldArrows) break
          done()
          nudgeVolume(0.05)
          break
        case 'ArrowDown':
          if (yieldArrows) break
          done()
          nudgeVolume(-0.05)
          break
        case 'm':
        case 'M':
          done()
          toggleMute()
          break
        case 'f':
        case 'F':
          done()
          toggleFullscreen()
          break
        case 'c':
        case 'C':
          if (!hasSubs) break
          done()
          toggleSubs()
          break
        case 'n':
        case 'N':
        case 'MediaTrackNext':
          if (!onNext) break
          done()
          onNext()
          break
        case 'MediaTrackPrevious':
          if (!onPrev) break
          done()
          onPrev()
          break
        case 'Escape':
          // Полный экран браузер снимает сам, нам остаётся слой панели
          if (!document.fullscreenElement && controlsShown && playing) {
            done()
            setControlsShown(false)
          }
          break
        default:
          if (/^[0-9]$/.test(event.key) && duration > 0) {
            done()
            seekTo((duration * Number(event.key)) / 10)
          }
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [
    togglePlay,
    seekTo,
    revealControls,
    nudgeVolume,
    toggleMute,
    toggleSubs,
    toggleFullscreen,
    nextSeekStep,
    onNext,
    onPrev,
    onExit,
    hasSubs,
    duration,
    controlsShown,
    playing,
    tvDensity,
  ])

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

  // Кнопка живёт ровно в границах отрезка: раньше она висела с первой секунды и до
  // конца опенинга, из-за чего предлагала пропустить то, что ещё не началось.
  const activeSkip =
    skipMode === 'off' || !playing
      ? undefined
      : (skips ?? []).find((seg) => current >= seg.start_sec && current < seg.end_sec)
  const showSkip = Boolean(activeSkip) && (activeSkip?.action !== 'next' || Boolean(onNext))

  const pct = duration > 0 ? (current / duration) * 100 : 0
  const bufPct = duration > 0 ? (buffered / duration) * 100 : 0

  return (
    <div
      ref={wrapRef}
      onMouseMove={revealControls}
      onMouseLeave={hideUnlessFocused}
      // Мышь — не единственный способ добраться до панели: с пульта приходит фокус,
      // и на него панель обязана отзываться так же.
      onFocusCapture={revealControls}
      onBlurCapture={armHide}
      className={cn(
        'group relative aspect-video w-full overflow-hidden rounded-lg bg-black',
        // Кинозал на телевизоре: видео занимает весь экран без requestFullscreen(), который
        // на Tizen и части сборок WebOS ненадёжен, — а браузер телевизора и так открыт на
        // весь экран. Замер до этого: 964×542, то есть треть площади панели 1636×957.
        'tv:fixed tv:inset-0 tv:z-50 tv:aspect-auto tv:rounded-none',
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
        onSeeked={handleSeeked}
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

      {showSkip && activeSkip && (
        <Button
          size="sm"
          variant="subtle"
          // С пультом кнопка пропуска должна срабатывать одним OK, без поиска её фокусом
          autoFocus={tvDensity}
          onClick={() => {
            consumedRef.current.add(activeSkip.kind)
            if (activeSkip.action === 'next') {
              onNext?.()
              return
            }
            seekTo(activeSkip.end_sec)
            skippedRef.current?.(activeSkip.end_sec, duration)
          }}
          rightIcon={
            activeSkip.action === 'next' ? <SkipForward size={14} /> : <ChevronsRight size={14} />
          }
          // z-10 обязателен: панель управления идёт следом и своей прозрачной верхней
          // частью накрывает эту кнопку — без слоя она видна, но не нажимается
          className="absolute bottom-[92px] right-6 z-10 bg-scrim/85 outline outline-1 outline-fg/20 backdrop-blur-sm"
        >
          {activeSkip.label}
        </Button>
      )}

      {/* Отсчёт до следующей серии. Раньше он жил только в боковой панели страницы —
          то есть был не виден ни в полном экране, ни в кинозале на телевизоре, ровно
          там, где серия и заканчивается. Кнопка получает фокус сама, чтобы с пульта
          хватило одного нажатия OK. */}
      {countdown !== null && onNext && (
        <div className="absolute bottom-[92px] right-6 z-20 flex flex-col gap-2.5 rounded-lg border border-fg/15 bg-scrim/90 p-4 backdrop-blur-sm tv:bottom-safe-y tv:mb-24">
          <span className="font-mono text-mono-sm uppercase tracking-[1px] text-fg-dim">
            Следующая серия
          </span>
          <span className="text-lead text-fg">Через {countdown} с</span>
          <span className="flex items-center gap-2.5">
            <Button size="sm" autoFocus={tvDensity} onClick={onNext}>
              Смотреть сейчас
            </Button>
            <Button size="sm" variant="ghost" onClick={onCountdownCancel}>
              Отмена
            </Button>
          </span>
        </div>
      )}

      {/* Плашка внутри контейнера, а не общим тостом страницы: в полноэкранном режиме
          браузер показывает только контейнер, и всё нарисованное снаружи пропадает. */}
      {skipped && (
        <div className="absolute bottom-[92px] left-6 z-10 flex items-center gap-3 rounded bg-scrim/85 px-3 py-2 backdrop-blur-sm">
          <span className="text-ui-sm text-fg/85">{skipped.label}</span>
          <button
            type="button"
            onClick={() => {
              seekTo(skipped.back)
              setSkipped(null)
            }}
            className="font-mono text-mono-sm text-accent-3 transition-opacity hover:opacity-80"
          >
            Вернуть
          </button>
        </div>
      )}

      <div
        className={cn(
          'absolute inset-x-0 bottom-0 flex flex-col gap-3.5 bg-gradient-to-t from-black/90 to-transparent px-6 pb-5 pt-16 transition-[opacity,visibility] duration-200',
          // visibility, а не одна opacity: прозрачная панель оставалась в порядке
          // табуляции и ловила клики — двенадцать невидимых остановок для пульта.
          // visibility переключается дискретно, в конце затухания, так что анимация цела.
          controlsShown || !playing ? 'opacity-100' : 'invisible opacity-0',
        )}
      >
        <div
          className={cn(
            // Высоту переключаем мгновенно, без transition: анимация height считает
            // раскладку каждый кадр, а от индикатора фокуса нужна не плавность, а
            // чтобы он был заметен сразу.
            // На телевизоре полоса толще: она же служит хит-боксом для перемотки,
            // а замер давал 8px при норме 48.
            'relative w-full',
            seekFocused
              ? 'h-[10px] outline outline-2 outline-offset-4 outline-fg tv:h-[14px]'
              : 'h-[5px] tv:h-[10px]',
          )}
        >
          <div className="absolute inset-0 rounded-pill bg-fg/20" />
          <div
            className="absolute inset-y-0 left-0 rounded-pill bg-fg/30"
            style={{ width: `${bufPct}%` }}
          />
          {/* Отрезки пропуска поверх прогресса, а не под ним: видно и то, что уже прошло —
              иначе отметка исчезала бы ровно там, где зритель её и поставил. */}
          {duration > 0 &&
            (skips ?? []).map((seg) => (
              <div
                key={`${seg.kind}-${seg.start_sec}`}
                title={`${seg.label} · ${seg.source_label}`}
                className={cn(
                  'pointer-events-none absolute inset-y-0 rounded-pill',
                  seg.is_user ? 'bg-accent-3/85' : 'bg-accent-3/45',
                )}
                style={{
                  left: `${(Math.max(0, seg.start_sec) / duration) * 100}%`,
                  width: `${((Math.min(seg.end_sec, duration) - seg.start_sec) / duration) * 100}%`,
                }}
              />
            ))}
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
            onFocus={() => setSeekFocused(true)}
            onBlur={() => setSeekFocused(false)}
            onKeyDown={(event) => {
              // step={1} нужен мыши для точного перетаскивания, но клавишами так ползти
              // невозможно: до нужной минуты с пульта было бы шестьдесят нажатий.
              const step = event.shiftKey ? 60 : 10
              const known = Number.isFinite(duration) && duration > 0
              let next = current
              if (event.key === 'ArrowRight') next = current + step
              else if (event.key === 'ArrowLeft') next = current - step
              else if (event.key === 'Home') next = 0
              else if (event.key === 'End' && known) next = duration
              else return
              event.preventDefault()
              // Верхнюю границу применяем только когда длительность уже известна:
              // до метаданных duration равен нулю, и clamp выбрасывал бы в начало серии.
              next = Math.max(0, known ? Math.min(next, duration) : next)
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
                  onClick={toggleMute}
                className={ICON_BTN}
              >
                {muted || volume === 0 ? <VolumeX size={18} /> : <Volume2 size={18} />}
              </button>
              {/* На телевизоре ползунка нет: 6px по высоте — негодная цель для пульта,
                  а громкостью там управляют стрелки ↑↓ и аппаратные кнопки самого
                  телевизора. Кнопка mute остаётся. */}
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
                className="h-1 w-[74px] cursor-pointer appearance-none rounded-pill bg-fg/20 accent-fg tv:hidden"
              />
            </span>

            <span className="font-mono text-mono tabular-nums text-fg/80">
              {timeLabel(current)} / {timeLabel(duration)}
            </span>
          </div>

          <div className="flex items-center gap-4">
            {onSkipModeChange && (
              <PlayerMenu
                trigger="Пропуск"
                title="Пропуск заставок"
                options={SKIP_MODES.map((mode) => ({ value: mode.value, label: mode.label }))}
                value={skipMode}
                onSelect={(value) => onSkipModeChange(value as SkipMode)}
                actions={
                  onMarkSkip
                    ? [
                        // Заставка не всегда в начале серии, поэтому границы отмечаются
                        // по отдельности — нажатие там, где она началась, и там, где кончилась.
                        {
                          label: 'Опенинг начинается здесь',
                          onSelect: () => onMarkSkip('opening', 'start', current, duration),
                        },
                        {
                          label: 'Опенинг кончается здесь',
                          onSelect: () => onMarkSkip('opening', 'end', current, duration),
                        },
                        {
                          label: 'Эндинг начинается здесь',
                          onSelect: () => onMarkSkip('ending', 'start', current, duration),
                        },
                        {
                          label: 'Эндинг кончается здесь',
                          onSelect: () => onMarkSkip('ending', 'end', current, duration),
                        },
                        {
                          label: 'Убрать мои отметки',
                          onSelect: () => onClearSkips?.(),
                          disabled: !hasUserSkips,
                        },
                      ]
                    : undefined
                }
              />
            )}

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
                onClick={toggleSubs}
                aria-pressed={subsOn}
                className="flex items-center gap-1.5 rounded p-2 -m-2 tv:p-3 tv:-m-3"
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
              onClick={toggleFullscreen}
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
