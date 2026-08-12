import { useState } from 'react'
import { CirclePlay, Link2, LogOut, Search } from 'lucide-react'
import { NavLink, useNavigate } from 'react-router-dom'

import { TvModeToggle } from '@/components/layout/TvModeControls'
import { VoiceSearchButton } from '@/components/layout/VoiceSearch'
import { useLogout, useMe } from '@/features/auth/useAuth'
import { cn } from '@/shared/lib/cn'
import { looksLikeUrl } from '@/shared/lib/url'
import { Button, ButtonLink } from '@/ui/Button'
import { VoiceButton } from '@/ui/VoiceButton'

const NAV = [
  { to: '/', label: 'Главная', end: true },
  { to: '/catalog', label: 'Каталог' },
  { to: '/lists', label: 'Мои списки' },
  { to: '/import', label: 'Импорт' },
  { to: '/schedule', label: 'Расписание' },
]

export function Header({ className }: { className?: string }) {
  const { data: user } = useMe()
  const logout = useLogout()
  const navigate = useNavigate()
  const [query, setQuery] = useState('')

  function runSearch(raw: string) {
    const value = raw.trim()
    if (!value) return
    // поле в шапке принимает и поисковый запрос, и ссылку на тайтл
    navigate(
      looksLikeUrl(value)
        ? `/import?url=${encodeURIComponent(value)}`
        : `/catalog?q=${encodeURIComponent(value)}`,
    )
  }

  function submitSearch(event: React.FormEvent) {
    event.preventDefault()
    runSearch(query)
  }

  // Запас под overscan идёт на сам header, а не на обёртку: PageShell оборачивает
  // sticky top-0, и паддинг обёртки sticky игнорирует. Так фон панели доходит до кромки
  // экрана, а содержимое остаётся в безопасной зоне.
  // Поля в ТВ-режиме приравниваются к полям .page-shell — иначе шапка со своими 100px
  // (150px после ×1.5) разъехалась бы с колонкой контента.
  return (
    <header
      className={cn(
        'sticky top-0 z-40 border-b border-border bg-bg/95 pt-safe-y backdrop-blur-header',
        className,
      )}
    >
      <div className="mx-auto flex h-[73px] w-full max-w-canvas items-center justify-between px-6 tv:px-safe-x xl:px-[100px]">
        <div className="flex items-center gap-9">
          <NavLink to="/" className="flex items-center gap-2" aria-label="AnimeHub, на главную">
            <CirclePlay size={22} className="text-accent" aria-hidden />
            <span className="text-[18px] font-bold tracking-[-0.4px] text-fg">animehub</span>
          </NavLink>

          <nav className="hidden items-center gap-[26px] lg:flex">
            {NAV.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                className={({ isActive }) =>
                  cn(
                    // Паддинг с равным отрицательным отступом: хит-бокс ссылки вырастает
                    // с 29px до 53px в ТВ-режиме, а расстояния в шапке не меняются
                    'whitespace-nowrap rounded px-1 py-2 -mx-1 -my-2 font-mono text-mono tracking-[0.5px] transition-colors hover:text-fg',
                    isActive ? 'text-fg' : 'text-fg-muted',
                  )
                }
              >
                {item.label}
              </NavLink>
            ))}
          </nav>
        </div>

        <div className="flex items-center gap-3.5">
          {/* Поле поиска и «Добавить ссылку» скрыты на телевизоре: набирать текст пультом
              безнадёжно, а после ×1.5 они вдобавок перестают влезать в шапку и наезжают
              на навигацию. Импорт по ссылке так и остаётся сценарием для телефона или
              компьютера, а поиск возвращается голосом — VoiceSearchButton ниже. */}
          <form onSubmit={submitSearch} className="hidden md:block tv:hidden">
            <label className="flex w-[260px] items-center gap-2 rounded border border-border bg-surface px-3 py-2.5 focus-within:border-accent">
              <Search size={14} className="shrink-0 text-fg-dim" aria-hidden />
              <input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Поиск аниме или ссылка"
                aria-label="Поиск аниме или ссылка"
                className="w-full bg-transparent text-ui-sm text-fg outline-none placeholder:text-fg-dim"
              />
              {/* Сказанное и подставляется в поле, и сразу ищется: диктовать, а потом
                  тянуться к Enter — половина пользы */}
              <VoiceButton
                label="Найти голосом"
                onResult={(text) => {
                  setQuery(text)
                  runSearch(text)
                }}
              />
            </label>
          </form>

          <ButtonLink
            to="/import"
            leftIcon={<Link2 size={15} />}
            className="hidden sm:inline-flex tv:hidden"
          >
            Добавить ссылку
          </ButtonLink>

          {/* Единственный вход в поиск на телевизоре: поле рядом скрыто */}
          <VoiceSearchButton className="hidden tv:inline-flex" />

          <TvModeToggle />

          {user ? (
            <div className="flex items-center gap-2">
              <NavLink
                to="/lists"
                title={user.display_name}
                className="flex h-[34px] w-[34px] items-center justify-center rounded-pill bg-grad-avatar font-mono text-mono font-semibold text-fg-on-accent"
              >
                {user.avatar_initials}
              </NavLink>
              <Button
                variant="ghost"
                size="sm"
                onClick={() => logout.mutate()}
                loading={logout.isPending}
                aria-label="Выйти из аккаунта"
                className="px-2.5"
              >
                <LogOut size={15} />
              </Button>
            </div>
          ) : (
            <div className="flex items-center gap-2">
              <ButtonLink to="/login" variant="ghost" size="sm">
                Войти
              </ButtonLink>
              <ButtonLink to="/register" size="sm" className="hidden sm:inline-flex">
                Регистрация
              </ButtonLink>
            </div>
          )}
        </div>
      </div>
    </header>
  )
}
