import { Navigate, Outlet, useLocation } from 'react-router-dom'

import { useMe } from '@/features/auth/useAuth'
import { PageShell } from '@/components/layout/PageShell'

/** Пока сессия ещё не проверена, показываем скелет, а не редирект — иначе F5 выкидывает. */
function BootSkeleton() {
  return (
    <PageShell>
      <div className="page-shell flex flex-col gap-6 py-16">
        <div className="h-8 w-64 rounded skeleton-shimmer" />
        <div className="h-64 w-full rounded-lg skeleton-shimmer" />
      </div>
    </PageShell>
  )
}

export function RequireAuth() {
  const { data: user, isPending } = useMe()
  const location = useLocation()

  if (isPending) return <BootSkeleton />
  if (!user) {
    const next = encodeURIComponent(location.pathname + location.search)
    return <Navigate to={`/login?next=${next}`} replace />
  }
  return <Outlet />
}

export function RequireGuest() {
  const { data: user, isPending } = useMe()
  if (isPending) return <BootSkeleton />
  if (user) return <Navigate to="/" replace />
  return <Outlet />
}
