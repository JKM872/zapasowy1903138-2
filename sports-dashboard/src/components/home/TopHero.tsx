// ============================================================================
// TopHero – compact Top Picks command strip above the event board.
// Keeps the match list visible above the fold while highlighting today's Top
// Picks, verified hit rate, and an expandable recent-winners drawer.
// ============================================================================
'use client'
import { useState } from 'react'
import Link from 'next/link'
import { useQuery } from '@tanstack/react-query'
import {
  ArrowRight, CheckCircle2, ChevronDown, Crown, Lock, Star, XCircle,
} from 'lucide-react'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { getSportConfig } from '@/lib/constants'
import { SportIcon } from '@/components/shared/SportIcon'
import { LocalTime } from '@/components/shared/LocalTime'
import { useOddsFormat } from '@/store/oddsFormatStore'
import { getTopPicks, topTodayLine, type TopPick } from '@/lib/api'
import { EntityAvatar } from '@/components/match/SideAvatar'
import { AddToPicksButton } from '@/components/shared/AddToPicksButton'
import { useAuthStore } from '@/store/authStore'
import { useLang } from '@/store/languageStore'
import { useSubscription } from '@/hooks/useSubscription'

function splitMatch(match: string): [string, string] {
  const [h, a] = match.split(/\s+vs\.?\s+/i)
  return [h ?? match, a ?? '']
}

function PickCard({ p }: { p: TopPick }) {
  const { fmtOdds } = useOddsFormat()
  const [home, away] = splitMatch(p.match)
  const st = p.result?.status
  const pickOdds = p.oddsMarket === '2way_equiv' && p.odds2 ? p.odds2 : p.odds
  return (
    <div className="flex min-w-[240px] max-w-[290px] flex-1 flex-col gap-2 rounded-lg border border-border bg-card p-3">
      <div className="flex items-center justify-between gap-2 text-[11px] text-muted-foreground">
        <span className="flex min-w-0 items-center gap-1.5">
          <SportIcon sport={p.sport} colored className="h-3.5 w-3.5 shrink-0" />
          <span className="truncate">
            {getSportConfig(p.sport).name}
            {p.league ? ` · ${p.league}` : ''}
          </span>
        </span>
        <LocalTime date={p.date} time={p.time} iso={p.kickoffUtc} className="shrink-0" />
      </div>
      <div className="flex items-center gap-1.5 truncate text-sm font-semibold leading-snug" title={`${home} - ${away}`}>
        <EntityAvatar name={home} sport={p.sport} media={p.homeMedia} size="xs" />
        <span className="truncate">{home}</span>
        <span className="font-normal text-muted-foreground">-</span>
        {away && <EntityAvatar name={away} sport={p.sport} media={p.awayMedia} size="xs" />}
        <span className="truncate">{away}</span>
      </div>
      <div className="mt-auto flex items-center justify-between gap-2">
        <span className="min-w-0 truncate text-xs text-muted-foreground" title={p.pick}>
          Pick: <b className="text-foreground">{p.pick}</b>
        </span>
        <span className="shrink-0 rounded-md bg-primary/15 px-2 py-0.5 text-xs font-bold tabular-nums text-primary">
          {pickOdds ? fmtOdds(pickOdds) : '-'}
          {p.oddsMarket === '2way_equiv' && p.odds2 && <span className="ml-1 text-[10px] font-normal">OT</span>}
        </span>
      </div>
      <div className="flex items-center justify-between gap-2">
        {st === 'won' && (
          <span className="flex items-center gap-1 text-xs font-medium text-emerald-500">
            <CheckCircle2 className="h-3.5 w-3.5 shrink-0" /> Won {p.result?.score}
          </span>
        )}
        {(st === 'lost' || st === 'draw') && (
          <span className="flex items-center gap-1 text-xs font-medium text-rose-500">
            <XCircle className="h-3.5 w-3.5 shrink-0" /> Lost {p.result?.score}
          </span>
        )}
        {!st && away && p.pick && (
          <AddToPicksButton
            homeTeam={home}
            awayTeam={away}
            matchDate={p.date}
            matchTime={p.time}
            sport={p.sport}
            league={p.league}
            selection={p.pick}
            odds={pickOdds ?? 1.85}
            notes="Top Pick"
            compact
            className="ml-auto"
          />
        )}
      </div>
    </div>
  )
}

export function TopHero() {
  const user = useAuthStore(s => s.user)
  const initialized = useAuthStore(s => s.initialized)
  const { isSubscriber: subActive } = useSubscription()
  const { t } = useLang()
  const { data } = useQuery({
    queryKey: ['top-picks', user?.id ?? 'anon', subActive ? 'pro' : 'free'],
    queryFn: getTopPicks,
    enabled: initialized,
    staleTime: 60_000,
  })
  const [showWinners, setShowWinners] = useState(false)

  if (!data) return null

  const isPro = Boolean(data.isSubscriber || subActive)
  const s = data.summary
  const today = data.days[0]
  const lockedToday = today?.locked ?? 0
  const openToday = (today?.picks ?? []).filter(p => !p.result?.status)
  const recentWins = data.days
    .flatMap(d => d.picks)
    .filter(p => p.result?.status === 'won')
    .slice(0, 6)
  const statusLine = topTodayLine(data.todayStatus)

  return (
    <section className="border-b border-border/70 bg-surface-lowest">
      <div className="mx-auto max-w-[1700px] space-y-2 px-2 py-1.5 sm:px-4">
        {/* Ultra-slim 1-line verified ledger strip so matches sit immediately above the fold */}
        <div className="flex items-center gap-2 overflow-x-auto scrollbar-none">
          <div className="flex shrink-0 items-center gap-1.5">
            <Link
              href="/top"
              className="inline-flex items-center gap-1 rounded border border-gold-solid/80 bg-gold-tint px-2 py-0.5 text-[11px] font-bold text-on-gold-tint hover:opacity-90"
            >
              <Star className="h-3 w-3 shrink-0" />
              Top Picks
            </Link>
            {isPro && (
              <Link
                href="/grade-a"
                className="inline-flex items-center gap-1 rounded border border-gold-solid bg-gold-solid px-2 py-0.5 text-[11px] font-bold text-white hover:opacity-90"
              >
                <Crown className="h-3 w-3" />
                {t('Strefa Grade A', 'Grade A Hub')}{openToday.length > 0 ? ` · ${openToday.length}` : ''}
              </Link>
            )}
          </div>

          {/* Transparent settled summary pills */}
          {s.settled > 0 && (
            <Link
              href="/top"
              className="flex shrink-0 items-center gap-1.5 text-xs transition-opacity hover:opacity-90"
              title={t('Zobacz pełną historię, ROI, CLV i wykres bankrolla', 'View full settled record, ROI, CLV and bankroll chart')}
            >
              <span className="rounded bg-cobalt-tint px-2 py-0.5 font-mono text-[11px] font-bold tabular-nums text-on-cobalt-tint">
                {s.hitRate != null ? `${s.hitRate.toFixed(1)}%` : '-'} {t('skuteczności', 'Hit Rate')}
              </span>
              <span className="hidden rounded bg-ev-tint px-2 py-0.5 font-mono text-[11px] font-bold tabular-nums text-on-ev-tint sm:inline">
                {s.won}/{s.settled} {t('rozliczonych', 'settled')}
              </span>
            </Link>
          )}

          <span className="hidden text-xs text-muted-foreground xl:inline">
            {statusLine && lockedToday === 0 && openToday.length === 0
              ? statusLine
              : t('Każdy rozliczony typ jest w 100% publiczny', 'Every settled pick stays public')}
          </span>

          <div className="ml-auto flex shrink-0 items-center gap-2">
            <Link
              href="/top"
              className="hidden items-center gap-1 text-xs font-bold text-primary hover:underline lg:inline-flex"
            >
              {t('Publiczne wyniki', 'Public Ledger')} <ArrowRight className="h-3 w-3" />
            </Link>
            {recentWins.length > 0 && (
              <Button
                type="button"
                variant="ghost"
                size="sm"
                onClick={() => setShowWinners(v => !v)}
                className="h-6 gap-1 px-2 text-xs text-muted-foreground hover:text-foreground"
                aria-expanded={showWinners}
              >
                <CheckCircle2 className="h-3.5 w-3.5 text-ev-solid" />
                <span className="hidden sm:inline">{t('Ostatnie trafienia', 'Recent winners')}</span>
                <span className="sm:hidden">{t('Trafione', 'Wins')}</span>
                <span className="font-mono tabular-nums opacity-75">({recentWins.length})</span>
                <ChevronDown className={cn('h-3.5 w-3.5 transition-transform', showWinners && 'rotate-180')} />
              </Button>
            )}

            {!isPro && lockedToday > 0 && (
              <Button asChild size="sm" className="h-6 gap-1 border border-gold-solid bg-gold-solid px-2 text-[11px] font-bold text-white hover:opacity-90">
                <Link href="/pricing">
                  <Crown className="h-3 w-3" />
                  <span>{t(`Odblokuj Grade A (${lockedToday})`, `Unlock Grade A (${lockedToday})`)}</span>
                </Link>
              </Button>
            )}
          </div>
        </div>

        {/* Subscriber's open picks for today stay immediately visible */}
        {isPro && openToday.length > 0 && (
          <div className="flex gap-2.5 overflow-x-auto pb-1 scrollbar-none">
            {openToday.map((p, i) => <PickCard key={`${p.match}-${i}`} p={p} />)}
          </div>
        )}

        {/* Expandable recent winners drawer — hidden by default so board sits above the fold */}
        {showWinners && recentWins.length > 0 && (
          <div className="border-t border-border/60 pt-2.5">
            <div className="mb-2 flex items-center justify-between">
              <h2 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                Recent settled winners
              </h2>
              <Link href="/top" className="flex items-center gap-1 text-xs font-medium text-primary hover:underline">
                Full history &amp; bankroll <ArrowRight className="h-3 w-3" />
              </Link>
            </div>
            <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
              {recentWins.map((p, i) => <PickCard key={`${p.match}-${i}`} p={p} />)}
            </div>
          </div>
        )}
      </div>
    </section>
  )
}
