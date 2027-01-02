// ============================================================================
// EventsShell – three-column SofaScore/Flashscore layout: sports / events / slip
// ============================================================================
'use client'

import { useState, type ReactNode } from 'react'
import { PanelLeft, ShoppingCart, ChevronUp } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Sheet, SheetContent, SheetHeader, SheetTitle, SheetTrigger } from '@/components/ui/sheet'
import { SportSidebar } from './SportSidebar'
import { useBasketStore } from '@/store/basketStore'
import { useOddsFormat } from '@/store/oddsFormatStore'
import { useLang } from '@/store/languageStore'
import type { Match } from '@/lib/types'

interface Props {
  sportCounts?: Record<string, number>
  matches?: Match[]
  isLoading?: boolean
  /** Right rail content. When omitted the shell falls back to two columns. */
  aside?: ReactNode
  /** Number shown on the mobile/tablet basket button. */
  asideCount?: number
  children: ReactNode
}

export function EventsShell({
  sportCounts,
  matches,
  isLoading = false,
  aside,
  asideCount = 0,
  children,
}: Props) {
  const [sportsOpen, setSportsOpen] = useState(false)
  const [basketOpen, setBasketOpen] = useState(false)
  const basketItems = useBasketStore((s) => s.items)
  const { fmtOdds } = useOddsFormat()
  const { t } = useLang()

  const combinedOdds = basketItems.reduce((acc, i) => acc * i.odds, 1)

  return (
    <div className="mx-auto w-full max-w-[1700px] px-2 pt-2 sm:px-4">
      {/* Compact mobile/tablet controls (hidden on xl+ where both rails are pinned) */}
      <div className={aside ? 'flex items-center gap-2 pb-2 xl:hidden' : 'flex items-center gap-2 pb-2 lg:hidden'}>
        <Sheet open={sportsOpen} onOpenChange={setSportsOpen}>
          <SheetTrigger asChild>
            <Button variant="outline" size="sm" className="h-8 gap-1.5 text-xs lg:hidden">
              <PanelLeft className="h-3.5 w-3.5" />
              {t('Ligi', 'Leagues')}
            </Button>
          </SheetTrigger>
          <SheetContent side="left" className="w-[280px] overflow-y-auto">
            <SheetHeader>
              <SheetTitle>{t('Sporty i ligi', 'Sports & Leagues')}</SheetTitle>
            </SheetHeader>
            <div className="mt-3">
              <SportSidebar
                sportCounts={sportCounts}
                matches={matches}
                isLoading={isLoading}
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
                {t('Kupon', 'Slip')}
                {asideCount > 0 && (
                  <span className="rounded-full bg-background/20 px-1.5 text-[10px] font-bold tabular-nums">
                    {asideCount}
                  </span>
                )}
              </Button>
            </SheetTrigger>
            <SheetContent side="right" className="w-[340px] overflow-y-auto">
              <SheetHeader>
                <SheetTitle>{t('Kupon analityczny', 'Analysis slip')}</SheetTitle>
              </SheetHeader>
              <div className="mt-3">{aside}</div>
            </SheetContent>
          </Sheet>
        )}
      </div>

      <div
        className={
          aside
            ? 'grid gap-3 lg:grid-cols-[224px_minmax(0,1fr)] xl:grid-cols-[224px_minmax(0,1fr)_300px]'
            : 'grid gap-3 lg:grid-cols-[224px_minmax(0,1fr)]'
        }
      >
        {/* Sports tree – anchored below Header (3.5rem) + sticky DateCarousel (~3rem) */}
        <aside className="hidden lg:block">
          <div className="sticky top-[6.75rem] max-h-[calc(100vh-7.5rem)] overflow-y-auto rounded-lg border border-border bg-panel p-2 scrollbar-thin">
            <SportSidebar sportCounts={sportCounts} matches={matches} isLoading={isLoading} />
          </div>
        </aside>

        {/* Events */}
        <div className={aside && asideCount > 0 ? 'min-w-0 pb-20 xl:pb-4' : 'min-w-0 pb-4'}>
          {children}
        </div>

        {/* Basket right rail – visible on standard laptops (1280px+) */}
        {aside && (
          <aside className="hidden xl:block">
            <div className="sticky top-[6.75rem] max-h-[calc(100vh-7.5rem)] overflow-y-auto rounded-lg border border-border bg-panel scrollbar-thin">
              {aside}
            </div>
          </aside>
        )}
      </div>

      {/* Instant floating bottom Slip bar on mobile/tablet whenever a user taps any odds */}
      {aside && asideCount > 0 && !basketOpen && (
        <div className="fixed bottom-3 left-3 right-3 z-40 mx-auto max-w-md xl:hidden">
          <button
            type="button"
            onClick={() => setBasketOpen(true)}
            className="flex w-full items-center justify-between gap-3 rounded-xl border border-primary/60 bg-primary px-4 py-2.5 text-primary-foreground shadow-lg transition-transform active:scale-[0.99]"
          >
            <div className="flex items-center gap-2.5 min-w-0">
              <span className="flex h-6 min-w-6 items-center justify-center rounded-full bg-background/20 px-1.5 font-mono text-xs font-bold tabular-nums">
                {asideCount}
              </span>
              <div className="text-left min-w-0">
                <p className="text-xs font-bold leading-tight">
                  {t('Kupon analityczny', 'Analysis Slip')}
                </p>
                <p className="text-[11px] opacity-90 font-mono tabular-nums">
                  {t('Kurs łączny', 'Combined')}: @{fmtOdds(combinedOdds)}
                </p>
              </div>
            </div>
            <span className="inline-flex items-center gap-1 rounded-md bg-background/20 px-2.5 py-1 text-xs font-bold">
              {t('Otwórz', 'Open')}
              <ChevronUp className="h-3.5 w-3.5" />
            </span>
          </button>
        </div>
      )}
    </div>
  )
}
