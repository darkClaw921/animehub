import { useMemo, useState } from 'react'
import ArrowDownUp from 'lucide-react/dist/esm/icons/arrow-down-up'
import Search from 'lucide-react/dist/esm/icons/search'

import type { CatalogFilters, FacetsResponse, FiltersResponse } from '@/features/catalog/types'
import { cn } from '@/shared/lib/cn'
import { formatInt } from '@/shared/lib/ruFormat'
import { Checkbox } from '@/ui/Checkbox'
import { Dropdown, DropdownOption } from '@/ui/Dropdown'
import { VoiceButton } from '@/ui/VoiceButton'

interface CatalogFilterBarProps {
  filters: CatalogFilters
  reference?: FiltersResponse
  facets?: FacetsResponse
  search: string
  onSearchChange: (value: string) => void
  onChange: (patch: Partial<CatalogFilters>) => void
}

function toggle(values: string[], code: string): string[] {
  return values.includes(code) ? values.filter((value) => value !== code) : [...values, code]
}

/** «Экшен, Фэнтези» — но не длиннее двух названий, дальше «+N». */
function joinSelected(labels: string[], empty: string): string {
  if (!labels.length) return empty
  if (labels.length <= 2) return labels.join(', ')
  return `${labels.length} выбрано`
}

export function CatalogFilterBar({
  filters,
  reference,
  facets,
  search,
  onSearchChange,
  onChange,
}: CatalogFilterBarProps) {
  const [genreQuery, setGenreQuery] = useState('')

  const genreCounts = useMemo(() => {
    const map = new Map<string, number>()
    for (const item of facets?.facets.genre ?? []) map.set(item.code, item.count)
    return map
  }, [facets])

  const genres = reference?.genres ?? []
  const sites = reference?.sites ?? []
  const years = reference?.years
  const yearOptions = useMemo(() => {
    if (!years?.min || !years?.max) return []
    const list: number[] = []
    for (let year = years.max; year >= years.min; year -= 1) list.push(year)
    return list
  }, [years])

  const genreLabels = filters.genre.map(
    (slug) => genres.find((genre) => genre.code === slug)?.label ?? slug,
  )
  const siteLabels = filters.site.map(
    (slug) => sites.find((site) => site.slug === slug)?.name ?? slug,
  )

  const yearValue =
    filters.yearFrom === null && filters.yearTo === null
      ? 'Любой'
      : `${filters.yearFrom ?? years?.min ?? ''} — ${filters.yearTo ?? years?.max ?? ''}`

  const visibleGenres = genres.filter((genre) =>
    genre.label.toLowerCase().includes(genreQuery.trim().toLowerCase()),
  )

  const sortLabel =
    reference?.sorts.find((sort) => sort.code === filters.sort)?.label ?? 'По числу источников'

  return (
    <div className="flex w-full flex-wrap items-center justify-between gap-3 rounded-lg border border-border bg-surface px-3 py-2.5">
      <div className="flex flex-1 flex-wrap items-center gap-2">
        <label className="flex h-[36px] w-full min-w-[180px] max-w-[220px] items-center gap-2 rounded border border-border bg-surface-2 px-[11px] focus-within:border-accent">
          <Search size={13} aria-hidden className="shrink-0 text-fg-dim" />
          <input
            value={search}
            onChange={(event) => onSearchChange(event.target.value)}
            placeholder="Название тайтла"
            aria-label="Поиск по каталогу"
            className="w-full bg-transparent text-ui-sm text-fg outline-none placeholder:text-fg-dim"
          />
          {/* Отдельной кнопки «искать» здесь нет: запрос уходит сам, через debounce
              страницы каталога — так же, как при наборе руками */}
          <VoiceButton label="Найти голосом" onResult={onSearchChange} />
        </label>

        <Dropdown
          label="Жанр"
          value={joinSelected(genreLabels, 'Любой')}
          active={filters.genre.length > 0}
          panelClassName="w-[280px]"
        >
          {() => (
            <div className="flex flex-col gap-2">
              <input
                value={genreQuery}
                onChange={(event) => setGenreQuery(event.target.value)}
                placeholder="Найти жанр"
                aria-label="Найти жанр"
                className="w-full rounded border border-border bg-surface-2 px-2.5 py-1.5 text-ui-sm text-fg outline-none placeholder:text-fg-dim focus:border-accent"
              />
              <div className="flex max-h-[280px] flex-col gap-1 overflow-y-auto pr-1">
                {visibleGenres.map((genre) => (
                  <Checkbox
                    key={genre.code}
                    checked={filters.genre.includes(genre.code)}
                    onChange={() => onChange({ genre: toggle(filters.genre, genre.code) })}
                    label={genre.label}
                    hint={formatInt(genreCounts.get(genre.code) ?? genre.count ?? 0)}
                  />
                ))}
                {!visibleGenres.length && (
                  <p className="px-1 py-2 text-ui-sm text-fg-dim">Жанр не найден</p>
                )}
              </div>
              {filters.genre.length > 0 && (
                <button
                  type="button"
                  onClick={() => onChange({ genre: [] })}
                  className="self-start px-1 text-mono text-accent-3 hover:opacity-80"
                >
                  Очистить
                </button>
              )}
            </div>
          )}
        </Dropdown>

        <Dropdown
          label="Год"
          value={yearValue}
          active={filters.yearFrom !== null || filters.yearTo !== null}
          panelClassName="w-[260px]"
        >
          {() => (
            <div className="flex flex-col gap-3">
              <div className="flex items-end gap-2">
                <label className="flex flex-1 flex-col gap-1.5">
                  <span className="font-mono text-mono-xs uppercase tracking-[1px] text-fg-dim">
                    От
                  </span>
                  <select
                    value={filters.yearFrom ?? ''}
                    onChange={(event) =>
                      onChange({ yearFrom: event.target.value ? Number(event.target.value) : null })
                    }
                    className="rounded border border-border bg-surface-2 px-2 py-1.5 text-ui-sm text-fg outline-none focus:border-accent"
                  >
                    <option value="">любой</option>
                    {yearOptions.map((year) => (
                      <option key={year} value={year}>
                        {year}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="flex flex-1 flex-col gap-1.5">
                  <span className="font-mono text-mono-xs uppercase tracking-[1px] text-fg-dim">
                    До
                  </span>
                  <select
                    value={filters.yearTo ?? ''}
                    onChange={(event) =>
                      onChange({ yearTo: event.target.value ? Number(event.target.value) : null })
                    }
                    className="rounded border border-border bg-surface-2 px-2 py-1.5 text-ui-sm text-fg outline-none focus:border-accent"
                  >
                    <option value="">любой</option>
                    {yearOptions.map((year) => (
                      <option key={year} value={year}>
                        {year}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
              {(filters.yearFrom !== null || filters.yearTo !== null) && (
                <button
                  type="button"
                  onClick={() => onChange({ yearFrom: null, yearTo: null })}
                  className="self-start px-1 text-mono text-accent-3 hover:opacity-80"
                >
                  Очистить
                </button>
              )}
            </div>
          )}
        </Dropdown>

        <Dropdown
          label="Статус"
          value={
            reference?.statuses.find((status) => status.code === filters.status)?.label ?? 'Любой'
          }
          active={Boolean(filters.status)}
        >
          {(close) => (
            <div className="flex flex-col gap-0.5">
              <DropdownOption
                selected={!filters.status}
                onSelect={() => {
                  onChange({ status: '' })
                  close()
                }}
              >
                Любой
              </DropdownOption>
              {reference?.statuses.map((status) => (
                <DropdownOption
                  key={status.code}
                  selected={filters.status === status.code}
                  hint={status.count === null ? undefined : formatInt(status.count)}
                  onSelect={() => {
                    onChange({ status: status.code })
                    close()
                  }}
                >
                  {status.label}
                </DropdownOption>
              ))}
            </div>
          )}
        </Dropdown>

        <Dropdown
          label="Озвучка"
          value={reference?.audio.find((audio) => audio.code === filters.audio)?.label ?? 'Любая'}
          active={Boolean(filters.audio)}
        >
          {(close) => (
            <div className="flex flex-col gap-0.5">
              <DropdownOption
                selected={!filters.audio}
                onSelect={() => {
                  onChange({ audio: '' })
                  close()
                }}
              >
                Любая
              </DropdownOption>
              {reference?.audio.map((audio) => (
                <DropdownOption
                  key={audio.code}
                  selected={filters.audio === audio.code}
                  onSelect={() => {
                    onChange({ audio: audio.code })
                    close()
                  }}
                >
                  {audio.label}
                </DropdownOption>
              ))}
            </div>
          )}
        </Dropdown>

        <Dropdown
          label="Источник"
          value={joinSelected(siteLabels, 'Любой')}
          active={filters.site.length > 0}
          panelClassName="w-[300px]"
        >
          {() => (
            <div className="flex flex-col gap-2">
              <div className="flex max-h-[300px] flex-col gap-1 overflow-y-auto pr-1">
                {sites.map((site) => (
                  <Checkbox
                    key={site.slug}
                    checked={filters.site.includes(site.slug)}
                    onChange={() => onChange({ site: toggle(filters.site, site.slug) })}
                    label={
                      <span className="flex items-center gap-2">
                        <span
                          aria-hidden
                          className="flex h-4 w-4 shrink-0 items-center justify-center rounded-[3px] font-mono text-mono-2xs font-semibold text-bg"
                          style={{ background: site.accent_color }}
                        >
                          {site.logo_letter}
                        </span>
                        {site.name}
                      </span>
                    }
                    hint={formatInt(site.titles_count)}
                  />
                ))}
                {!sites.length && (
                  <p className="px-1 py-2 text-ui-sm text-fg-dim">Источники ещё не подключены</p>
                )}
              </div>
              {filters.site.length > 0 && (
                <button
                  type="button"
                  onClick={() => onChange({ site: [] })}
                  className="self-start px-1 text-mono text-accent-3 hover:opacity-80"
                >
                  Очистить
                </button>
              )}
            </div>
          )}
        </Dropdown>
      </div>

      <div className="flex items-center gap-2">
        <span className="hidden font-mono text-mono-sm tracking-[0.4px] text-fg-dim sm:inline">
          Сортировка
        </span>
        <Dropdown label="" value={sortLabel} align="right" panelClassName="w-[240px]">
          {(close) => (
            <div className="flex flex-col gap-0.5">
              {reference?.sorts.map((sort) => (
                <DropdownOption
                  key={sort.code}
                  selected={filters.sort === sort.code}
                  onSelect={() => {
                    onChange({ sort: sort.code })
                    close()
                  }}
                >
                  {sort.label}
                </DropdownOption>
              ))}
              <div className="mt-1 border-t border-border pt-1">
                {(reference?.orders ?? []).map((order) => (
                  <DropdownOption
                    key={order.code}
                    selected={filters.order === order.code}
                    onSelect={() => {
                      onChange({ order: order.code === 'asc' ? 'asc' : 'desc' })
                      close()
                    }}
                  >
                    {order.label}
                  </DropdownOption>
                ))}
              </div>
            </div>
          )}
        </Dropdown>
        <button
          type="button"
          aria-label={filters.order === 'asc' ? 'По возрастанию' : 'По убыванию'}
          onClick={() => onChange({ order: filters.order === 'asc' ? 'desc' : 'asc' })}
          className={cn(
            'flex h-[36px] w-[36px] items-center justify-center rounded border border-border bg-surface-2 text-fg-muted transition-colors hover:border-fg-dim hover:text-fg',
            filters.order === 'asc' && 'text-accent-3',
          )}
        >
          <ArrowDownUp size={14} aria-hidden />
        </button>
      </div>
    </div>
  )
}
