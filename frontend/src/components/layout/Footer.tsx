import { CirclePlay } from 'lucide-react'
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'

import { api } from '@/shared/api/client'
import { qk } from '@/shared/api/queryKeys'
import { cn } from '@/shared/lib/cn'
import type { MetaSummary } from '@/shared/types/domain'

const COLUMNS = [
  {
    title: 'Продукт',
    links: [
      { to: '/catalog', label: 'Каталог' },
      { to: '/import', label: 'Импорт по ссылке' },
      { to: '/schedule', label: 'Расписание' },
      { to: '/lists', label: 'Мои списки' },
    ],
  },
  {
    title: 'Источники',
    links: [
      { to: '/sources', label: 'Все источники' },
      { to: '/sources#request', label: 'Запросить сайт' },
      { to: '/status', label: 'Статус парсеров' },
    ],
  },
  {
    title: 'Проект',
    links: [
      { to: '/about', label: 'О сервисе' },
      { to: '/legal/copyright', label: 'Правообладателям' },
      { to: '/legal/terms', label: 'Условия' },
    ],
  },
]

const HEALTH_LABEL: Record<string, string> = {
  ok: 'парсеры в норме',
  degraded: 'часть парсеров отвечает с ошибками',
  down: 'есть недоступные источники',
}

export function Footer({ className }: { className?: string }) {
  const { data } = useQuery({
    queryKey: qk.meta.summary,
    queryFn: () => api.get<MetaSummary>('/meta/summary'),
    staleTime: 300_000,
  })

  return (
    <footer
      className={cn('mt-20 border-t border-border bg-surface-sunken pb-safe-y', className)}
    >
      <div className="page-shell grid gap-10 py-14 md:grid-cols-[1.6fr_repeat(3,1fr)]">
        <div className="flex flex-col gap-4">
          <div className="flex items-center gap-2">
            <CirclePlay size={20} className="text-accent" aria-hidden />
            <span className="text-[18px] font-bold tracking-[-0.4px]">animehub</span>
          </div>
          <p className="max-w-[360px] text-ui-sm leading-[22px] text-fg-muted">
            Агрегатор эпизодов: собираем серии, озвучки и плееры с внешних сайтов в одну карточку.
            Ничего не храним у себя.
          </p>
        </div>

        {COLUMNS.map((column) => (
          <nav key={column.title} className="flex flex-col gap-3.5">
            <span className="kicker">{column.title}</span>
            {column.links.map((link) => (
              <Link
                key={link.to}
                to={link.to}
                // Паддинг гасится отрицательным отступом: цель растёт, колонка не разъезжается
                className="w-fit rounded px-1 py-1.5 -mx-1 -my-1.5 text-ui-sm text-fg-muted transition-colors hover:text-fg"
              >
                {link.label}
              </Link>
            ))}
          </nav>
        ))}
      </div>

      <div className="border-t border-border">
        <div className="page-shell flex flex-col gap-3 py-5 text-ui-sm text-fg-dim sm:flex-row sm:items-center sm:justify-between">
          <span>
            © {new Date().getFullYear()} AnimeHub · Сервис не размещает видео и не является
            правообладателем
          </span>
          {data && (
            <span className="flex items-center gap-2 font-mono text-mono-sm">
              <span
                className={
                  data.parsers_health === 'ok'
                    ? 'h-1.5 w-1.5 rounded-pill bg-success'
                    : data.parsers_health === 'degraded'
                      ? 'h-1.5 w-1.5 rounded-pill bg-warning'
                      : 'h-1.5 w-1.5 rounded-pill bg-danger'
                }
                aria-hidden
              />
              {data.sites_known} источников · {HEALTH_LABEL[data.parsers_health]}
            </span>
          )}
        </div>
      </div>
    </footer>
  )
}
