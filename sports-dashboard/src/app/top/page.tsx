// ============================================================================
// TOP – our best picks with a public, settled track record split across 4 grades
// (Grade A Pro, Grade B Free, Grade C Free, All TOP) so every visitor can inspect
// and compare each grade's verified bankroll, hit rate, ROI, and settled history.
// ============================================================================
'use client'
import { useMemo, useState } from 'react'
import Link from 'next/link'
import { useQuery } from '@tanstack/react-query'
import { Bookmark, BookOpen, Crown, Layers, Loader2, Lock, Star, TriangleAlert } from 'lucide-react'
import { toast } from 'sonner'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { getSportConfig } from '@/lib/constants'
import { SportIcon } from '@/components/shared/SportIcon'
import { LocalTime } from '@/components/shared/LocalTime'
import { GlassWall } from '@/components/shared/GlassWall'
import { ProofBar } from '@/components/shared/ProofBar'
import { FreePickNewsletterBox } from '@/components/shared/FreePickNewsletterBox'
import { SeoMethodologySection } from '@/components/shared/SeoMethodologySection'
import { useOddsFormat } from '@/store/oddsFormatStore'
import {
  getTopPicks, teamHref, topKickoff, topStatus, topTodayLine, topWithdrawn,
  type TopGradeBucket, type TopPick, type TopSummary,
} from '@/lib/api'
import { TopPickDetails } from '@/components/match/TopPicksSection'
import { EntityAvatar } from '@/components/match/SideAvatar'
import type { MediaInfo } from '@/lib/types'
import { ClvTile } from '@/components/top/ClvTile'
import { BankrollChart } from '@/components/top/BankrollChart'
import { MonthlyPerformanceTable } from '@/components/top/MonthlyPerformanceTable'
import { WithdrawnList } from '@/components/top/WithdrawnList'
import { RiskDisclaimer } from '@/components/top/RiskDisclaimer'
import { useWatchlistStore, watchlistKey } from '@/store/watchlistStore'
import { AddToPicksButton } from '@/components/shared/AddToPicksButton'
import { useAuthStore } from '@/store/authStore'
import { useSubscription } from '@/hooks/useSubscription'

type GradeView = 'A' | 'B' | 'C' | 'all'

const GRADE_META: {
  id: GradeView
  title: string
  badge: string
  subtitle: string
  pro?: boolean
}[] = [
  { id: 'A', title: 'Grade A', badge: 'Pro', subtitle: 'Highest model conviction', pro: true },
  { id: 'B', title: 'Grade B', badge: 'Free', subtitle: 'Standard value plays' },
  { id: 'C', title: 'Grade C', badge: 'Free', subtitle: 'Wider market coverage' },
  { id: 'all', title: 'All TOP', badge: 'A+B+C', subtitle: 'Combined archive' },
]

function fmtPct(v: number | null | undefined, signed = false) {
  if (v === null || v === undefined) return '-'
  const s = v.toFixed(1)
  return `${signed && v > 0 ? '+' : ''}${s}%`
}

function fmtUnits(v: number | null | undefined) {
  if (v === null || v === undefined) return '-'
  return `${v > 0 ? '+' : ''}${v.toFixed(2)} u`
}

const STATUS: Record<string, { label: string; cls: string }> = {
  won: { label: 'Won', cls: 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-400' },
  lost: { label: 'Lost', cls: 'bg-red-500/15 text-red-600 dark:text-red-400' },
  draw: { label: 'Draw (lost)', cls: 'bg-red-500/15 text-red-600 dark:text-red-400' },
  void: { label: 'Void (not counted)', cls: 'bg-zinc-500/15 text-zinc-500' },
  withdrawn: { label: 'Withdrawn (not counted)', cls: 'bg-zinc-500/15 text-zinc-500' },
}

function StatusBadge({ pick }: { pick: TopPick }) {
  const st = topStatus(pick)
  const meta = STATUS[st]
  if (!meta) {
    return <span className="rounded px-2 py-0.5 text-xs bg-muted text-muted-foreground">Pending</span>
  }
  return (
    <span className={cn('rounded px-2 py-0.5 text-xs font-medium', meta.cls)}
      title={st === 'withdrawn' ? (pick.withdrawReason ?? pick.result?.reason) : undefined}>
      {meta.label}
    </span>
  )
}

/** Direct 2-column Pro (Grade A) vs Free (Grade B+C) bankroll head-to-head banner */
function PlanComparisonBanner({
  pro,
  free,
  isSubscriber,
  onSelectGrade,
}: {
  pro?: TopSummary
  free?: TopSummary
  isSubscriber: boolean
  onSelectGrade: (g: GradeView) => void
}) {
  if (!pro || !free || (pro.settled === 0 && free.settled === 0)) return null
  const proFinal = pro.bankroll?.final ?? (pro.bankroll?.points?.length ? pro.bankroll.points[pro.bankroll.points.length - 1].value : null)
  const freeFinal = free.bankroll?.final ?? (free.bankroll?.points?.length ? free.bankroll.points[free.bankroll.points.length - 1].value : null)

  return (
    <div className="grid gap-3 md:grid-cols-2">
      <Card
        onClick={() => onSelectGrade('A')}
        className="cursor-pointer border-emerald-500/40 bg-emerald-500/[0.04] transition-all hover:border-emerald-500/70"
      >
        <CardContent className="p-4 space-y-2">
          <div className="flex items-center justify-between gap-2">
            <span className="flex items-center gap-1.5 font-bold text-sm">
              <Crown className="h-4 w-4 text-amber-500" />
              PicklyPro Bankroll (Grade A)
            </span>
            {!isSubscriber && (
              <Button asChild size="sm" className="h-7 px-2.5 text-xs" onClick={(e) => e.stopPropagation()}>
                <Link href="/pricing">Unlock Pro · $6.99/wk</Link>
              </Button>
            )}
          </div>
          <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1 tabular-nums">
            <span className={cn('text-2xl font-bold', (pro.roi ?? 0) >= 0 ? 'text-emerald-600 dark:text-emerald-400' : 'text-red-600')}>
              {fmtPct(pro.roi, true)} ROI
            </span>
            <span className="text-sm font-mono font-semibold text-emerald-600 dark:text-emerald-400">
              {fmtUnits(pro.profitUnits)}
            </span>
            <span className="text-xs text-muted-foreground">
              Hit <b>{fmtPct(pro.hitRate)}</b> · {pro.settled} settled
            </span>
          </div>
          <p className="text-xs text-muted-foreground tabular-nums">
            100u bankroll → <b className="text-foreground">{proFinal != null ? `${proFinal.toFixed(2)}u` : '-'}</b>
            {pro.bankroll?.maxDrawdownPct != null && <> · max drawdown <b className="text-foreground">{pro.bankroll.maxDrawdownPct.toFixed(1)}%</b></>}
          </p>
        </CardContent>
      </Card>

      <Card
        onClick={() => onSelectGrade('B')}
        className="cursor-pointer border-border bg-card transition-all hover:border-primary/40"
      >
        <CardContent className="p-4 space-y-2">
          <div className="flex items-center justify-between gap-2">
            <span className="font-bold text-sm text-muted-foreground">
              Free Plan Bankroll (Grade B + C)
            </span>
            <Badge variant="secondary" className="text-[10px]">Public Free Tier</Badge>
          </div>
          <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1 tabular-nums">
            <span className={cn('text-2xl font-bold', (free.roi ?? 0) >= 0 ? 'text-emerald-600 dark:text-emerald-400' : 'text-red-600 dark:text-red-400')}>
              {fmtPct(free.roi, true)} ROI
            </span>
            <span className={cn('text-sm font-mono font-semibold', (free.profitUnits ?? 0) >= 0 ? 'text-emerald-600' : 'text-red-600 dark:text-red-400')}>
              {fmtUnits(free.profitUnits)}
            </span>
            <span className="text-xs text-muted-foreground">
              Hit <b>{fmtPct(free.hitRate)}</b> · {free.settled} settled
            </span>
          </div>
          <p className="text-xs text-muted-foreground tabular-nums">
            100u bankroll → <b className="text-foreground">{freeFinal != null ? `${freeFinal.toFixed(2)}u` : '-'}</b>
            {free.bankroll?.maxDrawdownPct != null && <> · max drawdown <b className="text-foreground">{free.bankroll.maxDrawdownPct.toFixed(1)}%</b></>}
          </p>
        </CardContent>
      </Card>
    </div>
  )
}

/** 4-column interactive comparison strip so free visitors can audit every grade's bankroll & ROI */
function GradeBankrollSelector({
  byGrade,
  active,
  onSelect,
}: {
  byGrade: Record<string, TopGradeBucket>
  active: GradeView
  onSelect: (g: GradeView) => void
}) {
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
          <Layers className="h-3.5 w-3.5 text-primary" />
          Compare verified bankroll &amp; ROI by Grade (click any tier to inspect all settled picks)
        </span>
      </div>
      <div className="grid grid-cols-2 gap-2.5 lg:grid-cols-4">
        {GRADE_META.map((g) => {
          const bucket = byGrade[g.id]
          const s = bucket?.summary
          const br = s?.bankroll
          const endVal = br?.final ?? (br?.points?.length ? br.points[br.points.length - 1].value : null)
          const selected = active === g.id
          return (
            <button
              key={g.id}
              type="button"
              onClick={() => onSelect(g.id)}
              className={cn(
                'text-left rounded-xl border p-3 sm:p-4 transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary',
                selected
                  ? 'border-primary bg-primary/[0.06] ring-1 ring-primary/30 shadow-xs'
                  : 'border-border bg-card hover:border-primary/40 hover:bg-muted/30',
              )}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="flex items-center gap-1.5 font-bold text-sm">
                  {g.pro && <Crown className="h-3.5 w-3.5 text-amber-500" />}
                  {g.title}
                </span>
                <Badge
                  variant={g.pro ? 'default' : 'secondary'}
                  className="text-[10px] px-1.5 py-0 h-5"
                >
                  {g.badge}
                </Badge>
              </div>
              <p className="text-[11px] text-muted-foreground mt-0.5">{g.subtitle}</p>

              <div className="mt-3 flex items-baseline justify-between gap-2 tabular-nums">
                <span className={cn(
                  'text-2xl font-bold',
                  (s?.roi ?? 0) > 0 && 'text-emerald-600 dark:text-emerald-400',
                  (s?.roi ?? 0) < 0 && 'text-red-600 dark:text-red-400',
                )}>
                  {fmtPct(s?.roi, true)}
                </span>
                <span className={cn(
                  'text-xs font-mono font-semibold',
                  (s?.profitUnits ?? 0) > 0 && 'text-emerald-600 dark:text-emerald-400',
                  (s?.profitUnits ?? 0) < 0 && 'text-red-600 dark:text-red-400',
                )}>
                  {fmtUnits(s?.profitUnits)}
                </span>
              </div>

              <div className="mt-2 grid grid-cols-2 gap-x-2 gap-y-1 border-t pt-2 text-[11px] text-muted-foreground tabular-nums">
                <span>Hit: <b className="text-foreground">{fmtPct(s?.hitRate)}</b></span>
                <span className="text-right">Settled: <b className="text-foreground">{s?.settled ?? 0}</b></span>
                <span>
                  Bankroll:{' '}
                  <b className={cn(
                    endVal != null && endVal > 100 && 'text-emerald-600 dark:text-emerald-400',
                    endVal != null && endVal < 100 && 'text-red-600 dark:text-red-400',
                    endVal == null && 'text-foreground',
                  )}>
                    {endVal != null ? `${endVal.toFixed(1)}u` : '-'}
                  </b>
                </span>
                <span className="text-right">
                  DD: <b className="text-foreground">{br?.maxDrawdownPct != null ? `${br.maxDrawdownPct.toFixed(1)}%` : '-'}</b>
                </span>
              </div>
            </button>
          )
        })}
      </div>
    </div>
  )
}

function SummaryTiles({ s }: { s: TopSummary }) {
  const tiles = [
    { label: 'Settled picks', value: `${s.settled} / ${s.picks}` },
    { label: 'Hit rate', value: fmtPct(s.hitRate) },
    { label: 'ROI (1-unit stake)', value: fmtPct(s.roi, true), tone: s.roi },
    { label: 'Profit', value: fmtUnits(s.profitUnits), tone: s.profitUnits },
  ]
  return (
    <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
      {tiles.map(t => (
        <Card key={t.label}>
          <CardContent className="p-4">
            <div className="text-xs text-muted-foreground">{t.label}</div>
            <div className={cn(
              'mt-1 text-xl font-bold tabular-nums',
              typeof t.tone === 'number' && t.tone > 0 && 'text-emerald-600 dark:text-emerald-400',
              typeof t.tone === 'number' && t.tone < 0 && 'text-red-600 dark:text-red-400',
            )}>{t.value}</div>
          </CardContent>
        </Card>
      ))}
      <div className="col-span-2 sm:col-span-1">
        <ClvTile clv={s.clv} />
      </div>
    </div>
  )
}

/** Methodology line (K8): headline is 2-way priced, the published-price figure is kept for honesty. */
function Methodology({ s }: { s: TopSummary }) {
  const w = topWithdrawn(s)
  return (
    <p className="text-xs text-muted-foreground">
      Flat 1-unit record, withdrawn picks excluded, hockey priced 2-way incl. OT.
      {s.roiAsStored != null && (
        <> At the prices as published the record is ROI {fmtPct(s.roiAsStored, true)} ({fmtUnits(s.profitUnitsAsStored)}).</>
      )}
      {(s.pricedAsStored ?? 0) > 0 && <> {s.pricedAsStored} settled picks could not be re-priced 2-way and count at the published price.</>}
      {w.n > 0 && <> {w.n} withdrawn picks are listed below with their reasons.</>}
      {' '}A draw on a winner pick counts as a loss. Small sample: results over a few days can swing a lot.
    </p>
  )
}

/** "Home vs Away" with each side linking to its team history + team/player avatar. */
function MatchTeams({
  match, sport, homeMedia, awayMedia,
}: { match: string; sport: string; homeMedia?: MediaInfo | null; awayMedia?: MediaInfo | null }) {
  const parts = match.split(/\s+vs\.?\s+/)
  if (parts.length !== 2) return <span className="font-medium">{match}</span>
  const medias = [homeMedia, awayMedia]
  return (
    <span className="inline-flex flex-wrap items-center gap-1.5 font-medium">
      {parts.map((name, i) => (
        <span key={i} className="inline-flex items-center gap-1">
          {i > 0 && <span className="mx-0.5 text-muted-foreground">vs</span>}
          <EntityAvatar name={name} sport={sport} media={medias[i]} size="xs" />
          <Link href={teamHref(name, sport)} rel="nofollow" className="hover:text-primary hover:underline" title={`Team history: ${name}`}>
            {name}
          </Link>
        </span>
      ))}
    </span>
  )
}

function TopWatchButton({ pick, date }: { pick: TopPick; date: string }) {
  const parts = String(pick.match || '').split(/\s+vs\.?\s+/)
  const home = parts[0]?.trim() || ''
  const away = parts[1]?.trim() || ''
  const key = watchlistKey(pick.sport, date, home, away)
  const isWatched = useWatchlistStore((s) => s.items.some((i) => i.key === key))
  const toggleWatch = useWatchlistStore((s) => s.toggle)

  if (!home || !away) return null

  return (
    <button
      type="button"
      onClick={() => {
        const added = toggleWatch({
          homeTeam: home,
          awayTeam: away,
          sport: pick.sport,
          league: pick.league,
          date,
          time: topKickoff(pick),
          pickLabel: !pick.selectionLocked && pick.pick ? pick.pick : undefined,
          pickOdds: !pick.selectionLocked ? (pick.odds2 ?? pick.odds ?? undefined) : undefined,
          grade: pick.grade,
        })
        toast(added ? `Saved ${home} vs ${away} to Saved Matches` : 'Removed from Saved Matches')
      }}
      aria-label={isWatched ? 'Remove from Saved Matches' : 'Save match to Watchlist'}
      title={isWatched ? 'Remove from Saved Matches' : 'Save match to Watchlist'}
      className={cn(
        'inline-flex h-6 w-6 shrink-0 items-center justify-center rounded transition-colors',
        isWatched
          ? 'text-amber-500 hover:bg-amber-500/15'
          : 'text-muted-foreground/50 hover:bg-muted hover:text-amber-500',
      )}
    >
      <Bookmark className={cn('h-3.5 w-3.5', isWatched && 'fill-current')} />
    </button>
  )
}

export default function TopPage() {
  const { fmtOdds } = useOddsFormat()
  const user = useAuthStore((s) => s.user)
  const initialized = useAuthStore((s) => s.initialized)
  const { isSubscriber: subActive } = useSubscription()
  const { data, isLoading, isError } = useQuery({
    queryKey: ['top-picks', user?.id ?? 'anon', subActive ? 'pro' : 'free'],
    queryFn: getTopPicks,
    enabled: initialized,
    staleTime: 60_000,
    refetchInterval: 300_000,
  })
  const isPro = Boolean(data?.isSubscriber || subActive)
  const [gradeView, setGradeView] = useState<GradeView>('A')
  const [visibleDaysCount, setVisibleDaysCount] = useState(5)
  const handleSelectGrade = (g: GradeView) => {
    setGradeView(g)
    setVisibleDaysCount(5)
  }

  const hasGradeSplit = Boolean(data?.byGrade && data.byGrade.A && data.byGrade.A.summary.settled > 0)
  const effectiveGrade: GradeView = hasGradeSplit ? gradeView : 'all'

  const activeSummary: TopSummary | undefined = data
    ? (data.byGrade?.[effectiveGrade]?.summary ?? data.summary)
    : undefined
  const activeBySport: Record<string, TopSummary> = data
    ? (data.byGrade?.[effectiveGrade]?.bySport ?? data.bySport)
    : {}
  const activeByMonth = data
    ? (data.byGrade?.[effectiveGrade]?.byMonth ?? data.byMonth ?? [])
    : []
  const activeMeta = GRADE_META.find((g) => g.id === effectiveGrade)

  const filteredDays = useMemo(() => {
    if (!data) return []
    return data.days
      .map((day) => {
        const picks = effectiveGrade === 'all'
          ? day.picks
          : day.picks.filter((p) => (p.grade || '').toUpperCase() === effectiveGrade)
        const locked = effectiveGrade === 'all'
          ? day.locked
          : (day.lockedByGrade?.[effectiveGrade] ?? 0)
        // Compute quick day summary over the filtered picks
        const settled = picks.filter((p) => ['won', 'lost', 'draw'].includes(topStatus(p)))
        const won = settled.filter((p) => topStatus(p) === 'won')
        const profit = won.reduce((acc, p) => acc + (p.odds2 ?? p.odds ?? 0), 0) - settled.length
        const dayRoi = settled.length ? (profit / settled.length) * 100 : null
        return {
          ...day,
          picks,
          locked,
          filteredWon: won.length,
          filteredSettled: settled.length,
          filteredRoi: effectiveGrade === 'all' ? day.summary.roi : dayRoi,
        }
      })
      .filter((day) => day.picks.length > 0 || day.locked > 0)
  }, [data, effectiveGrade])

  return (
    <div className="mx-auto max-w-6xl space-y-5 px-3 py-6 sm:px-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-bold tracking-tight sm:text-3xl">
            <Star className="h-6 w-6 text-primary" />
            Top Picks
          </h1>
          <p className="mt-1 max-w-3xl text-sm text-muted-foreground">
            Compare all 4 verified grade bankrolls side by side. Every settled and withdrawn pick
            stays public forever. Inspect Grade A (Pro), Grade B, Grade C, or the full archive.
          </p>
        </div>
        <Button asChild variant="outline" size="sm">
          <Link href="/how-to-use"><BookOpen className="mr-1.5 h-4 w-4" /> How to use our picks</Link>
        </Button>
      </div>

      <RiskDisclaimer />

      {isLoading && (
        <div className="flex items-center gap-2 text-sm text-muted-foreground">
          <Loader2 className="h-4 w-4 animate-spin" /> Loading…
        </div>
      )}
      {isError && (
        <div className="flex items-center gap-2 rounded-md border border-red-500/30 p-3 text-sm text-red-600" role="alert">
          <TriangleAlert className="h-4 w-4" /> Couldn’t load Top Picks.
        </div>
      )}

      {data && activeSummary && (
        <>
          {data.byPlan && (
            <PlanComparisonBanner
              pro={data.byPlan.pro?.summary}
              free={data.byPlan.free?.summary}
              isSubscriber={isPro}
              onSelectGrade={handleSelectGrade}
            />
          )}

          {data.byGrade && (
            <GradeBankrollSelector
              byGrade={data.byGrade}
              active={effectiveGrade}
              onSelect={handleSelectGrade}
            />
          )}

          <SummaryTiles s={activeSummary} />
          <Methodology s={activeSummary} />

          <BankrollChart
            bankroll={activeSummary.bankroll}
            label={activeMeta ? `${activeMeta.title} · ${activeMeta.badge}` : undefined}
          />

          <MonthlyPerformanceTable
            months={activeByMonth}
            total={activeSummary}
            title={activeMeta ? `Monthly Performance (${activeMeta.title})` : 'Monthly Performance'}
            subtitle="Settled 1-unit flat performance month by month, with the cumulative All-Time total at the bottom."
          />

          {Object.keys(activeBySport).length > 0 && (
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-base">
                  By sport {activeMeta ? `(${activeMeta.title})` : ''}
                </CardTitle>
              </CardHeader>
              <CardContent className="flex flex-wrap gap-2">
                {Object.entries(activeBySport)
                  .sort((a, b) => b[1].picks - a[1].picks)
                  .map(([sport, s]) => (
                    <Badge key={sport} variant="outline" className="gap-1.5 py-1">
                      <SportIcon sport={sport} className="h-3.5 w-3.5" />
                      {getSportConfig(sport).name}: {s.won}/{s.settled}
                      <span className={cn(
                        (s.roi ?? 0) > 0 && 'text-emerald-600 dark:text-emerald-400',
                        (s.roi ?? 0) < 0 && 'text-red-600 dark:text-red-400',
                      )}>{fmtPct(s.roi, true)}</span>
                    </Badge>
                  ))}
              </CardContent>
              {activeBySport.hockey && (
                <CardContent className="pt-0 text-xs text-muted-foreground">
                  Prices for hockey include overtime (2-way equivalent of the published 3-way price).
                </CardContent>
              )}
            </Card>
          )}

          {topTodayLine(data.todayStatus) && (
            <div className="rounded-md border border-border bg-muted/40 p-3 text-sm text-muted-foreground">
              {topTodayLine(data.todayStatus)}
            </div>
          )}
          <WithdrawnList days={filteredDays} totals={topWithdrawn(activeSummary)} />

          <ProofBar />

          {filteredDays.slice(0, visibleDaysCount).map(day => {
            const lockedList = (day.lockedPreviews ?? []).filter(
              lp => effectiveGrade === 'all' || (lp.grade || '').toUpperCase() === effectiveGrade,
            )
            return (
              <Card key={day.date}>
                <CardHeader className="pb-2">
                  <CardTitle className="flex flex-wrap items-baseline justify-between gap-2 text-base">
                    <span>{day.date}</span>
                    <span className="text-sm font-normal text-muted-foreground">
                      {effectiveGrade === 'all' ? day.summary.won : day.filteredWon}/
                      {effectiveGrade === 'all' ? day.summary.settled : day.filteredSettled} won · ROI{' '}
                      {fmtPct(day.filteredRoi, true)}
                    </span>
                  </CardTitle>
                  {day.summary.pending > 0 && effectiveGrade === 'all' && (
                    <CardDescription>{day.summary.pending} picks awaiting settlement</CardDescription>
                  )}
                </CardHeader>
                <CardContent className="space-y-3">
                  {day.picks.length > 0 && (
                    <ul className="divide-y">
                      {day.picks.map((p, i) => (
                        <li key={`${p.match}-${i}`} className="flex flex-col gap-2 py-3 text-sm">
                          <div className="flex items-start justify-between gap-2">
                            <div className="flex min-w-0 flex-1 items-start gap-2">
                              <TopWatchButton pick={p} date={day.date} />
                              <SportIcon sport={p.sport} className="mt-0.5 h-4 w-4 shrink-0" />
                              <LocalTime date={day.date} time={p.time} iso={p.kickoffUtc} className="mt-0.5 w-11 shrink-0 text-xs text-muted-foreground" />
                              <span className="min-w-0 flex-1">
                                <MatchTeams match={p.match} sport={p.sport} homeMedia={p.homeMedia} awayMedia={p.awayMedia} />
                                {p.league && <span className="ml-2 text-xs text-muted-foreground">{p.league}</span>}
                              </span>
                            </div>
                            <div className="flex shrink-0 items-center gap-1.5">
                              {p.grade && <Badge variant={p.grade === 'A' ? 'default' : 'secondary'}>{p.grade}</Badge>}
                              {p.result?.score && <span className="text-xs font-medium tabular-nums text-muted-foreground">{p.result.score}</span>}
                              <StatusBadge pick={p} />
                            </div>
                          </div>

                          <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5 pl-0 text-xs sm:pl-7 sm:text-sm">
                            {p.selectionLocked || !p.pick ? (
                              <span className="flex items-center gap-1 text-muted-foreground">
                                <Lock className="h-3.5 w-3.5" /> Selection hidden until kick-off
                              </span>
                            ) : (
                              <>
                                <span>Pick: <b>{p.pick}</b></span>
                                {p.oddsMarket === '2way_equiv' && p.odds2 ? (
                                  <span className="tabular-nums">@ {fmtOdds(p.odds2)} <span className="text-xs text-muted-foreground">incl. OT ({p.odds ? fmtOdds(p.odds) : '-'} 3-way)</span></span>
                                ) : (
                                  <span className="tabular-nums">@ {p.odds ? fmtOdds(p.odds) : '-'}</span>
                                )}
                              </>
                            )}
                            {(p.publishedAt || p.closingOdds) && !p.selectionLocked && (
                              <span className="font-mono text-[11px] tabular-nums text-muted-foreground">
                                Detected at <LocalTime date={day.date} iso={p.publishedAt} /> @ {fmtOdds(p.odds2 ?? p.odds)} → {fmtOdds(p.closingOdds ?? p.bestOdds ?? p.odds2 ?? p.odds)}
                              </span>
                            )}
                            <div className="ml-auto flex items-center gap-1.5">
                              {!p.selectionLocked && p.pick && (() => {
                                const [h, a] = String(p.match || '').split(/\s+vs\.?\s+|\s+[–-]\s+/i)
                                const home = (h || '').trim()
                                const away = (a || '').trim()
                                if (!home || !away) return null
                                return (
                                  <AddToPicksButton
                                    homeTeam={home}
                                    awayTeam={away}
                                    matchDate={day.date}
                                    matchTime={p.time}
                                    sport={p.sport}
                                    league={p.league}
                                    selection={p.pick}
                                    odds={p.odds2 ?? p.odds ?? 1.85}
                                    notes={`Top Pick${p.grade ? ` Grade ${p.grade}` : ''}`}
                                    compact
                                  />
                                )
                              })()}
                              <TopPickDetails pick={p} />
                            </div>
                          </div>
                        </li>
                      ))}
                    </ul>
                  )}
                  {day.locked > 0 && (
                    <GlassWall
                      items={lockedList.map((lp, idx) => ({
                        id: lp.id || `top-locked-${day.date}-${idx}`,
                        sport: lp.sport,
                        league: lp.league,
                        date: lp.date,
                        time: lp.time,
                        kickoffUtc: lp.kickoffUtc ?? lp.kickoff_utc,
                        grade: lp.grade,
                        odds: lp.odds,
                      }))}
                      totalLockedCount={day.locked}
                      freeShownCount={data.freePreviewCount ?? 3}
                    />
                  )}
                </CardContent>
              </Card>
            )
          })}
          {filteredDays.length > visibleDaysCount && (
            <div className="flex justify-center pt-2">
              <Button
                type="button"
                variant="outline"
                onClick={() => setVisibleDaysCount((c) => c + 10)}
              >
                Show older days ({filteredDays.length - visibleDaysCount} more)
              </Button>
            </div>
          )}
        </>
      )}

      <FreePickNewsletterBox source="top" compact />

      <SeoMethodologySection
        title="How PicklyPro Top Picks & Grade Tiers Work"
        intro="Top Picks is PicklyPro's audited daily selection ledger segmented into Grade A, Grade B, and Grade C conviction tiers. Every pick is timestamped before kick-off, checked against confirmed lineups, and graded publicly after full-time with flat-stake ROI and Closing Line Value (CLV)."
        highlights={[
          {
            heading: 'Grade A (Pro) vs Grade B & C (Free)',
            body: 'Grade A selections represent our highest-conviction model edges and are masked server-side before kick-off for PicklyPro Pass subscribers. Grade B and Grade C picks, plus the complete settled archive across all grades, remain open to every visitor.',
          },
          {
            heading: '2-Way Equivalent Pricing & Withdrawals',
            body: 'Ice hockey picks are priced 2-way including overtime for clean comparison, alongside the original published odds. When late lineup checks detect key player absences before kick-off, affected picks are withdrawn and logged transparently with their reason.',
          },
        ]}
        faqs={[
          {
            question: 'When do Grade A Top Picks become public?',
            answer: 'Every Grade A pick unlocks automatically with full team names, entry odds, closing odds, and official score once the match settles.',
          },
          {
            question: 'What is Closing Line Value (CLV)?',
            answer: 'CLV measures the percentage difference between the odds at publication and the sharp closing price just before kick-off. Positive CLV indicates the model beat the closing market.',
          },
          {
            question: 'Can I filter Top Picks by grade or sport?',
            answer: 'Yes. Click any Grade tier card (Grade A, Grade B, Grade C, or All) to compare verified bankroll curves, hit rates, max drawdown, and per-sport breakdowns.',
          },
        ]}
      />
    </div>
  )
}
