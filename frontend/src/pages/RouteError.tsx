import { TriangleAlert } from 'lucide-react'
import { useRouteError } from 'react-router-dom'

import { PageShell } from '@/components/layout/PageShell'
import { Button, ButtonLink } from '@/ui/Button'

export function RouteError() {
  const error = useRouteError()
  const message =
    error instanceof Error ? error.message : 'Не удалось отрисовать страницу — попробуйте обновить'

  return (
    <PageShell>
      <div className="page-shell flex flex-col items-center gap-6 py-28 text-center">
        <span className="flex h-14 w-14 items-center justify-center rounded-lg border border-danger/40 bg-danger-surface text-danger">
          <TriangleAlert size={24} aria-hidden />
        </span>
        <div className="flex flex-col gap-3">
          <h1 className="text-title font-semibold">Что-то пошло не так</h1>
          <p className="max-w-[520px] break-words text-body text-fg-muted">{message}</p>
        </div>
        <div className="flex flex-wrap justify-center gap-3">
          <Button onClick={() => window.location.reload()}>Обновить страницу</Button>
          <ButtonLink to="/" variant="ghost">
            На главную
          </ButtonLink>
        </div>
      </div>
    </PageShell>
  )
}
