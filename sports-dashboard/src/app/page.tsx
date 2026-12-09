// ============================================================================
// Home – bookmaker-style event board: sports tree / events / analysis basket
// ============================================================================
'use client'

import { useState } from 'react'
import Link from 'next/link'
import { MatchList, applyLocalFilters, isBoardVisibleMatch } from '@/components/match/MatchList'
import { useFilterStore } from '@/store/filterStore'
import { MatchDetails } from '@/components/match/MatchDetails'
import { EventsShell } from '@/components/layout/EventsShell'
import { SportTabs } from '@/components/navigation/SportTabs'
import { DateCarousel } from '@/components/navigation/DateCarousel'
import { CompactFilters } from '@/components/filters/CompactFilters'
import { TopHero } from '@/components/home/TopHero'
import { AnalysisBasket } from '@/components/basket/AnalysisBasket'
import { OnboardingDialog } from '@/components/shared/OnboardingDialog'
import { useMatches, useLiveScores } from '@/hooks/useMatches'
import { useBasketStore } from '@/store/basketStore'
import type { Match } from '@/lib/types'

export default function HomePage() {
  const { data, total, isLoading, isError, error, fetchNextPage, hasNextPage, isFetchingNextPage } = useMatches()
  const { data: liveScores } = useLiveScores()
  const [selectedMatch, setSelectedMatch] = useState<Match | null>(null)

  const basketCount = useBasketStore(s => s.items.length)
  const filters = useFilterStore()

  const matches = (data?.data ?? []).filter(isBoardVisibleMatch)
  const filteredCount = applyLocalFilters(matches, filters).length
  const sportCounts = data?.sportCounts ?? {}

  return (
    <>
      <TopHero />
      <DateCarousel />

      {/* Sports live in the sidebar on desktop; these tabs cover narrow screens. */}
      <SportTabs sportCounts={sportCounts} className="lg:hidden" />

      <div className="border-b border-border bg-card">
        <div className="mx-auto max-w-[1700px] px-2 py-1.5 sm:px-4">
          <CompactFilters matchCount={filteredCount} />
        </div>
      </div>


      <EventsShell
        sportCounts={sportCounts}
        matches={matches}
        aside={<AnalysisBasket />}
        asideCount={basketCount}
      >
        {isError && (
          <div className="mb-3 rounded-md border border-destructive/50 bg-destructive/10 p-3 text-sm text-destructive">
            Couldn’t load events: {(error as Error)?.message ?? 'unknown error'}
          </div>
        )}

        <MatchList
          matches={matches}
          liveScores={liveScores ?? []}
          isLoading={isLoading}
          onSelect={setSelectedMatch}
        />
        {!isLoading && matches.length > 0 && (
          <div className="mt-4 flex flex-col items-center gap-2 text-xs text-muted-foreground">
            <span>Showing {matches.length} of {total} events{hasNextPage ? ' (filters apply to loaded events)' : ''}</span>
            {hasNextPage && (
              <button
                type="button"
                onClick={() => fetchNextPage()}
                disabled={isFetchingNextPage}
                className="rounded-full border border-border bg-card px-4 py-1.5 text-sm font-medium text-foreground transition hover:bg-muted disabled:opacity-50"
              >
                {isFetchingNextPage ? 'Loading...' : 'Load more'}
              </button>
            )}
          </div>
        )}
      </EventsShell>

      <section aria-label="About Pickly sports analytics" className="mx-auto max-w-[1700px] px-3 pt-8 pb-2 sm:px-4">
        <div className="rounded-xl border border-border/70 bg-card/60 p-4 sm:p-5 space-y-3">
          <h1 className="text-base font-bold text-foreground">
            PicklyPro: Verified Sports Picks, Dropping Odds & Public Results
          </h1>
          <p className="max-w-4xl text-xs leading-relaxed text-muted-foreground">
            PicklyPro tracks daily odds, model probabilities, Over/Under hit-rate tables, and line movements across 9 sports: Football, Basketball, Tennis, Ice Hockey, Baseball, Volleyball, Handball, Rugby, and MMA. Every pick is timestamped before kick-off with its full public settlement, closing line value (CLV), and flat-stake ROI. Analytics and statistics only, not a bookmaker.
          </p>
          <div className="flex flex-wrap gap-2 text-xs">
            <Link href="/top" className="rounded-md border border-border px-2.5 py-1 text-muted-foreground hover:text-foreground hover:bg-accent transition-colors">Top Picks</Link>
            <Link href="/totals" className="rounded-md border border-border px-2.5 py-1 text-muted-foreground hover:text-foreground hover:bg-accent transition-colors">Lines & Totals</Link>
            <Link href="/dropping-odds" className="rounded-md border border-border px-2.5 py-1 text-muted-foreground hover:text-foreground hover:bg-accent transition-colors">Dropping Odds</Link>
            <Link href="/fan-favourites" className="rounded-md border border-border px-2.5 py-1 text-muted-foreground hover:text-foreground hover:bg-accent transition-colors">Fan Favourites</Link>
            <Link href="/weekend" className="rounded-md border border-border px-2.5 py-1 text-muted-foreground hover:text-foreground hover:bg-accent transition-colors">Weekend Slip</Link>
            <Link href="/analysis" className="rounded-md border border-border px-2.5 py-1 text-muted-foreground hover:text-foreground hover:bg-accent transition-colors">Match Analysis</Link>
            <Link href="/stats" className="rounded-md border border-border px-2.5 py-1 text-muted-foreground hover:text-foreground hover:bg-accent transition-colors">Public Stats</Link>
            <Link href="/pricing" className="rounded-md border border-emerald-500/40 bg-emerald-500/10 px-2.5 py-1 font-medium text-emerald-500 hover:bg-emerald-500/20 transition-colors">PicklyPro Pass</Link>
          </div>
          <div className="flex flex-wrap items-center gap-1.5 text-[11px] pt-1">
            <span className="font-medium text-muted-foreground mr-1">Sports Hubs:</span>
            <Link href="/sports/football" className="rounded border border-border/80 px-2 py-0.5 text-muted-foreground hover:text-foreground hover:bg-accent transition-colors">Football</Link>
            <Link href="/sports/basketball" className="rounded border border-border/80 px-2 py-0.5 text-muted-foreground hover:text-foreground hover:bg-accent transition-colors">Basketball</Link>
            <Link href="/sports/tennis" className="rounded border border-border/80 px-2 py-0.5 text-muted-foreground hover:text-foreground hover:bg-accent transition-colors">Tennis</Link>
            <Link href="/sports/hockey" className="rounded border border-border/80 px-2 py-0.5 text-muted-foreground hover:text-foreground hover:bg-accent transition-colors">Ice Hockey</Link>
            <Link href="/sports/baseball" className="rounded border border-border/80 px-2 py-0.5 text-muted-foreground hover:text-foreground hover:bg-accent transition-colors">Baseball</Link>
            <Link href="/sports/volleyball" className="rounded border border-border/80 px-2 py-0.5 text-muted-foreground hover:text-foreground hover:bg-accent transition-colors">Volleyball</Link>
            <Link href="/sports/handball" className="rounded border border-border/80 px-2 py-0.5 text-muted-foreground hover:text-foreground hover:bg-accent transition-colors">Handball</Link>
            <Link href="/sports/rugby" className="rounded border border-border/80 px-2 py-0.5 text-muted-foreground hover:text-foreground hover:bg-accent transition-colors">Rugby</Link>
            <Link href="/sports/mma" className="rounded border border-border/80 px-2 py-0.5 text-muted-foreground hover:text-foreground hover:bg-accent transition-colors">MMA</Link>
          </div>
        </div>
      </section>

      <MatchDetails
        match={selectedMatch}
        open={!!selectedMatch}
        onOpenChange={(open) => !open && setSelectedMatch(null)}
        liveScore={selectedMatch && !selectedMatch.locked ? (liveScores ?? []).find(ls =>
          ls.homeTeam.toLowerCase() === selectedMatch.homeTeam.toLowerCase() &&
          ls.awayTeam.toLowerCase() === selectedMatch.awayTeam.toLowerCase()) ?? null : null}
      />

      {/* Asked once, right after a reader first signs in. */}
      <OnboardingDialog sportCounts={sportCounts} matches={matches} />
    </>
  )
}
