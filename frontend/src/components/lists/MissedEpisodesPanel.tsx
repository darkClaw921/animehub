import { NewEpisodesPanel } from '@/components/lists/NewEpisodesPanel'
import type { NewEpisodeItem } from '@/features/lists/types'

interface MissedEpisodesPanelProps {
  items: NewEpisodeItem[]
  totalLabel: string
  onMarkAll: () => void
  marking?: boolean
}

/** «Вышло, пока вас не было» на персональной главной — та же лента, свои подписи. */
export function MissedEpisodesPanel({
  items,
  totalLabel,
  onMarkAll,
  marking,
}: MissedEpisodesPanelProps) {
  return (
    <NewEpisodesPanel
      title="Вышло, пока вас не было"
      headingSize="lg"
      items={items}
      badgeLabel={totalLabel}
      onMarkAll={onMarkAll}
      marking={marking}
      emptyText="Пока вас не было, новых серий в ваших тайтлах не вышло."
      hint="Если в одном источнике серия не запускается — переключитесь на другой прямо в плеере, прогресс сохранится."
    />
  )
}
