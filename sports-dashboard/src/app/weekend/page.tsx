// ============================================================================
// Weekend Slip – 2-3 suggested Fri-Sun accumulators (max 3 legs) built from
// TOP picks + Fan Favourites whose price passes our standard odds limit.
// Pending legs are returned only to subscribers; settled legs, finished slips
// and the slip record are public.
// ============================================================================
'use client'

import { useState } from 'react'
import Link from 'next/link'
import { useQuery } from '@tanstack/react-query'
import { CalendarDays, Check, CheckCircle2, Circle, Crown, Loader2, Lock, MinusCircle, TicketPlus, TriangleAlert, XCircle } from 'lucide-react'
import { toast } from 'sonner'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { getSportConfig } from '@/lib/constants'
import { SportIcon } from '@/components/shared/SportIcon'
import { LocalTime } from '@/components/shared/LocalTime'
import { GlassWall } from '@/components/shared/GlassWall'
import { SeoMethodologySection } from '@/components/shared/SeoMethodologySection'
import { useOddsFormat } from '@/store/oddsFormatStore'
import { getWeekendSlip, type WeekendLeg, type WeekendSlip } from '@/lib/api'
import { OddsMoveBadge, TeamNewsBadge } from '@/components/match/PickSignals'
import { EntityAvatar } from '@/components/match/SideAvatar'
import { AddToPicksButton, normalizePickSelection } from '@/components/shared/AddToPicksButton'
import { useAuthStore } from '@/store/authStore'
import { useSubscription } from '@/hooks/useSubscription'
import { useCreateBet } from '@/hooks/useMatches'
import { AuthDialog } from '@/components/auth/AuthDialog'

function pct(v: number | null | undefined, signed = false) {
  if (v === null || v === undefined) return '-'
  return `${signed && v > 0 ? '+' : ''}${v.toFixed(1)}%`
}

const LEG_STATUS = {
  won: { icon: CheckCircle2, label: 'Won', cls: 'text-emerald-600 dark:text-emerald-400' },
  lost: { icon: XCircle, label: 'Lost', cls: 'text-red-600 dark:text-red-400' },
  pending: { icon: Circle, label: 'Pending', cls: 'text-muted-foreground' },
  withdrawn: { icon: MinusCircle, label: 'Withdrawn', cls: 'text-amber-600 dark:text-amber-400' },
} as const

const SLIP_STATUS: Record<WeekendSlip['status'], { label: string; cls: string }> = {
  pending: { label: 'Pending', cls: 'bg-muted text-muted-foreground' },
  adjusted: { label: 'Adjusted', cls: 'bg-amber-500/15 text-amber-600 dark:text-amber-400' },
  won: { label: 'Won', cls: 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-400' },
  lost: { label: 'Lost', cls: 'bg-red-500/15 text-red-600 dark:text-red-400' },
  void: { label: 'Void', cls: 'bg-muted text-muted-foreground' },
}

const BOOKMAKER_NAMES: Record<string, string> = {
  pinnacle: 'Pinnacle',
  oddssafari: 'Market Feed',
  livesport: 'Market Consensus',
  superbet: 'Superbet',
}

function formatBookmaker(name?: string | null): string {
  if (!name) return ''
  return BOOKMAKER_NAMES[name.toLowerCase()] ?? name
}

function LegRow({ l }: { l: WeekendLeg }) {
  const { fmtOdds } = useOddsFormat()
  const st = LEG_STATUS[l.status] ?? LEG_STATUS.pending
  const Icon = st.icon
  return (
    <div className={cn('flex flex-wrap items-center gap-x-3 gap-y-1.5 rounded-md border p-3 text-sm', l.status === 'withdrawn' && 'opacity-70')}>
      <Icon className={cn('h-4 w-4 shrink-0', st.cls)} aria-label={st.label} />
      <SportIcon sport={l.sport} className="h-4 w-4 shrink-0" />
      <LocalTime date={l.date} iso={l.kickoff} includeWeekday className="w-24 shrink-0 text-muted-foreground" />
      {l.locked ? (
        <span className="flex flex-1 items-center gap-1 text-muted-foreground">
          <Lock className="h-3.5 w-3.5" /> {getSportConfig(l.sport).name} leg{l.league ? ` · ${l.league}` : ''} · Server-gated
          {l.status === 'withdrawn' && l.withdrawnReason && <span className="ml-2 text-amber-600">withdrawn: {l.withdrawnReason}</span>}
        </span>
      ) : (
        <>
          <span className="min-w-0 flex-1">
            <span className={cn('inline-flex flex-wrap items-center gap-1.5 font-medium', l.status === 'withdrawn' && 'line-through')}>
              {l.home && l.away ? (
                <>
                  <span className="inline-flex items-center gap-1">
                    <EntityAvatar name={l.home} sport={l.sport} media={l.homeMedia} size="xs" />
                    {l.home}
                  </span>
                  <span className="text-muted-foreground">vs</span>
                  <span className="inline-flex items-center gap-1">
                    <EntityAvatar name={l.away} sport={l.sport} media={l.awayMedia} size="xs" />
                    {l.away}
                  </span>
                </>
              ) : (
                l.match
              )}
            </span>
            {l.league && <span className="ml-2 text-xs text-muted-foreground">{l.league}</span>}
            <span className="mt-0.5 block text-xs text-muted-foreground">
              Pick <b className="text-foreground">{l.pick}</b>
              {' · '}{l.source === 'top+fan' ? 'TOP + Fan Favourite' : l.source === 'top' ? 'TOP pick' : 'Fan Favourite'}
              {l.fanPct != null && ` · fans ${l.fanPct.toFixed(0)}%`}
              {l.modelProb != null && ` · model ${(l.modelProb * 100).toFixed(0)}%`}
              {` · implied ${pct(l.impliedPct)}`}
              {l.edgePct != null && <span className={cn(l.edgePct > 0 ? 'text-emerald-600' : 'text-red-600')}>{` · edge ${pct(l.edgePct, true)}`}</span>}
              {l.availability && l.availability !== 'unknown' && ` · line-up ${l.availability}`}
              {l.oddsMove && <> · <OddsMoveBadge move={l.oddsMove} /></>}
              {l.teamNews && <> · <TeamNewsBadge news={l.teamNews} /></>}
              {l.status === 'withdrawn' && l.withdrawnReason && <span className="text-amber-600">{` · withdrawn: ${l.withdrawnReason}`}</span>}
            </span>
          </span>
          <div className="flex flex-col items-end gap-0.5 text-right tabular-nums">
            <span className="font-bold">{l.price ? fmtOdds(l.price) : '-'}</span>
            {(l.bookmaker || l.limit) && (
              <span className="text-[11px] text-muted-foreground">
                {l.bookmaker ? formatBookmaker(l.bookmaker) : ''}
                {l.bookmaker && l.limit ? ' · ' : ''}
                {l.limit ? `min ${fmtOdds(l.limit.min)}` : ''}
              </span>
            )}
          </div>
          <span className={cn('w-20 text-right text-xs font-medium', st.cls)}>{st.label}{l.score ? ` ${l.score}` : ''}</span>
          {!l.locked && l.status !== 'withdrawn' && l.pick && (() => {
            const [splitH, splitA] = (l.match || '').split(/\s+vs\.?\s+|\s+[–-]\s+/i)
            const home = l.home || splitH || l.match
            const away = l.away || splitA || ''
            if (!home || !away) return null
            return (
              <AddToPicksButton
                homeTeam={home}
                awayTeam={away}
                matchDate={l.date}
                sport={l.sport}
                league={l.league}
                selection={l.pick}
                odds={l.price ?? 1.85}
                notes="Weekend Slip"
                compact
              />
            )
          })()}
        </>
      )}
    </div>
  )
}

function SlipCard({ s, stakePct }: { s: WeekendSlip; stakePct: number }) {
  const { fmtOdds } = useOddsFormat()
  const user = useAuthStore((st) => st.user)
  const createBet = useCreateBet()
  const [authOpen, setAuthOpen] = useState(false)
  const [addingAll, setAddingAll] = useState(false)
  const [addedAll, setAddedAll] = useState(false)

  const st = SLIP_STATUS[s.status] ?? SLIP_STATUS.pending
  const live = s.legs.filter(l => l.status !== 'withdrawn').length
  const unlockedLegs = s.legs.filter(l => !l.locked)
  const lockedCount = s.legs.length - unlockedLegs.length
  const pendingSaveable = unlockedLegs.filter(l => l.status === 'pending' && l.pick)

  const handleAddAllLegs = async () => {
    if (!user) {
      setAuthOpen(true)
      return
    }
    if (addingAll || pendingSaveable.length === 0) return
    setAddingAll(true)
    let okCount = 0
    for (const l of pendingSaveable) {
      const [splitH, splitA] = (l.match || '').split(/\s+vs\.?\s+|\s+[–-]\s+/i)
      const home = (l.home || splitH || l.match || '').trim()
      const away = (l.away || splitA || '').trim()
      if (!home || !away || !l.pick) continue
      try {
        await createBet.mutateAsync({
          home_team: home,
          away_team: away,
          match_date: l.date,
          sport: l.sport,
          league: l.league || undefined,
          bet_selection: normalizePickSelection(l.pick, home, away),
          odds_at_bet: l.price && l.price >= 1.01 ? l.price : 1.85,
          stake: 10,
          notes: `Weekend Slip ${s.id}`,
        })
        okCount += 1
      } catch {
        // continue remaining legs
      }
    }
    setAddingAll(false)
    if (okCount > 0) {
      setAddedAll(true)
      toast.success(`Added ${okCount} ${okCount === 1 ? 'leg' : 'legs'} to My Picks`)
    } else {
      toast.error('Could not add slip legs to My Picks')
    }
  }

  return (
    <Card>
      <CardHeader className="pb-2">
        <CardTitle className="flex flex-wrap items-center justify-between gap-2 text-base">
          <span className="flex items-center gap-2">
            Slip {s.id.replace(/^S/, '')}
            <span className={cn('rounded px-2 py-0.5 text-xs font-medium', st.cls)}>{st.label}</span>
            <span className="text-sm font-normal text-muted-foreground">{live} legs{s.adjusted ? ' (after withdrawal)' : ''}</span>
          </span>
          <span className="flex flex-wrap items-center gap-3 text-sm font-normal tabular-nums">
            <span>Combined odds <b>{s.combinedOdds ? fmtOdds(s.combinedOdds) : '-'}</b></span>
            <span className="text-muted-foreground">implied {pct(s.combinedImpliedPct)}</span>
            {s.combinedModelProb != null && (
              <span className="text-muted-foreground" title="Product of leg model probabilities. The model is not calibrated and overstates confidence.">
                model {pct(s.combinedModelProb * 100)} (uncalibrated)
              </span>
            )}
            <Badge variant="outline">Stake {stakePct}% bankroll</Badge>
            {pendingSaveable.length > 0 && (
              <Button
                type="button"
                size="sm"
                variant={addedAll ? 'secondary' : 'outline'}
                className="h-7 gap-1 px-2 text-xs"
                disabled={addingAll}
                onClick={handleAddAllLegs}
              >
                {addingAll ? <Loader2 className="h-3 w-3 animate-spin" /> : addedAll ? <Check className="h-3 w-3 text-emerald-500" /> : <TicketPlus className="h-3 w-3" />}
                {addedAll ? 'All legs added' : 'Add all legs to My Picks'}
              </Button>
            )}
          </span>
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-2">
        {unlockedLegs.map(l => <LegRow key={l.id} l={l} />)}
        <AuthDialog open={authOpen} onOpenChange={setAuthOpen} />
        {lockedCount > 0 && (
          <div className="flex items-center justify-between rounded-md border border-dashed border-amber-500/35 bg-amber-500/[0.04] px-3 py-2 text-xs text-muted-foreground">
            <span className="flex items-center gap-1.5">
              <Lock className="h-3.5 w-3.5 text-amber-500" />
              +{lockedCount} remaining slip leg{lockedCount === 1 ? '' : 's'} gated in Glass Wall below
            </span>
          </div>
        )}
      </CardContent>
    </Card>
  )
}

export default function WeekendPage() {
  const { fmtOdds } = useOddsFormat()
  const user = useAuthStore(s => s.user)
  const initialized = useAuthStore(s => s.initialized)
  const { isSubscriber: subActive } = useSubscription()
  const { data, isLoading, isError } = useQuery({
    queryKey: ['weekend-slip', user?.id ?? 'anon', subActive ? 'pro' : 'free'],
    queryFn: getWeekendSlip,
    enabled: initialized,
    staleTime: 60_000,
    refetchInterval: 300_000,
  })
  const current = data?.weekends.find(w => w.friday === data.current)
  const past = data?.weekends.filter(w => w.friday !== data.current) ?? []
  const locked = current?.slips.reduce((n, s) => n + (s.locked ?? 0), 0) ?? 0
  const lockedLegs = current?.slips.flatMap(s => s.legs.filter(l => l.locked)) ?? []
  const r = data?.record

  return (
    <div className="mx-auto max-w-5xl space-y-5 px-3 py-6 sm:px-4">
      <div>
        <h1 className="flex items-center gap-2 text-2xl font-bold tracking-tight sm:text-3xl">
          <CalendarDays className="h-6 w-6 text-primary" /> Weekend Slip
        </h1>
        <p className="mt-1 max-w-3xl text-sm text-muted-foreground">
          Up to three Friday-Sunday accumulators of at most {data?.maxLegs ?? 3} legs, combining the weekend’s strongest TOP picks
          and Fan Favourites. Every leg passes our standard odds limit, comes from a different match and league, and is
          re-checked before kick-off: a leg whose key players are out is withdrawn and the slip is shown as adjusted.
        </p>
      </div>

      {/* Single concise note — general risk disclaimer already sits in the footer */}
      <div className="flex gap-2.5 rounded-lg border border-amber-500/35 bg-amber-500/10 p-3 text-xs leading-relaxed text-muted-foreground" role="note">
        <TriangleAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-500" />
        <p>
          <strong className="text-foreground">Accumulators carry higher variance.</strong>{' '}
          {data?.note ?? 'Accumulators multiply the bookmaker margin with every leg and lose more often than singles.'}{' '}
          <Link href="/how-to-use" className="text-primary underline-offset-2 hover:underline">How to use our picks</Link>
        </p>
      </div>

      {isLoading && <div className="flex items-center gap-2 text-sm text-muted-foreground"><Loader2 className="h-4 w-4 animate-spin" /> Loading…</div>}
      {isError && (
        <div className="flex items-center gap-2 rounded-md border border-red-500/30 p-3 text-sm text-red-600" role="alert">
          <TriangleAlert className="h-4 w-4" /> Couldn’t load the Weekend Slip.
        </div>
      )}

      {data && (
        <>
          {current && current.slips.length > 0 && (
            <Card>
              <CardContent className="flex flex-wrap items-center justify-between gap-3 pt-4 text-sm">
                <span>
                  <b className="text-lg">{current.slips.length}</b> slips this weekend
                  {' · '}{current.slips.reduce((n, s) => n + s.legs.length, 0)} legs
                  {(() => {
                    const odds = current.slips.map(s => s.combinedOdds).filter((o): o is number => !!o)
                    return odds.length ? ` · combined odds ${fmtOdds(Math.min(...odds))}-${fmtOdds(Math.max(...odds))}` : ''
                  })()}
                  {!data.isSubscriber && locked > 0 && <span> · <b>{locked}</b> legs locked until settled</span>}
                </span>
                {!data.isSubscriber && locked > 0 && (
                  <Button asChild size="sm"><Link href="/pricing"><Crown className="mr-1.5 h-4 w-4" /> Get Premium</Link></Button>
                )}
              </CardContent>
            </Card>
          )}
          {(r?.slips ?? 0) === 0 && (
            <p className="text-xs text-muted-foreground">
              The slip record is building up since the first Weekend Slip ({data.weekends.at(-1)?.friday ?? data.current}).
              Legs become public with teams, picks and results as soon as they are settled.
            </p>
          )}
          <Card>
            <CardHeader className="pb-2"><CardTitle className="text-base">Public record of past slips (flat 1 unit on combined odds)</CardTitle></CardHeader>
            <CardContent className="flex flex-wrap gap-x-8 gap-y-2 text-sm tabular-nums">
              <span>Slips won <b>{r?.won ?? 0}/{r?.slips ?? 0}</b></span>
              <span>Hit rate <b>{pct(r?.hitPct)}</b></span>
              <span>ROI <b className={cn((r?.roiPct ?? 0) > 0 ? 'text-emerald-600' : (r?.roiPct ?? 0) < 0 ? 'text-red-600' : '')}>{pct(r?.roiPct, true)}</b></span>
              <span>Legs won <b>{r?.legsWon ?? 0}/{r?.legs ?? 0}</b></span>
              {(r?.void ?? 0) > 0 && <span className="text-muted-foreground">{r?.void} void</span>}
            </CardContent>
          </Card>

          <h2 className="text-lg font-semibold">This weekend{current ? ` · from ${current.friday}` : ''}</h2>
          {current && current.slips.length > 0 ? (
            <>
              {current.slips.map(s => <SlipCard key={s.id} s={s} stakePct={data.stakePct} />)}
              {lockedLegs.length > 0 && !data.isSubscriber && (
                <GlassWall
                  items={lockedLegs.map(l => ({
                    id: l.id,
                    sport: l.sport,
                    league: l.league,
                    date: l.date,
                    kickoffUtc: l.kickoff,
                    edgePct: l.edgePct,
                    grade: l.grade,
                  }))}
                  totalLockedCount={locked || lockedLegs.length}
                  freeShownCount={data.freePreviewCount ?? 3}
                />
              )}
            </>
          ) : (
            <p className="text-sm text-muted-foreground">
              No slip yet. Slips are built on Friday, Saturday and Sunday mornings when enough legs pass the odds limits.
            </p>
          )}

          {past.length > 0 && <h2 className="text-lg font-semibold">Past weekends</h2>}
          {past.map(w => (
            <div key={w.friday} className="space-y-2">
              <h3 className="text-sm font-medium text-muted-foreground">Weekend from {w.friday}</h3>
              {w.slips.map(s => <SlipCard key={s.id} s={s} stakePct={data.stakePct} />)}
            </div>
          ))}
        </>
      )}

      <SeoMethodologySection
        title="How PicklyPro Weekend Slips Are Constructed"
        intro="Weekend Slip builds up to three structured Friday-to-Sunday multi-leg slips combining the highest-rated Top Picks and Fan Favourites across distinct matches and leagues. Every leg is re-checked before kick-off for lineups and price integrity."
        highlights={[
          {
            heading: 'Independent Match & League Diversification',
            body: 'Each slip caps leg count to limit compounded bookmaker margin and selects every leg from a separate match and league so a single fixture disruption cannot sink multiple legs at once.',
          },
          {
            heading: 'Pre-Kickoff Lineup Withdrawals & Public Ledger',
            body: 'If confirmed team news reveals key player absences before kick-off, the affected leg is withdrawn and the slip adjusts transparently. All completed weekends remain permanently visible with combined odds and flat 1-unit ROI.',
          },
        ]}
        faqs={[
          {
            question: 'When are Weekend Slips published?',
            answer: 'Slips are generated automatically on Friday, Saturday, and Sunday mornings once enough qualifying legs clear our minimum odds limits.',
          },
          {
            question: 'Why does PicklyPro warn about accumulator variance?',
            answer: 'Multi-leg accumulators multiply the bookmaker margin with every leg and experience longer losing streaks than single bets. PicklyPro highlights this risk openly so users size stakes responsibly.',
          },
          {
            question: 'Which Weekend Slip legs are free vs Pro?',
            answer: 'Settled past weekends and free Grade B/C preview legs are open to everyone. Pending Grade A legs unlock before kick-off with PicklyPro Pass.',
          },
        ]}
      />
    </div>
  )
}
