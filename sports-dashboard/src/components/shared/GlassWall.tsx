// ============================================================================
// GlassWall – Server-masked locked rows with crisp numeric teasers + sticky CTA
// ============================================================================
'use client'

import Link from 'next/link'
import { ArrowRight, Lock, ShieldCheck, TrendingDown } from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { getSportConfig } from '@/lib/constants'
import { SportIcon } from '@/components/shared/SportIcon'
import { LocalTime } from '@/components/shared/LocalTime'
import { useOddsFormat } from '@/store/oddsFormatStore'

export interface GlassWallPreviewItem {
  id: string
  sport: string
  league?: string | null
  date?: string | null
  time?: string | null
  kickoffUtc?: string | null
  dropPct?: number | null
  edgePct?: number | null
  edgeBand?: string | null
  grade?: string | null
  market?: string | null
  line?: number | null
  openOdds?: number | null
  currentOdds?: number | null
  odds?: number | null
}

const MARKET_NAMES: Record<string, string> = {
  over_under: 'Over / Under',
  btts: 'BTTS',
  sets_ou: 'Sets O/U',
}

export function GlassWall({
  items,
  totalLockedCount,
  freeShownCount = 3,
}: {
  items: GlassWallPreviewItem[]
  totalLockedCount: number
  freeShownCount?: number
}) {
  const { fmtOdds } = useOddsFormat()
  if (totalLockedCount <= 0 && items.length === 0) return null

  const displayCount = Math.max(totalLockedCount, items.length)
  const previewRows = items.slice(0, 6)

  return (
    <div className="relative overflow-hidden rounded-xl border border-amber-500/35 bg-card/60">
      {/* Blurred masked rows underneath — teams/picks DO NOT EXIST in server payload */}
      <div className="space-y-2 p-3 sm:p-4" aria-hidden="true">
        {previewRows.map((item, idx) => {
          const cfg = getSportConfig(item.sport)
          const hasDrop = item.dropPct != null && Math.abs(item.dropPct) > 0
          return (
            <div
              key={item.id || `gw-${idx}`}
              className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border/70 bg-panel/80 px-3 py-2.5"
            >
              <div className="flex min-w-0 flex-1 items-center gap-2.5">
                <SportIcon sport={item.sport} colored className="h-4 w-4 shrink-0" />
                <div className="min-w-0 flex-1 space-y-1">
                  {/* Blurred synthetic team / pick placeholder bar */}
                  <div className="flex items-center gap-2 select-none">
                    <span className="inline-block h-3.5 w-20 sm:w-28 rounded bg-foreground/20 blur-[4px]" />
                    <span className="text-[11px] text-muted-foreground blur-[2px]">vs</span>
                    <span className="inline-block h-3.5 w-16 sm:w-24 rounded bg-foreground/20 blur-[4px]" />
                    <span className="ml-2 hidden sm:inline-block h-3.5 w-16 rounded bg-primary/30 blur-[4px]" />
                  </div>
                  <div className="flex flex-wrap items-center gap-2 text-[11px] text-muted-foreground">
                    <span className="font-medium text-foreground/80">
                      {item.league || cfg.name}
                    </span>
                    {item.market && (
                      <Badge variant="secondary" className="h-4 px-1.5 text-[10px]">
                        {MARKET_NAMES[item.market] ?? item.market}
                        {item.line != null ? ` ${item.line}` : ''}
                      </Badge>
                    )}
                    <LocalTime
                      date={item.date}
                      time={item.time}
                      iso={item.kickoffUtc}
                      showCountdown
                    />
                  </div>
                </div>
              </div>

              {/* Sharp real numeric teasers */}
              <div className="flex shrink-0 items-center gap-2 tabular-nums">
                {item.openOdds != null && item.currentOdds != null && (
                  <span className="font-mono text-xs text-muted-foreground">
                    {fmtOdds(item.openOdds)} → <b className="text-foreground">{fmtOdds(item.currentOdds)}</b>
                  </span>
                )}
                {item.odds != null && item.openOdds == null && (
                  <span className="font-mono text-xs font-bold text-foreground">
                    @ {fmtOdds(item.odds)}
                  </span>
                )}
                {hasDrop && (
                  <Badge
                    className={cn(
                      'gap-0.5 text-[11px] font-bold tabular-nums',
                      Math.abs(item.dropPct!) >= 20
                        ? 'bg-rose-500 text-white'
                        : 'bg-amber-500 text-black',
                    )}
                  >
                    <TrendingDown className="h-3 w-3" />
                    -{Math.abs(item.dropPct!).toFixed(1)}%
                  </Badge>
                )}
                {item.edgePct != null && (
                  <Badge variant="outline" className="border-emerald-500/40 bg-emerald-500/10 text-[11px] font-bold text-emerald-500">
                    +{item.edgePct.toFixed(1)}% Edge
                  </Badge>
                )}
                {!item.edgePct && item.edgeBand && (
                  <Badge variant="outline" className="border-emerald-500/40 bg-emerald-500/10 text-[11px] font-bold text-emerald-500">
                    Edge {item.edgeBand}
                  </Badge>
                )}
                {item.grade && (
                  <Badge variant="default" className="text-[10px]">
                    Grade {item.grade}
                  </Badge>
                )}
              </div>
            </div>
          )
        })}
      </div>

      {/* Gradient fade at bottom of blurred list */}
      <div
        className="pointer-events-none absolute inset-x-0 bottom-0 h-24 bg-gradient-to-t from-background via-background/70 to-transparent"
        aria-hidden="true"
      />

      {/* Sticky Glass Wall CTA Overlay */}
      <div className="relative z-10 border-t border-amber-500/30 bg-background/90 px-4 py-6 text-center backdrop-blur-md sm:px-8">
        <div className="mx-auto max-w-2xl space-y-3">
          <div className="inline-flex items-center gap-1.5 rounded-full border border-amber-500/40 bg-amber-500/10 px-3 py-1 text-xs font-semibold text-amber-500">
            <Lock className="h-3.5 w-3.5" />
            Pro Signals Gated Server-Side
          </div>

          <h3 className="text-xl font-bold tracking-tight sm:text-2xl">
            {displayCount.toLocaleString('en-US')} more live market anomalies detected today
          </h3>

          <p className="text-sm text-muted-foreground">
            You&apos;re viewing {freeShownCount} free daily signals. Unlock full access to Dropping Odds,
            Top Picks, Totals &amp; Weekend Slips, updated automatically before kick-off.
          </p>

          <div className="pt-1">
            <Button
              asChild
              size="lg"
              className="gap-2 bg-gradient-to-r from-emerald-600 to-teal-500 font-semibold text-white shadow-md hover:from-emerald-500 hover:to-teal-400"
            >
              <Link href="/pricing">
                Unlock All Signals <ArrowRight className="h-4 w-4" />
              </Link>
            </Button>
          </div>

          <p className="flex items-center justify-center gap-1.5 text-[11px] text-muted-foreground">
            <ShieldCheck className="h-3.5 w-3.5 text-emerald-500" />
            Instant access • Cancel anytime in 1 click • 7-day no-questions refund
          </p>
        </div>
      </div>
    </div>
  )
}
