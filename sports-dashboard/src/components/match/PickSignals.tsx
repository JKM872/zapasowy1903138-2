'use client'

import type { OddsMove, OddsMoveCause, OddsMoveSide, SquadAnalysis, SquadSideReport, TeamNews, TeamNewsPlayer } from '@/lib/types'
import { cn } from '@/lib/utils'

function arrow(mv: OddsMoveSide): string {
  if (mv.direction === 'flat') return `= ${Math.round(mv.changePct)}%`
  return `${mv.direction === 'down' ? '▼' : '▲'}${Math.abs(Math.round(mv.changePct))}%`
}

const CAUSE_TONE: Record<string, string> = {
  lineup_injury: 'border-rose-500/40 bg-rose-500/10 text-rose-500 dark:text-rose-400',
  confirmed_xi: 'border-amber-500/40 bg-amber-500/10 text-amber-600 dark:text-amber-400',
  fatigue_schedule: 'border-violet-500/40 bg-violet-500/10 text-violet-600 dark:text-violet-400',
  cup_rotation: 'border-violet-500/40 bg-violet-500/10 text-violet-600 dark:text-violet-400',
  motivation_context: 'border-sky-500/40 bg-sky-500/10 text-sky-600 dark:text-sky-400',
  weather_pitch: 'border-cyan-500/40 bg-cyan-500/10 text-cyan-600 dark:text-cyan-400',
  coach_offfield: 'border-amber-500/40 bg-amber-500/10 text-amber-600 dark:text-amber-400',
  sharp_money: 'border-sky-500/40 bg-sky-500/10 text-sky-600 dark:text-sky-400',
  market_unknown: 'border-border bg-muted/50 text-muted-foreground',
}

export function MovementCausePill({
  cause,
  className,
}: {
  cause?: Pick<OddsMoveCause, 'category' | 'label' | 'confidence' | 'summary'> | null
  className?: string
}) {
  if (!cause?.label) return null
  const tone = CAUSE_TONE[cause.category] ?? CAUSE_TONE.market_unknown
  return (
    <span
      title={cause.summary || cause.label}
      className={cn('inline-flex shrink-0 items-center rounded-full border px-2 py-0.5 text-[10px] font-semibold', tone, className)}
    >
      {cause.label}
    </span>
  )
}

/** Small ▲/▼ % chip for the picked side. Green = market agrees, red = against. */
export function OddsMoveBadge({ move, className }: { move?: OddsMove | null; className?: string }) {
  const mv = move?.pick ?? move?.opponent
  if (!move || !mv) return null
  const tone = move.stance === 'with' ? 'text-emerald-400 border-emerald-500/40 bg-emerald-500/10'
    : move.stance === 'against' ? 'text-rose-400 border-rose-500/40 bg-rose-500/10'
      : 'text-muted-foreground border-border'
  const tip = move.cause?.summary ? `${move.line} — ${move.cause.summary}` : move.line
  return (
    <span
      title={tip}
      className={cn('inline-flex shrink-0 items-center rounded border px-1 py-0 text-[9px] font-semibold tabular-nums', tone, className)}
    >
      {move.pick ? '' : 'opp '}{arrow(mv)}
    </span>
  )
}

export function OddsMoveLine({ move, className }: { move?: OddsMove | null; className?: string }) {
  if (!move?.line) return null
  const tone = move.stance === 'with' ? 'text-emerald-400' : move.stance === 'against' ? 'text-rose-400' : 'text-muted-foreground'
  const hasCheckpoints = typeof move.morningOdds === 'number' && typeof move.afternoonOdds === 'number'
  const showCause = Boolean(move.cause?.summary && move.cause.category !== 'market_unknown')
  return (
    <div className={cn('space-y-1', className)}>
      <p className={cn('text-xs', tone)}>
        📈 {move.line}
        {hasCheckpoints && (
          <span className="ml-2 font-mono text-[10px] text-muted-foreground tabular-nums">
            (08:00 {move.morningOdds!.toFixed(2)} → 15:00 {move.afternoonOdds!.toFixed(2)}
            {typeof move.morningToAfternoonPct === 'number'
              ? ` ${move.morningToAfternoonPct > 0 ? '+' : ''}${move.morningToAfternoonPct.toFixed(1)}%`
              : ''})
          </span>
        )}
      </p>
      {showCause && move.cause && (
        <div className="flex flex-wrap items-center gap-1.5 text-[11px] text-muted-foreground">
          <MovementCausePill cause={move.cause} />
          <span>{move.cause.summary}</span>
        </div>
      )}
    </div>
  )
}

/** "2 stars out" for our side (red) and the opponent (neutral). */
export function TeamNewsBadge({ news, className }: { news?: TeamNews | null; className?: string }) {
  if (!news || (!news.badgePick && !news.badgeOpponent)) return null
  return (
    <span className={cn('inline-flex shrink-0 items-center gap-1 text-[9px] font-semibold', className)} title={news.summary || undefined}>
      {news.badgePick && (
        <span className="rounded border border-rose-500/40 bg-rose-500/10 px-1 text-rose-400">Pick: {news.badgePick}</span>
      )}
      {news.badgeOpponent && (
        <span className="rounded border border-sky-500/40 bg-sky-500/10 px-1 text-sky-400">Opp: {news.badgeOpponent}</span>
      )}
    </span>
  )
}

export function TeamNewsLine({ news, className }: { news?: TeamNews | null; className?: string }) {
  const text = news?.summary || (news ? [news.badgePick && `our pick ${news.badgePick}`,
    news.badgeOpponent && `opponent ${news.badgeOpponent}`].filter(Boolean).join(', ') : '')
  return <p className={cn('text-xs text-muted-foreground', className)}>🩹 Team news: {text || 'No confirmed team news yet'}</p>
}

function PlayerList({ title, players }: { title: string; players: TeamNewsPlayer[] }) {
  if (!players.length) return null
  return (
    <div>
      <p className="text-[11px] font-semibold uppercase text-muted-foreground">{title}</p>
      <ul className="mt-1 space-y-0.5 text-sm">
        {players.map((p, i) => (
          <li key={`${p.name}-${i}`} className={cn(p.importance === 'star' && 'font-semibold text-amber-400')}>
            {p.importance === 'star' ? '★ ' : p.importance === 'key' ? '• ' : ''}{p.name}
            {p.reason && <span className="text-xs text-muted-foreground">: {p.reason}</span>}
          </li>
        ))}
      </ul>
    </div>
  )
}

function SideNews({ team, players, lineup, ours }: { team: string; players: TeamNewsPlayer[]; lineup?: { name: string; star?: boolean }[] | null; ours: boolean }) {
  const out = players.filter((p) => p.status !== 'doubtful')
  const doubt = players.filter((p) => p.status === 'doubtful')
  return (
    <div className="space-y-2 rounded-lg border p-3">
      <p className="text-sm font-semibold">{team}{ours && <span className="ml-1 text-[10px] text-emerald-400">(our pick)</span>}</p>
      {!players.length && <p className="text-xs text-muted-foreground">No absences reported</p>}
      <PlayerList title="Out" players={out} />
      <PlayerList title="Doubtful" players={doubt} />
      {lineup && lineup.length > 0 && (
        <div>
          <p className="text-[11px] font-semibold uppercase text-muted-foreground">Confirmed XI</p>
          <p className="mt-1 text-xs">
            {lineup.map((p, i) => (
              <span key={`${p.name}-${i}`} className={cn(p.star && 'font-semibold text-amber-400')}>{i ? ', ' : ''}{p.name}</span>
            ))}
          </p>
        </div>
      )}
    </div>
  )
}

function SquadSideCard({ report, isEdge }: { report: SquadSideReport; isEdge: boolean }) {
  return (
    <div className={cn('space-y-2 rounded-lg border p-3', isEdge && 'border-emerald-500/40 bg-emerald-500/[0.04]')}>
      <div className="flex flex-wrap items-center justify-between gap-1.5">
        <p className="text-sm font-semibold">{report.team}</p>
        <span className="rounded-full border border-border bg-muted/50 px-2 py-0.5 text-[10px] text-muted-foreground">
          {report.statusLabelEn}
        </span>
      </div>
      {report.goalie && (
        <p className={cn(
          'text-xs font-medium',
          report.goalie.status === 'out' || report.goalie.status === 'backup' ? 'text-rose-400' : 'text-emerald-500',
        )}>
          Goalie: {report.goalie.name} ({report.goalie.reason})
        </p>
      )}
      {report.starters.length > 0 && (
        <div>
          <p className="text-[10px] font-semibold uppercase text-muted-foreground">Expected / Confirmed Start</p>
          <p className="mt-0.5 text-xs text-foreground">{report.starters.slice(0, 8).join(', ')}</p>
        </div>
      )}
      {report.starsOut.length > 0 && (
        <div>
          <p className="text-[10px] font-semibold uppercase text-rose-400">Stars Out</p>
          <ul className="text-xs space-y-0.5">
            {report.starsOut.map((p, i) => (
              <li key={`${p.name}-${i}`} className="font-semibold text-amber-400">★ {p.name} <span className="font-normal text-muted-foreground">({p.reason})</span></li>
            ))}
          </ul>
        </div>
      )}
      {report.keyOut.length > 0 && (
        <div>
          <p className="text-[10px] font-semibold uppercase text-muted-foreground">Key Out</p>
          <ul className="text-xs space-y-0.5">
            {report.keyOut.map((p, i) => (
              <li key={`${p.name}-${i}`}>• {p.name} <span className="text-muted-foreground">({p.reason})</span></li>
            ))}
          </ul>
        </div>
      )}
      {report.doubtful.length > 0 && (
        <div>
          <p className="text-[10px] font-semibold uppercase text-amber-400">Doubtful</p>
          <ul className="text-xs space-y-0.5">
            {report.doubtful.map((p, i) => (
              <li key={`${p.name}-${i}`}>? {p.name} <span className="text-muted-foreground">({p.reason})</span></li>
            ))}
          </ul>
        </div>
      )}
      {report.fatigue?.high && (
        <p className="text-[11px] font-medium text-violet-400">
          Fixture fatigue: {report.fatigue.matches7d} games in 7 days
        </p>
      )}
    </div>
  )
}

export function TeamNewsPanel({
  news,
  squadAnalysis,
  home,
  away,
}: {
  news?: TeamNews | null
  squadAnalysis?: SquadAnalysis | null
  home: string
  away: string
}) {
  if (!news && !squadAnalysis?.hasData) {
    return <p className="py-6 text-center text-sm text-muted-foreground">No confirmed team news yet</p>
  }
  return (
    <div className="space-y-4">
      {squadAnalysis?.hasData && (
        <div className="space-y-3 rounded-xl border bg-card p-3 sm:p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-sm font-semibold">Professional Squad Analysis</p>
            {squadAnalysis.pickImpact === 'supports_pick' && (
              <span className="rounded-full border border-emerald-500/40 bg-emerald-500/10 px-2 py-0.5 text-[10px] font-semibold text-emerald-500">
                Supports our pick
              </span>
            )}
            {squadAnalysis.pickImpact === 'weakens_pick' && (
              <span className="rounded-full border border-rose-500/40 bg-rose-500/10 px-2 py-0.5 text-[10px] font-semibold text-rose-500">
                Weakens our pick
              </span>
            )}
            {squadAnalysis.edgeSide === 'even' && (
              <span className="rounded-full border border-border bg-muted/50 px-2 py-0.5 text-[10px] font-semibold text-muted-foreground">
                Balanced squads
              </span>
            )}
          </div>
          <p className="text-xs text-muted-foreground">{squadAnalysis.summaryEn}</p>
          <div className="grid gap-3 sm:grid-cols-2">
            <SquadSideCard report={squadAnalysis.home} isEdge={squadAnalysis.edgeSide === 'home'} />
            <SquadSideCard report={squadAnalysis.away} isEdge={squadAnalysis.edgeSide === 'away'} />
          </div>
        </div>
      )}
      {news && (
        <div className="space-y-3">
          <p className="text-sm">{news.summary || 'No confirmed team news yet'}</p>
          <div className="grid gap-3 sm:grid-cols-2">
            <SideNews team={home} players={news.home} lineup={news.lineup?.home} ours={news.side === 'home'} />
            <SideNews team={away} players={news.away} lineup={news.lineup?.away} ours={news.side === 'away'} />
          </div>
          <p className="text-[10px] text-muted-foreground">
            {news.confirmedLineup ? 'Confirmed line-ups' : 'Line-ups not confirmed yet'}
            {news.checkedAt ? ` · checked ${new Date(news.checkedAt).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}` : ''}
          </p>
        </div>
      )}
    </div>
  )
}
