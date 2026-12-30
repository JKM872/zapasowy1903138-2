// ============================================================================
// Constants – sport registry, market labels, filter presets
// ============================================================================
import type { IconType } from 'react-icons'
import {
  MdSportsSoccer,
  MdSportsTennis,
  MdSportsBasketball,
  MdSportsHandball,
  MdSportsHockey,
  MdSportsVolleyball,
  MdSportsBaseball,
  MdSportsRugby,
  MdSportsScore,
  MdSportsFootball,
  MdSportsCricket,
  MdSportsMma,
  MdSportsEsports,
  MdSportsGolf,
  MdSportsMotorsports,
  MdPool,
  MdPedalBike,
  MdDownhillSkiing,
} from 'react-icons/md'
import { FaTableTennisPaddleBall, FaHandFist } from 'react-icons/fa6'
import {
  DartsIcon,
  FloorballIcon,
  BandyIcon,
  FutsalIcon,
  BadmintonIcon,
  SnookerIcon,
  FieldHockeyIcon,
} from '@/components/shared/SportCustomIcons'
import type { Sport } from './types'

export const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || ''

// ---------------------------------------------------------------------------
// Sport registry
// ---------------------------------------------------------------------------

export interface SportConfig {
  id: Sport | string
  /** Polish label shown in the sidebar and filters. */
  name: string
  /**
   * Google Material Design icon, as an inline SVG component.
   *
   * The first attempt used the Material Symbols icon font from Google Fonts.
   * When the font failed to load, the browser fell back to text and rendered the
   * literal glyph names ("sports_soccer") across the page. Inline SVG cannot
   * degrade that way, needs no request to Google, and keeps the icons available
   * offline.
   */
  icon: IconType
  /** Accent used for the icon in the sport tree. */
  color: string
  /** Vivid Stitch 2027 color dot for sport tabs & sidebar rail. */
  dotBg: string
  /** Vivid vertical accent bar for competition headers. */
  accentBar: string
  /** Whether the sport has a draw, i.e. a three-way 1-X-2 market. */
  hasDraw: boolean
  /** Sidebar ordering; lower comes first. */
  order: number
}

/**
 * Material Design has no dedicated table tennis icon, so it borrows the tennis
 * racket. Everything else maps one to one.
 */
export const SPORTS: SportConfig[] = [
  { id: 'football',     name: 'Football',      icon: MdSportsSoccer,     color: 'text-emerald-500', dotBg: 'bg-emerald-500', accentBar: 'bg-emerald-500', hasDraw: true,  order: 1 },
  { id: 'basketball',   name: 'Basketball',    icon: MdSportsBasketball, color: 'text-orange-500',  dotBg: 'bg-orange-500',  accentBar: 'bg-orange-500',  hasDraw: false, order: 2 },
  { id: 'tennis',       name: 'Tennis',        icon: MdSportsTennis,     color: 'text-lime-500',    dotBg: 'bg-lime-500',    accentBar: 'bg-lime-500',    hasDraw: false, order: 3 },
  { id: 'hockey',       name: 'Ice Hockey',    icon: MdSportsHockey,     color: 'text-sky-400',     dotBg: 'bg-sky-400',     accentBar: 'bg-sky-500',     hasDraw: true,  order: 4 },
  { id: 'baseball',     name: 'Baseball',      icon: MdSportsBaseball,   color: 'text-red-500',     dotBg: 'bg-red-500',     accentBar: 'bg-red-500',     hasDraw: false, order: 5 },
  { id: 'volleyball',   name: 'Volleyball',    icon: MdSportsVolleyball, color: 'text-amber-400',   dotBg: 'bg-amber-400',   accentBar: 'bg-amber-400',   hasDraw: false, order: 6 },
  { id: 'handball',     name: 'Handball',      icon: MdSportsHandball,   color: 'text-blue-500',    dotBg: 'bg-blue-500',    accentBar: 'bg-blue-500',    hasDraw: true,  order: 7 },
  { id: 'rugby',        name: 'Rugby',         icon: MdSportsRugby,      color: 'text-teal-500',    dotBg: 'bg-teal-500',    accentBar: 'bg-teal-500',    hasDraw: true,  order: 8 },
  { id: 'table_tennis', name: 'Table Tennis',  icon: FaTableTennisPaddleBall, color: 'text-rose-400',    dotBg: 'bg-rose-400',    accentBar: 'bg-rose-500',    hasDraw: false, order: 9 },
]

/** Secondary sports supported across board, live centre, and standings. */
export const EXTRA_SPORTS: SportConfig[] = [
  { id: 'american_football', name: 'American Football', icon: MdSportsFootball,    color: 'text-amber-600',   dotBg: 'bg-amber-600',   accentBar: 'bg-amber-600',   hasDraw: false, order: 10 },
  { id: 'darts',             name: 'Darts',             icon: DartsIcon,           color: 'text-rose-500',    dotBg: 'bg-rose-500',    accentBar: 'bg-rose-500',    hasDraw: false, order: 11 },
  { id: 'floorball',         name: 'Floorball',         icon: FloorballIcon,       color: 'text-cyan-400',    dotBg: 'bg-cyan-400',    accentBar: 'bg-cyan-400',    hasDraw: true,  order: 12 },
  { id: 'futsal',            name: 'Futsal',            icon: FutsalIcon,          color: 'text-teal-400',    dotBg: 'bg-teal-400',    accentBar: 'bg-teal-400',    hasDraw: true,  order: 13 },
  { id: 'bandy',             name: 'Bandy',             icon: BandyIcon,           color: 'text-indigo-400',  dotBg: 'bg-indigo-400',  accentBar: 'bg-indigo-400',  hasDraw: true,  order: 14 },
  { id: 'cricket',           name: 'Cricket',           icon: MdSportsCricket,     color: 'text-green-500',   dotBg: 'bg-green-500',   accentBar: 'bg-green-500',   hasDraw: false, order: 15 },
  { id: 'mma',               name: 'MMA',               icon: MdSportsMma,         color: 'text-red-500',     dotBg: 'bg-red-500',     accentBar: 'bg-red-500',     hasDraw: false, order: 16 },
  { id: 'boxing',            name: 'Boxing',            icon: FaHandFist,          color: 'text-rose-600',    dotBg: 'bg-rose-600',    accentBar: 'bg-rose-600',    hasDraw: false, order: 17 },
  { id: 'badminton',         name: 'Badminton',         icon: BadmintonIcon,       color: 'text-lime-400',    dotBg: 'bg-lime-400',    accentBar: 'bg-lime-400',    hasDraw: false, order: 18 },
  { id: 'snooker',           name: 'Snooker',           icon: SnookerIcon,         color: 'text-emerald-600', dotBg: 'bg-emerald-600', accentBar: 'bg-emerald-600', hasDraw: false, order: 19 },
  { id: 'esports',           name: 'Esports',           icon: MdSportsEsports,     color: 'text-violet-400',  dotBg: 'bg-violet-500',  accentBar: 'bg-violet-500',  hasDraw: false, order: 20 },
  { id: 'water_polo',        name: 'Water Polo',        icon: MdPool,              color: 'text-sky-500',     dotBg: 'bg-sky-500',     accentBar: 'bg-sky-500',     hasDraw: true,  order: 21 },
  { id: 'field_hockey',      name: 'Field Hockey',      icon: FieldHockeyIcon,     color: 'text-teal-500',    dotBg: 'bg-teal-500',    accentBar: 'bg-teal-500',    hasDraw: true,  order: 22 },
  { id: 'golf',              name: 'Golf',              icon: MdSportsGolf,        color: 'text-green-400',   dotBg: 'bg-green-400',   accentBar: 'bg-green-400',   hasDraw: false, order: 23 },
  { id: 'motorsport',        name: 'Motorsport',        icon: MdSportsMotorsports, color: 'text-red-400',     dotBg: 'bg-red-500',     accentBar: 'bg-red-500',     hasDraw: false, order: 24 },
  { id: 'cycling',           name: 'Cycling',           icon: MdPedalBike,         color: 'text-yellow-400',  dotBg: 'bg-yellow-400',  accentBar: 'bg-yellow-400',  hasDraw: false, order: 25 },
  { id: 'beach_volleyball',  name: 'Beach Volleyball',  icon: MdSportsVolleyball,  color: 'text-yellow-400',  dotBg: 'bg-yellow-400',  accentBar: 'bg-yellow-400',  hasDraw: false, order: 26 },
  { id: 'aussie_rules',      name: 'Aussie Rules',      icon: MdSportsFootball,    color: 'text-yellow-500',  dotBg: 'bg-yellow-500',  accentBar: 'bg-yellow-500',  hasDraw: false, order: 27 },
  { id: 'winter_sports',     name: 'Winter Sports',     icon: MdDownhillSkiing,    color: 'text-cyan-300',    dotBg: 'bg-cyan-300',    accentBar: 'bg-cyan-300',    hasDraw: false, order: 28 },
  { id: 'rugby_union',       name: 'Rugby Union',       icon: MdSportsRugby,       color: 'text-teal-500',    dotBg: 'bg-teal-500',    accentBar: 'bg-teal-500',    hasDraw: true,  order: 29 },
  { id: 'rugby_league',      name: 'Rugby League',      icon: MdSportsRugby,       color: 'text-teal-400',    dotBg: 'bg-teal-400',    accentBar: 'bg-teal-400',    hasDraw: true,  order: 30 },
]

const SPORT_BY_ID = new Map([...SPORTS, ...EXTRA_SPORTS].map(s => [s.id, s]))

const SPORT_ALIASES: Record<string, string> = {
  ice_hockey: 'hockey',
  soccer: 'football',
  ping_pong: 'table_tennis',
}

/** Shown for any sport key the registry does not recognise. */
export const UNKNOWN_SPORT: SportConfig = {
  id: 'unknown',
  name: 'Other',
  icon: MdSportsScore,
  color: 'text-slate-400',
  dotBg: 'bg-slate-400',
  accentBar: 'bg-slate-500',
  hasDraw: false,
  order: 99,
}

export interface CompetitionHeaderTheme {
  headerBg: string
  text: string
  subText: string
  badgeBg: string
  accentBar: string
}

const COMP_THEMES: Record<string, CompetitionHeaderTheme> = {
  cobalt: {
    headerBg: 'bg-[#1D4ED8] hover:bg-[#1E40AF] dark:bg-[#0C4A6E]/70 dark:hover:bg-[#0C4A6E]/90',
    text: 'text-white dark:text-slate-100',
    subText: 'text-blue-100 dark:text-sky-200/90',
    badgeBg: 'bg-white/20 text-white dark:bg-[#182238] dark:text-[#7DD3FC]',
    accentBar: 'bg-emerald-400',
  },
  crimson: {
    headerBg: 'bg-[#DC2626] hover:bg-[#B91C1C] dark:bg-[#7F1D1D]/55 dark:hover:bg-[#7F1D1D]/75',
    text: 'text-white dark:text-slate-100',
    subText: 'text-red-100 dark:text-rose-200/90',
    badgeBg: 'bg-white/20 text-white dark:bg-[#182238] dark:text-[#FCA5A5]',
    accentBar: 'bg-amber-300',
  },
  emerald: {
    headerBg: 'bg-[#047857] hover:bg-[#065F46] dark:bg-[#064E3B]/70 dark:hover:bg-[#064E3B]/90',
    text: 'text-white dark:text-slate-100',
    subText: 'text-emerald-100 dark:text-emerald-200/90',
    badgeBg: 'bg-white/20 text-white dark:bg-[#182238] dark:text-[#6EE7B7]',
    accentBar: 'bg-lime-300',
  },
  orange: {
    headerBg: 'bg-[#EA580C] hover:bg-[#C2410C] dark:bg-[#7C2D12]/60 dark:hover:bg-[#7C2D12]/80',
    text: 'text-white dark:text-slate-100',
    subText: 'text-orange-100 dark:text-orange-200/90',
    badgeBg: 'bg-white/20 text-white dark:bg-[#182238] dark:text-[#FDBA74]',
    accentBar: 'bg-amber-300',
  },
  sky: {
    headerBg: 'bg-[#0284C7] hover:bg-[#0369A1] dark:bg-[#075985]/70 dark:hover:bg-[#075985]/90',
    text: 'text-white dark:text-slate-100',
    subText: 'text-sky-100 dark:text-sky-200/90',
    badgeBg: 'bg-white/20 text-white dark:bg-[#182238] dark:text-[#7DD3FC]',
    accentBar: 'bg-cyan-300',
  },
  indigo: {
    headerBg: 'bg-[#4338CA] hover:bg-[#3730A3] dark:bg-[#312E81]/65 dark:hover:bg-[#312E81]/85',
    text: 'text-white dark:text-slate-100',
    subText: 'text-indigo-100 dark:text-indigo-200/90',
    badgeBg: 'bg-white/20 text-white dark:bg-[#182238] dark:text-[#C7D2FE]',
    accentBar: 'bg-sky-300',
  },
}

/** Deterministic vivid competition band matching Stitch Option D (Dark) & Option E (Light). */
export function getCompetitionHeaderTheme(
  sport?: string | null,
  country?: string | null,
  league?: string | null,
): CompetitionHeaderTheme {
  const sp = String(sport || '').toLowerCase()
  const key = `${country || ''} ${league || ''}`.toLowerCase()
  if (sp === 'basketball' || sp === 'american_football' || sp === 'aussie_rules') return COMP_THEMES.orange
  if (sp === 'hockey' || sp === 'floorball' || sp === 'water_polo' || sp === 'winter_sports') return COMP_THEMES.sky
  if (sp === 'tennis' || sp === 'table_tennis') return COMP_THEMES.emerald
  if (sp === 'baseball' || sp === 'darts' || sp === 'mma' || sp === 'boxing' || sp === 'motorsport') return COMP_THEMES.crimson
  if (sp === 'handball' || sp === 'volleyball' || sp === 'bandy' || sp === 'esports') return COMP_THEMES.indigo
  if (sp === 'rugby' || sp === 'rugby_union' || sp === 'rugby_league' || sp === 'futsal' || sp === 'cricket' || sp === 'badminton' || sp === 'snooker' || sp === 'field_hockey' || sp === 'golf') return COMP_THEMES.emerald
  // Football: unmistakable league color coding (matching Option D/E renders)
  if (key.includes('premier league') || key.includes('england')) return COMP_THEMES.cobalt
  if (key.includes('la liga') || key.includes('laliga') || key.includes('spain')) return COMP_THEMES.crimson
  if (key.includes('serie a') || key.includes('italy')) return COMP_THEMES.emerald
  if (key.includes('bundesliga') || key.includes('germany')) return COMP_THEMES.orange
  if (key.includes('champions') || key.includes('europa') || key.includes('ligue 1') || key.includes('france')) return COMP_THEMES.indigo
  let hash = 0
  for (let i = 0; i < key.length; i++) hash = ((hash << 5) - hash + key.charCodeAt(i)) | 0
  const palette = ['cobalt', 'crimson', 'emerald', 'indigo', 'sky', 'orange']
  return COMP_THEMES[palette[Math.abs(hash) % palette.length]]
}

/**
 * Config for a raw sport key. Always returns something, so an unexpected key
 * from the backend shows up as "Inne" instead of vanishing from the counts.
 */
export function getSportConfig(id: string | null | undefined): SportConfig {
  if (!id) return UNKNOWN_SPORT
  const raw = id.trim().toLowerCase().replace(/[\s-]+/g, '_')
  const norm = SPORT_ALIASES[raw] ?? raw
  return SPORT_BY_ID.get(norm) ?? { ...UNKNOWN_SPORT, id: norm, name: humaniseSportKey(norm) }
}

/** `table_tennis` → `Table tennis`, used only for keys missing from the registry. */
function humaniseSportKey(id: string): string {
  const spaced = id.replace(/[_-]+/g, ' ').trim()
  return spaced.charAt(0).toUpperCase() + spaced.slice(1)
}

/**
 * Sports to list in the sidebar, built from the counts the API actually
 * returned. Known sports keep the curated order; anything unrecognised is
 * appended so the per-sport numbers always add up to the total.
 */
export function sportsFromCounts(
  counts: Record<string, number>,
): { config: SportConfig; count: number }[] {
  return Object.entries(counts)
    .filter(([, count]) => count > 0)
    .map(([id, count]) => ({ config: getSportConfig(id), count }))
    .sort((a, b) => a.config.order - b.config.order || b.count - a.count)
}

// ---------------------------------------------------------------------------
// Market labels
// ---------------------------------------------------------------------------
export const PREDICTION_LABELS: Record<string, string> = {
  '1': 'Home',
  'X': 'Draw',
  '2': 'Away',
  '1X': 'Home or draw',
  'X2': 'Draw or away',
  '12': 'No draw',
}

export const PREDICTION_COLORS: Record<string, string> = {
  '1':  'bg-emerald-500 text-white',
  'X':  'bg-amber-500 text-white',
  '2':  'bg-rose-500 text-white',
  '1X': 'bg-emerald-400 text-white',
  'X2': 'bg-amber-400 text-white',
  '12': 'bg-violet-500 text-white',
}

/**
 * Whether the SofaScore fan vote is shown per match.
 *
 * Hidden on request: the crowd's split is an input to the model, not a verdict
 * for the reader, and showing it next to our own pick invited comparing the two
 * as if they were competing tips. The data still reaches the scoring engine and
 * is still listed on the data-sources page, so nothing is hidden about where the
 * numbers come from — only the per-match widget is gone. Flip to `true` to bring
 * it back.
 */
export const SHOW_FAN_VOTE = false

/** Column headers above the odds buttons. */
export const MARKET_COLUMNS_3WAY = ['1', 'X', '2'] as const
export const MARKET_COLUMNS_2WAY = ['1', '2'] as const

// ---------------------------------------------------------------------------
// Confidence tiers
// ---------------------------------------------------------------------------
export function getConfidenceTier(confidence: number) {
  if (confidence >= 85) return { label: 'Very high', color: 'text-emerald-400', bg: 'bg-emerald-500' }
  if (confidence >= 70) return { label: 'High',          color: 'text-sky-400',     bg: 'bg-sky-500'     }
  if (confidence >= 55) return { label: 'Medium',        color: 'text-amber-400',   bg: 'bg-amber-500'   }
  return { label: 'Low', color: 'text-zinc-400', bg: 'bg-zinc-500' }
}

// ---------------------------------------------------------------------------
// Quick filter presets
// ---------------------------------------------------------------------------
export const QUICK_FILTERS = [
  { id: 'top-conf',   label: 'Top confidence', action: { minConfidence: 70, hasPredictions: true } },
  { id: 'model-picks', label: 'Model picks',   action: { geminiRecommendation: 'HIGH' as const, hasPredictions: true } },
  { id: 'today',      label: 'Today',          action: { date: 'today' as const } },
  { id: 'tomorrow',   label: 'Tomorrow',       action: { date: 'tomorrow' as const } },
]

// ---------------------------------------------------------------------------
// Default filter state
// ---------------------------------------------------------------------------
export const DEFAULT_FILTERS = {
  sport: 'all' as const,
  league: null,
  date: null,
  minConfidence: 0,
  hasOdds: false,
  hasPredictions: false,
  hasSofascore: false,
  search: '',
  sortBy: 'time' as const,
  sortOrder: 'asc' as const,
  geminiRecommendation: 'all' as const,
  gradeFilter: 'all' as const,
}
