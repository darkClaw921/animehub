import { cn } from '@/shared/lib/cn'
import type { SiteBrief } from '@/features/lists/types'

/** Чип источника из макета: точка цвета сайта + название моноширинным. */
export function SourceChip({
  label,
  color,
  className,
}: {
  label: string
  color?: string | null
  className?: string
}) {
  return (
    <span
      className={cn(
        'inline-flex shrink-0 items-center gap-1.5 rounded-pill border border-border bg-surface-2 px-2.5 py-[5px]',
        className,
      )}
    >
      <span
        className="h-1.5 w-1.5 shrink-0 rounded-pill bg-accent-3"
        style={color ? { backgroundColor: color } : undefined}
        aria-hidden
      />
      <span className="whitespace-nowrap font-mono text-mono-sm tracking-[0.4px] text-fg-muted">
        {label}
      </span>
    </span>
  )
}

/** Ряд чипов: сколько влезло — чипами, остальные сворачиваются в «+3». */
export function SourceChipRow({
  sites,
  limit = 3,
  className,
}: {
  sites: SiteBrief[]
  limit?: number
  className?: string
}) {
  if (!sites.length) return null
  const shown = sites.slice(0, limit)
  const extra = sites.length - shown.length

  return (
    <div className={cn('flex min-w-0 flex-wrap items-center gap-1.5', className)}>
      {shown.map((site) => (
        <SourceChip key={site.id} label={site.name} color={site.accent_color} />
      ))}
      {extra > 0 && (
        <span className="font-mono text-mono-sm text-fg-dim" title={sites.map((s) => s.name).join(', ')}>
          +{extra}
        </span>
      )}
    </div>
  )
}
