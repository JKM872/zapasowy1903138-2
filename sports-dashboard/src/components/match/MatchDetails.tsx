// ============================================================================
// MatchDetails – Premium SofaScore-style match detail dialog
// ============================================================================
'use client'

import {
  Dialog, DialogContent, DialogHeader, DialogTitle,
} from '@/components/ui/dialog'
import { Badge } from '@/components/ui/badge'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Separator } from '@/components/ui/separator'
import Link from 'next/link'
import {
  Activity, Target, BarChart3, TrendingUp, History, Brain, Zap, CloudSun,
  Thermometer, Wind, Droplets, Lock, Crown, Radio, Users, Bookmark, Trophy,
} from 'lucide-react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { PREDICTION_COLORS, PREDICTION_LABELS, SHOW_FAN_VOTE, getSportConfig } from '@/lib/constants'
import { SportIcon } from '@/components/shared/SportIcon'
import { LocalTime } from '@/components/shared/LocalTime'
import { MatchComments } from './MatchComments'
import { formatPct, formatVotes } from '@/lib/format'
import { useOddsFormat } from '@/store/oddsFormatStore'
import { normalizeOutcome } from '@/lib/probability'
import { RecommendationBadge } from './RecommendationBadge'
import { MatchHeaderHero } from './MatchHeaderHero'
import { GradeBadge } from './GradeBadge'
import { AIPredictionPanel } from './AIPredictionPanel'
import { SofascoreWidgets } from './SofascoreWidgets'
import { TeamHistoryPanel } from './TeamHistoryPanel'
import { MatchStandingsPanel } from './MatchStandingsPanel'
import { LiveMatchPanel } from './LiveMatchPanel'
import { RadialProgress } from '@/components/charts/RadialProgress'
import { H2HBar } from '@/components/charts/H2HBar'
import { useWeather } from '@/hooks/useMatches'
import type { Match, LiveScore } from '@/lib/types'
import { OddsMoveLine, TeamNewsLine, TeamNewsPanel } from './PickSignals'
import { useWatchlistStore, watchlistKey } from '@/store/watchlistStore'
import { AddToPicksButton } from '@/components/shared/AddToPicksButton'

const OUTDOOR_SPORTS = new Set(['football', 'baseball', 'rugby'])
const INDIVIDUAL_STANDINGS_SPORTS = new Set(['tennis', 'table_tennis', 'badminton', 'darts', 'snooker', 'mma', 'boxing'])

function guessOutdoorCity(match: Match | null): string {
  if (!match || !OUTDOOR_SPORTS.has(match.sport)) return ''
  const raw = match.homeTeam?.trim() ?? ''
  // Skip initials/abbreviated player names (e.g. "Maltsev D.")
  const candidate = raw.split(/\s+/).pop() ?? ''
  if (candidate.length < 3 || candidate.endsWith('.')) return ''
  return candidate
}

interface Props {
  match: Match | null
  open: boolean
  onOpenChange: (open: boolean) => void
  /** Live-score row for this match (same team-name key MatchList uses), if any. */
  liveScore?: LiveScore | null
}

export function MatchDetails({ match, open, onOpenChange, liveScore }: Props) {
  // Only fetch weather for outdoor team sports while the dialog is open — avoids
  // sending table-tennis player surnames (e.g. ?city=Potapov -> HTTP 400).
  const isOutdoor = Boolean(match && OUTDOOR_SPORTS.has(match.sport))
  const weatherCity = open && isOutdoor && !match?.locked ? guessOutdoorCity(match) : ''
  const { data: weather } = useWeather(weatherCity, match?.date)
  const wKey = match && !match.locked ? watchlistKey(match.sport, match.date, match.homeTeam, match.awayTeam) : ''
  const isSaved = useWatchlistStore((s) => Boolean(wKey) && s.items.some((i) => i.key === wKey))
  const toggleWatchlist = useWatchlistStore((s) => s.toggle)

  if (!match) return null

  const leagueHeader = [match.league ?? getSportConfig(match.sport).name, match.country]
    .filter((v, i, arr) => Boolean(v) && (i === 0 || !String(arr[0]).toLowerCase().includes(String(v).toLowerCase())))
    .join(' · ')

  if (match.locked) {
    return (
      <Dialog open={open} onOpenChange={onOpenChange}>
        <DialogContent className="max-w-lg p-5">
          <DialogHeader>
            <div className="flex items-center gap-2 pr-8">
              <SportIcon sport={match.sport} colored className="h-4 w-4 shrink-0" />
              <span className="truncate text-xs text-muted-foreground">{leagueHeader}</span>
              <GradeBadge grade={match.predictionGrade || 'A'} className="ml-1 shrink-0" />
            </div>
            <DialogTitle className="sr-only">Locked Grade A Event</DialogTitle>
          </DialogHeader>

          <div className="rounded-xl border border-border/70 bg-muted/20 p-4">
            <div className="flex items-center justify-between gap-2 text-xs text-muted-foreground">
              <span>Kick-off</span>
              <LocalTime date={match.date} time={match.time} className="font-semibold text-foreground" />
            </div>
            <div className="mt-3 space-y-2 select-none" aria-hidden="true">
              <div className="flex items-center gap-2.5">
                <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-amber-500/25 bg-amber-500/10 text-amber-500/80">
                  <Lock className="h-3 w-3" />
                </span>
                <span className="inline-block h-3.5 w-36 rounded bg-foreground/20 blur-[4px]" />
              </div>
              <div className="flex items-center gap-2.5">
                <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-amber-500/25 bg-amber-500/10 text-amber-500/80">
                  <Lock className="h-3 w-3" />
                </span>
                <span className="inline-block h-3.5 w-32 rounded bg-foreground/15 blur-[4px]" />
              </div>
            </div>
          </div>

          <div className="rounded-xl border border-amber-500/40 bg-gradient-to-br from-amber-500/10 to-yellow-500/5 p-4 space-y-3">
            <div className="flex items-center gap-2 text-sm font-semibold">
              <Crown className="h-4 w-4 text-amber-500" />
              Grade A event hidden
            </div>
            <p className="text-xs leading-relaxed text-muted-foreground">
              Teams, bookmaker odds, and full AI analysis for Grade A picks are reserved for PicklyPro Pass members. Unlock every Grade A pick across all sports for $6.99/week or $19.99/month.
            </p>
            <div className="flex flex-col gap-2 pt-1 sm:flex-row sm:items-center">
              <Button asChild className="bg-amber-500 font-semibold text-black hover:bg-amber-400">
                <Link href="/pricing">
                  <Lock className="mr-1.5 h-3.5 w-3.5" />
                  Unlock Grade A · PicklyPro Pass
                </Link>
              </Button>
              <Button asChild variant="outline" size="sm">
                <Link href="/top">Check public Grade A results</Link>
              </Button>
            </div>
          </div>
        </DialogContent>
      </Dialog>
    )
  }

  const conf = match.gemini?.confidence ?? match.scoring?.confidence ?? match.confidence ?? match.forebet?.probability ?? 0
  const hasDraw = getSportConfig(match.sport).hasDraw
  const scoringPickNorm = normalizeOutcome(match.scoring?.pick)
  const selectedOdds =
    scoringPickNorm === '2'
      ? match.odds?.away
      : scoringPickNorm === 'X'
        ? match.odds?.draw
        : (match.odds?.home ?? match.odds?.away ?? match.odds?.draw)
  const scoringPickLabel =
    scoringPickNorm === '1'
      ? match.homeTeam
      : scoringPickNorm === '2'
        ? match.awayTeam
        : scoringPickNorm
          ? (PREDICTION_LABELS[scoringPickNorm] ?? scoringPickNorm)
          : '-'
  const hasRealEv = match.scoring?.ev != null && Number.isFinite(match.scoring.ev) && match.scoring.ev > -99
  const showNewsTab = Boolean(match.teamNews)
  const showTableTab = !match.locked && !INDIVIDUAL_STANDINGS_SPORTS.has(match.sport)
  const isLiveNow = liveScore?.status === 'live' || liveScore?.status === 'halftime'
  const showLiveTab = !match.locked && Boolean(match.eventId || liveScore?.eventId) && (isLiveNow || liveScore?.status === 'finished')
  const showCentreTab = Boolean(match.sofascoreEventId || liveScore)

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-2xl max-h-[85vh] overflow-y-auto p-0 scrollbar-thin">
        {/* ── Match header ── */}
        <div className="p-5 pb-0">
          <DialogHeader>
            <div className="flex items-center gap-2 mb-2 pr-8">
              <SportIcon sport={match.sport} colored className="h-[18px] w-[18px] shrink-0" />
              <span className="truncate text-xs text-muted-foreground">{leagueHeader}</span>
              <GradeBadge grade={match.predictionGrade} className="ml-1 shrink-0" />
              <div className="ml-auto flex items-center gap-1.5 shrink-0">
                {!match.locked && typeof selectedOdds === 'number' && selectedOdds > 1 && (
                  <AddToPicksButton
                    homeTeam={match.homeTeam}
                    awayTeam={match.awayTeam}
                    matchDate={match.date}
                    matchTime={match.time}
                    sport={match.sport}
                    league={match.league}
                    selection={scoringPickNorm || '1'}
                    odds={selectedOdds}
                    compact
                  />
                )}
                <Button
                  type="button"
                  variant={isSaved ? 'secondary' : 'outline'}
                  size="sm"
                  className="h-7 gap-1 px-2 text-xs shrink-0"
                  onClick={() => {
                    const added = toggleWatchlist({
                      homeTeam: match.homeTeam,
                      awayTeam: match.awayTeam,
                      sport: match.sport,
                      league: match.league,
                      date: match.date,
                      time: match.time,
                      odds: match.odds,
                      pickLabel: scoringPickNorm,
                      grade: match.predictionGrade,
                    })
                    toast(added ? 'Saved to Watchlist' : 'Removed from Watchlist')
                  }}
                >
                  <Bookmark className={cn('h-3.5 w-3.5', isSaved && 'fill-amber-500 text-amber-500')} />
                  {isSaved ? 'Saved' : 'Watch'}
                </Button>
              </div>
            </div>

            {/* Teams face-off */}
            <DialogTitle className="sr-only">{match.homeTeam} vs {match.awayTeam}</DialogTitle>
            <MatchHeaderHero match={match} conf={conf} />
          </DialogHeader>
        </div>

        <Separator />

        {/* ── Premium upsell (Grade A locked for non-subscribers) ── */}
        {match.locked && (
          <div className="mx-5 mt-4 rounded-xl border border-amber-500/40 bg-gradient-to-br from-amber-500/10 to-yellow-500/5 p-4">
            <div className="flex items-center gap-2 text-sm font-semibold">
              <Crown className="h-4 w-4 text-amber-500" />
              Grade A: Premium pick
            </div>
            <p className="mt-1.5 text-xs text-muted-foreground">
              This is one of our highest-conviction selections. Unlock the full AI
              analysis, scoring-engine EV and the exact pick for $6.99/week or $19.99/month.
            </p>
            <Link href="/pricing">
              <button className="mt-3 inline-flex items-center gap-1.5 rounded-lg bg-amber-500 px-3 py-1.5 text-xs font-semibold text-black hover:bg-amber-400 transition-colors">
                <Lock className="h-3.5 w-3.5" /> Unlock Grade A
              </button>
            </Link>
          </div>
        )}

        {/* ── Tabs ── */}
        <div className="px-5 pb-5">
          <Tabs defaultValue="predictions" className="mt-3">
            {/* Single-row scrollable tab strip; context-irrelevant tabs stay hidden */}
            <TabsList className="flex h-auto w-full flex-nowrap justify-start gap-1 overflow-x-auto p-1 scrollbar-none">
              <TabsTrigger value="predictions" className="h-7 shrink-0 flex-none text-xs gap-1 px-2.5"><Target className="h-3 w-3" /> Predict</TabsTrigger>
              {showLiveTab && (
                <TabsTrigger value="live" className="h-7 shrink-0 flex-none text-xs gap-1 px-2.5">
                  <Activity className={cn('h-3 w-3', isLiveNow && 'text-red-500 animate-pulse')} /> Live
                </TabsTrigger>
              )}
              <TabsTrigger value="odds" className="h-7 shrink-0 flex-none text-xs gap-1 px-2.5"><TrendingUp className="h-3 w-3" /> Odds</TabsTrigger>
              <TabsTrigger value="h2h" className="h-7 shrink-0 flex-none text-xs gap-1 px-2.5"><History className="h-3 w-3" /> H2H</TabsTrigger>
              <TabsTrigger value="teams" className="h-7 shrink-0 flex-none text-xs gap-1 px-2.5"><Users className="h-3 w-3" /> Teams</TabsTrigger>
              {showTableTab && (
                <TabsTrigger value="table" className="h-7 shrink-0 flex-none text-xs gap-1 px-2.5"><Trophy className="h-3 w-3" /> Table</TabsTrigger>
              )}
              {showNewsTab && (
                <TabsTrigger value="news" className="h-7 shrink-0 flex-none text-xs gap-1 px-2.5"><Users className="h-3 w-3" /> Team news</TabsTrigger>
              )}
              <TabsTrigger value="ai" className="h-7 shrink-0 flex-none text-xs gap-1 px-2.5"><Brain className="h-3 w-3" /> AI</TabsTrigger>
              {isOutdoor && (
                <TabsTrigger value="weather" className="h-7 shrink-0 flex-none text-xs gap-1 px-2.5"><CloudSun className="h-3 w-3" /> Weather</TabsTrigger>
              )}
              {showCentreTab && (
                <TabsTrigger value="centre" className="h-7 shrink-0 flex-none text-xs gap-1 px-2.5"><Radio className="h-3 w-3" /> Match Centre</TabsTrigger>
              )}
            </TabsList>

            {/* ── Predictions tab ── */}
            <TabsContent value="predictions" className="space-y-4 mt-4">
              {isLiveNow && showLiveTab && open && (
                <LiveMatchPanel match={match} liveScore={liveScore} enabled={open && !match.locked} compact />
              )}
              {(match.oddsMove || match.teamNews) && (
                <div className="space-y-1 rounded-lg border p-2.5">
                  <OddsMoveLine move={match.oddsMove} />
                  {match.teamNews && <TeamNewsLine news={match.teamNews} />}
                </div>
              )}
              {/* Statistical prediction */}
              {match.forebet && (
                <div className="rounded-xl border bg-card p-4 space-y-3">
                  <div className="flex items-center gap-2 text-sm font-medium">
                    <Target className="h-4 w-4 text-blue-500" /> Statistical prediction
                  </div>

                  {/* Probability bar – all 3 outcomes */}
                  {(match.forebet.homeProb != null || match.forebet.probability != null) && (
                    <div className="space-y-2">
                      {match.forebet.homeProb != null && match.forebet.awayProb != null ? (
                        <>
                          <div className="flex h-5 rounded-full overflow-hidden text-[10px] font-bold text-white">
                            <div className="flex items-center justify-center bg-emerald-500" style={{ width: `${match.forebet.homeProb}%` }}>
                              {match.forebet.homeProb > 10 ? `${match.forebet.homeProb}%` : ''}
                            </div>
                            {match.forebet.drawProb != null && match.forebet.drawProb > 0 && (
                              <div className="flex items-center justify-center bg-amber-500" style={{ width: `${match.forebet.drawProb}%` }}>
                                {match.forebet.drawProb > 10 ? `${match.forebet.drawProb}%` : ''}
                              </div>
                            )}
                            <div className="flex items-center justify-center bg-rose-500" style={{ width: `${match.forebet.awayProb}%` }}>
                              {match.forebet.awayProb > 10 ? `${match.forebet.awayProb}%` : ''}
                            </div>
                          </div>
                          <div className="flex justify-between text-[10px] text-muted-foreground">
                            <span>Home {match.forebet.homeProb}%</span>
                            {match.forebet.drawProb != null && <span>Draw {match.forebet.drawProb}%</span>}
                            <span>Away {match.forebet.awayProb}%</span>
                          </div>
                        </>
                      ) : (
                        <div className="text-center">
                          <span className="font-bold text-lg">{match.forebet.probability ?? '-'}%</span>
                        </div>
                      )}
                    </div>
                  )}

                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                    <StatBox label="Prediction" value={
                      match.forebet.prediction ? (
                        <Badge className={cn('mt-0.5', PREDICTION_COLORS[match.forebet.prediction] ?? '')}>
                          {match.forebet.prediction}
                        </Badge>
                      ) : '-'
                    } />
                    <StatBox label="Exact Score" value={
                      <span className="font-bold">{match.forebet.exactScore ?? '-'}</span>
                    } />
                    <StatBox label="Over / Under" value={
                      <span className="font-bold">{match.forebet.overUnder ?? '-'}</span>
                    } />
                    <StatBox label="BTTS" value={
                      <span className="font-bold">{match.forebet.btts ?? '-'}</span>
                    } />
                  </div>
                </div>
              )}

              {/* Standings table immediately visible at event (strictly separated League vs Cup) */}
              {showTableTab && open && (
                <div className="rounded-xl border bg-card p-4 space-y-3">
                  <div className="flex items-center gap-2 text-sm font-medium">
                    <Trophy className="h-4 w-4 text-emerald-500" /> Standings Table
                  </div>
                  <MatchStandingsPanel match={match} enabled={open && !match.locked} compact />
                </div>
              )}

              {/* Fan vote — hidden by default, see SHOW_FAN_VOTE */}
              {SHOW_FAN_VOTE && match.sofascore?.home != null && (
                <div className="rounded-xl border bg-card p-4 space-y-3">
                  <div className="flex items-center gap-2 text-sm font-medium">
                    <BarChart3 className="h-4 w-4 text-orange-500" /> Fan Vote
                  </div>
                  <div className="flex items-center justify-around py-2">
                    <RadialProgress value={match.sofascore.home ?? 0} size={56} strokeWidth={4} color="#10b981" label="Home" />
                    {match.sofascore.draw != null && (
                      <RadialProgress value={match.sofascore.draw} size={56} strokeWidth={4} color="#f59e0b" label="Draw" />
                    )}
                    <RadialProgress value={match.sofascore.away ?? 0} size={56} strokeWidth={4} color="#ef4444" label="Away" />
                  </div>
                  <p className="text-xs text-muted-foreground text-center">
                    {formatVotes(match.sofascore.votes)} total votes
                  </p>
                </div>
              )}

              {/* Scoring Engine */}
              {match.scoring && (
                <div className="rounded-xl border bg-card p-4 space-y-3">
                  <div className="flex items-center gap-2 text-sm font-medium">
                    <TrendingUp className="h-4 w-4 text-violet-500" /> Scoring Engine
                  </div>
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                    <StatBox label="Pick" value={
                      <Badge className="bg-violet-500 text-white mt-0.5 max-w-full" title={scoringPickLabel}>
                        <span className="truncate">{scoringPickLabel}</span>
                      </Badge>
                    } />
                    <StatBox label="Probability" value={
                      <span className="font-bold">{formatPct(num(match.scoring.prob))}</span>
                    } />
                    <StatBox label="Expected Value" value={
                      hasRealEv ? (
                        <span className={cn('font-bold', num(match.scoring.ev) > 0 ? 'text-emerald-600' : 'text-rose-600')}>
                          {num(match.scoring.ev) > 0 ? '+' : ''}{num(match.scoring.ev).toFixed(3)}
                        </span>
                      ) : (
                        <span className="font-bold text-muted-foreground">-</span>
                      )
                    } />
                    <StatBox label="Edge" value={
                      hasRealEv ? (
                        <span className={cn('font-bold', num(match.scoring.edge) > 0 ? 'text-emerald-600' : 'text-muted-foreground')}>
                          {num(match.scoring.edge) > 0 ? '+' : ''}{num(match.scoring.edge).toFixed(1)}%
                        </span>
                      ) : (
                        <span className="font-bold text-muted-foreground">-</span>
                      )
                    } />
                  </div>
                  <div className="grid grid-cols-2 gap-3">
                    <StatBox label="Kelly %" value={
                      <span className="font-bold">{num(match.scoring.kelly).toFixed(1)}%</span>
                    } />
                    <StatBox label="Data Quality" value={
                      <RadialProgress value={num(match.scoring.dataQuality) * 100} size={36} strokeWidth={3} color="#8b5cf6" />
                    } />
                  </div>
                  {/* Tennis-specific info */}
                  {match.tennis && (
                    <div className="flex items-center gap-3 text-xs text-muted-foreground bg-muted/40 rounded-lg p-2.5">
                      {match.tennis.surface && <span>Surface: <strong>{match.tennis.surface}</strong></span>}
                      {match.tennis.rankingA != null && <span>#{match.tennis.rankingA} vs #{match.tennis.rankingB}</span>}
                      <span className="ml-auto font-mono tabular-nums">
                        A: {formatPct(num(match.tennis.probA))} · B: {formatPct(num(match.tennis.probB))}
                      </span>
                    </div>
                  )}
                </div>
              )}

              {!match.forebet && !match.sofascore?.home && !match.scoring && (
                <EmptyState text="No predictions for this event." />
              )}

              {/* Reader-contributed context, kept below the model's own view so
                  the two are never mistaken for each other. */}
              <MatchComments matchId={match.id} />
            </TabsContent>

            {/* ── Odds tab ── */}
            <TabsContent value="odds" className="mt-4">
              {match.odds ? (
                <div className="rounded-xl border bg-card p-4 space-y-4">
                  <div className="flex items-center justify-between">
                    <span className="text-sm font-medium">Match Odds</span>
                    {match.odds.bookmaker && (
                      <span className="text-xs text-muted-foreground">{match.odds.bookmaker}</span>
                    )}
                  </div>
                  <div className={cn('grid gap-2', hasDraw && match.odds.draw != null ? 'grid-cols-3' : 'grid-cols-2')}>
                    <OddsBox label={match.homeTeam} value={match.odds.home} highlighted={scoringPickNorm === '1' || match.forebet?.prediction === '1'} />
                    {hasDraw && match.odds.draw != null && (
                      <OddsBox label="Draw" value={match.odds.draw} highlighted={scoringPickNorm === 'X' || match.forebet?.prediction === 'X'} />
                    )}
                    <OddsBox label={match.awayTeam} value={match.odds.away} highlighted={scoringPickNorm === '2' || match.forebet?.prediction === '2'} />
                  </div>
                  <OddsMoveLine move={match.oddsMove} />
                  {match.value_bet && (
                    <div className="flex items-center gap-2 rounded-lg bg-amber-500/10 border border-amber-500/20 p-2.5">
                      <Zap className="h-4 w-4 text-amber-500" />
                      <span className="text-xs font-medium text-amber-700 dark:text-amber-400">Value bet detected: odds may offer positive expected value</span>
                    </div>
                  )}
                </div>
              ) : (
                <EmptyState text="No odds data available." />
              )}
            </TabsContent>

            <TabsContent value="news" className="mt-4">
              <TeamNewsPanel news={match.teamNews} home={match.homeTeam} away={match.awayTeam} />
            </TabsContent>

            {/* ── H2H tab ── */}
            <TabsContent value="h2h" className="mt-4">
              {match.h2h ? (
                <div className="rounded-xl border bg-card p-4 space-y-4">
                  <span className="text-sm font-medium">Head to Head</span>
                  <p className="text-sm font-semibold">{match.h2h.line || 'No previous meetings'}</p>
                  {match.h2h.last && (
                    <p className="text-xs text-muted-foreground">
                      Last meeting: {match.h2h.last.date} · {match.h2h.last.home} {match.h2h.last.score} {match.h2h.last.away} ·{' '}
                      {match.h2h.last.winner === 'draw' ? 'Draw' : `${match.h2h.last.winner} won`}
                    </p>
                  )}
                  {!!match.h2h.meetings?.length && (
                    <ul className="text-xs space-y-1 tabular-nums">
                      {match.h2h.meetings.map((g, i) => (
                        <li key={i} className="flex justify-between gap-2">
                          <span className="text-muted-foreground">{g.date}</span>
                          <span>{g.home} <b>{g.score}</b> {g.away}</span>
                        </li>
                      ))}
                    </ul>
                  )}
                  <H2HBar
                    home={match.h2h.home}
                    draw={match.h2h.draw}
                    away={match.h2h.away}
                    homeTeam={match.homeTeam}
                    awayTeam={match.awayTeam}
                  />
                  <div className={cn('grid gap-2 text-center', hasDraw ? 'grid-cols-3' : 'grid-cols-2')}>
                    <StatBox label={match.homeTeam} value={
                      <span className="text-2xl font-bold text-emerald-600">{match.h2h.home}</span>
                    } />
                    {hasDraw && (
                      <StatBox label="Draws" value={
                        <span className="text-2xl font-bold text-amber-600">{match.h2h.draw}</span>
                      } />
                    )}
                    <StatBox label={match.awayTeam} value={
                      <span className="text-2xl font-bold text-rose-600">{match.h2h.away}</span>
                    } />
                  </div>
                </div>
              ) : (
                <EmptyState text="No head-to-head data available." />
              )}
            </TabsContent>

            {/* ── Team history tab: stored results per team, fetched only while open + selected ── */}
            <TabsContent value="teams" className="mt-4">
              {open && (
                <TeamHistoryPanel sport={match.sport} homeTeam={match.homeTeam} awayTeam={match.awayTeam} />
              )}
            </TabsContent>

            {/* ── AI Analysis tab ── */}
            <TabsContent value="ai" className="mt-4">
              {match.aiPrediction ? (
                <AIPredictionPanel
                  prediction={match.aiPrediction}
                  homeTeam={match.homeTeam}
                  awayTeam={match.awayTeam}
                  sport={match.sport}
                />
              ) : match.gemini ? (
                <div className="rounded-xl border bg-card p-4 space-y-4">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2 text-sm font-medium">
                      <Brain className="h-4 w-4 text-violet-500" /> Gemini AI Analysis
                    </div>
                    <RecommendationBadge recommendation={match.gemini.recommendation} size="md" />
                  </div>

                  {match.gemini.prediction && (
                    <div className="flex items-center gap-3 rounded-lg bg-violet-500/5 border border-violet-500/10 p-3">
                      <span className="text-sm text-muted-foreground">Prediction:</span>
                      <Badge className="bg-violet-500 text-white">{match.gemini.prediction}</Badge>
                      {match.gemini.confidence && (
                        <RadialProgress value={match.gemini.confidence} size={36} strokeWidth={3} color="#8b5cf6" />
                      )}
                    </div>
                  )}

                  {match.gemini.reasoning && (
                    <div className="space-y-2">
                      <span className="text-xs text-muted-foreground font-medium">Analysis</span>
                      <div className="bg-muted/50 rounded-lg p-3 text-sm leading-relaxed whitespace-pre-line">
                        {match.gemini.reasoning}
                      </div>
                      {match.gemini.reasoningLocked && (
                        <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-dashed border-primary/40 bg-primary/[0.04] px-3 py-2 text-xs">
                          <span className="flex items-center gap-1.5 text-muted-foreground">
                            <Lock className="h-3.5 w-3.5 text-primary shrink-0" />
                            Full AI Decision Manager reasoning &amp; trap-risk analysis is available in PicklyPro Pass.
                          </span>
                          <Button asChild size="sm" className="h-7 gap-1 px-2.5 text-[11px]">
                            <Link href="/pricing">
                              <Crown className="h-3 w-3" /> Unlock Pro
                            </Link>
                          </Button>
                        </div>
                      )}
                    </div>
                  )}
                </div>
              ) : match.scoring ? (
                <div className="rounded-xl border bg-card p-4 space-y-4">
                  <div className="flex items-center gap-2 text-sm font-medium">
                    <Brain className="h-4 w-4 text-violet-500" /> Scoring Engine Analysis
                  </div>
                  <div className="flex items-center gap-3 rounded-lg bg-violet-500/5 border border-violet-500/10 p-3">
                    <span className="text-sm text-muted-foreground">Pick:</span>
                    <Badge className="bg-violet-500 text-white">{scoringPickLabel}</Badge>
                    <RadialProgress value={num(match.scoring.confidence)} size={36} strokeWidth={3} color="#8b5cf6" />
                  </div>
                  <div className="grid grid-cols-3 gap-3 text-center">
                    <div className="rounded-lg bg-muted/40 p-2.5">
                      <p className="text-[10px] text-muted-foreground mb-1">EV</p>
                      <p className={cn('text-lg font-bold tabular-nums', !hasRealEv ? 'text-muted-foreground' : num(match.scoring.ev) > 0 ? 'text-emerald-600' : 'text-rose-600')}>
                        {hasRealEv ? `${num(match.scoring.ev) > 0 ? '+' : ''}${num(match.scoring.ev).toFixed(3)}` : '-'}
                      </p>
                    </div>
                    <div className="rounded-lg bg-muted/40 p-2.5">
                      <p className="text-[10px] text-muted-foreground mb-1">Edge</p>
                      <p className="text-lg font-bold tabular-nums">
                        {hasRealEv ? `${num(match.scoring.edge) > 0 ? '+' : ''}${num(match.scoring.edge).toFixed(1)}%` : '-'}
                      </p>
                    </div>
                    <div className="rounded-lg bg-muted/40 p-2.5">
                      <p className="text-[10px] text-muted-foreground mb-1">Kelly</p>
                      <p className="text-lg font-bold tabular-nums">{num(match.scoring.kelly).toFixed(1)}%</p>
                    </div>
                  </div>
                </div>
              ) : (
                <EmptyState text="No AI analysis available for this match." />
              )}
            </TabsContent>

            {/* ── Weather tab ── */}
            <TabsContent value="weather" className="mt-4">
              {weather ? (
                <div className="rounded-xl border bg-card p-4 space-y-4">
                  <div className="flex items-center gap-2 text-sm font-medium">
                    <CloudSun className="h-4 w-4 text-sky-500" /> Match Day Weather
                  </div>
                  <p className="text-xs text-muted-foreground">
                    {weather.city} &middot; {weather.date} &middot; {weather.description}
                  </p>
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                    <div className="rounded-lg bg-muted/40 p-3 text-center">
                      <Thermometer className="h-4 w-4 mx-auto mb-1 text-orange-500" />
                      <p className="text-lg font-bold tabular-nums">
                        {weather.tempMax != null ? `${weather.tempMax}°` : '-'}
                      </p>
                      <p className="text-[10px] text-muted-foreground">Max temp</p>
                    </div>
                    <div className="rounded-lg bg-muted/40 p-3 text-center">
                      <Thermometer className="h-4 w-4 mx-auto mb-1 text-blue-500" />
                      <p className="text-lg font-bold tabular-nums">
                        {weather.tempMin != null ? `${weather.tempMin}°` : '-'}
                      </p>
                      <p className="text-[10px] text-muted-foreground">Min temp</p>
                    </div>
                    <div className="rounded-lg bg-muted/40 p-3 text-center">
                      <Wind className="h-4 w-4 mx-auto mb-1 text-teal-500" />
                      <p className="text-lg font-bold tabular-nums">
                        {weather.windSpeed != null ? `${weather.windSpeed}` : '-'}
                      </p>
                      <p className="text-[10px] text-muted-foreground">Wind km/h</p>
                    </div>
                    <div className="rounded-lg bg-muted/40 p-3 text-center">
                      <Droplets className="h-4 w-4 mx-auto mb-1 text-blue-400" />
                      <p className="text-lg font-bold tabular-nums">
                        {weather.precipitation != null ? `${weather.precipitation}mm` : '-'}
                      </p>
                      <p className="text-[10px] text-muted-foreground">Rain</p>
                    </div>
                  </div>
                  {weather.precipitation != null && weather.precipitation > 5 && (
                    <div className="flex items-center gap-2 rounded-lg bg-blue-500/10 border border-blue-500/20 p-2.5">
                      <Droplets className="h-4 w-4 text-blue-500" />
                      <span className="text-xs font-medium text-blue-700 dark:text-blue-400">
                        Significant rain expected, may affect match conditions
                      </span>
                    </div>
                  )}
                  {weather.windSpeed != null && weather.windSpeed > 40 && (
                    <div className="flex items-center gap-2 rounded-lg bg-amber-500/10 border border-amber-500/20 p-2.5">
                      <Wind className="h-4 w-4 text-amber-500" />
                      <span className="text-xs font-medium text-amber-700 dark:text-amber-400">
                        Strong winds may influence long balls and set pieces
                      </span>
                    </div>
                  )}
                </div>
              ) : (
                <EmptyState text="Weather data not available for this location." />
              )}
            </TabsContent>
            {/* ── Live tab: dynamic win probability, stats & key match events ── */}
            {showLiveTab && (
              <TabsContent value="live" className="mt-4">
                {open && <LiveMatchPanel match={match} liveScore={liveScore} enabled={open && !match.locked} />}
              </TabsContent>
            )}
            {/* ── Table tab: strictly separated league vs cup standings ── */}
            {showTableTab && (
              <TabsContent value="table" className="mt-4">
                {open && <MatchStandingsPanel match={match} enabled={open && !match.locked} />}
              </TabsContent>
            )}
            {/* ── Match Centre tab: official SofaScore embeds, mounted only while open + selected ── */}
            <TabsContent value="centre" className="mt-4">
              {open && (
                <SofascoreWidgets
                  eventId={match.sofascoreEventId}
                  sport={match.sport}
                  homeTeam={match.homeTeam}
                  awayTeam={match.awayTeam}
                  status={liveScore?.status}
                  date={match.date}
                  time={match.time}
                />
              )}
            </TabsContent>
          </Tabs>
        </div>
      </DialogContent>
    </Dialog>
  )
}

// ── Helpers ──

/** Coerce possibly-null/undefined/NaN numeric API values to a safe number. */
function num(v: number | null | undefined, fallback = 0): number {
  return typeof v === 'number' && Number.isFinite(v) ? v : fallback
}

// ── Helper components ──

function StatBox({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="rounded-lg bg-muted/40 p-2.5 text-center">
      <p className="text-[10px] text-muted-foreground mb-1 truncate">{label}</p>
      <div>{value}</div>
    </div>
  )
}

function OddsBox({ label, value, highlighted }: { label: string; value: number | null; highlighted?: boolean }) {
  const { fmtOdds } = useOddsFormat()
  return (
    <div className={cn(
      'text-center rounded-lg border p-3 transition-colors',
      highlighted && 'border-primary/40 bg-primary/5',
    )}>
      <p className="text-[10px] text-muted-foreground mb-1">{label}</p>
      <p className="text-xl font-bold tabular-nums">{fmtOdds(value)}</p>
    </div>
  )
}

function EmptyState({ text }: { text: string }) {
  return (
    <p className="text-sm text-muted-foreground text-center py-8">{text}</p>
  )
}
