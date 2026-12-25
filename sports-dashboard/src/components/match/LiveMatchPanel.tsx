// ============================================================================
// LiveMatchPanel – Live win prob + SVG chart, stats, timeline, PBP & lineups
// ============================================================================
'use client'

import { useState } from 'react'
import { Activity, Bell, BellRing, Flame, Loader2, Radio } from 'lucide-react'
import { toast } from 'sonner'
import { Badge } from '@/components/ui/badge'
import { cn } from '@/lib/utils'
import { useLiveMatchDetail } from '@/hooks/useMatches'
import { useLiveWatchStore } from '@/store/liveWatchStore'
import type {
  LiveMatchEvent,
  LiveProbPoint,
  LiveScore,
  LiveStatRow,
  Match,
} from '@/lib/types'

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
      <div className="flex items-center justify-between text-[10px] text-muted-foreground">
        <span className="font-medium text-foreground">Win Probability Curve</span>
        <span className="flex items-center gap-2">
          <span className="inline-flex items-center gap-1"><span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />{homeTeam}</span>
          <span className="inline-flex items-center gap-1"><span className="h-1.5 w-1.5 rounded-full bg-sky-500" />{awayTeam}</span>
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
    <div className="flex items-center gap-2 text-[11px]">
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
        'truncate font-medium',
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
  const lineups = data.lineups
  const hasLineups = Boolean(
    lineups && ((lineups.homeStarters?.length ?? 0) > 0 || (lineups.awayStarters?.length ?? 0) > 0),
  )

  const subTabs: Array<{ key: string; label: string }> = [
    { key: 'stats', label: 'Stats' },
    { key: 'timeline', label: `Timeline (${timelineItems.length})` },
  ]
  if (playByPlay.length > 0) subTabs.push({ key: 'pbp', label: `Play-by-Play (${playByPlay.length})` })
  if (hasLineups) subTabs.push({ key: 'lineups', label: 'Lineups' })
  const activeTab = !compact && subTabs.some((t) => t.key === tabOverride) ? (tabOverride as string) : 'stats'

  const shownStats = compact ? data.stats.slice(0, 6) : data.stats.slice(0, 14)
  const shownCompactEvents = data.events.slice(-6)

  return (
    <div className={cn(
      'rounded-xl border p-4 space-y-3',
      isLive ? 'border-red-500/40 bg-red-500/[0.03]' : 'bg-card',
    )}>
      {/* Header status + score + watch bell */}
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
              'inline-flex items-center gap-1 rounded-md border px-2 py-1 text-[10px] font-semibold transition-colors',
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

      {/* Sub-tabs in expanded view */}
      {!compact && (
        <div className="flex flex-wrap gap-1 rounded-lg border bg-muted/30 p-1">
          {subTabs.map((t) => (
            <button
              key={t.key}
              type="button"
              onClick={() => setTabOverride(t.key)}
              className={cn(
                'rounded-md px-2.5 py-1 text-xs font-medium transition-colors',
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
          {shownStats.length > 0 && (
            <div className="space-y-2 rounded-lg border bg-background/50 p-3">
              <p className="text-[11px] font-semibold">Match Stats</p>
              {shownStats.map((st) => (
                <StatComparisonBar key={st.name} stat={st} />
              ))}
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
              <div className="max-h-56 space-y-1.5 overflow-y-auto text-[11px]">
                {commentary.map((c, i) => (
                  <div key={`${c.minute}-${i}`} className="flex gap-2">
                    <span className="w-10 shrink-0 font-mono text-[10px] font-semibold text-muted-foreground tabular-nums">{c.minute}</span>
                    <span className="text-foreground/90">{c.text}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* ── Play-by-Play (basketball / volleyball / tennis / handball) ── */}
      {!compact && activeTab === 'pbp' && (
        <div className="max-h-64 overflow-y-auto rounded-lg border bg-background/50 p-3 space-y-1">
          {playByPlay.slice(-30).reverse().map((p, i) => (
            <div key={`${p.period}-${p.homeScore}-${p.awayScore}-${i}`} className="flex items-center justify-between text-[11px] tabular-nums">
              <span className="text-[10px] text-muted-foreground">{p.period}</span>
              <span className={cn(
                'font-mono font-bold',
                p.scoredBy === 'home' ? 'text-emerald-600 dark:text-emerald-400' : 'text-sky-600 dark:text-sky-400',
              )}>
                {p.homeScore} – {p.awayScore}
              </span>
              <span className="text-[10px] text-muted-foreground truncate max-w-[140px]">
                {p.scoredBy === 'home' ? match.homeTeam : match.awayTeam}
              </span>
            </div>
          ))}
        </div>
      )}

      {/* ── Lineups (when published by the league) ── */}
      {!compact && activeTab === 'lineups' && lineups && (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/5 p-3 space-y-1.5 text-[11px]">
            <p className="font-semibold text-emerald-700 dark:text-emerald-300">
              {match.homeTeam}{lineups.homeFormation ? ` (${lineups.homeFormation})` : ''}
            </p>
            <div className="space-y-0.5">
              {lineups.homeStarters.map((p, i) => (
                <p key={`hs-${i}`} className="tabular-nums">
                  {p.number ? <span className="mr-1.5 font-mono text-muted-foreground">{p.number}</span> : null}
                  {p.name}
                </p>
              ))}
            </div>
          </div>
          <div className="rounded-lg border border-sky-500/30 bg-sky-500/5 p-3 space-y-1.5 text-[11px]">
            <p className="font-semibold text-sky-700 dark:text-sky-300">
              {match.awayTeam}{lineups.awayFormation ? ` (${lineups.awayFormation})` : ''}
            </p>
            <div className="space-y-0.5">
              {lineups.awayStarters.map((p, i) => (
                <p key={`as-${i}`} className="tabular-nums">
                  {p.number ? <span className="mr-1.5 font-mono text-muted-foreground">{p.number}</span> : null}
                  {p.name}
                </p>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
