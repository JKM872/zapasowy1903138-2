// ============================================================================
// TeamHistoryPanel – stored results per team (/api/teams): last games, form,
// home/away record and our Top Picks record on that team.
// Mounted only when its tab is open, so nothing is fetched until then.
// ============================================================================
'use client'

import Link from 'next/link'
import { useQuery } from '@tanstack/react-query'
import { History, Loader2, TriangleAlert } from 'lucide-react'
import { cn } from '@/lib/utils'
import { FormTimeline } from '@/components/charts/FormTimeline'
import { EntityAvatar } from '@/components/match/SideAvatar'
import { useOddsFormat } from '@/store/oddsFormatStore'
import { getTeamHistory, teamHref, type TeamHistory, type TeamRecord } from '@/lib/api'

const RESULT_CLS: Record<string, string> = {
  W: 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-400',
  D: 'bg-zinc-500/15 text-zinc-500',
  L: 'bg-rose-500/15 text-rose-600 dark:text-rose-400',
}

const STATUS_LABEL: Record<string, string> = {
  won: 'Won', lost: 'Lost', draw: 'Draw (lost)', withdrawn: 'Withdrawn', pending: 'Pending',
}

function RecordLine({ label, r }: { label: string; r: TeamRecord }) {
  const n = r.w + r.d + r.l
  return (
    <div className="rounded-lg bg-muted/40 p-2.5 text-center">
      <p className="mb-1 text-[10px] text-muted-foreground">{label}</p>
      <p className="text-sm font-bold tabular-nums">
        {r.w}W · {r.d}D · {r.l}L
      </p>
      <p className="text-[10px] text-muted-foreground">
        {n ? `${Math.round((r.w / n) * 100)}% won` : 'No games'}
      </p>
    </div>
  )
}

function HistoryBody({ data, compact }: { data: TeamHistory; compact?: boolean }) {
  const { fmtOdds } = useOddsFormat()
  const op = data.ourPicks
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex min-w-0 items-center gap-2.5">
          <EntityAvatar name={data.team} sport={data.sport} media={data.media} size={compact ? 'sm' : 'md'} />
          <div className="min-w-0">
            <p className="truncate text-sm font-semibold">{data.team}</p>
            {data.aliases.length > 0 && (
              <p className="truncate text-[11px] text-muted-foreground">Also listed as {data.aliases.slice(0, 3).join(', ')}</p>
            )}
          </div>
        </div>
        {data.form && (
          <div className="flex items-center gap-1.5">
            <span className="text-[10px] text-muted-foreground">Form</span>
            {/* API form is newest first; the timeline reads left to right, newest last. */}
            <FormTimeline form={String(data.form || '').split('').reverse()} teamName={data.team} maxItems={5} />
          </div>
        )}
      </div>

      <div className="grid grid-cols-2 gap-2">
        <RecordLine label="At home" r={data.home} />
        <RecordLine label="Away" r={data.away} />
      </div>

      {data.last.length > 0 && (
        <ul className="divide-y rounded-lg border text-[11px] sm:text-xs" aria-label={`Last results of ${data.team}`}>
          {data.last.map((g, i) => (
            <li key={`${g.date}-${i}`} className="flex min-w-0 items-center gap-1.5 px-2 py-1.5 sm:gap-2 sm:px-2.5">
              <span className="w-[3.9rem] shrink-0 tabular-nums text-muted-foreground sm:w-[4.5rem]">{g.date}</span>
              <span className="shrink-0 text-[10px] uppercase text-muted-foreground sm:w-9">
                <span className="sm:hidden">{g.venue === 'home' ? 'H' : 'A'}</span>
                <span className="hidden sm:inline">{g.venue === 'home' ? 'Home' : 'Away'}</span>
              </span>
              <span className="min-w-0 flex-1 truncate">
                <span className="text-muted-foreground">{g.venue === 'home' ? 'vs' : '@'}</span> {g.opponent}
              </span>
              <span className="shrink-0 tabular-nums font-medium">{g.score}</span>
              <span
                className={cn('w-5 shrink-0 rounded text-center text-[10px] font-bold', RESULT_CLS[g.result])}
                title={g.result === 'W' ? 'Win' : g.result === 'D' ? 'Draw' : 'Loss'}
              >
                {g.result}
              </span>
            </li>
          ))}
        </ul>
      )}

      <div className="rounded-lg border p-2.5 text-xs">
        <p className="font-medium">Our Top Picks on this team</p>
        {op.picks.length === 0 ? (
          <p className="mt-0.5 text-muted-foreground">No settled Top Picks on this team yet.</p>
        ) : (
          <>
            <p className="mt-0.5 text-muted-foreground">
              {op.won}/{op.n} won
              {op.roi != null && <> · ROI {op.roi > 0 ? '+' : ''}{op.roi.toFixed(1)}% (1-unit stake)</>}
              {' '}· withdrawn picks not counted
            </p>
            {!compact && (
              <ul className="mt-1.5 space-y-0.5">
                {op.picks.map((p, i) => (
                  <li key={`${p.date}-${i}`} className="flex flex-wrap gap-x-2">
                    <span className="tabular-nums text-muted-foreground">{p.date}</span>
                    <span>{p.match}</span>
                    {p.pick ? <span>Pick: <b>{p.pick}</b>{p.odds ? ` @ ${fmtOdds(p.odds)}` : ''}</span>
                      : <span className="text-muted-foreground">Selection hidden until kick-off</span>}
                    <span className="text-muted-foreground">{STATUS_LABEL[p.status] ?? p.status}</span>
                  </li>
                ))}
              </ul>
            )}
          </>
        )}
      </div>

      <p className="text-[10px] text-muted-foreground">
        {data.games} stored results · score shown with this team first
      </p>
    </div>
  )
}

/** One team's history; used by the match dialog and the /team page. */
export function TeamHistoryCard({ name, sport, limit = 10, compact = false }: {
  name: string
  sport: string
  limit?: number
  compact?: boolean
}) {
  const { data, isLoading, isError } = useQuery({
    queryKey: ['team-history', sport, name, limit],
    queryFn: () => getTeamHistory(name, sport, limit),
    staleTime: 600_000,
    enabled: Boolean(name && sport),
  })

  return (
    <section className="min-w-0 rounded-xl border bg-card p-3 sm:p-4" aria-label={`Team history: ${name}`}>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <span className="flex min-w-0 items-center gap-2 text-sm font-medium">
          <History className="h-4 w-4 shrink-0 text-sky-500" />
          <span className="truncate">{name}</span>
        </span>
        {compact && (
          <Link href={teamHref(name, sport)} rel="nofollow" className="shrink-0 whitespace-nowrap text-xs text-primary hover:underline">
            Full history
          </Link>
        )}
      </div>
      {isLoading && (
        <p className="flex items-center gap-2 text-xs text-muted-foreground">
          <Loader2 className="h-3.5 w-3.5 animate-spin" /> Loading team history…
        </p>
      )}
      {isError && (
        <p className="flex items-center gap-2 text-xs text-red-600" role="alert">
          <TriangleAlert className="h-3.5 w-3.5" /> Couldn’t load team history.
        </p>
      )}
      {data && !data.found && (
        <div className="text-xs text-muted-foreground">
          <p>No stored results for this team yet.</p>
          {data.suggestions.length > 0 && (
            <p className="mt-1">
              Did you mean{' '}
              {data.suggestions.map((s, i) => (
                <span key={s}>
                  {i > 0 && ', '}
                  <Link href={teamHref(s, sport)} rel="nofollow" className="text-primary hover:underline">{s}</Link>
                </span>
              ))}
              ?
            </p>
          )}
        </div>
      )}
      {data && data.found && <HistoryBody data={data.data} compact={compact} />}
    </section>
  )
}

/** Both teams of a match, side by side on wide screens. */
export function TeamHistoryPanel({ sport, homeTeam, awayTeam }: {
  sport: string
  homeTeam: string
  awayTeam: string
}) {
  return (
    <div className="min-w-0 space-y-3">
      <div className="grid min-w-0 gap-3 lg:grid-cols-2">
        <TeamHistoryCard name={homeTeam} sport={sport} limit={6} compact />
        <TeamHistoryCard name={awayTeam} sport={sport} limit={6} compact />
      </div>
      <p className="text-[10px] text-muted-foreground">
        Team history from our stored match results (last 400 days). Past results do not predict future results.
      </p>
    </div>
  )
}
