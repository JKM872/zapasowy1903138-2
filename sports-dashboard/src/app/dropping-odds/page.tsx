// ============================================================================
// Dropping odds – price moves the market made, with the analysis we already had
// ============================================================================
'use client'

import { useState } from 'react'
import Link from 'next/link'
import { useQuery } from '@tanstack/react-query'
import { Crown, Flame, Loader2, Radar, TrendingDown, TrendingUp } from 'lucide-react'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from '@/components/ui/select'
import { cn } from '@/lib/utils'
import { getSportConfig, PREDICTION_LABELS } from '@/lib/constants'
import { SportIcon } from '@/components/shared/SportIcon'
import { LocalTime } from '@/components/shared/LocalTime'
import { GlassWall } from '@/components/shared/GlassWall'
import { ProofBar } from '@/components/shared/ProofBar'
import { SeoMethodologySection } from '@/components/shared/SeoMethodologySection'
import { FormTimeline } from '@/components/charts/FormTimeline'
import { EntityAvatar } from '@/components/match/SideAvatar'
import { MovementCausePill } from '@/components/match/PickSignals'
import { useOddsFormat } from '@/store/oddsFormatStore'
import { getDroppingOdds, type DroppingOddsEvent, type DropVerdict, type MarketMoverEvent } from '@/lib/api'
import { AddToPicksButton } from '@/components/shared/AddToPicksButton'
import { useAuthStore } from '@/store/authStore'
import { useSubscription } from '@/hooks/useSubscription'

export default function DroppingOddsPage() {
  const [date, setDate] = useState<string | undefined>()
  const [sport, setSport] = useState('all')
  // Off by default: on a typical day only ~1 in 7 moves sits in a segment that
  // held up, and hiding the rest without being asked would look like missing data.
  const [onlyWorth, setOnlyWorth] = useState(false)
  const [onlySmart, setOnlySmart] = useState(false)
  const [onlyRises, setOnlyRises] = useState(false)
  const [compare, setCompare] = useState(false)
  const user = useAuthStore(s => s.user)
  const initialized = useAuthStore(s => s.initialized)
  const { isSubscriber: subActive } = useSubscription()

  const { data, isLoading, isError } = useQuery({
    queryKey: ['dropping-odds', date ?? 'latest', sport, user?.id ?? 'anon', subActive ? 'pro' : 'free'],
    queryFn: () => getDroppingOdds({ date, sport }),
    enabled: initialized,
    staleTime: 60_000,
    // Refreshes automatically so an open tab stays synced with our 3-hour pipeline.
    refetchInterval: 180_000,
  })

  const allEvents = data?.events ?? []
  const allRises = (data?.marketMovers ?? []).filter(m => m.direction === 'up')
  const unlockedRises = allRises.filter(m => !m.locked)
  const lockedRises = allRises.filter(m => m.locked)
  const riseCount = data?.movementSummary?.rises ?? allRises.length
  const withCauseCount = data?.movementSummary?.withCause ?? 0
  const worthCount = allEvents.filter(e => e.verdict?.verdict === 'warto').length
  const smartCount = allEvents.filter(e => e.smartMoney).length
  const ourCount = allEvents.filter(e => e.ourRelation && e.ourRelation !== 'no_pick').length
  const events = compare
    ? allEvents.filter(e => e.ourRelation && e.ourRelation !== 'no_pick')
    : onlySmart
      ? allEvents.filter(e => e.smartMoney)
      : onlyWorth
        ? allEvents.filter(e => e.verdict?.verdict === 'warto')
        : allEvents
  const summary = data?.summary
  const smartLockedCount = data?.lockedCount ?? data?.smartMoneyLockedCount ?? 0
  const unlockedEvents = events.filter(e => !e.locked && !e.smartMoneyLocked)
  const lockedEvents = events.filter(e => e.locked || e.smartMoneyLocked)
  const sportEntries = Object.entries(data?.sportCounts ?? {})
    .sort((a, b) => b[1] - a[1])

  return (
    <div className="mx-auto max-w-6xl space-y-5 px-3 py-6 sm:px-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="flex items-center gap-2 text-2xl font-bold tracking-tight sm:text-3xl">
              <TrendingDown className="h-6 w-6 text-primary" />
              Odds Movements
            </h1>
            <Badge variant="outline" className="gap-1.5 border-emerald-500/40 bg-emerald-500/10 text-[11px] text-emerald-500">
              <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-500" />
              08:00 &amp; 15:00 checkpoints · Drops &amp; Rises
            </Badge>
          </div>
          <p className="mt-1 max-w-3xl text-sm text-muted-foreground">
            Track both sharp odds drops and odds rises across 9 sports with Open → 08:00 → 15:00 → Live
            checkpoints and automated lineup, injury, fatigue, and pre-match news cause analysis.
          </p>
        </div>
        {smartLockedCount > 0 && !data?.isSubscriber && (
          <Button asChild size="sm" className="gap-1.5 shadow-sm">
            <Link href="/pricing">
              <Crown className="h-4 w-4" />
              Unlock {smartLockedCount} Smart Money alerts
            </Link>
          </Button>
        )}
      </div>

      {/* Transparent explanation of how checkpoints & cause checks work */}
      <div className="flex gap-2 rounded-md border border-sky-500/30 bg-sky-500/5 p-3 text-xs leading-relaxed text-muted-foreground">
        <Radar className="mt-0.5 h-4 w-4 shrink-0 text-sky-500" />
        <p>
          <strong className="text-foreground">Movement &amp; Cause Intelligence (08:00 &amp; 15:00 Warsaw).</strong>{' '}
          We compare Open → 08:00 → 15:00 → Live prices for both drops and rises, then cross-check
          confirmed lineups, injuries, fixture fatigue, cup rotation, and verified pre-match news.
          When no verified catalyst exists, the move is labelled honestly as a sharp or unconfirmed
          market move instead of guessing.
        </p>
      </div>

      {/* What the verdicts rest on, stated once above the list. */}
      {data?.model?.settled ? (
        <p className="text-xs leading-relaxed text-muted-foreground">
          For each event we show how similar moves (same sport and side) have performed
          historically, based on {data.model.settled.toLocaleString('en-GB')}{' '}
          settled drops
          {data.model.dateRange && <> from {data.model.dateRange.from} - {data.model.dateRange.to}</>}.
          A “profitable” rating requires a profit in both halves of the period, even with odds
          cut by 5%, because in practice you get a worse price than at the time of reading.
          Overall, backing the side whose odds dropped has lost money.
        </p>
      ) : null}

      {/* Filters */}
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
        <Select
          value={date ?? data?.date ?? ''}
          onValueChange={value => setDate(value)}
        >
          <SelectTrigger className="w-full shrink-0 sm:w-[170px]">
            <SelectValue placeholder="Select day" />
          </SelectTrigger>
          <SelectContent>
            {(data?.availableDates ?? []).map(d => (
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
            All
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

      {/* Headline numbers */}
      {(summary && summary.count > 0) || riseCount > 0 ? (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
          <Stat label="Drops" value={String(summary?.count ?? 0)} />
          <Stat label="Rises (Drifters)" value={String(riseCount)} hint="≥5% move up" />
          <Stat
            label="With Cause"
            value={String(withCauseCount)}
            hint="verified signal"
          />
          <Stat
            label="Median drop"
            value={summary?.medianDrop != null ? `${summary.medianDrop}%` : '-'}
          />
          <Stat
            label="Largest drop"
            value={summary?.maxDrop != null ? `${summary.maxDrop}%` : '-'}
          />
        </div>
      ) : null}

      {isLoading && (
        <div className="flex justify-center py-16">
          <Loader2 className="h-6 w-6 animate-spin text-muted-foreground" />
        </div>
      )}

      {isError && (
        <div className="rounded-md border border-destructive/50 bg-destructive/10 p-4 text-sm text-destructive">
          Couldn’t load dropping odds.
        </div>
      )}

      {/* Filter by verdict. The count is shown up front so the reader knows
          what the toggle will leave before pressing it. */}
      {(allEvents.length > 0 || allRises.length > 0) && (
        <div className="flex flex-wrap items-center gap-2">
          <button
            onClick={() => { setOnlyWorth(false); setOnlySmart(false); setOnlyRises(false); setCompare(false) }}
            aria-pressed={!onlyWorth && !onlySmart && !onlyRises && !compare}
            className={cn(
              'rounded-md border px-3 py-1.5 text-sm transition-colors',
              !onlyWorth && !onlySmart && !onlyRises && !compare
                ? 'border-primary bg-primary text-primary-foreground font-semibold'
                : 'border-border text-muted-foreground hover:bg-accent',
            )}
          >
            All drops
            <span className="ml-1.5 text-[10px] tabular-nums opacity-70">{allEvents.length}</span>
          </button>
          <button
            onClick={() => { setOnlyRises(true); setOnlyWorth(false); setOnlySmart(false); setCompare(false) }}
            aria-pressed={onlyRises && !compare}
            disabled={allRises.length === 0}
            className={cn(
              'inline-flex items-center gap-1 rounded-md border px-3 py-1.5 text-sm transition-colors disabled:cursor-not-allowed disabled:opacity-50',
              onlyRises && !compare
                ? 'border-rose-500 bg-rose-500 text-white font-semibold'
                : 'border-rose-500/40 text-rose-500 hover:bg-rose-500/10',
            )}
          >
            <TrendingUp className="h-3.5 w-3.5" />
            Odds Rises (Drifters)
            <span className="ml-1 text-[10px] tabular-nums opacity-80">{allRises.length}</span>
          </button>
          <button
            onClick={() => { setOnlySmart(true); setOnlyWorth(false); setOnlyRises(false); setCompare(false) }}
            aria-pressed={onlySmart && !compare}
            disabled={smartCount === 0}
            className={cn(
              'inline-flex items-center gap-1 rounded-md border px-3 py-1.5 text-sm transition-colors disabled:cursor-not-allowed disabled:opacity-50',
              onlySmart && !compare
                ? 'border-amber-500 bg-amber-500 text-black font-semibold'
                : 'border-amber-500/40 text-amber-500 hover:bg-amber-500/10',
            )}
          >
            <Flame className="h-3.5 w-3.5" />
            Smart Money ≥10%
            <span className="ml-1 text-[10px] tabular-nums opacity-80">{smartCount}</span>
          </button>
          <button
            onClick={() => { setOnlyWorth(true); setOnlySmart(false); setOnlyRises(false); setCompare(false) }}
            aria-pressed={onlyWorth && !compare}
            disabled={worthCount === 0}
            className={cn(
              'rounded-md border px-3 py-1.5 text-sm transition-colors disabled:cursor-not-allowed disabled:opacity-50',
              onlyWorth && !compare
                ? 'border-emerald-500 bg-emerald-500 text-white font-semibold'
                : 'border-emerald-500/40 text-emerald-500 hover:bg-emerald-500/10',
            )}
          >
            Historically profitable only
            <span className="ml-1.5 text-[10px] tabular-nums opacity-80">{worthCount}</span>
          </button>
          <button
            onClick={() => { setCompare(true); setOnlySmart(false); setOnlyWorth(false); setOnlyRises(false) }}
            aria-pressed={compare}
            className={cn(
              'rounded-md border px-3 py-1.5 text-sm transition-colors',
              compare
                ? 'border-sky-500 bg-sky-500 text-white font-semibold'
                : 'border-sky-500/40 text-sky-500 hover:bg-sky-500/10',
            )}
          >
            Compare with our picks
            <span className="ml-1.5 text-[10px] tabular-nums opacity-80">{ourCount}</span>
          </button>
          {compare && data?.comparison && (
            <span className="text-xs text-muted-foreground">
              Our pick with the move: <b className="text-emerald-500">{data.comparison.with}</b>
              {' · '}against: <b className="text-rose-500">{data.comparison.against}</b>
              {' · '}no pick: {data.comparison.no_pick}
            </span>
          )}
        </div>
      )}

      {!isLoading && !onlyRises && events.length === 0 && (
        <Card>
          <CardContent className="py-12 text-center text-sm text-muted-foreground">
            {compare
              ? 'We have no TOP, Fan Favourites or Grade A/B pick on any of these drops.'
              : onlyWorth
              ? 'No drop today falls into a historically profitable segment. That is a common, honest result. Not every day has an edge.'
              : 'No events for the selected day and sport.'}
          </CardContent>
        </Card>
      )}

      {onlyRises && (
        <div className="space-y-4">
          <ProofBar />
          <Card>
            <CardHeader>
              <CardTitle>Odds Rises (Drifters ≥5%)</CardTitle>
              <CardDescription>
                Matches where bookmaker odds drifted upward across Open → 08:00 → 15:00 → Live checkpoints.
                Top 3 live drifters open free; all past dates stay public.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-2">
              {unlockedRises.map((m, i) => (
                <RiseRow key={`${m.sport}-${m.match ?? i}-${m.side}`} mover={m} />
              ))}
              {unlockedRises.length === 0 && lockedRises.length === 0 && (
                <p className="py-8 text-center text-sm text-muted-foreground">
                  No qualifying odds rises recorded for this day and sport yet.
                </p>
              )}
              {lockedRises.length > 0 && !data?.isSubscriber && (
                <GlassWall
                  items={lockedRises.map((m, i) => ({
                    id: String(m.matchId || `rise-locked-${i}`),
                    sport: m.sport,
                    league: m.league,
                    date: data?.date ?? m.eventDate,
                    time: m.eventTime,
                    kickoffUtc: m.kickoffUtc,
                    dropPct: m.changePct,
                    openOdds: m.openOdds,
                    currentOdds: m.currentOdds,
                  }))}
                  totalLockedCount={lockedRises.length}
                  freeShownCount={unlockedRises.length}
                />
              )}
            </CardContent>
          </Card>
        </div>
      )}

      {!onlyRises && events.length > 0 && (
        <div className="space-y-4">
          <ProofBar />
          <Card>
            <CardHeader>
              <CardTitle>
                {compare ? 'Drops on matches we picked' : onlyWorth ? 'Drops in profitable segments' : 'All drops'}
              </CardTitle>
              <CardDescription>
                {onlyWorth
                  ? 'History, not a guarantee. Each event shows how many moves the rating is based on.'
                  : 'Largest move first. Top 3 daily moves open free. Full live scanner updates automatically before kick-off.'}
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-2">
              {unlockedEvents.map(e => (
                <DropRow key={`${e.matchId}-${e.outcome}`} event={e} />
              ))}
              {lockedEvents.length > 0 && !data?.isSubscriber && (
                <GlassWall
                  items={lockedEvents.map((e, i) => ({
                    id: String(e.matchId || `drop-locked-${i}`),
                    sport: e.sport,
                    league: e.league,
                    date: data?.date ?? e.eventDate,
                    time: e.eventTime,
                    kickoffUtc: e.kickoffUtc ?? e.kickoff_utc,
                    dropPct: e.dropPct,
                    openOdds: e.openOdds,
                    currentOdds: e.currentOdds,
                  }))}
                  totalLockedCount={smartLockedCount || lockedEvents.length}
                  freeShownCount={data?.freePreviewCount ?? Math.min(3, unlockedEvents.length)}
                />
              )}
            </CardContent>
          </Card>
        </div>
      )}

      <SeoMethodologySection
        title="How PicklyPro Dropping Odds & Smart Money Alerts Work"
        intro="Our Dropping Odds scanner monitors sharp percentage bookmaker price drops across 9 sports since market open and cross-references every move against historical segment ROI backtests and PicklyPro model picks."
        highlights={[
          {
            heading: 'Smart Money Alerts & Historical Segment Ratings',
            body: 'Not every falling odd is profitable to follow. PicklyPro groups drops by sport, drop magnitude, and price range, flagging segments that have remained profitable across both halves of historical backtests even after a conservative 5% odds haircut.',
          },
          {
            heading: 'Cross-Check Against PicklyPro Model Signals',
            body: 'Visitors can compare market line movement directly against PicklyPro Top Picks and Fan Favourites to see whether sharp money is moving with or against our statistical models before kick-off.',
          },
        ]}
        faqs={[
          {
            question: 'What qualifies as a Smart Money drop on PicklyPro?',
            answer: 'Events with a price drop of 10% or more from opening odds, or moves falling inside a historically profitable backtest segment, are tagged as Smart Money.',
          },
          {
            question: 'How many daily Dropping Odds are free to view?',
            answer: 'The top 3 daily live moves and the entire historical past-date archive are open free. PicklyPro Pass unlocks all live drops beyond the free preview.',
          },
          {
            question: 'How often does the Dropping Odds feed refresh?',
            answer: 'Automated scrapers poll market prices multiple times per day before kick-off and log detection timestamps alongside opening and current odds.',
          },
        ]}
      />
    </div>
  )
}

function Stat({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="rounded-md border border-border bg-panel p-3">
      <p className="text-[11px] uppercase tracking-wide text-muted-foreground">{label}</p>
      <p className="mt-0.5 text-2xl font-bold tabular-nums">{value}</p>
      {hint && <p className="text-[10px] text-muted-foreground">{hint}</p>}
    </div>
  )
}

const VERDICT_STYLE: Record<DropVerdict['verdict'], { label: string; cls: string }> = {
  warto: { label: 'Historically profitable', cls: 'border-emerald-500/40 bg-emerald-500/10 text-emerald-500' },
  nie_warto: { label: 'Historically unprofitable', cls: 'border-rose-500/40 bg-rose-500/10 text-rose-500' },
  za_malo_danych: { label: 'Not enough data', cls: 'border-border bg-muted text-muted-foreground' },
}

const POLISH_REASON_MAP: Record<string, string> = {
  'traci na historii': 'unprofitable historically',
  'traci po realistycznym kursie': 'unprofitable at realistic odds',
  'zarabia w obu okresach i po obnizeniu kursu o 5%': 'profitable in both halves even at -5% odds',
  'zarabia w obu okresach i po obniżeniu kursu o 5%': 'profitable in both halves even at -5% odds',
  'za malo danych': 'not enough settled data',
  'za mało danych': 'not enough settled data',
  'niestabilne miedzy polowami': 'inconsistent across halves',
  'niestabilne między połowami': 'inconsistent across halves',
}

function formatVerdictReason(v: DropVerdict): string | null {
  if (v.reasonEn) return v.reasonEn
  if (!v.reason) return null
  const key = v.reason.trim().toLowerCase()
  return POLISH_REASON_MAP[key] ?? null
}

/**
 * The verdict always travels with the number of settled moves behind it, so a
 * reader can see how much evidence a rating actually rests on.
 */
function VerdictLine({ verdict: v }: { verdict: DropVerdict }) {
  const style = VERDICT_STYLE[v.verdict] ?? VERDICT_STYLE.za_malo_danych
  const reasonText = formatVerdictReason(v)
  return (
    <div className="mt-2 flex flex-wrap items-center gap-2 text-[11px]">
      <span className={cn('rounded border px-1.5 py-0.5 font-semibold', style.cls)}>
        {style.label}
      </span>
      {v.n != null && v.n > 0 && (
        <span className="text-muted-foreground tabular-nums">
          {v.n} similar moves
          {v.hitRate != null && <> · hit rate {v.hitRate}%</>}
          {v.roiRealistic != null && (
            <> · ROI at realistic odds{' '}
              <span className={cn('font-semibold', v.roiRealistic >= 0 ? 'text-emerald-500' : 'text-rose-500')}>
                {v.roiRealistic > 0 ? '+' : ''}{v.roiRealistic}%
              </span>
            </>
          )}
        </span>
      )}
      {reasonText && <span className="text-muted-foreground/70">({reasonText})</span>}
    </div>
  )
}

function OurPickLine({ event: e }: { event: DroppingOddsEvent }) {
  if (!e.ourRelation || e.ourRelation === 'no_pick') return null
  if (e.ourRelation === 'locked') {
    return <p className="text-xs text-muted-foreground">We have a pick on this match (subscribers see whether it is with or against the move).</p>
  }
  const withMove = e.ourRelation === 'with'
  return (
    <p className={cn('text-xs', withMove ? 'text-emerald-500' : 'text-rose-500')}>
      Our pick: <b>{e.ourPick}</b>{e.ourSource ? ` (${e.ourSource})` : ''}, {withMove
        ? 'with the move: the market agrees'
        : 'against the move: the market backs the other side'}
    </p>
  )
}


function DropRow({ event: e }: { event: DroppingOddsEvent }) {
  const { fmtOdds } = useOddsFormat()
  const drop = e.dropPct ?? 0
  // 20% is where the archive thins out, so it is the line worth marking.
  const severe = drop >= 20
  const hasAnalysis = (e.homeForm?.length ?? 0) > 0 || e.h2hCount != null

  return (
    <div className={cn('rounded-md border bg-panel p-3 transition-colors', e.smartMoney ? 'border-amber-500/35' : 'border-border')}>
      <div className="flex flex-wrap items-center gap-2">
        <SportIcon sport={e.sport} colored className="h-4 w-4" />
        <LocalTime date={e.eventDate} time={e.eventTime} iso={e.kickoffUtc ?? e.kickoff_utc} className="text-[11px] text-muted-foreground" />
        {e.smartMoney && (
          <Badge variant="outline" className="gap-0.5 border-amber-500/40 bg-amber-500/10 px-1.5 py-0 text-[9px] font-semibold text-amber-500">
            <Flame className="h-2.5 w-2.5" /> Smart Money
          </Badge>
        )}
        <span className="inline-flex min-w-0 flex-1 flex-wrap items-center gap-1.5 text-sm font-medium">
          <span className="inline-flex items-center gap-1 truncate">
            <EntityAvatar name={e.homeTeam} sport={e.sport} media={e.homeMedia} url={e.homeLogo} size="xs" />
            <span className="truncate">{e.homeTeam}</span>
          </span>
          <span className="text-muted-foreground">vs</span>
          <span className="inline-flex items-center gap-1 truncate">
            <EntityAvatar name={e.awayTeam} sport={e.sport} media={e.awayMedia} url={e.awayLogo} size="xs" />
            <span className="truncate">{e.awayTeam}</span>
          </span>
        </span>

        <Badge
          variant="outline"
          className="shrink-0 border-primary/50 text-[10px] font-semibold text-primary"
        >
          {PREDICTION_LABELS[e.outcome] ?? e.outcome}
        </Badge>

        <span className="shrink-0 font-mono text-xs tabular-nums text-muted-foreground">
          {fmtOdds(e.openOdds)} → <span className="font-bold text-foreground">
            {fmtOdds(e.currentOdds)}
          </span>
        </span>

        <Badge
          className={cn(
            'shrink-0 gap-0.5 text-[10px] font-bold tabular-nums',
            severe ? 'bg-rose-500 text-white' : 'bg-amber-500/80 text-white',
          )}
        >
          <TrendingDown className="h-2.5 w-2.5" />
          -{Math.abs(drop).toFixed(1)}%
        </Badge>
        <AddToPicksButton
          homeTeam={e.homeTeam}
          awayTeam={e.awayTeam}
          matchDate={e.eventDate}
          matchTime={e.eventTime}
          sport={e.sport}
          league={e.league}
          selection={e.outcome || '1'}
          odds={e.currentOdds ?? e.openOdds ?? 1.85}
          notes="Dropping Odds"
          compact
        />
      </div>

      <div className="mt-1 flex flex-wrap items-center justify-between gap-2 text-[10px] text-muted-foreground">
        <span className="truncate">{e.league}</span>
        {(e.detectedAt || e.scrapedAt) && (
          <span className="font-mono tabular-nums">
            Detected at <LocalTime date={e.eventDate} iso={e.detectedAt || e.scrapedAt} /> @ {fmtOdds(e.openOdds)}
            {typeof e.morningOdds === 'number' && typeof e.afternoonOdds === 'number' && (
              <> · 08:00 {fmtOdds(e.morningOdds)} → 15:00 {fmtOdds(e.afternoonOdds)}</>
            )}
            {' '}→ Current / Close <b className="text-foreground">{fmtOdds(e.currentOdds)}</b>
          </span>
        )}
      </div>

      {e.cause && (
        <div className="mt-2 flex flex-wrap items-center gap-2 text-[11px] text-muted-foreground">
          <MovementCausePill cause={e.cause} />
          <span>{e.cause.summary}</span>
        </div>
      )}

      {e.verdict && <VerdictLine verdict={e.verdict} />}
      <OurPickLine event={e} />

      {/* Everything the pipeline already knew about this event. Absent on about
          half the archive, so it is shown only when present. */}
      {hasAnalysis && (
        <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1.5 border-t border-border/60 pt-2 text-[11px]">
          {e.homeForm.length > 0 && (
            <span className="flex items-center gap-1.5">
              <span className="text-muted-foreground">Form</span>
              <FormTimeline form={e.homeForm} teamName={e.homeTeam} maxItems={5} />
              <span className="text-muted-foreground/50">/</span>
              <FormTimeline form={e.awayForm} teamName={e.awayTeam} maxItems={5} />
            </span>
          )}

          {e.h2hCount != null && (
            <span className="text-muted-foreground">
              H2H{' '}
              <span className="font-semibold text-foreground tabular-nums">
                {e.h2hHomeWins ?? 0}-{e.h2hAwayWins ?? 0}
              </span>
              {e.h2hCount > 0 && <span className="opacity-70"> of {e.h2hCount}</span>}
              {typeof e.h2hWinRate === 'number' && Number.isFinite(e.h2hWinRate) && (
                <span className="opacity-70">
                  {' '}· favourite {(e.h2hWinRate * 100).toFixed(0)}%
                </span>
              )}
            </span>
          )}

          {e.lastH2hScore && (
            <span className="text-muted-foreground">
              Last: <span className="font-semibold text-foreground">{e.lastH2hScore}</span>
              {e.lastH2hDate && <span className="opacity-70"> ({e.lastH2hDate})</span>}
            </span>
          )}

          {typeof e.advancedScore === 'number' && Number.isFinite(e.advancedScore) && (
            <span className="text-muted-foreground">
              Model score{' '}
              <span className="font-semibold text-foreground tabular-nums">
                {e.advancedScore.toFixed(0)}/100
              </span>
            </span>
          )}

          {e.forebetPrediction && (
            <span className="text-muted-foreground">
              Statistical prediction <span className="font-semibold text-foreground">
                {e.forebetPrediction}
              </span>
              {typeof e.forebetProbability === 'number' && Number.isFinite(e.forebetProbability) && (
                <span className="opacity-70"> {e.forebetProbability.toFixed(0)}%</span>
              )}
            </span>
          )}

          {e.formAdvantage && (
            <Badge variant="secondary" className="px-1 py-0 text-[9px]">
              form edge
            </Badge>
          )}
        </div>
      )}

      {!hasAnalysis && (
        <p className="mt-1.5 text-[10px] text-muted-foreground">
          No analysis attached to this event.
        </p>
      )}
    </div>
  )
}

function RiseRow({ mover: m }: { mover: MarketMoverEvent }) {
  const { fmtOdds } = useOddsFormat()
  const sideLabel = m.side === 'home' ? '1' : m.side === 'away' ? '2' : m.side === 'draw' ? 'X' : (m.side ?? '')
  const pct = Math.abs(m.changePct ?? 0)
  return (
    <div className="rounded-md border border-rose-500/25 bg-panel p-3 transition-colors">
      <div className="flex flex-wrap items-center gap-2">
        <SportIcon sport={m.sport} colored className="h-4 w-4" />
        <LocalTime date={m.eventDate} time={m.eventTime} iso={m.kickoffUtc} className="text-[11px] text-muted-foreground" />
        {m.predictionGrade && (
          <Badge variant="outline" className="px-1.5 py-0 text-[9px] font-semibold">
            Grade {m.predictionGrade}
          </Badge>
        )}
        <span className="inline-flex min-w-0 flex-1 flex-wrap items-center gap-1.5 text-sm font-medium">
          <span className="inline-flex items-center gap-1 truncate">
            <EntityAvatar name={m.homeTeam || ''} sport={m.sport} media={m.homeMedia} size="xs" />
            <span className="truncate">{m.homeTeam}</span>
          </span>
          <span className="text-muted-foreground">vs</span>
          <span className="inline-flex items-center gap-1 truncate">
            <EntityAvatar name={m.awayTeam || ''} sport={m.sport} media={m.awayMedia} size="xs" />
            <span className="truncate">{m.awayTeam}</span>
          </span>
        </span>
        {sideLabel && (
          <Badge variant="outline" className="shrink-0 border-rose-500/50 text-[10px] font-semibold text-rose-500">
            {sideLabel}
          </Badge>
        )}
        <span className="shrink-0 font-mono text-xs tabular-nums text-muted-foreground">
          {fmtOdds(m.openOdds)} → <span className="font-bold text-foreground">{fmtOdds(m.currentOdds)}</span>
        </span>
        <Badge className="shrink-0 gap-0.5 bg-rose-500 text-[10px] font-bold text-white tabular-nums">
          <TrendingUp className="h-2.5 w-2.5" />
          +{pct.toFixed(1)}%
        </Badge>
      </div>

      <div className="mt-1 flex flex-wrap items-center justify-between gap-2 text-[10px] text-muted-foreground">
        <span className="truncate">{m.league}</span>
        <span className="font-mono tabular-nums">
          Open {fmtOdds(m.openOdds)}
          {typeof m.morningOdds === 'number' && <> → 08:00 {fmtOdds(m.morningOdds)}</>}
          {typeof m.afternoonOdds === 'number' && <> → 15:00 {fmtOdds(m.afternoonOdds)}</>}
          {' '}→ Live <b className="text-foreground">{fmtOdds(m.currentOdds)}</b>
          {typeof m.morningToAfternoonPct === 'number' && (
            <> ({m.morningToAfternoonPct > 0 ? '+' : ''}{m.morningToAfternoonPct.toFixed(1)}% 08–15)</>
          )}
        </span>
      </div>

      {m.cause && (
        <div className="mt-2 flex flex-wrap items-center gap-2 text-[11px] text-muted-foreground">
          <MovementCausePill cause={m.cause} />
          <span>{m.cause.summary}</span>
        </div>
      )}
    </div>
  )
}
