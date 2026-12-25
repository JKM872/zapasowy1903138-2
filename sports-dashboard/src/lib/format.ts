// ============================================================================
// SPORTS DASHBOARD - Format Helpers
// ============================================================================
import { format, isToday, isTomorrow, parseISO } from 'date-fns'
import { formatOddsValue, type OddsFormat } from '@/store/oddsFormatStore'

const SOURCE_TIMEZONE = 'Europe/Warsaw'

function parseWarsawOffsetMinutes(utcApprox: Date): number {
  try {
    const parts = new Intl.DateTimeFormat('en-US', {
      timeZone: SOURCE_TIMEZONE,
      timeZoneName: 'shortOffset',
    }).formatToParts(utcApprox)
    const tzName = parts.find((p) => p.type === 'timeZoneName')?.value ?? ''
    const m = tzName.match(/(?:GMT|UTC)([+-])(\d{1,2})(?::?(\d{2}))?/)
    if (!m) return 60
    const sign = m[1] === '-' ? -1 : 1
    const hrs = Number(m[2] || 0)
    const mins = Number(m[3] || 0)
    return sign * (hrs * 60 + mins)
  } catch {
    return 60
  }
}

/**
 * Resolve a kickoff Date in UTC from either an explicit ISO timestamp (`isoUtc`)
 * or a Europe/Warsaw `(YYYY-MM-DD, HH:MM)` pair scraped from Forebet/LiveSport.
 */
export function parseSourceKickoff(
  dateStr?: string | null,
  timeStr?: string | null,
  isoUtc?: string | null,
): Date | null {
  if (isoUtc) {
    const d = new Date(isoUtc)
    if (!Number.isNaN(d.getTime())) return d
  }
  if (!dateStr || !timeStr) return null
  const dm = dateStr.trim().match(/^(\d{4})-(\d{2})-(\d{2})/)
  const tm = timeStr.trim().match(/(\d{1,2}):(\d{2})/)
  if (!dm || !tm) return null
  const y = Number(dm[1])
  const mo = Number(dm[2]) - 1
  const day = Number(dm[3])
  const hh = Number(tm[1])
  const mm = Number(tm[2])
  const utcWallMs = Date.UTC(y, mo, day, hh, mm, 0)
  const off1 = parseWarsawOffsetMinutes(new Date(utcWallMs))
  const exact = new Date(utcWallMs - off1 * 60_000)
  return Number.isNaN(exact.getTime()) ? null : exact
}

/** Format a kickoff timestamp in the visitor's local browser timezone. */
export function formatLocalKickoff(opts: {
  date?: string | null
  time?: string | null
  iso?: string | null
  includeWeekday?: boolean
}): string {
  const dt = parseSourceKickoff(opts.date, opts.time, opts.iso)
  if (!dt) return formatMatchTime(opts.time ?? '')
  try {
    return new Intl.DateTimeFormat(undefined, {
      ...(opts.includeWeekday ? { weekday: 'short' } : {}),
      hour: '2-digit',
      minute: '2-digit',
      hour12: false,
    }).format(dt)
  } catch {
    return formatMatchTime(opts.time ?? '')
  }
}

/** Return concise human countdown until kickoff (e.g. "in 2h 15m", "in 35m", "Started"). */
export function formatCountdown(target: Date | null, nowMs?: number): string | null {
  if (!target) return null
  const ref = nowMs ?? Date.now()
  const diffMin = Math.round((target.getTime() - ref) / 60_000)
  if (diffMin <= 0) {
    return diffMin > -150 ? 'Live / Started' : null
  }
  const h = Math.floor(diffMin / 60)
  const m = diffMin % 60
  if (h >= 24) {
    const days = Math.floor(h / 24)
    return `in ${days}d ${h % 24}h`
  }
  if (h > 0) return `in ${h}h ${m}m`
  return `in ${m}m`
}

/** Visitor's local browser timezone name or short abbreviation (e.g. EST, CET, America/New_York). */
export function getLocalTimezoneLabel(): string {
  try {
    const parts = new Intl.DateTimeFormat(undefined, { timeZoneName: 'short' }).formatToParts(new Date())
    const abbr = parts.find((p) => p.type === 'timeZoneName')?.value
    if (abbr) return abbr
    return Intl.DateTimeFormat().resolvedOptions().timeZone || 'Local'
  } catch {
    return 'Local'
  }
}

/**
 * Friendly date string: "Today", "Tomorrow", or "Mon, 12 Feb 2026"
 */
export function formatMatchDate(dateStr: string): string {
  if (!dateStr || typeof dateStr !== 'string') return ''
  try {
    const d = parseISO(dateStr)
    if (Number.isNaN(d.getTime())) return dateStr
    if (isToday(d)) return 'Today'
    if (isTomorrow(d)) return 'Tomorrow'
    return format(d, 'EEE, d MMM yyyy')
  } catch {
    return dateStr
  }
}

/**
 * Extract readable hour from various formats. Returns "HH:mm"
 */
export function formatMatchTime(timeStr: string): string {
  if (!timeStr) return '--:--'
  // Already HH:mm
  const hhmm = timeStr.match(/(\d{1,2}:\d{2})/)
  if (hhmm) return hhmm[1]
  // ISO timestamp
  try {
    return format(parseISO(timeStr), 'HH:mm')
  } catch {
    return timeStr.slice(0, 5)
  }
}

/**
 * Render a value that is ALREADY a percentage (0-100): 62.3 → "62%".
 *
 * The API mixes both scales, which is how the same bug landed in four places:
 * `scoring.prob` and `tennis.probA` arrive as 62.3, while
 * `scoring.dataQuality` and `factors[].weight` arrive as 0.71 and 0.3. Writing
 * `prob * 100` produced "6900%" on live match rows. Naming the two cases makes
 * the scale part of the call instead of something to remember.
 */
export function formatPct(v: number | null | undefined, digits = 0): string {
  if (v == null || (typeof v === 'string' && v === '')) return '-'
  const n = typeof v === 'number' ? v : Number(v)
  if (!Number.isFinite(n)) return '-'
  return `${n.toFixed(digits)}%`
}

/**
 * Render a 0-1 fraction as a percentage: 0.71 → "71%".
 */
export function formatFractionPct(v: number | null | undefined, digits = 0): string {
  if (v == null || (typeof v === 'string' && v === '')) return '-'
  const n = typeof v === 'number' ? v : Number(v)
  if (!Number.isFinite(n)) return '-'
  return `${(n * 100).toFixed(digits)}%`
}

/**
 * Format large vote counts: 1234567 → "1.2M", 12345 → "12.3k"
 */
export function formatVotes(n: number): string {
  if (typeof n !== 'number' || !Number.isFinite(n)) return '0'
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)}k`
  return String(n)
}

/**
 * Format odds value in Decimal ("2.10") or American ("+110") format.
 */
export function formatOdds(v: number | null | undefined, fmt: OddsFormat = 'dec'): string {
  return formatOddsValue(v, fmt)
}

/**
 * Derive a single "best prediction" label from available sources
 */
export function derivePrediction(
  forebet: { prediction: string | null; probability: number | null } | null,
  sofascore: { home: number | null; draw: number | null; away: number | null } | null,
): { label: string; source: string; confidence: number } | null {
  if (forebet?.prediction && forebet.probability) {
    return { label: forebet.prediction, source: 'Statistical prediction', confidence: forebet.probability }
  }
  if (sofascore?.home != null) {
    const h = sofascore.home ?? 0
    const d = sofascore.draw ?? 0
    const a = sofascore.away ?? 0
    const max = Math.max(h, d, a)
    const label = max === h ? '1' : max === d ? 'X' : '2'
    return { label, source: 'Fan Vote', confidence: max }
  }
  return null
}
