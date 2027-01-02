// ============================================================================
// MatchDetailView – Full-page responsive match view (stats, lineups, tables, AI)
// ============================================================================
'use client'

import Link from 'next/link'
import {
  Activity, ArrowLeft, BarChart3, Bell, BellRing, Bookmark, Brain, CloudSun,
  Crown, Droplets, History, Lock, Radio, Target, Thermometer, TrendingUp,
  Trophy, Users, Wind, Zap,
} from 'lucide-react'
import { toast } from 'sonner'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { cn } from '@/lib/utils'
import { PREDICTION_COLORS, PREDICTION_LABELS, SHOW_FAN_VOTE, getSportConfig } from '@/lib/constants'
import { SportIcon } from '@/components/shared/SportIcon'
import { LocalTime } from '@/components/shared/LocalTime'
import { formatPct, formatVotes } from '@/lib/format'
import { useOddsFormat } from '@/store/oddsFormatStore'
import { normalizeOutcome } from '@/lib/probability'
import { useWatchlistStore, watchlistKey } from '@/store/watchlistStore'
import { useLiveWatchStore } from '@/store/liveWatchStore'
import { AddToPicksButton } from '@/components/shared/AddToPicksButton'
import { SafeBoundary } from '@/components/shared/SafeBoundary'
import { useWeather } from '@/hooks/useMatches'
import { RadialProgress } from '@/components/charts/RadialProgress'
import { H2HBar } from '@/components/charts/H2HBar'
import { MatchComments } from './MatchComments'
import { RecommendationBadge } from './RecommendationBadge'
import { MatchHeaderHero } from './MatchHeaderHero'
import { GradeBadge } from './GradeBadge'
import { AIPredictionPanel } from './AIPredictionPanel'
import { SofascoreWidgets } from './SofascoreWidgets'
import { TeamHistoryPanel } from './TeamHistoryPanel'
import { MatchStandingsPanel } from './MatchStandingsPanel'
import { LiveMatchPanel } from './LiveMatchPanel'
import { OddsMoveLine, TeamNewsLine, TeamNewsPanel } from './PickSignals'
import { OddsCompareTable } from './OddsCompareTable'
import { SportFactorsCard } from './SportFactorsCard'
import type { LiveScore, Match } from '@/lib/types'

const OUTDOOR_SPORTS = new Set(['football', 'baseball', 'rugby'])
const INDIVIDUAL_STANDINGS_SPORTS = new Set(['tennis', 'table_tennis', 'badminton', 'darts', 'snooker', 'mma', 'boxing'])

const NON_CITY_CLUB_WORDS = new Set([
  'al', 'el', 'nasr', 'fc', 'sc', 'cf', 'ac', 'as', 'fk', 'sk', 'nk', 'ks', 'ok',
  'club', 'united', 'city', 'town', 'sporting', 'real', 'inter', 'athletic',
  'atletico', 'dynamo', 'dinamo', 'lokomotiv', 'spartak', 'youth', 'reserves',
  'u19', 'u20', 'u21', 'u23', 'ii', 'iii', 'women', 'ladies',
  'shorta', 'ittihad', 'ahly', 'ahli', 'hilal', 'zamalek', 'shabab', 'wahda',
  'ain', 'jaish', 'olympic', 'rovers', 'wanderers', 'rangers', 'hotspur',
  'albion', 'athletics', 'forest', 'county', 'palace', 'villa', 'argyle',
  'police', 'army', 'defence', 'defense', 'stars', 'eagles', 'lions', 'tigers',
  'warriors', 'wolves', 'bulls', 'bears', 'hawks', 'sharks', 'kings', 'queens',
])

const NON_CITY_PREFIXES = /^(?:al|el|fc|sc|cf|ac|as|fk|sk|nk|ks|cd|ud|sd|ca|cs)\s+/i

function guessOutdoorCity(match: Match | null): string {
  if (!match || !OUTDOOR_SPORTS.has(match.sport)) return ''
  const raw = match.homeTeam?.trim() ?? ''
  // Avoid mis-parsing Arabic/club names like "Al Shorta" or "FC Rangers" as cities
  if (NON_CITY_PREFIXES.test(raw)) {
    const tokens = raw.split(/\s+/)
    if (tokens.length <= 2) return ''
  }
  const candidate = raw.split(/\s+/).pop() ?? ''
  const low = candidate.toLowerCase().replace(/[^a-z]/g, '')
  if (candidate.length < 3 || candidate.endsWith('.') || !low || NON_CITY_CLUB_WORDS.has(low)) return ''
  return candidate
}

function MatchWeatherTab({ match }: { match: Match }) {
  const weatherCity = guessOutdoorCity(match)
  const { data: weather } = useWeather(weatherCity, match.date)
  if (!weather) {
    return <EmptyState text="Weather data not available for this location." />
  }
  return (
    <div className="rounded-xl border bg-card p-3 sm:p-4 space-y-4">
      <div className="flex items-center gap-2 text-sm font-medium">
        <CloudSun className="h-4 w-4 text-sky-500" /> Match Day Weather
      </div>
      <p className="text-xs text-muted-foreground">
        {weather.city} &middot; {weather.date} &middot; {weather.description}
      </p>
      <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
        <div className="rounded-lg bg-muted/40 p-3 text-center">
          <Thermometer className="h-4 w-4 mx-auto mb-1 text-orange-500" />
          <p className="text-lg font-bold tabular-nums">{weather.tempMax != null ? `${weather.tempMax}°` : '-'}</p>
          <p className="text-[10px] text-muted-foreground">Max temp</p>
        </div>
        <div className="rounded-lg bg-muted/40 p-3 text-center">
          <Thermometer className="h-4 w-4 mx-auto mb-1 text-blue-500" />
          <p className="text-lg font-bold tabular-nums">{weather.tempMin != null ? `${weather.tempMin}°` : '-'}</p>
          <p className="text-[10px] text-muted-foreground">Min temp</p>
        </div>
        <div className="rounded-lg bg-muted/40 p-3 text-center">
          <Wind className="h-4 w-4 mx-auto mb-1 text-teal-500" />
          <p className="text-lg font-bold tabular-nums">{weather.windSpeed != null ? `${weather.windSpeed}` : '-'}</p>
          <p className="text-[10px] text-muted-foreground">Wind km/h</p>
        </div>
        <div className="rounded-lg bg-muted/40 p-3 text-center">
          <Droplets className="h-4 w-4 mx-auto mb-1 text-blue-400" />
          <p className="text-lg font-bold tabular-nums">{weather.precipitation != null ? `${weather.precipitation}mm` : '-'}</p>
          <p className="text-[10px] text-muted-foreground">Rain</p>
        </div>
      </div>
    </div>
  )
}

interface Props {
  match: Match
  liveScore?: LiveScore | null
  initialTab?: string | null
  backLabel: string
  onBack: () => void
  inDialog?: boolean
}

export function MatchDetailView({
  match,
  liveScore,
  initialTab,
  backLabel,
  onBack,
  inDialog = false,
}: Props) {
  const isOutdoor = OUTDOOR_SPORTS.has(match.sport) && Boolean(guessOutdoorCity(match))

  const wKey = !match.locked ? watchlistKey(match.sport, match.date, match.homeTeam, match.awayTeam) : ''
  const isSaved = useWatchlistStore((s) => Boolean(wKey) && s.items.some((i) => i.key === wKey))
  const toggleWatchlist = useWatchlistStore((s) => s.toggle)

  const liveEventId = match.eventId || liveScore?.eventId || ''
  const isLiveWatched = useLiveWatchStore((s) => Boolean(liveEventId) && s.watchedIds.includes(liveEventId))
  const toggleLiveWatch = useLiveWatchStore((s) => s.toggleWatch)

  const leagueHeader = [match.league ?? getSportConfig(match.sport).name, match.country]
    .filter((v, i, arr) => Boolean(v) && (i === 0 || !String(arr[0]).toLowerCase().includes(String(v).toLowerCase())))
    .join(' · ')

  const backBar = !inDialog && (
    <div className="sticky top-14 z-20 -mx-3 flex flex-wrap items-center gap-2 border-b bg-background/95 px-3 py-2 backdrop-blur sm:-mx-4 sm:px-4">
      <Button
        type="button"
        variant="outline"
        size="sm"
        onClick={onBack}
        className="h-8 shrink-0 gap-1.5 whitespace-nowrap px-2.5 text-xs font-semibold"
      >
        <ArrowLeft className="h-3.5 w-3.5" />
        {backLabel}
      </Button>
      <div className="flex min-w-0 flex-1 items-center gap-1.5">
        <SportIcon sport={match.sport} colored className="h-4 w-4 shrink-0" />
        <span className="truncate text-xs text-muted-foreground">{leagueHeader}</span>
        <GradeBadge grade={match.predictionGrade} className="shrink-0" />
      </div>
      {!match.locked && (
        <div className="ml-auto flex shrink-0 items-center gap-1.5">
          {liveEventId && (liveScore?.status === 'live' || liveScore?.status === 'halftime') && (
            <Button
              type="button"
              variant={isLiveWatched ? 'secondary' : 'outline'}
              size="sm"
              className={cn(
                'h-8 shrink-0 gap-1 whitespace-nowrap px-2.5 text-xs',
                isLiveWatched && 'border-amber-500/40 bg-amber-500/15 text-amber-700 dark:text-amber-300',
              )}
              onClick={() => {
                const added = toggleLiveWatch(liveEventId)
                toast(added ? `Watching ${match.homeTeam} vs ${match.awayTeam} LIVE` : 'Removed from Live Watch')
              }}
            >
              {isLiveWatched ? <BellRing className="h-3.5 w-3.5" /> : <Bell className="h-3.5 w-3.5" />}
              <span className="hidden sm:inline">{isLiveWatched ? 'Watching' : 'Live alerts'}</span>
            </Button>
          )}
          <Button
            type="button"
            variant={isSaved ? 'secondary' : 'outline'}
            size="sm"
            className="h-8 shrink-0 gap-1 whitespace-nowrap px-2.5 text-xs"
            onClick={() => {
              const scoringPickNorm = normalizeOutcome(match.scoring?.pick)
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
            <span className="hidden sm:inline">{isSaved ? 'Saved' : 'Watch'}</span>
          </Button>
        </div>
      )}
    </div>
  )

  if (match.locked) {
    return (
      <div className={cn('min-w-0 space-y-4', !inDialog && 'mx-auto max-w-4xl px-3 pb-10 sm:px-4')}>
        {backBar}
        <div className="rounded-xl border border-border/70 bg-muted/20 p-4 sm:p-6">
          <div className="flex items-center justify-between gap-2 text-xs text-muted-foreground">
            <span>Kick-off</span>
            <LocalTime date={match.date} time={match.time} className="font-semibold text-foreground" />
          </div>
          <div className="mt-4 space-y-2.5 select-none" aria-hidden="true">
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

        <div className="rounded-xl border border-amber-500/40 bg-gradient-to-br from-amber-500/10 to-yellow-500/5 p-5 space-y-3">
          <div className="flex items-center gap-2 text-sm font-semibold">
            <Crown className="h-4 w-4 text-amber-500" />
            Grade A event hidden
          </div>
          <p className="text-xs leading-relaxed text-muted-foreground sm:text-sm">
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
      </div>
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
  const showNewsTab = Boolean(match.teamNews || match.squadAnalysis?.hasData)
  const showTableTab = !INDIVIDUAL_STANDINGS_SPORTS.has(match.sport)
  const isLiveNow = liveScore?.status === 'live' || liveScore?.status === 'halftime'
  const showLiveTab = Boolean(liveEventId) && (isLiveNow || liveScore?.status === 'finished' || initialTab === 'live')
  const showCentreTab = Boolean(match.sofascoreEventId || liveScore)

  const defaultTab = showLiveTab && (initialTab === 'live' || isLiveNow) ? 'live' : 'predictions'

  return (
    <div className={cn('min-w-0 space-y-4', !inDialog && 'mx-auto max-w-5xl px-3 pb-10 sm:px-4')}>
      {backBar}

      {/* Match hero card */}
      <div className={cn('rounded-xl border bg-card p-3 sm:p-5', inDialog && 'rounded-none border-0 border-b')}>
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
          <div className="flex min-w-0 items-center gap-1.5 text-xs text-muted-foreground">
            {inDialog && (
              <>
                <SportIcon sport={match.sport} colored className="h-4 w-4 shrink-0" />
                <span className="truncate">{leagueHeader}</span>
                <GradeBadge grade={match.predictionGrade} className="shrink-0" />
              </>
            )}
          </div>
          {typeof selectedOdds === 'number' && selectedOdds > 1 && (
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
        </div>
        <MatchHeaderHero match={match} conf={conf} liveScore={liveScore} />
      </div>

      {/* Tabs */}
      <div className={cn(inDialog && 'px-4 pb-5')}>
        <Tabs key={`${match.id}-${defaultTab}`} defaultValue={defaultTab} className="min-w-0">
          <TabsList className="flex h-auto w-full flex-nowrap justify-start gap-1 overflow-x-auto rounded-xl border bg-muted/30 p-1 scrollbar-none">
            {showLiveTab && (
              <TabsTrigger value="live" className="h-8 shrink-0 flex-none whitespace-nowrap gap-1.5 px-3 text-xs">
                <Activity className={cn('h-3.5 w-3.5', isLiveNow && 'text-red-500 animate-pulse')} /> Live
              </TabsTrigger>
            )}
            <TabsTrigger value="predictions" className="h-8 shrink-0 flex-none whitespace-nowrap gap-1.5 px-3 text-xs">
              <Target className="h-3.5 w-3.5" /> Predict
            </TabsTrigger>
            <TabsTrigger value="odds" className="h-8 shrink-0 flex-none whitespace-nowrap gap-1.5 px-3 text-xs">
              <TrendingUp className="h-3.5 w-3.5" /> Odds
            </TabsTrigger>
            <TabsTrigger value="h2h" className="h-8 shrink-0 flex-none whitespace-nowrap gap-1.5 px-3 text-xs">
              <History className="h-3.5 w-3.5" /> H2H
            </TabsTrigger>
            <TabsTrigger value="teams" className="h-8 shrink-0 flex-none whitespace-nowrap gap-1.5 px-3 text-xs">
              <Users className="h-3.5 w-3.5" /> Teams
            </TabsTrigger>
            {showTableTab && (
              <TabsTrigger value="table" className="h-8 shrink-0 flex-none whitespace-nowrap gap-1.5 px-3 text-xs">
                <Trophy className="h-3.5 w-3.5" /> Table
              </TabsTrigger>
            )}
            {showNewsTab && (
              <TabsTrigger value="news" className="h-8 shrink-0 flex-none whitespace-nowrap gap-1.5 px-3 text-xs">
                <Users className="h-3.5 w-3.5" /> Team news
              </TabsTrigger>
            )}
            <TabsTrigger value="ai" className="h-8 shrink-0 flex-none whitespace-nowrap gap-1.5 px-3 text-xs">
              <Brain className="h-3.5 w-3.5" /> AI
            </TabsTrigger>
            {isOutdoor && (
              <TabsTrigger value="weather" className="h-8 shrink-0 flex-none whitespace-nowrap gap-1.5 px-3 text-xs">
                <CloudSun className="h-3.5 w-3.5" /> Weather
              </TabsTrigger>
            )}
            {showCentreTab && (
              <TabsTrigger value="centre" className="h-8 shrink-0 flex-none whitespace-nowrap gap-1.5 px-3 text-xs">
                <Radio className="h-3.5 w-3.5" /> Match Centre
              </TabsTrigger>
            )}
          </TabsList>

          {/* ── Live tab: full live stats, shots, win prob curve, timeline & lineups ── */}
          {showLiveTab && (
            <TabsContent value="live" className="mt-4 min-w-0">
              <SafeBoundary compact fallbackTitle="Live panel unavailable">
                <LiveMatchPanel match={match} liveScore={liveScore} enabled compact={false} hideScoreboard />
              </SafeBoundary>
            </TabsContent>
          )}

          {/* ── Predictions tab ── */}
          <TabsContent value="predictions" className="mt-4 min-w-0 space-y-4">
            {isLiveNow && showLiveTab && (
              <SafeBoundary compact fallbackTitle="Live panel unavailable">
                <LiveMatchPanel match={match} liveScore={liveScore} enabled compact hideScoreboard />
              </SafeBoundary>
            )}
            {(match.oddsMove || match.teamNews) && (
              <div className="space-y-1 rounded-lg border p-2.5">
                <OddsMoveLine move={match.oddsMove} />
                {match.teamNews && <TeamNewsLine news={match.teamNews} />}
              </div>
            )}

            <div className="grid min-w-0 gap-4 lg:grid-cols-2">
              {match.forebet && (
                <div className="min-w-0 rounded-xl border bg-card p-3 sm:p-4 space-y-3">
                  <div className="flex items-center gap-2 text-sm font-medium">
                    <Target className="h-4 w-4 text-blue-500" /> Statistical prediction
                  </div>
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
                          <div className="flex justify-between gap-2 text-[10px] text-muted-foreground">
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

                  <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
                    <StatBox label="Prediction" value={
                      match.forebet.prediction ? (
                        <Badge className={cn('mt-0.5', PREDICTION_COLORS[match.forebet.prediction] ?? '')}>
                          {match.forebet.prediction}
                        </Badge>
                      ) : '-'
                    } />
                    <StatBox label="Exact Score" value={<span className="font-bold">{match.forebet.exactScore ?? '-'}</span>} />
                    <StatBox label="Over / Under" value={<span className="font-bold">{match.forebet.overUnder ?? '-'}</span>} />
                    <StatBox label="BTTS" value={<span className="font-bold">{match.forebet.btts ?? '-'}</span>} />
                  </div>
                </div>
              )}

              {match.scoring && (
                <div className="min-w-0 rounded-xl border bg-card p-3 sm:p-4 space-y-3">
                  <div className="flex items-center gap-2 text-sm font-medium">
                    <TrendingUp className="h-4 w-4 text-violet-500" /> Scoring Engine
                  </div>
                  <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
                    <StatBox label="Pick" value={
                      <Badge className="bg-violet-500 text-white mt-0.5 max-w-full" title={scoringPickLabel}>
                        <span className="truncate">{scoringPickLabel}</span>
                      </Badge>
                    } />
                    <StatBox label="Probability" value={<span className="font-bold">{formatPct(num(match.scoring.prob))}</span>} />
                    <StatBox label="Expected Value" value={
                      hasRealEv ? (
                        <span className={cn('font-bold', num(match.scoring.ev) > 0 ? 'text-emerald-600' : 'text-rose-600')}>
                          {num(match.scoring.ev) > 0 ? '+' : ''}{num(match.scoring.ev).toFixed(3)}
                        </span>
                      ) : <span className="font-bold text-muted-foreground">-</span>
                    } />
                    <StatBox label="Edge" value={
                      hasRealEv ? (
                        <span className={cn('font-bold', num(match.scoring.edge) > 0 ? 'text-emerald-600' : 'text-muted-foreground')}>
                          {num(match.scoring.edge) > 0 ? '+' : ''}{num(match.scoring.edge).toFixed(1)}%
                        </span>
                      ) : <span className="font-bold text-muted-foreground">-</span>
                    } />
                  </div>
                  <div className="grid grid-cols-2 gap-2.5">
                    <StatBox label="Kelly %" value={<span className="font-bold">{num(match.scoring.kelly).toFixed(1)}%</span>} />
                    <StatBox label="Data Quality" value={<RadialProgress value={num(match.scoring.dataQuality) * 100} size={36} strokeWidth={3} color="#8b5cf6" />} />
                  </div>
                  {match.tennis && (
                    <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground bg-muted/40 rounded-lg p-2.5">
                      {match.tennis.surface && <span>Surface: <strong>{match.tennis.surface}</strong></span>}
                      {match.tennis.rankingA != null && <span>#{match.tennis.rankingA} vs #{match.tennis.rankingB}</span>}
                      <span className="ml-auto font-mono tabular-nums">
                        A: {formatPct(num(match.tennis.probA))} · B: {formatPct(num(match.tennis.probB))}
                      </span>
                    </div>
                  )}
                </div>
              )}
            </div>

            <SafeBoundary compact fallbackTitle="Sport factors unavailable">
              <SportFactorsCard match={match} />
            </SafeBoundary>

            {SHOW_FAN_VOTE && match.sofascore?.home != null && (
              <div className="rounded-xl border bg-card p-3 sm:p-4 space-y-3">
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

            {showTableTab && (
              <div className="min-w-0 rounded-xl border bg-card p-3 sm:p-4 space-y-3">
                <div className="flex items-center gap-2 text-sm font-medium">
                  <Trophy className="h-4 w-4 text-emerald-500" /> Standings Table
                </div>
                <SafeBoundary compact fallbackTitle="Standings unavailable">
                  <MatchStandingsPanel match={match} enabled compact />
                </SafeBoundary>
              </div>
            )}

            {!match.forebet && !match.sofascore?.home && !match.scoring && !showLiveTab && (
              <EmptyState text="No predictions for this event." />
            )}

            <MatchComments matchId={match.id} />
          </TabsContent>

          {/* ── Odds tab ── */}
          <TabsContent value="odds" className="mt-4 min-w-0 space-y-4">
            {match.odds ? (
              <div className="rounded-xl border bg-card p-3 sm:p-4 space-y-4">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm font-medium">Match Odds</span>
                  {match.odds.bookmaker && (
                    <span className="truncate text-xs text-muted-foreground">{match.odds.bookmaker}</span>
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
                    <Zap className="h-4 w-4 shrink-0 text-amber-500" />
                    <span className="text-xs font-medium text-amber-700 dark:text-amber-400">
                      Value bet detected: odds may offer positive expected value
                    </span>
                  </div>
                )}
              </div>
            ) : (
              <EmptyState text="No odds data available." />
            )}
            <OddsCompareTable match={match} />
          </TabsContent>

          <TabsContent value="news" className="mt-4 min-w-0">
            <TeamNewsPanel
              news={match.teamNews}
              squadAnalysis={match.squadAnalysis}
              home={match.homeTeam}
              away={match.awayTeam}
            />
          </TabsContent>

          {/* ── H2H tab ── */}
          <TabsContent value="h2h" className="mt-4 min-w-0">
            {match.h2h ? (
              <div className="rounded-xl border bg-card p-3 sm:p-4 space-y-4">
                <span className="text-sm font-medium">Head to Head</span>
                <p className="text-sm font-semibold">{match.h2h.line || 'No previous meetings'}</p>
                {match.h2h.last && (
                  <p className="text-xs text-muted-foreground break-words">
                    Last meeting: {match.h2h.last.date} · {match.h2h.last.home} {match.h2h.last.score} {match.h2h.last.away} ·{' '}
                    {match.h2h.last.winner === 'draw' ? 'Draw' : `${match.h2h.last.winner} won`}
                  </p>
                )}
                {!!match.h2h.meetings?.length && (
                  <ul className="space-y-1.5 text-xs tabular-nums">
                    {match.h2h.meetings.map((g, i) => (
                      <li key={i} className="flex flex-wrap items-center justify-between gap-2 border-b border-border/30 pb-1 last:border-b-0">
                        <span className="shrink-0 text-muted-foreground">{g.date}</span>
                        <span className="min-w-0 text-right break-words">
                          {g.home} <b className="font-mono">{g.score}</b> {g.away}
                        </span>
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
                  <StatBox label={match.homeTeam} value={<span className="text-xl sm:text-2xl font-bold text-emerald-600">{match.h2h.home}</span>} />
                  {hasDraw && (
                    <StatBox label="Draws" value={<span className="text-xl sm:text-2xl font-bold text-amber-600">{match.h2h.draw}</span>} />
                  )}
                  <StatBox label={match.awayTeam} value={<span className="text-xl sm:text-2xl font-bold text-rose-600">{match.h2h.away}</span>} />
                </div>
              </div>
            ) : (
              <EmptyState text="No head-to-head data available." />
            )}
          </TabsContent>

          {/* ── Team history tab ── */}
          <TabsContent value="teams" className="mt-4 min-w-0">
            <SafeBoundary compact fallbackTitle="Team history unavailable">
              <TeamHistoryPanel sport={match.sport} homeTeam={match.homeTeam} awayTeam={match.awayTeam} />
            </SafeBoundary>
          </TabsContent>

          {/* ── AI Analysis tab ── */}
          <TabsContent value="ai" className="mt-4 min-w-0">
            {match.aiPrediction ? (
              <SafeBoundary compact fallbackTitle="AI breakdown unavailable">
                <AIPredictionPanel
                  prediction={match.aiPrediction}
                  homeTeam={match.homeTeam}
                  awayTeam={match.awayTeam}
                  sport={match.sport}
                />
              </SafeBoundary>
            ) : match.gemini ? (
              <div className="rounded-xl border bg-card p-3 sm:p-4 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2 text-sm font-medium">
                    <Brain className="h-4 w-4 text-violet-500" /> Gemini AI Analysis
                  </div>
                  <RecommendationBadge recommendation={match.gemini.recommendation} size="md" />
                </div>
                {match.gemini.prediction && (
                  <div className="flex flex-wrap items-center gap-3 rounded-lg bg-violet-500/5 border border-violet-500/10 p-3">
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
                    <div className="bg-muted/50 rounded-lg p-3 text-sm leading-relaxed whitespace-pre-line break-words">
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
              <div className="rounded-xl border bg-card p-3 sm:p-4 space-y-4">
                <div className="flex items-center gap-2 text-sm font-medium">
                  <Brain className="h-4 w-4 text-violet-500" /> Scoring Engine Analysis
                </div>
                <div className="flex flex-wrap items-center gap-3 rounded-lg bg-violet-500/5 border border-violet-500/10 p-3">
                  <span className="text-sm text-muted-foreground">Pick:</span>
                  <Badge className="bg-violet-500 text-white">{scoringPickLabel}</Badge>
                  <RadialProgress value={num(match.scoring.confidence)} size={36} strokeWidth={3} color="#8b5cf6" />
                </div>
                <div className="grid grid-cols-3 gap-2 sm:gap-3 text-center">
                  <div className="rounded-lg bg-muted/40 p-2.5">
                    <p className="text-[10px] text-muted-foreground mb-1">EV</p>
                    <p className={cn('text-base sm:text-lg font-bold tabular-nums', !hasRealEv ? 'text-muted-foreground' : num(match.scoring.ev) > 0 ? 'text-emerald-600' : 'text-rose-600')}>
                      {hasRealEv ? `${num(match.scoring.ev) > 0 ? '+' : ''}${num(match.scoring.ev).toFixed(3)}` : '-'}
                    </p>
                  </div>
                  <div className="rounded-lg bg-muted/40 p-2.5">
                    <p className="text-[10px] text-muted-foreground mb-1">Edge</p>
                    <p className="text-base sm:text-lg font-bold tabular-nums">
                      {hasRealEv ? `${num(match.scoring.edge) > 0 ? '+' : ''}${num(match.scoring.edge).toFixed(1)}%` : '-'}
                    </p>
                  </div>
                  <div className="rounded-lg bg-muted/40 p-2.5">
                    <p className="text-[10px] text-muted-foreground mb-1">Kelly</p>
                    <p className="text-base sm:text-lg font-bold tabular-nums">{num(match.scoring.kelly).toFixed(1)}%</p>
                  </div>
                </div>
              </div>
            ) : (
              <EmptyState text="No AI analysis available for this match." />
            )}
          </TabsContent>

          {/* ── Weather tab (fetched lazily only when tab is opened) ── */}
          <TabsContent value="weather" className="mt-4 min-w-0">
            <MatchWeatherTab match={match} />
          </TabsContent>

          {/* ── Table tab ── */}
          {showTableTab && (
            <TabsContent value="table" className="mt-4 min-w-0">
              <SafeBoundary compact fallbackTitle="Standings unavailable">
                <MatchStandingsPanel match={match} enabled />
              </SafeBoundary>
            </TabsContent>
          )}

          {/* ── Match Centre tab ── */}
          {showCentreTab && (
            <TabsContent value="centre" className="mt-4 min-w-0">
              <SofascoreWidgets
                eventId={match.sofascoreEventId}
                sport={match.sport}
                homeTeam={match.homeTeam}
                awayTeam={match.awayTeam}
                status={liveScore?.status}
                date={match.date}
                time={match.time}
              />
            </TabsContent>
          )}
        </Tabs>
      </div>
    </div>
  )
}

function num(v: number | null | undefined, fallback = 0): number {
  return typeof v === 'number' && Number.isFinite(v) ? v : fallback
}

function StatBox({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="min-w-0 rounded-lg bg-muted/40 p-2.5 text-center">
      <p className="text-[10px] text-muted-foreground mb-1 truncate">{label}</p>
      <div className="min-w-0">{value}</div>
    </div>
  )
}

function OddsBox({ label, value, highlighted }: { label: string; value: number | null; highlighted?: boolean }) {
  const { fmtOdds } = useOddsFormat()
  return (
    <div className={cn(
      'min-w-0 text-center rounded-lg border p-2.5 sm:p-3 transition-colors',
      highlighted && 'border-primary/40 bg-primary/5',
    )}>
      <p className="text-[10px] text-muted-foreground mb-1 truncate">{label}</p>
      <p className="text-lg sm:text-xl font-bold tabular-nums">{fmtOdds(value)}</p>
    </div>
  )
}

function EmptyState({ text }: { text: string }) {
  return <p className="text-sm text-muted-foreground text-center py-8">{text}</p>
}
