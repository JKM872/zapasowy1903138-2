// ============================================================================
// Lines & Totals – Over/Under, BTTS & Sets O/U anchored to real Pinnacle /
// sharp bookmaker lines with interactive match-by-match line-coverage tables
// ============================================================================
'use client'

import { useMemo, useState } from 'react'
import Link from 'next/link'
import { useQuery } from '@tanstack/react-query'
import {
  Bookmark, BookmarkPlus, Check, CheckCircle2, ChevronDown, ChevronUp, Crown, Layers,
  Loader2, Lock, Minus, ShieldAlert, Sparkles, TriangleAlert, X,
} from 'lucide-react'
import { toast } from 'sonner'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { getSportConfig } from '@/lib/constants'
import { SportIcon } from '@/components/shared/SportIcon'
import { EntityAvatar } from '@/components/match/SideAvatar'
import { AuthDialog } from '@/components/auth/AuthDialog'
import { LocalTime } from '@/components/shared/LocalTime'
import { GlassWall } from '@/components/shared/GlassWall'
import { SeoMethodologySection } from '@/components/shared/SeoMethodologySection'
import { useOddsFormat } from '@/store/oddsFormatStore'
import { useAuthStore } from '@/store/authStore'
import { useSubscription } from '@/hooks/useSubscription'
import { useWatchlistStore, watchlistKey } from '@/store/watchlistStore'
import { useCreateBet } from '@/hooks/useMatches'
import {
  getLineupsSummary, getTotalsBtts, teamHref,
  type TotalsGameRow, type TotalsPick, type TotalsRecordRow,
} from '@/lib/api'

const MARKETS = [
  { id: 'all', label: 'All markets' },
  { id: 'over_under', label: 'Over / Under' },
  { id: 'btts', label: 'BTTS' },
  { id: 'sets_ou', label: 'Sets O/U' },
] as const

const SPORTS = ['all', 'football', 'basketball', 'hockey', 'handball', 'volleyball', 'tennis', 'baseball'] as const

function fmtPct(v: number | null | undefined, signed = false) {
  if (v === null || v === undefined) return '-'
  return `${signed && v > 0 ? '+' : ''}${v.toFixed(1)}%`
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
    livesport: 'Market',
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

/** Vertical column gauge showing hit/total coverage rate for one segment */
function HitBar({
  label, hits, total, pct, highlight,
}: { label: string; hits: number; total: number; pct: number | null; highlight?: boolean }) {
  const safePct = pct ?? 0
  const hasData = total > 0
  const barCls =
    safePct >= 65
      ? 'bg-emerald-500'
      : safePct >= 50
        ? 'bg-sky-500'
        : 'bg-amber-500'
  const textCls =
    !hasData
      ? 'text-muted-foreground'
      : safePct >= 65
        ? 'text-emerald-600 dark:text-emerald-400'
        : safePct >= 50
          ? 'text-sky-600 dark:text-sky-400'
          : 'text-amber-600 dark:text-amber-400'
  return (
    <div
      className={cn(
        'flex flex-col items-center justify-between gap-1.5 rounded-lg border px-2 py-2.5 text-center',
        highlight ? 'border-primary/40 bg-primary/5' : 'bg-muted/20',
      )}
    >
      <span className={cn('font-mono text-sm font-bold tabular-nums leading-none', textCls)}>
        {hasData ? `${safePct.toFixed(0)}%` : '-'}
      </span>

      {/* Vertical fill column */}
      <div className="relative flex h-16 w-5 items-end overflow-hidden rounded-full bg-muted/80 p-0.5">
        <div
          className="pointer-events-none absolute inset-x-0 top-1/2 border-t border-dashed border-muted-foreground/30"
          aria-hidden="true"
        />
        <div
          className={cn('w-full rounded-full transition-all', hasData ? barCls : 'bg-transparent')}
          style={{ height: hasData ? `${Math.max(8, Math.min(100, safePct))}%` : '0%' }}
        />
      </div>

      <span className="font-mono text-[11px] font-semibold tabular-nums text-foreground/90 leading-none">
        {hasData ? `${hits}/${total}` : 'No data'}
      </span>
      <span
        className="w-full truncate text-[10px] font-medium text-muted-foreground leading-tight"
        title={label}
      >
        {label}
      </span>
    </div>
  )
}

/** Fancy expandable match-by-match table showing exact cover/miss per game */
function LineCoverageTable({ p }: { p: TotalsPick }) {
  const homeRows = p.stats?.homeRecent ?? []
  const awayRows = p.stats?.awayRecent ?? []
  const h2hRows = p.stats?.h2hRecent ?? []
  const cov = p.stats?.coverage
  const [open, setOpen] = useState(false)
  const [tab, setTab] = useState<'home' | 'away' | 'h2h'>(
    h2hRows.length >= 3 ? 'h2h' : 'home',
  )

  const totalGames = homeRows.length + awayRows.length + h2hRows.length
  if (totalGames === 0) return null

  const activeRows: TotalsGameRow[] =
    tab === 'home' ? homeRows : tab === 'away' ? awayRows : h2hRows
  const isBtts = p.market === 'btts'
  const hitsInTab = activeRows.filter((r) => r.status === 'hit').length
  const decidedInTab = activeRows.filter((r) => r.status !== 'push').length
  const avgTotalInTab = activeRows.length
    ? activeRows.reduce((s, r) => s + r.total, 0) / activeRows.length
    : null

  return (
    <div className="border-t pt-2">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="flex w-full items-center justify-between rounded-md bg-muted/30 px-2.5 py-1.5 text-xs font-medium text-foreground transition-colors hover:bg-muted/60"
      >
        <span className="flex flex-wrap items-center gap-2">
          <span>Match-by-match line coverage table</span>
          {cov && cov.combinedN > 0 && (
            <Badge variant="secondary" className="h-5 px-1.5 font-mono text-[10px]">
              Covered {cov.combinedHits}/{cov.combinedN} ({cov.combinedPct?.toFixed(0)}%)
            </Badge>
          )}
          <span className="hidden text-[11px] font-normal text-muted-foreground sm:inline">
            · Home ({homeRows.length}), Away ({awayRows.length}), H2H ({h2hRows.length})
          </span>
        </span>
        {open ? <ChevronUp className="h-4 w-4 text-muted-foreground" /> : <ChevronDown className="h-4 w-4 text-muted-foreground" />}
      </button>

      {open && (
        <div className="mt-2 space-y-2 rounded-lg border bg-background/80 p-2.5">
          {/* Sub-tabs */}
          <div className="flex flex-wrap items-center gap-1">
            {([
              { id: 'home', label: `${p.home ?? 'Home'} (${homeRows.length})`, pct: cov?.homePct },
              { id: 'away', label: `${p.away ?? 'Away'} (${awayRows.length})`, pct: cov?.awayPct },
              { id: 'h2h', label: `H2H (${h2hRows.length})`, pct: cov?.h2hPct },
            ] as const).map((t) => (
              <button
                key={t.id}
                type="button"
                onClick={() => setTab(t.id)}
                className={cn(
                  'inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs font-medium transition-colors',
                  tab === t.id
                    ? 'bg-primary text-primary-foreground'
                    : 'bg-muted/50 text-muted-foreground hover:text-foreground',
                )}
              >
                <span>{t.label}</span>
                {t.pct != null && (
                  <span className={cn('font-mono text-[10px]', tab === t.id ? 'opacity-90' : 'text-foreground/80')}>
                    {t.pct.toFixed(0)}%
                  </span>
                )}
              </button>
            ))}
          </div>

          {activeRows.length === 0 ? (
            <p className="py-4 text-center text-xs text-muted-foreground">
              No games in the 400-day store for this segment.
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-xs tabular-nums">
                <thead>
                  <tr className="border-b text-[11px] text-muted-foreground">
                    <th className="py-1.5 pr-2 text-left font-medium">Date</th>
                    {tab !== 'h2h' && <th className="px-2 py-1.5 text-center font-medium">Loc</th>}
                    {tab !== 'h2h' && <th className="px-2 py-1.5 text-left font-medium">Opponent</th>}
                    <th className="px-2 py-1.5 text-center font-medium">Score</th>
                    <th className="px-2 py-1.5 text-right font-medium">{isBtts ? 'Both scored' : 'Total'}</th>
                    {!isBtts && p.line != null && (
                      <th className="px-2 py-1.5 text-right font-medium">vs {p.line}</th>
                    )}
                    <th className="py-1.5 pl-2 text-right font-medium">{p.pickLabel}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border/50">
                  {activeRows.map((r, i) => {
                    const diff = !isBtts && p.line != null ? r.total - p.line : null
                    return (
                      <tr
                        key={`${r.date}-${i}`}
                        className={cn(
                          'transition-colors',
                          r.status === 'hit' && 'bg-emerald-500/[0.04]',
                          r.status === 'miss' && 'bg-rose-500/[0.03]',
                        )}
                      >
                        <td className="py-1.5 pr-2 font-mono text-[11px] text-muted-foreground">{r.date}</td>
                        {tab !== 'h2h' && (
                          <td className="px-2 py-1.5 text-center">
                            <span className="rounded bg-muted px-1.5 py-0.5 text-[10px] font-semibold">
                              {r.venue ?? '-'}
                            </span>
                          </td>
                        )}
                        {tab !== 'h2h' && (
                          <td className="max-w-[160px] truncate px-2 py-1.5 font-medium">{r.opponent || '-'}</td>
                        )}
                        <td className="px-2 py-1.5 text-center font-mono font-semibold">{r.score}</td>
                        <td className="px-2 py-1.5 text-right font-mono font-semibold">
                          {isBtts ? (r.btts ? 'Yes' : 'No') : r.total}
                        </td>
                        {!isBtts && p.line != null && (
                          <td className={cn(
                            'px-2 py-1.5 text-right font-mono',
                            diff != null && diff > 0 && 'text-emerald-600 dark:text-emerald-400',
                            diff != null && diff < 0 && 'text-amber-600 dark:text-amber-400',
                          )}>
                            {diff != null ? `${diff > 0 ? '+' : ''}${diff.toFixed(1)}` : '-'}
                          </td>
                        )}
                        <td className="py-1.5 pl-2 text-right">
                          {r.status === 'hit' ? (
                            <span className="inline-flex items-center gap-0.5 rounded-full bg-emerald-500/15 px-2 py-0.5 text-[10px] font-bold text-emerald-600 dark:text-emerald-400">
                              <Check className="h-3 w-3" /> HIT
                            </span>
                          ) : r.status === 'miss' ? (
                            <span className="inline-flex items-center gap-0.5 rounded-full bg-rose-500/15 px-2 py-0.5 text-[10px] font-bold text-rose-600 dark:text-rose-400">
                              <X className="h-3 w-3" /> MISS
                            </span>
                          ) : (
                            <span className="inline-flex items-center gap-0.5 rounded-full bg-zinc-500/15 px-2 py-0.5 text-[10px] font-semibold text-zinc-500">
                              <Minus className="h-3 w-3" /> PUSH
                            </span>
                          )}
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
                <tfoot>
                  <tr className="border-t-2 bg-muted/30 font-semibold">
                    <td colSpan={tab !== 'h2h' ? 4 : 2} className="py-1.5 pr-2 text-left">
                      Summary ({activeRows.length} matches)
                    </td>
                    <td className="px-2 py-1.5 text-right font-mono">
                      {!isBtts && avgTotalInTab != null ? `avg ${avgTotalInTab.toFixed(1)}` : '-'}
                    </td>
                    {!isBtts && p.line != null && (
                      <td className="px-2 py-1.5 text-right font-mono">
                        {avgTotalInTab != null
                          ? `${avgTotalInTab - p.line > 0 ? '+' : ''}${(avgTotalInTab - p.line).toFixed(1)}`
                          : '-'}
                      </td>
                    )}
                    <td className="py-1.5 pl-2 text-right font-mono text-emerald-600 dark:text-emerald-400">
                      {decidedInTab > 0 ? `${hitsInTab}/${decidedInTab} (${Math.round((hitsInTab / decidedInTab) * 100)}%)` : '-'}
                    </td>
                  </tr>
                </tfoot>
              </table>
              {cov?.truncatedForFree && (
                <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 rounded-md border border-dashed border-primary/40 bg-primary/[0.04] px-3 py-2 text-xs">
                  <span className="flex items-center gap-1.5 text-muted-foreground">
                    <Lock className="h-3.5 w-3.5 text-primary shrink-0" />
                    <span>
                      Free preview shows <strong>3 recent rows</strong>
                      {cov.hiddenRowsCount ? ` (+${cov.hiddenRowsCount} more historical matches in Pro)` : ', with full 10-match & H2H coverage in Pro'}.
                    </span>
                  </span>
                  <Button asChild size="sm" variant="default" className="h-7 gap-1 px-2.5 text-[11px]">
                    <Link href="/pricing">
                      <Crown className="h-3 w-3" /> Unlock full table
                    </Link>
                  </Button>
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  )
}

function TotalsPickCard({ p, onNeedAuth }: { p: TotalsPick; onNeedAuth: () => void }) {
  const { fmtOdds } = useOddsFormat()
  const user = useAuthStore((s) => s.user)
  const createBet = useCreateBet()
  const [saved, setSaved] = useState(false)
  const watchKey = watchlistKey(p.sport, p.date, p.home || '', p.away || '')
  const isWatched = useWatchlistStore((s) => s.items.some((i) => i.key === watchKey))
  const toggleWatch = useWatchlistStore((s) => s.toggle)

  if (p.locked) return null

  const isBtts = p.market === 'btts'
  const isOverSide = p.side === 'OVER' || p.side === 'YES'
  const cov = p.stats?.coverage

  const handleToggleWatch = () => {
    if (!p.home || !p.away) return
    const added = toggleWatch({
      homeTeam: p.home,
      awayTeam: p.away,
      sport: p.sport,
      league: p.league,
      date: p.date,
      time: p.time,
      pickLabel: p.pickLabel,
      pickOdds: p.odds,
      grade: p.grade,
    })
    toast(added ? `Saved ${p.home} vs ${p.away} to Saved Matches` : `Removed from Saved Matches`)
  }

  const handleTrackPick = () => {
    if (!user) {
      onNeedAuth()
      return
    }
    if (!p.home || !p.away || !p.pickLabel) return
    createBet.mutate(
      {
        home_team: p.home,
        away_team: p.away,
        match_date: p.date,
        match_time: p.time || undefined,
        sport: p.sport,
        league: p.league || undefined,
        bet_selection: p.pickLabel,
        odds_at_bet: p.odds ?? 1.85,
        stake: 10,
      },
      {
        onSuccess: () => {
          setSaved(true)
          toast.success(`Saved "${p.pickLabel}" to My Picks`)
        },
        onError: (err) => {
          toast.error(err instanceof Error ? err.message : 'Couldn’t save pick')
        },
      },
    )
  }

  return (
    <div className="space-y-3 rounded-lg border bg-card p-3.5 text-sm shadow-2xs">
      {/* Row 1: Match teams with avatars + Grade + Result + Save button */}
      <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1.5">
        <SportIcon sport={p.sport} colored className="h-4 w-4 shrink-0" />
        <LocalTime date={p.date} time={p.time} iso={p.kickoff} className="text-xs text-muted-foreground" />
        <span className="inline-flex min-w-0 flex-1 flex-wrap items-center gap-1.5 font-semibold">
          {p.home && (
            <span className="inline-flex items-center gap-1.5">
              <EntityAvatar name={p.home} sport={p.sport} media={p.homeMedia} size="sm" />
              <Link href={teamHref(p.home, p.sport)} rel="nofollow" className="hover:text-primary hover:underline">
                {p.home}
              </Link>
            </span>
          )}
          <span className="text-xs font-normal text-muted-foreground">vs</span>
          {p.away && (
            <span className="inline-flex items-center gap-1.5">
              <EntityAvatar name={p.away} sport={p.sport} media={p.awayMedia} size="sm" />
              <Link href={teamHref(p.away, p.sport)} rel="nofollow" className="hover:text-primary hover:underline">
                {p.away}
              </Link>
            </span>
          )}
          {p.league && <span className="text-xs font-normal text-muted-foreground">· {p.league}</span>}
        </span>
        <GradePill grade={p.grade} />
        <ResultPill p={p} />
        {p.home && p.away && (
          <Button
            type="button"
            variant={isWatched ? 'secondary' : 'ghost'}
            size="sm"
            className={cn(
              'h-7 w-7 p-0',
              isWatched
                ? 'border border-amber-500/40 bg-amber-500/15 text-amber-500 hover:bg-amber-500/20'
                : 'text-muted-foreground hover:text-amber-500',
            )}
            onClick={handleToggleWatch}
            title={isWatched ? 'Remove from Saved Matches' : 'Bookmark match to Saved Matches'}
            aria-label={isWatched ? 'Remove from Saved Matches' : 'Bookmark match to Saved Matches'}
          >
            <Bookmark className={cn('h-3.5 w-3.5', isWatched && 'fill-current')} />
          </Button>
        )}
        {!p.result && (
          <Button
            type="button"
            variant={saved ? 'secondary' : 'outline'}
            size="sm"
            className="h-7 gap-1 px-2 text-xs"
            disabled={saved || createBet.isPending}
            onClick={handleTrackPick}
            title="Track this line as a bet in My Picks for auto-settlement"
          >
            {saved ? <Check className="h-3.5 w-3.5 text-emerald-500" /> : <BookmarkPlus className="h-3.5 w-3.5" />}
            {saved ? 'Tracked' : 'Track pick'}
          </Button>
        )}
      </div>

      {/* Row 2: Bookmaker Line + Odds + Model True Chance vs Implied */}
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
          @ {p.odds ? fmtOdds(p.odds) : '-'}
        </span>
        <span className="text-xs text-muted-foreground">
          {bookmakerLabel(p.bookmaker)}
          {isBtts && p.yesOdds && p.noOdds && ` (Y ${fmtOdds(p.yesOdds)} / N ${fmtOdds(p.noOdds)})`}
          {!isBtts && p.overOdds && p.underOdds && ` (O ${fmtOdds(p.overOdds)} / U ${fmtOdds(p.underOdds)})`}
        </span>
        <span className="w-full sm:w-auto sm:ml-auto flex flex-wrap items-center gap-x-3 gap-y-1 text-xs tabular-nums">
          <span>
            True chance <b>{fmtPct(p.modelPct)}</b> vs book {fmtPct(p.impliedPct)}
          </span>
          <span className="font-bold text-emerald-600 dark:text-emerald-400">
            Edge {fmtPct(p.edgePct, true)}
          </span>
          {p.evPct != null && (
            <span className="text-muted-foreground">EV {fmtPct(p.evPct, true)}</span>
          )}
        </span>
      </div>

      {/* Row 3: Vertical Hit-Rate Columns (Home, Away, H2H, Combined Empirical Coverage) */}
      {cov && (
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
          <HitBar label={p.home ?? 'Home'} hits={cov.homeHits} total={cov.homeN} pct={cov.homePct} />
          <HitBar label={p.away ?? 'Away'} hits={cov.awayHits} total={cov.awayN} pct={cov.awayPct} />
          <HitBar label="H2H" hits={cov.h2hHits} total={cov.h2hN} pct={cov.h2hPct} />
          <HitBar
            label="Combined"
            hits={cov.combinedHits}
            total={cov.combinedN}
            pct={cov.combinedPct}
            highlight
          />
        </div>
      )}

      {/* Row 4: Statistical prediction + signals */}
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground">
        <span className="tabular-nums">
          Projected total: <b className="text-foreground">{p.expectedTotal ?? '-'}</b>
          {p.forebet?.exactScore && <> · Statistical prediction est. <b className="text-foreground">{p.forebet.exactScore}</b></>}
        </span>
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

      {/* Row 5: Fancy Expandable Match-by-Match Line Coverage Table */}
      <LineCoverageTable p={p} />

      {/* Row 6: RotoWire / Multi-Source Lineups & Injuries Strip */}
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
  const [authOpen, setAuthOpen] = useState(false)
  const user = useAuthStore((s) => s.user)
  const initialized = useAuthStore((s) => s.initialized)
  const { isSubscriber: subActive } = useSubscription()

  const { data, isLoading, isError } = useQuery({
    queryKey: ['totals-btts', sport, market, user?.id ?? 'anon', subActive ? 'pro' : 'free'],
    queryFn: () => getTotalsBtts({ sport, market }),
    enabled: initialized,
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
            Lines & Totals
          </h1>
          <p className="mt-1 max-w-3xl text-sm text-muted-foreground">
            Over/Under, BTTS, and Sets O/U anchored strictly to main balanced Pinnacle and sharp bookmaker
            lines, with full match-by-match coverage tables for recent form, H2H, statistical predictions,
            and RotoWire lineups.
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

        <div className="flex max-w-full flex-nowrap items-center gap-1 overflow-x-auto rounded-lg border bg-card p-1 scrollbar-none">
          {SPORTS.map((sp) => (
            <button
              key={sp}
              type="button"
              onClick={() => setSport(sp)}
              className={cn(
                'inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-md px-2.5 py-1.5 text-xs font-medium transition-colors',
                sport === sp
                  ? 'bg-primary text-primary-foreground'
                  : 'text-muted-foreground hover:bg-accent hover:text-foreground',
              )}
            >
              {sp !== 'all' && <SportIcon sport={sp} className="h-3.5 w-3.5 shrink-0" />}
              <span>{sp === 'all' ? 'All sports' : getSportConfig(sp).name}</span>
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

      {/* Public settled record summary — separated by market so BTTS does not distort Over/Under */}
      {recAll && recAll.n > 0 && (
        <div className="space-y-3">
          <div className="grid gap-3 md:grid-cols-3">
            {([
              {
                title: 'Over / Under (Totals)',
                badge: 'Primary Totals',
                row: data?.record?.byMarket?.over_under,
                highlight: true,
              },
              {
                title: 'BTTS (Football)',
                badge: 'Separate Experimental',
                row: data?.record?.byMarket?.btts,
                highlight: false,
              },
              {
                title: 'Sets O/U (Tennis & Volley)',
                badge: 'Secondary Market',
                row: data?.record?.byMarket?.sets_ou,
                highlight: false,
              },
            ] as const).map((item) => {
              const r = item.row
              const roi = r?.roiPct ?? null
              return (
                <Card
                  key={item.title}
                  className={cn(
                    item.highlight && (roi ?? 0) > 0 && 'border-emerald-500/35 bg-emerald-500/[0.03]',
                  )}
                >
                  <CardContent className="p-4 space-y-2">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-bold text-foreground">{item.title}</span>
                      <Badge variant="outline" className="text-[10px]">
                        {item.badge}
                      </Badge>
                    </div>
                    {r && r.n > 0 ? (
                      <div className="flex flex-wrap items-baseline justify-between gap-2 tabular-nums">
                        <span
                          className={cn(
                            'text-xl font-bold',
                            roi != null && roi > 0 && 'text-emerald-600 dark:text-emerald-400',
                            roi != null && roi < 0 && 'text-rose-600 dark:text-rose-400',
                          )}
                        >
                          {fmtPct(roi, true)} ROI
                        </span>
                        <span className="text-xs font-mono text-muted-foreground">
                          {r.won}/{r.n} ({fmtPct(r.hitPct)})
                        </span>
                      </div>
                    ) : (
                      <p className="text-xs text-muted-foreground">No settled picks yet</p>
                    )}
                  </CardContent>
                </Card>
              )
            })}
          </div>
          <RecordMini
            title="Lines & Totals Record by Grade (Tracked Separately from Match Winner)"
            rows={[
              ['Grade A', data?.record?.byGrade?.A],
              ['Grade B', data?.record?.byGrade?.B],
              ['Grade C', data?.record?.byGrade?.C],
            ]}
          />
        </div>
      )}

      {/* Paywall banner */}
      {!data?.isSubscriber && lockedCount > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-primary/35 bg-primary/5 p-3 text-sm">
          <span className="flex items-center gap-2">
            <Crown className="h-4 w-4 text-primary" />
            <b>{lockedCount}</b> Grade A lines with the strongest edge and H2H/model confirmation are unlocked in Premium.
          </span>
          <Button asChild size="sm">
            <Link href="/pricing">Unlock Grade A</Link>
          </Button>
        </div>
      )}

      {isLoading && (
        <div className="flex items-center gap-2 text-sm text-muted-foreground">
          <Loader2 className="h-4 w-4 animate-spin" /> Loading bookmaker lines…
        </div>
      )}
      {isError && (
        <div className="flex items-center gap-2 rounded-md border border-rose-500/30 p-3 text-sm text-rose-600" role="alert">
          <TriangleAlert className="h-4 w-4" /> Couldn’t load Lines & Totals board.
        </div>
      )}

      {!isLoading && !isError && visibleDays.length === 0 && (
        <Card>
          <CardContent className="py-10 text-center text-sm text-muted-foreground">
            No value lines match the current filters yet. The dedicated workflow refreshes
            Pinnacle lines, BTTS odds, and Sets O/U three times daily.
          </CardContent>
        </Card>
      )}

      {visibleDays.map((day) => {
        const unlocked = day.picks.filter((p) => !p.locked)
        const locked = day.picks.filter((p) => p.locked)
        return (
          <Card key={day.date}>
            <CardHeader className="pb-2">
              <CardTitle className="flex flex-wrap items-baseline justify-between gap-2 text-base">
                <span>{day.date}</span>
                <span className="text-xs font-normal text-muted-foreground">
                  {day.picks.length} value lines
                  {day.stats && ` · scanned ${day.stats.matchesScanned} matches (${day.stats.withPinnacleLines + day.stats.withLivesportLines} priced lines)`}
                </span>
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
              {unlocked.map((p) => (
                <TotalsPickCard key={p.id} p={p} onNeedAuth={() => setAuthOpen(true)} />
              ))}
              {locked.length > 0 && !data?.isSubscriber && (
                <GlassWall
                  items={locked.map((p) => ({
                    id: p.id,
                    sport: p.sport,
                    league: p.league,
                    date: p.date,
                    time: p.time,
                    kickoffUtc: p.kickoff,
                    grade: p.grade,
                    market: p.market,
                    line: p.line,
                    edgePct: p.edgePct,
                    edgeBand: p.edgeBand,
                  }))}
                  totalLockedCount={locked.length}
                  freeShownCount={data?.freePreviewCount ?? Math.min(3, unlocked.length)}
                />
              )}
            </CardContent>
          </Card>
        )
      })}

      {totalPicksToday > 0 && (
        <p className="text-center text-xs text-muted-foreground">
          Only balanced main bookmaker lines above per-sport floors (e.g. football ≥ 2.0, hockey ≥ 4.5,
          basketball ≥ 120.5, tennis ≥ 2.5 sets, volleyball ≥ 3.5 sets) are published.
          Settled results are graded automatically against final scores (integer pushes count as void).
        </p>
      )}

      <SeoMethodologySection
        title="Over/Under, BTTS & Sets O/U Statistical Methodology"
        intro="Lines & Totals evaluates balanced main totals across Football, Basketball, Ice Hockey, Tennis, and Volleyball anchored to sharp Pinnacle and multi-bookmaker lines. Each selection combines empirical 10-match line coverage, head-to-head scoring history, and projected total distributions."
        highlights={[
          {
            heading: '10-Match & H2H Line Coverage Tables',
            body: 'Instead of relying on season averages alone, PicklyPro displays match-by-match hit rates at the exact published line for both teams and their recent head-to-head meetings, making it easy to verify whether a trend is consistent or driven by one outlier.',
          },
          {
            heading: 'Balanced Main Lines & Automated Settlement',
            body: 'Only main lines above strict per-sport floors are published. After full-time, every Over/Under, Both Teams to Score (BTTS), and Sets O/U pick settles automatically against verified final scores, with exact integer line pushes graded as void.',
          },
        ]}
        faqs={[
          {
            question: 'Which bookmaker lines anchor Lines & Totals?',
            answer: 'Primary lines are anchored to sharp Pinnacle prices and cross-checked with major bookmaker feeds to avoid soft-book outliers.',
          },
          {
            question: 'What happens on an exact integer total such as 2.0 or 5.0?',
            answer: 'When the final match total lands exactly on an integer line, the pick settles as void (push) and is excluded from win/loss ROI calculations.',
          },
          {
            question: 'Which sports appear on Lines & Totals?',
            answer: 'Football (goals O/U and BTTS), Basketball (game totals), Ice Hockey (goal totals), Tennis (sets O/U), and Volleyball (sets O/U).',
          },
        ]}
      />

      <AuthDialog open={authOpen} onOpenChange={setAuthOpen} />
    </div>
  )
}
