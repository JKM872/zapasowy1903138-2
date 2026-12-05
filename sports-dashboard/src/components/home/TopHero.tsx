// ============================================================================
// TopHero – compact Top Picks command strip above the event board.
// Keeps the match list visible above the fold while highlighting today's Top
// Picks, verified hit rate, and an expandable recent-winners drawer.
// ============================================================================
'use client'
import { useState } from 'react'
import Link from 'next/link'
import { useQuery } from '@tanstack/react-query'
import {
  ArrowRight, CheckCircle2, ChevronDown, Crown, Lock, Star, XCircle,
} from 'lucide-react'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { getSportConfig } from '@/lib/constants'
import { SportIcon } from '@/components/shared/SportIcon'
import { LocalTime } from '@/components/shared/LocalTime'
import { useOddsFormat } from '@/store/oddsFormatStore'
import { getTopPicks, topTodayLine, type TopPick } from '@/lib/api'

function splitMatch(match: string): [string, string] {
  const [h, a] = match.split(/\s+vs\.?\s+/i)
  return [h ?? match, a ?? '']
}

function PickCard({ p }: { p: TopPick }) {
  const { fmtOdds } = useOddsFormat()
  const [home, away] = splitMatch(p.match)
  const st = p.result?.status
  return (
    <div className="flex min-w-[240px] max-w-[290px] flex-1 flex-col gap-2 rounded-lg border border-border bg-card p-3">
      <div className="flex items-center justify-between gap-2 text-[11px] text-muted-foreground">
        <span className="flex min-w-0 items-center gap-1.5">
          <SportIcon sport={p.sport} colored className="h-3.5 w-3.5 shrink-0" />
          <span className="truncate">
            {getSportConfig(p.sport).name}
            {p.league ? ` · ${p.league}` : ''}
          </span>
        </span>
        <LocalTime date={p.date} time={p.time} iso={p.kickoffUtc} className="shrink-0" />
      </div>
      <div className="truncate text-sm font-semibold leading-snug" title={`${home} – ${away}`}>
        {home} <span className="font-normal text-muted-foreground">–</span> {away}
      </div>
      <div className="mt-auto flex items-center justify-between gap-2">
        <span className="min-w-0 truncate text-xs text-muted-foreground" title={p.pick}>
          Pick: <b className="text-foreground">{p.pick}</b>
        </span>
        <span className="shrink-0 rounded-md bg-primary/15 px-2 py-0.5 text-xs font-bold tabular-nums text-primary">
          {p.oddsMarket === '2way_equiv' && p.odds2 ? fmtOdds(p.odds2) : p.odds ? fmtOdds(p.odds) : '—'}
          {p.oddsMarket === '2way_equiv' && p.odds2 && <span className="ml-1 text-[10px] font-normal">OT</span>}
        </span>
      </div>
      {st === 'won' && (
        <span className="flex items-center gap-1 text-xs font-medium text-emerald-500">
          <CheckCircle2 className="h-3.5 w-3.5 shrink-0" /> Won {p.result?.score}
        </span>
      )}
      {(st === 'lost' || st === 'draw') && (
        <span className="flex items-center gap-1 text-xs font-medium text-rose-500">
          <XCircle className="h-3.5 w-3.5 shrink-0" /> Lost {p.result?.score}
        </span>
      )}
    </div>
  )
}

export function TopHero() {
  const { data } = useQuery({ queryKey: ['top-picks'], queryFn: getTopPicks, staleTime: 60_000 })
  const [showWinners, setShowWinners] = useState(false)

  if (!data) return null

  const s = data.summary
  const today = data.days[0]
  const lockedToday = today?.locked ?? 0
  const openToday = (today?.picks ?? []).filter(p => !p.result?.status)
  const recentWins = data.days
    .flatMap(d => d.picks)
    .filter(p => p.result?.status === 'won')
    .slice(0, 6)
  const statusLine = topTodayLine(data.todayStatus)

  return (
    <section className="border-b border-border bg-gradient-to-r from-primary/10 via-card/60 to-card/40">
      <div className="mx-auto max-w-[1700px] space-y-2.5 px-2 py-2.5 sm:px-4">
        {/* Compact single-row command bar so match rows appear immediately above the fold */}
        <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
          <div className="flex items-center gap-2">
            <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-primary/15 text-primary">
              <Star className="h-4 w-4" />
            </span>
            <div className="leading-tight">
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="text-sm font-bold tracking-tight sm:text-base">Top Picks</h1>
                {lockedToday > 0 && !data.isSubscriber && (
                  <span className="inline-flex items-center gap-1 rounded-full border border-primary/40 bg-primary/10 px-2 py-0.5 text-[11px] font-semibold text-primary">
                    <Lock className="h-3 w-3" />
                    {lockedToday} today
                  </span>
                )}
                {data.isSubscriber && openToday.length > 0 && (
                  <span className="inline-flex items-center gap-1 rounded-full bg-primary/15 px-2 py-0.5 text-[11px] font-semibold text-primary">
                    {openToday.length} live today
                  </span>
                )}
              </div>
              <p className="hidden text-xs text-muted-foreground md:block">
                {statusLine && lockedToday === 0 && openToday.length === 0
                  ? statusLine
                  : 'Highest-conviction daily picks · every settled pick stays public'}
              </p>
            </div>
          </div>

          {/* Transparent settled summary pill */}
          {s.settled > 0 && (
            <Link
              href="/top"
              className="flex items-center gap-2 rounded-md border border-border bg-card/90 px-2.5 py-1 text-xs transition-colors hover:border-primary/40"
              title="View full settled record, ROI, CLV and bankroll chart"
            >
              <span className="text-muted-foreground">Public record:</span>
              <span className="font-bold tabular-nums text-foreground">
                {s.hitRate != null ? `${s.hitRate.toFixed(0)}%` : '—'} hit rate
              </span>
              <span className="hidden text-muted-foreground tabular-nums sm:inline">
                ({s.won}/{s.settled})
              </span>
              <ArrowRight className="h-3 w-3 text-primary" />
            </Link>
          )}

          <div className="ml-auto flex items-center gap-2">
            {recentWins.length > 0 && (
              <Button
                type="button"
                variant="ghost"
                size="sm"
                onClick={() => setShowWinners(v => !v)}
                className="h-8 gap-1 px-2.5 text-xs text-muted-foreground hover:text-foreground"
                aria-expanded={showWinners}
              >
                <CheckCircle2 className="h-3.5 w-3.5 text-emerald-500" />
                <span className="hidden sm:inline">Recent winners</span>
                <span className="sm:hidden">Winners</span>
                <span className="tabular-nums opacity-70">({recentWins.length})</span>
                <ChevronDown className={cn('h-3.5 w-3.5 transition-transform', showWinners && 'rotate-180')} />
              </Button>
            )}

            {!data.isSubscriber && lockedToday > 0 && (
              <Button asChild size="sm" className="h-8 gap-1.5 text-xs">
                <Link href="/pricing">
                  <Crown className="h-3.5 w-3.5" />
                  <span className="hidden sm:inline">Unlock Top Picks · $5/wk</span>
                  <span className="sm:hidden">Unlock</span>
                </Link>
              </Button>
            )}
          </div>
        </div>

        {/* Subscriber's open picks for today stay immediately visible */}
        {data.isSubscriber && openToday.length > 0 && (
          <div className="flex gap-2.5 overflow-x-auto pb-1 scrollbar-none">
            {openToday.map((p, i) => <PickCard key={`${p.match}-${i}`} p={p} />)}
          </div>
        )}

        {/* Expandable recent winners drawer — hidden by default so board sits above the fold */}
        {showWinners && recentWins.length > 0 && (
          <div className="border-t border-border/60 pt-2.5">
            <div className="mb-2 flex items-center justify-between">
              <h2 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                Recent settled winners
              </h2>
              <Link href="/top" className="flex items-center gap-1 text-xs font-medium text-primary hover:underline">
                Full history &amp; bankroll <ArrowRight className="h-3 w-3" />
              </Link>
            </div>
            <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
              {recentWins.map((p, i) => <PickCard key={`${p.match}-${i}`} p={p} />)}
            </div>
          </div>
        )}
      </div>
    </section>
  )
}
