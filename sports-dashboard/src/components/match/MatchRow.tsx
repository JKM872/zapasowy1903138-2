// ============================================================================
// MatchRow – bookmaker-style event row with odds in aligned market columns
// ============================================================================
'use client'

import { useState } from 'react'
import Link from 'next/link'
import { Bell, BellRing, Bookmark, ChevronDown, ChevronRight, Gem, Lock, Shield, Trophy, UserX } from 'lucide-react'
import { toast } from 'sonner'
import { Badge } from '@/components/ui/badge'
import { cn } from '@/lib/utils'
import { PREDICTION_LABELS } from '@/lib/constants'
import { formatPct } from '@/lib/format'
import { LocalTime } from '@/components/shared/LocalTime'
import { useOddsFormat } from '@/store/oddsFormatStore'
import { normalizeOutcome } from '@/lib/probability'
import { LiveScoreBadge } from './LiveScoreBadge'
import { SideAvatar } from './SideAvatar'
import { GradeBadge } from './GradeBadge'
import { marketLayout } from './marketGrid'
import { RadialProgress } from '@/components/charts/RadialProgress'
import { FormTimeline } from '@/components/charts/FormTimeline'
import type { Match, LiveScore } from '@/lib/types'
import { MovementCausePill, OddsMoveBadge, TeamNewsBadge } from './PickSignals'
import { MatchStandingsPanel } from './MatchStandingsPanel'
import { useWatchlistStore, watchlistKey } from '@/store/watchlistStore'
import { useLiveWatchStore } from '@/store/liveWatchStore'
import { useLang } from '@/store/languageStore'

const INDIVIDUAL_STANDINGS_SPORTS = new Set([
  'tennis', 'table_tennis', 'badminton', 'darts', 'snooker', 'mma', 'boxing',
])

/** Normalize trailing Polish ' K' (Kobiety) team suffix cleanly by active language. */
function formatTeamDisplayName(name: string, isPl: boolean): string {
  if (!name) return ''
  if (!isPl) {
    return name.replace(/\s+K$/, ' (W)')
  }
  return name
}

interface Props {
  match: Match
  liveScore?: LiveScore | null
  onSelect?: (match: Match) => void
  /** Called when an odds button is used, to add the outcome to the basket. */
  onPick?: (match: Match, outcome: string, odds: number) => void
  /** Outcomes already in the basket for this event, to show them as selected. */
  selectedOutcomes?: readonly string[]
}

/** Odds for one outcome of a match, or null when the market is missing. */
function outcomeOdds(match: Match, outcome: string): number | null {
  if (!match.odds) return null
  if (outcome === '1') return match.odds.home ?? null
  if (outcome === 'X') return match.odds.draw ?? null
  if (outcome === '2') return match.odds.away ?? null
  return null
}

export function MatchRow({
  match,
  liveScore,
  onSelect,
  onPick,
  selectedOutcomes = [],
}: Props) {
  const { isPl, t } = useLang()
  const [tableOpen, setTableOpen] = useState(false)
  const showTableToggle = !match.locked && !INDIVIDUAL_STANDINGS_SPORTS.has(match.sport)
  const rawHomeRank = match.picklyEngine?.standings?.home?.rank
  const rawAwayRank = match.picklyEngine?.standings?.away?.rank
  const homeRank = typeof rawHomeRank === 'number' && Number.isFinite(rawHomeRank) ? rawHomeRank : null
  const awayRank = typeof rawAwayRank === 'number' && Number.isFinite(rawAwayRank) ? rawAwayRank : null
  const isCupMatch = match.competitionCategory === 'cup'

  const conf = match.locked
    ? 0
    : (
        match.gemini?.confidence ??
        match.scoring?.confidence ??
        match.confidence ??
        match.forebet?.probability ??
        0
      )
  const isLive = liveScore?.status === 'live' || liveScore?.status === 'halftime'
  const isFinished = liveScore?.status === 'finished'
  const forebetPred = match.forebet?.prediction

  // SofaScore majority vote
  const sofaH = match.sofascore?.home ?? 0
  const sofaD = match.sofascore?.draw ?? 0
  const sofaA = match.sofascore?.away ?? 0
  const sofaMax = Math.max(sofaH, sofaD, sofaA)
  const sofaPred = sofaMax > 0 ? (sofaMax === sofaH ? '1' : sofaMax === sofaD ? 'X' : '2') : null

  // Our own engine drives the highlight: it is what the emails act on.
  // Normalise A/B -> 1/2 so tennis/table-tennis picks highlight the right side & odds button.
  const pick = match.locked
    ? null
    : normalizeOutcome(match.scoring?.pick ?? forebetPred ?? sofaPred ?? null)
  const pickDisplayName =
    pick === '1' ? match.homeTeam : pick === '2' ? match.awayTeam : pick ? (PREDICTION_LABELS[pick] ?? pick) : null
  const { gridClass, columns } = marketLayout(match.sport)
  const wKey = watchlistKey(match.sport, match.date, match.homeTeam, match.awayTeam)
  const isSaved = useWatchlistStore((s) => s.items.some((i) => i.key === wKey))
  const toggleWatchlist = useWatchlistStore((s) => s.toggle)
  const liveEventId = match.eventId || liveScore?.eventId || ''
  const isLiveWatched = useLiveWatchStore((s) => Boolean(liveEventId) && s.watchedIds.includes(liveEventId))
  const toggleLiveWatch = useLiveWatchStore((s) => s.toggleWatch)

  const handleToggleWatch = (e: React.MouseEvent) => {
    e.stopPropagation()
    const added = toggleWatchlist({
      homeTeam: match.homeTeam,
      awayTeam: match.awayTeam,
      sport: match.sport,
      league: match.league,
      date: match.date,
      time: match.time,
      odds: match.odds,
      pickLabel: pick,
      pickOdds: pick ? outcomeOdds(match, pick) : null,
      grade: match.predictionGrade,
    })
    toast(added ? `Saved ${match.homeTeam} vs ${match.awayTeam}` : `Removed from Saved Matches`)
  }

  if (match.locked) {
    const desktopSpanClass = columns.length === 3 ? 'lg:col-span-4' : 'lg:col-span-3'
    return (
      <div
        onClick={() => onSelect?.(match)}
        className={cn(
          'group cursor-pointer items-stretch border-b border-border/50 bg-gold-tint/20 transition-colors last:border-b-0 hover:bg-gold-tint/35',
          gridClass,
        )}
      >
        {/* Time + lock indicator */}
        <div className="flex flex-col items-center justify-center gap-1 border-r border-border/40 py-2 text-muted-foreground">
          <LocalTime date={match.date} time={match.time} className="font-mono text-[11px] font-medium" />
          <Lock className="h-3 w-3 text-on-gold-tint" aria-hidden="true" />
        </div>

        {/* Veiled teams + Grade A badge + mobile Pro CTA */}
        <div className="flex min-w-0 flex-col justify-center gap-1.5 px-2 py-2 text-left">
          <div className="space-y-1.5 select-none" aria-hidden="true">
            <div className="flex items-center gap-2">
              <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full border border-gold-solid/60 bg-gold-tint text-on-gold-tint">
                <Lock className="h-2.5 w-2.5" />
              </span>
              <span className="inline-block h-3 w-28 sm:w-36 rounded bg-foreground/20 blur-[4px]" />
            </div>
            <div className="flex items-center gap-2">
              <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full border border-gold-solid/60 bg-gold-tint text-on-gold-tint">
                <Lock className="h-2.5 w-2.5" />
              </span>
              <span className="inline-block h-3 w-24 sm:w-32 rounded bg-foreground/15 blur-[4px]" />
            </div>
          </div>

          <div className="flex min-w-0 flex-wrap items-center gap-1.5 pt-0.5">
            <GradeBadge grade={match.predictionGrade || 'A'} />
            <span className="inline-flex items-center gap-1 rounded border border-gold-solid bg-gold-tint px-1.5 py-0 text-[10px] font-bold text-on-gold-tint">
              <Lock className="h-2.5 w-2.5 shrink-0" />
              Grade A Pick · Unlock with PicklyPro Pass
            </span>
          </div>

          <div className="mt-1 lg:hidden">
            <Link
              href="/pricing"
              onClick={e => e.stopPropagation()}
              className="flex h-9 w-full items-center justify-center gap-1.5 rounded-md border border-gold-solid bg-gold-tint px-3 text-xs font-bold text-on-gold-tint transition-colors hover:bg-gold-solid hover:text-white"
            >
              <Lock className="h-3.5 w-3.5 shrink-0" />
              Unlock match &amp; odds · PicklyPro Pass
            </Link>
          </div>
        </div>

        {/* Desktop CTA spanning market + confidence columns (zero odds buttons) */}
        <div
          className={cn(
            'hidden items-center justify-center border-l border-border/40 px-2 lg:flex',
            desktopSpanClass,
          )}
        >
          <Link
            href="/pricing"
            onClick={e => e.stopPropagation()}
            className="inline-flex h-9 w-full items-center justify-center gap-1.5 whitespace-nowrap rounded-md border border-gold-solid bg-gold-tint px-3 text-xs font-bold text-on-gold-tint transition-colors hover:bg-gold-solid hover:text-white"
          >
            <Lock className="h-3.5 w-3.5 shrink-0" />
            Unlock Grade A
          </Link>
        </div>
      </div>
    )
  }

  const isHighConviction =
    !match.locked &&
    (match.predictionGrade === 'A' ||
      (typeof match.scoring?.ev === 'number' && match.scoring.ev >= 0.04))

  return (
    /* The row itself is not a button: it contains odds buttons and a paywall
       link, and nesting interactive elements is invalid. Clicking anywhere opens
       the details for convenience, while the chevron is a real button so the row
       stays reachable by keyboard. */
    <div className="border-b border-border/40 last:border-b-0">
    <div
      onClick={() => onSelect?.(match)}
      className={cn(
        'group relative cursor-pointer items-stretch border-l-[3px] transition-colors',
        gridClass,
        'hover:bg-panel-hover',
        isLive
          ? 'border-l-live-solid bg-live-tint/15'
          : match.predictionGrade === 'A'
            ? 'border-l-gold-solid bg-gold-tint/10'
            : isHighConviction
              ? 'border-l-ev-solid'
              : 'border-l-transparent',
      )}
    >
      {/* ─── Time / Live minute + Watchlist bookmark (clean 54px SofaScore style, never clips) ─── */}
      <div className="flex flex-col items-center justify-center gap-1 border-r border-border/30 px-1 py-2 text-muted-foreground">
        {isLive ? (
          <span className="inline-flex items-center gap-1 rounded bg-live-solid px-1.5 py-0.5 font-mono text-[10px] font-bold leading-none text-white tabular-nums">
            <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-white" />
            {liveScore?.status === 'halftime'
              ? 'HT'
              : liveScore?.time
                ? `${liveScore.time}'`
                : 'LIVE'}
          </span>
        ) : isFinished ? (
          <span className="rounded bg-muted px-1.5 py-0.5 font-mono text-[10px] font-semibold text-muted-foreground">
            FT
          </span>
        ) : (
          <LocalTime date={match.date} time={match.time} className="font-mono text-[11px] font-medium tabular-nums" />
        )}
        <button
          type="button"
          onClick={handleToggleWatch}
          aria-label={isSaved ? t('Usuń z zapisanych', 'Remove from saved matches') : t('Zapisz mecz', 'Save interesting match')}
          title={isSaved ? t('Zapisano w obserwowanych', 'Saved in Watchlist (click to remove)') : t('Dodaj do obserwowanych', 'Save match to Watchlist')}
          className={cn(
            'rounded p-0.5 transition-colors hover:bg-accent',
            isSaved ? 'text-amber-500' : 'text-muted-foreground/40 hover:text-foreground',
          )}
        >
          <Bookmark className={cn('h-3.5 w-3.5', isSaved && 'fill-amber-500')} />
        </button>
      </div>

      {/* ─── Teams, form, model verdict ─── */}
      <div className="flex min-w-0 flex-col justify-center gap-1 px-2.5 py-2 text-left">
        {(['home', 'away'] as const).map(side => {
          const rawName = side === 'home' ? match.homeTeam : match.awayTeam
          const name = formatTeamDisplayName(rawName, isPl)
          const form = side === 'home' ? match.homeForm : match.awayForm
          const rank = side === 'home' ? homeRank : awayRank
          const score = side === 'home' ? liveScore?.homeScore : liveScore?.awayScore
          const won =
            isFinished &&
            liveScore &&
            (side === 'home'
              ? liveScore.homeScore > liveScore.awayScore
              : liveScore.awayScore > liveScore.homeScore)
          return (
            <div
              key={side}
              className="grid grid-cols-[26px_minmax(0,1fr)_auto_auto] items-center gap-2"
            >
              <SideAvatar match={match} side={side} size="sm" />
              <div className="flex min-w-0 items-center gap-1.5">
                <span
                  className={cn(
                    'truncate text-[13px] leading-tight',
                    pick === (side === 'home' ? '1' : '2')
                      ? 'font-semibold text-foreground'
                      : 'text-foreground/85',
                    won && 'font-bold',
                  )}
                >
                  {name}
                </span>
                {!match.locked && rank != null && (
                  <span
                    className={cn(
                      'shrink-0 rounded px-1 py-0 font-mono text-[10px] font-semibold tabular-nums',
                      side === 'home'
                        ? 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300'
                        : 'bg-sky-500/15 text-sky-700 dark:text-sky-300',
                    )}
                    title={t(`Miejsce w tabeli #${rank}`, `Table position #${rank}`)}
                  >
                    #{rank}
                  </span>
                )}
              </div>
              {form && form.length > 0 ? (
                <FormTimeline
                  form={form}
                  teamName={name}
                  maxItems={4}
                  className="hidden shrink-0 sm:flex"
                />
              ) : (
                <span />
              )}
              <span
                className={cn(
                  'min-w-[1.4rem] text-center font-mono text-[13px] font-bold tabular-nums',
                  isLive
                    ? 'rounded bg-live-solid px-1.5 py-0 text-white'
                    : 'text-foreground',
                )}
              >
                {(isLive || isFinished) && score != null ? score : ''}
              </span>
            </div>
          )
        })}

        {/* Clean, low-noise SofaScore-style verdict strip: Grade + Pick + Odds Drop + Table */}
        <div className="flex min-w-0 flex-wrap items-center gap-1.5 pt-0.5">
          <GradeBadge grade={match.predictionGrade} />

          {pick && pickDisplayName && (
            <span className="inline-flex min-w-0 max-w-full items-center gap-1.5 whitespace-nowrap rounded border border-ev-solid/55 bg-ev-tint/85 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-on-ev-tint">
              <span className="truncate max-w-[140px]" title={pickDisplayName}>
                {t('Typ', 'Pick')}: {formatTeamDisplayName(pickDisplayName, isPl)}
              </span>
              {match.scoring?.prob != null && match.scoring.prob > 0 && (
                <span className="shrink-0 tabular-nums opacity-90">
                  · {formatPct(match.scoring.prob)}
                </span>
              )}
              {typeof match.scoring?.ev === 'number' && Number.isFinite(match.scoring.ev) && match.scoring.ev > 0 && (
                <span className="hidden shrink-0 tabular-nums font-bold sm:inline">
                  · +EV +{(match.scoring.ev * 100).toFixed(1)}%
                </span>
              )}
            </span>
          )}

          {!pick && match.scoring?.prob != null && match.scoring.prob > 0 && (
            <span className="shrink-0 font-mono text-[11px] tabular-nums text-muted-foreground">
              {formatPct(match.scoring.prob)}
            </span>
          )}

          {match.h2h?.edge && (
            <span
              title={match.h2h.line || 'No previous meetings'}
              className="hidden shrink-0 text-[10px] tabular-nums text-muted-foreground sm:inline"
            >
              H2H {match.h2h.edge.even ? 'even' : match.h2h.edge.team} {match.h2h.edge.record}
              {match.h2h.last ? ` · last ${match.h2h.last.date} ${match.h2h.last.score}` : ''}
            </span>
          )}
          {match.availability && match.availability.verdict !== 'ok' && (
            <span
              title={match.availability.note || 'Key player absences'}
              className="inline-flex shrink-0 items-center gap-0.5 rounded border border-rose-500/40 bg-rose-500/10 px-1 py-0 text-[9px] font-semibold text-rose-400"
            >
              <UserX className="h-2.5 w-2.5" />
              {match.availability.gradeBefore ? `${match.availability.gradeBefore}→${match.predictionGrade}` : 'Absences'}
            </span>
          )}
          {match.availabilityInfo && match.availabilityInfo.status !== 'unknown' && (
            <span
              title={[match.availabilityInfo.badge, ...(match.availabilityInfo.keyPlayers || [])].join('\n')}
              className={`hidden shrink-0 rounded border px-1 py-0 text-[9px] font-semibold sm:inline ${
                match.availabilityInfo.status === 'star_out'
                  ? 'border-rose-500/40 text-rose-400'
                  : match.availabilityInfo.status === 'lineups_ok' || match.availabilityInfo.status === 'no_key_absence'
                    ? 'border-emerald-500/40 text-emerald-400'
                    : 'border-amber-500/40 text-amber-400'
              }`}
            >
              {match.availabilityInfo.badge}
            </span>
          )}
          <OddsMoveBadge move={match.oddsMove} />
          {match.oddsMove?.cause && match.oddsMove.cause.category !== 'market_unknown' && (
            <MovementCausePill cause={match.oddsMove.cause} className="hidden md:inline-flex py-0 text-[9px]" />
          )}
          <TeamNewsBadge news={match.teamNews} className="hidden sm:inline-flex" />
          {match.value_bet && (
            <Badge
              variant="secondary"
              className="shrink-0 gap-0.5 border-amber-400/30 px-1 py-0 text-[9px] text-amber-400"
            >
              <Gem className="h-2.5 w-2.5" />
              <span className="hidden sm:inline">Value</span>
            </Badge>
          )}

          {isLive && liveEventId && (
            <button
              type="button"
              onClick={e => {
                e.stopPropagation()
                const added = toggleLiveWatch(liveEventId)
                toast(added ? `Watching ${match.homeTeam} vs ${match.awayTeam} LIVE` : 'Removed from Live Watch')
              }}
              aria-label={isLiveWatched ? 'Stop watching live' : 'Watch match live'}
              title={isLiveWatched ? 'Watching live (click to remove)' : 'Pin match in /live tracker'}
              className={cn(
                'inline-flex shrink-0 items-center gap-1 rounded border px-1.5 py-0 text-[10px] font-semibold transition-colors',
                isLiveWatched
                  ? 'border-amber-500/50 bg-amber-500/15 text-amber-700 dark:text-amber-300'
                  : 'border-red-500/35 bg-red-500/10 text-red-600 hover:bg-red-500/20 dark:text-red-400',
              )}
            >
              {isLiveWatched ? <BellRing className="h-2.5 w-2.5" /> : <Bell className="h-2.5 w-2.5" />}
              <span>{isLiveWatched ? 'Watching' : 'Live'}</span>
            </button>
          )}

          {showTableToggle && (
            <button
              type="button"
              onClick={e => { e.stopPropagation(); setTableOpen(v => !v) }}
              aria-expanded={tableOpen}
              className={cn(
                'inline-flex shrink-0 items-center gap-1 rounded border px-1.5 py-0 text-[10px] font-semibold transition-colors',
                isCupMatch
                  ? (tableOpen
                      ? 'border-amber-500 bg-amber-500/20 text-amber-700 dark:text-amber-200'
                      : 'border-amber-500/35 bg-amber-500/10 text-amber-700 hover:bg-amber-500/20 dark:text-amber-300')
                  : (tableOpen
                      ? 'border-emerald-500 bg-emerald-500/20 text-emerald-700 dark:text-emerald-200'
                      : 'border-emerald-500/35 bg-emerald-500/10 text-emerald-700 hover:bg-emerald-500/20 dark:text-emerald-300'),
              )}
            >
              {isCupMatch ? <Trophy className="h-2.5 w-2.5" /> : <Shield className="h-2.5 w-2.5" />}
              <span>
                {homeRank != null && awayRank != null
                  ? `Table #${homeRank} vs #${awayRank}`
                  : (isCupMatch ? 'Cup Table' : 'Table')}
              </span>
              <ChevronDown className={cn('h-2.5 w-2.5 transition-transform', tableOpen && 'rotate-180')} />
            </button>
          )}

          {match.locked && (
            <Link
              href="/pricing"
              onClick={e => e.stopPropagation()}
              className="inline-flex shrink-0 items-center gap-1 rounded border border-amber-500/40 bg-amber-500/10 px-1.5 py-0 text-[10px] font-semibold text-amber-400 transition-colors hover:bg-amber-500/20"
            >
              <Lock className="h-2.5 w-2.5" />
              Premium
            </Link>
          )}
        </div>

        {/* Odds below the teams on narrow screens, where the market columns of
            the desktop grid are not rendered. */}
        <div className={cn('mt-1.5 grid gap-1.5 lg:hidden', columns.length === 3 ? 'grid-cols-3' : 'grid-cols-2')}>
          {columns.map(outcome => (
            <OddsButton
              key={outcome}
              match={match}
              outcome={outcome}
              odds={outcomeOdds(match, outcome)}
              isPick={pick === outcome}
              isSelected={selectedOutcomes.includes(outcome)}
              onPick={onPick}
              compact
            />
          ))}
        </div>
      </div>

      {/* ─── Market columns (desktop) ─── */}
      {columns.map(outcome => (
        <div key={outcome} className="hidden items-center justify-center p-1 lg:flex">
          <OddsButton
            match={match}
            outcome={outcome}
            odds={outcomeOdds(match, outcome)}
            isPick={pick === outcome}
            isSelected={selectedOutcomes.includes(outcome)}
            onPick={onPick}
          />
        </div>
      ))}

      {/* ─── Confidence / Probability bar + keyboard-accessible trigger ─── */}
      <div className="hidden items-center justify-end gap-1 border-l border-border/40 px-1.5 lg:flex">
        {match.forebet?.homeProb != null && match.forebet?.awayProb != null ? (
          <div className="flex w-[44px] flex-col gap-0.5" title={`Model probabilities: ${match.forebet.homeProb}% / ${match.forebet.drawProb ?? 0}% / ${match.forebet.awayProb}%`}>
            <span className="text-center font-mono text-[10px] font-bold tabular-nums text-foreground">
              {Math.round(conf > 0 ? conf : Math.max(match.forebet.homeProb, match.forebet.awayProb))}%
            </span>
            <div className="flex h-1.5 w-full overflow-hidden rounded-full bg-muted">
              <div className="h-full bg-ev-solid" style={{ width: `${match.forebet.homeProb}%` }} />
              {match.forebet.drawProb != null && match.forebet.drawProb > 0 && (
                <div className="h-full bg-amber-500" style={{ width: `${match.forebet.drawProb}%` }} />
              )}
              <div className="h-full bg-cobalt-solid" style={{ width: `${match.forebet.awayProb}%` }} />
            </div>
          </div>
        ) : conf > 0 ? (
          <RadialProgress value={conf} size={32} strokeWidth={3} />
        ) : (
          <span className="w-[30px]" />
        )}
        <button
          type="button"
          onClick={e => { e.stopPropagation(); onSelect?.(match) }}
          aria-label={`Details: ${match.homeTeam} - ${match.awayTeam}`}
          className="rounded p-0.5 text-muted-foreground/40 transition-colors group-hover:text-foreground/75 hover:bg-panel-hover"
        >
          <ChevronRight className="h-4 w-4 shrink-0" />
        </button>
      </div>
    </div>
    {showTableToggle && tableOpen && (
      <div
        onClick={e => e.stopPropagation()}
        className="border-t border-border/40 bg-muted/15 px-3 py-3 sm:px-4"
      >
        <MatchStandingsPanel match={match} enabled={tableOpen} compact />
      </div>
    )}
    </div>
  )
}

/**
 * One market cell. Sized like a bookmaker's odds button so the eye can scan a
 * whole column, and disabled when the market is missing rather than hidden, so
 * the columns never shift.
 */
function OddsButton({
  match,
  outcome,
  odds,
  isPick,
  isSelected,
  onPick,
  compact = false,
}: {
  match: Match
  outcome: string
  odds: number | null
  isPick: boolean
  isSelected: boolean
  onPick?: (match: Match, outcome: string, odds: number) => void
  compact?: boolean
}) {
  const label = PREDICTION_LABELS[outcome] ?? outcome
  const disabled = odds == null || !onPick
  const { fmtOdds } = useOddsFormat()

  return (
    <button
      type="button"
      disabled={odds == null}
      aria-label={`${label}: ${odds != null ? fmtOdds(odds) : 'no odds'}`}
      aria-pressed={isSelected}
      onClick={e => {
        e.stopPropagation()
        if (odds != null) onPick?.(match, outcome, odds)
      }}
      className={cn(
        'flex flex-col items-center justify-center rounded-md border font-mono font-semibold tabular-nums transition-colors',
        compact ? 'h-9 w-full px-1 text-xs' : 'h-9 w-full text-[13px]',
        odds == null
          ? 'cursor-default border-border/30 bg-muted/20 text-muted-foreground/40'
          : isSelected
            ? 'border-primary bg-primary text-primary-foreground font-bold'
            : isPick
              ? 'border-ev-solid bg-ev-tint text-on-ev-tint font-bold hover:opacity-90'
              : 'border-odds-border bg-odds text-foreground hover:bg-odds-hover',
        disabled && odds != null && 'cursor-default',
      )}
    >
      <span className="text-[8px] font-sans uppercase leading-none opacity-60 lg:hidden">
        {outcome}
      </span>
      <span className="leading-none">{odds != null ? fmtOdds(odds) : '-'}</span>
    </button>
  )
}

// ── Skeleton for loading state ──
export function MatchRowSkeleton() {
  return (
    <div className="flex animate-pulse items-stretch border-b border-border/40">
      <div className="flex w-[46px] shrink-0 items-center justify-center border-r border-border/30 p-2">
        <div className="h-3 w-7 rounded bg-muted" />
      </div>
      <div className="flex-1 space-y-2 px-2 py-2">
        <div className="h-3 w-44 rounded bg-muted" />
        <div className="h-3 w-36 rounded bg-muted" />
        <div className="h-3 w-24 rounded bg-muted" />
      </div>
      <div className="hidden items-center gap-1 p-1 lg:flex">
        <div className="h-9 w-[54px] rounded bg-muted" />
        <div className="h-9 w-[54px] rounded bg-muted" />
        <div className="h-9 w-[54px] rounded bg-muted" />
      </div>
    </div>
  )
}
