import { useQuery } from '@tanstack/react-query'
import { CircleAlert, CircleCheck, CircleX, Link2 } from 'lucide-react'

import { PageShell } from '@/components/layout/PageShell'
import { api } from '@/shared/api/client'
import { qk } from '@/shared/api/queryKeys'
import type { SiteInfo, SupportLevel } from '@/shared/types/domain'
import { ButtonLink } from '@/ui/Button'

/* Публичная страница из футера. Здесь честно показано, что именно умеет каждый сайт —
   обещание «ссылка с любого ресурса» имеет границы, и они должны быть видимы. */

const LEVEL_ORDER: SupportLevel[] = ['api', 'profile', 'generic', 'drm_blocked', 'unsupported']

const LEVEL_META: Record<SupportLevel, { title: string; description: string; tone: string }> = {
  api: {
    title: 'Официальное API',
    description: 'Самый надёжный путь: сайт сам отдаёт данные, разбор страниц не нужен.',
    tone: 'text-success',
  },
  profile: {
    title: 'Разбор по профилю сайта',
    description: 'Для сайта описано, где искать список серий. Ломается при смене их вёрстки.',
    tone: 'text-accent-3',
  },
  generic: {
    title: 'Универсальный разбор',
    description: 'Работает по разметке и эвристикам — результат зависит от структуры страницы.',
    tone: 'text-warning',
  },
  drm_blocked: {
    title: 'Защищено DRM',
    description: 'Видео зашифровано, воспроизвести его вне сайта источника невозможно.',
    tone: 'text-danger',
  },
  unsupported: {
    title: 'Не поддерживается',
    description: 'Сайт недоступен или технически не поддаётся разбору.',
    tone: 'text-fg-dim',
  },
}

const HEALTH_ICON = {
  ok: <CircleCheck size={14} className="text-success" aria-hidden />,
  degraded: <CircleAlert size={14} className="text-warning" aria-hidden />,
  down: <CircleX size={14} className="text-danger" aria-hidden />,
}

interface SitesResponse {
  items: SiteInfo[]
  total: number
  supported_count: number
}

export default function SourcesPage({ statusOnly = false }: { statusOnly?: boolean }) {
  const { data, isPending } = useQuery({
    queryKey: qk.meta.sites,
    queryFn: () => api.get<SitesResponse>('/meta/sites'),
    staleTime: 300_000,
  })

  return (
    <PageShell withFooter>
      <div className="page-shell flex flex-col gap-10 py-14">
        <header className="flex flex-col gap-4">
          <span className="kicker">{statusOnly ? 'Статус парсеров' : 'Источники'}</span>
          <h1 className="max-w-[720px] text-title font-semibold">
            {statusOnly
              ? 'Что сейчас работает, а что отвечает с ошибками'
              : 'Какие сайты AnimeHub разбирает и насколько глубоко'}
          </h1>
          <p className="max-w-[720px] text-body text-fg-muted">
            Всего в справочнике {data?.total ?? '—'} сайтов, из них{' '}
            {data?.supported_count ?? '—'} разбираются автоматически. Остальные либо закрывают
            доступ, либо отдают видео под защитой DRM. Не нашли свой сайт — пришлите ссылку, добавим
            профиль разбора.
          </p>
        </header>

        {isPending && <div className="h-72 rounded-lg skeleton-shimmer" />}

        {data &&
          LEVEL_ORDER.map((level) => {
            const items = data.items.filter((site) => site.support_level === level)
            if (!items.length) return null
            const meta = LEVEL_META[level]

            return (
              <section key={level} className="flex flex-col gap-4">
                <div className="flex flex-col gap-1">
                  <h2 className={`text-h6 font-semibold ${meta.tone}`}>
                    {meta.title} · {items.length}
                  </h2>
                  <p className="text-ui-sm text-fg-muted">{meta.description}</p>
                </div>

                <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                  {items.map((site) => (
                    <li
                      key={site.slug}
                      className="panel flex flex-col gap-3 p-4"
                      title={site.last_error || undefined}
                    >
                      <div className="flex items-center gap-3">
                        <span
                          className="flex h-8 w-8 items-center justify-center rounded font-mono text-mono font-semibold text-fg-on-accent"
                          style={{ backgroundColor: site.accent_color }}
                          aria-hidden
                        >
                          {site.logo_letter}
                        </span>
                        <span className="flex flex-col">
                          <span className="text-ui font-medium text-fg">{site.name}</span>
                          <span className="font-mono text-mono-sm text-fg-dim">{site.domain}</span>
                        </span>
                        <span className="ml-auto">{HEALTH_ICON[site.health_status]}</span>
                      </div>

                      <div className="flex flex-wrap gap-1.5">
                        {site.provides_metadata && <Tag>метаданные</Tag>}
                        {site.provides_episodes && <Tag>список серий</Tag>}
                        {site.provides_video && <Tag accent>видео</Tag>}
                        {!site.provides_metadata &&
                          !site.provides_episodes &&
                          !site.provides_video && <Tag>недоступен</Tag>}
                      </div>

                      {site.last_error && (
                        <p className="text-ui-sm leading-[19px] text-fg-dim">{site.last_error}</p>
                      )}
                    </li>
                  ))}
                </ul>
              </section>
            )
          })}

        <section
          id="request"
          className="panel flex flex-col items-start gap-4 bg-grad-promo p-8 md:flex-row md:items-center md:justify-between"
        >
          <div className="flex flex-col gap-2">
            <h2 className="text-h6 font-semibold">Не нашли свой сайт?</h2>
            <p className="max-w-[560px] text-ui-sm text-fg-muted">
              Вставьте ссылку на тайтл — универсальный разбор попробует найти серии даже на
              незнакомом сайте, а мы увидим запрос и добавим профиль.
            </p>
          </div>
          <ButtonLink to="/import" leftIcon={<Link2 size={15} />}>
            Импорт по ссылке
          </ButtonLink>
        </section>
      </div>
    </PageShell>
  )
}

function Tag({ children, accent }: { children: React.ReactNode; accent?: boolean }) {
  return (
    <span
      className={
        accent
          ? 'rounded-pill border border-accent/40 bg-accent/15 px-2 py-0.5 font-mono text-mono-sm text-accent-3'
          : 'rounded-pill border border-border bg-surface-2 px-2 py-0.5 font-mono text-mono-sm text-fg-muted'
      }
    >
      {children}
    </span>
  )
}
