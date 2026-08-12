import { useState } from 'react'
import LogIn from 'lucide-react/dist/esm/icons/log-in'
import ShieldCheck from 'lucide-react/dist/esm/icons/shield-check'
import TriangleAlert from 'lucide-react/dist/esm/icons/triangle-alert'

import { plural } from '@/features/import/messages'
import type { ImportJob } from '@/features/import/types'
import { cn } from '@/shared/lib/cn'
import { Button, ButtonLink } from '@/ui/Button'

interface SummaryBarProps {
  job: ImportJob
  onCancel: () => void
  onConfirm: () => void
  confirming?: boolean
  cancelling?: boolean
  /** Гость дошёл до сохранения: сервер вернул login_required. */
  needsLogin: boolean
  loginHref: string
}

function IntegrityBanner({ job }: { job: ImportJob }) {
  const [open, setOpen] = useState(false)
  const report = job.integrity_report
  const ok = job.integrity_ok

  const problems: string[] = []
  if (report) {
    if (report.gaps.length) problems.push(`пропуски в нумерации: ${report.gaps.join(', ')}`)
    if (report.out_of_range.length)
      problems.push(`номера вне диапазона: ${report.out_of_range.join(', ')}`)
    if (report.dup_titles.length) problems.push(`повторяющиеся названия: ${report.dup_titles.length}`)
  }

  return (
    <div
      className={cn(
        'flex w-full flex-col gap-2 rounded-lg border px-4 py-3.5',
        ok ? 'border-success/25 bg-success/[0.07]' : 'border-warning/40 bg-warning/[0.07]',
      )}
    >
      <div className="flex w-full flex-wrap items-center gap-3">
        {ok ? (
          <ShieldCheck size={16} className="shrink-0 text-success" aria-hidden />
        ) : (
          <TriangleAlert size={16} className="shrink-0 text-warning" aria-hidden />
        )}
        <p className="min-w-0 flex-1 text-ui-sm text-fg-muted">
          {!ok
            ? 'Проверка целостности нашла расхождения — импортировать можно, но серии стоит просмотреть.'
            : job.will_add_count > 0
              ? `Проверка целостности пройдена: ${job.will_add_count} ${plural(job.will_add_count, ['новый эпизод имеет', 'новых эпизода имеют', 'новых эпизодов имеют'])} корректную нумерацию.`
              : 'Проверка целостности пройдена: пропусков и лишних номеров в списке серий нет.'}
        </p>
        {report && (
          <button
            type="button"
            onClick={() => setOpen((value) => !value)}
            aria-expanded={open}
            className={cn(
              'rounded font-mono text-mono-sm transition-colors hover:text-fg',
              ok ? 'text-success' : 'text-warning',
            )}
          >
            Отчёт проверки
          </button>
        )}
      </div>

      {open && report && (
        <ul className="flex flex-col gap-1 border-t border-border pt-2 font-mono text-mono-sm text-fg-dim">
          <li>всего серий в разборе: {report.total}</li>
          <li>с рабочими видеоссылками: {report.streams_ok}</li>
          {problems.length ? (
            problems.map((problem) => (
              <li key={problem} className="text-warning">
                {problem}
              </li>
            ))
          ) : (
            <li>пропусков и лишних номеров нет</li>
          )}
        </ul>
      )}
    </div>
  )
}

export function SummaryBar({
  job,
  onCancel,
  onConfirm,
  confirming,
  cancelling,
  needsLogin,
  loginHref,
}: SummaryBarProps) {
  const applying = job.status === 'applying'
  const nothingSelected = job.selected_count === 0

  const caption = [
    job.anime_title ? `«${job.anime_title}»` : null,
    job.target_mode === 'existing'
      ? `было ${job.existing_episodes_count} → станет ${job.will_total_count}`
      : 'новая карточка в библиотеке',
    job.duplicate_count
      ? `${job.duplicate_count} ${plural(job.duplicate_count, ['дубликат пропущен', 'дубликата пропущены', 'дубликатов пропущены'])}`
      : null,
    job.error_count || job.needs_review_count
      ? `${job.error_count} с ошибкой и ${job.needs_review_count} на проверке не импортируются`
      : null,
  ]
    .filter(Boolean)
    .join(' · ')

  return (
    <div className="flex w-full flex-col gap-3.5">
      {job.integrity_report && <IntegrityBanner job={job} />}

      <div className="panel flex w-full flex-col gap-6 p-6 shadow-panel xl:flex-row xl:items-center">
        <div className="flex min-w-0 flex-1 flex-col gap-1.5">
          <h2 className="text-[16px] font-semibold text-fg">
            {job.will_add_count > 0
              ? `${job.will_add_count} ${plural(job.will_add_count, ['эпизод будет добавлен', 'эпизода будут добавлены', 'эпизодов будут добавлены'])} ${
                  job.target_mode === 'existing' ? 'в существующую запись' : 'в новую карточку'
                }`
              : 'Не выбрано ни одной новой серии'}
          </h2>
          <p className="font-mono text-mono-sm leading-[17px] text-fg-dim">{caption}</p>
        </div>

        <div className="flex shrink-0 items-center gap-5">
          <span className="flex flex-col items-end gap-[3px]">
            <span className="text-h5 font-semibold tracking-[-0.6px] text-success">
              +{job.will_add_count}
            </span>
            <span className="font-mono text-mono-sm text-fg-dim">добавится</span>
          </span>
          <span className="flex flex-col items-end gap-[3px]">
            <span className="text-h5 font-semibold tracking-[-0.6px] text-fg-muted">
              {job.existing_episodes_count}
            </span>
            <span className="font-mono text-mono-sm text-fg-dim">уже есть</span>
          </span>
          <span className="flex flex-col items-end gap-[3px]">
            <span className="text-h5 font-semibold tracking-[-0.6px] text-accent-3">
              {job.will_total_count}
            </span>
            <span className="font-mono text-mono-sm text-fg-dim">станет всего</span>
          </span>
        </div>

        <span className="hidden h-11 w-px shrink-0 bg-border xl:block" aria-hidden />

        {needsLogin ? (
          <div className="flex shrink-0 flex-col gap-2">
            <p className="text-ui-sm text-fg-muted">
              Войдите, чтобы сохранить найденные серии — разбор не потеряется.
            </p>
            <div className="flex flex-wrap items-center gap-2.5">
              <ButtonLink to={loginHref} leftIcon={<LogIn size={15} />}>
                Войти и сохранить
              </ButtonLink>
              <Button variant="ghost" onClick={onCancel} loading={cancelling}>
                Отменить импорт
              </Button>
            </div>
          </div>
        ) : (
          <div className="flex shrink-0 flex-wrap items-center gap-2.5">
            <Button variant="ghost" onClick={onCancel} loading={cancelling} disabled={applying}>
              Отменить импорт
            </Button>
            <Button
              onClick={onConfirm}
              loading={confirming || applying}
              disabled={nothingSelected || applying}
              title={nothingSelected ? 'Выберите хотя бы одну серию' : undefined}
            >
              {applying ? 'Сохраняем…' : 'Подтвердить импорт'}
            </Button>
          </div>
        )}
      </div>
    </div>
  )
}
