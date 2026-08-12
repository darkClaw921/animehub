import { useMe } from '@/features/auth/useAuth'
import { PageShell } from '@/components/layout/PageShell'
import { LandingPage } from '@/pages/home/LandingPage'
import { MyHomePage } from '@/pages/home/MyHomePage'

/** Один адрес «/» — два экрана: гостю лендинг, вошедшему персональная главная. */
export function HomeRoute() {
  const { data: user, isPending } = useMe()

  if (isPending) {
    return (
      <PageShell>
        <div className="page-shell flex flex-col gap-6 py-16">
          <div className="h-10 w-80 rounded skeleton-shimmer" />
          <div className="h-80 w-full rounded-lg skeleton-shimmer" />
        </div>
      </PageShell>
    )
  }

  return user ? <MyHomePage /> : <LandingPage authenticated={false} />
}
