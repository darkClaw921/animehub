import { useState } from 'react'
import type { FormEvent } from 'react'
import { ArrowRight, Clipboard, GitMerge, Link2, ScanLine } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'

import { PageShell } from '@/components/layout/PageShell'
import { api } from '@/shared/api/client'
import { qk } from '@/shared/api/queryKeys'
import { normalizeUrl } from '@/shared/lib/url'
import type { MetaSummary, SiteInfo } from '@/shared/types/domain'
import { Button, ButtonLink } from '@/ui/Button'

const STEPS = [
  {
    number: '01',
    icon: Clipboard,
    title: 'Вставьте ссылку',
    text: 'Скопируйте адрес страницы тайтла на любом сайте — от Shikimori до жанровых блогов. Формат не важен.',
  },
  {
    number: '02',
    icon: ScanLine,
    title: 'Мы парсим эпизоды',
    text: 'Разбираем страницу, находим все серии, озвучки и плееры, сверяем нумерацию с общей базой тайтлов.',
  },
  {
    number: '03',
    icon: GitMerge,
    title: 'Смотрите в одном месте',
    text: 'Все источники складываются в одну карточку. Переключайте озвучку в один клик, не теряя серию.',
  },
]

interface SitesResponse {
  items: SiteInfo[]
  supported_count: number
  total: number
}

export function LandingPage({ authenticated }: { authenticated: boolean }) {
  const navigate = useNavigate()
  const [url, setUrl] = useState('')

  const { data: summary } = useQuery({
    queryKey: qk.meta.summary,
    queryFn: () => api.get<MetaSummary>('/meta/summary'),
    staleTime: 300_000,
  })
  const { data: sites } = useQuery({
    queryKey: qk.meta.sites,
    queryFn: () => api.get<SitesResponse>('/meta/sites'),
    staleTime: 300_000,
  })

  function handleSubmit(event: FormEvent) {
    event.preventDefault()
    const value = url.trim()
    if (!value) return
    navigate(`/import?url=${encodeURIComponent(normalizeUrl(value))}`)
  }

  const supportedSites = sites?.items.filter((s) =>
    ['api', 'profile'].includes(s.support_level),
  )

  return (
    <PageShell withFooter>
      {/* Герой */}
      <section className="page-shell flex flex-col items-center gap-8 pb-20 pt-24 text-center">
        <span className="kicker">Одна ссылка — все эпизоды</span>

        <h1 className="max-w-[900px] text-title-lg font-semibold leading-[1.08] md:text-title-xl lg:text-display">
          Все эпизоды аниме
          <br />
          <span className="text-accent-2">в одном месте</span>
        </h1>

        <p className="max-w-[640px] text-lead text-fg-muted">
          Вставьте ссылку на тайтл с любого сайта — мы разберём страницу, найдём все серии и соберём
          их вместе с остальными озвучками и плеерами.
        </p>

        <form
          onSubmit={handleSubmit}
          className="flex w-full max-w-[720px] flex-col gap-3 sm:flex-row"
        >
          <label className="flex flex-1 items-center gap-2.5 rounded border border-border bg-surface px-4 py-3.5 focus-within:border-accent">
            <Link2 size={16} className="shrink-0 text-fg-dim" aria-hidden />
            <input
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              placeholder="https://shikimori.one/animes/z52991-frieren"
              aria-label="Ссылка на страницу тайтла"
              inputMode="url"
              className="w-full bg-transparent text-ui text-fg outline-none placeholder:text-fg-dim"
            />
          </label>
          <Button type="submit" rightIcon={<ArrowRight size={16} />}>
            Собрать эпизоды
          </Button>
        </form>

        {sites && (
          <div className="flex flex-col items-center gap-3">
            <span className="font-mono text-mono-sm uppercase text-fg-dim">
              Распознаём ссылки с {sites.supported_count} сайтов
            </span>
            <div className="flex flex-wrap justify-center gap-2">
              {supportedSites?.slice(0, 6).map((site) => (
                <span
                  key={site.slug}
                  className="flex items-center gap-1.5 rounded-pill border border-border bg-surface-2 px-2.5 py-1"
                >
                  <span
                    className="h-1.5 w-1.5 rounded-pill"
                    style={{ backgroundColor: site.accent_color }}
                    aria-hidden
                  />
                  <span className="font-mono text-mono-sm text-fg-muted">{site.domain}</span>
                </span>
              ))}
            </div>
          </div>
        )}
      </section>

      {/* Как это работает */}
      <section className="page-shell flex flex-col gap-10 py-16">
        <header className="flex flex-col gap-3">
          <span className="kicker">Как это работает</span>
          <h2 className="text-title font-semibold">Три шага от ссылки до просмотра</h2>
        </header>

        <ol className="grid gap-4 md:grid-cols-3">
          {STEPS.map((step) => (
            <li key={step.number} className="panel flex flex-col gap-4 p-6">
              <div className="flex items-center justify-between">
                <span className="font-mono text-stat font-semibold text-accent/70">
                  {step.number}
                </span>
                <step.icon size={20} className="text-fg-dim" aria-hidden />
              </div>
              <h3 className="text-h6 font-semibold">{step.title}</h3>
              <p className="text-ui-sm leading-[22px] text-fg-muted">{step.text}</p>
            </li>
          ))}
        </ol>
      </section>

      {/* Источники */}
      {sites && (
        <section className="page-shell flex flex-col gap-8 py-16">
          <header className="flex flex-col gap-3">
            <span className="kicker">Источники</span>
            <h2 className="max-w-[720px] text-title font-semibold">
              {sites.supported_count} сайтов разбираются автоматически
            </h2>
            <p className="max-w-[720px] text-body text-fg-muted">
              Всего в справочнике {sites.total} источников. Часть отдаёт данные через официальное
              API, часть разбирается по описанному профилю страницы, остальные — универсальным
              разбором.
            </p>
          </header>

          <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-6">
            {sites.items.slice(0, 18).map((site) => (
              <div
                key={site.slug}
                className="panel flex items-center gap-2.5 p-3"
                title={`${site.support_label} · ${site.domain}`}
              >
                <span
                  className="flex h-7 w-7 shrink-0 items-center justify-center rounded font-mono text-mono-sm font-semibold text-fg-on-accent"
                  style={{ backgroundColor: site.accent_color }}
                  aria-hidden
                >
                  {site.logo_letter}
                </span>
                <span className="truncate text-ui-sm text-fg-muted">{site.name}</span>
              </div>
            ))}
          </div>

          <p className="text-ui-sm text-fg-dim">
            Не нашли свой сайт?{' '}
            <a href="/sources#request" className="text-accent hover:underline">
              Пришлите ссылку
            </a>{' '}
            — добавим профиль разбора.
          </p>
        </section>
      )}

      {/* Финальный призыв */}
      <section className="page-shell py-16">
        <div className="panel flex flex-col items-start gap-6 bg-grad-panel p-10 md:flex-row md:items-center md:justify-between">
          <div className="flex flex-col gap-3">
            <h2 className="text-h4 font-semibold">Начните с одной ссылки</h2>
            <p className="max-w-[560px] text-body text-fg-muted">
              {authenticated
                ? 'Добавьте новый тайтл в свою библиотеку — серии подтянутся ко всем уже подключённым источникам.'
                : 'Без регистрации: вставьте адрес тайтла и посмотрите, сколько источников мы найдём.'}
            </p>
            {summary && (
              <span className="font-mono text-mono-sm text-fg-dim">
                В каталоге {summary.titles_total.toLocaleString('ru-RU')} тайтлов
              </span>
            )}
          </div>
          <div className="flex flex-wrap gap-3">
            <ButtonLink to="/import" leftIcon={<Link2 size={15} />}>
              Вставить ссылку
            </ButtonLink>
            <ButtonLink to="/catalog" variant="ghost">
              Смотреть каталог
            </ButtonLink>
          </div>
        </div>
      </section>
    </PageShell>
  )
}
