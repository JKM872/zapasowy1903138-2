// ============================================================================
// Home – bookmaker-style event board: sports tree / events / analysis basket
// ============================================================================
'use client'

import Link from 'next/link'
import { useRouter } from 'next/navigation'
import { MatchList, applyLocalFilters, isBoardVisibleMatch } from '@/components/match/MatchList'
import { useFilterStore } from '@/store/filterStore'
import { useMatchViewStore } from '@/store/matchViewStore'
import { matchHref } from '@/lib/api'
import { EventsShell } from '@/components/layout/EventsShell'
import { SportTabs } from '@/components/navigation/SportTabs'
import { DateCarousel } from '@/components/navigation/DateCarousel'
import { CompactFilters } from '@/components/filters/CompactFilters'
import { TopHero } from '@/components/home/TopHero'
import { AnalysisBasket } from '@/components/basket/AnalysisBasket'
import { OnboardingDialog } from '@/components/shared/OnboardingDialog'
import { FreePickNewsletterBox } from '@/components/shared/FreePickNewsletterBox'
import { SafeBoundary } from '@/components/shared/SafeBoundary'
import { useMatches, useLiveScores } from '@/hooks/useMatches'
import { useBasketStore } from '@/store/basketStore'
import type { Match } from '@/lib/types'

export function HomeClient() {
  const router = useRouter()
  const { data, total, isLoading, isError, error, fetchNextPage, hasNextPage, isFetchingNextPage } = useMatches()
  const filters = useFilterStore()
  const { data: liveScores } = useLiveScores(filters.sport)
  const setMatchView = useMatchViewStore((s) => s.setMatchView)

  const handleSelectMatch = (match: Match) => {
    const ls = !match.locked
      ? (liveScores ?? []).find(s =>
          (match.eventId && (s.eventId === match.eventId || String(s.id) === match.eventId)) ||
          ((s.homeTeam || '').toLowerCase() === (match.homeTeam || '').toLowerCase() &&
           (s.awayTeam || '').toLowerCase() === (match.awayTeam || '').toLowerCase())) ?? null
      : null
    setMatchView(match, ls, { from: '/', fromSport: filters.sport })
    router.push(matchHref(match, { from: '/' }))
  }

  const basketCount = useBasketStore(s => s.items.length)

  const matches = (data?.data ?? []).filter(isBoardVisibleMatch)
  const filteredCount = applyLocalFilters(matches, filters).length
  const sportCounts = data?.sportCounts ?? {}

  return (
    <>
      <SafeBoundary compact fallbackTitle="Top Picks summary unavailable">
        <TopHero />
      </SafeBoundary>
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
        isLoading={isLoading}
        aside={
          <SafeBoundary compact fallbackTitle="Analysis slip unavailable">
            <AnalysisBasket />
          </SafeBoundary>
        }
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
          onSelect={handleSelectMatch}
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

      <section aria-label="About PicklyPro sports analytics" className="mx-auto max-w-[1700px] px-3 pt-8 pb-2 sm:px-4 space-y-4">
        <FreePickNewsletterBox source="home" compact />
        <div className="rounded-xl border border-border/70 bg-card/60 p-4 sm:p-6 space-y-5">
          <div className="space-y-2">
            <h1 className="text-lg font-bold tracking-tight text-foreground sm:text-xl">
              PicklyPro: Verified Sports Picks, Dropping Odds &amp; Public Results
            </h1>
            <p className="max-w-4xl text-xs leading-relaxed text-muted-foreground sm:text-sm">
              PicklyPro is an independent quantitative sports analytics platform covering 9 major sports: Football, Basketball, Tennis, Ice Hockey, Baseball, Volleyball, Handball, Rugby, and MMA. Every tracked signal is timestamped before kick-off, benchmarked against sharp bookmaker prices such as Pinnacle, and audited publicly after full-time with flat-stake ROI and Closing Line Value (CLV). PicklyPro provides statistical analysis only and does not accept bets.
            </p>
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <div className="space-y-1.5">
              <h2 className="text-sm font-semibold text-foreground">Core Analytics Tools</h2>
              <p className="text-xs leading-relaxed text-muted-foreground">
                Browse daily fixtures and multi-bookmaker odds on the live match board, inspect verified <Link href="/top" className="underline hover:text-foreground">Top Picks</Link> with bankroll curves, audit 10-match and head-to-head Over/Under hit tables on <Link href="/totals" className="underline hover:text-foreground">Lines &amp; Totals</Link>, monitor live <Link href="/dropping-odds" className="underline hover:text-foreground">Dropping Odds</Link> smart money alerts, track consensus leans on <Link href="/fan-favourites" className="underline hover:text-foreground">Fan Favourites</Link>, and read free pre-match briefings in <Link href="/analysis" className="underline hover:text-foreground">Match Analysis</Link>.
              </p>
            </div>
            <div className="space-y-1.5">
              <h2 className="text-sm font-semibold text-foreground">How PicklyPro Verification Works</h2>
              <p className="text-xs leading-relaxed text-muted-foreground">
                Every pick is graded by model conviction. High-conviction Grade A selections are reserved for <Link href="/pricing" className="underline hover:text-foreground">PicklyPro Pass</Link> members before kick-off and become 100% public after settlement so anyone can audit wins, losses, voids, and CLV on <Link href="/stats" className="underline hover:text-foreground">Public Stats</Link>. Grade B and Grade C reads, editorial match previews, and settled archives stay open to Free visitors. Learn more on <Link href="/about" className="underline hover:text-foreground">About</Link>, <Link href="/how-to-use" className="underline hover:text-foreground">How to Use</Link>, or <Link href="/contact" className="underline hover:text-foreground">Contact</Link>.
              </p>
            </div>
          </div>

          <div className="space-y-2 border-t border-border/60 pt-4">
            <h2 className="text-sm font-semibold text-foreground">Frequently Asked Questions</h2>
            <div className="grid gap-3 md:grid-cols-3 text-xs text-muted-foreground">
              <div>
                <h3 className="font-semibold text-foreground">How does PicklyPro prove pick results?</h3>
                <p className="mt-1 leading-relaxed">
                  Every selection is logged with a pre-match UTC timestamp, entry price, and closing line benchmark before the event starts. All settled outcomes remain permanently visible in the public archive.
                </p>
              </div>
              <div>
                <h3 className="font-semibold text-foreground">What is included for free vs PicklyPro Pass?</h3>
                <p className="mt-1 leading-relaxed">
                  Free access covers the full daily schedule, bookmaker odds comparison, Grade B and Grade C reads, free match previews, and public historical records. PicklyPro Pass unlocks pre-match Grade A picks, full 10-match Over/Under tables, and live Smart Money alerts.
                </p>
              </div>
              <div>
                <h3 className="font-semibold text-foreground">Is PicklyPro a bookmaker or sportsbook?</h3>
                <p className="mt-1 leading-relaxed">
                  No. PicklyPro is a sports data and probability analytics platform. We never accept wagers, hold funds, or operate as a gambling operator. Users must be 18+.
                </p>
              </div>
            </div>
          </div>

          <div className="flex flex-wrap gap-2 text-xs">
            <Link href="/top" className="rounded-md border border-border px-2.5 py-1 text-muted-foreground hover:text-foreground hover:bg-accent transition-colors">Top Picks</Link>
            <Link href="/totals" className="rounded-md border border-border px-2.5 py-1 text-muted-foreground hover:text-foreground hover:bg-accent transition-colors">Lines &amp; Totals</Link>
            <Link href="/dropping-odds" className="rounded-md border border-border px-2.5 py-1 text-muted-foreground hover:text-foreground hover:bg-accent transition-colors">Dropping Odds</Link>
            <Link href="/fan-favourites" className="rounded-md border border-border px-2.5 py-1 text-muted-foreground hover:text-foreground hover:bg-accent transition-colors">Fan Favourites</Link>
            <Link href="/analysis" className="rounded-md border border-border px-2.5 py-1 text-muted-foreground hover:text-foreground hover:bg-accent transition-colors">Match Analysis</Link>
            <Link href="/stats" className="rounded-md border border-border px-2.5 py-1 text-muted-foreground hover:text-foreground hover:bg-accent transition-colors">Public Stats</Link>
            <Link href="/about" className="rounded-md border border-border px-2.5 py-1 text-muted-foreground hover:text-foreground hover:bg-accent transition-colors">About</Link>
            <Link href="/compare" className="rounded-md border border-border px-2.5 py-1 text-muted-foreground hover:text-foreground hover:bg-accent transition-colors">Compare Tools</Link>
            <Link href="/contact" className="rounded-md border border-border px-2.5 py-1 text-muted-foreground hover:text-foreground hover:bg-accent transition-colors">Contact</Link>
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
          <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
            <span className="font-medium text-muted-foreground mr-1">Popular Leagues:</span>
            <Link href="/leagues/nba" className="rounded border border-border/80 px-2 py-0.5 text-muted-foreground hover:text-foreground hover:bg-accent transition-colors">NBA</Link>
            <Link href="/leagues/nhl" className="rounded border border-border/80 px-2 py-0.5 text-muted-foreground hover:text-foreground hover:bg-accent transition-colors">NHL</Link>
            <Link href="/leagues/premier-league" className="rounded border border-border/80 px-2 py-0.5 text-muted-foreground hover:text-foreground hover:bg-accent transition-colors">Premier League</Link>
            <Link href="/leagues/champions-league" className="rounded border border-border/80 px-2 py-0.5 text-muted-foreground hover:text-foreground hover:bg-accent transition-colors">Champions League</Link>
            <Link href="/leagues/la-liga" className="rounded border border-border/80 px-2 py-0.5 text-muted-foreground hover:text-foreground hover:bg-accent transition-colors">La Liga</Link>
            <Link href="/leagues/serie-a" className="rounded border border-border/80 px-2 py-0.5 text-muted-foreground hover:text-foreground hover:bg-accent transition-colors">Serie A</Link>
            <Link href="/leagues/bundesliga" className="rounded border border-border/80 px-2 py-0.5 text-muted-foreground hover:text-foreground hover:bg-accent transition-colors">Bundesliga</Link>
            <Link href="/leagues/atp-wta" className="rounded border border-border/80 px-2 py-0.5 text-muted-foreground hover:text-foreground hover:bg-accent transition-colors">ATP &amp; WTA</Link>
          </div>
          <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
            <span className="font-medium text-muted-foreground mr-1">Free Calculators:</span>
            <Link href="/tools" className="rounded border border-emerald-500/35 bg-emerald-500/10 px-2 py-0.5 font-medium text-emerald-500 hover:bg-emerald-500/20 transition-colors">All Tools</Link>
            <Link href="/tools/odds-converter" className="rounded border border-border/80 px-2 py-0.5 text-muted-foreground hover:text-foreground hover:bg-accent transition-colors">Odds Converter</Link>
            <Link href="/tools/no-vig-calculator" className="rounded border border-border/80 px-2 py-0.5 text-muted-foreground hover:text-foreground hover:bg-accent transition-colors">No-Vig Fair Odds</Link>
            <Link href="/tools/ev-calculator" className="rounded border border-border/80 px-2 py-0.5 text-muted-foreground hover:text-foreground hover:bg-accent transition-colors">+EV Calculator</Link>
            <Link href="/tools/kelly-calculator" className="rounded border border-border/80 px-2 py-0.5 text-muted-foreground hover:text-foreground hover:bg-accent transition-colors">Kelly Criterion</Link>
            <Link href="/tools/clv-calculator" className="rounded border border-border/80 px-2 py-0.5 text-muted-foreground hover:text-foreground hover:bg-accent transition-colors">CLV Calculator</Link>
          </div>
        </div>
        <script
          type="application/ld+json"
          dangerouslySetInnerHTML={{
            __html: JSON.stringify({
              '@context': 'https://schema.org',
              '@type': 'FAQPage',
              mainEntity: [
                {
                  '@type': 'Question',
                  name: 'How does PicklyPro prove pick results?',
                  acceptedAnswer: {
                    '@type': 'Answer',
                    text: 'Every selection is logged with a pre-match UTC timestamp, entry price, and closing line benchmark before the event starts. All settled outcomes remain permanently visible in the public archive.',
                  },
                },
                {
                  '@type': 'Question',
                  name: 'What is included for free vs PicklyPro Pass?',
                  acceptedAnswer: {
                    '@type': 'Answer',
                    text: 'Free access covers the full daily schedule, bookmaker odds comparison, Grade B and Grade C reads, free match previews, and public historical records. PicklyPro Pass unlocks pre-match Grade A picks, full 10-match Over/Under tables, and live Smart Money alerts.',
                  },
                },
                {
                  '@type': 'Question',
                  name: 'Is PicklyPro a bookmaker or sportsbook?',
                  acceptedAnswer: {
                    '@type': 'Answer',
                    text: 'No. PicklyPro is a sports data and probability analytics platform. We never accept wagers, hold funds, or operate as a gambling operator. Users must be 18+.',
                  },
                },
              ],
            }),
          }}
        />
      </section>

      {/* Asked once, right after a reader first signs in. */}
      <OnboardingDialog sportCounts={sportCounts} matches={matches} />
    </>
  )
}
