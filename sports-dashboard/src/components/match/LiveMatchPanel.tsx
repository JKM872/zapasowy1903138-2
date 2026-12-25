// ============================================================================
// LiveMatchPanel – Live stats, events, and dynamic win probability
// ============================================================================
'use client'

import { Activity, Flame, Loader2, Radio } from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { cn } from '@/lib/utils'
import { useLiveMatchDetail } from '@/hooks/useMatches'
import type { LiveMatchEvent, LiveScore, LiveStatRow, Match } from '@/lib/types'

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
      <div className="flex items-center justify-between text-[11px] tabular-nums">
        <span className="font-semibold text-emerald-700 dark:text-emerald-300">{stat.home || '0'}</span>
        <span className="text-[10px] text-muted-foreground">{stat.name}</span>
        <span className="font-semibold text-sky-700 dark:text-sky-300">{stat.away || '0'}</span>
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
  const { data, isLoading, isError } = useLiveMatchDetail(
    {
      eventId: match.eventId || liveScore?.eventId,
      sport: match.sport,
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

  if (!match.eventId && !liveScore?.eventId) {
    return null
  }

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

  const shownStats = compact ? data.stats.slice(0, 6) : data.stats.slice(0, 12)
  const shownEvents = compact ? data.events.slice(-6) : data.events

  return (
    <div className={cn(
      'rounded-xl border p-4 space-y-3',
      isLive ? 'border-red-500/40 bg-red-500/[0.03]' : 'bg-card',
    )}>
      {/* Header status + score */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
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
        {isLive && (
          <span className="text-[10px] font-medium text-muted-foreground">Auto-refresh 30s</span>
        )}
      </div>

      {/* Dynamic Live Win Probability bar */}
      <div className="space-y-2 rounded-lg border bg-background/70 p-3">
        <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
          <span className="font-semibold">Live Win Probability</span>
          <span className={cn('inline-flex items-center gap-1 font-medium', pressureTone)}>
            <Flame className="h-3 w-3" />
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
          <div>
            <p className="font-semibold text-emerald-700 dark:text-emerald-300">
              {match.homeTeam}: {analysis.liveProbs.home.toFixed(1)}%
            </p>
            <p className="text-muted-foreground">vs pre: {fmtDelta(analysis.delta.home)}</p>
          </div>
          {showDraw && (
            <div className="text-center">
              <p className="font-semibold text-amber-700 dark:text-amber-300">
                Draw: {analysis.liveProbs.draw.toFixed(1)}%
              </p>
              <p className="text-muted-foreground">vs pre: {fmtDelta(analysis.delta.draw)}</p>
            </div>
          )}
          <div className="text-right">
            <p className="font-semibold text-sky-700 dark:text-sky-300">
              {match.awayTeam}: {analysis.liveProbs.away.toFixed(1)}%
            </p>
            <p className="text-muted-foreground">vs pre: {fmtDelta(analysis.delta.away)}</p>
          </div>
        </div>
      </div>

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
      {shownStats.length > 0 && (
        <div className="space-y-2 rounded-lg border bg-background/50 p-3">
          <p className="text-[11px] font-semibold">Match Stats</p>
          {shownStats.map((st) => (
            <StatComparisonBar key={st.name} stat={st} />
          ))}
        </div>
      )}

      {/* Key match events */}
      {shownEvents.length > 0 && (
        <div className="space-y-1.5 rounded-lg border bg-background/50 p-3">
          <p className="text-[11px] font-semibold">Key Events</p>
          <div className="space-y-1">
            {shownEvents.map((ev, i) => (
              <div key={`${ev.minute}-${ev.player}-${i}`} className="flex items-center gap-2 text-[11px]">
                <span className="w-10 shrink-0 font-mono text-[10px] font-semibold text-muted-foreground tabular-nums">
                  {ev.minute}
                </span>
                <span className={cn(
                  'shrink-0 rounded px-1.5 py-0.5 text-[9px] font-bold uppercase',
                  ev.type === 'red_card'
                    ? 'bg-red-600 text-white'
                    : ev.type === 'yellow_card'
                      ? 'bg-amber-400 text-black'
                      : 'bg-emerald-500/20 text-emerald-700 dark:text-emerald-300',
                )}>
                  {eventLabel(ev.type)}
                </span>
                <span className={cn(
                  'truncate font-medium',
                  ev.side === 'home' ? 'text-emerald-700 dark:text-emerald-300' : 'text-sky-700 dark:text-sky-300',
                )}>
                  {ev.player || (ev.side === 'home' ? match.homeTeam : match.awayTeam)}
                </span>
                {ev.score && (
                  <span className="ml-auto shrink-0 font-mono text-[10px] font-bold tabular-nums text-foreground">
                    {ev.score}
                  </span>
                )}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
