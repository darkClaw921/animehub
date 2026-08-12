import { Link } from 'react-router-dom'
import ArrowRight from 'lucide-react/dist/esm/icons/arrow-right'

import { PanelHead } from '@/components/lists/Blocks'
import { cn } from '@/shared/lib/cn'
import type { ScheduleItem, TodayResponse } from '@/features/home/types'
import { animePath } from '@/features/lists/format'

/**
 * «Сегодня в эфире» на персональной главной (макет 07) — с подвалом-ссылкой на
 * расписание. Одноимённая панель экрана расписания (components/schedule/TodayOnAir)
 * живёт отдельно: она сама грузит данные и показывает свои состояния загрузки.
 */
export function HomeTodayPanel({ today }: { today: TodayResponse }) {
  return (
    <section className="w-full overflow-hidden rounded-lg border border-border bg-surface">
      <PanelHead title="Сегодня в эфире" meta={today.total_label} />

      {today.items.length ? (
        <ul>
          {today.items.map((item) => (
            <TodayRow key={`${item.anime_id}-${item.episode_no}`} item={item} />
          ))}
        </ul>
      ) : (
        <p className="px-4 py-8 text-center text-ui-sm text-fg-muted">
          Сегодня в ваших тайтлах релизов нет — посмотрите, что выходит на неделе.
        </p>
      )}

      <Link
        to="/schedule"
        className="flex items-center justify-center gap-1.5 px-4 py-3.5 font-mono text-mono-sm text-accent-3 transition-opacity hover:opacity-80"
      >
        Расписание на неделю
        <ArrowRight size={12} aria-hidden />
      </Link>
    </section>
  )
}

function TodayRow({ item }: { item: ScheduleItem }) {
  return (
    <li className="flex items-center gap-3.5 border-b border-border px-4 py-3">
      <span className="shrink-0 font-mono text-mono tabular-nums text-fg">{item.time_label}</span>
      <div className="flex min-w-0 flex-1 flex-col gap-1">
        <Link
          to={animePath(item.slug)}
          className="truncate text-ui-sm font-medium text-fg transition-colors hover:text-accent-2"
        >
          {item.title}
        </Link>
        <span
          className={cn(
            'truncate font-mono text-mono-xs',
            item.is_aired ? 'text-success' : 'text-accent-3',
          )}
        >
          {item.is_aired ? `уже вышла · ${item.sources_label}` : item.relative_label}
        </span>
      </div>
      <span className="shrink-0 font-mono text-mono-xs text-fg-dim">{item.episode_label}</span>
    </li>
  )
}
