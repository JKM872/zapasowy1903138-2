// ============================================================================
// LiveMatchPanel – Live win prob + SVG chart, key stats, timeline, PBP & lineups
// ============================================================================
'use client'

import { useState } from 'react'
import { Activity, Bell, BellRing, Flame, Loader2, Radio, Users } from 'lucide-react'
import { toast } from 'sonner'
import { Badge } from '@/components/ui/badge'
import { cn } from '@/lib/utils'
import { useLiveMatchDetail } from '@/hooks/useMatches'
import { useLiveWatchStore } from '@/store/liveWatchStore'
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

function StatComparisonBar({ stat }: { stat: LiveStatRow }) {
  const h = stat.homeNum ?? 0
  const a = stat.awayNum ?? 0
  const sum = h + a
  const homePct = sum > 0 ? Math.max(8, Math.min(92, (h / sum) * 100)) : 50

  return (
    <div className="space-y-1">
      <div className="flex items-center justify-between gap-2 text-[11px] tabular-nums">
        <span className="shrink-0 font-semibold text-emerald-700 dark:text-emerald-300">{stat.home || '0'}</span>
        <span className="min-w-0 truncate text-center text-[10px] text-muted-foreground">{stat.name}</span>
        <span className="shrink-0 font-semibold text-sky-700 dark:text-sky-300">{stat.away || '0'}</span>
      </div>
      <div className="flex h-1.5 w-full overflow-hidden rounded-full bg-muted">
        <div
          className="h-full bg-emerald-500 transition-all duration-300"
          style={{ width: `${homePct}%` }}
        />
        <div
          className="h-full bg-sky-500 transition-all duration-300"
          style={{ width: `${100 - homePct}%` }}
        />
      </div>
    </div>
  )
}

function LiveProbChart({ points, homeTeam, awayTeam }: { points: LiveProbPoint[]; homeTeam: string; awayTeam: string }) {
  if (points.length < 2) return null
  const w = 320
  const h = 76
  const padX = 6
  const padY = 8
  const xStep = (w - 2 * padX) / (points.length - 1)
  const yFor = (val: number) => padY + ((100 - Math.max(0, Math.min(100, val))) / 100) * (h - 2 * padY)
  const pathFor = (vals: number[]) =>
    vals.map((v, i) => `${i === 0 ? 'M' : 'L'} ${(padX + i * xStep).toFixed(1)} ${yFor(v).toFixed(1)}`).join(' ')

  return (
    <div className="space-y-1 rounded-lg border bg-background/60 p-2.5">
      <div className="flex flex-wrap items-center justify-between gap-2 text-[10px] text-muted-foreground">
        <span className="font-medium text-foreground">Win Probability Curve</span>
        <span className="flex min-w-0 items-center gap-2">
          <span className="inline-flex min-w-0 items-center gap-1">
            <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-emerald-500" />
            <span className="max-w-[110px] truncate">{homeTeam}</span>
          </span>
          <span className="inline-flex min-w-0 items-center gap-1">
            <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-sky-500" />
            <span className="max-w-[110px] truncate">{awayTeam}</span>
          </span>
        </span>
      </div>
      <svg viewBox={`0 0 ${w} ${h}`} className="h-16 w-full overflow-visible" role="img" aria-label="Live win probability chart">
        <line x1={padX} y1={yFor(50)} x2={w - padX} y2={yFor(50)} stroke="currentColor" strokeOpacity="0.18" strokeDasharray="3 3" />
        <path d={pathFor(points.map((p) => p.home))} fill="none" stroke="#10b981" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
        <path d={pathFor(points.map((p) => p.away))} fill="none" stroke="#0ea5e9" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
      <div className="flex justify-between text-[9px] font-mono text-muted-foreground tabular-nums">
        <span>{points[0].minute || points[0].ts}</span>
        <span>{points[points.length - 1].minute || points[points.length - 1].ts}</span>
      </div>
    </div>
  )
}

function EventRow({ ev, homeTeam, awayTeam }: { ev: LiveMatchEvent; homeTeam: string; awayTeam: string }) {
  const isSub = ev.type === 'substitution'
  return (
    <div className="flex min-w-0 items-center gap-2 text-[11px]">
      <span className="w-10 shrink-0 font-mono text-[10px] font-semibold text-muted-foreground tabular-nums">
        {ev.minute}
      </span>
      <span className={cn(
        'shrink-0 rounded px-1.5 py-0.5 text-[9px] font-bold uppercase',
        ev.type === 'red_card'
          ? 'bg-red-600 text-white'
          : ev.type === 'yellow_card'
            ? 'bg-amber-400 text-black'
            : isSub
              ? 'bg-muted text-muted-foreground'
              : 'bg-emerald-500/20 text-emerald-700 dark:text-emerald-300',
      )}>
        {eventLabel(ev.type)}
      </span>
      <span className={cn(
        'min-w-0 flex-1 truncate font-medium',
        ev.side === 'home' ? 'text-emerald-700 dark:text-emerald-300' : 'text-sky-700 dark:text-sky-300',
      )}>
        {isSub && (ev.playerOut || ev.playerIn)
          ? `${ev.playerIn || '?'} ← ${ev.playerOut || '?'}`
          : (ev.player || (ev.side === 'home' ? homeTeam : awayTeam))}
      </span>
      {ev.score && (
        <span className="ml-auto shrink-0 font-mono text-[10px] font-bold tabular-nums text-foreground">
          {ev.score}
        </span>
      )}
    </div>
  )
}

function LineupSideCard({
  teamName,
  formation,
  starters,
  bench,
  tone,
}: {
  teamName: string
  formation: string
  starters: LiveLineupPlayer[]
  bench: LiveLineupPlayer[]
  tone: 'home' | 'away'
}) {
  const borderCls = tone === 'home' ? 'border-emerald-500/30 bg-emerald-500/5' : 'border-sky-500/30 bg-sky-500/5'
  const headingCls = tone === 'home' ? 'text-emerald-700 dark:text-emerald-300' : 'text-sky-700 dark:text-sky-300'
  return (
    <div className={cn('min-w-0 rounded-lg border p-3 space-y-2 text-[11px]', borderCls)}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className={cn('truncate font-semibold text-xs', headingCls)}>{teamName}</p>
        {formation && (
          <Badge variant="outline" className="h-5 shrink-0 font-mono text-[10px]">
            {formation}
          </Badge>
        )}
      </div>
      {starters.length > 0 ? (
        <div className="space-y-1">
          <p className="text-[10px] font-semibold uppercase tracking-wide text-muted-foreground">Starting XI / Lineup</p>
          <ul className="space-y-0.5">
            {starters.map((p, i) => (
              <li key={`${tone}-s-${i}`} className="flex min-w-0 items-center gap-2 tabular-nums">
                <span className="w-6 shrink-0 font-mono text-[10px] text-muted-foreground">
                  {p.number ? `#${p.number}` : '·'}
                </span>
                <span className="min-w-0 flex-1 truncate font-medium">{p.name}</span>
                {p.position && (
                  <span className="shrink-0 rounded bg-background/70 px-1 py-0.5 font-mono text-[9px] text-muted-foreground">
                    {p.position}
                  </span>
                )}
              </li>
            ))}
          </ul>
        </div>
      ) : (
        <p className="text-muted-foreground">Starters not listed yet.</p>
      )}
      {bench.length > 0 && (
        <div className="border-t border-border/50 pt-2 space-y-1">
          <p className="text-[10px] font-semibold uppercase tracking-wide text-muted-foreground">Substitutes ({bench.length})</p>
          <ul className="space-y-0.5">
            {bench.map((p, i) => (
              <li key={`${tone}-b-${i}`} className="flex min-w-0 items-center gap-2 text-muted-foreground tabular-nums">
                <span className="w-6 shrink-0 font-mono text-[10px]">
                  {p.number ? `#${p.number}` : '·'}
                </span>
                <span className="min-w-0 flex-1 truncate">{p.name}</span>
                {p.position && (
                  <span className="shrink-0 font-mono text-[9px]">{p.position}</span>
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
  const eventId = match.eventId || liveScore?.eventId || ''
  const isWatched = useLiveWatchStore((s) => Boolean(eventId) && s.watchedIds.includes(eventId))
  const toggleWatch = useLiveWatchStore((s) => s.toggleWatch)
  const [tabOverride, setTabOverride] = useState<string | null>(null)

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
      preHome: match.forebet?.homeProb ?? null,
      preDraw: match.forebet?.drawProb ?? null,
      preAway: match.forebet?.awayProb ?? null,
    },
    enabled,
  )

  if (!eventId) return null

  if (isLoading && !data) {
    return (
      <div className="flex items-center justify-center gap-2 rounded-xl border bg-card p-4 text-xs text-muted-foreground">
        <Loader2 className="h-4 w-4 animate-spin" />
        Loading live match intelligence...
      </div>
    )
  }

  if (isError && !data) {
    return (
      <div className="rounded-xl border border-dashed bg-muted/20 p-4 text-center text-xs text-muted-foreground">
        Live stats temporarily unavailable.
      </div>
    )
  }

  if (!data) return null

  const isLive = data.status === 'live' || data.status === 'halftime'
  const { analysis } = data
  const showDraw = analysis.liveProbs.draw > 0 || analysis.preProbs.draw > 0
  const pressure = analysis.pressureIndex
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

  const timelineItems = (data.timeline && data.timeline.length > 0) ? data.timeline : data.events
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

  const isTeamSport = TEAM_LINEUP_SPORTS.has(String(match.sport || '').toLowerCase())
  const subTabs: Array<{ key: string; label: string }> = [
    { key: 'stats', label: 'Stats' },
    { key: 'timeline', label: `Timeline (${timelineItems.length})` },
  ]
  if (playByPlay.length > 0) subTabs.push({ key: 'pbp', label: `Play-by-Play (${playByPlay.length})` })
  if (hasLineups || isTeamSport) subTabs.push({ key: 'lineups', label: 'Lineups' })
  const activeTab = !compact && subTabs.some((t) => t.key === tabOverride) ? (tabOverride as string) : 'stats'

  const keyStats = pickKeyStats(String(match.sport || ''), data.stats)
  const shownStats = compact ? data.stats.slice(0, 8) : data.stats.slice(0, 16)
  const shownCompactEvents = data.events.slice(-6)

  return (
    <div className={cn(
      'min-w-0 rounded-xl border p-3 sm:p-4 space-y-3',
      isLive ? 'border-red-500/40 bg-red-500/[0.03]' : 'bg-card',
    )}>
      {/* Header status + score + watch bell */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <Badge className={cn('gap-1 text-[10px] font-bold', isLive ? 'bg-red-600 text-white' : 'bg-zinc-600 text-white')}>
            {isLive ? <Radio className="h-3 w-3 animate-pulse" /> : <Activity className="h-3 w-3" />}
            {isLive ? `LIVE · ${data.minute || '—'}${data.minute && /^\d+$/.test(data.minute) ? "'" : ''}` : 'FT'}
          </Badge>
          <span className="font-mono text-base font-extrabold tabular-nums">
            {data.homeScore ?? '—'} : {data.awayScore ?? '—'}
          </span>
          {(data.redCardsHome > 0 || data.redCardsAway > 0) && (
            <span className="inline-flex items-center gap-1 rounded bg-red-500/15 px-1.5 py-0.5 text-[10px] font-bold text-red-600 dark:text-red-400">
              RC {data.redCardsHome}–{data.redCardsAway}
            </span>
          )}
        </div>
        <div className="flex items-center gap-2">
          {isLive && (
            <span className="hidden text-[10px] font-medium text-muted-foreground sm:inline">Auto-refresh 20s</span>
          )}
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation()
              const added = toggleWatch(eventId)
              toast(added ? `Watching ${match.homeTeam} vs ${match.awayTeam} LIVE` : 'Removed from Live Watch')
            }}
            className={cn(
              'inline-flex shrink-0 whitespace-nowrap items-center gap-1 rounded-md border px-2 py-1 text-[10px] font-semibold transition-colors',
              isWatched
                ? 'border-amber-500/50 bg-amber-500/15 text-amber-700 dark:text-amber-300'
                : 'border-border bg-background text-muted-foreground hover:text-foreground',
            )}
          >
            {isWatched ? <BellRing className="h-3 w-3" /> : <Bell className="h-3 w-3" />}
            {isWatched ? 'Watching' : 'Watch'}
          </button>
        </div>
      </div>

      {/* Period scores strip when available */}
      {(data.periodScores?.length ?? 0) > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {data.periodScores?.map((ps, idx) => (
            <span key={`${ps.period}-${idx}`} className="rounded bg-muted/60 px-2 py-0.5 text-[10px] font-mono tabular-nums text-muted-foreground">
              {ps.period}: <b className="text-foreground">{ps.home}-{ps.away}</b>
            </span>
          ))}
        </div>
      )}

      {/* Sub-tabs in expanded view (single-row scrollable on phones) */}
      {!compact && (
        <div className="flex flex-nowrap gap-1 overflow-x-auto rounded-lg border bg-muted/30 p-1 scrollbar-none">
          {subTabs.map((t) => (
            <button
              key={t.key}
              type="button"
              onClick={() => setTabOverride(t.key)}
              className={cn(
                'shrink-0 whitespace-nowrap rounded-md px-3 py-1.5 text-xs font-medium transition-colors',
                activeTab === t.key
                  ? 'bg-background text-foreground shadow-sm'
                  : 'text-muted-foreground hover:text-foreground',
              )}
            >
              {t.label}
            </button>
          ))}
        </div>
      )}

      {/* ── Stats view (also default in compact) ── */}
      {activeTab === 'stats' && (
        <div className="space-y-3">
          {/* Key stats quick-cards: shots, shots on target, possession, corners */}
          {keyStats.length > 0 && (
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
              {keyStats.map((st) => (
                <div key={st.name} className="rounded-lg border bg-background/70 px-2.5 py-2 text-center">
                  <p className="truncate text-[10px] text-muted-foreground">{st.name}</p>
                  <p className="mt-0.5 font-mono text-sm font-bold tabular-nums">
                    <span className="text-emerald-700 dark:text-emerald-300">{st.home || '0'}</span>
                    <span className="mx-1 text-muted-foreground font-normal">–</span>
                    <span className="text-sky-700 dark:text-sky-300">{st.away || '0'}</span>
                  </p>
                </div>
              ))}
            </div>
          )}

          {/* Dynamic Live Win Probability bar */}
          <div className="space-y-2 rounded-lg border bg-background/70 p-3">
            <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
              <span className="font-semibold">Live Win Probability</span>
              <span className={cn('inline-flex items-center gap-1 font-medium', pressureTone)}>
                <Flame className="h-3 w-3 shrink-0" />
                {pressureLabel}
              </span>
            </div>

            <div className="flex h-5 overflow-hidden rounded-full text-[10px] font-bold text-white">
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

            <div className={cn('grid gap-2 text-[10px] tabular-nums', showDraw ? 'grid-cols-3' : 'grid-cols-2')}>
              <div className="min-w-0">
                <p className="truncate font-semibold text-emerald-700 dark:text-emerald-300">
                  {match.homeTeam}
                </p>
                <p className="font-bold text-emerald-700 dark:text-emerald-300">{analysis.liveProbs.home.toFixed(1)}%</p>
                <p className="text-muted-foreground">vs pre: {fmtDelta(analysis.delta.home)}</p>
              </div>
              {showDraw && (
                <div className="min-w-0 text-center">
                  <p className="truncate font-semibold text-amber-700 dark:text-amber-300">Draw</p>
                  <p className="font-bold text-amber-700 dark:text-amber-300">{analysis.liveProbs.draw.toFixed(1)}%</p>
                  <p className="text-muted-foreground">vs pre: {fmtDelta(analysis.delta.draw)}</p>
                </div>
              )}
              <div className="min-w-0 text-right">
                <p className="truncate font-semibold text-sky-700 dark:text-sky-300">
                  {match.awayTeam}
                </p>
                <p className="font-bold text-sky-700 dark:text-sky-300">{analysis.liveProbs.away.toFixed(1)}%</p>
                <p className="text-muted-foreground">vs pre: {fmtDelta(analysis.delta.away)}</p>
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
                  className="rounded-full border border-amber-500/35 bg-amber-500/10 px-2.5 py-0.5 text-[10px] font-medium text-amber-800 dark:text-amber-200"
                >
                  {sig}
                </span>
              ))}
            </div>
          )}

          {/* Live stats bars */}
          {shownStats.length > 0 ? (
            <div className="space-y-2 rounded-lg border bg-background/50 p-3">
              <p className="text-[11px] font-semibold">Match Stats</p>
              {shownStats.map((st) => (
                <StatComparisonBar key={st.name} stat={st} />
              ))}
            </div>
          ) : (
            <div className="rounded-lg border border-dashed bg-background/40 p-3 text-center text-[11px] text-muted-foreground">
              Detailed live stats (shots, possession, corners) appear here as soon as the live feed publishes them for this competition.
            </div>
          )}

          {/* Compact events preview */}
          {compact && shownCompactEvents.length > 0 && (
            <div className="space-y-1.5 rounded-lg border bg-background/50 p-3">
              <p className="text-[11px] font-semibold">Key Events</p>
              <div className="space-y-1">
                {shownCompactEvents.map((ev, i) => (
                  <EventRow key={`${ev.minute}-${ev.player}-${i}`} ev={ev} homeTeam={match.homeTeam} awayTeam={match.awayTeam} />
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* ── Full Timeline + Commentary view ── */}
      {!compact && activeTab === 'timeline' && (
        <div className="space-y-3">
          {timelineItems.length > 0 ? (
            <div className="space-y-1.5 rounded-lg border bg-background/50 p-3">
              <p className="text-[11px] font-semibold">Goals, Cards &amp; Substitutions</p>
              <div className="space-y-1.5">
                {timelineItems.map((ev, i) => (
                  <EventRow key={`${ev.minute}-${ev.type}-${ev.player}-${i}`} ev={ev} homeTeam={match.homeTeam} awayTeam={match.awayTeam} />
                ))}
              </div>
            </div>
          ) : (
            <p className="rounded-lg border border-dashed p-4 text-center text-xs text-muted-foreground">
              No key events recorded yet.
            </p>
          )}
          {commentary.length > 0 && (
            <div className="space-y-1.5 rounded-lg border bg-background/50 p-3">
              <p className="text-[11px] font-semibold">Live Commentary</p>
              <div className="max-h-64 space-y-1.5 overflow-y-auto text-[11px]">
                {commentary.map((c, i) => (
                  <div key={`${c.minute}-${i}`} className="flex gap-2">
                    <span className="w-11 shrink-0 font-mono text-[10px] font-semibold text-muted-foreground tabular-nums">{c.minute}</span>
                    <span className="min-w-0 flex-1 break-words text-foreground/90">{c.text}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* ── Play-by-Play (basketball / volleyball / tennis / handball) ── */}
      {!compact && activeTab === 'pbp' && (
        <div className="max-h-72 overflow-y-auto rounded-lg border bg-background/50 p-3 space-y-1">
          {playByPlay.slice(-30).reverse().map((p, i) => (
            <div key={`${p.period}-${p.homeScore}-${p.awayScore}-${i}`} className="flex items-center justify-between gap-2 text-[11px] tabular-nums">
              <span className="shrink-0 text-[10px] text-muted-foreground">{p.period}</span>
              <span className={cn(
                'shrink-0 font-mono font-bold',
                p.scoredBy === 'home' ? 'text-emerald-600 dark:text-emerald-400' : 'text-sky-600 dark:text-sky-400',
              )}>
                {p.homeScore} – {p.awayScore}
              </span>
              <span className="min-w-0 truncate text-right text-[10px] text-muted-foreground max-w-[140px]">
                {p.scoredBy === 'home' ? match.homeTeam : match.awayTeam}
              </span>
            </div>
          ))}
        </div>
      )}

      {/* ── Lineups (Livesport / ESPN fallback / team news, or clear unpublished note) ── */}
      {!compact && activeTab === 'lineups' && (
        hasLineups && lineups ? (
          <div className="space-y-2.5">
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
              <LineupSideCard
                teamName={match.homeTeam}
                formation={lineups.homeFormation}
                starters={lineups.homeStarters}
                bench={lineups.homeBench}
                tone="home"
              />
              <LineupSideCard
                teamName={match.awayTeam}
                formation={lineups.awayFormation}
                starters={lineups.awayStarters}
                bench={lineups.awayBench}
                tone="away"
              />
            </div>
            <p className="text-[10px] text-muted-foreground">
              Source: {lineups.source === 'espn' ? 'ESPN Live Rosters' : lineups.source === 'snapshot' ? 'Pre-match Snapshot' : 'Livesport'}
              {lineups.confirmed ? ' · confirmed lineups' : ''}
            </p>
          </div>
        ) : (
          <div className="flex flex-col items-center justify-center gap-2 rounded-lg border border-dashed bg-background/40 px-4 py-6 text-center">
            <Users className="h-5 w-5 text-muted-foreground" />
            <p className="text-xs font-medium">Lineups not published yet for this fixture</p>
            <p className="max-w-md text-[11px] text-muted-foreground">
              Confirmed starting XI and benches are typically published 30–60 minutes before kick-off for major leagues. Some lower divisions do not publish live lineups.
            </p>
          </div>
        )
      )}
    </div>
  )
}
