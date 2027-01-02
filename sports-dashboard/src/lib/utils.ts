import { clsx, type ClassValue } from "clsx"
import { twMerge } from "tailwind-merge"
import type { Match } from './types'

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs))
}

// ---------------------------------------------------------------------------
// Match grouping helpers (SofaScore / FlashScore-style)
// ---------------------------------------------------------------------------

const MAJOR_LEAGUE_TIERS: { pattern: RegExp; tier: number }[] = [
  { pattern: /\b(champions league|uefa champions)\b/i, tier: 1 },
  { pattern: /\b(europa league|conference league|world cup|euro 202|nations league)\b/i, tier: 2 },
  { pattern: /\b(england\s*[·:-]\s*premier league|english premier league)\b/i, tier: 3 },
  { pattern: /\b(spain\s*[·:-]\s*la ?liga|laliga)\b/i, tier: 4 },
  { pattern: /\b(italy\s*[·:-]\s*serie a|germany\s*[·:-]\s*bundesliga|france\s*[·:-]\s*ligue 1)\b/i, tier: 5 },
  { pattern: /\b(poland\s*[·:-]\s*ekstraklasa|ekstraklasa)\b/i, tier: 6 },
  { pattern: /\b(nba|usa\s*[·:-]\s*nba)\b/i, tier: 7 },
  { pattern: /\b(nhl|usa\s*[·:-]\s*nhl|canada\s*[·:-]\s*nhl)\b/i, tier: 8 },
  { pattern: /\b(euroleague|acb|ncaa)\b/i, tier: 9 },
  { pattern: /\b(atp|wta|grand slam|australian open|roland garros|wimbledon|us open)\b/i, tier: 10 },
  { pattern: /\b(mlb|nfl|ufc|bellator|ksw|six nations|championship|eredivisie|primeira liga|liga portugal)\b/i, tier: 11 },
]

function leaguePriorityTier(groupKey: string): number {
  const k = groupKey.trim().toLowerCase()
  if (!k || k === 'other' || k.endsWith('· other')) return 999
  for (const { pattern, tier } of MAJOR_LEAGUE_TIERS) {
    if (pattern.test(k)) return tier
  }
  return 100
}

/**
 * Canonical country-qualified league key so same-named competitions in
 * different countries (e.g. England · Premier League vs Syria · Premier League)
 * never mix together in the board or sidebar.
 */
export function matchLeagueKey(match: Pick<Match, 'league' | 'country'>): string {
  const lg = (match.league || '').trim()
  const c = (match.country || '').trim()
  if (!lg) return 'Other'
  if (!c) return lg
  const lgLow = lg.toLowerCase()
  const cLow = c.toLowerCase()
  if (lgLow.includes(cLow) || cLow === 'world' || cLow === 'international') return lg
  return `${c} · ${lg}`
}

/**
 * Group matches by country-qualified league name.
 */
export function groupMatchesByLeague(matches: Match[]): Record<string, Match[]> {
  return matches.reduce<Record<string, Match[]>>((groups, match) => {
    const key = matchLeagueKey(match)
    if (!groups[key]) groups[key] = []
    groups[key].push(match)
    return groups
  }, {})
}

/**
 * Sort league groups like SofaScore/Flashscore:
 * 1) Live leagues first
 * 2) Major top-tier leagues (Champions League, Premier League, La Liga, NBA, NHL, ATP/WTA...)
 * 3) "Other" always pushed to the bottom
 * 4) Match count, then alphabetical
 */
export function sortLeagueGroups(
  groups: Record<string, Match[]>,
  liveMatchIds?: Set<string | number>,
): [string, Match[]][] {
  return Object.entries(groups).sort(([leagueA, matchesA], [leagueB, matchesB]) => {
    const hasLiveA = liveMatchIds
      ? matchesA.some(m => liveMatchIds.has(m.id) || (m.eventId ? liveMatchIds.has(m.eventId) : false))
      : false
    const hasLiveB = liveMatchIds
      ? matchesB.some(m => liveMatchIds.has(m.id) || (m.eventId ? liveMatchIds.has(m.eventId) : false))
      : false
    if (hasLiveA && !hasLiveB) return -1
    if (!hasLiveA && hasLiveB) return 1

    const tierA = leaguePriorityTier(leagueA)
    const tierB = leaguePriorityTier(leagueB)
    if (tierA !== tierB) return tierA - tierB

    if (matchesB.length !== matchesA.length) return matchesB.length - matchesA.length
    return leagueA.localeCompare(leagueB)
  })
}
