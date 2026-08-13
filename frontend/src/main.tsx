import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { QueryClientProvider } from '@tanstack/react-query'
import { RouterProvider } from 'react-router-dom'

import { queryClient } from '@/app/queryClient'
import { router } from '@/app/router'
import { isTvDensity } from '@/shared/lib/density'
import { installSpatialNav } from '@/shared/lib/spatialNav'
import '@/styles/index.css'

const container = document.getElementById('root')
if (!container) throw new Error('Не найден корневой элемент #root')

// Только в ТВ-режиме: на десктопе стрелки принадлежат прокрутке страницы, а на
// Android TV перехват снимается сам после первой же проверки (см. spatialNav).
if (isTvDensity()) installSpatialNav()

createRoot(container).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  </StrictMode>,
)
