// ============================================================================
// /match – Dedicated responsive full-page match view (static-export safe)
// ============================================================================
'use client'

import { Suspense, useMemo } from 'react'
import { useRouter, useSearchParams } from 'next/navigation'
import { ArrowLeft, Loader2 } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { MatchDetailView } from '@/components/match/MatchDetailView'
import { SafeBoundary } from '@/components/shared/SafeBoundary'
import { getSportConfig } from '@/lib/constants'
import { useIsClient } from '@/components/shared/LocalTime'
import { useLiveScores, useMatchLookup } from '@/hooks/useMatches'
import { useFilterStore } from '@/store/filterStore'
import { readMatchViewSession, useMatchViewStore } from '@/store/matchViewStore'
import type { LiveScore, Match, Sport } from '@/lib/types'

function matchesUrl(
  m: Match | null,
  params: { event: string; id: string; home: string; away: string },
): boolean {
  if (!m) return false
  if (params.event && m.eventId && String(m.eventId) === params.event) return true
  if (params.id && m.id != null && String(m.id) === params.id) return true
  if (
    params.home && params.away &&
    m.homeTeam?.toLowerCase() === params.home.toLowerCase() &&
    m.awayTeam?.toLowerCase() === params.away.toLowerCase()
  ) {
    return true
  }
  return false
}

function synthesizeFromLive(
  ls: LiveScore | null,
  params: { event: string; id: string; sport: string; date: string; home: string; away: string },
): Match | null {
  const home = ls?.homeTeam || params.home
  const away = ls?.awayTeam || params.away
  if (!home || !away) return null
  return {
    id: ls?.id || params.id || params.event || `${home}-${away}`,
    eventId: ls?.eventId || params.event || undefined,
    homeTeam: home,
    awayTeam: away,
    time: ls?.minute || ls?.time || '',
    date: params.date || new Date().toISOString().slice(0, 10),
    sport: (ls?.sport || params.sport || 'football') as Sport,
    league: ls?.league || null,
    country: ls?.country || null,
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

function MatchPageContent() {
  const router = useRouter()
  const sp = useSearchParams()
  const isClient = useIsClient()

  const sport = (sp.get('sport') || '').trim().toLowerCase()
  const date = (sp.get('date') || '').trim()
  const event = (sp.get('event') || '').trim()
  const id = (sp.get('id') || '').trim()
  const home = (sp.get('home') || '').trim()
  const away = (sp.get('away') || '').trim()
  const from = (sp.get('from') || '').trim().toLowerCase()
  const tab = (sp.get('tab') || '').trim().toLowerCase() || null
  const isLockedParam = sp.get('locked') === '1'

  const storeMatch = useMatchViewStore((s) => s.match)
  const storeLive = useMatchViewStore((s) => s.liveScore)
  const storeFrom = useMatchViewStore((s) => s.from)
  const storeFromSport = useMatchViewStore((s) => s.fromSport)

  const urlKey = useMemo(() => ({ event, id, sport, date, home, away }), [event, id, sport, date, home, away])

  const sessionSnap = useMemo(
    () => (isClient ? readMatchViewSession() : null),
    [isClient],
  )

  const cachedMatch = useMemo(() => {
    if (matchesUrl(storeMatch, urlKey)) return storeMatch
    if (sessionSnap && matchesUrl(sessionSnap.match, urlKey)) return sessionSnap.match
    return null
  }, [storeMatch, sessionSnap, urlKey])

  const shouldLookup = !cachedMatch || Boolean(cachedMatch.locked) || isLockedParam
  const { data: fetchedMatch, isLoading: lookupLoading } = useMatchLookup(
    {
      id: id || undefined,
      eventId: event || undefined,
      sport: sport || undefined,
      date: date || undefined,
      home: home || undefined,
      away: away || undefined,
    },
    shouldLookup,
  )

  const effectiveSport = fetchedMatch?.sport || cachedMatch?.sport || sport || 'all'
  const { data: liveScores = [] } = useLiveScores(effectiveSport)

  const matchedLive = useMemo(() => {
    const eid = event || fetchedMatch?.eventId || cachedMatch?.eventId || ''
    const h = (fetchedMatch?.homeTeam || cachedMatch?.homeTeam || home).toLowerCase()
    const a = (fetchedMatch?.awayTeam || cachedMatch?.awayTeam || away).toLowerCase()
    const found = liveScores.find(
      (ls) =>
        (eid && (ls.eventId === eid || String(ls.id) === eid)) ||
        (h && a && (ls.homeTeam || '').toLowerCase() === h && (ls.awayTeam || '').toLowerCase() === a),
    )
    if (found) return found
    if (matchesUrl(storeMatch, urlKey) && storeLive) return storeLive
    if (sessionSnap && matchesUrl(sessionSnap.match, urlKey) && sessionSnap.liveScore) return sessionSnap.liveScore
    return null
  }, [liveScores, event, fetchedMatch, cachedMatch, home, away, storeMatch, storeLive, sessionSnap, urlKey])

  // Prefer freshly fetched match (so Grade A unlocks after sign-in), then cached, then live synth
  const activeMatch = fetchedMatch ?? cachedMatch ?? synthesizeFromLive(matchedLive, urlKey)

  const backSport = storeFromSport && storeFromSport !== 'all'
    ? storeFromSport
    : (sport && sport !== 'all' ? sport : (activeMatch?.sport && from !== 'live' ? activeMatch.sport : ''))

  const backLabel = from === 'live'
    ? 'Back to Live'
    : from === 'grade-a'
      ? 'Back to Grade A'
      : backSport
        ? `Back to ${getSportConfig(backSport).name}`
        : 'Back to Matches'

  const handleBack = () => {
    if (from === 'live') {
      router.push('/live')
      return
    }
    if (from === 'grade-a') {
      router.push('/grade-a')
      return
    }
    if (storeFrom === '/' && typeof window !== 'undefined' && window.history.length > 1) {
      router.back()
      return
    }
    if (backSport && backSport !== 'all') {
      useFilterStore.getState().setSport(backSport as Sport)
    }
    router.push('/')
  }

  if (!activeMatch && lookupLoading) {
    return (
      <div className="mx-auto flex max-w-4xl flex-col items-center justify-center gap-3 px-4 py-20 text-sm text-muted-foreground">
        <Loader2 className="h-6 w-6 animate-spin" />
        Loading match details...
      </div>
    )
  }

  if (!activeMatch) {
    return (
      <div className="mx-auto max-w-3xl space-y-4 px-3 py-12 text-center sm:px-4">
        <p className="text-base font-semibold">Match not found</p>
        <p className="text-sm text-muted-foreground">
          This fixture may have moved or is no longer in the active window.
        </p>
        <Button type="button" variant="outline" size="sm" onClick={handleBack} className="gap-1.5">
          <ArrowLeft className="h-4 w-4" />
          {backLabel}
        </Button>
      </div>
    )
  }

  return (
    <SafeBoundary fallbackTitle="Match view encountered an error">
      <MatchDetailView
        match={activeMatch}
        liveScore={activeMatch.locked ? null : matchedLive}
        initialTab={tab}
        backLabel={backLabel}
        onBack={handleBack}
      />
    </SafeBoundary>
  )
}

export default function MatchPage() {
  return (
    <Suspense
      fallback={
        <div className="flex items-center justify-center py-20 text-sm text-muted-foreground">
          <Loader2 className="mr-2 h-5 w-5 animate-spin" />
          Loading match...
        </div>
      }
    >
      <MatchPageContent />
    </Suspense>
  )
}
