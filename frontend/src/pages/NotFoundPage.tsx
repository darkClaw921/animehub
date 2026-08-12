import { SearchX } from 'lucide-react'

import { PageShell } from '@/components/layout/PageShell'
import { ButtonLink } from '@/ui/Button'

export function NotFoundPage() {
  return (
    <PageShell withFooter>
      <div className="page-shell flex flex-col items-center gap-6 py-28 text-center">
        <span className="flex h-14 w-14 items-center justify-center rounded-lg border border-border bg-surface text-fg-dim">
          <SearchX size={24} aria-hidden />
        </span>
        <div className="flex flex-col gap-3">
          <h1 className="text-title font-semibold">Страница не найдена</h1>
          <p className="max-w-[420px] text-body text-fg-muted">
            Адрес не существует или тайтл ещё не импортирован. Попробуйте найти его в каталоге или
            добавьте по ссылке.
          </p>
        </div>
        <div className="flex flex-wrap justify-center gap-3">
          <ButtonLink to="/catalog">Смотреть каталог</ButtonLink>
          <ButtonLink to="/import" variant="ghost">
            Импорт по ссылке
          </ButtonLink>
        </div>
      </div>
    </PageShell>
  )
}
