// ============================================================================
// Fan Favourites – SofaScore Fan Vote favourites (>= 70%; 1X2 sports >= 60%
// when both teams' form is present, at least 30 votes) whose price passes our standard odds limit.
// Pending picks are returned only to subscribers; settled picks and the
// record (hit rate + flat-stake ROI per sport and per Fan Vote band) are public.
// ============================================================================
'use client'

import { useMemo, useState } from 'react'
import Link from 'next/link'
import { useQuery } from '@tanstack/react-query'
import { Loader2, Lock, TriangleAlert, Users } from 'lucide-react'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { getSportConfig } from '@/lib/constants'
import { SportIcon } from '@/components/shared/SportIcon'
import { LocalTime } from '@/components/shared/LocalTime'
import { useOddsFormat } from '@/store/oddsFormatStore'
import { getFanFavourites, teamHref, type FanLastMatch, type FanPick, type FanRecentMatch, type FanRecord } from '@/lib/api'
import { useAuthStore } from '@/store/authStore'
import { useSubscription } from '@/hooks/useSubscription'
import { RiskDisclaimer } from '@/components/top/RiskDisclaimer'
import { OddsMoveBadge, OddsMoveLine, TeamNewsBadge, TeamNewsLine } from '@/components/match/PickSignals'
import { EntityAvatar } from '@/components/match/SideAvatar'
import { AddToPicksButton } from '@/components/shared/AddToPicksButton'
import { SeoMethodologySection } from '@/components/shared/SeoMethodologySection'

const SPORTS = ['football', 'basketball', 'hockey', 'tennis', 'volleyball', 'handball', 'baseball', 'rugby', 'table_tennis']
const ALL = 'all'
const BANDS = ['60-70', '70-80', '80-90', '90+']

function pct(v: number | null | undefined, signed = false) {
  if (v === null || v === undefined) return '-'
  return `${signed && v > 0 ? '+' : ''}${v.toFixed(1)}%`
}

function tone(v: number | null | undefined) {
  return cn((v ?? 0) > 0 && 'text-emerald-600 dark:text-emerald-400', (v ?? 0) < 0 && 'text-red-600 dark:text-red-400')
}

function Form({ s }: { s?: string }) {
  if (!s) return <span className="text-muted-foreground">-</span>
  return (
    <span className="inline-flex gap-0.5">
      {s.split('').slice(0, 6).map((c, i) => (
        <span key={i} className={cn('inline-flex h-4 w-4 items-center justify-center rounded-sm text-[10px] font-bold text-white',
          c === 'W' ? 'bg-emerald-500' : c === 'L' ? 'bg-red-500' : 'bg-zinc-400')}>{c}</span>
      ))}
    </span>
  )
}

function lastH2h(p: FanPick) {
  const last = p.h2h?.last
  if (last && last !== 'No previous meetings') return last
  return [p.h2h?.lastDate, p.h2h?.lastScore].filter(Boolean).join(' ') || '-'
}

function hasLastMatch(m?: FanLastMatch | null) {
  return Boolean(m && (m.date || m.result || m.score))
}

function LastMatch({ m }: { m?: FanLastMatch | null }) {
  if (!hasLastMatch(m)) return <div className="text-muted-foreground">-</div>
  return (
    <div className="flex items-center gap-2 tabular-nums">
      {m?.date && <span>{m.date}</span>}
      {m?.result && <Form s={m.result} />}
      {m?.score && <span>{m.score}</span>}
    </div>
  )
}

function duration(min?: number | null) {
  return min ? `${Math.floor(min / 60)}h${String(min % 60).padStart(2, '0')}` : null
}

function RecentMatches({ title, rows }: { title: string; rows?: FanRecentMatch[] }) {
  if (!rows?.length) return null
  return (
    <div>
      <div className="text-muted-foreground">{title}</div>
      {rows.map((m, i) => (
        <div key={i} className="flex flex-wrap items-center gap-x-2 tabular-nums">
          <span>{m.date}</span>
          {m.result && <Form s={m.result} />}
          <span>{m.venue === 'H' ? 'vs' : '@'} {m.opponent}</span>
          {m.score && <span>{m.score}</span>}
          {duration(m.durationMin) && <span className="text-muted-foreground">⏱ {duration(m.durationMin)}</span>}
          {m.round && <span className="text-muted-foreground">({m.round})</span>}
        </div>
      ))}
    </div>
  )
}

function Details({ p }: { p: FanPick }) {
  const d = p.details
  if (!d) return null
  const head = [d.category, d.tournament, d.round, d.surface].filter(Boolean).join(' · ')
  return (
    <div className="grid gap-x-6 gap-y-2 border-t pt-2 text-xs sm:grid-cols-2">
      {head && <div className="sm:col-span-2"><span className="text-muted-foreground">Tournament / round: </span><b>{head}</b></div>}
      <RecentMatches title={`Last matches ${p.team ?? ''}`} rows={d.team} />
      <RecentMatches title={`Last matches ${(p.side === 'home' ? p.away : p.home) || 'opponent'}`} rows={d.opponent} />
    </div>
  )
}

const AVAIL: Record<string, { label: string; cls: string }> = {
  ok: { label: 'Line-up OK', cls: 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-400' },
  warn: { label: 'Absences', cls: 'bg-amber-500/15 text-amber-600 dark:text-amber-400' },
  out: { label: 'Key players out', cls: 'bg-red-500/15 text-red-600 dark:text-red-400' },
  unknown: { label: 'Line-ups unverified', cls: 'bg-muted text-muted-foreground' },
}

function ResultBadge({ p }: { p: FanPick }) {
  const st = p.result?.status
  if (!st) return <span className="rounded bg-muted px-2 py-0.5 text-xs text-muted-foreground">Pending</span>
  if (st === 'void') return <span className="rounded bg-muted px-2 py-0.5 text-xs text-muted-foreground">Void (not counted)</span>
  return (
    <span className={cn('rounded px-2 py-0.5 text-xs font-medium', st === 'won'
      ? 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-400' : 'bg-red-500/15 text-red-600 dark:text-red-400')}>
      {st === 'won' ? 'Won' : p.result?.draw ? 'Draw (lost)' : 'Lost'}{p.result?.score ? ` ${p.result.score}` : ''}
    </span>
  )
}

function LockedCard({ p }: { p: FanPick }) {
  const isGradeA = (p.grade ?? '').toUpperCase() === 'A'
  return (
    <div className="flex flex-wrap items-center gap-3 rounded-md border border-dashed border-amber-500/35 bg-amber-500/[0.03] p-3 text-sm">
      <SportIcon sport={p.sport} className="h-4 w-4 shrink-0" />
      <LocalTime date={p.date} time={p.time} iso={p.kickoff} includeWeekday className="text-muted-foreground" />
      <span className="min-w-0 flex-1 truncate text-muted-foreground">{p.league || 'Match hidden until settled'}</span>
      {isGradeA && (
        <Badge variant="outline" className="border-amber-500/40 bg-amber-500/10 text-amber-500">
          Grade A
        </Badge>
      )}
      <Badge variant="outline">Fans {p.band}%</Badge>
      <Link
        href="/pricing"
        className="inline-flex items-center gap-1 rounded-md border border-amber-500/40 bg-amber-500/10 px-2.5 py-1 text-xs font-medium text-amber-500 transition-colors hover:bg-amber-500/20"
      >
        <Lock className="h-3.5 w-3.5" /> Unlock PicklyPro Pass
      </Link>
    </div>
  )
}

function PickCard({ p }: { p: FanPick }) {
  const { fmtOdds } = useOddsFormat()
  const av = AVAIL[p.availability?.verdict ?? 'unknown'] ?? AVAIL.unknown
  const sideOdds = p.side ? p.odds?.[p.side] : null
  const h2hLast = lastH2h(p)
  const opponentName = (p.side === 'home' ? p.away : p.home) || 'opponent'
  return (
    <div className="space-y-2 rounded-md border p-3 text-sm">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <SportIcon sport={p.sport} className="h-4 w-4 shrink-0" />
        <LocalTime date={p.date} time={p.time} iso={p.kickoff} includeWeekday className="text-muted-foreground" />
        <span className="inline-flex min-w-0 flex-1 flex-wrap items-center gap-1.5 font-medium">
          {[
            { name: p.home, media: p.homeMedia },
            { name: p.away, media: p.awayMedia },
          ].map(({ name, media }, i) => (
            <span key={i} className="inline-flex items-center gap-1">
              {i > 0 && <span className="mx-0.5 text-muted-foreground">vs</span>}
              {name && <EntityAvatar name={name} sport={p.sport} media={media} size="xs" />}
              <Link href={teamHref(name ?? '', p.sport)} rel="nofollow" className={cn('hover:underline', name === p.team && 'text-primary')}>{name}</Link>
            </span>
          ))}
          {p.league && <span className="ml-1 text-xs font-normal text-muted-foreground">{p.league}</span>}
        </span>
        {p.status === 'watch' && <Badge variant="outline" title="No settled record for this sport yet (not staked)">Watch only</Badge>}
        <ResultBadge p={p} />
      </div>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
        <span className="text-lg font-bold tabular-nums">
          {typeof p.fanPct === 'number' && Number.isFinite(p.fanPct) ? `${p.fanPct.toFixed(0)}%` : '-'}
        </span>
        <span>fans back <b>{p.team}</b></span>
        <Badge variant="secondary">{p.band}%</Badge>
        <span className="text-xs text-muted-foreground">{p.votes?.toLocaleString()} votes</span>
      </div>
      <div className="grid gap-x-6 gap-y-1 text-xs sm:grid-cols-2 lg:grid-cols-4">
        <div>
          <div className="text-muted-foreground">1 / X / 2</div>
          <div className="tabular-nums">
            {p.odds?.home ? fmtOdds(p.odds.home) : '-'} / {p.odds?.draw ? fmtOdds(p.odds.draw) : '-'} / {p.odds?.away ? fmtOdds(p.odds.away) : '-'}
          </div>
        </div>
        <div>
          <div className="text-muted-foreground">Best price ({p.team})</div>
          <div className="tabular-nums">
            <b>{p.bestPrice?.price ? fmtOdds(p.bestPrice.price) : '-'}</b>
            {p.bestPrice?.bookmaker && <span className="text-muted-foreground"> · {p.bestPrice.bookmaker}</span>}
            {p.bestPrice?.pinnacle && p.bestPrice.bookmaker !== 'pinnacle' && <span className="text-muted-foreground"> · Pinnacle {fmtOdds(p.bestPrice.pinnacle)}</span>}
            {p.oddsMarket === '2way_equiv' && sideOdds && <span className="text-muted-foreground"> (incl. OT)</span>}
          </div>
        </div>
        <div>
          <div className="text-muted-foreground">Fans vs implied</div>
          <div className="tabular-nums">{pct(p.fanPct)} vs {pct(p.impliedPct)} · <span className={tone(p.edgePct)}>edge {pct(p.edgePct, true)}</span></div>
        </div>
        <div>
          <div className="text-muted-foreground">Standard odds limit</div>
          <div className="tabular-nums">≥ {p.limit?.min ? fmtOdds(p.limit.min) : '-'} (both sides)</div>
        </div>
        <div>
          <div className="text-muted-foreground">Form {p.team}{p.form?.venue ? ' (all / venue)' : ''}</div>
          <div className="flex flex-wrap items-center gap-1.5">
            <Form s={p.form?.overall} />
            {p.form?.venue && (
              <>
                <span className="text-muted-foreground">/</span>
                <Form s={p.form.venue} />
              </>
            )}
          </div>
        </div>
        <div>
          <div className="text-muted-foreground">Form opponent{p.form?.opponentVenue ? ' (all / venue)' : ''}</div>
          <div className="flex flex-wrap items-center gap-1.5">
            <Form s={p.form?.opponentOverall} />
            {p.form?.opponentVenue && (
              <>
                <span className="text-muted-foreground">/</span>
                <Form s={p.form.opponentVenue} />
              </>
            )}
          </div>
        </div>
        <div>
          <div className="text-muted-foreground">H2H ({p.team})</div>
          <div className="tabular-nums">{p.h2h?.line || 'No previous meetings'}</div>
        </div>
        {h2hLast !== '-' && (
          <div>
            <div className="text-muted-foreground">Last H2H</div>
            <div className="tabular-nums">{h2hLast}</div>
          </div>
        )}
        {hasLastMatch(p.lastMatch?.team) && (
          <div>
            <div className="text-muted-foreground">Last match {p.team}</div>
            <LastMatch m={p.lastMatch?.team} />
          </div>
        )}
        {hasLastMatch(p.lastMatch?.opponent) && (
          <div>
            <div className="text-muted-foreground">Last match {opponentName}</div>
            <LastMatch m={p.lastMatch?.opponent} />
          </div>
        )}
        <div>
          <div className="text-muted-foreground">Statistical prediction · model · grade</div>
          <div className="tabular-nums">
            {pct(p.forebet?.prob)} · {p.modelProb != null ? pct(p.modelProb * 100) : '-'} · {p.grade ?? '-'}
          </div>
        </div>
      </div>
      <Details p={p} />
      <div className="flex flex-wrap items-center gap-2 text-xs">
        <span className={cn('rounded px-2 py-0.5', av.cls)}>{av.label}</span>
        {p.availability?.note && <span className="text-muted-foreground">{p.availability.note}</span>}
        <OddsMoveBadge move={p.oddsMove} />
        <TeamNewsBadge news={p.teamNews} />
        {p.home && p.away && (
          <AddToPicksButton
            homeTeam={p.home}
            awayTeam={p.away}
            matchDate={p.date}
            matchTime={p.time}
            sport={p.sport}
            league={p.league}
            selection={p.side === 'home' ? '1' : p.side === 'away' ? '2' : (p.team || '1')}
            odds={p.bestPrice?.price ?? sideOdds ?? 1.85}
            notes="Fan Favourite"
            compact
            className="ml-auto"
          />
        )}
      </div>
      <OddsMoveLine move={p.oddsMove} />
      {p.teamNews && <TeamNewsLine news={p.teamNews} />}
    </div>
  )
}

function RecordTable({ title, rows }: { title: string; rows: [string, FanRecord | undefined][] }) {
  const { fmtOdds } = useOddsFormat()
  return (
    <Card>
      <CardHeader className="pb-2"><CardTitle className="text-base">{title}</CardTitle></CardHeader>
      <CardContent className="overflow-x-auto">
        <table className="w-full min-w-[320px] text-sm tabular-nums">
          <thead className="text-xs text-muted-foreground">
            <tr><th className="text-left font-normal" /><th className="text-right font-normal">Settled</th><th className="text-right font-normal">Hit rate</th><th className="text-right font-normal">ROI</th><th className="text-right font-normal">Avg odds</th></tr>
          </thead>
          <tbody>
            {rows.map(([k, r]) => (
              <tr key={k} className="border-t">
                <td className="py-1">{k}</td>
                <td className="text-right">{r ? `${r.won}/${r.n}` : '0'}</td>
                <td className="text-right">{pct(r?.hitPct)}</td>
                <td className={cn('text-right', tone(r?.roiPct))}>{pct(r?.roiPct, true)}</td>
                <td className="text-right">{r?.avgOdds ? fmtOdds(r.avgOdds) : '-'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </CardContent>
    </Card>
  )
}

export default function FanFavouritesPage() {
  const [sport, setSport] = useState(ALL)
  const user = useAuthStore((s) => s.user)
  const initialized = useAuthStore((s) => s.initialized)
  const { isSubscriber: subActive } = useSubscription()
  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: ['fan-favourites', user?.id ?? 'anon', subActive ? 'pro' : 'free'],
    queryFn: getFanFavourites,
    enabled: initialized,
    staleTime: 60_000,
    refetchInterval: 300_000,
    retry: 2,
  })

  const counts = useMemo(() => {
    const c: Record<string, number> = {}
    for (const d of data?.days ?? []) for (const [s, b] of Object.entries(d.sports)) c[s] = (c[s] ?? 0) + b.picks.filter(p => !p.started).length
    return c
  }, [data])
  // Sports with upcoming picks first (stable SPORTS order), empty ones last.
  const tabOrder = useMemo(() => [...SPORTS].sort((a, b) => Number(!counts[a]) - Number(!counts[b])), [counts])

  // Teaser like TOP: how many picks today/tomorrow, how many are locked, and
  // the latest settled picks (public) so a visitor never sees an empty page.
  const teaser = useMemo(() => {
    const today = new Date().toISOString().slice(0, 10)
    let total = 0, locked = 0
    const bySport: Record<string, number> = {}
    const settled: FanPick[] = []
    for (const d of data?.days ?? []) {
      for (const [s, b] of Object.entries(d.sports)) {
        if (d.date >= today) {
          const up = b.picks.filter(p => !p.started)
          total += up.length
          locked += up.filter(p => p.locked).length
          if (up.length) bySport[s] = (bySport[s] ?? 0) + up.length
        }
        for (const p of b.picks) if (p.result?.status && !p.locked) settled.push(p)
      }
    }
    return { total, locked, bySport, settled: settled.slice(0, 5) }
  }, [data])

  return (
    <div className="mx-auto max-w-6xl space-y-5 px-3 py-6 sm:px-4">
      <div>
        <h1 className="flex items-center gap-2 text-2xl font-bold tracking-tight sm:text-3xl">
          <Users className="h-6 w-6 text-primary" /> Fan Favourites
        </h1>
        <p className="mt-1 max-w-3xl text-sm text-muted-foreground">
          Matches where Fan Vote clearly backs one side (≥ {data?.thresholds?.fanPct?.default ?? 70}%, or for sports with a draw (1X2, e.g. football, handball) ≥ {data?.thresholds?.fanPct?.drawWithForm ?? 60}% when both teams&apos; form is available, at least {data?.thresholds?.minVotes ?? 100} votes),
          listed only when the price passes our standard odds limit, sorted by kick-off time, then Fan Vote. A strong crowd favourite is
          often a short price, so judge the record by ROI, not only by hit rate.
        </p>
      </div>

      <RiskDisclaimer />

      {isLoading && (
        <div className="space-y-3" aria-busy="true">
          <div className="flex items-center gap-2 text-sm text-muted-foreground">
            <Loader2 className="h-4 w-4 animate-spin" /> Loading Fan Favourites (waking backend if idle)…
          </div>
          <div className="grid gap-3 md:grid-cols-2">
            <div className="h-36 animate-pulse rounded-lg border bg-card" />
            <div className="h-36 animate-pulse rounded-lg border bg-card" />
          </div>
        </div>
      )}
      {isError && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-red-500/30 p-3 text-sm text-red-600" role="alert">
          <span className="flex items-center gap-2">
            <TriangleAlert className="h-4 w-4 shrink-0" /> Couldn’t load Fan Favourites.
          </span>
          <Button type="button" variant="outline" size="sm" onClick={() => refetch()}>
            Try again
          </Button>
        </div>
      )}

      {data && (
        <>
          <Card>
            <CardContent className="space-y-3 pt-4 text-sm">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <span>
                  <b className="text-lg">{teaser.total}</b> Fan Favourites today and tomorrow
                  {Object.keys(teaser.bySport).length > 0 && (
                    <span className="text-muted-foreground">
                      {' '}({Object.entries(teaser.bySport).map(([s, n]) => `${getSportConfig(s).name} ${n}`).join(' · ')})
                    </span>
                  )}
                  <Badge variant="outline" className="ml-2 border-emerald-500/40 bg-emerald-500/10 text-[10px] text-emerald-500">
                    Grade B &amp; C Free
                  </Badge>
                  {!subActive && teaser.locked > 0 && (
                    <Link href="/pricing" className="ml-1.5 inline-block">
                      <Badge variant="outline" className="border-amber-500/40 bg-amber-500/10 text-[10px] text-amber-500 hover:bg-amber-500/20">
                        {teaser.locked} Grade A Pro
                      </Badge>
                    </Link>
                  )}
                </span>
              </div>
              {data.historySince && (
                <p className="text-xs text-muted-foreground">
                  History is building up since {data.historySince}: picks become public with full details once they are settled.
                </p>
              )}
              {teaser.settled.length > 0 && (
                <div className="space-y-2">
                  <div className="text-xs font-medium text-muted-foreground">Latest settled picks</div>
                  {teaser.settled.map(p => <PickCard key={`s-${p.id}`} p={p} />)}
                </div>
              )}
            </CardContent>
          </Card>

          <div className="grid gap-3 md:grid-cols-2">
            <RecordTable title="Record by sport (flat 1 unit at best price)"
              rows={SPORTS.filter(s => data.record.bySport[s]).map(s => [getSportConfig(s).name, data.record.bySport[s]])} />
            <RecordTable title="Record by Fan Vote band" rows={BANDS.map(b => [`${b}%`, data.record.byBand[b]])} />
          </div>
          <p className="text-xs text-muted-foreground">
            Only staked picks count (not “Watch only” sports without a record yet). A draw on a football pick counts as a loss.
            Overall: {data.record.all.won}/{data.record.all.n} won, ROI {pct(data.record.all.roiPct, true)}.
          </p>

          <div className="flex flex-wrap gap-2" role="tablist">
            <Button role="tab" aria-selected={sport === ALL} size="sm" variant={sport === ALL ? 'default' : 'outline'} onClick={() => setSport(ALL)}>
              All sports
              <span className="ml-1.5 text-xs opacity-70">{Object.values(counts).reduce((a, b) => a + b, 0)}</span>
            </Button>
            {tabOrder.map(s => (
              <Button key={s} role="tab" aria-selected={sport === s} size="sm" variant={sport === s ? 'default' : 'outline'} onClick={() => setSport(s)}
                className={cn(sport !== s && !(counts[s] ?? 0) && 'opacity-50')}
                title={counts[s] ? `${counts[s]} upcoming` : 'No upcoming picks'}>
                <SportIcon sport={s} className="mr-1.5 h-3.5 w-3.5" />
                {getSportConfig(s).name}
                <span className="ml-1.5 text-xs opacity-70">{counts[s] ?? 0}</span>
              </Button>
            ))}
          </div>

          {sport === ALL && data.days.map(day => {
            const groups = tabOrder
              .map(s => [s, (day.sports[s]?.picks ?? []).filter(p => !p.started)] as const)
              .filter(([, up]) => up.length > 0)
            if (!groups.length) return null
            return (
              <Card key={`all-${day.date}`}>
                <CardHeader className="pb-2">
                  <CardTitle className="flex flex-wrap items-baseline justify-between gap-2 text-base">
                    <span>{day.date}</span>
                    <span className="text-sm font-normal text-muted-foreground">
                      {groups.map(([s, up]) => `${getSportConfig(s).name} ${up.length}`).join(' · ')}
                    </span>
                  </CardTitle>
                </CardHeader>
                <CardContent className="space-y-4">
                  {groups.map(([s, up]) => (
                    <section key={s} className="space-y-2">
                      <button type="button" onClick={() => setSport(s)}
                        className="flex w-full items-center gap-2 border-b pb-1 text-left text-sm font-semibold hover:text-primary">
                        <SportIcon sport={s} className="h-4 w-4" />
                        {getSportConfig(s).name}
                        <span className="text-xs font-normal text-muted-foreground">{up.length} upcoming{day.sports[s]?.watch ? ' · watch only' : ''}</span>
                      </button>
                      {up.map(p => p.locked ? <LockedCard key={p.id} p={p} /> : <PickCard key={p.id} p={p} />)}
                    </section>
                  ))}
                </CardContent>
              </Card>
            )
          })}
          {sport === ALL && !Object.values(counts).some(n => n > 0) && (
            <p className="text-sm text-muted-foreground">No upcoming fan favourites pass the thresholds and odds limit right now. Pick a sport tab to see per-day stats and settled picks.</p>
          )}

          {sport !== ALL && data.days.map(day => {
            const blk = day.sports[sport]
            if (!blk) return null
            if (blk.picks.length === 0) {
              const st = blk.stats
              if (!st) return null
              return (
                <Card key={day.date}>
                  <CardHeader className="pb-2"><CardTitle className="text-base">{day.date}</CardTitle></CardHeader>
                  <CardContent className="text-sm text-muted-foreground">
                    {st.rows === 0
                      ? 'No match data for this day yet. Fan Favourites appear after the morning scrape (about 05:00-07:00 UTC).'
                      : `No pick passed the filters: ${st.rows} matches, ${st.withVote} with Fan Vote, ${st.fanOk} above the fan threshold, ${st.belowLimit} below the odds limit.`}
                  </CardContent>
                </Card>
              )
            }
            // Backend order: kick-off time, then Fan Vote. Started/settled picks
            // leave the main list and go to a collapsed history sub-list.
            const upcoming = blk.picks.filter(p => !p.started)
            const history = blk.picks.filter(p => p.started)
            const st = blk.stats
            const others = Object.entries(day.sports)
              .filter(([s]) => s !== sport)
              .reduce((n, [, b]) => n + b.picks.filter(p => !p.started).length, 0)
            const why = st && [
              `${st.rows} matches, ${st.withVote} with Fan Vote, ${st.fanOk} above the fan threshold, ${st.belowLimit} below the odds limit`,
              others > 0 ? `+${others} in other sports` : '',
            ].filter(Boolean).join(' · ')
            return (
              <Card key={day.date}>
                <CardHeader className="pb-2">
                  <CardTitle className="flex flex-wrap items-baseline justify-between gap-2 text-base">
                    <span>{day.date}</span>
                    <span className="text-sm font-normal text-muted-foreground">
                      {upcoming.length} upcoming{blk.watch ? ' · watch only (no record yet)' : ''}
                    </span>
                  </CardTitle>
                </CardHeader>
                <CardContent className="space-y-2">
                  {upcoming.map(p => p.locked ? <LockedCard key={p.id} p={p} /> : <PickCard key={p.id} p={p} />)}
                  {why && <p className="text-xs text-muted-foreground">{why}</p>}
                  {history.length > 0 && (
                    <details className="space-y-2">
                      <summary className="cursor-pointer text-xs font-medium text-muted-foreground">
                        Started / settled ({history.length})
                      </summary>
                      <div className="mt-2 space-y-2">
                        {history.map(p => p.locked ? <LockedCard key={p.id} p={p} /> : <PickCard key={p.id} p={p} />)}
                      </div>
                    </details>
                  )}
                </CardContent>
              </Card>
            )
          })}
          {sport !== ALL && !data.days.some(d => (d.sports[sport]?.picks.length ?? 0) > 0) && (
            <p className="text-sm text-muted-foreground">No {getSportConfig(sport).name} fan favourites pass the thresholds and odds limit right now.</p>
          )}
        </>
      )}

      <SeoMethodologySection
        title="How PicklyPro Fan Favourites & Crowd Consensus Work"
        intro="Fan Favourites tracks fixtures where public Fan Vote consensus strongly backs one side while bookmaker odds still clear our minimum per-sport price thresholds. Every qualifying pick is audited publicly by sport and consensus band using flat 1-unit ROI."
        highlights={[
          {
            heading: 'Minimum Odds Guards Against Heavy Chalk',
            body: 'Crowd favourites often trade at very short prices where high hit rates still lose money over time. PicklyPro applies strict per-sport minimum odds limits and judges every band by flat-stake ROI rather than hit rate alone.',
          },
          {
            heading: 'Transparent Band & Sport Breakdowns',
            body: 'Public tables separate performance across 60-70%, 70-80%, 80-90%, and 90%+ Fan Vote bands alongside per-sport records so visitors can see exactly which crowd consensus segments have produced positive or negative ROI.',
          },
        ]}
        faqs={[
          {
            question: 'How many votes are required for a Fan Favourite?',
            answer: 'Fixtures require at least 30 verified Fan Votes and at least 70% backing (or 60%+ in 1X2 sports when form data is available for both teams).',
          },
          {
            question: 'Why are some Fan Favourites marked Grade A locked?',
            answer: 'Matches that overlap with our highest-conviction Grade A model tier stay masked before kick-off for PicklyPro Pass subscribers and open publicly after settlement.',
          },
          {
            question: 'How is a draw graded on a Football Fan Favourite?',
            answer: 'A draw on a 1X2 winner pick counts as a loss in the flat 1-unit ROI calculation, matching standard sportsbook settlement.',
          },
        ]}
      />
    </div>
  )
}
