// ============================================================================
// MatchStandingsPanel – Strict League vs Cup table view inside MatchDetails
// ============================================================================
'use client'

import { useEffect, useMemo, useRef, useState } from 'react'
import Link from 'next/link'
import { ExternalLink, Loader2, Trophy } from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { LeagueLogo } from '@/components/shared/LeagueLogo'
import { EntityAvatar } from './SideAvatar'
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
  sport,
  row,
  tone,
}: {
  label: string
  teamName: string
  sport?: string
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
      <div className="flex items-center gap-2 min-w-0">
        <EntityAvatar
          name={row?.team || teamName}
          sport={sport}
          media={row?.teamMedia}
          url={row?.teamLogo}
          size="sm"
        />
        <p className="truncate text-sm font-semibold">{row?.team || teamName}</p>
      </div>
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
  compact = false,
  focusSide = 'both',
}: {
  table: CompetitionTableData
  homeTeam: string
  awayTeam: string
  compact?: boolean
  focusSide?: 'both' | 'home' | 'away'
}) {
  const isCup = table.category === 'cup'
  const showHomeHighlight = focusSide === 'both' || focusSide === 'home'
  const showAwayHighlight = focusSide === 'both' || focusSide === 'away'
  const scrollRef = useRef<HTMLDivElement | null>(null)
  const highlightRef = useRef<HTMLTableRowElement | null>(null)
  const hasVisibleHighlight = (showHomeHighlight && Boolean(table.homeRow)) || (showAwayHighlight && Boolean(table.awayRow))
  const canFocus = compact && table.rows.length > 10 && hasVisibleHighlight
  const [focusOverride, setFocusOverride] = useState<boolean | null>(null)
  const focusOnly = canFocus ? (focusOverride ?? true) : false

  const qs = new URLSearchParams({
    table: table.tableId,
    category: table.category,
    home: homeTeam,
    away: awayTeam,
  })
  if (table.sport) qs.set('sport', table.sport)

  const homeIdx = useMemo(
    () => (showHomeHighlight ? table.rows.findIndex((r) => rowsMatch(r, table.homeRow)) : -1),
    [showHomeHighlight, table.rows, table.homeRow],
  )
  const awayIdx = useMemo(
    () => (showAwayHighlight ? table.rows.findIndex((r) => rowsMatch(r, table.awayRow)) : -1),
    [showAwayHighlight, table.rows, table.awayRow],
  )
  const firstMatchIdx = useMemo(() => {
    const idxs = [homeIdx, awayIdx].filter((i) => i >= 0)
    return idxs.length > 0 ? Math.min(...idxs) : -1
  }, [homeIdx, awayIdx])

  const displayRows = useMemo(() => {
    if (!focusOnly) {
      return table.rows.map((row, idx) => ({ row, idx, gapBefore: false }))
    }
    const keep = new Set<number>([0])
    for (let i = 0; i < table.rows.length; i++) {
      if ((homeIdx >= 0 && Math.abs(i - homeIdx) <= 2) || (awayIdx >= 0 && Math.abs(i - awayIdx) <= 2)) {
        keep.add(i)
      }
    }
    const sorted = Array.from(keep).sort((a, b) => a - b)
    return sorted.map((idx, pos) => ({
      row: table.rows[idx],
      idx,
      gapBefore: pos > 0 && idx - sorted[pos - 1] > 1,
    }))
  }, [focusOnly, table.rows, homeIdx, awayIdx])

  useEffect(() => {
    if (!compact || focusOnly) return
    const box = scrollRef.current
    const target = highlightRef.current
    if (box && target) {
      box.scrollTop = Math.max(0, target.offsetTop - 72)
    }
  }, [compact, focusOnly, table.tableId, table.homeRow?.team, table.awayRow?.team])

  const colSpan = table.hasDraws ? 10 : 9

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2 min-w-0">
          <LeagueLogo
            league={table.league}
            country={table.country}
            sport={table.sport}
            category={table.category}
            media={table.leagueMedia}
            logoUrl={table.leagueLogo}
            size="sm"
          />
          <Badge
            variant="outline"
            className={cn(
              'gap-1 shrink-0',
              focusSide === 'away'
                ? 'border-sky-500/40 bg-sky-500/10 text-sky-700 dark:text-sky-300'
                : isCup
                  ? 'border-amber-500/40 bg-amber-500/10 text-amber-700 dark:text-amber-300'
                  : 'border-emerald-500/40 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300',
            )}
          >
            {focusSide === 'home'
              ? `Home Club Domestic League${table.country ? ` · ${table.country}` : ''}`
              : focusSide === 'away'
                ? `Away Club Domestic League${table.country ? ` · ${table.country}` : ''}`
                : isCup
                  ? `Cup Table · ${formatCompSubType(table.competitionType)}`
                  : 'League Table'}
          </Badge>
          <span className="truncate text-xs text-muted-foreground">
            {[table.country, table.league].filter(Boolean).join(' · ')}
          </span>
        </div>
        <div className="flex items-center gap-1.5 shrink-0">
          {canFocus && (
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={() => setFocusOverride((prev) => !(prev ?? true))}
              className="h-7 px-2 text-xs text-muted-foreground hover:text-foreground"
            >
              {focusOnly ? `Show all (${table.rows.length})` : 'Focus teams'}
            </Button>
          )}
          <Button asChild variant="outline" size="sm" className="h-7 gap-1 px-2 text-xs shrink-0">
            <Link href={`/standings?${qs.toString()}`}>
              Full tables <ExternalLink className="h-3 w-3" />
            </Link>
          </Button>
        </div>
      </div>

      {/* Side-by-side comparison (or single-club domestic league card) */}
      {focusSide === 'both' ? (
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
          <TeamSummaryCard label="Home" teamName={homeTeam} sport={table.sport} row={table.homeRow} tone="home" />
          <TeamSummaryCard label="Away" teamName={awayTeam} sport={table.sport} row={table.awayRow} tone="away" />
        </div>
      ) : focusSide === 'home' ? (
        <TeamSummaryCard label={`Home · ${table.league}`} teamName={homeTeam} sport={table.sport} row={table.homeRow} tone="home" />
      ) : (
        <TeamSummaryCard label={`Away · ${table.league}`} teamName={awayTeam} sport={table.sport} row={table.awayRow} tone="away" />
      )}

      {focusSide === 'both' && table.comparison && (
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
      <div
        ref={scrollRef}
        className={cn(
          'overflow-x-auto rounded-lg border',
          compact && 'max-h-[340px] overflow-y-auto',
        )}
      >
        <table className="w-full text-xs">
          <thead className={cn(compact && 'sticky top-0 z-10 backdrop-blur-sm')}>
            <tr className={cn(
              'border-b text-muted-foreground',
              focusSide === 'away' ? 'bg-sky-500/10' : isCup ? 'bg-amber-500/10' : 'bg-emerald-500/10',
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
            {displayRows.map(({ row, idx, gapBefore }) => {
              const isHome = showHomeHighlight && rowsMatch(row, table.homeRow)
              const isAway = showAwayHighlight && rowsMatch(row, table.awayRow)
              return (
                <FragmentRow
                  key={`${row.teamId ?? row.team}-${row.position ?? idx}`}
                  gapBefore={gapBefore}
                  colSpan={colSpan}
                  rowRef={idx === firstMatchIdx ? highlightRef : undefined}
                  row={row}
                  sport={table.sport}
                  hasDraws={table.hasDraws}
                  isHome={isHome}
                  isAway={isAway}
                />
              )
            })}
          </tbody>
        </table>
      </div>
    </div>
  )
}

function FragmentRow({
  gapBefore,
  colSpan,
  rowRef,
  row,
  sport,
  hasDraws,
  isHome,
  isAway,
}: {
  gapBefore: boolean
  colSpan: number
  rowRef?: React.Ref<HTMLTableRowElement>
  row: CompetitionStandingRow
  sport?: string
  hasDraws: boolean
  isHome: boolean
  isAway: boolean
}) {
  return (
    <>
      {gapBefore && (
        <tr className="border-b border-border/30 bg-muted/20">
          <td colSpan={colSpan} className="py-0.5 text-center text-[10px] tracking-[0.25em] text-muted-foreground">
            ···
          </td>
        </tr>
      )}
      <tr
        ref={rowRef}
        className={cn(
          'border-b border-border/40 last:border-b-0 transition-colors',
          isHome && 'bg-emerald-500/15 border-l-[3px] border-l-emerald-500 font-semibold',
          isAway && !isHome && 'bg-sky-500/15 border-l-[3px] border-l-sky-500 font-semibold',
          !isHome && !isAway && 'hover:bg-muted/30',
        )}
      >
        <td className="py-1.5 pl-2.5 pr-1 font-mono text-[11px] text-muted-foreground tabular-nums">
          {row.position ?? '—'}
        </td>
        <td className="py-1.5 px-2">
          <div className="flex items-center gap-1.5 min-w-0">
            <EntityAvatar
              name={row.team}
              sport={sport}
              media={row.teamMedia}
              url={row.teamLogo}
              size="xs"
            />
            <span className="truncate max-w-[115px] sm:max-w-[190px]">{row.team}</span>
            {isHome && (
              <span className="shrink-0 rounded bg-emerald-500/20 px-1.5 py-0.5 text-[9px] font-bold uppercase tracking-wide text-emerald-700 dark:text-emerald-300">
                <span className="hidden sm:inline">HOME</span>
                <span className="sm:hidden">H</span>
              </span>
            )}
            {isAway && (
              <span className="shrink-0 rounded bg-sky-500/20 px-1.5 py-0.5 text-[9px] font-bold uppercase tracking-wide text-sky-700 dark:text-sky-300">
                <span className="hidden sm:inline">AWAY</span>
                <span className="sm:hidden">A</span>
              </span>
            )}
          </div>
        </td>
        <td className="py-1.5 px-1.5 text-center tabular-nums">{row.played}</td>
        <td className="py-1.5 px-1.5 text-center tabular-nums text-emerald-600 dark:text-emerald-400">{row.won}</td>
        {hasDraws && (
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
    </>
  )
}

export function MatchStandingsPanel({
  match,
  enabled,
  compact = false,
}: {
  match: Match
  enabled: boolean
  compact?: boolean
}) {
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
      homeLeagueTableId: match.homeLeagueTableId,
      awayLeagueTableId: match.awayLeagueTableId,
    },
    enabled,
  )

  const leagueTable = data?.leagueTable ?? null
  const cupTable = data?.cupTable ?? null
  const homeLeagueTable = data?.homeLeagueTable ?? null
  const awayLeagueTable = data?.awayLeagueTable ?? null

  const tabs: Array<{
    key: 'cup' | 'league' | 'home_league' | 'away_league'
    label: string
    tone: 'cup' | 'league' | 'home' | 'away'
    table: CompetitionTableData
    focusSide: 'both' | 'home' | 'away'
  }> = []
  if (cupTable) {
    tabs.push({ key: 'cup', label: `Cup · ${cupTable.league}`, tone: 'cup', table: cupTable, focusSide: 'both' })
  }
  if (leagueTable) {
    tabs.push({ key: 'league', label: `League · ${leagueTable.league}`, tone: 'league', table: leagueTable, focusSide: 'both' })
  }
  if (homeLeagueTable) {
    tabs.push({
      key: 'home_league',
      label: `${match.homeTeam} (${homeLeagueTable.league})`,
      tone: 'home',
      table: homeLeagueTable,
      focusSide: 'home',
    })
  }
  if (awayLeagueTable) {
    tabs.push({
      key: 'away_league',
      label: `${match.awayTeam} (${awayLeagueTable.league})`,
      tone: 'away',
      table: awayLeagueTable,
      focusSide: 'away',
    })
  }

  const [selectedOverride, setSelectedOverride] = useState<string | null>(null)
  const defaultKey = data?.activeCategory === 'cup' && cupTable ? 'cup' : (tabs[0]?.key ?? null)
  const selectedTab = tabs.find((t) => t.key === selectedOverride) ?? tabs.find((t) => t.key === defaultKey) ?? tabs[0] ?? null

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

  if (tabs.length === 0) {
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

  const isKnockoutWithDomestic = data?.activeCategory === 'cup' && !cupTable && tabs.length > 0

  return (
    <div className="space-y-3">
      {isKnockoutWithDomestic && (
        <div className="flex items-center gap-2 rounded-lg border border-amber-500/35 bg-amber-500/10 px-3 py-2 text-xs text-amber-800 dark:text-amber-200">
          <Trophy className="h-3.5 w-3.5 shrink-0" />
          <span>Knockout cup tie — no cup group table. Domestic league tables below stay strictly separate.</span>
        </div>
      )}

      {homeLeagueTable && awayLeagueTable && (
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
          <div className="rounded-lg border border-emerald-500/35 bg-emerald-500/5 px-3 py-2 text-xs">
            <div className="flex items-center gap-1.5 min-w-0">
              <EntityAvatar
                name={match.homeTeam}
                sport={match.sport}
                media={homeLeagueTable.homeRow?.teamMedia ?? match.homeMedia}
                url={homeLeagueTable.homeRow?.teamLogo ?? match.homeLogo}
                size="xs"
              />
              <LeagueLogo
                league={homeLeagueTable.league}
                country={homeLeagueTable.country}
                sport={homeLeagueTable.sport}
                category={homeLeagueTable.category}
                media={homeLeagueTable.leagueMedia}
                logoUrl={homeLeagueTable.leagueLogo}
                size="xs"
              />
              <p className="truncate font-semibold text-emerald-700 dark:text-emerald-300">
                {match.homeTeam} · {homeLeagueTable.country ? `${homeLeagueTable.country} ` : ''}{homeLeagueTable.league}
              </p>
            </div>
            <p className="mt-0.5 text-[11px] text-muted-foreground tabular-nums">
              {homeLeagueTable.homeRow
                ? `#${homeLeagueTable.homeRow.position ?? '—'} · ${homeLeagueTable.homeRow.points ?? '—'} pts · ${homeLeagueTable.homeRow.ppg != null ? homeLeagueTable.homeRow.ppg.toFixed(2) : '—'} PPG`
                : 'Domestic league table loaded'}
            </p>
          </div>
          <div className="rounded-lg border border-sky-500/35 bg-sky-500/5 px-3 py-2 text-xs">
            <div className="flex items-center gap-1.5 min-w-0">
              <EntityAvatar
                name={match.awayTeam}
                sport={match.sport}
                media={awayLeagueTable.awayRow?.teamMedia ?? match.awayMedia}
                url={awayLeagueTable.awayRow?.teamLogo ?? match.awayLogo}
                size="xs"
              />
              <LeagueLogo
                league={awayLeagueTable.league}
                country={awayLeagueTable.country}
                sport={awayLeagueTable.sport}
                category={awayLeagueTable.category}
                media={awayLeagueTable.leagueMedia}
                logoUrl={awayLeagueTable.leagueLogo}
                size="xs"
              />
              <p className="truncate font-semibold text-sky-700 dark:text-sky-300">
                {match.awayTeam} · {awayLeagueTable.country ? `${awayLeagueTable.country} ` : ''}{awayLeagueTable.league}
              </p>
            </div>
            <p className="mt-0.5 text-[11px] text-muted-foreground tabular-nums">
              {awayLeagueTable.awayRow
                ? `#${awayLeagueTable.awayRow.position ?? '—'} · ${awayLeagueTable.awayRow.points ?? '—'} pts · ${awayLeagueTable.awayRow.ppg != null ? awayLeagueTable.awayRow.ppg.toFixed(2) : '—'} PPG`
                : 'Domestic league table loaded'}
            </p>
          </div>
        </div>
      )}

      {tabs.length > 1 && (
        <div className="flex flex-nowrap items-center gap-1.5 overflow-x-auto rounded-lg border bg-muted/30 p-1 scrollbar-none">
          {tabs.map((tab) => {
            const active = selectedTab?.key === tab.key
            const activeClass =
              tab.tone === 'cup'
                ? 'bg-amber-500/15 text-amber-700 dark:text-amber-300 shadow-sm border border-amber-500/35'
                : tab.tone === 'away'
                  ? 'bg-sky-500/15 text-sky-700 dark:text-sky-300 shadow-sm border border-sky-500/35'
                  : 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 shadow-sm border border-emerald-500/35'
            return (
              <button
                key={tab.key}
                type="button"
                onClick={() => setSelectedOverride(tab.key)}
                className={cn(
                  'inline-flex shrink-0 items-center justify-center gap-1.5 whitespace-nowrap rounded-md px-3 py-1.5 text-xs font-medium transition-colors',
                  active ? activeClass : 'text-muted-foreground hover:text-foreground',
                )}
              >
                <LeagueLogo
                  league={tab.table.league}
                  country={tab.table.country}
                  sport={tab.table.sport}
                  category={tab.table.category}
                  media={tab.table.leagueMedia}
                  logoUrl={tab.table.leagueLogo}
                  size="xs"
                />
                <span>{tab.label}</span>
              </button>
            )
          })}
        </div>
      )}

      {selectedTab && (
        <TableView
          table={selectedTab.table}
          homeTeam={match.homeTeam}
          awayTeam={match.awayTeam}
          compact={compact}
          focusSide={selectedTab.focusSide}
        />
      )}
    </div>
  )
}
