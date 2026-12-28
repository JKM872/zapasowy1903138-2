// ============================================================================
// Leaderboard Page – Prediction source performance ranking
// ============================================================================
'use client'

import Link from 'next/link'
import { Trophy, Medal, Target, Brain, BarChart3, TrendingUp, Loader2 } from 'lucide-react'
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Progress } from '@/components/ui/progress'
import { cn } from '@/lib/utils'
import { getSportConfig } from '@/lib/constants'
import { SportIcon } from '@/components/shared/SportIcon'
import { useStats, useBetStats } from '@/hooks/useMatches'

function getRankIcon(rank: number) {
  if (rank === 1) return <Trophy className="h-5 w-5 text-yellow-500" />
  if (rank === 2) return <Medal className="h-5 w-5 text-gray-400" />
  if (rank === 3) return <Medal className="h-5 w-5 text-amber-700" />
  return <span className="text-sm font-mono text-muted-foreground w-5 text-center">{rank}</span>
}

interface SourceEntry {
  rank: number
  name: string
  icon: typeof Target
  color: string
  /** Null when the API does not report coverage for this source. */
  coverage: number | null
  matchesTracked: number | null
  description: string
}

export default function LeaderboardPage() {
  const { data: stats, isLoading: statsLoading } = useStats(30)
  const { data: betStats, isLoading: betsLoading } = useBetStats()

  const isLoading = statsLoading || betsLoading
  const totalMatches = stats?.total_matches ?? 0

  const sources: SourceEntry[] = [
    {
      rank: 1,
      name: 'Statistical prediction',
      icon: Target,
      color: 'text-blue-500',
      coverage: totalMatches > 0 ? Math.round(((stats?.matches_with_predictions ?? 0) / totalMatches) * 100) : 0,
      matchesTracked: stats?.matches_with_predictions ?? 0,
      description: 'Algorithmic predictions with outcome probabilities',
    },
    {
      rank: 2,
      name: 'Fan Vote',
      icon: BarChart3,
      color: 'text-orange-500',
      coverage: totalMatches > 0 ? Math.round(((stats?.matches_with_sofascore ?? 0) / totalMatches) * 100) : 0,
      matchesTracked: stats?.matches_with_sofascore ?? 0,
      description: 'Pre-match community Fan Vote consensus',
    },
    {
      rank: 3,
      name: 'AI Match Engine',
      icon: Brain,
      color: 'text-violet-500',
      // The stats endpoint reports no AI coverage. This used to reuse the
      // statistical count, so both sources always showed an identical figure that was
      // never measured. Unknown is reported as unknown.
      coverage: null,
      matchesTracked: null,
      description: 'In-depth AI match analysis with reasoning',
    },
    {
      rank: 4,
      name: 'Bookmaker Odds',
      icon: TrendingUp,
      color: 'text-emerald-500',
      coverage: totalMatches > 0 ? Math.round(((stats?.matches_with_odds ?? 0) / totalMatches) * 100) : 0,
      matchesTracked: stats?.matches_with_odds ?? 0,
      description: 'Pre-match bookmaker odds consensus feed',
    },
    // Sources without a measured coverage sort last rather than as zero.
  ].sort((a, b) => (b.coverage ?? -1) - (a.coverage ?? -1))
    .map((s, i) => ({ ...s, rank: i + 1 }))

  return (
    <div className="mx-auto max-w-6xl space-y-5 px-3 py-6 sm:px-4">
      <div>
        <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">Model Coverage &amp; Accuracy</h1>
        <p className="text-muted-foreground mt-1">
          How each analytical signal layer contributes across tracked fixtures and how many events it covers.
          {!isLoading && (
            <> Based on {totalMatches.toLocaleString('en-GB')} events from the last 30 days.</>
          )}
        </p>
      </div>

      <section aria-label="Signal layers methodology" className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-border bg-card p-4 space-y-1">
          <p className="text-xs font-semibold text-foreground">Statistical Probability Model</p>
          <p className="text-xs leading-relaxed text-muted-foreground">
            Algorithmic win, draw, and goal projections calibrated against recent club form, home and away splits, and head-to-head results across 9 sports.
          </p>
        </div>
        <div className="rounded-xl border border-border bg-card p-4 space-y-1">
          <p className="text-xs font-semibold text-foreground">Community Fan Consensus</p>
          <p className="text-xs leading-relaxed text-muted-foreground">
            Pre-match crowd sentiment tracking vote volume and directional splits to spot public bias or strong consensus alignment before kick-off.
          </p>
        </div>
        <div className="rounded-xl border border-border bg-card p-4 space-y-1">
          <p className="text-xs font-semibold text-foreground">AI Match Engine</p>
          <p className="text-xs leading-relaxed text-muted-foreground">
            Multi-factor reasoning layer reviewing lineup news, rest schedules, trap risk, and market pricing context to grade selection conviction from A to C.
          </p>
        </div>
        <div className="rounded-xl border border-border bg-card p-4 space-y-1">
          <p className="text-xs font-semibold text-foreground">Bookmaker Odds Consensus</p>
          <p className="text-xs leading-relaxed text-muted-foreground">
            Pre-match decimal price tracking used to benchmark implied probabilities, detect significant line drops, and calculate Closing Line Value after settlement.
          </p>
        </div>
      </section>

      <section aria-label="Signal layer verification" className="rounded-xl border border-border/80 bg-card/60 p-4 space-y-2 text-xs leading-relaxed text-muted-foreground">
        <h2 className="text-sm font-semibold text-foreground">How Coverage &amp; Accuracy Are Measured</h2>
        <p>
          Every fixture tracked on PicklyPro is logged with a pre-match UTC timestamp before kick-off so signal coverage counts reflect real eligible events from the rolling 30-day archive rather than backfilled estimates. Coverage percentages divide events carrying each layer by the total tracked slate; any layer without a verified count is explicitly marked as no data rather than extrapolated from another feed.
        </p>
        <p>
          After full-time, graded selections settle automatically against official final scores and closing market prices to measure flat-stake return on investment, hit rate, and Closing Line Value across every supported competition. High-conviction Grade A picks remain masked before the start of play and unlock publicly once settled so visitors can independently audit every win, loss, and void in full transparency.
        </p>
      </section>

      <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
        <span>Verify settled performance across public ledgers:</span>
        <Link href="/stats" className="rounded-md border border-border px-2.5 py-1 text-foreground hover:bg-accent transition-colors">Public Stats</Link>
        <Link href="/top" className="rounded-md border border-border px-2.5 py-1 text-foreground hover:bg-accent transition-colors">Top Picks</Link>
        <Link href="/totals" className="rounded-md border border-border px-2.5 py-1 text-foreground hover:bg-accent transition-colors">Lines &amp; Totals</Link>
      </div>

      {isLoading ? (
        <div className="flex items-center justify-center py-20">
          <Loader2 className="h-6 w-6 animate-spin text-muted-foreground" />
        </div>
      ) : (
        <>
          {/* Podium – top 3 sources */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            {sources.slice(0, 3).map((entry) => {
              const Icon = entry.icon
              return (
                <Card
                  key={entry.name}
                  className={cn(
                    'relative overflow-hidden',
                    entry.rank === 1 && 'border-yellow-500/50 bg-yellow-500/5',
                    entry.rank === 2 && 'border-gray-400/50 bg-gray-400/5',
                    entry.rank === 3 && 'border-amber-700/50 bg-amber-700/5',
                  )}
                >
                  <CardHeader className="pb-2">
                    <div className="flex items-center justify-between">
                      {getRankIcon(entry.rank)}
                      <Badge variant="secondary" className="text-xs">
                        {entry.matchesTracked} events
                      </Badge>
                    </div>
                  </CardHeader>
                  <CardContent className="space-y-3">
                    <div className="flex items-center gap-3">
                      <div className={cn('rounded-full bg-muted p-2', entry.color)}>
                        <Icon className="h-5 w-5" />
                      </div>
                      <div>
                        <p className="font-semibold">{entry.name}</p>
                        <p className="text-xs text-muted-foreground line-clamp-1">{entry.description}</p>
                      </div>
                    </div>
                    <div>
                      <div className="flex items-center justify-between text-sm mb-1">
                        <span className="text-muted-foreground">Coverage</span>
                        <span className="font-mono font-semibold">
                          {entry.coverage != null ? `${entry.coverage}%` : 'no data'}
                        </span>
                      </div>
                      <Progress value={entry.coverage ?? 0} className="h-2" />
                    </div>
                  </CardContent>
                </Card>
              )
            })}
          </div>

          {/* Full source table */}
          <Card>
            <CardHeader>
              <CardTitle>All sources</CardTitle>
              <CardDescription>Coverage of all tracked events in the last 30 days</CardDescription>
            </CardHeader>
            <CardContent>
              <div className="space-y-2">
                {sources.map((entry) => {
                  const Icon = entry.icon
                  return (
                    <div key={entry.name} className="flex items-center gap-4 px-3 py-2.5 rounded-lg hover:bg-muted/50 transition-colors">
                      <div className="w-8 flex justify-center shrink-0">
                        {getRankIcon(entry.rank)}
                      </div>
                      <div className={cn('rounded-full bg-muted p-1.5 shrink-0', entry.color)}>
                        <Icon className="h-4 w-4" />
                      </div>
                      <div className="flex-1 min-w-0">
                        <p className="text-sm font-medium truncate">{entry.name}</p>
                        <p className="text-xs text-muted-foreground truncate">{entry.description}</p>
                      </div>
                      <div className="hidden sm:flex items-center gap-2 w-32">
                        <Progress value={entry.coverage ?? 0} className="h-1.5 flex-1" />
                        <span className="w-14 text-right font-mono text-sm">
                          {entry.coverage != null ? `${entry.coverage}%` : '-'}
                        </span>
                      </div>
                      <div className="w-24 text-right">
                        <span className="text-xs text-muted-foreground">
                          {entry.matchesTracked != null
                            ? `${entry.matchesTracked} events`
                            : 'no data'}
                        </span>
                      </div>
                    </div>
                  )
                })}
              </div>
            </CardContent>
          </Card>

          {/* Sport breakdown */}
          {stats?.sport_breakdown && stats.sport_breakdown.length > 0 && (
            <Card>
              <CardHeader>
                <CardTitle>Coverage by sport</CardTitle>
                <CardDescription>Prediction availability per sport</CardDescription>
              </CardHeader>
              <CardContent>
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
                  {stats.sport_breakdown.map((sp) => {
                    const pct = sp.total > 0 ? Math.round((sp.with_predictions / sp.total) * 100) : 0
                    return (
                      <div key={sp.sport} className="flex items-center gap-3 rounded-lg border p-3">
                        <SportIcon sport={sp.sport} colored className="h-4 w-4" />
                        <div className="min-w-0 flex-1">
                          <p className="text-sm font-medium">{getSportConfig(sp.sport).name}</p>
                          <p className="text-xs text-muted-foreground">
                            {sp.total.toLocaleString('en-GB')} events &middot;{' '}
                            {sp.with_predictions.toLocaleString('en-GB')} with predictions
                          </p>
                        </div>
                        <div className="flex shrink-0 items-center gap-2">
                          <Progress value={pct} className="h-1.5 w-16" />
                          <span className="w-9 text-right font-mono text-xs tabular-nums">{pct}%</span>
                        </div>
                      </div>
                    )
                  })}
                </div>
              </CardContent>
            </Card>
          )}

          {/* Your betting stats */}
          {betStats && betStats.total_bets > 0 && (
            <Card>
              <CardHeader>
                <CardTitle>Your results</CardTitle>
                <CardDescription>Stats from the picks you’ve saved</CardDescription>
              </CardHeader>
              <CardContent>
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
                  <div className="text-center">
                    <p className="text-2xl font-bold">{betStats.total_bets}</p>
                    <p className="text-xs text-muted-foreground">Picks</p>
                  </div>
                  <div className="text-center">
                    <p className="text-2xl font-bold text-emerald-500">
                      {typeof betStats.win_rate === 'number' && Number.isFinite(betStats.win_rate) ? `${betStats.win_rate.toFixed(1)}%` : '-'}
                    </p>
                    <p className="text-xs text-muted-foreground">Hit rate</p>
                  </div>
                  <div className="text-center">
                    <p className={cn('text-2xl font-bold tabular-nums', Number(betStats.total_profit ?? 0) >= 0 ? 'text-emerald-500' : 'text-red-500')}>
                      {typeof betStats.total_profit === 'number' && Number.isFinite(betStats.total_profit)
                        ? `${betStats.total_profit >= 0 ? '+' : ''}${betStats.total_profit.toFixed(2)}`
                        : '-'}
                    </p>
                    <p className="text-xs text-muted-foreground">Profit / loss</p>
                  </div>
                  <div className="text-center">
                    <p className={cn('text-2xl font-bold tabular-nums', Number(betStats.roi ?? 0) >= 0 ? 'text-emerald-500' : 'text-red-500')}>
                      {typeof betStats.roi === 'number' && Number.isFinite(betStats.roi) ? `${betStats.roi.toFixed(1)}%` : '-'}
                    </p>
                    <p className="text-xs text-muted-foreground">ROI</p>
                  </div>
                </div>
              </CardContent>
            </Card>
          )}
        </>
      )}
    </div>
  )
}
