import { useState } from 'react'
import { CirclePlay, Link2, LogOut, Search } from 'lucide-react'
import { NavLink, useNavigate } from 'react-router-dom'

import { useLogout, useMe } from '@/features/auth/useAuth'
import { cn } from '@/shared/lib/cn'
import { looksLikeUrl } from '@/shared/lib/url'
import { Button, ButtonLink } from '@/ui/Button'

const NAV = [
  { to: '/', label: 'Главная', end: true },
  { to: '/catalog', label: 'Каталог' },
  { to: '/lists', label: 'Мои списки' },
  { to: '/import', label: 'Импорт' },
  { to: '/schedule', label: 'Расписание' },
]

export function Header() {
  const { data: user } = useMe()
  const logout = useLogout()
  const navigate = useNavigate()
  const [query, setQuery] = useState('')

  function submitSearch(event: React.FormEvent) {
    event.preventDefault()
    const value = query.trim()
    if (!value) return
    // поле в шапке принимает и поисковый запрос, и ссылку на тайтл
    navigate(
      looksLikeUrl(value)
        ? `/import?url=${encodeURIComponent(value)}`
        : `/catalog?q=${encodeURIComponent(value)}`,
    )
  }

  return (
    <header className="sticky top-0 z-40 border-b border-border bg-bg/95 backdrop-blur-header">
      <div className="mx-auto flex h-[73px] w-full max-w-canvas items-center justify-between px-6 xl:px-[100px]">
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
                    'whitespace-nowrap font-mono text-mono tracking-[0.5px] transition-colors hover:text-fg',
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
          <form onSubmit={submitSearch} className="hidden md:block">
            <label className="flex w-[260px] items-center gap-2 rounded border border-border bg-surface px-3 py-2.5 focus-within:border-accent">
              <Search size={14} className="shrink-0 text-fg-dim" aria-hidden />
              <input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Поиск аниме или ссылка"
                aria-label="Поиск аниме или ссылка"
                className="w-full bg-transparent text-ui-sm text-fg outline-none placeholder:text-fg-dim"
              />
            </label>
          </form>

          <ButtonLink to="/import" leftIcon={<Link2 size={15} />} className="hidden sm:inline-flex">
            Добавить ссылку
          </ButtonLink>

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
