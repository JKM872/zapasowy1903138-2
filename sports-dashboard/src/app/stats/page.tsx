// ============================================================================
// Stats Page – analytics & accuracy breakdowns
// ============================================================================
'use client'

import { Loader2 } from 'lucide-react'
import { StatsOverview } from '@/components/stats/StatsOverview'
import { AccuracyChart } from '@/components/stats/AccuracyChart'
import { SportBreakdown } from '@/components/stats/SportBreakdown'
import { SeoMethodologySection } from '@/components/shared/SeoMethodologySection'
import { useStats } from '@/hooks/useMatches'

export default function StatsPage() {
  const { data, isLoading, isError, error } = useStats()

  return (
    <div className="mx-auto max-w-6xl space-y-6 px-3 py-6 sm:px-4">
      <div>
        <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">Stats</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Data coverage and prediction accuracy by sport.
        </p>
      </div>

      {isLoading && (
        <div className="flex items-center justify-center py-20">
          <Loader2 className="h-8 w-8 animate-spin text-muted-foreground" />
        </div>
      )}

      {isError && (
        <div className="rounded-md border border-destructive/50 bg-destructive/10 p-4 text-sm text-destructive">
          Couldn’t load stats: {(error as Error)?.message ?? 'unknown error'}
        </div>
      )}

      {data && (
        <>
          <StatsOverview data={data} />

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <AccuracyChart sportStats={data.sport_breakdown ?? []} />
            <SportBreakdown sportStats={data.sport_breakdown ?? []} />
          </div>
        </>
      )}
      <SeoMethodologySection
        title="How PicklyPro Public Stats & ROI Are Audited"
        intro="Every tracked fixture on PicklyPro is logged automatically prior to kick-off and evaluated against official full-time results. Our public stats dashboard breaks down model hit rate, flat 1-unit return on investment (ROI), and sport-by-sport coverage without hiding losing days or cherry-picking leagues."
        highlights={[
          {
            heading: 'Flat-Stake 1-Unit Accounting',
            body: 'All headline ROI figures use a consistent 1-unit flat stake at the benchmark entry odds recorded before kick-off. A draw on a 1X2 winner selection counts as a loss, and postponed or retired matches settle as void with zero profit or loss.',
          },
          {
            heading: 'Closing Line Value (CLV) & Market Anchors',
            body: 'Comparing entry prices against sharp closing benchmarks such as Pinnacle measures whether our models consistently beat the efficient closing market over large samples across Football, Basketball, Tennis, Ice Hockey, Volleyball, Handball, Baseball, Rugby, and MMA.',
          },
        ]}
        faqs={[
          {
            question: 'Are losing picks ever deleted from PicklyPro stats?',
            answer: 'No. Every published selection stays permanently in the public settled ledger, including losses, draws, and pre-match withdrawals.',
          },
          {
            question: 'How often do public stats update?',
            answer: 'Settlement pipelines run multiple times daily after final whistles, updating sport totals, bankroll curves, and 30-day rolling metrics automatically.',
          },
          {
            question: 'Where can I inspect individual settled picks?',
            answer: 'Visit Top Picks, Lines & Totals, or Fan Favourites to review every individual match, entry price, closing odds, and final score.',
          },
        ]}
      />
    </div>
  )
}
