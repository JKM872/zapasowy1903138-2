// ============================================================================
// MatchList – FlashScore-style grouped list of match rows
// ============================================================================
'use client'

import Link from 'next/link'
import { Crown, ArrowRight } from 'lucide-react'
import { MatchRow, MatchRowSkeleton } from './MatchRow'
import { LeagueGroup } from './LeagueGroup'
import { EmptyState } from '@/components/shared/EmptyState'
import type { Match, LiveScore } from '@/lib/types'
import { useFilterStore } from '@/store/filterStore'
import { useBasketStore } from '@/store/basketStore'
import { useLang } from '@/store/languageStore'
import { usePreferences } from '@/hooks/usePreferences'
import { groupMatchesByLeague, matchLeagueKey, sortLeagueGroups } from '@/lib/utils'

interface Props {
  matches: Match[]
  liveScores?: LiveScore[]
  isLoading?: boolean
  onSelect?: (match: Match) => void
}

/** Unified model confidence percentage (0..100) across Gemini, Scoring, Forebet & AI Consensus. */
export function getMatchConfidence(m: Match): number {
  const aiConf = m.aiPrediction && m.aiPrediction.dataQuality > 0
    ? (m.aiPrediction.compositeConfidence ?? 0)
    : 0
  return Math.max(
    m.gemini?.confidence ?? 0,
    m.confidence ?? 0,
    m.scoring?.prob ?? 0,
    m.forebet?.probability ?? 0,
    aiConf,
  )
}

/** True when a match is a qualified Pickly Model Pick (Grade A/B, +EV scoring pick, or Gemini HIGH). */
export function isModelPick(m: Match): boolean {
  if (m.gemini?.recommendation === 'HIGH') return true
  const grade = (m.predictionGrade ?? '').toUpperCase()
  if (grade === 'A' || grade === 'B') return true
  if (m.scoring?.pick && (m.scoring.ev ?? 0) > 0) return true
  return false
}

/** True when a match carries at least one valid bookmaker odd (> 1.0). */
export function hasMatchOdds(m: Match): boolean {
  const o = m.odds
  if (!o) return false
  return (
    (typeof o.home === 'number' && o.home > 1) ||
    (typeof o.away === 'number' && o.away > 1) ||
    (typeof o.draw === 'number' && o.draw > 1)
  )
}

/** True when a match should appear on the board: priced with odds, or a server-masked Grade A teaser. */
export function isBoardVisibleMatch(m: Match): boolean {
  return Boolean(m.locked) || hasMatchOdds(m)
}

export function applyLocalFilters(
  matches: Match[],
  filters: ReturnType<typeof useFilterStore.getState>,
): Match[] {
  // Keep priced events and server-masked Grade A teasers; work on a shallow copy.
  let result = matches.filter(isBoardVisibleMatch)

  if (filters.gradeFilter === 'A') {
    result = result.filter((m) => (m.predictionGrade ?? '').toUpperCase() === 'A')
  }

  // "Model picks" filter (mapped via geminiRecommendation === 'HIGH')
  if (filters.geminiRecommendation && filters.geminiRecommendation !== 'all') {
    if (filters.geminiRecommendation === 'HIGH') {
      result = result.filter(isModelPick)
    } else {
      result = result.filter((m) => m.gemini?.recommendation === filters.geminiRecommendation)
    }
  }

  if (filters.minConfidence > 0) {
    result = result.filter((m) => getMatchConfidence(m) >= filters.minConfidence)
  }
  if (filters.league) {
    result = result.filter(
      (m) => matchLeagueKey(m) === filters.league || m.league === filters.league,
    )
  }
  if (filters.hasPredictions) {
    result = result.filter(
      (m) =>
        m.scoring?.pick != null ||
        m.forebet?.prediction != null ||
        m.sofascore?.home != null ||
        m.predictionGrade != null,
    )
  }
  if (filters.hasSofascore) {
    result = result.filter((m) => m.sofascore?.home != null)
  }
  if (filters.search) {
    const q = filters.search.toLowerCase().trim()
    if (q) {
      result = result.filter((m) => {
        if (m.locked) {
          return (m.league?.toLowerCase().includes(q) ?? false) || (m.sport || '').toLowerCase().includes(q)
        }
        return (
          (m.homeTeam ?? '').toLowerCase().includes(q) ||
          (m.awayTeam ?? '').toLowerCase().includes(q) ||
          (m.league?.toLowerCase().includes(q) ?? false) ||
          (m.sport || '').toLowerCase().includes(q)
        )
      })
    }
  }

  // Sort strictly according to the user's selected sortBy & sortOrder
  const dir = filters.sortOrder === 'desc' ? -1 : 1
  result.sort((a, b) => {
    let cmp = 0
    if (filters.sortBy === 'confidence') {
      // Higher confidence first in 'asc' (default) and reversed when toggled
      cmp = getMatchConfidence(b) - getMatchConfidence(a)
    } else if (filters.sortBy === 'sport') {
      cmp = a.sport.localeCompare(b.sport) || (a.time ?? '').localeCompare(b.time ?? '')
    } else {
      cmp = (a.time ?? '99:99').localeCompare(b.time ?? '99:99')
    }
    return cmp * dir
  })

  return result
}

/**
 * Reorder league groups so followed ones come first, keeping the existing order
 * inside each tier. A followed league outranks a merely followed sport.
 */
function promoteFollowed(
  groups: [string, Match[]][],
  sports: string[],
  leagues: string[],
): [string, Match[]][] {
  if (sports.length === 0 && leagues.length === 0) return groups

  const followedSports = new Set(sports)
  const followedLeagues = new Set(leagues)

  const rank = ([league, groupMatches]: [string, Match[]]): number => {
    if (followedLeagues.has(league)) return 0
    if (groupMatches.some(m => followedSports.has(m.sport))) return 1
    return 2
  }

  return groups
    .map((group, index) => ({ group, index, tier: rank(group) }))
    .sort((a, b) => a.tier - b.tier || a.index - b.index)
    .map(entry => entry.group)
}

export function MatchList({ matches, liveScores, isLoading, onSelect }: Props) {
  const filters = useFilterStore()
  const { t } = useLang()
  const filtered = applyLocalFilters(matches, filters)
  const { sports: followedSports, leagues: followedLeagues } = usePreferences()

  // Subscribing here keeps the odds buttons in sync with the basket without
  // threading callbacks through every caller of MatchList.
  const basketItems = useBasketStore(s => s.items)
  const toggleOutcome = useBasketStore(s => s.toggle)
  const selectedByMatch = new Map<string, string[]>()
  for (const item of basketItems) {
    const existing = selectedByMatch.get(item.matchId)
    if (existing) existing.push(item.outcome)
    else selectedByMatch.set(item.matchId, [item.outcome])
  }

  // Build live score lookup by eventId (primary) and team names (fallback)
  const liveByEvent = new Map<string, LiveScore>()
  const liveMap = new Map<string, LiveScore>()
  const liveMatchIds = new Set<string | number>()
  if (liveScores) {
    for (const ls of liveScores) {
      if (ls.eventId) liveByEvent.set(ls.eventId, ls)
      if (ls.id) liveByEvent.set(String(ls.id), ls)
      const key = `${(ls.homeTeam || '').toLowerCase()}|${(ls.awayTeam || '').toLowerCase()}`
      liveMap.set(key, ls)
      if (ls.status === 'live' || ls.status === 'halftime') {
        liveMatchIds.add(ls.id)
      }
    }
  }

  function findLiveScore(m: Match): LiveScore | undefined {
    if (m.locked) return undefined
    if (m.eventId && liveByEvent.has(m.eventId)) return liveByEvent.get(m.eventId)
    if (!m.homeTeam || !m.awayTeam) return undefined
    const key = `${(m.homeTeam || '').toLowerCase()}|${(m.awayTeam || '').toLowerCase()}`
    return liveMap.get(key)
  }

  if (isLoading) {
    return (
      <div className="rounded-xl border bg-card overflow-hidden">
        {/* Skeleton league header */}
        <div className="bg-muted/50 px-4 py-2 animate-pulse">
          <div className="h-3.5 w-40 bg-muted rounded" />
        </div>
        {Array.from({ length: 8 }).map((_, i) => (
          <MatchRowSkeleton key={i} />
        ))}
      </div>
    )
  }

  if (filtered.length === 0) {
    return (
      <EmptyState
        title={t('Brak meczów dla wybranych filtrów', 'No events match these filters')}
        description={t(
          'Wyczyść filtr, obniż próg pewności lub wybierz inny dzień.',
          'Try clearing a filter, lowering Min confidence, or picking another day.',
        )}
      />
    )
  }

  // Unless the user explicitly filtered for Grade A, collapse locked Grade A
  // paywall teasers into ONE sleek gold banner above the board so real live &
  // top-league matches appear immediately at row 1 (SofaScore / Flashscore UX).
  const lockedTeasers = filters.gradeFilter === 'A' ? [] : filtered.filter((m) => Boolean(m.locked))
  const boardMatches = filters.gradeFilter === 'A' ? filtered : filtered.filter((m) => !m.locked)

  // Group matches by country-qualified league, honoring the user's chosen sortBy & sortOrder
  const grouped = groupMatchesByLeague(boardMatches)
  const dir = filters.sortOrder === 'desc' ? -1 : 1
  let sortedGroups: [string, Match[]][]

  if (filters.sortBy === 'confidence') {
    sortedGroups = Object.entries(grouped).sort(([, a], [, b]) => {
      const maxA = Math.max(...a.map(getMatchConfidence))
      const maxB = Math.max(...b.map(getMatchConfidence))
      return (maxB - maxA) * dir
    })
  } else if (filters.sortBy === 'sport') {
    sortedGroups = Object.entries(grouped).sort(([la, a], [lb, b]) => {
      const spA = a[0]?.sport ?? ''
      const spB = b[0]?.sport ?? ''
      return (spA.localeCompare(spB) || la.localeCompare(lb)) * dir
    })
  } else if (filters.sortOrder === 'desc') {
    sortedGroups = Object.entries(grouped).sort(([, a], [, b]) => {
      const tA = a[0]?.time ?? ''
      const tB = b[0]?.time ?? ''
      return tB.localeCompare(tA)
    })
  } else {
    sortedGroups = promoteFollowed(
      sortLeagueGroups(grouped, liveMatchIds),
      followedSports,
      followedLeagues,
    )
  }

  return (
    <div className="space-y-2.5">
      {lockedTeasers.length > 0 && (
        <Link
          href="/grade-a"
          className="flex items-center justify-between gap-3 rounded-lg border border-gold-solid/60 bg-gold-tint/50 px-3.5 py-2.5 transition-colors hover:bg-gold-tint/80"
        >
          <div className="flex min-w-0 items-center gap-2.5">
            <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-gold-solid text-white">
              <Crown className="h-4 w-4" />
            </span>
            <div className="min-w-0">
              <p className="truncate text-xs font-bold text-foreground sm:text-sm">
                {t(
                  `${lockedTeasers.length} ekskluzywne typy Grade A na dziś`,
                  `${lockedTeasers.length} Exclusive Grade A Picks Today`,
                )}
              </p>
              <p className="truncate text-[11px] text-muted-foreground">
                {t(
                  'Najwyższa pewność silnika + dodatnie EV · Zobacz w strefie Grade A',
                  'Highest-conviction +EV picks · Open Grade A Hub or unlock Pass',
                )}
              </p>
            </div>
          </div>
          <span className="inline-flex shrink-0 items-center gap-1 rounded-md bg-gold-solid px-2.5 py-1 text-xs font-bold text-white">
            {t('Otwórz', 'View')}
            <ArrowRight className="h-3.5 w-3.5" />
          </span>
        </Link>
      )}

      {sortedGroups.map(([groupKey, leagueMatches]) => {
        const hasLive = leagueMatches.some(m => {
          const ls = findLiveScore(m)
          return ls?.status === 'live' || ls?.status === 'halftime'
        })
        const first = leagueMatches[0]
        const displayLeague = first?.league || groupKey

        return (
          <LeagueGroup
            key={groupKey}
            league={displayLeague}
            country={first?.country}
            sport={first?.sport}
            matchCount={leagueMatches.length}
            hasLive={hasLive}
            defaultOpen={true}
          >
            {leagueMatches.map((m, idx) => (
              <MatchRow
                key={`${m.id}-${idx}`}
                match={m}
                liveScore={findLiveScore(m)}
                onSelect={onSelect}
                onPick={toggleOutcome}
                selectedOutcomes={selectedByMatch.get(String(m.id)) ?? []}
              />
            ))}
          </LeagueGroup>
        )
      })}
    </div>
  )
}
