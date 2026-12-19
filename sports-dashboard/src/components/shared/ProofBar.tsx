// ============================================================================
// ProofBar – Verified Market Edge (Last 7 Days, Unedited Automated Log)
// Displayed directly above main tables on /dropping-odds and /top.
// ============================================================================
'use client'

import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { CheckCircle2, ChevronDown, ChevronUp, ShieldCheck, TrendingUp } from 'lucide-react'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { cn } from '@/lib/utils'
import { getProofBar } from '@/lib/api'
import { SportIcon } from '@/components/shared/SportIcon'
import { LocalTime } from '@/components/shared/LocalTime'
import { useOddsFormat } from '@/store/oddsFormatStore'

export function ProofBar() {
  const { fmtOdds } = useOddsFormat()
  const [logOpen, setLogOpen] = useState(false)

  const { data } = useQuery({
    queryKey: ['proof-bar'],
    queryFn: getProofBar,
    staleTime: 120_000,
    refetchInterval: 300_000,
  })

  if (!data || data.totalSignalsLogged === 0) return null

  const avgClv = data.avgClvBeatPct
  const catchEv = data.biggestCatch

  return (
    <Card className="border-emerald-500/30 bg-emerald-500/[0.03]">
      <CardHeader className="pb-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <CardTitle className="flex items-center gap-2 text-sm font-bold sm:text-base">
            <ShieldCheck className="h-4 w-4 text-emerald-500" />
            Verified Market Edge (Last 7 Days, Unedited Automated Log)
          </CardTitle>
          <Badge variant="outline" className="border-emerald-500/40 bg-emerald-500/10 text-[10px] font-semibold text-emerald-500">
            <TrendingUp className="mr-1 h-3 w-3" />
            Live Timestamped Archive
          </Badge>
        </div>
      </CardHeader>

      <CardContent className="space-y-3">
        {/* 3 proof metric tiles */}
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <div className="rounded-lg border bg-card/80 p-3">
            <p className="text-[11px] font-medium uppercase tracking-wide text-muted-foreground">
              Avg. CLV Beat
            </p>
            <p className={cn(
              'mt-0.5 text-xl font-bold tabular-nums',
              avgClv != null && avgClv > 0 ? 'text-emerald-500' : 'text-foreground',
            )}>
              {avgClv != null ? `${avgClv > 0 ? '+' : ''}${avgClv.toFixed(1)}%` : '-'}
            </p>
            <p className="text-[11px] text-muted-foreground">
              {data.clvBasis === 'pinnacle_close'
                ? 'Caught before Pinnacle closing line'
                : 'Caught before closing market move'}
            </p>
          </div>

          <div className="rounded-lg border bg-card/80 p-3">
            <p className="text-[11px] font-medium uppercase tracking-wide text-muted-foreground">
              Biggest Catch (7d)
            </p>
            {catchEv ? (
              <>
                <p className="mt-0.5 text-xl font-bold font-mono tabular-nums text-foreground">
                  {fmtOdds(catchEv.openOdds)} → {fmtOdds(catchEv.currentOdds)}{' '}
                  <span className="text-sm font-bold text-amber-500">
                    (-{catchEv.dropPct.toFixed(1)}%)
                  </span>
                </p>
                <p className="truncate text-[11px] text-muted-foreground" title={`${catchEv.match} (${catchEv.league})`}>
                  {catchEv.hoursBeforeKickoff != null
                    ? `Timestamped ${catchEv.hoursBeforeKickoff.toFixed(1)}h before kickoff · ${catchEv.match}`
                    : `Timestamped before kickoff · ${catchEv.match}`}
                </p>
              </>
            ) : (
              <>
                <p className="mt-0.5 text-xl font-bold tabular-nums">-</p>
                <p className="text-[11px] text-muted-foreground">Waiting for completed moves</p>
              </>
            )}
          </div>

          <div className="rounded-lg border bg-card/80 p-3">
            <p className="text-[11px] font-medium uppercase tracking-wide text-muted-foreground">
              Match Winner Signals Logged
            </p>
            <p className="mt-0.5 text-xl font-bold tabular-nums">
              {data.totalSignalsLogged.toLocaleString('en-US')}
            </p>
            <p className="text-[11px] text-muted-foreground">
              Match Winner wins &amp; losses tracked
              {data.settledCount ? ` (${data.wonCount ?? 0}W / ${data.lostCount ?? 0}L settled)` : ''}
            </p>
          </div>
        </div>

        {/* Toggleable Unedited 7-Day Automated Log */}
        {data.log.length > 0 && (
          <div>
            <button
              type="button"
              onClick={() => setLogOpen((v) => !v)}
              className="flex w-full items-center justify-between gap-2 rounded-md border bg-card/60 px-3 py-1.5 text-left text-xs font-medium text-muted-foreground transition-colors hover:bg-muted/50 hover:text-foreground"
            >
              <span className="flex min-w-0 items-center gap-1.5">
                <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-500" />
                <span className="truncate">Inspect Unedited 7-Day Automated Log ({data.log.length} recent verified signals)</span>
              </span>
              {logOpen ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
            </button>

            {logOpen && (
              <div className="mt-2 overflow-x-auto rounded-md border bg-card/90">
                <table className="w-full min-w-[520px] text-xs tabular-nums">
                  <thead className="border-b bg-muted/40 text-[11px] text-muted-foreground">
                    <tr>
                      <th className="px-2.5 py-1.5 text-left font-medium">Match / Side</th>
                      <th className="px-2.5 py-1.5 text-left font-medium">Detected at</th>
                      <th className="px-2.5 py-1.5 text-right font-medium">Current / Close</th>
                      <th className="px-2.5 py-1.5 text-right font-medium">Move / CLV</th>
                      <th className="px-2.5 py-1.5 text-right font-medium">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border/50">
                    {data.log.slice(0, 20).map((row) => (
                      <tr key={row.id} className="hover:bg-muted/20">
                        <td className="px-2.5 py-1.5">
                          <div className="flex items-center gap-1.5">
                            <SportIcon sport={row.sport} colored className="h-3.5 w-3.5 shrink-0" />
                            <span className="font-medium text-foreground">{row.match}</span>
                          </div>
                          <div className="text-[10px] text-muted-foreground">
                            {row.date} · {row.league || row.sport} · Side: <b className="text-foreground">{row.side}</b> ({row.source})
                          </div>
                        </td>
                        <td className="px-2.5 py-1.5 font-mono text-[11px] text-muted-foreground">
                          <LocalTime date={row.date} iso={row.detectedAt} />{' '}
                          {row.detectedOdds != null && (
                            <span className="font-semibold text-foreground">@ {fmtOdds(row.detectedOdds)}</span>
                          )}
                        </td>
                        <td className="px-2.5 py-1.5 text-right font-mono font-semibold">
                          {row.currentOrCloseOdds != null ? fmtOdds(row.currentOrCloseOdds) : '-'}
                        </td>
                        <td className="px-2.5 py-1.5 text-right font-mono">
                          {row.clvPct != null ? (
                            <span className={cn('font-semibold', row.clvPct > 0 ? 'text-emerald-500' : 'text-muted-foreground')}>
                              {row.clvPct > 0 ? '+' : ''}{row.clvPct.toFixed(1)}%
                            </span>
                          ) : row.dropPct != null ? (
                            <span className="text-amber-500">-{Math.abs(row.dropPct).toFixed(1)}%</span>
                          ) : '-'}
                        </td>
                        <td className="px-2.5 py-1.5 text-right">
                          {row.status === 'won' ? (
                            <Badge className="bg-emerald-500/15 text-emerald-500 hover:bg-emerald-500/15 text-[10px]">
                              Won{row.score ? ` ${row.score}` : ''}
                            </Badge>
                          ) : row.status === 'lost' || row.status === 'draw' ? (
                            <Badge className="bg-rose-500/15 text-rose-500 hover:bg-rose-500/15 text-[10px]">
                              Lost{row.score ? ` ${row.score}` : ''}
                            </Badge>
                          ) : (
                            <Badge variant="outline" className="text-[10px] text-muted-foreground">
                              {row.status}
                            </Badge>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  )
}
