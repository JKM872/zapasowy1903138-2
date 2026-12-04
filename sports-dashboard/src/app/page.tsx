// ============================================================================
// Home – bookmaker-style event board: sports tree / events / analysis basket
// ============================================================================
'use client'

import { useState } from 'react'
import { MatchList, applyLocalFilters } from '@/components/match/MatchList'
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

  const matches = data?.data ?? []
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

      <MatchDetails
        match={selectedMatch}
        open={!!selectedMatch}
        onOpenChange={(open) => !open && setSelectedMatch(null)}
        liveScore={selectedMatch ? (liveScores ?? []).find(ls =>
          ls.homeTeam.toLowerCase() === selectedMatch.homeTeam.toLowerCase() &&
          ls.awayTeam.toLowerCase() === selectedMatch.awayTeam.toLowerCase()) ?? null : null}
      />

      {/* Asked once, right after a reader first signs in. */}
      <OnboardingDialog sportCounts={sportCounts} matches={matches} />
    </>
  )
}
