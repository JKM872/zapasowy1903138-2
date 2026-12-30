// ============================================================================
// /grade-a – Exclusive Grade A Hub with Odds Movement & Cause Analysis
// ============================================================================
'use client'

import { useMemo, useState } from 'react'
import Link from 'next/link'
import { useRouter } from 'next/navigation'
import {
  ArrowRight,
  Bookmark,
  Crown,
  Loader2,
  Lock,
  Shield,
  TrendingDown,
  TrendingUp,
  Trophy,
  Users,
} from 'lucide-react'
import { toast } from 'sonner'
import { Card, CardContent } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { cn } from '@/lib/utils'
import { getSportConfig, PREDICTION_LABELS } from '@/lib/constants'
import { formatPct } from '@/lib/format'
import { normalizeOutcome } from '@/lib/probability'
import { matchHref } from '@/lib/api'
import { SportIcon } from '@/components/shared/SportIcon'
import { LocalTime } from '@/components/shared/LocalTime'
import { GlassWall } from '@/components/shared/GlassWall'
import { AddToPicksButton } from '@/components/shared/AddToPicksButton'
import { FormTimeline } from '@/components/charts/FormTimeline'
import { SideAvatar } from '@/components/match/SideAvatar'
import { GradeBadge } from '@/components/match/GradeBadge'
import { MovementCausePill } from '@/components/match/PickSignals'
import { useGradeAMatches } from '@/hooks/useMatches'
import { useSubscription } from '@/hooks/useSubscription'
import { useAuthStore } from '@/store/authStore'
import { useOddsFormat } from '@/store/oddsFormatStore'
import { useWatchlistStore, watchlistKey } from '@/store/watchlistStore'
import { useMatchViewStore } from '@/store/matchViewStore'
import type { Match } from '@/lib/types'

type MoveFilter = 'all' | 'moved' | 'drops' | 'rises' | 'cause'

function pickOddsValue(m: Match, pickCode: string | null): number | null {
  if (!m.odds) return null
  if (pickCode === '1') return m.odds.home ?? null
  if (pickCode === '2') return m.odds.away ?? null
  if (pickCode === 'X') return m.odds.draw ?? null
  return m.odds.home ?? m.odds.away ?? m.odds.draw ?? null
}

function GradeACard({
  match,
  onOpen,
}: {
  match: Match
  onOpen: (m: Match) => void
}) {
  const { fmtOdds } = useOddsFormat()
  const pickCode = normalizeOutcome(match.scoring?.pick ?? match.forebet?.prediction ?? null)
  const pickLabel =
    pickCode === '1'
      ? match.homeTeam
      : pickCode === '2'
        ? match.awayTeam
        : pickCode
          ? (PREDICTION_LABELS[pickCode] ?? pickCode)
          : '—'
  const pickPrice = pickOddsValue(match, pickCode)
  const mv = match.oddsMove
  const pMv = mv?.pick ?? null
  const sq = match.squadAnalysis
  const isCup = match.competitionCategory === 'cup'
  const homeRank = match.picklyEngine?.standings?.home?.rank ?? null
  const awayRank = match.picklyEngine?.standings?.away?.rank ?? null

  const wKey = watchlistKey(match.sport, match.date, match.homeTeam, match.awayTeam)
  const isSaved = useWatchlistStore((s) => s.items.some((i) => i.key === wKey))
  const toggleWatchlist = useWatchlistStore((s) => s.toggle)

  const probVal = match.scoring?.prob ?? match.confidence ?? match.forebet?.probability ?? null
  const evVal = typeof match.scoring?.ev === 'number' && Number.isFinite(match.scoring.ev) && match.scoring.ev > -99
    ? match.scoring.ev
    : null
  const edgeVal = typeof match.scoring?.edge === 'number' && Number.isFinite(match.scoring.edge) && match.scoring.edge > -99
    ? match.scoring.edge
    : null

  const hasCause = Boolean(mv?.cause && mv.cause.category !== 'market_unknown' && mv.cause.summary)

  const checkpoints: { label: string; value: number }[] = []
  if (pMv?.opening != null) checkpoints.push({ label: 'Open', value: pMv.opening })
  if (typeof mv?.morningOdds === 'number') checkpoints.push({ label: '08:00', value: mv.morningOdds })
  if (typeof mv?.afternoonOdds === 'number') checkpoints.push({ label: '15:00', value: mv.afternoonOdds })
  if (pMv?.current != null) checkpoints.push({ label: 'Now', value: pMv.current })

  const moveTone =
    mv?.stance === 'with'
      ? 'border-emerald-500/40 bg-emerald-500/[0.06]'
      : mv?.stance === 'against'
        ? 'border-rose-500/40 bg-rose-500/[0.06]'
        : 'border-border/70 bg-muted/25'

  return (
    <Card className="overflow-hidden border-border/80 transition-colors hover:border-amber-500/50">
      <CardContent className="space-y-3 p-3 sm:p-4">
        {/* Top meta bar */}
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
          <div className="flex min-w-0 flex-wrap items-center gap-1.5">
            <SportIcon sport={match.sport} colored className="h-4 w-4 shrink-0" />
            <span className="truncate font-semibold text-foreground/90">
              {match.league || getSportConfig(match.sport).name}
            </span>
            {match.competitionCategory && match.competitionCategory !== 'unknown' && (
              <Badge
                variant="outline"
                className={cn(
                  'h-5 gap-1 px-1.5 text-[10px]',
                  isCup ? 'border-amber-500/40 text-amber-500' : 'border-emerald-500/40 text-emerald-500',
                )}
              >
                {isCup ? <Trophy className="h-2.5 w-2.5" /> : <Shield className="h-2.5 w-2.5" />}
                {isCup ? 'Cup' : 'League'}
              </Badge>
            )}
            <GradeBadge grade={match.predictionGrade || 'A'} />
            <LocalTime date={match.date} time={match.time} className="font-mono text-[11px] text-muted-foreground" />
          </div>

          <div className="flex shrink-0 items-center gap-1.5">
            <button
              type="button"
              onClick={() => {
                const added = toggleWatchlist({
                  homeTeam: match.homeTeam,
                  awayTeam: match.awayTeam,
                  sport: match.sport,
                  league: match.league,
                  date: match.date,
                  time: match.time,
                  odds: match.odds,
                  pickLabel: pickCode,
                  pickOdds: pickPrice,
                  grade: match.predictionGrade || 'A',
                })
                toast(added ? `Saved ${match.homeTeam} vs ${match.awayTeam}` : 'Removed from Saved Matches')
              }}
              aria-label={isSaved ? 'Remove from watchlist' : 'Save to watchlist'}
              className={cn(
                'inline-flex h-7 w-7 items-center justify-center rounded border border-border/70 transition-colors hover:bg-muted',
                isSaved ? 'text-amber-500 border-amber-500/40 bg-amber-500/10' : 'text-muted-foreground',
              )}
            >
              <Bookmark className={cn('h-3.5 w-3.5', isSaved && 'fill-current')} />
            </button>
            {pickCode && typeof pickPrice === 'number' && pickPrice > 1 && (
              <AddToPicksButton
                homeTeam={match.homeTeam}
                awayTeam={match.awayTeam}
                matchDate={match.date}
                matchTime={match.time}
                sport={match.sport}
                league={match.league}
                selection={pickCode}
                odds={pickPrice}
                notes="Grade A Exclusive"
                compact
              />
            )}
          </div>
        </div>

        {/* Teams + Ranks + 5-match Form */}
        <div className="grid gap-1.5 sm:grid-cols-2 sm:gap-3">
          {(['home', 'away'] as const).map((side) => {
            const name = side === 'home' ? match.homeTeam : match.awayTeam
            const form = side === 'home' ? match.homeForm : match.awayForm
            const rank = side === 'home' ? homeRank : awayRank
            const isPicked = pickCode === (side === 'home' ? '1' : '2')
            return (
              <div
                key={side}
                className={cn(
                  'flex items-center justify-between gap-2 rounded-lg border px-2.5 py-2',
                  isPicked ? 'border-emerald-500/45 bg-emerald-500/[0.06]' : 'border-border/50 bg-muted/20',
                )}
              >
                <div className="flex min-w-0 items-center gap-2">
                  <SideAvatar match={match} side={side} size="sm" />
                  <span className={cn('truncate text-sm', isPicked ? 'font-bold text-foreground' : 'font-medium text-foreground/85')}>
                    {name}
                  </span>
                  {typeof rank === 'number' && Number.isFinite(rank) && (
                    <span className="shrink-0 rounded bg-muted px-1 py-0 font-mono text-[10px] font-semibold tabular-nums text-muted-foreground">
                      #{rank}
                    </span>
                  )}
                </div>
                {form && form.length > 0 && (
                  <FormTimeline form={form} teamName={name} maxItems={5} className="hidden shrink-0 sm:flex" />
                )}
              </div>
            )
          })}
        </div>

        {/* Pick & Pricing Strip */}
        <div className="grid grid-cols-2 gap-2 rounded-lg border border-border/60 bg-card/80 p-2.5 sm:grid-cols-5">
          <div className="col-span-2 sm:col-span-2">
            <p className="text-[10px] font-semibold uppercase tracking-wide text-muted-foreground">Model Pick</p>
            <p className="truncate text-sm font-bold text-emerald-600 dark:text-emerald-400" title={pickLabel}>
              {pickCode ? `${pickCode} · ${pickLabel}` : '—'}
            </p>
          </div>
          <div>
            <p className="text-[10px] font-semibold uppercase tracking-wide text-muted-foreground">Market / Fair</p>
            <p className="font-mono text-sm font-bold tabular-nums">
              {fmtOdds(pickPrice)}
              {typeof match.fairOdds === 'number' && (
                <span className="ml-1 text-xs font-medium text-muted-foreground">
                  / {fmtOdds(match.fairOdds)}
                </span>
              )}
            </p>
          </div>
          <div>
            <p className="text-[10px] font-semibold uppercase tracking-wide text-muted-foreground">Model Prob</p>
            <p className="font-mono text-sm font-bold tabular-nums">
              {probVal != null && probVal > 0 ? formatPct(probVal) : '—'}
            </p>
          </div>
          <div>
            <p className="text-[10px] font-semibold uppercase tracking-wide text-muted-foreground">EV / Edge</p>
            <p
              className={cn(
                'font-mono text-sm font-bold tabular-nums',
                (evVal ?? 0) > 0 ? 'text-emerald-600 dark:text-emerald-400' : 'text-muted-foreground',
              )}
            >
              {evVal != null ? `${evVal > 0 ? '+' : ''}${(evVal * 100).toFixed(1)}%` : '—'}
              {edgeVal != null && (
                <span className="ml-1 text-[11px] font-normal text-muted-foreground">
                  ({edgeVal > 0 ? '+' : ''}{edgeVal.toFixed(1)}%)
                </span>
              )}
            </p>
          </div>
        </div>

        {/* Expanded Odds Movement & Cause Intelligence Box */}
        <div className={cn('space-y-2 rounded-lg border p-2.5 sm:p-3', moveTone)}>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="text-[11px] font-bold uppercase tracking-wide text-foreground/90">
                Odds Movement
              </span>
              {pMv ? (
                <Badge
                  className={cn(
                    'gap-1 px-1.5 py-0 font-mono text-[10px] font-bold tabular-nums',
                    mv?.stance === 'with'
                      ? 'bg-emerald-600 text-white'
                      : mv?.stance === 'against'
                        ? 'bg-rose-600 text-white'
                        : 'bg-muted text-foreground',
                  )}
                >
                  {pMv.direction === 'down' ? (
                    <TrendingDown className="h-3 w-3" />
                  ) : pMv.direction === 'up' ? (
                    <TrendingUp className="h-3 w-3" />
                  ) : null}
                  {pMv.direction === 'down' ? '▼' : pMv.direction === 'up' ? '▲' : '='}{' '}
                  {Math.abs(pMv.changePct).toFixed(1)}%{' '}
                  {mv?.stance === 'with' ? '· Market WITH pick' : mv?.stance === 'against' ? '· Market AGAINST pick' : ''}
                </Badge>
              ) : (
                <Badge variant="secondary" className="text-[10px]">
                  Price stable (no ≥2% move yet)
                </Badge>
              )}
              {typeof match.bookmakerVigPct === 'number' && (
                <span className="font-mono text-[10px] text-muted-foreground">
                  Margin {match.bookmakerVigPct.toFixed(1)}%
                </span>
              )}
            </div>
            {match.odds && (
              <span className="font-mono text-[11px] tabular-nums text-muted-foreground">
                1: {fmtOdds(match.odds.home)}
                {match.odds.draw != null ? ` · X: ${fmtOdds(match.odds.draw)}` : ''}
                {' · '}2: {fmtOdds(match.odds.away)}
              </span>
            )}
          </div>

          {checkpoints.length >= 2 && (
            <div className="flex flex-wrap items-center gap-1.5 font-mono text-xs tabular-nums">
              {checkpoints.map((cp, idx) => (
                <span key={`${cp.label}-${idx}`} className="inline-flex items-center gap-1">
                  {idx > 0 && <span className="text-muted-foreground">→</span>}
                  <span className="rounded border border-border/70 bg-background/80 px-1.5 py-0.5 text-[11px]">
                    <span className="mr-1 text-[10px] text-muted-foreground">{cp.label}</span>
                    <b>{fmtOdds(cp.value)}</b>
                  </span>
                </span>
              ))}
              {typeof mv?.morningToAfternoonPct === 'number' && (
                <span className="text-[11px] text-muted-foreground">
                  (08→15: {mv.morningToAfternoonPct > 0 ? '+' : ''}{mv.morningToAfternoonPct.toFixed(1)}%)
                </span>
              )}
            </div>
          )}

          <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
            {hasCause && mv?.cause ? (
              <>
                <MovementCausePill cause={mv.cause} />
                <span className="text-foreground/90">{mv.cause.summary}</span>
              </>
            ) : (
              <span>No confirmed lineup, injury, or news catalyst detected yet for this price move.</span>
            )}
          </div>
        </div>

        {/* Squad Impact Strip */}
        {sq?.hasData && (
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border/60 bg-muted/20 px-2.5 py-2 text-xs">
            <div className="flex min-w-0 items-center gap-2">
              <Users className="h-3.5 w-3.5 shrink-0 text-sky-500" />
              <span className="truncate text-foreground/90">{sq.summaryEn}</span>
            </div>
            {sq.pickImpact === 'supports_pick' && (
              <Badge className="shrink-0 bg-emerald-600/15 text-emerald-600 border border-emerald-500/40 text-[10px]">
                Supports pick
              </Badge>
            )}
            {sq.pickImpact === 'weakens_pick' && (
              <Badge className="shrink-0 bg-rose-600/15 text-rose-500 border border-rose-500/40 text-[10px]">
                Weakens pick
              </Badge>
            )}
          </div>
        )}

        {/* Footer action */}
        <div className="flex items-center justify-end pt-0.5">
          <Button type="button" variant="outline" size="sm" onClick={() => onOpen(match)} className="h-8 gap-1.5 text-xs font-semibold">
            Full Analysis, Tables &amp; Lineups
            <ArrowRight className="h-3.5 w-3.5" />
          </Button>
        </div>
      </CardContent>
    </Card>
  )
}

export default function GradeAPage() {
  const router = useRouter()
  const [date, setDate] = useState<string | undefined>()
  const [sport, setSport] = useState('all')
  const [moveFilter, setMoveFilter] = useState<MoveFilter>('all')

  const user = useAuthStore((s) => s.user)
  const { isSubscriber: subActive, isOwner, isVip } = useSubscription()
  const setMatchView = useMatchViewStore((s) => s.setMatchView)
  const { data, isLoading, isError } = useGradeAMatches({ date, sport })

  const isPro = Boolean(data?.isSubscriber || subActive)
  const allMatches = useMemo(() => data?.matches ?? [], [data?.matches])
  const unlockedMatches = useMemo(() => allMatches.filter((m) => !m.locked), [allMatches])
  const lockedMatches = useMemo(() => allMatches.filter((m) => m.locked), [allMatches])

  const filteredUnlocked = useMemo(() => {
    switch (moveFilter) {
      case 'moved':
        return unlockedMatches.filter((m) => Math.abs(m.oddsMove?.pick?.changePct ?? 0) >= 2)
      case 'drops':
        return unlockedMatches.filter((m) => m.oddsMove?.stance === 'with')
      case 'rises':
        return unlockedMatches.filter((m) => m.oddsMove?.stance === 'against')
      case 'cause':
        return unlockedMatches.filter((m) => Boolean(m.oddsMove?.cause && m.oddsMove.cause.category !== 'market_unknown'))
      default:
        return unlockedMatches
    }
  }, [unlockedMatches, moveFilter])

  const sportEntries = Object.entries(data?.sportCounts ?? {}).sort((a, b) => b[1] - a[1])
  const summary = data?.summary

  const handleOpenMatch = (m: Match) => {
    setMatchView(m, null, { from: 'grade-a', fromSport: sport })
    router.push(matchHref(m, { from: 'grade-a' }))
  }

  return (
    <div className="mx-auto max-w-6xl space-y-5 px-3 py-6 sm:px-4">
      {/* Header */}
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="flex items-center gap-2 text-2xl font-bold tracking-tight sm:text-3xl">
              <Crown className="h-6 w-6 text-amber-500" />
              Grade A Exclusive
            </h1>
            {isPro ? (
              <Badge className="border border-amber-500/50 bg-amber-500/15 text-amber-600 dark:text-amber-300">
                {isOwner ? 'Owner VIP Active' : isVip ? 'PicklyPro VIP Active' : 'PicklyPro Pass Active'}
              </Badge>
            ) : (
              <Badge variant="outline" className="gap-1 border-amber-500/40 text-amber-500">
                <Lock className="h-3 w-3" /> Subscribers Only
              </Badge>
            )}
          </div>
          <p className="max-w-3xl text-sm text-muted-foreground">
            Every highest-conviction Grade A pick in one view, paired with Open → 08:00 → 15:00 → Live
            odds checkpoints, fair no-vig pricing, automated movement causes, and squad availability impact.
          </p>
        </div>
        {!isPro && (
          <Button asChild size="sm" className="gap-1.5 bg-amber-500 font-semibold text-black hover:bg-amber-400">
            <Link href="/pricing">
              <Crown className="h-4 w-4" />
              Unlock Grade A
            </Link>
          </Button>
        )}
      </div>

      {/* Filters */}
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
        <Select value={date ?? data?.date ?? ''} onValueChange={(v) => setDate(v)}>
          <SelectTrigger className="w-full shrink-0 sm:w-[170px]">
            <SelectValue placeholder="Select day" />
          </SelectTrigger>
          <SelectContent>
            {(data?.availableDates ?? []).map((d) => (
              <SelectItem key={d} value={d}>{d}</SelectItem>
            ))}
          </SelectContent>
        </Select>

        <div className="flex min-w-0 flex-1 flex-nowrap items-center gap-1.5 overflow-x-auto pb-1 scrollbar-none sm:pb-0">
          <button
            type="button"
            onClick={() => setSport('all')}
            className={cn(
              'inline-flex shrink-0 items-center whitespace-nowrap rounded-full border px-3 py-1.5 text-xs font-medium transition-colors',
              sport === 'all'
                ? 'border-primary bg-primary text-primary-foreground font-semibold'
                : 'border-border bg-card text-muted-foreground hover:bg-accent hover:text-foreground',
            )}
          >
            All ({Object.values(data?.sportCounts ?? {}).reduce((a, b) => a + b, 0)})
          </button>
          {sportEntries.map(([key, count]) => {
            const cfg = getSportConfig(key)
            const active = sport === key
            return (
              <button
                key={key}
                type="button"
                onClick={() => setSport(key)}
                className={cn(
                  'inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full border px-3 py-1.5 text-xs font-medium transition-colors',
                  active
                    ? 'border-primary bg-primary text-primary-foreground font-semibold'
                    : 'border-border bg-card text-muted-foreground hover:bg-accent hover:text-foreground',
                )}
              >
                <SportIcon sport={key} className={cn('h-3.5 w-3.5 shrink-0', !active && cfg.color)} />
                <span>{cfg.name}</span>
                <span className="shrink-0 text-[10px] tabular-nums opacity-70">{count}</span>
              </button>
            )
          })}
        </div>
      </div>

      {/* KPI Strip */}
      {summary && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
          <StatTile label="Grade A Total" value={summary.total} tone="amber" />
          <StatTile label="Drops ▼ (With Pick)" value={summary.dropsForPick} tone="green" />
          <StatTile label="Rises ▲ (Against)" value={summary.risesAgainstPick} tone="red" />
          <StatTile label="Confirmed Cause" value={summary.withCause} tone="blue" />
          <StatTile label="Squad Data" value={summary.withSquadData} />
        </div>
      )}

      {/* Movement filter pills (subscribers) */}
      {isPro && unlockedMatches.length > 0 && (
        <div className="flex flex-wrap items-center gap-2">
          {(
            [
              { id: 'all', label: `All Grade A (${unlockedMatches.length})` },
              { id: 'moved', label: `With Odds Move (${summary?.withOddsMove ?? 0})` },
              { id: 'drops', label: `Drops ▼ With Pick (${summary?.dropsForPick ?? 0})` },
              { id: 'rises', label: `Rises ▲ Against (${summary?.risesAgainstPick ?? 0})` },
              { id: 'cause', label: `With Cause (${summary?.withCause ?? 0})` },
            ] as { id: MoveFilter; label: string }[]
          ).map((pill) => (
            <button
              key={pill.id}
              type="button"
              onClick={() => setMoveFilter(pill.id)}
              className={cn(
                'rounded-md border px-3 py-1.5 text-xs font-semibold transition-colors',
                moveFilter === pill.id
                  ? 'border-amber-500 bg-amber-500 text-black'
                  : 'border-border text-muted-foreground hover:bg-accent hover:text-foreground',
              )}
            >
              {pill.label}
            </button>
          ))}
        </div>
      )}

      {isLoading && (
        <div className="flex items-center justify-center gap-2 py-16 text-sm text-muted-foreground">
          <Loader2 className="h-5 w-5 animate-spin" />
          Loading Grade A picks &amp; odds analysis...
        </div>
      )}

      {isError && (
        <div className="rounded-md border border-destructive/50 bg-destructive/10 p-4 text-sm text-destructive">
          Couldn’t load Grade A picks right now. Please refresh in a moment.
        </div>
      )}

      {!isLoading && !isError && allMatches.length === 0 && (
        <Card>
          <CardContent className="py-12 text-center text-sm text-muted-foreground">
            No Grade A picks recorded for the selected date and sport yet.
          </CardContent>
        </Card>
      )}

      {/* Unlocked subscriber cards */}
      {!isLoading && isPro && filteredUnlocked.length > 0 && (
        <div className="space-y-3">
          {filteredUnlocked.map((m) => (
            <GradeACard key={`${m.sport}-${m.id}`} match={m} onOpen={handleOpenMatch} />
          ))}
        </div>
      )}

      {!isLoading && isPro && unlockedMatches.length > 0 && filteredUnlocked.length === 0 && (
        <Card>
          <CardContent className="py-10 text-center text-sm text-muted-foreground">
            No Grade A picks match the selected odds movement filter.
          </CardContent>
        </Card>
      )}

      {/* Locked non-subscriber GlassWall */}
      {!isLoading && !isPro && lockedMatches.length > 0 && (
        <div className="space-y-3">
          {!user && (
            <div className="rounded-lg border border-amber-500/35 bg-amber-500/5 px-3 py-2 text-xs text-muted-foreground">
              Already have a PicklyPro subscription? Sign in from the top bar to unlock all Grade A picks and odds movement causes immediately.
            </div>
          )}
          <GlassWall
            items={lockedMatches.map((m) => ({
              id: String(m.id),
              sport: m.sport,
              league: m.league,
              date: m.date,
              time: m.time,
              grade: m.predictionGrade || 'A',
            }))}
            totalLockedCount={lockedMatches.length}
            freeShownCount={0}
          />
        </div>
      )}
    </div>
  )
}

function StatTile({
  label,
  value,
  tone,
}: {
  label: string
  value: number
  tone?: 'amber' | 'green' | 'red' | 'blue'
}) {
  return (
    <div className="rounded-xl border border-border bg-card p-3 text-center">
      <div
        className={cn(
          'font-mono text-2xl font-bold tabular-nums',
          tone === 'amber' && 'text-amber-500',
          tone === 'green' && 'text-emerald-500',
          tone === 'red' && 'text-rose-500',
          tone === 'blue' && 'text-sky-500',
        )}
      >
        {value}
      </div>
      <div className="mt-0.5 text-[11px] text-muted-foreground">{label}</div>
    </div>
  )
}
