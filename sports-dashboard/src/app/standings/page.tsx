// ============================================================================
// Standings Page – Strictly separated League Tables vs Cup Tables + Comparison
// ============================================================================
'use client'

import { Suspense, useMemo, useState } from 'react'
import { useSearchParams } from 'next/navigation'
import { Loader2, Search, Shield, Trophy } from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from '@/components/ui/select'
import { cn } from '@/lib/utils'
import { getSportConfig } from '@/lib/constants'
import { SportIcon } from '@/components/shared/SportIcon'
import { LeagueLogo } from '@/components/shared/LeagueLogo'
import { EntityAvatar } from '@/components/match/SideAvatar'
import { useCompetitionTable, useStandingsCatalog } from '@/hooks/useMatches'
import type { CompetitionStandingRow, StandingsCatalogItem } from '@/lib/types'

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

function matchTeamRow(rows: CompetitionStandingRow[], target: string): CompetitionStandingRow | null {
  const clean = target.trim().toLowerCase()
  if (!clean) return null
  const exact = rows.find((r) => r.team.trim().toLowerCase() === clean)
  if (exact) return exact
  return rows.find((r) => r.team.trim().toLowerCase().includes(clean) || clean.includes(r.team.trim().toLowerCase())) ?? null
}

function itemLabel(item: StandingsCatalogItem): string {
  const prefix = item.country ? `${item.country} · ` : ''
  const suffix = item.category === 'cup' ? ` (${formatCompSubType(item.competitionType)})` : ''
  return `${prefix}${item.league}${suffix}`
}

function StandingsPageContent() {
  const searchParams = useSearchParams()
  const paramCategory = searchParams.get('category') === 'cup' ? 'cup' : (searchParams.get('category') === 'league' ? 'league' : null)
  const paramTable = searchParams.get('table') || ''
  const paramSport = (searchParams.get('sport') || '').toLowerCase()
  const paramHome = searchParams.get('home') || ''
  const paramAway = searchParams.get('away') || ''

  const [categoryOverride, setCategoryOverride] = useState<'league' | 'cup' | null>(null)
  const [sportOverride, setSportOverride] = useState<string | null>(null)
  const [query, setQuery] = useState('')
  const [tableOverride, setTableOverride] = useState<string | null>(null)
  const [teamAOverride, setTeamAOverride] = useState<string | null>(null)
  const [teamBOverride, setTeamBOverride] = useState<string | null>(null)

  const category: 'league' | 'cup' = categoryOverride ?? paramCategory ?? 'league'
  const sport = sportOverride ?? (paramSport || 'all')
  const teamA = teamAOverride !== null ? teamAOverride : paramHome
  const teamB = teamBOverride !== null ? teamBOverride : paramAway

  const { data: catalog, isLoading: catalogLoading, isError: catalogError } = useStandingsCatalog()

  // Strict category separation: League Tables ONLY show leagues, Cup Tables ONLY show cups
  const categoryItems = useMemo<StandingsCatalogItem[]>(() => {
    if (!catalog) return []
    return category === 'cup' ? catalog.cups : catalog.leagues
  }, [catalog, category])

  const sportsInCategory = useMemo<string[]>(() => {
    const s = new Set<string>()
    for (const item of categoryItems) s.add(item.sport)
    return Array.from(s).sort()
  }, [categoryItems])

  const filteredItems = useMemo<StandingsCatalogItem[]>(() => {
    const q = query.trim().toLowerCase()
    return categoryItems.filter((item) => {
      if (sport !== 'all' && item.sport !== sport) return false
      if (!q) return true
      return (
        (item.league || '').toLowerCase().includes(q) ||
        (item.country || '').toLowerCase().includes(q) ||
        (item.sport || '').toLowerCase().includes(q) ||
        formatCompSubType(item.competitionType).toLowerCase().includes(q)
      )
    })
  }, [categoryItems, sport, query])

  // Keep activeCatalogItem strictly inside the active category's filtered list
  const activeCatalogItem = useMemo<StandingsCatalogItem | null>(() => {
    if (filteredItems.length === 0) return null
    const wanted = tableOverride ?? paramTable
    if (wanted) {
      const exact = filteredItems.find((i) => i.tableId === wanted)
      if (exact) return exact
    }
    return filteredItems.find((i) => i.hasSnapshot) ?? filteredItems[0]
  }, [filteredItems, tableOverride, paramTable])

  const {
    data: tableData,
    isLoading: tableLoading,
    isError: tableError,
  } = useCompetitionTable(
    {
      tableId: activeCatalogItem?.tableId ?? '',
      date: catalog?.date || undefined,
      home: teamA || undefined,
      away: teamB || undefined,
    },
    Boolean(activeCatalogItem?.tableId),
  )

  const rows = useMemo(() => tableData?.rows ?? [], [tableData?.rows])
  const rowA = useMemo(() => matchTeamRow(rows, teamA), [rows, teamA])
  const rowB = useMemo(() => matchTeamRow(rows, teamB), [rows, teamB])

  const deltas = useMemo(() => {
    if (!rowA || !rowB) return null
    return {
      rankDiff: rowA.position != null && rowB.position != null ? rowB.position - rowA.position : null,
      pointsDiff: rowA.points != null && rowB.points != null ? rowA.points - rowB.points : null,
      ppgDiff: rowA.ppg != null && rowB.ppg != null ? Number((rowA.ppg - rowB.ppg).toFixed(3)) : null,
      gdDiff: rowA.goalDifference != null && rowB.goalDifference != null ? rowA.goalDifference - rowB.goalDifference : null,
    }
  }, [rowA, rowB])

  const isCupTab = category === 'cup'
  const leagueCount = catalog?.counts?.leagues ?? 0
  const cupCount = catalog?.counts?.cups ?? 0

  return (
    <div className="mx-auto max-w-6xl space-y-5 px-3 py-6 sm:px-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">League &amp; Cup Tables</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Separate standings for domestic leagues and cup competitions so records never mix.
            {catalog?.date ? ` Snapshot date: ${catalog.date}.` : ''}
          </p>
        </div>

        {/* Strict top-level category switch */}
        <div className="inline-flex max-w-full flex-nowrap overflow-x-auto rounded-xl border bg-muted/30 p-1 scrollbar-none">
          <button
            type="button"
            onClick={() => {
              setCategoryOverride('league')
              setSportOverride('all')
              setTableOverride('')
            }}
            className={cn(
              'flex shrink-0 whitespace-nowrap items-center gap-2 rounded-lg px-3.5 py-2 text-xs font-semibold transition-colors',
              !isCupTab
                ? 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border border-emerald-500/35 shadow-sm'
                : 'text-muted-foreground hover:text-foreground',
            )}
          >
            <Shield className="h-3.5 w-3.5 shrink-0" />
            League Tables
            <Badge variant="secondary" className="h-4 shrink-0 px-1.5 text-[10px] tabular-nums">
              {leagueCount}
            </Badge>
          </button>
          <button
            type="button"
            onClick={() => {
              setCategoryOverride('cup')
              setSportOverride('all')
              setTableOverride('')
            }}
            className={cn(
              'flex shrink-0 whitespace-nowrap items-center gap-2 rounded-lg px-3.5 py-2 text-xs font-semibold transition-colors',
              isCupTab
                ? 'bg-amber-500/15 text-amber-700 dark:text-amber-300 border border-amber-500/35 shadow-sm'
                : 'text-muted-foreground hover:text-foreground',
            )}
          >
            <Trophy className="h-3.5 w-3.5 shrink-0" />
            Cup Tables
            <Badge variant="secondary" className="h-4 shrink-0 px-1.5 text-[10px] tabular-nums">
              {cupCount}
            </Badge>
          </button>
        </div>
      </div>

      {/* Filters scoped strictly to active category */}
      <Card className={cn(isCupTab ? 'border-amber-500/25' : 'border-emerald-500/25')}>
        <CardContent className="p-3 sm:p-4 space-y-3">
          <div className="flex flex-nowrap items-center gap-1.5 overflow-x-auto pb-1 scrollbar-none">
            <button
              type="button"
              onClick={() => setSportOverride('all')}
              className={cn(
                'inline-flex shrink-0 items-center whitespace-nowrap rounded-full border px-3 py-1.5 text-xs font-medium transition-colors',
                sport === 'all'
                  ? 'border-primary bg-primary text-primary-foreground'
                  : 'border-border bg-background text-muted-foreground hover:text-foreground',
              )}
            >
              All sports
            </button>
            {sportsInCategory.map((sp) => (
              <button
                key={sp}
                type="button"
                onClick={() => setSportOverride(sp)}
                className={cn(
                  'inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full border px-3 py-1.5 text-xs font-medium transition-colors',
                  sport === sp
                    ? (isCupTab
                        ? 'border-amber-500 bg-amber-500/15 text-amber-700 dark:text-amber-300'
                        : 'border-emerald-500 bg-emerald-500/15 text-emerald-700 dark:text-emerald-300')
                    : 'border-border bg-background text-muted-foreground hover:text-foreground',
                )}
              >
                <SportIcon sport={sp} className={cn('h-3.5 w-3.5 shrink-0', sport !== sp && getSportConfig(sp).color)} />
                <span>{getSportConfig(sp).name}</span>
              </button>
            ))}
          </div>

          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            <div className="relative">
              <Search className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
              <Input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder={isCupTab ? 'Search cup competition...' : 'Search league...'}
                className="pl-8"
              />
            </div>
            <Select
              value={activeCatalogItem?.tableId ?? ''}
              onValueChange={setTableOverride}
              disabled={filteredItems.length === 0}
            >
              <SelectTrigger>
                <SelectValue placeholder={isCupTab ? 'Select cup table' : 'Select league table'} />
              </SelectTrigger>
              <SelectContent>
                {filteredItems.map((item) => (
                  <SelectItem key={item.tableId} value={item.tableId}>
                    <span className="inline-flex min-w-0 items-center gap-2">
                      <LeagueLogo
                        league={item.league}
                        country={item.country}
                        sport={item.sport}
                        category={item.category}
                        media={item.leagueMedia}
                        logoUrl={item.leagueLogo}
                        size="xs"
                      />
                      <span className="truncate">
                        {itemLabel(item)}{item.hasSnapshot ? ` · ${item.rowCount} teams` : ''}
                      </span>
                    </span>
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
        </CardContent>
      </Card>

      {catalogLoading && (
        <div className="flex items-center justify-center py-16">
          <Loader2 className="h-6 w-6 animate-spin text-muted-foreground" />
        </div>
      )}

      {catalogError && (
        <Card className="border-destructive/40 bg-destructive/5">
          <CardContent className="py-8 text-center text-sm text-destructive">
            Couldn&apos;t load the standings catalog right now. Please try again shortly.
          </CardContent>
        </Card>
      )}

      {!catalogLoading && !catalogError && filteredItems.length === 0 && (
        <Card>
          <CardContent className="py-12 text-center space-y-1.5">
            <p className="text-sm font-medium">
              No {isCupTab ? 'cup tables' : 'league tables'} match the current filter.
            </p>
            <p className="text-xs text-muted-foreground">
              Switch sports, clear the search query, or check the other category tab above.
            </p>
          </CardContent>
        </Card>
      )}

      {!catalogLoading && activeCatalogItem && tableLoading && (
        <div className="flex items-center justify-center py-16">
          <Loader2 className="h-6 w-6 animate-spin text-muted-foreground" />
        </div>
      )}

      {!catalogLoading && activeCatalogItem && tableError && (
        <Card className="border-destructive/40 bg-destructive/5">
          <CardContent className="py-8 text-center text-sm text-destructive">
            Couldn&apos;t load this standings table right now.
          </CardContent>
        </Card>
      )}

      {!tableLoading && !tableError && tableData && (
        <Card className={cn(isCupTab ? 'border-amber-500/30' : 'border-emerald-500/30')}>
          <CardHeader className="space-y-3">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <CardTitle className="flex items-center gap-2.5 text-lg sm:text-xl">
                    <LeagueLogo
                      league={tableData.league}
                      country={tableData.country}
                      sport={tableData.sport}
                      category={tableData.category}
                      media={tableData.leagueMedia}
                      logoUrl={tableData.leagueLogo}
                      size="md"
                    />
                    {tableData.league}
                  </CardTitle>
                  <Badge
                    variant="outline"
                    className={cn(
                      isCupTab
                        ? 'border-amber-500/40 bg-amber-500/10 text-amber-700 dark:text-amber-300'
                        : 'border-emerald-500/40 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300',
                    )}
                  >
                    {isCupTab ? formatCompSubType(tableData.competitionType) : 'League'}
                  </Badge>
                </div>
                <CardDescription className="mt-1">
                  {[getSportConfig(tableData.sport).name, tableData.country].filter(Boolean).join(' · ')}
                  {tableData.rowCount > 0 ? ` · ${tableData.rowCount} teams` : ''}
                </CardDescription>
              </div>
            </div>

            {/* 2-team comparison bar */}
            {rows.length > 0 && (
              <div className="rounded-xl border bg-muted/20 p-3 space-y-3">
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                  <Select value={rowA?.team || '__none__'} onValueChange={(v) => setTeamAOverride(v === '__none__' ? '' : v)}>
                    <SelectTrigger className="border-emerald-500/40">
                      <SelectValue placeholder="Compare Team A (Home)" />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="__none__">None (Team A)</SelectItem>
                      {rows.map((r) => (
                        <SelectItem key={`a-${r.teamId ?? r.team}`} value={r.team}>
                          <span className="inline-flex min-w-0 items-center gap-1.5">
                            <EntityAvatar name={r.team} sport={tableData.sport} media={r.teamMedia} url={r.teamLogo} size="xs" />
                            <span className="truncate">
                              {r.position != null ? `#${r.position} ` : ''}{r.team}
                            </span>
                          </span>
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                  <Select value={rowB?.team || '__none__'} onValueChange={(v) => setTeamBOverride(v === '__none__' ? '' : v)}>
                    <SelectTrigger className="border-sky-500/40">
                      <SelectValue placeholder="Compare Team B (Away)" />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="__none__">None (Team B)</SelectItem>
                      {rows.map((r) => (
                        <SelectItem key={`b-${r.teamId ?? r.team}`} value={r.team}>
                          <span className="inline-flex min-w-0 items-center gap-1.5">
                            <EntityAvatar name={r.team} sport={tableData.sport} media={r.teamMedia} url={r.teamLogo} size="xs" />
                            <span className="truncate">
                              {r.position != null ? `#${r.position} ` : ''}{r.team}
                            </span>
                          </span>
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>

                {(rowA || rowB) && (
                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                    {rowA && (
                      <div className="rounded-lg border border-emerald-500/35 bg-emerald-500/5 p-2.5 text-xs space-y-1">
                        <div className="flex items-center justify-between gap-2 font-semibold">
                          <span className="flex min-w-0 items-center gap-2">
                            <EntityAvatar name={rowA.team} sport={tableData.sport} media={rowA.teamMedia} url={rowA.teamLogo} size="sm" />
                            <span className="truncate text-emerald-700 dark:text-emerald-300">{rowA.team}</span>
                          </span>
                          <span className="shrink-0 tabular-nums">#{rowA.position ?? '—'}</span>
                        </div>
                        <p className="text-muted-foreground tabular-nums">
                          {rowA.points ?? '—'} pts · {rowA.ppg != null ? rowA.ppg.toFixed(2) : '—'} PPG · {rowA.played} P ·{' '}
                          {tableData.hasDraws ? `${rowA.won}-${rowA.draw}-${rowA.lost}` : `${rowA.won}-${rowA.lost}`} · GD {fmtSigned(rowA.goalDifference)}
                        </p>
                      </div>
                    )}
                    {rowB && (
                      <div className="rounded-lg border border-sky-500/35 bg-sky-500/5 p-2.5 text-xs space-y-1">
                        <div className="flex items-center justify-between gap-2 font-semibold">
                          <span className="flex min-w-0 items-center gap-2">
                            <EntityAvatar name={rowB.team} sport={tableData.sport} media={rowB.teamMedia} url={rowB.teamLogo} size="sm" />
                            <span className="truncate text-sky-700 dark:text-sky-300">{rowB.team}</span>
                          </span>
                          <span className="shrink-0 tabular-nums">#{rowB.position ?? '—'}</span>
                        </div>
                        <p className="text-muted-foreground tabular-nums">
                          {rowB.points ?? '—'} pts · {rowB.ppg != null ? rowB.ppg.toFixed(2) : '—'} PPG · {rowB.played} P ·{' '}
                          {tableData.hasDraws ? `${rowB.won}-${rowB.draw}-${rowB.lost}` : `${rowB.won}-${rowB.lost}`} · GD {fmtSigned(rowB.goalDifference)}
                        </p>
                      </div>
                    )}
                  </div>
                )}

                {deltas && (
                  <div className="flex flex-wrap items-center gap-3 text-[11px] text-muted-foreground">
                    <span>Team A vs B edge:</span>
                    <span className="font-semibold text-foreground tabular-nums">Rank {fmtSigned(deltas.rankDiff)}</span>
                    {deltas.pointsDiff != null && (
                      <span className="font-semibold text-foreground tabular-nums">Pts {fmtSigned(deltas.pointsDiff)}</span>
                    )}
                    {deltas.ppgDiff != null && (
                      <span className="font-semibold text-foreground tabular-nums">PPG {fmtSigned(deltas.ppgDiff, 2)}</span>
                    )}
                    {deltas.gdDiff != null && (
                      <span className="font-semibold text-foreground tabular-nums">GD {fmtSigned(deltas.gdDiff)}</span>
                    )}
                  </div>
                )}
              </div>
            )}
          </CardHeader>

          <CardContent className="p-0">
            {rows.length === 0 ? (
              <div className="px-6 py-12 text-center space-y-1.5 border-t">
                <p className="text-sm font-medium">
                  {isCupTab ? 'No group standings table for this cup stage' : 'Table rows are not available yet'}
                </p>
                <p className="text-xs text-muted-foreground">
                  {isCupTab
                    ? 'Knockout cup ties do not publish a league-style table. League standings stay separate under the League Tables tab.'
                    : 'This competition table will populate on the next engine refresh.'}
                </p>
              </div>
            ) : (
              <div className="overflow-x-auto border-t">
                <table className="w-full text-sm">
                  <thead>
                    <tr className={cn('border-b', isCupTab ? 'bg-amber-500/5' : 'bg-emerald-500/5')}>
                      <th className="text-left py-2.5 px-3 w-10">#</th>
                      <th className="text-left py-2.5 px-3">Team</th>
                      <th className="text-center py-2.5 px-2 w-10" title="Played">P</th>
                      <th className="text-center py-2.5 px-2 w-10" title="Won">W</th>
                      {tableData.hasDraws && (
                        <th className="text-center py-2.5 px-2 w-10" title="Drawn">D</th>
                      )}
                      <th className="text-center py-2.5 px-2 w-10" title="Lost">L</th>
                      <th className="text-center py-2.5 px-2 hidden sm:table-cell" title="Goals / Points For:Against">GF:GA</th>
                      <th className="text-center py-2.5 px-2 w-12" title="Difference">GD</th>
                      <th className="text-center py-2.5 px-2 w-12 font-bold" title="Points">Pts</th>
                      <th className="text-center py-2.5 px-2 w-14 hidden md:table-cell" title="Points Per Game">PPG</th>
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((row, idx) => {
                      const isA = Boolean(rowA && rowA.team === row.team && rowA.position === row.position)
                      const isB = Boolean(rowB && rowB.team === row.team && rowB.position === row.position)
                      return (
                        <tr
                          key={`${row.teamId ?? row.team}-${row.position ?? idx}`}
                          className={cn(
                            'border-b border-border/40 last:border-b-0 transition-colors',
                            isA && 'bg-emerald-500/12 border-l-2 border-l-emerald-500 font-semibold',
                            isB && !isA && 'bg-sky-500/12 border-l-2 border-l-sky-500 font-semibold',
                            !isA && !isB && 'hover:bg-muted/30',
                          )}
                        >
                          <td className="py-2 px-3 font-mono text-xs text-muted-foreground tabular-nums">
                            {row.position ?? '—'}
                          </td>
                          <td className="py-2 px-3">
                            <div className="flex items-center gap-2 min-w-0">
                              <EntityAvatar
                                name={row.team}
                                sport={tableData.sport}
                                media={row.teamMedia}
                                url={row.teamLogo}
                                size="xs"
                              />
                              <span className="truncate max-w-[220px]">{row.team}</span>
                              {isA && (
                                <span className="shrink-0 rounded bg-emerald-500/20 px-1.5 py-0.5 text-[10px] font-bold text-emerald-700 dark:text-emerald-300">
                                  A
                                </span>
                              )}
                              {isB && (
                                <span className="shrink-0 rounded bg-sky-500/20 px-1.5 py-0.5 text-[10px] font-bold text-sky-700 dark:text-sky-300">
                                  B
                                </span>
                              )}
                            </div>
                          </td>
                          <td className="text-center py-2 px-2 tabular-nums">{row.played}</td>
                          <td className="text-center py-2 px-2 tabular-nums text-emerald-600 dark:text-emerald-400">{row.won}</td>
                          {tableData.hasDraws && (
                            <td className="text-center py-2 px-2 tabular-nums text-muted-foreground">{row.draw}</td>
                          )}
                          <td className="text-center py-2 px-2 tabular-nums text-rose-600 dark:text-rose-400">{row.lost}</td>
                          <td className="text-center py-2 px-2 tabular-nums hidden sm:table-cell text-muted-foreground">
                            {row.goalsFor != null && row.goalsAgainst != null ? `${row.goalsFor}:${row.goalsAgainst}` : '—'}
                          </td>
                          <td className={cn(
                            'text-center py-2 px-2 tabular-nums font-medium',
                            (row.goalDifference ?? 0) > 0 && 'text-emerald-600 dark:text-emerald-400',
                            (row.goalDifference ?? 0) < 0 && 'text-rose-600 dark:text-rose-400',
                          )}>
                            {fmtSigned(row.goalDifference)}
                          </td>
                          <td className="text-center py-2 px-2 tabular-nums font-bold">{row.points ?? '—'}</td>
                          <td className="text-center py-2 px-2 tabular-nums hidden md:table-cell text-muted-foreground">
                            {row.ppg != null ? row.ppg.toFixed(2) : '—'}
                          </td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  )
}

export default function StandingsPage() {
  return (
    <Suspense
      fallback={
        <div className="flex items-center justify-center py-20">
          <Loader2 className="h-6 w-6 animate-spin text-muted-foreground" />
        </div>
      }
    >
      <StandingsPageContent />
    </Suspense>
  )
}
