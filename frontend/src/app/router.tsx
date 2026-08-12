import { lazy, Suspense } from 'react'
import { createBrowserRouter } from 'react-router-dom'

import { RequireAuth, RequireGuest } from '@/features/auth/guards'
import { PageShell } from '@/components/layout/PageShell'
import { AuthPage } from '@/pages/auth/AuthPage'
import { HomeRoute } from '@/pages/home/HomeRoute'
import { NotFoundPage } from '@/pages/NotFoundPage'
import { RouteError } from '@/pages/RouteError'

// тяжёлые экраны грузятся отдельными чанками: плеер тянет hls.js, каталог — фильтры
const CatalogPage = lazy(() => import('@/pages/catalog/CatalogPage'))
const AnimePage = lazy(() => import('@/pages/anime/AnimePage'))
const ImportPage = lazy(() => import('@/pages/import/ImportPage'))
const PlayerPage = lazy(() => import('@/pages/player/PlayerPage'))
const ListsPage = lazy(() => import('@/pages/lists/ListsPage'))
const SchedulePage = lazy(() => import('@/pages/schedule/SchedulePage'))
const SourcesPage = lazy(() => import('@/pages/sources/SourcesPage'))
const StaticPage = lazy(() => import('@/pages/static/StaticPage'))

function Loading() {
  return (
    <PageShell>
      <div className="page-shell flex flex-col gap-6 py-16">
        <div className="h-8 w-72 rounded skeleton-shimmer" />
        <div className="h-96 w-full rounded-lg skeleton-shimmer" />
      </div>
    </PageShell>
  )
}

function lazyRoute(element: React.ReactNode) {
  return <Suspense fallback={<Loading />}>{element}</Suspense>
}

export const router = createBrowserRouter([
  {
    path: '/',
    errorElement: <RouteError />,
    children: [
      { index: true, element: <HomeRoute /> },

      {
        element: <RequireGuest />,
        children: [
          { path: 'login', element: <AuthPage mode="login" /> },
          { path: 'register', element: <AuthPage mode="register" /> },
        ],
      },

      { path: 'catalog', element: lazyRoute(<CatalogPage />) },
      { path: 'anime/:animeId', element: lazyRoute(<AnimePage />) },
      { path: 'schedule', element: lazyRoute(<SchedulePage />) },
      // импорт публичен: шаги «ссылка → распознавание → эпизоды» работают без входа
      { path: 'import', element: lazyRoute(<ImportPage />) },
      { path: 'import/:jobId', element: lazyRoute(<ImportPage />) },
      { path: 'sources', element: lazyRoute(<SourcesPage />) },
      { path: 'status', element: lazyRoute(<SourcesPage statusOnly />) },
      { path: 'about', element: lazyRoute(<StaticPage page="about" />) },
      { path: 'legal/copyright', element: lazyRoute(<StaticPage page="copyright" />) },
      { path: 'legal/terms', element: lazyRoute(<StaticPage page="terms" />) },

      {
        element: <RequireAuth />,
        children: [
          { path: 'lists', element: lazyRoute(<ListsPage />) },
          // сегменты приходят как «s1» и «e12»: react-router 6 считает параметром
          // только двоеточие сразу после слэша, поэтому префиксы снимает сам экран
          { path: 'watch/:animeId/:season/:number', element: lazyRoute(<PlayerPage />) },
        ],
      },

      { path: '*', element: <NotFoundPage /> },
    ],
  },
])
