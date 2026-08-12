import { useState } from 'react'

import { cn } from '@/shared/lib/cn'

/**
 * Постер тайтла. Картинки лежат на внешних доменах, а политика безопасности страницы
 * пропускает только собственный источник, поэтому они идут через наш прокси /api/v1/img.
 * Пока картинка грузится (и если не загрузилась вовсе) показывается градиентная плашка
 * с первой буквой названия — макет рассчитан на заполненный прямоугольник.
 */
export interface PosterArtProps {
  title: string
  /** Исходный адрес картинки, каким его отдал API. */
  src?: string | null
  /** Размер и скругление задаёт вызывающая сторона. */
  className?: string
  letterClassName?: string
  loading?: 'lazy' | 'eager'
}

export function proxiedImage(url: string | null | undefined): string | null {
  if (!url) return null
  if (url.startsWith('/')) return url
  if (!/^https?:\/\//i.test(url)) return null
  return `/api/v1/img?u=${encodeURIComponent(url)}`
}

/**
 * Превью серии. Адрес всегда наш и всегда один и тот же — что именно за ним лежит
 * (вырезанный из потока кадр, превью источника или обложка тайтла), решает сервер.
 */
export function episodePreview(episodeId: number | null | undefined): string | null {
  return episodeId ? `/api/v1/episodes/${episodeId}/preview.jpg` : null
}

export function PosterArt({
  title,
  src,
  className,
  letterClassName,
  loading = 'lazy',
}: PosterArtProps) {
  const [failed, setFailed] = useState(false)
  const letter = title.trim().slice(0, 1).toUpperCase() || '?'
  const proxied = failed ? null : proxiedImage(src)

  return (
    <div
      className={cn(
        'relative flex items-center justify-center overflow-hidden bg-grad-poster',
        className,
      )}
    >
      <span
        aria-hidden
        className={cn('px-2 text-center font-semibold text-fg/70', letterClassName)}
      >
        {letter}
      </span>

      {proxied && (
        <img
          src={proxied}
          alt={title}
          loading={loading}
          decoding="async"
          onError={() => setFailed(true)}
          className="absolute inset-0 h-full w-full object-cover"
        />
      )}
    </div>
  )
}
