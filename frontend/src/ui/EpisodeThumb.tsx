import { useState } from 'react'

import { episodePreview } from '@/ui/PosterArt'

/**
 * Кадр серии фоном плашки. Пока сервер кадр не посчитал, он отдаёт обложку тайтла,
 * а если нет и её — 404, и плашка остаётся такой, какой нарисована в макете:
 * градиент с иконкой воспроизведения.
 */
export interface EpisodeThumbProps {
  episodeId: number
  alt?: string
  /** Затемнение поверх кадра — чтобы иконка и номер серии читались. */
  scrim?: boolean
}

export function EpisodeThumb({ episodeId, alt = '', scrim = true }: EpisodeThumbProps) {
  const [failed, setFailed] = useState(false)
  const src = episodePreview(episodeId)
  if (failed || !src) return null

  return (
    <>
      <img
        src={src}
        alt={alt}
        loading="lazy"
        decoding="async"
        onError={() => setFailed(true)}
        className="absolute inset-0 h-full w-full object-cover"
      />
      {scrim && <span aria-hidden className="absolute inset-0 bg-scrim/45" />}
    </>
  )
}
