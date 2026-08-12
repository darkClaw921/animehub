import { useCallback, useRef, useState } from 'react'
import Link2 from 'lucide-react/dist/esm/icons/link-2'
import Settings2 from 'lucide-react/dist/esm/icons/settings-2'
import Zap from 'lucide-react/dist/esm/icons/zap'

import { useDismiss } from '@/components/lists/useDismiss'
import { Skeleton } from '@/components/lists/Blocks'
import { LIST_SORTS, monthYearGenitive, sourcesConnectedLabel } from '@/features/lists/format'
import { useSaveListSettings } from '@/features/lists/mutations'
import type { ListSort } from '@/features/lists/types'
import type { User } from '@/shared/types/domain'
import { Button, ButtonLink } from '@/ui/Button'

const PER_PAGE_OPTIONS = [12, 24, 48]

export function ProfileHeader({ user, sourcesCount }: { user: User; sourcesCount: number }) {
  const since = monthYearGenitive(user.created_at)
  const handleParts = [
    `@${user.username}`,
    since ? `на AnimeHub с ${since}` : '',
    sourcesConnectedLabel(sourcesCount),
  ].filter(Boolean)

  return (
    <section className="flex flex-wrap items-center gap-6">
      <span
        className="flex h-[84px] w-[84px] shrink-0 items-center justify-center rounded-pill bg-grad-avatar text-[28px] font-semibold text-fg-on-accent"
        aria-hidden
      >
        {user.avatar_initials}
      </span>

      <div className="flex min-w-[240px] flex-1 flex-col gap-2">
        <div className="flex flex-wrap items-center gap-2.5">
          <h1 className="text-[28px] font-semibold leading-tight tracking-[-0.6px]">
            {user.display_name || user.username}
          </h1>
          {user.plan_badge && (
            <span className="inline-flex items-center gap-1.5 rounded-pill border border-accent bg-accent/16 px-2.5 py-1">
              <Zap size={11} className="text-accent-2" aria-hidden />
              <span className="font-mono text-mono-xs uppercase tracking-[0.8px] text-fg">
                {user.plan_badge}
              </span>
            </span>
          )}
        </div>
        <p className="font-mono text-mono tracking-[0.2px] text-fg-dim">
          {handleParts.join(' · ')}
        </p>
      </div>

      <div className="flex flex-wrap items-center gap-2.5">
        <ListSettingsButton user={user} />
        <ButtonLink to="/import" leftIcon={<Link2 size={15} />}>
          Импортировать по ссылке
        </ButtonLink>
      </div>
    </section>
  )
}

/** «Настройки списков»: сортировка по умолчанию и размер страницы живут в профиле. */
function ListSettingsButton({ user }: { user: User }) {
  const [open, setOpen] = useState(false)
  const [sort, setSort] = useState<ListSort>((user.settings.list_sort as ListSort) ?? 'last_watched')
  const [perPage, setPerPage] = useState(user.settings.per_page ?? 12)
  const boxRef = useRef<HTMLDivElement>(null)
  const close = useCallback(() => setOpen(false), [])
  useDismiss(boxRef, open, close)

  const save = useSaveListSettings()

  return (
    <div ref={boxRef} className="relative">
      <Button
        variant="ghost"
        leftIcon={<Settings2 size={15} />}
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        aria-haspopup="dialog"
      >
        Настройки списков
      </Button>

      {open && (
        <div
          role="dialog"
          aria-label="Настройки списков"
          className="absolute right-0 top-[calc(100%+8px)] z-30 flex w-[300px] flex-col gap-4 rounded-lg border border-border bg-surface p-4 shadow-panel"
        >
          <label className="flex flex-col gap-2">
            <span className="kicker">Сортировка по умолчанию</span>
            <select
              value={sort}
              onChange={(event) => setSort(event.target.value as ListSort)}
              className="rounded border border-border bg-surface-2 px-3 py-2 text-ui-sm text-fg outline-none focus:border-accent"
            >
              {LIST_SORTS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </label>

          <label className="flex flex-col gap-2">
            <span className="kicker">Тайтлов на странице</span>
            <select
              value={perPage}
              onChange={(event) => setPerPage(Number(event.target.value))}
              className="rounded border border-border bg-surface-2 px-3 py-2 text-ui-sm text-fg outline-none focus:border-accent"
            >
              {PER_PAGE_OPTIONS.map((value) => (
                <option key={value} value={value}>
                  {value}
                </option>
              ))}
            </select>
          </label>

          {save.isError && (
            <p className="text-ui-sm text-danger" role="alert">
              Не удалось сохранить настройки
            </p>
          )}

          <div className="flex justify-end gap-2">
            <Button variant="ghost" size="sm" onClick={close}>
              Отмена
            </Button>
            <Button
              size="sm"
              loading={save.isPending}
              onClick={() =>
                save.mutate(
                  { ...user.settings, list_sort: sort, per_page: perPage },
                  { onSuccess: close },
                )
              }
            >
              Сохранить
            </Button>
          </div>
        </div>
      )}
    </div>
  )
}

export function ProfileHeaderSkeleton() {
  return (
    <div className="flex flex-wrap items-center gap-6">
      <Skeleton className="h-[84px] w-[84px] rounded-pill" />
      <div className="flex flex-1 flex-col gap-3">
        <Skeleton className="h-8 w-64" />
        <Skeleton className="h-4 w-96 max-w-full" />
      </div>
      <Skeleton className="h-11 w-[420px] max-w-full" />
    </div>
  )
}
