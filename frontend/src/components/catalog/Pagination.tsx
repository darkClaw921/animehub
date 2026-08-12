import ChevronLeft from 'lucide-react/dist/esm/icons/chevron-left'
import ChevronRight from 'lucide-react/dist/esm/icons/chevron-right'

import { cn } from '@/shared/lib/cn'
import { formatInt } from '@/shared/lib/ruFormat'
import { Dropdown, DropdownOption } from '@/ui/Dropdown'

/** Глубже двухсотой страницы бэкенд отвечает 422 — дальше уточняют фильтры. */
const MAX_PAGE = 200

interface PaginationProps {
  page: number
  pages: number
  total: number
  perPage: number
  perPageOptions: number[]
  onPageChange: (page: number) => void
  onPerPageChange: (perPage: number) => void
}

function pageItems(page: number, pages: number): (number | 'gap')[] {
  if (pages <= 7) return Array.from({ length: pages }, (_, index) => index + 1)

  const wanted = new Set<number>([1, pages, page - 1, page, page + 1])
  if (page <= 4) [2, 3, 4, 5].forEach((value) => wanted.add(value))
  if (page >= pages - 3) [pages - 1, pages - 2, pages - 3, pages - 4].forEach((v) => wanted.add(v))

  const numbers = [...wanted].filter((value) => value >= 1 && value <= pages).sort((a, b) => a - b)
  const result: (number | 'gap')[] = []
  numbers.forEach((value, index) => {
    if (index > 0 && value - numbers[index - 1] > 1) result.push('gap')
    result.push(value)
  })
  return result
}

const CELL =
  'flex h-[34px] min-w-[34px] items-center justify-center rounded border px-2 font-mono text-mono transition-colors'

export function Pagination({
  page,
  pages,
  total,
  perPage,
  perPageOptions,
  onPageChange,
  onPerPageChange,
}: PaginationProps) {
  const lastPage = Math.min(Math.max(pages, 1), MAX_PAGE)
  const from = total ? (page - 1) * perPage + 1 : 0
  const to = Math.min(page * perPage, total)

  return (
    <div className="flex w-full flex-wrap items-center justify-between gap-4 pt-1.5">
      <p className="font-mono text-mono-sm tracking-[0.4px] text-fg-dim">
        {total ? `Показано ${formatInt(from)}–${formatInt(to)} из ${formatInt(total)}` : 'Ничего не найдено'}
      </p>

      {lastPage > 1 && (
        <nav className="flex flex-wrap items-center gap-1.5" aria-label="Страницы каталога">
          <button
            type="button"
            aria-label="Предыдущая страница"
            disabled={page <= 1}
            onClick={() => onPageChange(page - 1)}
            className={cn(
              CELL,
              'border-border bg-surface text-fg-muted hover:border-fg-dim hover:text-fg',
              'disabled:cursor-not-allowed disabled:opacity-40 disabled:hover:border-border',
            )}
          >
            <ChevronLeft size={15} aria-hidden />
          </button>

          {pageItems(page, lastPage).map((item, index) =>
            item === 'gap' ? (
              <span
                key={`gap-${index}`}
                aria-hidden
                className="px-1 font-mono text-mono text-fg-dim"
              >
                …
              </span>
            ) : (
              <button
                key={item}
                type="button"
                aria-current={item === page ? 'page' : undefined}
                onClick={() => onPageChange(item)}
                className={cn(
                  CELL,
                  item === page
                    ? 'border-accent bg-accent font-semibold text-fg-on-accent'
                    : 'border-border bg-surface text-fg-muted hover:border-fg-dim hover:text-fg',
                )}
              >
                {item}
              </button>
            ),
          )}

          <button
            type="button"
            aria-label="Следующая страница"
            disabled={page >= lastPage}
            onClick={() => onPageChange(page + 1)}
            className={cn(
              CELL,
              'border-border bg-surface text-fg-muted hover:border-fg-dim hover:text-fg',
              'disabled:cursor-not-allowed disabled:opacity-40 disabled:hover:border-border',
            )}
          >
            <ChevronRight size={15} aria-hidden />
          </button>
        </nav>
      )}

      <div className="flex items-center gap-2">
        <span className="font-mono text-mono-sm tracking-[0.4px] text-fg-dim">На странице</span>
        <Dropdown
          label=""
          value={String(perPage)}
          align="right"
          panelClassName="min-w-[120px]"
          className="w-auto"
        >
          {(close) => (
            <div className="flex flex-col gap-0.5">
              {perPageOptions.map((option) => (
                <DropdownOption
                  key={option}
                  selected={option === perPage}
                  onSelect={() => {
                    onPerPageChange(option)
                    close()
                  }}
                >
                  {option}
                </DropdownOption>
              ))}
            </div>
          )}
        </Dropdown>
      </div>
    </div>
  )
}
