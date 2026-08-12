import Link2 from 'lucide-react/dist/esm/icons/link'
import Link2Off from 'lucide-react/dist/esm/icons/link-2-off'
import TriangleAlert from 'lucide-react/dist/esm/icons/triangle-alert'

import { linkErrorTag, linkErrorText } from '@/features/import/messages'
import type { JobLink } from '@/features/import/types'
import { cn } from '@/shared/lib/cn'
import { Button } from '@/ui/Button'

const STATUS_LABEL: Record<string, string> = {
  pending: 'в очереди',
  validating: 'проверяем',
  valid: 'проверена',
  parsing: 'разбираем',
  done: 'готово',
  error: 'ошибка',
}

interface SourceLinkRowProps {
  link: JobLink
  onRetry?: (linkId: number) => void
  onRemove?: (linkId: number) => void
  busy?: boolean
}

/** Строка одного источника работы: рабочая — нейтральная, отказавшая — с разбором ошибки. */
export function SourceLinkRow({ link, onRetry, onRemove, busy }: SourceLinkRowProps) {
  const failed = link.status === 'error'
  const canRemove = failed && !link.is_primary && link.actions.includes('remove')

  return (
    <div className="flex w-full flex-col gap-2">
      <div
        className={cn(
          'flex w-full flex-wrap items-center gap-3 rounded border py-2.5 pl-3.5 pr-2.5',
          failed ? 'border-danger bg-danger-surface' : 'border-border bg-surface-2',
        )}
      >
        {failed ? (
          <Link2Off size={15} className="shrink-0 text-danger" aria-hidden />
        ) : (
          <Link2 size={15} className="shrink-0 text-fg-dim" aria-hidden />
        )}

        <span
          className="min-w-0 flex-1 truncate font-mono text-ui-sm text-fg-muted"
          title={link.url}
        >
          {link.url}
        </span>

        {link.is_primary && (
          <span className="shrink-0 rounded-pill border border-border bg-surface px-2.5 py-1 font-mono text-mono-sm text-fg-dim">
            основной
          </span>
        )}

        {failed ? (
          <span className="shrink-0 rounded-pill bg-danger/15 px-2.5 py-1 font-mono text-mono-sm text-danger">
            {linkErrorTag(link.error_code)}
          </span>
        ) : (
          <span className="flex shrink-0 items-center gap-1.5 rounded-pill border border-border bg-surface px-2.5 py-1">
            <span className="h-1.5 w-1.5 rounded-pill bg-accent-3" aria-hidden />
            <span className="font-mono text-mono-sm tracking-[0.4px] text-fg-muted">
              {link.site_name || 'источник'} · {STATUS_LABEL[link.status] ?? link.status}
            </span>
          </span>
        )}

        {failed && onRetry && (
          <Button variant="ghost" size="sm" loading={busy} onClick={() => onRetry(link.id)}>
            Повторить
          </Button>
        )}
      </div>

      {failed ? (
        <div className="flex w-full flex-wrap items-center justify-between gap-2">
          <span className="flex items-center gap-1.5">
            <TriangleAlert size={13} className="shrink-0 text-danger" aria-hidden />
            <span className="font-mono text-mono-sm text-danger">
              {link.is_primary
                ? `Основной источник недоступен — ${linkErrorText(link.error_code, link.error_message)}. Импорт остановлен.`
                : `Дополнительный источник недоступен — ${linkErrorText(link.error_code, link.error_message)}. Импорт продолжится без него.`}
            </span>
          </span>
          {canRemove && onRemove && (
            <button
              type="button"
              onClick={() => onRemove(link.id)}
              disabled={busy}
              className="rounded font-mono text-mono-sm text-fg-dim transition-colors hover:text-fg disabled:opacity-50"
            >
              Убрать источник
            </button>
          )}
        </div>
      ) : (
        link.note && (
          <span className="font-mono text-mono-sm text-success">{link.note}</span>
        )
      )}
    </div>
  )
}
