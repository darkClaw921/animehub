import type { ReactNode } from 'react'

import { Footer } from '@/components/layout/Footer'
import { Header } from '@/components/layout/Header'
import { NeonStreaks } from '@/components/layout/NeonStreaks'
import { TvModePrompt } from '@/components/layout/TvModeControls'
import { cn } from '@/shared/lib/cn'

interface PageShellProps {
  children: ReactNode
  withFooter?: boolean
  withStreaks?: boolean
  /**
   * Убрать шапку и подвал в ТВ-режиме. Нужно экрану плеера: он уходит в кинозал
   * (fixed inset-0) и накрывает страницу целиком, но шапка с подвалом при этом
   * остаются в порядке табуляции — семнадцать невидимых остановок для пульта.
   */
  bareOnTv?: boolean
  className?: string
}

export function PageShell({
  children,
  withFooter = false,
  withStreaks = true,
  bareOnTv = false,
  className,
}: PageShellProps) {
  const hideOnTv = bareOnTv ? 'tv:hidden' : undefined
  return (
    <div className="relative flex min-h-screen flex-col bg-bg">
      {withStreaks && <NeonStreaks className="h-[900px]" />}
      <Header className={hideOnTv} />
      <main className={cn('relative flex-1', className)}>{children}</main>
      {withFooter && <Footer className={hideOnTv} />}
      <TvModePrompt />
    </div>
  )
}
