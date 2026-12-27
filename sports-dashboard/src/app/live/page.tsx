// ============================================================================
// /live – High-contrast Live Match Centre with Team Logos & PicklyPro Picks
// ============================================================================
'use client'

import { useEffect, useMemo, useRef, useState } from 'react'
import Link from 'next/link'
import { useRouter } from 'next/navigation'
import {
  BarChart3, Bell, BellOff, BellRing, CheckCircle2, ChevronUp, Crown, Database,
  ExternalLink, Flame, Loader2, Lock, MinusCircle, Radio, Search, Target,
  Volume2, VolumeX, X, XCircle,
} from 'lucide-react'
import { toast } from 'sonner'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { SportIcon } from '@/components/shared/SportIcon'
import { SafeBoundary } from '@/components/shared/SafeBoundary'
import { EntityAvatar } from '@/components/match/SideAvatar'
import { GradeBadge } from '@/components/match/GradeBadge'
import { LiveMatchPanel } from '@/components/match/LiveMatchPanel'
import { cn } from '@/lib/utils'
import { getCompetitionHeaderTheme, getSportConfig } from '@/lib/constants'
import { formatPct } from '@/lib/format'
import {
  playGoalChime,
  requestBrowserNotificationPermission,
  sendBrowserNotification,
} from '@/lib/liveAlerts'
import { matchHref } from '@/lib/api'
import { useDataHubStatus, useLiveHotMatches, useLiveScores } from '@/hooks/useMatches'
import { useLiveWatchStore } from '@/store/liveWatchStore'
import { useMatchViewStore } from '@/store/matchViewStore'
import { useOddsFormat } from '@/store/oddsFormatStore'
import type { LiveHotMatch, LiveScore, Match, Prediction, Sport } from '@/lib/types'

const LIVE_SPORTS = [
  'all', 'football', 'basketball', 'hockey', 'volleyball',
  'handball', 'tennis', 'table_tennis', 'baseball',
]

type PickFilter = 'all' | 'picks' | 'ab' | 'leading'

function liveToMatch(ls: LiveScore): Match {
  const locked = Boolean(ls.predictionLocked)
  const hasForebet =
    !locked && (
      ls.preProbs?.home != null
      || ls.preProbs?.away != null
      || Boolean(ls.exactScore || ls.overUnder || ls.btts)
    )
  const hasScoring = !locked && Boolean(ls.pick)
  return {
    id: ls.id,
    eventId: ls.eventId || String(ls.id),
    homeTeam: ls.homeTeam,
    awayTeam: ls.awayTeam,
    homeLogo: ls.homeLogo ?? undefined,
    awayLogo: ls.awayLogo ?? undefined,
    homeMedia: ls.homeMedia ?? undefined,
    awayMedia: ls.awayMedia ?? undefined,
    time: ls.minute || ls.time || '',
    date: new Date().toISOString().slice(0, 10),
    sport: ls.sport as Sport,
    league: ls.league || null,
    country: ls.country || null,
    matchUrl: null,
    qualifies: false,
    locked,
    predictionGrade: (ls.predictionGrade as Match['predictionGrade']) ?? undefined,
    confidence: locked ? undefined : (ls.confidence ?? undefined),
    forebet: hasForebet
      ? {
          prediction: (['1', 'X', '2', '1X', 'X2', '12'].includes(ls.pick ?? '') ? ls.pick : null) as Prediction,
          probability: ls.confidence ?? null,
          exactScore: ls.exactScore ?? null,
          overUnder: ls.overUnder ?? null,
          btts: ls.btts ?? null,
          homeProb: ls.preProbs?.home ?? null,
          drawProb: ls.preProbs?.draw ?? null,
          awayProb: ls.preProbs?.away ?? null,
        }
      : null,
    scoring: hasScoring
      ? {
          pick: ls.pick ?? '',
          prob: ls.confidence ?? 0,
          ev: ls.ev ?? 0,
          edge: ls.edge ?? 0,
          kelly: 0,
          confidence: ls.confidence ?? 0,
          dataQuality: 1,
        }
      : null,
    sofascore: null,
    odds: locked ? null : (ls.odds ?? null),
    h2h: null,
    homeForm: ls.homeForm ?? [],
    awayForm: ls.awayForm ?? [],
    formAdvantage: false,
    focusTeam: 'home',
  }
}

function formatSourceBadge(src: string): string {
  switch (String(src || '').toLowerCase()) {
    case 'livesport':
      return 'Livesport'
    case 'espn':
      return 'ESPN'
    case 'nhl':
      return 'NHL Official'
    case 'mlb':
      return 'MLB Official'
    default:
      return src
  }
}

function hotToLiveScore(h: LiveHotMatch): LiveScore {
  return {
    id: h.eventId,
    eventId: h.eventId,
    homeTeam: h.homeTeam,
    awayTeam: h.awayTeam,
    homeScore: h.homeScore,
    awayScore: h.awayScore,
    status: h.status,
    time: h.minute,
    minute: h.minute,
    league: h.league,
    country: h.country,
    sport: h.sport,
    homeLogo: h.homeLogo,
    awayLogo: h.awayLogo,
    homeMedia: h.homeMedia,
    awayMedia: h.awayMedia,
    predictionGrade: h.predictionGrade,
    predictionLocked: h.predictionLocked,
    hasPrediction: h.hasPrediction,
    pick: h.pick,
    pickLabel: h.pickLabel,
    pickOdds: h.pickOdds,
    pickStatus: h.pickStatus,
    odds: h.odds,
    confidence: h.confidence,
    preProbs: h.preProbs,
    ev: h.ev,
    edge: h.edge,
    exactScore: h.exactScore,
    overUnder: h.overUnder,
    btts: h.btts,
    recommendation: h.recommendation,
    homeForm: h.homeForm,
    awayForm: h.awayForm,
    dataSources: h.dataSources,
    sourceIds: h.sourceIds,
  }
}

function statusPill(status?: LiveScore['pickStatus']) {
  switch (status) {
    case 'winning':
      return {
        label: 'LEADING',
        cls: 'border-emerald-500/45 bg-emerald-500/15 text-emerald-700 dark:text-emerald-300',
        Icon: CheckCircle2,
      }
    case 'won':
      return {
        label: 'WON',
        cls: 'border-emerald-600 bg-emerald-600 text-white',
        Icon: CheckCircle2,
      }
    case 'drawing':
      return {
        label: 'LEVEL',
        cls: 'border-amber-500/45 bg-amber-500/15 text-amber-800 dark:text-amber-300',
        Icon: MinusCircle,
      }
    case 'losing':
      return {
        label: 'TRAILING',
        cls: 'border-rose-500/45 bg-rose-500/15 text-rose-700 dark:text-rose-300',
        Icon: XCircle,
      }
    case 'lost':
      return {
        label: 'LOST',
        cls: 'border-rose-600 bg-rose-600 text-white',
        Icon: XCircle,
      }
    default:
      return null
  }
}

function PicklyPredictionStrip({ ls }: { ls: LiveScore }) {
  const { fmtOdds } = useOddsFormat()
  if (ls.predictionLocked) {
    return (
      <div className="flex flex-wrap items-center gap-2 rounded-lg border border-amber-500/40 bg-amber-500/10 px-2.5 py-1.5 text-xs">
        <GradeBadge grade={ls.predictionGrade || 'A'} />
        <span className="inline-flex items-center gap-1 font-semibold text-amber-800 dark:text-amber-300">
          <Lock className="h-3 w-3 shrink-0" />
          Grade A pick hidden
        </span>
        <Link
          href="/pricing"
          onClick={(e) => e.stopPropagation()}
          className="ml-auto inline-flex items-center gap-1 rounded-md bg-amber-500 px-2 py-0.5 text-[11px] font-bold text-black hover:bg-amber-400"
        >
          <Crown className="h-3 w-3" /> Unlock Pro
        </Link>
      </div>
    )
  }

  if (!ls.hasPrediction && !ls.pick && !ls.predictionGrade) return null
  const st = statusPill(ls.pickStatus)
  const ph = ls.preProbs?.home
  const pd = ls.preProbs?.draw
  const pa = ls.preProbs?.away
  const hasProbs = typeof ph === 'number' && typeof pa === 'number' && (ph + (pd ?? 0) + pa) > 0

  return (
    <div className="rounded-lg border border-primary/35 bg-primary/[0.06] px-2.5 py-2 space-y-1.5">
      <div className="flex flex-wrap items-center gap-1.5 text-xs">
        {ls.predictionGrade && <GradeBadge grade={ls.predictionGrade} />}
        {ls.pickLabel ? (
          <span className="inline-flex items-center gap-1 rounded bg-background/90 px-2 py-0.5 font-bold text-foreground border border-border/60">
            <Target className="h-3 w-3 shrink-0 text-primary" />
            <span className="truncate max-w-[160px]">{ls.pickLabel}</span>
            {typeof ls.pickOdds === 'number' && ls.pickOdds > 1 && (
              <span className="font-mono text-primary">@ {fmtOdds(ls.pickOdds)}</span>
            )}
          </span>
        ) : (
          <span className="text-[11px] font-semibold text-muted-foreground">Model tracked</span>
        )}
        {st && (
          <span className={cn('inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-extrabold uppercase tracking-wide', st.cls)}>
            <st.Icon className="h-3 w-3" />
            {st.label}
          </span>
        )}
        {typeof ls.confidence === 'number' && ls.confidence > 0 && (
          <span className="text-[11px] font-semibold tabular-nums text-muted-foreground">
            {formatPct(ls.confidence)}
          </span>
        )}
        {ls.exactScore && (
          <span className="hidden rounded bg-background/70 px-1.5 py-0.5 text-[10px] font-semibold tabular-nums sm:inline">
            Score {ls.exactScore}
          </span>
        )}
        {ls.overUnder && (
          <span className="hidden rounded bg-background/70 px-1.5 py-0.5 text-[10px] font-semibold md:inline">
            {ls.overUnder}
          </span>
        )}
        {ls.odds && (ls.odds.home || ls.odds.away) && (
          <span className="ml-auto hidden font-mono text-[10px] tabular-nums text-muted-foreground lg:inline">
            1: <b className="text-foreground">{fmtOdds(ls.odds.home)}</b>
            {ls.odds.draw != null && <> · X: <b className="text-foreground">{fmtOdds(ls.odds.draw)}</b></>}
            {' '}· 2: <b className="text-foreground">{fmtOdds(ls.odds.away)}</b>
          </span>
        )}
      </div>

      {hasProbs && (
        <div className="flex h-1.5 w-full overflow-hidden rounded-full bg-muted/80" aria-label="Pre-match win probabilities">
          <div className="h-full bg-emerald-500" style={{ width: `${ph}%` }} />
          {pd != null && pd > 0 && <div className="h-full bg-amber-500" style={{ width: `${pd}%` }} />}
          <div className="h-full bg-sky-500" style={{ width: `${pa}%` }} />
        </div>
      )}
    </div>
  )
}

export default function LivePage() {
  const router = useRouter()
  const setMatchView = useMatchViewStore((s) => s.setMatchView)
  const [sport, setSport] = useState('all')
  const [query, setQuery] = useState('')
  const [tab, setTab] = useState<'live' | 'finished'>('live')
  const [pickFilter, setPickFilter] = useState<PickFilter>('all')
  const [expandedId, setExpandedId] = useState<string | null>(null)

  const openFullMatch = (ls: LiveScore) => {
    const m = liveToMatch(ls)
    setMatchView(m, ls, { from: 'live', fromSport: sport })
    router.push(matchHref(m, { from: 'live', tab: 'live' }))
  }

  const { data: scores = [], isLoading } = useLiveScores(sport)
  const { data: hotData, isLoading: hotLoading } = useLiveHotMatches(sport, true)
  const { data: hubStatus } = useDataHubStatus(true)

  const watchedIds = useLiveWatchStore((s) => s.watchedIds)
  const soundEnabled = useLiveWatchStore((s) => s.soundEnabled)
  const notificationsEnabled = useLiveWatchStore((s) => s.notificationsEnabled)
  const toggleWatch = useLiveWatchStore((s) => s.toggleWatch)
  const clearWatched = useLiveWatchStore((s) => s.clearWatched)
  const setSoundEnabled = useLiveWatchStore((s) => s.setSoundEnabled)
  const setNotificationsEnabled = useLiveWatchStore((s) => s.setNotificationsEnabled)

  // Real-time goal alerts on watched matches via ref diff (no setState in effect)
  const prevScoresRef = useRef<Map<string, { homeScore: number; awayScore: number }>>(new Map())
  useEffect(() => {
    const prev = prevScoresRef.current
    const watchedSet = new Set(watchedIds)
    for (const ls of scores) {
      const eid = ls.eventId || String(ls.id)
      const old = prev.get(eid)
      if (old && watchedSet.has(eid)) {
        const homeScored = ls.homeScore > old.homeScore
        const awayScored = ls.awayScore > old.awayScore
        if (homeScored || awayScored) {
          const scorer = homeScored ? ls.homeTeam : ls.awayTeam
          const title = `GOAL! ${ls.homeTeam} ${ls.homeScore}–${ls.awayScore} ${ls.awayTeam}`
          const body = `${scorer} scored (${ls.minute || ls.time || 'LIVE'}) · ${ls.league}`
          toast(title, { description: body })
          if (soundEnabled) playGoalChime('goal')
          if (notificationsEnabled) sendBrowserNotification(title, body)
        }
      }
      prev.set(eid, { homeScore: ls.homeScore, awayScore: ls.awayScore })
    }
  }, [scores, watchedIds, soundEnabled, notificationsEnabled])

  const scoreByEvent = useMemo(() => {
    const map = new Map<string, LiveScore>()
    for (const ls of scores) {
      map.set(ls.eventId || String(ls.id), ls)
    }
    return map
  }, [scores])

  const watchedMatches = useMemo(
    () => watchedIds.map((id) => scoreByEvent.get(id)).filter((x): x is LiveScore => Boolean(x)),
    [watchedIds, scoreByEvent],
  )

  const liveNow = useMemo(
    () => scores.filter((s) => s.status === 'live' || s.status === 'halftime'),
    [scores],
  )
  const finishedToday = useMemo(
    () => scores.filter((s) => s.status === 'finished'),
    [scores],
  )

  const baseForCounts = tab === 'live' ? liveNow : finishedToday
  const withPicksCount = useMemo(
    () => baseForCounts.filter((s) => Boolean(s.hasPrediction || s.pick || s.predictionGrade || s.predictionLocked)).length,
    [baseForCounts],
  )
  const abCount = useMemo(
    () => baseForCounts.filter((s) => ['A', 'B'].includes(String(s.predictionGrade || '').toUpperCase())).length,
    [baseForCounts],
  )
  const leadingCount = useMemo(
    () => liveNow.filter((s) => s.pickStatus === 'winning').length,
    [liveNow],
  )
  const liveWithPicksCount = useMemo(
    () => liveNow.filter((s) => Boolean(s.hasPrediction || s.pick || s.predictionGrade || s.predictionLocked)).length,
    [liveNow],
  )

  const filteredList = useMemo(() => {
    let base = tab === 'live' ? liveNow : finishedToday
    if (pickFilter === 'picks') {
      base = base.filter((m) => Boolean(m.hasPrediction || m.pick || m.predictionGrade || m.predictionLocked))
    } else if (pickFilter === 'ab') {
      base = base.filter((m) => ['A', 'B'].includes(String(m.predictionGrade || '').toUpperCase()))
    } else if (pickFilter === 'leading') {
      base = base.filter((m) => m.pickStatus === 'winning' || m.pickStatus === 'won')
    }
    const q = query.trim().toLowerCase()
    if (!q) return base
    return base.filter(
      (m) =>
        (m.homeTeam || '').toLowerCase().includes(q) ||
        (m.awayTeam || '').toLowerCase().includes(q) ||
        (m.league || '').toLowerCase().includes(q) ||
        (m.country || '').toLowerCase().includes(q),
    )
  }, [tab, liveNow, finishedToday, pickFilter, query])

  const grouped = useMemo(() => {
    const map = new Map<string, LiveScore[]>()
    for (const m of filteredList) {
      const label = [m.country, m.league].filter(Boolean).join(' · ') || getSportConfig(m.sport).name
      const list = map.get(label) ?? []
      list.push(m)
      map.set(label, list)
    }
    // Promote leagues containing PicklyPro predictions & Grade A/B first
    return Array.from(map.entries())
      .map(([label, items]) => {
        const sortedItems = [...items].sort((a, b) => {
          const score = (x: LiveScore) => {
            if (x.predictionLocked || x.predictionGrade === 'A') return 0
            if (x.predictionGrade === 'B') return 1
            if (x.hasPrediction || x.pick) return 2
            return 3
          }
          return score(a) - score(b)
        })
        const groupHasPick = sortedItems.some((x) => Boolean(x.hasPrediction || x.pick || x.predictionGrade || x.predictionLocked))
        return { label, items: sortedItems, groupHasPick }
      })
      .sort((a, b) => (a.groupHasPick === b.groupHasPick ? a.label.localeCompare(b.label) : (a.groupHasPick ? -1 : 1)))
  }, [filteredList])

  const handleToggleBrowserAlerts = async () => {
    if (notificationsEnabled) {
      setNotificationsEnabled(false)
      return
    }
    const ok = await requestBrowserNotificationPermission()
    setNotificationsEnabled(ok)
    toast(ok ? 'Browser goal alerts enabled' : 'Notifications blocked by browser settings')
  }

  return (
    <div className="mx-auto max-w-6xl space-y-5 px-3 py-5 sm:px-4 sm:py-6">
      {/* Header & alert toggles */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-2xl font-extrabold tracking-tight sm:text-3xl">Live Match Centre</h1>
            <Badge className="gap-1.5 bg-red-600 px-2.5 py-0.5 text-white shadow-xs">
              <Radio className="h-3 w-3 animate-pulse" />
              {liveNow.length} LIVE
            </Badge>
          </div>
          <p className="mt-1 text-xs text-muted-foreground sm:text-sm">
            Live scores, official club crests, PicklyPro picks, momentum alerts, shots &amp; lineups updated every 20s.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <Button
            type="button"
            variant={soundEnabled ? 'default' : 'outline'}
            size="sm"
            onClick={() => {
              setSoundEnabled(!soundEnabled)
              if (!soundEnabled) playGoalChime('goal')
            }}
            className="h-8 gap-1.5 text-xs"
          >
            {soundEnabled ? <Volume2 className="h-3.5 w-3.5" /> : <VolumeX className="h-3.5 w-3.5" />}
            Sound {soundEnabled ? 'ON' : 'OFF'}
          </Button>
          <Button
            type="button"
            variant={notificationsEnabled ? 'default' : 'outline'}
            size="sm"
            onClick={handleToggleBrowserAlerts}
            className="h-8 gap-1.5 text-xs"
          >
            {notificationsEnabled ? <BellRing className="h-3.5 w-3.5" /> : <BellOff className="h-3.5 w-3.5" />}
            Alerts {notificationsEnabled ? 'ON' : 'OFF'}
          </Button>
        </div>
      </div>

      {/* Executive Live KPI Strip — Stitch Option D/E semantic blocks */}
      <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
        <div className="rounded-lg border border-live-solid/55 bg-live-tint/25 p-3">
          <p className="flex items-center gap-1.5 font-mono text-[11px] font-bold uppercase tracking-wide text-on-live-tint">
            <Radio className="h-3.5 w-3.5 animate-pulse" /> Live Now
          </p>
          <p className="mt-1 font-mono text-2xl font-black tabular-nums text-foreground">{liveNow.length}</p>
        </div>
        <button
          type="button"
          onClick={() => { setTab('live'); setPickFilter('picks') }}
          className="rounded-lg border border-ev-solid/55 bg-ev-tint/35 p-3 text-left transition-colors hover:bg-ev-tint/55"
        >
          <p className="flex items-center gap-1.5 font-mono text-[11px] font-bold uppercase tracking-wide text-on-ev-tint">
            <Target className="h-3.5 w-3.5" /> Our Picks Live
          </p>
          <div className="mt-1 flex items-baseline gap-2">
            <span className="font-mono text-2xl font-black tabular-nums text-foreground">{liveWithPicksCount}</span>
            {leadingCount > 0 && (
              <span className="font-mono text-[11px] font-bold text-on-ev-tint">{leadingCount} leading</span>
            )}
          </div>
        </button>
        <div className="rounded-lg border border-gold-solid/55 bg-gold-tint/35 p-3">
          <p className="flex items-center gap-1.5 font-mono text-[11px] font-bold uppercase tracking-wide text-on-gold-tint">
            <Flame className="h-3.5 w-3.5" /> Hot Momentum
          </p>
          <p className="mt-1 font-mono text-2xl font-black tabular-nums text-foreground">{hotData?.matches?.length ?? 0}</p>
        </div>
        <div className="rounded-lg border border-cobalt-solid/55 bg-cobalt-tint/35 p-3">
          <p className="flex items-center gap-1.5 font-mono text-[11px] font-bold uppercase tracking-wide text-on-cobalt-tint">
            <BellRing className="h-3.5 w-3.5" /> Watched
          </p>
          <p className="mt-1 font-mono text-2xl font-black tabular-nums text-foreground">{watchedMatches.length}</p>
        </div>
      </div>

      {/* Multi-Source Data Hub status strip */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border/70 bg-muted/35 px-3 py-2 text-[11px]">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="inline-flex items-center gap-1 font-bold text-foreground">
            <Database className="h-3.5 w-3.5 text-primary" />
            Data Hub:
          </span>
          {['livesport', 'espn', 'nhl', 'mlb'].map((src) => {
            const adapter = hubStatus?.adapters?.find((a) => a.name === src)
            const isOk = adapter?.status === 'ok'
            const isDeg = adapter?.status === 'degraded'
            return (
              <span
                key={src}
                className={cn(
                  'inline-flex items-center gap-1 rounded-full border px-2 py-0.5 font-semibold',
                  isOk
                    ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300'
                    : isDeg
                      ? 'border-amber-500/40 bg-amber-500/10 text-amber-700 dark:text-amber-300'
                      : 'border-border bg-background/70 text-muted-foreground',
                )}
              >
                <span className={cn('h-1.5 w-1.5 rounded-full', isOk ? 'bg-emerald-500' : isDeg ? 'bg-amber-500' : 'bg-muted-foreground/50')} />
                {formatSourceBadge(src)}
              </span>
            )
          })}
        </div>
        <div className="flex flex-wrap items-center gap-2 text-muted-foreground">
          <span className="font-semibold text-emerald-700 dark:text-emerald-300">Auto-Failover Ready</span>
          {(hubStatus?.archive?.matches ?? 0) > 0 && (
            <span className="rounded bg-background/80 px-1.5 py-0.5 font-mono font-semibold tabular-nums text-foreground">
              {hubStatus?.archive?.matches} archived
            </span>
          )}
        </div>
      </div>

      {/* Sport pills (single-row scroll, never splits) & search */}
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
        <div className="flex min-w-0 flex-1 flex-nowrap items-center gap-1.5 overflow-x-auto pb-1 scrollbar-none sm:pb-0">
          {LIVE_SPORTS.map((sp) => {
            const cfg = getSportConfig(sp)
            return (
              <button
                key={sp}
                type="button"
                onClick={() => setSport(sp)}
                className={cn(
                  'inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-md border px-2.5 py-1.5 text-xs font-semibold transition-colors',
                  sport === sp
                    ? 'border-live-solid bg-live-solid text-white'
                    : 'border-border bg-panel text-muted-foreground hover:bg-panel-hover hover:text-foreground',
                )}
              >
                <span className={cn('h-2 w-2 shrink-0 rounded-full', sport === sp ? 'bg-white' : (sp === 'all' ? 'bg-cobalt-solid' : cfg.dotBg))} />
                {sp !== 'all' && <SportIcon sport={sp} className={cn('h-3.5 w-3.5 shrink-0', sport !== sp && cfg.color)} />}
                <span>{sp === 'all' ? 'All sports' : cfg.name}</span>
              </button>
            )
          })}
        </div>
        <div className="relative w-full shrink-0 sm:w-64">
          <Search className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
          <Input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Filter team or league..."
            className="h-9 pl-8 text-xs"
          />
        </div>
      </div>

      {/* ── Section 1: Multi-Live Watched Tracker ── */}
      {watchedMatches.length > 0 && (
        <section className="space-y-2.5">
          <div className="flex items-center justify-between">
            <h2 className="flex items-center gap-2 text-sm font-bold">
              <BellRing className="h-4 w-4 text-amber-500" />
              Watched Matches ({watchedMatches.length})
            </h2>
            <Button variant="ghost" size="sm" onClick={clearWatched} className="h-7 text-xs text-muted-foreground">
              Clear all
            </Button>
          </div>
          <div className="grid grid-cols-1 gap-3">
            {watchedMatches.map((ls) => {
              const eid = ls.eventId || String(ls.id)
              const openPanel = watchedMatches.length <= 2 || expandedId === `w:${eid}`
              return (
                <Card key={eid} className="border-amber-500/45 bg-amber-500/[0.04]">
                  <CardContent className="p-3.5 space-y-2.5">
                    <div className="flex items-center justify-between gap-2">
                      <button
                        type="button"
                        onClick={() => setExpandedId((cur) => (cur === `w:${eid}` ? null : `w:${eid}`))}
                        className="flex min-w-0 flex-1 items-center gap-2 text-left"
                      >
                        <EntityAvatar name={ls.homeTeam} sport={ls.sport} media={ls.homeMedia} url={ls.homeLogo} size="xs" />
                        <span className="truncate text-sm font-bold">{ls.homeTeam}</span>
                        <Badge className={cn('shrink-0 font-mono text-xs font-extrabold', ls.status === 'finished' ? 'bg-zinc-600 text-white' : 'bg-red-600 text-white')}>
                          {ls.homeScore}-{ls.awayScore}
                        </Badge>
                        <EntityAvatar name={ls.awayTeam} sport={ls.sport} media={ls.awayMedia} url={ls.awayLogo} size="xs" />
                        <span className="truncate text-sm font-bold">{ls.awayTeam}</span>
                      </button>
                      <button
                        type="button"
                        onClick={() => openFullMatch(ls)}
                        aria-label="Open full match page"
                        title="Open full match page"
                        className="shrink-0 rounded-md border border-border bg-background p-1.5 text-muted-foreground hover:text-foreground"
                      >
                        <ExternalLink className="h-3.5 w-3.5" />
                      </button>
                      <button
                        type="button"
                        onClick={() => toggleWatch(eid)}
                        aria-label="Remove from watched"
                        className="rounded-md p-1.5 text-muted-foreground hover:bg-muted hover:text-foreground"
                      >
                        <X className="h-4 w-4" />
                      </button>
                    </div>
                    <PicklyPredictionStrip ls={ls} />
                    {openPanel && (
                      <SafeBoundary compact fallbackTitle="Live panel unavailable">
                        <LiveMatchPanel match={liveToMatch(ls)} liveScore={ls} enabled compact={false} />
                      </SafeBoundary>
                    )}
                  </CardContent>
                </Card>
              )
            })}
          </div>
        </section>
      )}

      {/* ── Section 2: Hot Live Momentum Scanner ── */}
      {(hotLoading || (hotData?.matches?.length ?? 0) > 0) && (
        <section className="space-y-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="flex items-center gap-2 text-sm font-bold sm:text-base">
              <Flame className="h-4 w-4 text-orange-500" />
              Hot Live Momentum Scanner
            </h2>
            {hotData && (
              <span className="text-xs text-muted-foreground">
                Scanned from {hotData.liveTotal} live events
              </span>
            )}
          </div>
          {hotLoading ? (
            <div className="flex items-center gap-2 rounded-xl border bg-card p-4 text-xs text-muted-foreground">
              <Loader2 className="h-4 w-4 animate-spin" />
              Scanning live momentum, red cards &amp; shots dominance...
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
              {hotData?.matches.map((h) => {
                const isPinned = watchedIds.includes(h.eventId)
                const isOpen = expandedId === `hot:${h.eventId}`
                const ls = hotToLiveScore(h)
                return (
                  <Card key={h.eventId} className="border-live-solid/45 bg-card">
                    <CardContent className="p-3.5 space-y-2.5">
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex min-w-0 items-center gap-1.5 text-[11px] font-medium text-muted-foreground">
                          <SportIcon sport={h.sport} colored className="h-3.5 w-3.5 shrink-0" />
                          <span className="truncate">{[h.country, h.league].filter(Boolean).join(' · ')}</span>
                        </div>
                        <div className="flex shrink-0 items-center gap-1.5">
                          <Badge className="bg-red-600 font-mono text-[10px] font-bold text-white">
                            {h.minute || 'LIVE'}{h.minute && /^\d+$/.test(h.minute) ? "'" : ''}
                          </Badge>
                          <Badge variant="outline" className="border-orange-500/45 bg-orange-500/15 text-[10px] font-extrabold text-orange-700 dark:text-orange-300">
                            🔥 {h.hotScore}
                          </Badge>
                          <button
                            type="button"
                            onClick={() => {
                              const added = toggleWatch(h.eventId)
                              toast(added ? `Watching ${h.homeTeam} vs ${h.awayTeam} LIVE` : 'Removed from Live Watch')
                            }}
                            className={cn(
                              'rounded-md border p-1 transition-colors',
                              isPinned
                                ? 'border-amber-500 bg-amber-500/20 text-amber-600 dark:text-amber-300'
                                : 'border-border bg-background text-muted-foreground hover:text-foreground',
                            )}
                            aria-label="Watch live"
                          >
                            {isPinned ? <BellRing className="h-3.5 w-3.5" /> : <Bell className="h-3.5 w-3.5" />}
                          </button>
                        </div>
                      </div>

                      <div className="grid grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)] items-center gap-2">
                        <div className="flex min-w-0 items-center gap-2">
                          <EntityAvatar name={h.homeTeam} sport={h.sport} media={h.homeMedia} url={h.homeLogo} size="sm" />
                          <span className="truncate text-sm font-bold">{h.homeTeam}</span>
                        </div>
                        <span className="rounded-lg bg-muted px-2.5 py-1 font-mono text-base font-black tabular-nums text-red-600 dark:text-red-400">
                          {h.homeScore}–{h.awayScore}
                        </span>
                        <div className="flex min-w-0 items-center justify-end gap-2">
                          <span className="truncate text-right text-sm font-bold">{h.awayTeam}</span>
                          <EntityAvatar name={h.awayTeam} sport={h.sport} media={h.awayMedia} url={h.awayLogo} size="sm" />
                        </div>
                      </div>

                      <PicklyPredictionStrip ls={ls} />

                      {h.comebackAlert && (
                        <div className={cn(
                          'flex flex-wrap items-center justify-between gap-1.5 rounded-lg border px-2.5 py-1.5 text-[11px]',
                          h.comebackAlert.rating === 'HIGH'
                            ? 'border-orange-500/50 bg-orange-500/15 text-orange-950 dark:text-orange-100'
                            : 'border-amber-500/45 bg-amber-500/10 text-amber-950 dark:text-amber-100',
                        )}>
                          <span className="font-extrabold">
                            🔥 Comeback · {h.comebackAlert.side === 'home' ? h.homeTeam : h.awayTeam}
                          </span>
                          <span className="font-mono font-bold tabular-nums">
                            {h.comebackAlert.rating} · Fair {h.comebackAlert.liveProb.toFixed(0)}%
                          </span>
                          <span className="w-full text-[10px] opacity-85">{h.comebackAlert.reason}</span>
                        </div>
                      )}

                      {(h.dataSources?.length ?? 0) > 0 && (
                        <div className="flex flex-wrap items-center gap-1">
                          {h.dataSources?.map((src) => (
                            <span key={src} className="rounded border border-border/70 bg-background/70 px-1.5 py-0 text-[9px] font-semibold text-muted-foreground">
                              {formatSourceBadge(src)}
                            </span>
                          ))}
                        </div>
                      )}

                      {/* Live prob quick bar */}
                      <div className="flex h-2 w-full overflow-hidden rounded-full bg-muted">
                        <div className="h-full bg-emerald-500" style={{ width: `${h.analysis.liveProbs.home}%` }} />
                        {h.analysis.liveProbs.draw > 0 && (
                          <div className="h-full bg-amber-500" style={{ width: `${h.analysis.liveProbs.draw}%` }} />
                        )}
                        <div className="h-full bg-sky-500" style={{ width: `${h.analysis.liveProbs.away}%` }} />
                      </div>
                      <div className="flex items-center justify-between text-[11px] font-bold tabular-nums">
                        <span className="text-emerald-700 dark:text-emerald-300">H {Number(h.analysis?.liveProbs?.home ?? 0).toFixed(0)}%</span>
                        {(h.analysis?.liveProbs?.draw ?? 0) > 0 && (
                          <span className="text-amber-700 dark:text-amber-300">D {Number(h.analysis?.liveProbs?.draw ?? 0).toFixed(0)}%</span>
                        )}
                        <span className="text-sky-700 dark:text-sky-300">A {Number(h.analysis?.liveProbs?.away ?? 0).toFixed(0)}%</span>
                      </div>

                      {h.analysis.signals.length > 0 && (
                        <div className="flex flex-wrap gap-1">
                          {h.analysis.signals.slice(0, 2).map((s, i) => (
                            <span key={i} className="rounded-full border border-amber-500/40 bg-amber-500/15 px-2.5 py-0.5 text-[10px] font-bold text-amber-900 dark:text-amber-200">
                              ⚡ {s}
                            </span>
                          ))}
                        </div>
                      )}

                      <div className="flex items-center gap-2 pt-0.5">
                        <Button
                          type="button"
                          size="sm"
                          variant={isOpen ? 'default' : 'outline'}
                          onClick={() => setExpandedId((cur) => (cur === `hot:${h.eventId}` ? null : `hot:${h.eventId}`))}
                          className="h-8 flex-1 gap-1.5 text-xs font-semibold"
                        >
                          {isOpen ? <ChevronUp className="h-3.5 w-3.5" /> : <BarChart3 className="h-3.5 w-3.5" />}
                          {isOpen ? 'Hide Stats' : 'Stats & Lineups'}
                        </Button>
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          onClick={() => openFullMatch(ls)}
                          className="h-8 shrink-0 gap-1.5 text-xs font-semibold"
                        >
                          Full Match <ExternalLink className="h-3.5 w-3.5" />
                        </Button>
                      </div>

                      {isOpen && (
                        <SafeBoundary compact fallbackTitle="Live panel unavailable">
                          <LiveMatchPanel match={liveToMatch(ls)} liveScore={ls} enabled compact={false} />
                        </SafeBoundary>
                      )}
                    </CardContent>
                  </Card>
                )
              })}
            </div>
          )}
        </section>
      )}

      {/* ── Section 3: All Live & Finished Matches ── */}
      <section className="space-y-3">
        <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
          <div className="inline-flex w-fit rounded-xl border bg-muted/40 p-1">
            <button
              type="button"
              onClick={() => setTab('live')}
              className={cn(
                'whitespace-nowrap rounded-lg px-3.5 py-1.5 text-xs font-bold transition-colors',
                tab === 'live' ? 'bg-red-600 text-white shadow-sm' : 'text-muted-foreground hover:text-foreground',
              )}
            >
              Live Now ({liveNow.length})
            </button>
            <button
              type="button"
              onClick={() => setTab('finished')}
              className={cn(
                'whitespace-nowrap rounded-lg px-3.5 py-1.5 text-xs font-bold transition-colors',
                tab === 'finished' ? 'bg-background text-foreground shadow-sm' : 'text-muted-foreground hover:text-foreground',
              )}
            >
              Finished Today ({finishedToday.length})
            </button>
          </div>

          {/* Prediction quick filters */}
          <div className="flex flex-nowrap items-center gap-1.5 overflow-x-auto pb-1 scrollbar-none sm:pb-0">
            {([
              { id: 'all', label: 'All Events' },
              { id: 'picks', label: `Our Picks (${withPicksCount})` },
              { id: 'ab', label: `Grade A & B (${abCount})` },
              { id: 'leading', label: `Leading (${leadingCount})` },
            ] as Array<{ id: PickFilter; label: string }>).map((f) => (
              <button
                key={f.id}
                type="button"
                onClick={() => setPickFilter(f.id)}
                className={cn(
                  'inline-flex shrink-0 items-center whitespace-nowrap rounded-full border px-3 py-1.5 text-xs font-semibold transition-colors',
                  pickFilter === f.id
                    ? 'border-primary bg-primary text-primary-foreground shadow-xs'
                    : 'border-border bg-card text-muted-foreground hover:text-foreground',
                )}
              >
                {f.label}
              </button>
            ))}
          </div>
        </div>

        {isLoading ? (
          <div className="flex items-center justify-center py-16">
            <Loader2 className="h-6 w-6 animate-spin text-muted-foreground" />
          </div>
        ) : grouped.length === 0 ? (
          <Card>
            <CardContent className="py-12 text-center text-sm text-muted-foreground">
              No {tab === 'live' ? 'live' : 'finished'} matches match the current filter.
            </CardContent>
          </Card>
        ) : (
          <div className="space-y-3.5">
            {grouped.map(({ label: groupLabel, items, groupHasPick }) => {
              const first = items[0]
              const compTheme = getCompetitionHeaderTheme(first.sport, first.country, first.league)
              return (
              <Card key={groupLabel} className={cn('overflow-hidden rounded-lg', groupHasPick && 'border-ev-solid/50')}>
                <div className={cn(
                  'flex items-center justify-between border-b border-border/60 px-3 py-2 text-xs font-bold',
                  compTheme.headerBg,
                  compTheme.text,
                )}>
                  <div className="flex min-w-0 items-center gap-2">
                    <span className={cn('h-4 w-1 shrink-0 rounded-full', compTheme.accentBar)} aria-hidden="true" />
                    <SportIcon sport={first.sport} className="h-4 w-4 shrink-0 opacity-95" />
                    <span className="font-display truncate text-xs font-bold tracking-tight sm:text-[13px]">{groupLabel}</span>
                    {groupHasPick && (
                      <span className="hidden shrink-0 rounded border border-white/25 bg-black/20 px-1.5 py-0 font-mono text-[9px] font-bold sm:inline-flex">
                        PicklyPro Tracked
                      </span>
                    )}
                  </div>
                  <span className={cn('rounded px-1.5 py-0 font-mono text-[10px] font-semibold tabular-nums', compTheme.badgeBg)}>{items.length}</span>
                </div>

                <div className="divide-y divide-border/50">
                  {items.map((ls) => {
                    const eid = ls.eventId || String(ls.id)
                    const isPinned = watchedIds.includes(eid)
                    const isOpen = expandedId === eid
                    const isPickedHome = !ls.predictionLocked && ls.pick === '1'
                    const isPickedAway = !ls.predictionLocked && ls.pick === '2'

                    return (
                      <div key={eid} className={cn('transition-colors', isOpen && 'bg-muted/15')}>
                        <div className="p-3 space-y-2 hover:bg-muted/25">
                          {/* Main scoreboard row with real crests */}
                          <div className="flex items-center gap-2.5 sm:gap-3">
                            <span
                              translate="no"
                              className={cn(
                                'notranslate w-12 shrink-0 rounded-md px-1.5 py-1 text-center font-mono text-[11px] font-extrabold tabular-nums',
                                ls.status === 'finished'
                                  ? 'bg-muted text-muted-foreground'
                                  : 'bg-red-600/15 text-red-600 dark:text-red-400',
                              )}
                            >
                              {ls.minute || ls.time || (ls.status === 'finished' ? 'FT' : 'LIVE')}
                              {ls.status !== 'finished' && ls.minute && /^\d+$/.test(ls.minute) ? "'" : ''}
                            </span>

                            <button
                              type="button"
                              onClick={() => setExpandedId((cur) => (cur === eid ? null : eid))}
                              className="flex min-w-0 flex-1 items-center gap-2.5 text-left"
                            >
                              <div className="min-w-0 flex-1 space-y-1.5">
                                <div className="flex min-w-0 items-center gap-2">
                                  <EntityAvatar name={ls.homeTeam} sport={ls.sport} media={ls.homeMedia} url={ls.homeLogo} size="xs" />
                                  <span className={cn('truncate text-xs sm:text-sm', isPickedHome ? 'font-extrabold text-primary' : 'font-semibold text-foreground')}>
                                    {ls.homeTeam}
                                  </span>
                                </div>
                                <div className="flex min-w-0 items-center gap-2">
                                  <EntityAvatar name={ls.awayTeam} sport={ls.sport} media={ls.awayMedia} url={ls.awayLogo} size="xs" />
                                  <span className={cn('truncate text-xs sm:text-sm', isPickedAway ? 'font-extrabold text-primary' : 'font-semibold text-foreground')}>
                                    {ls.awayTeam}
                                  </span>
                                </div>
                              </div>

                              <div translate="no" className="notranslate shrink-0 space-y-1 rounded-lg border border-border/70 bg-muted/60 px-2.5 py-1 text-right font-mono text-sm font-black tabular-nums sm:text-base">
                                <p className={cn('leading-tight', ls.status !== 'finished' && 'text-red-600 dark:text-red-400')}>{ls.homeScore}</p>
                                <p className={cn('leading-tight', ls.status !== 'finished' && 'text-red-600 dark:text-red-400')}>{ls.awayScore}</p>
                              </div>
                            </button>
                          </div>

                          {/* Directly visible PicklyPro pick, odds & status strip */}
                          <PicklyPredictionStrip ls={ls} />

                          {/* Clear, inviting action bar */}
                          <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
                            {ls.dataSources && (ls.dataSources.length >= 2 || ls.dataSources.some((s) => s !== 'livesport')) && (
                              <span
                                className="inline-flex h-6 items-center rounded-md border border-border/80 bg-muted/60 px-2 text-[10px] font-semibold text-muted-foreground"
                                title="Fused / failover data sources"
                              >
                                {ls.dataSources.map(formatSourceBadge).join(' · ')}
                              </span>
                            )}
                            <Button
                              type="button"
                              size="sm"
                              variant={isOpen ? 'default' : 'outline'}
                              onClick={() => setExpandedId((cur) => (cur === eid ? null : eid))}
                              className="h-7 gap-1.5 px-2.5 text-[11px] font-semibold"
                            >
                              {isOpen ? <ChevronUp className="h-3.5 w-3.5" /> : <BarChart3 className="h-3.5 w-3.5" />}
                              {isOpen ? 'Hide Stats' : 'Stats & Lineups'}
                            </Button>
                            <Button
                              type="button"
                              size="sm"
                              variant="outline"
                              onClick={() => openFullMatch(ls)}
                              className="h-7 gap-1 px-2.5 text-[11px] font-semibold"
                            >
                              Full Match <ExternalLink className="h-3 w-3" />
                            </Button>
                            <button
                              type="button"
                              onClick={() => {
                                const added = toggleWatch(eid)
                                toast(added ? `Watching ${ls.homeTeam} vs ${ls.awayTeam} LIVE` : 'Removed from Live Watch')
                              }}
                              className={cn(
                                'ml-auto inline-flex h-7 items-center gap-1 rounded-md border px-2.5 text-[11px] font-semibold transition-colors',
                                isPinned
                                  ? 'border-amber-500/60 bg-amber-500/15 text-amber-700 dark:text-amber-300'
                                  : 'border-border bg-background text-muted-foreground hover:text-foreground',
                              )}
                              aria-label="Watch live"
                            >
                              {isPinned ? <BellRing className="h-3 w-3" /> : <Bell className="h-3 w-3" />}
                              <span className="hidden sm:inline">{isPinned ? 'Watching' : 'Alert'}</span>
                            </button>
                          </div>
                        </div>

                        {isOpen && (
                          <div className="border-t border-border/50 bg-background/50 p-3">
                            <SafeBoundary compact fallbackTitle="Live panel unavailable">
                              <LiveMatchPanel match={liveToMatch(ls)} liveScore={ls} enabled compact={false} />
                            </SafeBoundary>
                          </div>
                        )}
                      </div>
                    )
                  })}
                </div>
              </Card>
              )
            })}
          </div>
        )}
      </section>
    </div>
  )
}
