import Link2 from 'lucide-react/dist/esm/icons/link-2'

import { plural, sourcesLabel } from '@/shared/lib/ruFormat'
import { ButtonLink } from '@/ui/Button'

/** Плитка «Не нашли тайтл?» — стоит последней ячейкой в сетке каталога. */
export function PromoImportTile({ supportedSites }: { supportedSites?: number }) {
  return (
    <div className="flex h-full min-h-[320px] flex-col items-center justify-center gap-3 rounded-lg border border-accent/60 bg-grad-promo p-[22px] text-center">
      <span className="flex h-11 w-11 items-center justify-center rounded-pill border border-accent/70 bg-accent/25 text-fg">
        <Link2 size={18} aria-hidden />
      </span>
      <p className="text-[16px] font-semibold leading-[21px] text-fg">Не нашли тайтл?</p>
      <p className="text-mono leading-[18px] text-fg-muted">
        Вставьте ссылку с любого сайта — мы распарсим эпизоды и добавим тайтл в каталог за пару
        минут.
      </p>
      <ButtonLink to="/import">Импорт по ссылке</ButtonLink>
      {supportedSites !== undefined && supportedSites > 0 && (
        <p className="font-mono text-mono-xs tracking-[0.4px] text-fg-dim">
          {sourcesLabel(supportedSites)}{' '}
          {plural(supportedSites, 'поддерживается', 'поддерживаются', 'поддерживаются')}
        </p>
      )}
    </div>
  )
}
