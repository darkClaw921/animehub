import type { CatalogHint } from '@/features/catalog/types'
import { Button } from '@/ui/Button'

interface NoResultsHintProps {
  hint: CatalogHint
  onRelax: (dimension: string) => void
}

/** Блок «По связке … найдено только N тайтлов» с кнопкой «Ослабить фильтры». */
export function NoResultsHint({ hint, onRelax }: NoResultsHintProps) {
  const relax = hint.relax

  return (
    <div className="flex w-full flex-col items-start gap-3 rounded-lg border border-border bg-surface px-4 py-3.5 sm:flex-row sm:items-center sm:gap-3">
      <div className="flex min-w-0 flex-1 flex-col gap-[3px]">
        <p className="text-ui-sm font-medium text-fg">{hint.message}</p>
        {relax && (
          <p className="text-mono leading-[18px] text-fg-muted">
            {relax.message}, или импортируйте нужный тайтл по ссылке.
          </p>
        )}
      </div>
      {relax && (
        <Button variant="ghost" className="shrink-0" onClick={() => onRelax(relax.dimension)}>
          Ослабить фильтры
        </Button>
      )}
    </div>
  )
}
