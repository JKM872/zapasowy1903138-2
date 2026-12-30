'use client'

import { useQuery } from '@tanstack/react-query'
import { Loader2, Scale, TrendingDown, TrendingUp } from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { cn } from '@/lib/utils'
import { getOddsCompare, type OddsCompareOutcomeQuote } from '@/lib/api'
import { useOddsFormat } from '@/store/oddsFormatStore'
import type { Match } from '@/lib/types'

function OutcomeCell({
  quote,
  isBest,
  fmtOdds,
}: {
  quote: OddsCompareOutcomeQuote | null
  isBest: boolean
  fmtOdds: (n: number | null | undefined) => string
}) {
  if (!quote) return <span className="text-muted-foreground">-</span>
  const pct = quote.changePct
  const moved = pct != null && Math.abs(pct) >= 1.5
  return (
    <div className="flex flex-col items-end gap-0.5 tabular-nums">
      <span className={cn('font-mono text-xs sm:text-sm', isBest ? 'font-bold text-emerald-500' : 'text-foreground')}>
        {fmtOdds(quote.odds)}
      </span>
      {quote.opening != null && moved && (
        <span className={cn(
          'inline-flex items-center gap-0.5 text-[10px] font-mono',
          (pct ?? 0) < 0 ? 'text-emerald-500' : 'text-rose-400',
        )}>
          {(pct ?? 0) < 0 ? <TrendingDown className="h-2.5 w-2.5" /> : <TrendingUp className="h-2.5 w-2.5" />}
          {fmtOdds(quote.opening)}
        </span>
      )}
    </div>
  )
}

export function OddsCompareTable({ match }: { match: Match }) {
  const { fmtOdds } = useOddsFormat()
  const eventId = match.eventId ? String(match.eventId) : ''

  const { data, isLoading, isError } = useQuery({
    queryKey: ['odds-compare', eventId, match.sport],
    queryFn: () => getOddsCompare({
      eventId,
      sport: match.sport,
      home: match.homeTeam,
      away: match.awayTeam,
      date: match.date,
    }),
    enabled: Boolean(eventId),
    staleTime: 180_000,
    retry: 1,
  })

  if (!eventId) return null

  return (
    <div className="rounded-xl border bg-card p-3 sm:p-4 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="flex items-center gap-1.5 text-sm font-semibold">
          <Scale className="h-4 w-4 text-primary" />
          Pinnacle vs Market Comparison
        </span>
        {data?.fairLine?.vigPct != null && (
          <Badge variant="outline" className="text-[10px] tabular-nums">
            {data.sharpBenchmark ?? 'Sharp'} vig {data.fairLine.vigPct.toFixed(2)}%
          </Badge>
        )}
      </div>

      {isLoading && (
        <div className="flex items-center gap-2 py-4 text-xs text-muted-foreground">
          <Loader2 className="h-3.5 w-3.5 animate-spin" /> Loading live bookmaker prices…
        </div>
      )}

      {isError && (
        <p className="text-xs text-muted-foreground">Multi-bookmaker comparison is temporarily unavailable.</p>
      )}

      {data && data.bookmakers.length > 0 && (
        <>
          {/* Pinnacle No-Vig Fair Line + Best Available +EV cards */}
          <div className={cn('grid gap-2', data.hasDraw ? 'grid-cols-1 sm:grid-cols-3' : 'grid-cols-1 sm:grid-cols-2')}>
            {(['home', ...(data.hasDraw ? ['draw'] : []), 'away'] as const).map((side) => {
              const bp = data.bestPrices?.[side]
              if (!bp) return null
              const label = side === 'home' ? match.homeTeam : side === 'away' ? match.awayTeam : 'Draw'
              return (
                <div
                  key={side}
                  className={cn(
                    'rounded-lg border p-2.5 text-xs space-y-1',
                    bp.isPositiveEv ? 'border-emerald-500/40 bg-emerald-500/[0.06]' : 'border-border bg-muted/20',
                  )}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate font-semibold text-foreground">{label}</span>
                    {bp.evVsFairPct != null && (
                      <span className={cn(
                        'shrink-0 rounded-full px-1.5 py-0.5 text-[10px] font-bold tabular-nums',
                        bp.evVsFairPct > 0
                          ? 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-400'
                          : 'bg-muted text-muted-foreground',
                      )}>
                        {bp.evVsFairPct > 0 ? '+' : ''}{bp.evVsFairPct.toFixed(1)}% EV
                      </span>
                    )}
                  </div>
                  <div className="flex items-baseline justify-between gap-2 tabular-nums">
                    <span className="font-mono text-base font-bold text-foreground">
                      {fmtOdds(bp.bestOdds)}{' '}
                      <span className="text-[10px] font-normal text-muted-foreground">({bp.bestBook})</span>
                    </span>
                    {bp.vsPinnaclePct != null && bp.vsPinnaclePct !== 0 && (
                      <span className={cn(
                        'text-[10px] font-semibold',
                        bp.vsPinnaclePct > 0 ? 'text-emerald-500' : 'text-muted-foreground',
                      )}>
                        {bp.vsPinnaclePct > 0 ? '+' : ''}{bp.vsPinnaclePct.toFixed(1)}% vs Pin
                      </span>
                    )}
                  </div>
                  {bp.fairOdds != null && (
                    <p className="text-[10px] text-muted-foreground tabular-nums">
                      No-vig fair: <b className="text-foreground">{fmtOdds(bp.fairOdds)}</b>
                      {bp.fairProb != null ? ` (${bp.fairProb.toFixed(1)}%)` : ''}
                    </p>
                  )}
                </div>
              )
            })}
          </div>

          {/* Per-bookmaker comparison table */}
          <div className="overflow-x-auto rounded-lg border border-border/80">
            <table className="w-full min-w-[420px] border-collapse text-xs sm:text-sm">
              <thead>
                <tr className="border-b border-border bg-muted/40 text-left text-[10px] uppercase tracking-wider text-muted-foreground">
                  <th className="px-3 py-2">Bookmaker</th>
                  <th className="px-3 py-2 text-right">1</th>
                  {data.hasDraw && <th className="px-3 py-2 text-right">X</th>}
                  <th className="px-3 py-2 text-right">2</th>
                  <th className="px-3 py-2 text-right">Vig</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border/60">
                {data.bookmakers.map((b) => (
                  <tr key={b.slug} className={cn('hover:bg-muted/20', b.isSharp && 'bg-primary/[0.04]')}>
                    <td className="px-3 py-2 font-medium text-foreground">
                      <span className="inline-flex items-center gap-1.5">
                        <span>{b.name}</span>
                        {b.isSharp && (
                          <Badge variant="outline" className="border-primary/40 bg-primary/10 px-1 py-0 text-[9px] text-primary">
                            Sharp
                          </Badge>
                        )}
                      </span>
                    </td>
                    <td className="px-3 py-2 text-right">
                      <OutcomeCell
                        quote={b.home}
                        isBest={Boolean(data.bestPrices?.home && b.homeOdds === data.bestPrices.home.bestOdds)}
                        fmtOdds={fmtOdds}
                      />
                    </td>
                    {data.hasDraw && (
                      <td className="px-3 py-2 text-right">
                        <OutcomeCell
                          quote={b.draw}
                          isBest={Boolean(data.bestPrices?.draw && b.drawOdds === data.bestPrices.draw.bestOdds)}
                          fmtOdds={fmtOdds}
                        />
                      </td>
                    )}
                    <td className="px-3 py-2 text-right">
                      <OutcomeCell
                        quote={b.away}
                        isBest={Boolean(data.bestPrices?.away && b.awayOdds === data.bestPrices.away.bestOdds)}
                        fmtOdds={fmtOdds}
                      />
                    </td>
                    <td className="px-3 py-2 text-right font-mono text-[11px] tabular-nums text-muted-foreground">
                      {b.vigPct != null ? `${b.vigPct.toFixed(1)}%` : '-'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      {data && data.bookmakers.length === 0 && (
        <p className="text-xs text-muted-foreground">No live bookmaker quotes available for this fixture.</p>
      )}
    </div>
  )
}
