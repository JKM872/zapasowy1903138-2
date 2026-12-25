// ============================================================================
// MatchStandingsPanel – Strict League vs Cup table view inside MatchDetails
// ============================================================================
'use client'

import { useState } from 'react'
import Link from 'next/link'
import { ExternalLink, Loader2, Shield, Trophy } from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { useMatchStandings } from '@/hooks/useMatches'
import type { CompetitionStandingRow, CompetitionTableData, Match } from '@/lib/types'

function formatCompSubType(compType?: string | null): string {
  switch ((compType || '').toLowerCase()) {
    case 'international_cup':
      return 'International Cup'
    case 'domestic_cup':
      return 'Domestic Cup'
    case 'local_cup':
      return 'Local Cup'
    case 'national_official':
      return 'National Tournament'
    case 'league':
      return 'League'
    default:
      return 'Cup'
  }
}

function fmtSigned(v: number | null | undefined, digits = 0): string {
  if (v == null || !Number.isFinite(v)) return '—'
  const rounded = digits > 0 ? v.toFixed(digits) : String(Math.round(v))
  return v > 0 ? `+${rounded}` : rounded
}

function rowsMatch(a: CompetitionStandingRow | null | undefined, b: CompetitionStandingRow | null | undefined): boolean {
  if (!a || !b) return false
  if (a.teamId && b.teamId) return a.teamId === b.teamId
  return a.team.trim().toLowerCase() === b.team.trim().toLowerCase()
}

function TeamSummaryCard({
  label,
  teamName,
  row,
  tone,
}: {
  label: string
  teamName: string
  row: CompetitionStandingRow | null
  tone: 'home' | 'away'
}) {
  const accent =
    tone === 'home'
      ? 'border-emerald-500/35 bg-emerald-500/5'
      : 'border-sky-500/35 bg-sky-500/5'
  const pill =
    tone === 'home'
      ? 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300'
      : 'bg-sky-500/15 text-sky-700 dark:text-sky-300'

  return (
    <div className={cn('rounded-lg border p-3 space-y-2', accent)}>
      <div className="flex items-center justify-between gap-2">
        <span className={cn('rounded px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide', pill)}>
          {label}
        </span>
        <span className="text-xs font-bold tabular-nums">
          {row?.position != null ? `#${row.position}` : '—'}
        </span>
      </div>
      <p className="truncate text-sm font-semibold">{row?.team || teamName}</p>
      {row ? (
        <div className="grid grid-cols-4 gap-1.5 text-center text-[11px]">
          <div className="rounded bg-background/70 px-1 py-1">
            <p className="text-[9px] text-muted-foreground">Pts</p>
            <p className="font-bold tabular-nums">{row.points ?? '—'}</p>
          </div>
          <div className="rounded bg-background/70 px-1 py-1">
            <p className="text-[9px] text-muted-foreground">PPG</p>
            <p className="font-bold tabular-nums">{row.ppg != null ? row.ppg.toFixed(2) : '—'}</p>
          </div>
          <div className="rounded bg-background/70 px-1 py-1">
            <p className="text-[9px] text-muted-foreground">P</p>
            <p className="font-semibold tabular-nums">{row.played}</p>
          </div>
          <div className="rounded bg-background/70 px-1 py-1">
            <p className="text-[9px] text-muted-foreground">GD</p>
            <p className={cn(
              'font-semibold tabular-nums',
              (row.goalDifference ?? 0) > 0 && 'text-emerald-600 dark:text-emerald-400',
              (row.goalDifference ?? 0) < 0 && 'text-rose-600 dark:text-rose-400',
            )}>
              {fmtSigned(row.goalDifference)}
            </p>
          </div>
        </div>
      ) : (
        <p className="text-xs text-muted-foreground">Not listed in this table.</p>
      )}
    </div>
  )
}

function TableView({
  table,
  homeTeam,
  awayTeam,
}: {
  table: CompetitionTableData
  homeTeam: string
  awayTeam: string
}) {
  const isCup = table.category === 'cup'
  const qs = new URLSearchParams({
    table: table.tableId,
    category: table.category,
    home: homeTeam,
    away: awayTeam,
  })
  if (table.sport) qs.set('sport', table.sport)

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2 min-w-0">
          <Badge
            variant="outline"
            className={cn(
              'gap-1 shrink-0',
              isCup
                ? 'border-amber-500/40 bg-amber-500/10 text-amber-700 dark:text-amber-300'
                : 'border-emerald-500/40 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300',
            )}
          >
            {isCup ? <Trophy className="h-3 w-3" /> : <Shield className="h-3 w-3" />}
            {isCup ? `Cup Table · ${formatCompSubType(table.competitionType)}` : 'League Table'}
          </Badge>
          <span className="truncate text-xs text-muted-foreground">
            {[table.country, table.league].filter(Boolean).join(' · ')}
          </span>
        </div>
        <Button asChild variant="outline" size="sm" className="h-7 gap-1 px-2 text-xs shrink-0">
          <Link href={`/standings?${qs.toString()}`}>
            Full tables <ExternalLink className="h-3 w-3" />
          </Link>
        </Button>
      </div>

      {/* Side-by-side comparison */}
      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
        <TeamSummaryCard label="Home" teamName={homeTeam} row={table.homeRow} tone="home" />
        <TeamSummaryCard label="Away" teamName={awayTeam} row={table.awayRow} tone="away" />
      </div>

      {table.comparison && (
        <div className="flex flex-wrap items-center gap-3 rounded-lg border bg-muted/25 px-3 py-2 text-[11px] text-muted-foreground">
          <span>
            Home edge:
          </span>
          <span className="font-medium text-foreground tabular-nums">
            Rank {fmtSigned(table.comparison.rankDiff)}
          </span>
          {table.comparison.pointsDiff != null && (
            <span className="font-medium text-foreground tabular-nums">
              Pts {fmtSigned(table.comparison.pointsDiff)}
            </span>
          )}
          {table.comparison.ppgDiff != null && (
            <span className="font-medium text-foreground tabular-nums">
              PPG {fmtSigned(table.comparison.ppgDiff, 2)}
            </span>
          )}
          {table.comparison.gdDiff != null && (
            <span className="font-medium text-foreground tabular-nums">
              GD {fmtSigned(table.comparison.gdDiff)}
            </span>
          )}
        </div>
      )}

      {/* Full standings table (strictly scoped to this category) */}
      <div className="overflow-x-auto rounded-lg border">
        <table className="w-full text-xs">
          <thead>
            <tr className={cn(
              'border-b text-muted-foreground',
              isCup ? 'bg-amber-500/5' : 'bg-emerald-500/5',
            )}>
              <th className="py-2 pl-2.5 pr-1 text-left w-8">#</th>
              <th className="py-2 px-2 text-left">Team</th>
              <th className="py-2 px-1.5 text-center w-8">P</th>
              <th className="py-2 px-1.5 text-center w-8">W</th>
              {table.hasDraws && <th className="py-2 px-1.5 text-center w-8">D</th>}
              <th className="py-2 px-1.5 text-center w-8">L</th>
              <th className="py-2 px-1.5 text-center hidden sm:table-cell">GF:GA</th>
              <th className="py-2 px-1.5 text-center w-10">GD</th>
              <th className="py-2 px-1.5 text-center w-10 font-bold">Pts</th>
              <th className="py-2 pl-1.5 pr-2.5 text-center w-11 hidden sm:table-cell">PPG</th>
            </tr>
          </thead>
          <tbody>
            {table.rows.map((row, idx) => {
              const isHome = rowsMatch(row, table.homeRow)
              const isAway = rowsMatch(row, table.awayRow)
              return (
                <tr
                  key={`${row.teamId ?? row.team}-${row.position ?? idx}`}
                  className={cn(
                    'border-b border-border/40 last:border-b-0 transition-colors',
                    isHome && 'bg-emerald-500/12 border-l-2 border-l-emerald-500 font-semibold',
                    isAway && !isHome && 'bg-sky-500/12 border-l-2 border-l-sky-500 font-semibold',
                    !isHome && !isAway && 'hover:bg-muted/30',
                  )}
                >
                  <td className="py-1.5 pl-2.5 pr-1 font-mono text-[11px] text-muted-foreground tabular-nums">
                    {row.position ?? '—'}
                  </td>
                  <td className="py-1.5 px-2">
                    <div className="flex items-center gap-1.5 min-w-0">
                      <span className="truncate max-w-[160px]">{row.team}</span>
                      {isHome && (
                        <span className="shrink-0 rounded bg-emerald-500/20 px-1 py-0.5 text-[9px] font-bold text-emerald-700 dark:text-emerald-300">
                          H
                        </span>
                      )}
                      {isAway && (
                        <span className="shrink-0 rounded bg-sky-500/20 px-1 py-0.5 text-[9px] font-bold text-sky-700 dark:text-sky-300">
                          A
                        </span>
                      )}
                    </div>
                  </td>
                  <td className="py-1.5 px-1.5 text-center tabular-nums">{row.played}</td>
                  <td className="py-1.5 px-1.5 text-center tabular-nums text-emerald-600 dark:text-emerald-400">{row.won}</td>
                  {table.hasDraws && (
                    <td className="py-1.5 px-1.5 text-center tabular-nums text-muted-foreground">{row.draw}</td>
                  )}
                  <td className="py-1.5 px-1.5 text-center tabular-nums text-rose-600 dark:text-rose-400">{row.lost}</td>
                  <td className="py-1.5 px-1.5 text-center tabular-nums hidden sm:table-cell text-muted-foreground">
                    {row.goalsFor != null && row.goalsAgainst != null ? `${row.goalsFor}:${row.goalsAgainst}` : '—'}
                  </td>
                  <td className={cn(
                    'py-1.5 px-1.5 text-center tabular-nums font-medium',
                    (row.goalDifference ?? 0) > 0 && 'text-emerald-600 dark:text-emerald-400',
                    (row.goalDifference ?? 0) < 0 && 'text-rose-600 dark:text-rose-400',
                  )}>
                    {fmtSigned(row.goalDifference)}
                  </td>
                  <td className="py-1.5 px-1.5 text-center tabular-nums font-bold">{row.points ?? '—'}</td>
                  <td className="py-1.5 pl-1.5 pr-2.5 text-center tabular-nums hidden sm:table-cell text-muted-foreground">
                    {row.ppg != null ? row.ppg.toFixed(2) : '—'}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </div>
  )
}

export function MatchStandingsPanel({ match, enabled }: { match: Match; enabled: boolean }) {
  const { data, isLoading, isError } = useMatchStandings(
    {
      sport: match.sport,
      home: match.homeTeam,
      away: match.awayTeam,
      date: match.date,
      eventId: match.eventId,
      league: match.league,
      country: match.country,
      tableId: match.standingsTableId,
      competitionType: match.competitionType,
    },
    enabled,
  )

  const leagueTable = data?.leagueTable ?? null
  const cupTable = data?.cupTable ?? null
  const hasBoth = Boolean(leagueTable && cupTable)

  const [selectedOverride, setSelectedOverride] = useState<'league' | 'cup' | null>(null)
  const defaultSelected: 'league' | 'cup' =
    data?.activeCategory === 'cup' && cupTable ? 'cup' : (leagueTable ? 'league' : 'cup')
  const selected: 'league' | 'cup' = hasBoth ? (selectedOverride ?? defaultSelected) : defaultSelected

  if (isLoading) {
    return (
      <div className="flex items-center justify-center gap-2 py-10 text-xs text-muted-foreground">
        <Loader2 className="h-4 w-4 animate-spin" />
        Loading standings...
      </div>
    )
  }

  if (isError) {
    return (
      <div className="rounded-xl border border-dashed p-6 text-center text-xs text-muted-foreground">
        Standings could not be loaded right now.
      </div>
    )
  }

  if (!leagueTable && !cupTable) {
    const isCupMatch = data?.activeCategory === 'cup' || match.competitionCategory === 'cup'
    return (
      <div className="rounded-xl border border-dashed bg-muted/20 p-6 text-center space-y-2">
        <p className="text-sm font-medium">
          {isCupMatch ? 'Cup tie without a standings table' : 'No standings table available'}
        </p>
        <p className="text-xs text-muted-foreground">
          {isCupMatch
            ? 'Knockout cup rounds do not have a group table. League tables stay strictly separate so they never mix with cup data.'
            : 'This competition does not publish a standings table for this fixture yet.'}
        </p>
        <Button asChild variant="outline" size="sm" className="mt-1 h-7 text-xs">
          <Link href={`/standings?category=${isCupMatch ? 'cup' : 'league'}&sport=${encodeURIComponent(match.sport)}`}>
            Browse {isCupMatch ? 'Cup' : 'League'} Tables
          </Link>
        </Button>
      </div>
    )
  }

  const activeTable = hasBoth
    ? (selected === 'cup' ? cupTable : leagueTable)
    : (leagueTable ?? cupTable)

  return (
    <div className="space-y-3">
      {hasBoth && (
        <div className="flex items-center gap-1.5 rounded-lg border bg-muted/30 p-1">
          <button
            type="button"
            onClick={() => setSelectedOverride('league')}
            className={cn(
              'flex flex-1 items-center justify-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-medium transition-colors',
              selected === 'league'
                ? 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 shadow-sm border border-emerald-500/30'
                : 'text-muted-foreground hover:text-foreground',
            )}
          >
            <Shield className="h-3.5 w-3.5" />
            League Table
          </button>
          <button
            type="button"
            onClick={() => setSelectedOverride('cup')}
            className={cn(
              'flex flex-1 items-center justify-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-medium transition-colors',
              selected === 'cup'
                ? 'bg-amber-500/15 text-amber-700 dark:text-amber-300 shadow-sm border border-amber-500/30'
                : 'text-muted-foreground hover:text-foreground',
            )}
          >
            <Trophy className="h-3.5 w-3.5" />
            Cup Table
          </button>
        </div>
      )}

      {activeTable && (
        <TableView table={activeTable} homeTeam={match.homeTeam} awayTeam={match.awayTeam} />
      )}
    </div>
  )
}
