import type { FormEvent } from 'react'
import CircleCheck from 'lucide-react/dist/esm/icons/circle-check'
import LinkIcon from 'lucide-react/dist/esm/icons/link'
import Loader from 'lucide-react/dist/esm/icons/loader-circle'
import TriangleAlert from 'lucide-react/dist/esm/icons/triangle-alert'

import { SourceLinkRow } from '@/components/import/SourceLinkRow'
import type { DetectResponse, ImportSitesResponse, JobLink } from '@/features/import/types'
import { cn } from '@/shared/lib/cn'
import { Button } from '@/ui/Button'

interface LinkInputCardProps {
  value: string
  onChange: (value: string) => void
  onSubmit: () => void
  submitLabel: string
  submitting?: boolean
  error?: string | null
  detected: DetectResponse | null
  detecting: boolean
  sites?: ImportSitesResponse
  /** Ссылки уже созданной работы: основная и дополнительные источники. */
  links?: JobLink[]
  onRetryLink?: (linkId: number) => void
  onRemoveLink?: (linkId: number) => void
  linkBusy?: boolean
  disabled?: boolean
}

export function LinkInputCard({
  value,
  onChange,
  onSubmit,
  submitLabel,
  submitting,
  error,
  detected,
  detecting,
  sites,
  links,
  onRetryLink,
  onRemoveLink,
  linkBusy,
  disabled,
}: LinkInputCardProps) {
  const supportedCount = sites?.supported_count ?? 0
  const chips = sites?.items.filter((site) => site.support_level !== 'unsupported').slice(0, 6) ?? []
  const rest = Math.max(0, (sites?.total ?? 0) - chips.length)

  function handleSubmit(event: FormEvent) {
    event.preventDefault()
    if (!value.trim() || submitting || disabled) return
    onSubmit()
  }

  return (
    <section className="panel flex w-full flex-col gap-4 p-6">
      <header className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-[16px] font-semibold text-fg">Ссылка на источник</h2>
        {supportedCount > 0 && (
          <span className="font-mono text-mono-sm uppercase tracking-[0.8px] text-fg-dim">
            Поддерживается {supportedCount} сайтов
          </span>
        )}
      </header>

      {links?.map((link) => (
        <SourceLinkRow
          key={link.id}
          link={link}
          onRetry={onRetryLink}
          onRemove={onRemoveLink}
          busy={linkBusy}
        />
      ))}

      <form onSubmit={handleSubmit} className="flex w-full flex-col gap-3">
        <div
          className={cn(
            'flex w-full flex-wrap items-center gap-3 rounded border py-2.5 pl-3.5 pr-2.5 transition-colors',
            'bg-surface-2 focus-within:border-accent',
            error
              ? 'border-danger'
              : detected?.site
                ? 'border-accent shadow-[0_0_16px_0_rgb(var(--ah-accent)/0.2)]'
                : 'border-border',
          )}
        >
          <LinkIcon size={15} className="shrink-0 text-fg-dim" aria-hidden />
          <input
            value={value}
            onChange={(event) => onChange(event.target.value)}
            disabled={disabled}
            inputMode="url"
            spellCheck={false}
            autoComplete="off"
            aria-label="Ссылка на страницу тайтла"
            aria-invalid={error ? true : undefined}
            placeholder="https://animego.one/anime/mahou-no-tatakai-2-sezon-1874"
            className="min-w-[200px] flex-1 bg-transparent font-mono text-ui-sm text-fg outline-none placeholder:text-fg-dim disabled:opacity-60"
          />

          {detecting && !detected && (
            <span className="flex shrink-0 items-center gap-1.5 font-mono text-mono-sm text-fg-dim">
              <Loader size={13} className="animate-spin" aria-hidden />
              определяем…
            </span>
          )}

          {detected && (
            <span className="flex shrink-0 items-center gap-1.5 rounded-pill border border-border bg-surface px-2.5 py-1">
              <span
                className={cn(
                  'h-1.5 w-1.5 rounded-pill',
                  detected.site ? 'bg-accent-3' : 'bg-warning',
                )}
                aria-hidden
              />
              <span className="font-mono text-mono-sm tracking-[0.4px] text-fg-muted">
                {detected.site ? `${detected.site.name} · определён` : 'сайт незнаком'}
              </span>
            </span>
          )}

          <Button type="submit" loading={submitting} disabled={disabled || !value.trim()}>
            {submitLabel}
          </Button>
        </div>

        {error ? (
          <p className="flex items-center gap-1.5 font-mono text-mono-sm text-danger" role="alert">
            <TriangleAlert size={13} className="shrink-0" aria-hidden />
            {error}
          </p>
        ) : detected ? (
          <p
            className={cn(
              'flex items-center gap-1.5 font-mono text-mono-sm',
              detected.supported ? 'text-success' : 'text-warning',
            )}
          >
            {detected.supported ? (
              <CircleCheck size={13} className="shrink-0" aria-hidden />
            ) : (
              <TriangleAlert size={13} className="shrink-0" aria-hidden />
            )}
            {detected.message}
          </p>
        ) : (
          <p className="font-mono text-mono-sm text-fg-dim">
            Подойдёт адрес страницы тайтла: каталог, карточка, страница со списком серий.
          </p>
        )}
      </form>

      {chips.length > 0 && (
        <div className="flex flex-wrap items-center gap-2 pt-3.5">
          <span className="font-mono text-mono-sm uppercase tracking-[0.8px] text-fg-dim">
            Источники
          </span>
          {chips.map((site) => (
            <span
              key={site.slug}
              className="flex items-center gap-1.5 rounded-pill border border-border bg-surface-2 px-2.5 py-1"
            >
              <span
                className="h-1.5 w-1.5 rounded-pill"
                style={{ backgroundColor: site.accent_color || undefined }}
                aria-hidden
              />
              <span className="font-mono text-mono-sm tracking-[0.4px] text-fg-muted">
                {site.name}
              </span>
            </span>
          ))}
          {rest > 0 && (
            <span className="rounded-pill border border-border bg-surface-2 px-2.5 py-1 font-mono text-mono-sm tracking-[0.4px] text-fg-muted">
              +{rest} других
            </span>
          )}
        </div>
      )}
    </section>
  )
}
