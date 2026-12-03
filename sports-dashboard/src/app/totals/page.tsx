// ============================================================================
// Over/Under, BTTS & Sets O/U – anchored to real Pinnacle / bookmaker lines
// with 400-day scored team history, H2H, Statistical prediction & RotoWire lineups
// ============================================================================
'use client'

import { useMemo, useState } from 'react'
import Link from 'next/link'
import { useQuery } from '@tanstack/react-query'
import {
  CheckCircle2, Crown, Layers, Loader2, Lock, ShieldAlert, Sparkles, TriangleAlert,
} from 'lucide-react'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { getSportConfig } from '@/lib/constants'
import { SportIcon } from '@/components/shared/SportIcon'
import { EntityAvatar } from '@/components/match/SideAvatar'
import { formatOdds } from '@/lib/format'
import {
  getLineupsSummary, getTotalsBtts, teamHref,
  type TotalsPick, type TotalsRecordRow,
} from '@/lib/api'

const MARKETS = [
  { id: 'all', label: 'All markets' },
  { id: 'over_under', label: 'Over / Under' },
  { id: 'btts', label: 'BTTS' },
  { id: 'sets_ou', label: 'Sets O/U' },
] as const

const SPORTS = ['all', 'football', 'basketball', 'hockey', 'handball', 'volleyball', 'tennis', 'baseball'] as const

const MARKET_LABEL: Record<string, string> = {
  over_under: 'Over / Under',
  btts: 'BTTS',
  sets_ou: 'Sets O/U',
}

function fmtPct(v: number | null | undefined, signed = false) {
  if (v === null || v === undefined) return '—'
  return `${signed && v > 0 ? '+' : ''}${v.toFixed(1)}%`
}

function kickoffLabel(p: TotalsPick): string {
  if (p.kickoff) {
    const d = new Date(p.kickoff)
    if (!isNaN(d.getTime())) {
      return d.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })
    }
  }
  return p.time || '—'
}

function bookmakerLabel(b?: string): string {
  if (!b) return 'Bookmaker'
  const map: Record<string, string> = {
    pinnacle: 'Pinnacle',
    bet365: 'bet365',
    unibet: 'Unibet',
    betfair: 'Betfair',
    nordicbet: 'NordicBet',
    '1xbet': '1xBet',
    livesport: 'LiveSport',
  }
  return map[b.toLowerCase()] ?? b
}

function GradePill({ grade }: { grade: 'A' | 'B' | 'C' }) {
  const cls =
    grade === 'A'
      ? 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border-emerald-500/40'
      : grade === 'B'
        ? 'bg-sky-500/15 text-sky-600 dark:text-sky-400 border-sky-500/40'
        : 'bg-muted text-muted-foreground border-border'
  return (
    <Badge variant="outline" className={cn('font-bold tabular-nums', cls)}>
      Grade {grade}
    </Badge>
  )
}

function ResultPill({ p }: { p: TotalsPick }) {
  const st = p.result?.status
  if (!st) return null
  const cls =
    st === 'won'
      ? 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-400'
      : st === 'lost'
        ? 'bg-rose-500/15 text-rose-600 dark:text-rose-400'
        : 'bg-zinc-500/15 text-zinc-500'
  return (
    <span className={cn('rounded px-2 py-0.5 text-xs font-semibold tabular-nums', cls)}>
      {st === 'won' ? 'Won' : st === 'lost' ? 'Lost' : 'Push (Void)'}
      {p.result?.score ? ` · ${p.result.score}` : ''}
    </span>
  )
}

function LockedCard({ p }: { p: TotalsPick }) {
  return (
    <div className="flex flex-wrap items-center gap-3 rounded-lg border border-dashed border-primary/35 bg-card/60 p-3 text-sm">
      <SportIcon sport={p.sport} colored className="h-4 w-4 shrink-0" />
      <span className="tabular-nums text-xs text-muted-foreground">{kickoffLabel(p)}</span>
      <Badge variant="secondary" className="text-[11px]">{MARKET_LABEL[p.market] ?? p.market}</Badge>
      {p.line != null && (
        <span className="font-mono text-xs text-muted-foreground">Line {p.line}</span>
      )}
      <span className="min-w-0 flex-1 truncate text-xs text-muted-foreground">
        {p.league || getSportConfig(p.sport).name} · {bookmakerLabel(p.bookmaker)}
      </span>
      <GradePill grade="A" />
      {p.edgeBand && (
        <Badge variant="outline" className="text-[11px] text-emerald-600 dark:text-emerald-400">
          Edge {p.edgeBand}
        </Badge>
      )}
      <Button asChild size="sm" variant="outline" className="h-7 gap-1 text-xs">
        <Link href="/pricing">
          <Lock className="h-3 w-3" /> Unlock Grade A
        </Link>
      </Button>
    </div>
  )
}

function LastTotalsPills({ totals, line }: { totals?: number[]; line?: number | null }) {
  if (!totals || totals.length === 0) return <span className="text-muted-foreground">—</span>
  return (
    <span className="inline-flex items-center gap-1">
      {totals.map((t, i) => {
        const over = line != null ? t > line : t >= 3
        const push = line != null && Math.abs(t - line) < 1e-6
        return (
          <span
            key={i}
            className={cn(
              'rounded px-1.5 py-0.5 font-mono text-[10px] font-semibold tabular-nums',
              push
                ? 'bg-zinc-500/15 text-zinc-500'
                : over
                  ? 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-400'
                  : 'bg-amber-500/15 text-amber-600 dark:text-amber-400',
            )}
          >
            {t}
          </span>
        )
      })}
    </span>
  )
}

function TotalsPickCard({ p }: { p: TotalsPick }) {
  if (p.locked) return <LockedCard p={p} />

  const isBtts = p.market === 'btts'
  const isOverSide = p.side === 'OVER' || p.side === 'YES'

  return (
    <div className="space-y-2.5 rounded-lg border bg-card p-3.5 text-sm shadow-2xs">
      {/* Row 1: Match teams with avatars + Grade + Result */}
      <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1.5">
        <SportIcon sport={p.sport} colored className="h-4 w-4 shrink-0" />
        <span className="tabular-nums text-xs text-muted-foreground">{kickoffLabel(p)}</span>
        <span className="inline-flex min-w-0 flex-1 flex-wrap items-center gap-1.5 font-semibold">
          {p.home && (
            <span className="inline-flex items-center gap-1">
              <EntityAvatar name={p.home} sport={p.sport} media={p.homeMedia} size="xs" />
              <Link href={teamHref(p.home, p.sport)} className="hover:text-primary hover:underline">
                {p.home}
              </Link>
            </span>
          )}
          <span className="text-xs font-normal text-muted-foreground">vs</span>
          {p.away && (
            <span className="inline-flex items-center gap-1">
              <EntityAvatar name={p.away} sport={p.sport} media={p.awayMedia} size="xs" />
              <Link href={teamHref(p.away, p.sport)} className="hover:text-primary hover:underline">
                {p.away}
              </Link>
            </span>
          )}
          {p.league && <span className="text-xs font-normal text-muted-foreground">· {p.league}</span>}
        </span>
        <GradePill grade={p.grade} />
        <ResultPill p={p} />
      </div>

      {/* Row 2: Pick + Bookmaker Odds + Model/Implied/Edge */}
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 rounded-md bg-muted/40 px-3 py-2">
        <Badge
          className={cn(
            'text-xs font-bold',
            isOverSide
              ? 'bg-emerald-600 text-white hover:bg-emerald-600'
              : 'bg-sky-600 text-white hover:bg-sky-600',
          )}
        >
          {p.pickLabel}
        </Badge>
        <span className="font-mono text-base font-bold tabular-nums">
          @ {p.odds ? formatOdds(p.odds) : '—'}
        </span>
        <span className="text-xs text-muted-foreground">
          {bookmakerLabel(p.bookmaker)}
          {isBtts && p.yesOdds && p.noOdds && ` (Y ${formatOdds(p.yesOdds)} / N ${formatOdds(p.noOdds)})`}
          {!isBtts && p.overOdds && p.underOdds && ` (O ${formatOdds(p.overOdds)} / U ${formatOdds(p.underOdds)})`}
        </span>
        <span className="ml-auto flex flex-wrap items-center gap-3 text-xs tabular-nums">
          <span>
            Model <b>{fmtPct(p.modelPct)}</b> vs implied {fmtPct(p.impliedPct)}
          </span>
          <span className="font-bold text-emerald-600 dark:text-emerald-400">
            Edge {fmtPct(p.edgePct, true)}
          </span>
          {p.evPct != null && (
            <span className="text-muted-foreground">EV {fmtPct(p.evPct, true)}</span>
          )}
        </span>
      </div>

      {/* Row 3: Deep Stats Grid (Home form, Away form, H2H, Statistical Prediction) */}
      <div className="grid gap-x-5 gap-y-2 text-xs sm:grid-cols-2 lg:grid-cols-4">
        {p.stats?.home && (
          <div className="space-y-0.5">
            <div className="text-muted-foreground">{p.home} (last {p.stats.home.n})</div>
            <div className="tabular-nums">
              {isBtts ? (
                <>BTTS <b>{fmtPct(p.stats.home.bttsPct)}</b> · avg {p.stats.home.avgScored}:{p.stats.home.avgConceded}</>
              ) : (
                <>Over <b>{fmtPct(p.stats.home.overPct)}</b> · avg total <b>{p.stats.home.avgTotal}</b></>
              )}
            </div>
            <LastTotalsPills totals={p.stats.home.last5Totals} line={p.line} />
          </div>
        )}

        {p.stats?.away && (
          <div className="space-y-0.5">
            <div className="text-muted-foreground">{p.away} (last {p.stats.away.n})</div>
            <div className="tabular-nums">
              {isBtts ? (
                <>BTTS <b>{fmtPct(p.stats.away.bttsPct)}</b> · avg {p.stats.away.avgScored}:{p.stats.away.avgConceded}</>
              ) : (
                <>Over <b>{fmtPct(p.stats.away.overPct)}</b> · avg total <b>{p.stats.away.avgTotal}</b></>
              )}
            </div>
            <LastTotalsPills totals={p.stats.away.last5Totals} line={p.line} />
          </div>
        )}

        <div className="space-y-0.5">
          <div className="text-muted-foreground">H2H history</div>
          {p.stats?.h2h && p.stats.h2h.n > 0 ? (
            <>
              <div className="tabular-nums">
                {p.stats.h2h.n} games ·{' '}
                {isBtts
                  ? <>BTTS <b>{fmtPct(p.stats.h2h.bttsPct)}</b></>
                  : <>Over <b>{fmtPct(p.stats.h2h.overPct)}</b> (avg {p.stats.h2h.avgTotal})</>}
              </div>
              <div className="font-mono text-[11px] text-muted-foreground">
                {p.stats.h2h.scores.join(', ')}
              </div>
            </>
          ) : (
            <div className="text-muted-foreground">No recent H2H in 400d store</div>
          )}
        </div>

        <div className="space-y-0.5">
          <div className="text-muted-foreground">Statistical prediction & model</div>
          <div className="tabular-nums">
            Expected total: <b>{p.expectedTotal ?? '—'}</b>
            {p.forebet?.exactScore && <> · Est. <b>{p.forebet.exactScore}</b></>}
          </div>
          <div className="flex flex-wrap gap-1.5 pt-0.5">
            {p.forebetAgrees === true && (
              <span className="inline-flex items-center gap-1 rounded bg-emerald-500/15 px-1.5 py-0.5 text-[10px] font-medium text-emerald-600 dark:text-emerald-400">
                <CheckCircle2 className="h-3 w-3" /> Statistical prediction agrees
              </span>
            )}
            {p.h2hAgrees === true && (
              <span className="inline-flex items-center gap-1 rounded bg-sky-500/15 px-1.5 py-0.5 text-[10px] font-medium text-sky-600 dark:text-sky-400">
                <CheckCircle2 className="h-3 w-3" /> H2H confirms
              </span>
            )}
          </div>
        </div>
      </div>

      {/* Row 4: RotoWire / Multi-Source Lineups & Injuries Strip */}
      {p.lineups && (p.lineups.homeOutCount > 0 || p.lineups.awayOutCount > 0 || p.lineups.homeConfirmed > 0 || p.lineups.awayConfirmed > 0) && (
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 border-t pt-2 text-[11px] text-muted-foreground">
          <span className="inline-flex items-center gap-1 font-medium text-foreground">
            <ShieldAlert className="h-3.5 w-3.5 text-amber-500" />
            Lineups & injuries ({p.lineups.sources.join(', ')})
          </span>
          {p.lineups.homeOutCount > 0 && (
            <span>
              <b>{p.home}</b> out ({p.lineups.homeOutCount}): {p.lineups.homeOut.join(', ')}
            </span>
          )}
          {p.lineups.awayOutCount > 0 && (
            <span>
              <b>{p.away}</b> out ({p.lineups.awayOutCount}): {p.lineups.awayOut.join(', ')}
            </span>
          )}
          {(p.lineups.homeConfirmed > 0 || p.lineups.awayConfirmed > 0) && (
            <span className="text-emerald-600 dark:text-emerald-400">
              Lineups checked ({p.lineups.homeConfirmed}/{p.lineups.awayConfirmed})
            </span>
          )}
        </div>
      )}
    </div>
  )
}

function RecordMini({ title, rows }: { title: string; rows: [string, TotalsRecordRow | undefined][] }) {
  const nonEmpty = rows.filter(([, r]) => r && r.n > 0)
  if (nonEmpty.length === 0) return null
  return (
    <Card>
      <CardHeader className="pb-2">
        <CardTitle className="text-sm">{title}</CardTitle>
      </CardHeader>
      <CardContent>
        <table className="w-full text-xs tabular-nums">
          <thead className="text-muted-foreground">
            <tr>
              <th className="text-left font-normal">Segment</th>
              <th className="text-right font-normal">Settled</th>
              <th className="text-right font-normal">Hit %</th>
              <th className="text-right font-normal">ROI</th>
            </tr>
          </thead>
          <tbody>
            {nonEmpty.map(([label, r]) => (
              <tr key={label} className="border-t">
                <td className="py-1 font-medium">{label}</td>
                <td className="py-1 text-right">{r!.won}/{r!.n}</td>
                <td className="py-1 text-right">{fmtPct(r!.hitPct)}</td>
                <td className={cn(
                  'py-1 text-right font-semibold',
                  (r!.roiPct ?? 0) > 0 && 'text-emerald-600 dark:text-emerald-400',
                  (r!.roiPct ?? 0) < 0 && 'text-rose-600 dark:text-rose-400',
                )}>
                  {fmtPct(r!.roiPct, true)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </CardContent>
    </Card>
  )
}

export default function TotalsPage() {
  const [market, setMarket] = useState<string>('all')
  const [sport, setSport] = useState<string>('all')
  const [onlyAB, setOnlyAB] = useState<boolean>(false)

  const { data, isLoading, isError } = useQuery({
    queryKey: ['totals-btts', sport, market],
    queryFn: () => getTotalsBtts({ sport, market }),
    staleTime: 60_000,
    refetchInterval: 300_000,
  })

  const { data: lineups } = useQuery({
    queryKey: ['lineups-summary'],
    queryFn: getLineupsSummary,
    staleTime: 300_000,
  })

  const visibleDays = useMemo(() => {
    if (!data?.days) return []
    return data.days
      .map((d) => ({
        ...d,
        picks: onlyAB ? d.picks.filter((p) => p.grade === 'A' || p.grade === 'B') : d.picks,
      }))
      .filter((d) => d.picks.length > 0)
  }, [data, onlyAB])

  const totalPicksToday = visibleDays[0]?.picks.length ?? 0
  const lockedCount = visibleDays[0]?.locked ?? 0
  const recAll = data?.record?.all

  return (
    <div className="mx-auto max-w-6xl space-y-5 px-3 py-6 sm:px-4">
      {/* Header */}
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-bold tracking-tight sm:text-3xl">
            <Layers className="h-6 w-6 text-primary" />
            Over/Under, BTTS & Sets O/U
          </h1>
          <p className="mt-1 max-w-3xl text-sm text-muted-foreground">
            Every total, BTTS, and set-count pick is priced strictly against live Pinnacle (or sharpest available)
            bookmaker lines, modeled from 400 days of scored team history, H2H meetings, statistical predictions,
            and multi-source lineups.
          </p>
        </div>

        {lineups && lineups.sourcesCount > 0 && (
          <Badge variant="outline" className="gap-1.5 py-1.5 text-xs">
            <Sparkles className="h-3.5 w-3.5 text-emerald-500" />
            Lineups & injuries live: {lineups.teamsCount} teams · {lineups.sourcesCount} sources
          </Badge>
        )}
      </div>

      {/* Filters */}
      <div className="flex flex-wrap items-center gap-2">
        <div className="flex flex-wrap gap-1 rounded-lg border bg-card p-1">
          {MARKETS.map((m) => (
            <button
              key={m.id}
              onClick={() => setMarket(m.id)}
              className={cn(
                'rounded-md px-2.5 py-1 text-xs font-medium transition-colors',
                market === m.id
                  ? 'bg-primary text-primary-foreground'
                  : 'text-muted-foreground hover:bg-accent hover:text-foreground',
              )}
            >
              {m.label}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap gap-1 rounded-lg border bg-card p-1">
          {SPORTS.map((sp) => (
            <button
              key={sp}
              onClick={() => setSport(sp)}
              className={cn(
                'inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs font-medium transition-colors',
                sport === sp
                  ? 'bg-primary text-primary-foreground'
                  : 'text-muted-foreground hover:bg-accent hover:text-foreground',
              )}
            >
              {sp !== 'all' && <SportIcon sport={sp} className="h-3.5 w-3.5" />}
              {sp === 'all' ? 'All sports' : getSportConfig(sp).name}
            </button>
          ))}
        </div>

        <button
          onClick={() => setOnlyAB((v) => !v)}
          className={cn(
            'rounded-md border px-2.5 py-1.5 text-xs font-medium transition-colors',
            onlyAB
              ? 'border-primary bg-primary/10 text-primary'
              : 'bg-card text-muted-foreground hover:text-foreground',
          )}
        >
          Grade A & B only
        </button>
      </div>

      {/* Public settled record summary */}
      {recAll && recAll.n > 0 && (
        <div className="grid gap-3 md:grid-cols-2">
          <RecordMini
            title="Public Settled Record — by Market"
            rows={[
              ['All Markets', recAll],
              ['Over / Under', data?.record?.byMarket?.over_under],
              ['BTTS', data?.record?.byMarket?.btts],
              ['Sets O/U', data?.record?.byMarket?.sets_ou],
            ]}
          />
          <RecordMini
            title="Public Settled Record — by Grade"
            rows={[
              ['Grade A', data?.record?.byGrade?.A],
              ['Grade B', data?.record?.byGrade?.B],
              ['Grade C', data?.record?.byGrade?.C],
            ]}
          />
        </div>
      )}

      {/* Paywall banner if any Grade A picks are locked */}
      {!data?.isSubscriber && lockedCount > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-primary/35 bg-primary/5 p-3 text-sm">
          <span className="flex items-center gap-2">
            <Crown className="h-4 w-4 text-primary" />
            <b>{lockedCount}</b> Grade A Over/Under & BTTS picks with the highest edge are ready for subscribers.
          </span>
          <Button asChild size="sm">
            <Link href="/pricing">Unlock Grade A</Link>
          </Button>
        </div>
      )}

      {isLoading && (
        <div className="flex items-center gap-2 text-sm text-muted-foreground">
          <Loader2 className="h-4 w-4 animate-spin" /> Loading Over/Under & BTTS lines…
        </div>
      )}
      {isError && (
        <div className="flex items-center gap-2 rounded-md border border-rose-500/30 p-3 text-sm text-rose-600" role="alert">
          <TriangleAlert className="h-4 w-4" /> Couldn’t load Over/Under & BTTS board.
        </div>
      )}

      {!isLoading && !isError && visibleDays.length === 0 && (
        <Card>
          <CardContent className="py-10 text-center text-sm text-muted-foreground">
            No Over/Under or BTTS picks match the current filters yet. The dedicated workflow refreshes
            Pinnacle lines, BTTS odds, and Sets O/U three times daily.
          </CardContent>
        </Card>
      )}

      {visibleDays.map((day) => (
        <Card key={day.date}>
          <CardHeader className="pb-2">
            <CardTitle className="flex flex-wrap items-baseline justify-between gap-2 text-base">
              <span>{day.date}</span>
              <span className="text-xs font-normal text-muted-foreground">
                {day.picks.length} value lines
                {day.stats && ` · scanned ${day.stats.matchesScanned} matches (${day.stats.withPinnacleLines} Pinnacle + ${day.stats.withLivesportLines} LiveSport)`}
              </span>
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-2.5">
            {day.picks.map((p) => (
              <TotalsPickCard key={p.id} p={p} />
            ))}
          </CardContent>
        </Card>
      ))}

      {totalPicksToday > 0 && (
        <p className="text-center text-xs text-muted-foreground">
          Bookmaker lines are snapshotted from Pinnacle and LiveSport sharp books at analysis time.
          Settled results are graded automatically against final scores (integer pushes count as void).
        </p>
      )}
    </div>
  )
}
