// ============================================================================
// LiveMatchPanel – High-contrast broadcast scoreboard, PicklyPro pick tracker,
// key stats cards, gradient SVG probability curve, visual timeline & lineups
// ============================================================================
'use client'

import { useState } from 'react'
import Link from 'next/link'
import {
  Activity, BarChart3, Bell, BellRing, CheckCircle2, Clock, Crown, Flame,
  ListOrdered, Loader2, Lock, MinusCircle, Radio, Target, Users, XCircle,
} from 'lucide-react'
import { toast } from 'sonner'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { formatPct } from '@/lib/format'
import { normalizeOutcome } from '@/lib/probability'
import { useOddsFormat } from '@/store/oddsFormatStore'
import { useLiveMatchDetail } from '@/hooks/useMatches'
import { useLiveWatchStore } from '@/store/liveWatchStore'
import { EntityAvatar } from './SideAvatar'
import { GradeBadge } from './GradeBadge'
import type {
  LiveLineupPlayer,
  LiveLineups,
  LiveMatchEvent,
  LiveProbPoint,
  LiveScore,
  LiveStatRow,
  Match,
} from '@/lib/types'

const TEAM_LINEUP_SPORTS = new Set([
  'football', 'basketball', 'hockey', 'baseball', 'handball', 'volleyball', 'rugby',
])

const KEY_STAT_PRIORITY: Record<string, string[]> = {
  football: ['total shots', 'shots on target', 'ball possession', 'corner kicks', 'expected goals (xg)'],
  basketball: ['field goals %', '3-point field goals made', 'rebounds', 'assists', 'turnovers'],
  hockey: ['shots on goal', 'goalkeeper saves', 'power-play goals', 'blocked shots', 'penalties'],
  handball: ['shots on target', 'goalkeeper saves', '7m goals', 'penalties'],
}

function pickKeyStats(sport: string, stats: LiveStatRow[]): LiveStatRow[] {
  if (stats.length === 0) return []
  const prefs = KEY_STAT_PRIORITY[sport] ?? ['total shots', 'shots on target', 'ball possession', 'corner kicks']
  const picked: LiveStatRow[] = []
  const used = new Set<string>()
  for (const needle of prefs) {
    const found = stats.find((s) => s.name.toLowerCase().includes(needle) && !used.has(s.name.toLowerCase()))
    if (found) {
      picked.push(found)
      used.add(found.name.toLowerCase())
    }
    if (picked.length >= 4) break
  }
  if (picked.length === 0) return stats.slice(0, 4)
  return picked
}

function fmtDelta(v: number): string {
  if (!Number.isFinite(v) || Math.abs(v) < 0.05) return '0.0%'
  return `${v > 0 ? '+' : ''}${v.toFixed(1)}%`
}

function eventLabel(type: LiveMatchEvent['type']): string {
  switch (type) {
    case 'goal':
      return 'GOAL'
    case 'penalty':
      return 'PEN'
    case 'own_goal':
      return 'OG'
    case 'red_card':
      return 'RED'
    case 'yellow_card':
      return 'YC'
    case 'substitution':
      return 'SUB'
    default:
      return type
  }
}

function formatSourceLabel(src: string): string {
  switch (String(src || '').toLowerCase()) {
    case 'livesport':
      return 'Livesport'
    case 'espn':
      return 'ESPN'
    case 'nhl':
      return 'NHL Official'
    case 'mlb':
      return 'MLB Official'
    default:
      return src
  }
}

function pickStatusMeta(status?: LiveScore['pickStatus']) {
  switch (status) {
    case 'winning':
      return {
        label: 'LEADING',
        cls: 'border-emerald-500/45 bg-emerald-500/20 text-emerald-700 dark:text-emerald-300',
        Icon: CheckCircle2,
      }
    case 'won':
      return {
        label: 'WON',
        cls: 'border-emerald-500/50 bg-emerald-600 text-white',
        Icon: CheckCircle2,
      }
    case 'drawing':
      return {
        label: 'LEVEL',
        cls: 'border-amber-500/45 bg-amber-500/20 text-amber-800 dark:text-amber-300',
        Icon: MinusCircle,
      }
    case 'losing':
      return {
        label: 'TRAILING',
        cls: 'border-rose-500/45 bg-rose-500/20 text-rose-700 dark:text-rose-300',
        Icon: XCircle,
      }
    case 'lost':
      return {
        label: 'LOST',
        cls: 'border-rose-500/50 bg-rose-600 text-white',
        Icon: XCircle,
      }
    default:
      return null
  }
}

function StatComparisonBar({ stat }: { stat: LiveStatRow }) {
  const h = stat.homeNum ?? 0
  const a = stat.awayNum ?? 0
  const sum = h + a
  const homePct = sum > 0 ? Math.max(6, Math.min(94, (h / sum) * 100)) : 50
  const homeLeads = h > a
  const awayLeads = a > h

  return (
    <div className="space-y-1.5 py-2 first:pt-0 last:pb-0">
      <div className="flex items-center justify-between gap-2 text-xs sm:text-[13px] tabular-nums">
        <span className={cn(
          'shrink-0 min-w-[2.5rem] font-mono font-extrabold',
          homeLeads ? 'text-emerald-600 dark:text-emerald-400' : 'text-foreground/80',
        )}>
          {stat.home || '0'}
        </span>
        <span className="min-w-0 truncate text-center text-[11px] font-medium text-muted-foreground sm:text-xs">
          {stat.name}
        </span>
        <span className={cn(
          'shrink-0 min-w-[2.5rem] text-right font-mono font-extrabold',
          awayLeads ? 'text-sky-600 dark:text-sky-400' : 'text-foreground/80',
        )}>
          {stat.away || '0'}
        </span>
      </div>
      <div className="flex h-2.5 w-full overflow-hidden rounded-full bg-muted/80">
        <div
          className={cn(
            'h-full transition-all duration-300',
            homeLeads ? 'bg-emerald-500' : 'bg-emerald-500/55',
          )}
          style={{ width: `${homePct}%` }}
        />
        <div className="w-[2px] shrink-0 bg-background" />
        <div
          className={cn(
            'h-full transition-all duration-300',
            awayLeads ? 'bg-sky-500' : 'bg-sky-500/55',
          )}
          style={{ width: `${100 - homePct}%` }}
        />
      </div>
    </div>
  )
}

function LiveProbChart({ points, homeTeam, awayTeam }: { points: LiveProbPoint[]; homeTeam: string; awayTeam: string }) {
  if (points.length < 2) return null
  const w = 360
  const h = 104
  const padX = 8
  const padY = 10
  const xStep = (w - 2 * padX) / (points.length - 1)
  const yFor = (val: number) => padY + ((100 - Math.max(0, Math.min(100, val))) / 100) * (h - 2 * padY)
  const pathFor = (vals: number[]) =>
    vals.map((v, i) => `${i === 0 ? 'M' : 'L'} ${(padX + i * xStep).toFixed(1)} ${yFor(v).toFixed(1)}`).join(' ')
  const areaFor = (vals: number[]) => {
    const base = yFor(0).toFixed(1)
    const lastX = (padX + (vals.length - 1) * xStep).toFixed(1)
    return `${pathFor(vals)} L ${lastX} ${base} L ${padX} ${base} Z`
  }

  return (
    <div className="space-y-2 rounded-xl border bg-background/80 p-3">
      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
        <span className="font-semibold text-foreground">Win Probability Shift</span>
        <span className="flex min-w-0 items-center gap-3 text-[11px] font-medium">
          <span className="inline-flex min-w-0 items-center gap-1.5 text-emerald-700 dark:text-emerald-300">
            <span className="h-2 w-2 shrink-0 rounded-full bg-emerald-500" />
            <span className="max-w-[110px] truncate">{homeTeam}</span>
          </span>
          <span className="inline-flex min-w-0 items-center gap-1.5 text-sky-700 dark:text-sky-300">
            <span className="h-2 w-2 shrink-0 rounded-full bg-sky-500" />
            <span className="max-w-[110px] truncate">{awayTeam}</span>
          </span>
        </span>
      </div>
      <svg viewBox={`0 0 ${w} ${h}`} className="h-24 w-full overflow-visible" role="img" aria-label="Live win probability chart">
        <defs>
          <linearGradient id="liveProbHomeGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#10b981" stopOpacity="0.28" />
            <stop offset="100%" stopColor="#10b981" stopOpacity="0.02" />
          </linearGradient>
          <linearGradient id="liveProbAwayGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#0ea5e9" stopOpacity="0.22" />
            <stop offset="100%" stopColor="#0ea5e9" stopOpacity="0.02" />
          </linearGradient>
        </defs>
        <line x1={padX} y1={yFor(75)} x2={w - padX} y2={yFor(75)} stroke="currentColor" strokeOpacity="0.09" strokeDasharray="3 3" />
        <line x1={padX} y1={yFor(50)} x2={w - padX} y2={yFor(50)} stroke="currentColor" strokeOpacity="0.24" strokeDasharray="4 3" />
        <line x1={padX} y1={yFor(25)} x2={w - padX} y2={yFor(25)} stroke="currentColor" strokeOpacity="0.09" strokeDasharray="3 3" />
        <path d={areaFor(points.map((p) => p.home))} fill="url(#liveProbHomeGrad)" />
        <path d={areaFor(points.map((p) => p.away))} fill="url(#liveProbAwayGrad)" />
        <path d={pathFor(points.map((p) => p.home))} fill="none" stroke="#10b981" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
        <path d={pathFor(points.map((p) => p.away))} fill="none" stroke="#0ea5e9" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
      <div className="flex justify-between text-[10px] font-mono font-medium text-muted-foreground tabular-nums">
        <span>{points[0].minute || points[0].ts}</span>
        <span>50% balance</span>
        <span>{points[points.length - 1].minute || points[points.length - 1].ts}</span>
      </div>
    </div>
  )
}

function EventRow({ ev, homeTeam, awayTeam }: { ev: LiveMatchEvent; homeTeam: string; awayTeam: string }) {
  const isSub = ev.type === 'substitution'
  const isGoal = ev.type === 'goal' || ev.type === 'penalty' || ev.type === 'own_goal'
  const isHome = ev.side === 'home'
  return (
    <div className={cn(
      'flex min-w-0 items-center gap-2.5 rounded-lg border border-l-[3px] bg-background/85 px-2.5 py-2 text-xs',
      isHome ? 'border-l-emerald-500' : 'border-l-sky-500',
      isGoal && 'bg-emerald-500/[0.06] dark:bg-emerald-500/[0.08]',
    )}>
      <span className="shrink-0 rounded bg-muted px-1.5 py-0.5 font-mono text-[11px] font-bold text-foreground tabular-nums">
        {ev.minute || '—'}
      </span>
      <span className={cn(
        'shrink-0 rounded px-1.5 py-0.5 text-[10px] font-extrabold uppercase tracking-wide',
        ev.type === 'red_card'
          ? 'bg-red-600 text-white'
          : ev.type === 'yellow_card'
            ? 'bg-amber-400 text-black'
            : isSub
              ? 'bg-muted text-muted-foreground'
              : 'bg-emerald-600 text-white',
      )}>
        {eventLabel(ev.type)}
      </span>
      <span className={cn(
        'min-w-0 flex-1 truncate text-xs font-semibold sm:text-[13px]',
        isHome ? 'text-emerald-700 dark:text-emerald-300' : 'text-sky-700 dark:text-sky-300',
      )}>
        {isSub && (ev.playerOut || ev.playerIn)
          ? `${ev.playerIn || '?'} ← ${ev.playerOut || '?'}`
          : (ev.player || (isHome ? homeTeam : awayTeam))}
      </span>
      {ev.score && (
        <span className="ml-auto shrink-0 rounded bg-foreground/10 px-2 py-0.5 font-mono text-xs font-extrabold tabular-nums text-foreground">
          {ev.score}
        </span>
      )}
    </div>
  )
}

function LineupSideCard({
  teamName,
  sport,
  logoUrl,
  media,
  formation,
  starters,
  bench,
  tone,
}: {
  teamName: string
  sport: string
  logoUrl?: string | null
  media?: Match['homeMedia']
  formation: string
  starters: LiveLineupPlayer[]
  bench: LiveLineupPlayer[]
  tone: 'home' | 'away'
}) {
  const borderCls = tone === 'home' ? 'border-emerald-500/35 bg-emerald-500/[0.04]' : 'border-sky-500/35 bg-sky-500/[0.04]'
  const headingCls = tone === 'home' ? 'text-emerald-700 dark:text-emerald-300' : 'text-sky-700 dark:text-sky-300'
  const numCls = tone === 'home'
    ? 'bg-emerald-500/20 text-emerald-700 dark:text-emerald-300'
    : 'bg-sky-500/20 text-sky-700 dark:text-sky-300'

  return (
    <div className={cn('min-w-0 rounded-xl border p-3.5 space-y-3', borderCls)}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex min-w-0 items-center gap-2">
          <EntityAvatar name={teamName} sport={sport} media={media} url={logoUrl} size="sm" />
          <p className={cn('truncate text-sm font-bold', headingCls)}>{teamName}</p>
        </div>
        {formation && (
          <Badge variant="outline" className="h-6 shrink-0 border-border/80 bg-background font-mono text-xs font-bold">
            {formation}
          </Badge>
        )}
      </div>
      {starters.length > 0 ? (
        <div className="space-y-1.5">
          <p className="text-[10px] font-bold uppercase tracking-wider text-muted-foreground">Starting XI / Lineup</p>
          <ul className="space-y-1">
            {starters.map((p, i) => (
              <li key={`${tone}-s-${i}`} className="flex min-w-0 items-center gap-2 rounded-md bg-background/60 px-2 py-1 text-xs sm:text-[13px] tabular-nums">
                <span className={cn('flex h-6 w-6 shrink-0 items-center justify-center rounded-full font-mono text-[11px] font-extrabold', numCls)}>
                  {p.number || '·'}
                </span>
                <span className="min-w-0 flex-1 truncate font-medium text-foreground">{p.name}</span>
                {p.position && (
                  <span className="shrink-0 rounded border bg-muted/60 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-muted-foreground">
                    {p.position}
                  </span>
                )}
              </li>
            ))}
          </ul>
        </div>
      ) : (
        <p className="text-xs text-muted-foreground">Starters not listed yet.</p>
      )}
      {bench.length > 0 && (
        <div className="border-t border-border/50 pt-2.5 space-y-1.5">
          <p className="text-[10px] font-bold uppercase tracking-wider text-muted-foreground">Substitutes ({bench.length})</p>
          <ul className="space-y-1">
            {bench.map((p, i) => (
              <li key={`${tone}-b-${i}`} className="flex min-w-0 items-center gap-2 px-1 py-0.5 text-xs text-muted-foreground tabular-nums">
                <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-muted font-mono text-[10px] font-bold text-foreground/80">
                  {p.number || '·'}
                </span>
                <span className="min-w-0 flex-1 truncate">{p.name}</span>
                {p.position && (
                  <span className="shrink-0 font-mono text-[10px]">{p.position}</span>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}

export function LiveMatchPanel({
  match,
  liveScore,
  enabled,
  compact = false,
}: {
  match: Match
  liveScore?: LiveScore | null
  enabled: boolean
  compact?: boolean
}) {
  const { fmtOdds } = useOddsFormat()
  const eventId = match.eventId || liveScore?.eventId || ''
  const isWatched = useLiveWatchStore((s) => Boolean(eventId) && s.watchedIds.includes(eventId))
  const toggleWatch = useLiveWatchStore((s) => s.toggleWatch)
  const [tabOverride, setTabOverride] = useState<string | null>(null)

  const preHome = match.forebet?.homeProb ?? liveScore?.preProbs?.home ?? null
  const preDraw = match.forebet?.drawProb ?? liveScore?.preProbs?.draw ?? null
  const preAway = match.forebet?.awayProb ?? liveScore?.preProbs?.away ?? null

  const { data, isLoading, isError } = useLiveMatchDetail(
    {
      eventId,
      sport: match.sport,
      home: match.homeTeam,
      away: match.awayTeam,
      date: match.date,
      homeScore: liveScore?.homeScore,
      awayScore: liveScore?.awayScore,
      minute: liveScore?.minute || liveScore?.time,
      status: liveScore?.status,
      preHome,
      preDraw,
      preAway,
    },
    enabled,
  )

  if (!eventId) return null

  if (isLoading && !data) {
    return (
      <div className="flex items-center justify-center gap-2 rounded-xl border bg-card p-6 text-sm text-muted-foreground">
        <Loader2 className="h-4 w-4 animate-spin" />
        Loading live stats, probability &amp; lineups...
      </div>
    )
  }

  if (isError && !data) {
    return (
      <div className="rounded-xl border border-dashed bg-muted/20 p-5 text-center text-xs text-muted-foreground">
        Live stats temporarily unavailable.
      </div>
    )
  }

  if (!data) return null

  const isLive = data.status === 'live' || data.status === 'halftime'
  const rawAnalysis = data.analysis
  const liveProbs = {
    home: Number.isFinite(rawAnalysis?.liveProbs?.home) ? rawAnalysis.liveProbs.home : 50,
    draw: Number.isFinite(rawAnalysis?.liveProbs?.draw) ? rawAnalysis.liveProbs.draw : 0,
    away: Number.isFinite(rawAnalysis?.liveProbs?.away) ? rawAnalysis.liveProbs.away : 50,
  }
  const preProbs = {
    home: Number.isFinite(rawAnalysis?.preProbs?.home) ? rawAnalysis.preProbs.home : 50,
    draw: Number.isFinite(rawAnalysis?.preProbs?.draw) ? rawAnalysis.preProbs.draw : 0,
    away: Number.isFinite(rawAnalysis?.preProbs?.away) ? rawAnalysis.preProbs.away : 50,
  }
  const delta = {
    home: Number.isFinite(rawAnalysis?.delta?.home) ? rawAnalysis.delta.home : 0,
    draw: Number.isFinite(rawAnalysis?.delta?.draw) ? rawAnalysis.delta.draw : 0,
    away: Number.isFinite(rawAnalysis?.delta?.away) ? rawAnalysis.delta.away : 0,
  }
  const pressure = Number.isFinite(rawAnalysis?.pressureIndex) ? rawAnalysis.pressureIndex : 0
  const signals = Array.isArray(rawAnalysis?.signals) ? rawAnalysis.signals : []
  const analysis = { liveProbs, preProbs, delta, pressureIndex: pressure, signals }
  const statsList = Array.isArray(data.stats) ? data.stats : []
  const eventsList = Array.isArray(data.events) ? data.events : []
  const showDraw = analysis.liveProbs.draw > 0 || analysis.preProbs.draw > 0
  const pressureTone =
    pressure >= 20
      ? 'text-emerald-600 dark:text-emerald-400'
      : pressure <= -20
        ? 'text-sky-600 dark:text-sky-400'
        : 'text-muted-foreground'
  const pressureLabel =
    pressure >= 20
      ? `Home momentum (+${pressure})`
      : pressure <= -20
        ? `Away momentum (${pressure})`
        : 'Balanced play'

  const timelineItems = (Array.isArray(data.timeline) && data.timeline.length > 0) ? data.timeline : eventsList
  const playByPlay = data.playByPlay ?? []
  const commentary = data.commentary ?? []

  // Merge live lineups (Livesport / ESPN fallback) with pre-match teamNews.lineup fallback
  let lineups: LiveLineups | null = data.lineups ?? null
  let hasLineups = Boolean(
    lineups && ((lineups.homeStarters?.length ?? 0) > 0 || (lineups.awayStarters?.length ?? 0) > 0),
  )
  if (!hasLineups && match.teamNews?.lineup) {
    const h = (match.teamNews.lineup.home ?? []).map((p) => ({ name: p.name }))
    const a = (match.teamNews.lineup.away ?? []).map((p) => ({ name: p.name }))
    if (h.length > 0 || a.length > 0) {
      lineups = {
        homeFormation: '',
        awayFormation: '',
        homeStarters: h,
        awayStarters: a,
        homeBench: [],
        awayBench: [],
        source: match.teamNews.source || 'team_news',
        confirmed: Boolean(match.teamNews.confirmedLineup),
      }
      hasLineups = true
    }
  }

  // PicklyPro prediction summary (from match OR liveScore)
  const predLocked = Boolean(match.locked || liveScore?.predictionLocked)
  const grade = match.predictionGrade ?? liveScore?.predictionGrade ?? null
  const pickNorm = normalizeOutcome(
    match.scoring?.pick ?? match.forebet?.prediction ?? liveScore?.pick ?? null,
  )
  const pickLabel =
    liveScore?.pickLabel
    || (pickNorm === '1' ? match.homeTeam : pickNorm === '2' ? match.awayTeam : pickNorm === 'X' ? 'Draw' : pickNorm)
  const oddsObj = match.odds ?? liveScore?.odds ?? null
  const pickOdds =
    liveScore?.pickOdds
    ?? (pickNorm === '1' ? oddsObj?.home : pickNorm === '2' ? oddsObj?.away : pickNorm === 'X' ? oddsObj?.draw : null)
  const pickStatus = pickStatusMeta(liveScore?.pickStatus)
  const evVal = match.scoring?.ev ?? liveScore?.ev ?? null
  const confVal = match.scoring?.prob ?? match.confidence ?? liveScore?.confidence ?? match.forebet?.probability ?? null
  const exactScore = match.forebet?.exactScore ?? liveScore?.exactScore ?? null
  const overUnder = match.forebet?.overUnder ?? liveScore?.overUnder ?? null
  const btts = match.forebet?.btts ?? liveScore?.btts ?? null
  const hasPredictionBanner = predLocked || Boolean(pickNorm || grade || exactScore || overUnder || btts)

  const preForPick =
    pickNorm === '1' ? analysis.preProbs.home : pickNorm === '2' ? analysis.preProbs.away : pickNorm === 'X' ? analysis.preProbs.draw : null
  const liveForPick =
    pickNorm === '1' ? analysis.liveProbs.home : pickNorm === '2' ? analysis.liveProbs.away : pickNorm === 'X' ? analysis.liveProbs.draw : null

  const homeLogo = match.homeLogo ?? liveScore?.homeLogo ?? null
  const awayLogo = match.awayLogo ?? liveScore?.awayLogo ?? null
  const homeMedia = match.homeMedia ?? liveScore?.homeMedia ?? null
  const awayMedia = match.awayMedia ?? liveScore?.awayMedia ?? null
  const sourcesList = Array.from(
    new Set([...(data.dataSources ?? []), ...(liveScore?.dataSources ?? [])].filter(Boolean)),
  )
  const comebackAlert = rawAnalysis?.comebackAlert ?? null

  const isTeamSport = TEAM_LINEUP_SPORTS.has(String(match.sport || '').toLowerCase())
  const subTabs: Array<{ key: string; label: string; Icon: typeof BarChart3 }> = [
    { key: 'stats', label: 'Stats & Prob', Icon: BarChart3 },
    { key: 'timeline', label: `Timeline (${timelineItems.length})`, Icon: Clock },
  ]
  if (playByPlay.length > 0) subTabs.push({ key: 'pbp', label: `Play-by-Play (${playByPlay.length})`, Icon: ListOrdered })
  if (hasLineups || isTeamSport) subTabs.push({ key: 'lineups', label: 'Lineups', Icon: Users })
  const activeTab = !compact && subTabs.some((t) => t.key === tabOverride) ? (tabOverride as string) : 'stats'

  const keyStats = pickKeyStats(String(match.sport || ''), statsList)
  const shownStats = compact ? statsList.slice(0, 8) : statsList.slice(0, 16)
  const shownCompactEvents = eventsList.slice(-6)

  return (
    <div className={cn(
      'min-w-0 rounded-2xl border p-3 sm:p-4 space-y-3.5 shadow-sm',
      isLive
        ? 'border-red-500/45 bg-gradient-to-b from-red-500/[0.06] via-card to-card'
        : 'border-border bg-card',
    )}>
      {/* ── Broadcast Scoreboard Header with real team logos ── */}
      <div className="rounded-xl border border-border/70 bg-background/80 p-3 sm:p-4 space-y-2.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <Badge translate="no" className={cn('notranslate gap-1.5 px-2.5 py-0.5 text-[11px] font-bold', isLive ? 'bg-red-600 text-white shadow-xs' : 'bg-zinc-600 text-white')}>
            {isLive ? <Radio className="h-3 w-3 animate-pulse" /> : <Activity className="h-3 w-3" />}
            {isLive ? `LIVE · ${data.minute || '—'}${data.minute && /^\d+$/.test(data.minute) ? "'" : ''}` : 'FULL TIME'}
          </Badge>
          <div className="flex flex-wrap items-center gap-2">
            {sourcesList.length > 0 && (
              <span
                className="inline-flex items-center gap-1 rounded-full border border-border/80 bg-muted/60 px-2 py-0.5 text-[10px] font-semibold text-muted-foreground"
                title="Verified data sources"
              >
                {sourcesList.map(formatSourceLabel).join(' · ')}
              </span>
            )}
            {isLive && (
              <span className="hidden text-[11px] font-medium text-muted-foreground sm:inline">Live · 20s sync</span>
            )}
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation()
                const added = toggleWatch(eventId)
                toast(added ? `Watching ${match.homeTeam} vs ${match.awayTeam} LIVE` : 'Removed from Live Watch')
              }}
              className={cn(
                'inline-flex shrink-0 whitespace-nowrap items-center gap-1 rounded-full border px-2.5 py-1 text-[11px] font-semibold transition-colors',
                isWatched
                  ? 'border-amber-500/50 bg-amber-500/15 text-amber-700 dark:text-amber-300'
                  : 'border-border bg-card text-muted-foreground hover:text-foreground',
              )}
            >
              {isWatched ? <BellRing className="h-3 w-3" /> : <Bell className="h-3 w-3" />}
              {isWatched ? 'Watching' : 'Alert me'}
            </button>
          </div>
        </div>

        <div className="grid grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)] items-center gap-2 sm:gap-4 pt-1">
          <div className="flex min-w-0 items-center justify-end gap-2 sm:gap-2.5">
            <div className="min-w-0 text-right">
              <p className="truncate text-xs font-bold text-foreground sm:text-sm">{match.homeTeam}</p>
              {data.redCardsHome > 0 && (
                <span className="mt-0.5 inline-block rounded bg-red-600 px-1.5 py-0 text-[9px] font-bold text-white">
                  {data.redCardsHome} RED
                </span>
              )}
            </div>
            <EntityAvatar name={match.homeTeam} sport={match.sport} media={homeMedia} url={homeLogo} size="md" />
          </div>

          <div translate="no" className="notranslate rounded-xl border border-border/80 bg-muted/60 px-3 py-1.5 text-center sm:px-4 sm:py-2">
            <p className="font-mono text-2xl font-black leading-none tracking-tight text-foreground tabular-nums sm:text-3xl">
              {data.homeScore ?? '—'}<span className="mx-1 text-muted-foreground">:</span>{data.awayScore ?? '—'}
            </p>
          </div>

          <div className="flex min-w-0 items-center gap-2 sm:gap-2.5">
            <EntityAvatar name={match.awayTeam} sport={match.sport} media={awayMedia} url={awayLogo} size="md" />
            <div className="min-w-0">
              <p className="truncate text-xs font-bold text-foreground sm:text-sm">{match.awayTeam}</p>
              {data.redCardsAway > 0 && (
                <span className="mt-0.5 inline-block rounded bg-red-600 px-1.5 py-0 text-[9px] font-bold text-white">
                  {data.redCardsAway} RED
                </span>
              )}
            </div>
          </div>
        </div>

        {(data.periodScores?.length ?? 0) > 0 && (
          <div className="flex flex-wrap justify-center gap-1.5 pt-1">
            {data.periodScores?.map((ps, idx) => (
              <span key={`${ps.period}-${idx}`} className="rounded-md border bg-muted/50 px-2 py-0.5 font-mono text-[11px] font-semibold tabular-nums text-muted-foreground">
                {ps.period}: <b className="text-foreground">{ps.home}-{ps.away}</b>
              </span>
            ))}
          </div>
        )}
      </div>

      {/* ── PicklyPro Prediction & Live Pick Tracker Banner ── */}
      {hasPredictionBanner && (
        predLocked ? (
          <div className="flex flex-wrap items-center justify-between gap-2.5 rounded-xl border border-amber-500/45 bg-gradient-to-r from-amber-500/15 via-amber-500/10 to-yellow-500/5 px-3.5 py-3">
            <div className="flex items-center gap-2">
              <GradeBadge grade={grade || 'A'} />
              <div className="text-xs sm:text-sm">
                <p className="font-bold text-amber-800 dark:text-amber-300 flex items-center gap-1.5">
                  <Crown className="h-3.5 w-3.5" /> Grade A Live Pick Locked
                </p>
                <p className="text-[11px] text-muted-foreground">
                  Our top-conviction pick &amp; pre-match odds are reserved for PicklyPro Pass.
                </p>
              </div>
            </div>
            <Button asChild size="sm" className="h-8 gap-1.5 bg-amber-500 text-xs font-bold text-black hover:bg-amber-400">
              <Link href="/pricing">
                <Lock className="h-3.5 w-3.5" /> Unlock Grade A
              </Link>
            </Button>
          </div>
        ) : (
          <div className="rounded-xl border border-primary/40 bg-gradient-to-r from-primary/10 via-primary/[0.05] to-card p-3 space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center gap-1 text-[11px] font-bold uppercase tracking-wide text-primary">
                <Target className="h-3.5 w-3.5" /> PicklyPro Pick
              </span>
              {grade && <GradeBadge grade={grade} />}
              {pickLabel && (
                <span className="inline-flex items-center gap-1.5 rounded-md border border-primary/35 bg-background/90 px-2.5 py-0.5 text-xs font-extrabold text-foreground sm:text-sm">
                  {pickLabel}
                  {typeof pickOdds === 'number' && pickOdds > 1 && (
                    <span className="font-mono text-primary">@ {fmtOdds(pickOdds)}</span>
                  )}
                </span>
              )}
              {pickStatus && (
                <span className={cn('inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-extrabold uppercase tracking-wide', pickStatus.cls)}>
                  <pickStatus.Icon className="h-3 w-3" />
                  {pickStatus.label}
                </span>
              )}
              {preForPick != null && liveForPick != null && (
                <span className="ml-auto font-mono text-[11px] font-semibold tabular-nums text-muted-foreground">
                  Pre <b className="text-foreground">{preForPick.toFixed(0)}%</b> → Live <b className="text-primary">{liveForPick.toFixed(0)}%</b>
                </span>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
              {confVal != null && confVal > 0 && (
                <span className="rounded-md border bg-background/75 px-2 py-0.5 font-semibold tabular-nums">
                  Conf: <b>{formatPct(confVal)}</b>
                </span>
              )}
              {evVal != null && Number.isFinite(evVal) && evVal > -99 && (
                <span className={cn(
                  'rounded-md border bg-background/75 px-2 py-0.5 font-mono font-semibold tabular-nums',
                  evVal > 0 ? 'text-emerald-600 dark:text-emerald-400' : 'text-rose-600 dark:text-rose-400',
                )}>
                  EV {evVal > 0 ? '+' : ''}{evVal.toFixed(2)}
                </span>
              )}
              {exactScore && (
                <span className="rounded-md border bg-background/75 px-2 py-0.5 font-semibold tabular-nums">
                  Model score: <b>{exactScore}</b>
                </span>
              )}
              {overUnder && (
                <span className="rounded-md border bg-background/75 px-2 py-0.5 font-semibold">
                  O/U: <b>{overUnder}</b>
                </span>
              )}
              {btts && (
                <span className="rounded-md border bg-background/75 px-2 py-0.5 font-semibold">
                  BTTS: <b>{btts}</b>
                </span>
              )}
              {oddsObj && (oddsObj.home || oddsObj.away) && (
                <span className="rounded-md border bg-background/75 px-2 py-0.5 font-mono text-[11px] tabular-nums text-muted-foreground">
                  1: <b className="text-foreground">{fmtOdds(oddsObj.home)}</b>
                  {oddsObj.draw != null && <> · X: <b className="text-foreground">{fmtOdds(oddsObj.draw)}</b></>}
                  {' '}· 2: <b className="text-foreground">{fmtOdds(oddsObj.away)}</b>
                </span>
              )}
            </div>
          </div>
        )
      )}

      {/* ── High-contrast segmented sub-tabs ── */}
      {!compact && (
        <div className="flex flex-nowrap gap-1.5 overflow-x-auto rounded-xl border bg-muted/40 p-1.5 scrollbar-none">
          {subTabs.map(({ key, label, Icon }) => (
            <button
              key={key}
              type="button"
              onClick={() => setTabOverride(key)}
              className={cn(
                'inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-lg px-3.5 py-2 text-xs font-semibold transition-all sm:text-sm',
                activeTab === key
                  ? 'bg-primary text-primary-foreground shadow-sm'
                  : 'text-muted-foreground hover:bg-background/70 hover:text-foreground',
              )}
            >
              <Icon className="h-3.5 w-3.5 shrink-0" />
              {label}
            </button>
          ))}
        </div>
      )}

      {/* ── Stats & Probability tab ── */}
      {activeTab === 'stats' && (
        <div className="space-y-3.5">
          {/* Big high-contrast key stats cards with mini ratio bar */}
          {keyStats.length > 0 && (
            <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
              {keyStats.map((st) => {
                const hv = st.homeNum ?? 0
                const av = st.awayNum ?? 0
                const total = hv + av
                const hp = total > 0 ? Math.max(8, Math.min(92, (hv / total) * 100)) : 50
                return (
                  <div key={st.name} className="rounded-xl border border-border/80 bg-background/90 p-3 shadow-xs space-y-2">
                    <p className="truncate text-center text-[10px] font-bold uppercase tracking-wide text-muted-foreground">
                      {st.name}
                    </p>
                    <p className="text-center font-mono text-lg font-black tabular-nums leading-none sm:text-xl">
                      <span className="text-emerald-600 dark:text-emerald-400">{st.home || '0'}</span>
                      <span className="mx-1.5 text-sm font-normal text-muted-foreground">–</span>
                      <span className="text-sky-600 dark:text-sky-400">{st.away || '0'}</span>
                    </p>
                    <div className="flex h-1.5 w-full overflow-hidden rounded-full bg-muted">
                      <div className="h-full bg-emerald-500" style={{ width: `${hp}%` }} />
                      <div className="h-full bg-sky-500" style={{ width: `${100 - hp}%` }} />
                    </div>
                  </div>
                )
              })}
            </div>
          )}

          {/* Comeback / Live Value Alert */}
          {comebackAlert && (
            <div className={cn(
              'flex flex-wrap items-center justify-between gap-2 rounded-xl border px-3.5 py-2.5 text-xs',
              comebackAlert.rating === 'HIGH'
                ? 'border-orange-500/55 bg-orange-500/15 text-orange-950 dark:text-orange-100'
                : 'border-amber-500/45 bg-amber-500/10 text-amber-950 dark:text-amber-100',
            )}>
              <div className="flex min-w-0 items-center gap-2">
                <Flame className={cn('h-4 w-4 shrink-0', comebackAlert.rating === 'HIGH' ? 'text-orange-600 dark:text-orange-400' : 'text-amber-600 dark:text-amber-400')} />
                <div className="min-w-0">
                  <p className="font-extrabold">
                    Comeback Value Alert · {comebackAlert.side === 'home' ? match.homeTeam : match.awayTeam}
                  </p>
                  <p className="text-[11px] opacity-85">{comebackAlert.reason}</p>
                </div>
              </div>
              <div className="flex shrink-0 items-center gap-2 font-mono text-[11px] font-bold tabular-nums">
                <Badge className={cn('text-[10px] font-extrabold', comebackAlert.rating === 'HIGH' ? 'bg-orange-600 text-white' : 'bg-amber-500 text-black')}>
                  {comebackAlert.rating}
                </Badge>
                <span>Fair {comebackAlert.liveProb.toFixed(0)}%</span>
                {Number.isFinite(comebackAlert.fairOdds) && comebackAlert.fairOdds > 1 && (
                  <span className="rounded bg-background/80 px-1.5 py-0.5 text-foreground">
                    @{fmtOdds(comebackAlert.fairOdds)}
                  </span>
                )}
              </div>
            </div>
          )}

          {/* Dynamic Live Win Probability bar */}
          <div className="space-y-2.5 rounded-xl border bg-background/85 p-3.5">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <span className="font-bold text-foreground">Live Win Probability</span>
              <span className={cn('inline-flex items-center gap-1 font-semibold', pressureTone)}>
                <Flame className="h-3.5 w-3.5 shrink-0" />
                {pressureLabel}
              </span>
            </div>

            <div className="flex h-7 overflow-hidden rounded-full text-xs font-extrabold text-white shadow-inner">
              <div
                className="flex items-center justify-center bg-emerald-500 transition-all duration-300"
                style={{ width: `${analysis.liveProbs.home}%` }}
              >
                {analysis.liveProbs.home >= 11 ? `${analysis.liveProbs.home.toFixed(0)}%` : ''}
              </div>
              {showDraw && analysis.liveProbs.draw > 0 && (
                <div
                  className="flex items-center justify-center bg-amber-500 transition-all duration-300"
                  style={{ width: `${analysis.liveProbs.draw}%` }}
                >
                  {analysis.liveProbs.draw >= 11 ? `${analysis.liveProbs.draw.toFixed(0)}%` : ''}
                </div>
              )}
              <div
                className="flex items-center justify-center bg-sky-500 transition-all duration-300"
                style={{ width: `${analysis.liveProbs.away}%` }}
              >
                {analysis.liveProbs.away >= 11 ? `${analysis.liveProbs.away.toFixed(0)}%` : ''}
              </div>
            </div>

            <div className={cn('grid gap-2 text-xs tabular-nums', showDraw ? 'grid-cols-3' : 'grid-cols-2')}>
              <div className="min-w-0">
                <p className="truncate font-semibold text-emerald-700 dark:text-emerald-300">{match.homeTeam}</p>
                <p className="text-sm font-black text-emerald-600 dark:text-emerald-400">{analysis.liveProbs.home.toFixed(1)}%</p>
                <span className={cn(
                  'inline-block rounded px-1.5 py-0 text-[10px] font-bold',
                  analysis.delta.home > 0.2 ? 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300' : analysis.delta.home < -0.2 ? 'bg-rose-500/15 text-rose-700 dark:text-rose-300' : 'text-muted-foreground',
                )}>
                  {analysis.delta.home > 0.2 ? '▲ ' : analysis.delta.home < -0.2 ? '▼ ' : ''}{fmtDelta(analysis.delta.home)}
                </span>
              </div>
              {showDraw && (
                <div className="min-w-0 text-center">
                  <p className="truncate font-semibold text-amber-700 dark:text-amber-300">Draw</p>
                  <p className="text-sm font-black text-amber-600 dark:text-amber-400">{analysis.liveProbs.draw.toFixed(1)}%</p>
                  <span className="text-[10px] font-semibold text-muted-foreground">{fmtDelta(analysis.delta.draw)}</span>
                </div>
              )}
              <div className="min-w-0 text-right">
                <p className="truncate font-semibold text-sky-700 dark:text-sky-300">{match.awayTeam}</p>
                <p className="text-sm font-black text-sky-600 dark:text-sky-400">{analysis.liveProbs.away.toFixed(1)}%</p>
                <span className={cn(
                  'inline-block rounded px-1.5 py-0 text-[10px] font-bold',
                  analysis.delta.away > 0.2 ? 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300' : analysis.delta.away < -0.2 ? 'bg-rose-500/15 text-rose-700 dark:text-rose-300' : 'text-muted-foreground',
                )}>
                  {analysis.delta.away > 0.2 ? '▲ ' : analysis.delta.away < -0.2 ? '▼ ' : ''}{fmtDelta(analysis.delta.away)}
                </span>
              </div>
            </div>
          </div>

          <LiveProbChart points={data.probHistory ?? []} homeTeam={match.homeTeam} awayTeam={match.awayTeam} />

          {/* Momentum signals */}
          {analysis.signals.length > 0 && (
            <div className="flex flex-wrap gap-1.5">
              {analysis.signals.map((sig, i) => (
                <span
                  key={i}
                  className="rounded-full border border-amber-500/45 bg-amber-500/15 px-3 py-1 text-[11px] font-bold text-amber-900 dark:text-amber-200"
                >
                  ⚡ {sig}
                </span>
              ))}
            </div>
          )}

          {/* Full match stats bars */}
          {shownStats.length > 0 ? (
            <div className="rounded-xl border bg-background/85 p-3.5 space-y-1">
              <p className="pb-1.5 text-xs font-bold uppercase tracking-wide text-muted-foreground">Full Match Statistics</p>
              <div className="divide-y divide-border/35">
                {shownStats.map((st) => (
                  <StatComparisonBar key={st.name} stat={st} />
                ))}
              </div>
            </div>
          ) : (
            <div className="rounded-xl border border-dashed bg-background/40 p-4 text-center text-xs text-muted-foreground">
              Detailed live stats (shots, possession, corners) appear here as soon as the live feed publishes them for this competition.
            </div>
          )}

          {/* Compact events preview */}
          {compact && shownCompactEvents.length > 0 && (
            <div className="space-y-2 rounded-xl border bg-background/85 p-3.5">
              <p className="text-xs font-bold uppercase tracking-wide text-muted-foreground">Key Events</p>
              <div className="space-y-1.5">
                {shownCompactEvents.map((ev, i) => (
                  <EventRow key={`${ev.minute}-${ev.player}-${i}`} ev={ev} homeTeam={match.homeTeam} awayTeam={match.awayTeam} />
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* ── Visual Timeline + Commentary tab ── */}
      {!compact && activeTab === 'timeline' && (
        <div className="space-y-3.5">
          {timelineItems.length > 0 ? (
            <div className="space-y-2 rounded-xl border bg-background/85 p-3.5">
              <p className="text-xs font-bold uppercase tracking-wide text-muted-foreground">Goals, Cards &amp; Substitutions</p>
              <div className="space-y-2">
                {timelineItems.map((ev, i) => (
                  <EventRow key={`${ev.minute}-${ev.type}-${ev.player}-${i}`} ev={ev} homeTeam={match.homeTeam} awayTeam={match.awayTeam} />
                ))}
              </div>
            </div>
          ) : (
            <p className="rounded-xl border border-dashed p-5 text-center text-xs text-muted-foreground">
              No key events recorded yet.
            </p>
          )}
          {commentary.length > 0 && (
            <div className="space-y-2 rounded-xl border bg-background/85 p-3.5">
              <p className="text-xs font-bold uppercase tracking-wide text-muted-foreground">Live Commentary</p>
              <div className="max-h-72 space-y-2 overflow-y-auto text-xs">
                {commentary.map((c, i) => (
                  <div key={`${c.minute}-${i}`} className="flex gap-2.5 border-b border-border/30 pb-2 last:border-b-0 last:pb-0">
                    <span className="shrink-0 rounded bg-muted px-1.5 py-0.5 font-mono text-[11px] font-bold text-foreground tabular-nums h-fit">
                      {c.minute || '—'}
                    </span>
                    <span className="min-w-0 flex-1 break-words leading-relaxed text-foreground/90">{c.text}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* ── Play-by-Play tab ── */}
      {!compact && activeTab === 'pbp' && (
        <div className="max-h-80 overflow-y-auto rounded-xl border bg-background/85 p-3.5 space-y-1.5">
          {playByPlay.slice(-30).reverse().map((p, i) => (
            <div key={`${p.period}-${p.homeScore}-${p.awayScore}-${i}`} className="flex items-center justify-between gap-2 rounded-md bg-muted/40 px-2.5 py-1.5 text-xs tabular-nums">
              <span className="shrink-0 text-[11px] font-semibold text-muted-foreground">{p.period}</span>
              <span className={cn(
                'shrink-0 font-mono text-sm font-black',
                p.scoredBy === 'home' ? 'text-emerald-600 dark:text-emerald-400' : 'text-sky-600 dark:text-sky-400',
              )}>
                {p.homeScore} – {p.awayScore}
              </span>
              <span className="min-w-0 truncate text-right text-[11px] font-medium text-foreground max-w-[140px]">
                {p.scoredBy === 'home' ? match.homeTeam : match.awayTeam}
              </span>
            </div>
          ))}
        </div>
      )}

      {/* ── Lineups tab with team logos & circular jersey badges ── */}
      {!compact && activeTab === 'lineups' && (
        hasLineups && lineups ? (
          <div className="space-y-2.5">
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
              <LineupSideCard
                teamName={match.homeTeam}
                sport={match.sport}
                logoUrl={homeLogo}
                media={homeMedia}
                formation={lineups.homeFormation}
                starters={lineups.homeStarters}
                bench={lineups.homeBench}
                tone="home"
              />
              <LineupSideCard
                teamName={match.awayTeam}
                sport={match.sport}
                logoUrl={awayLogo}
                media={awayMedia}
                formation={lineups.awayFormation}
                starters={lineups.awayStarters}
                bench={lineups.awayBench}
                tone="away"
              />
            </div>
            <p className="text-[11px] text-muted-foreground">
              Source: {
                lineups.source === 'espn'
                  ? 'ESPN Live Rosters'
                  : lineups.source === 'nhl'
                    ? 'NHL Official Boxscore'
                    : lineups.source === 'mlb'
                      ? 'MLB Official Lineups'
                      : lineups.source === 'snapshot'
                        ? 'Pre-match Snapshot'
                        : 'Livesport'
              }
              {lineups.confirmed ? ' · confirmed lineups' : ''}
            </p>
          </div>
        ) : (
          <div className="flex flex-col items-center justify-center gap-2 rounded-xl border border-dashed bg-background/40 px-4 py-8 text-center">
            <Users className="h-6 w-6 text-muted-foreground" />
            <p className="text-sm font-semibold">Lineups not published yet for this fixture</p>
            <p className="max-w-md text-xs text-muted-foreground">
              Confirmed starting XI and benches are typically published 30–60 minutes before kick-off for major leagues. Some lower divisions do not publish live lineups.
            </p>
          </div>
        )
      )}
    </div>
  )
}
