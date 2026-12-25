// ============================================================================
// /live – Zero-cost Live Match Centre, Multi-Live Tracker & Momentum Scanner
// ============================================================================
'use client'

import { useEffect, useMemo, useRef, useState } from 'react'
import { useRouter } from 'next/navigation'
import {
  Bell, BellOff, BellRing, ChevronDown, ExternalLink, Flame, Loader2, Radio, Search,
  Volume2, VolumeX, X,
} from 'lucide-react'
import { toast } from 'sonner'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { SportIcon } from '@/components/shared/SportIcon'
import { LiveMatchPanel } from '@/components/match/LiveMatchPanel'
import { cn } from '@/lib/utils'
import { getSportConfig } from '@/lib/constants'
import {
  playGoalChime,
  requestBrowserNotificationPermission,
  sendBrowserNotification,
} from '@/lib/liveAlerts'
import { useLiveHotMatches, useLiveScores } from '@/hooks/useMatches'
import { useLiveWatchStore } from '@/store/liveWatchStore'
import { useMatchViewStore } from '@/store/matchViewStore'
import { matchHref } from '@/lib/api'
import type { LiveHotMatch, LiveScore, Match, Sport } from '@/lib/types'

const LIVE_SPORTS = [
  'all', 'football', 'basketball', 'hockey', 'volleyball',
  'handball', 'tennis', 'table_tennis', 'baseball',
]

function liveToMatch(ls: LiveScore): Match {
  return {
    id: ls.id,
    eventId: ls.eventId || String(ls.id),
    homeTeam: ls.homeTeam,
    awayTeam: ls.awayTeam,
    time: ls.minute || ls.time || '',
    date: new Date().toISOString().slice(0, 10),
    sport: ls.sport as Sport,
    league: ls.league || null,
    country: ls.country || null,
    matchUrl: null,
    qualifies: false,
    forebet: null,
    sofascore: null,
    odds: null,
    h2h: null,
    homeForm: [],
    awayForm: [],
    formAdvantage: false,
    focusTeam: 'home',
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
  }
}

export default function LivePage() {
  const router = useRouter()
  const setMatchView = useMatchViewStore((s) => s.setMatchView)
  const [sport, setSport] = useState('all')
  const [query, setQuery] = useState('')
  const [tab, setTab] = useState<'live' | 'finished'>('live')
  const [expandedId, setExpandedId] = useState<string | null>(null)

  const openFullMatch = (ls: LiveScore) => {
    const m = liveToMatch(ls)
    setMatchView(m, ls, { from: 'live', fromSport: sport })
    router.push(matchHref(m, { from: 'live', tab: 'live' }))
  }

  const { data: scores = [], isLoading } = useLiveScores(sport)
  const { data: hotData, isLoading: hotLoading } = useLiveHotMatches(sport, true)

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

  const filteredList = useMemo(() => {
    const base = tab === 'live' ? liveNow : finishedToday
    const q = query.trim().toLowerCase()
    if (!q) return base
    return base.filter(
      (m) =>
        m.homeTeam.toLowerCase().includes(q) ||
        m.awayTeam.toLowerCase().includes(q) ||
        (m.league || '').toLowerCase().includes(q) ||
        (m.country || '').toLowerCase().includes(q),
    )
  }, [tab, liveNow, finishedToday, query])

  const grouped = useMemo(() => {
    const map = new Map<string, LiveScore[]>()
    for (const m of filteredList) {
      const label = [m.country, m.league].filter(Boolean).join(' · ') || getSportConfig(m.sport).name
      const list = map.get(label) ?? []
      list.push(m)
      map.set(label, list)
    }
    return Array.from(map.entries()).sort(([a], [b]) => a.localeCompare(b))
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
    <div className="mx-auto max-w-6xl space-y-5 px-3 py-6 sm:px-4">
      {/* Header & alert toggles */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">Live Match Centre</h1>
            <Badge className="gap-1 bg-red-600 text-white">
              <Radio className="h-3 w-3 animate-pulse" />
              {liveNow.length} LIVE
            </Badge>
          </div>
          <p className="mt-1 text-sm text-muted-foreground">
            Real-time scores, momentum scanner, dynamic win probability, and goal alerts every 20s.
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

      {/* Sport pills (single-row scroll, never splits) & search */}
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
        <div className="flex min-w-0 flex-1 flex-nowrap items-center gap-1.5 overflow-x-auto pb-1 scrollbar-none sm:pb-0">
          {LIVE_SPORTS.map((sp) => (
            <button
              key={sp}
              type="button"
              onClick={() => setSport(sp)}
              className={cn(
                'inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full border px-3 py-1.5 text-xs font-medium transition-colors',
                sport === sp
                  ? 'border-red-500 bg-red-500/15 text-red-700 dark:text-red-300'
                  : 'border-border bg-card text-muted-foreground hover:text-foreground',
              )}
            >
              {sp !== 'all' && <SportIcon sport={sp} className={cn('h-3.5 w-3.5 shrink-0', sport !== sp && getSportConfig(sp).color)} />}
              <span>{sp === 'all' ? 'All sports' : getSportConfig(sp).name}</span>
            </button>
          ))}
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
                <Card key={eid} className="border-amber-500/40 bg-amber-500/[0.03]">
                  <CardContent className="p-3 space-y-2.5">
                    <div className="flex items-center justify-between gap-2">
                      <button
                        type="button"
                        onClick={() => setExpandedId((cur) => (cur === `w:${eid}` ? null : `w:${eid}`))}
                        className="flex min-w-0 flex-1 items-center gap-2 text-left"
                      >
                        <SportIcon sport={ls.sport} colored className="h-4 w-4 shrink-0" />
                        <span className="truncate text-sm font-semibold">{ls.homeTeam} vs {ls.awayTeam}</span>
                        <Badge className={cn('ml-auto shrink-0 font-mono text-xs', ls.status === 'finished' ? 'bg-zinc-600 text-white' : 'bg-red-600 text-white')}>
                          {ls.homeScore}-{ls.awayScore} · {ls.minute || ls.time || 'LIVE'}
                        </Badge>
                      </button>
                      <button
                        type="button"
                        onClick={() => openFullMatch(ls)}
                        aria-label="Open full match page"
                        title="Open full match page"
                        className="shrink-0 rounded border border-border p-1 text-muted-foreground hover:bg-muted hover:text-foreground"
                      >
                        <ExternalLink className="h-3.5 w-3.5" />
                      </button>
                      <button
                        type="button"
                        onClick={() => toggleWatch(eid)}
                        aria-label="Remove from watched"
                        className="rounded p-1 text-muted-foreground hover:bg-muted hover:text-foreground"
                      >
                        <X className="h-4 w-4" />
                      </button>
                    </div>
                    {openPanel && (
                      <LiveMatchPanel match={liveToMatch(ls)} liveScore={ls} enabled compact={false} />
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
          <div className="flex items-center justify-between">
            <h2 className="flex items-center gap-2 text-sm font-bold">
              <Flame className="h-4 w-4 text-orange-500" />
              Hot Live Momentum Scanner
            </h2>
            {hotData && (
              <span className="text-[11px] text-muted-foreground">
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
                  <Card key={h.eventId} className="border-orange-500/35 bg-orange-500/[0.03]">
                    <CardContent className="p-3 space-y-2">
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <div className="flex items-center gap-1.5 text-[10px] text-muted-foreground">
                            <SportIcon sport={h.sport} colored className="h-3.5 w-3.5 shrink-0" />
                            <span className="truncate">{[h.country, h.league].filter(Boolean).join(' · ')}</span>
                          </div>
                          <p className="truncate text-sm font-bold">
                            {h.homeTeam} <span className="font-mono text-red-600 dark:text-red-400">{h.homeScore}-{h.awayScore}</span> {h.awayTeam}
                          </p>
                        </div>
                        <div className="flex shrink-0 items-center gap-1">
                          <Badge variant="outline" className="border-orange-500/40 bg-orange-500/10 text-[10px] font-bold text-orange-700 dark:text-orange-300">
                            🔥 {h.hotScore}
                          </Badge>
                          <button
                            type="button"
                            onClick={() => {
                              const added = toggleWatch(h.eventId)
                              toast(added ? `Watching ${h.homeTeam} vs ${h.awayTeam} LIVE` : 'Removed from Live Watch')
                            }}
                            className={cn(
                              'rounded border p-1 transition-colors',
                              isPinned
                                ? 'border-amber-500 bg-amber-500/20 text-amber-600 dark:text-amber-300'
                                : 'border-border text-muted-foreground hover:text-foreground',
                            )}
                            aria-label="Watch live"
                          >
                            {isPinned ? <BellRing className="h-3.5 w-3.5" /> : <Bell className="h-3.5 w-3.5" />}
                          </button>
                        </div>
                      </div>

                      <div className="flex flex-wrap items-center gap-2 text-[11px] tabular-nums">
                        <span className="font-mono font-semibold text-red-600 dark:text-red-400">
                          {h.minute || 'LIVE'}{h.minute && /^\d+$/.test(h.minute) ? "'" : ''}
                        </span>
                        <span className="text-emerald-700 dark:text-emerald-300 font-semibold">
                          H {h.analysis.liveProbs.home.toFixed(0)}%
                        </span>
                        {h.analysis.liveProbs.draw > 0 && (
                          <span className="text-amber-700 dark:text-amber-300 font-semibold">
                            D {h.analysis.liveProbs.draw.toFixed(0)}%
                          </span>
                        )}
                        <span className="text-sky-700 dark:text-sky-300 font-semibold">
                          A {h.analysis.liveProbs.away.toFixed(0)}%
                        </span>
                        <div className="ml-auto flex items-center gap-2">
                          <button
                            type="button"
                            onClick={() => openFullMatch(ls)}
                            className="inline-flex items-center gap-1 whitespace-nowrap text-[11px] font-medium text-muted-foreground hover:text-foreground hover:underline"
                          >
                            Match page <ExternalLink className="h-3 w-3" />
                          </button>
                          <button
                            type="button"
                            onClick={() => setExpandedId((cur) => (cur === `hot:${h.eventId}` ? null : `hot:${h.eventId}`))}
                            className="whitespace-nowrap text-[11px] font-medium text-primary hover:underline"
                          >
                            {isOpen ? 'Hide live panel' : 'Open live panel'}
                          </button>
                        </div>
                      </div>

                      {h.analysis.signals.length > 0 && (
                        <div className="flex flex-wrap gap-1">
                          {h.analysis.signals.slice(0, 2).map((s, i) => (
                            <span key={i} className="rounded-full border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-[10px] text-amber-800 dark:text-amber-200">
                              {s}
                            </span>
                          ))}
                        </div>
                      )}

                      {isOpen && (
                        <LiveMatchPanel match={liveToMatch(ls)} liveScore={ls} enabled compact={false} />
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
        <div className="inline-flex rounded-xl border bg-muted/30 p-1">
          <button
            type="button"
            onClick={() => setTab('live')}
            className={cn(
              'rounded-lg px-3.5 py-1.5 text-xs font-semibold transition-colors',
              tab === 'live' ? 'bg-red-600 text-white shadow-sm' : 'text-muted-foreground hover:text-foreground',
            )}
          >
            Live Now ({liveNow.length})
          </button>
          <button
            type="button"
            onClick={() => setTab('finished')}
            className={cn(
              'rounded-lg px-3.5 py-1.5 text-xs font-semibold transition-colors',
              tab === 'finished' ? 'bg-background text-foreground shadow-sm' : 'text-muted-foreground hover:text-foreground',
            )}
          >
            Finished Today ({finishedToday.length})
          </button>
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
          <div className="space-y-3">
            {grouped.map(([groupLabel, items]) => (
              <Card key={groupLabel} className="overflow-hidden">
                <div className="flex items-center justify-between border-b bg-muted/40 px-3 py-2 text-xs font-semibold">
                  <div className="flex items-center gap-2 min-w-0">
                    <SportIcon sport={items[0].sport} colored className="h-4 w-4 shrink-0" />
                    <span className="truncate">{groupLabel}</span>
                  </div>
                  <span className="text-[11px] tabular-nums text-muted-foreground">{items.length}</span>
                </div>
                <div className="divide-y divide-border/40">
                  {items.map((ls) => {
                    const eid = ls.eventId || String(ls.id)
                    const isPinned = watchedIds.includes(eid)
                    const isOpen = expandedId === eid
                    return (
                      <div key={eid}>
                        <div className="flex items-center gap-2 px-3 py-2.5 hover:bg-muted/25">
                          <span className={cn(
                            'w-12 shrink-0 font-mono text-[11px] font-bold tabular-nums',
                            ls.status === 'finished' ? 'text-muted-foreground' : 'text-red-600 dark:text-red-400',
                          )}>
                            {ls.minute || ls.time || (ls.status === 'finished' ? 'FT' : 'LIVE')}
                            {ls.status !== 'finished' && ls.minute && /^\d+$/.test(ls.minute) ? "'" : ''}
                          </span>
                          <button
                            type="button"
                            onClick={() => setExpandedId((cur) => (cur === eid ? null : eid))}
                            className="flex min-w-0 flex-1 items-center gap-2 text-left"
                          >
                            <div className="min-w-0 flex-1 space-y-0.5">
                              <p className="truncate text-xs font-medium">{ls.homeTeam}</p>
                              <p className="truncate text-xs font-medium">{ls.awayTeam}</p>
                            </div>
                            <div className="shrink-0 space-y-0.5 text-right font-mono text-xs font-bold tabular-nums">
                              <p>{ls.homeScore}</p>
                              <p>{ls.awayScore}</p>
                            </div>
                            <ChevronDown className={cn('ml-1 h-4 w-4 shrink-0 text-muted-foreground transition-transform', isOpen && 'rotate-180')} />
                          </button>
                          <button
                            type="button"
                            onClick={() => openFullMatch(ls)}
                            aria-label="Open full match page"
                            title="Open full match page"
                            className="shrink-0 rounded border border-border p-1.5 text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
                          >
                            <ExternalLink className="h-3.5 w-3.5" />
                          </button>
                          <button
                            type="button"
                            onClick={() => {
                              const added = toggleWatch(eid)
                              toast(added ? `Watching ${ls.homeTeam} vs ${ls.awayTeam} LIVE` : 'Removed from Live Watch')
                            }}
                            className={cn(
                              'shrink-0 rounded border p-1.5 transition-colors',
                              isPinned
                                ? 'border-amber-500 bg-amber-500/20 text-amber-600 dark:text-amber-300'
                                : 'border-border text-muted-foreground hover:text-foreground',
                            )}
                            aria-label="Watch live"
                          >
                            {isPinned ? <BellRing className="h-3.5 w-3.5" /> : <Bell className="h-3.5 w-3.5" />}
                          </button>
                        </div>
                        {isOpen && (
                          <div className="border-t border-border/40 bg-muted/15 px-3 py-3">
                            <LiveMatchPanel match={liveToMatch(ls)} liveScore={ls} enabled compact={false} />
                          </div>
                        )}
                      </div>
                    )
                  })}
                </div>
              </Card>
            ))}
          </div>
        )}
      </section>
    </div>
  )
}
