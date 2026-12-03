// ============================================================================
// EventsShell – three-column bookmaker layout: sports / events / basket
// ============================================================================
'use client'

import { useState, type ReactNode } from 'react'
import { PanelLeft, ShoppingCart } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Sheet, SheetContent, SheetHeader, SheetTitle, SheetTrigger } from '@/components/ui/sheet'
import { SportSidebar } from './SportSidebar'
import type { Match } from '@/lib/types'

interface Props {
  sportCounts?: Record<string, number>
  matches?: Match[]
  /** Right rail content. When omitted the shell falls back to two columns. */
  aside?: ReactNode
  /** Number shown on the mobile basket button. */
  asideCount?: number
  children: ReactNode
}

/**
 * The old layout squeezed everything into `max-w-5xl` with horizontal sport
 * tabs, which is why the event rows had no room and elements piled up. Sports
 * and the basket move into side panels so the middle column can breathe.
 */
export function EventsShell({
  sportCounts,
  matches,
  aside,
  asideCount = 0,
  children,
}: Props) {
  const [sportsOpen, setSportsOpen] = useState(false)
  const [basketOpen, setBasketOpen] = useState(false)

  return (
    <div className="mx-auto w-full max-w-[1700px] px-2 pt-2 sm:px-4">
      {/* Mobile panel triggers – Sports are already shown in SportTabs above, so
          the left button opens the Leagues tree and the right opens the Slip. */}
      <div className="flex items-center gap-2 pb-2 lg:hidden">
        <Sheet open={sportsOpen} onOpenChange={setSportsOpen}>
          <SheetTrigger asChild>
            <Button variant="outline" size="sm" className="h-8 gap-1.5 text-xs">
              <PanelLeft className="h-3.5 w-3.5" />
              Leagues
            </Button>
          </SheetTrigger>
          <SheetContent side="left" className="w-[280px] overflow-y-auto">
            <SheetHeader>
              <SheetTitle>Sports &amp; Leagues</SheetTitle>
            </SheetHeader>
            <div className="mt-3">
              <SportSidebar
                sportCounts={sportCounts}
                matches={matches}
                onNavigate={() => setSportsOpen(false)}
              />
            </div>
          </SheetContent>
        </Sheet>

        {aside && (
          <Sheet open={basketOpen} onOpenChange={setBasketOpen}>
            <SheetTrigger asChild>
              <Button
                variant={asideCount > 0 ? 'default' : 'outline'}
                size="sm"
                className="ml-auto h-8 gap-1.5 text-xs"
              >
                <ShoppingCart className="h-3.5 w-3.5" />
                Slip
                {asideCount > 0 && (
                  <span className="rounded-full bg-background/20 px-1.5 text-[10px] font-bold tabular-nums">
                    {asideCount}
                  </span>
                )}
              </Button>
            </SheetTrigger>
            <SheetContent side="right" className="w-[340px] overflow-y-auto">
              <SheetHeader>
                <SheetTitle>Analysis slip</SheetTitle>
              </SheetHeader>
              <div className="mt-3">{aside}</div>
            </SheetContent>
          </Sheet>
        )}
      </div>

      <div
        className={
          aside
            ? 'grid gap-3 lg:grid-cols-[232px_minmax(0,1fr)] xl:grid-cols-[232px_minmax(0,1fr)_324px]'
            : 'grid gap-3 lg:grid-cols-[232px_minmax(0,1fr)]'
        }
      >
        {/* Sports tree – anchored below both Header (3.5rem) and sticky DateCarousel (~3.25rem) */}
        <aside className="hidden lg:block">
          <div className="sticky top-[7.25rem] max-h-[calc(100vh-8rem)] overflow-y-auto rounded-md border border-border bg-panel p-2 scrollbar-thin">
            <SportSidebar sportCounts={sportCounts} matches={matches} />
          </div>
        </aside>

        {/* Events */}
        <div className="min-w-0 pb-4">{children}</div>

        {/* Basket */}
        {aside && (
          <aside className="hidden xl:block">
            <div className="sticky top-[7.25rem] max-h-[calc(100vh-8rem)] overflow-y-auto rounded-md border border-border bg-panel scrollbar-thin">
              {aside}
            </div>
          </aside>
        )}
      </div>
    </div>
  )
}
