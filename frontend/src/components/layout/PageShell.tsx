import type { ReactNode } from 'react'

import { Footer } from '@/components/layout/Footer'
import { Header } from '@/components/layout/Header'
import { NeonStreaks } from '@/components/layout/NeonStreaks'
import { cn } from '@/shared/lib/cn'

interface PageShellProps {
  children: ReactNode
  withFooter?: boolean
  withStreaks?: boolean
  className?: string
}

export function PageShell({
  children,
  withFooter = false,
  withStreaks = true,
  className,
}: PageShellProps) {
  return (
    <div className="relative flex min-h-screen flex-col bg-bg">
      {withStreaks && <NeonStreaks className="h-[900px]" />}
      <Header />
      <main className={cn('relative flex-1', className)}>{children}</main>
      {withFooter && <Footer />}
    </div>
  )
}
