// ============================================================================
// SPORTS DASHBOARD - API Client
// ============================================================================
import { API_BASE_URL } from './constants'
import type {
  Match,
  MediaInfo,
  StatsData,
  ApiResponse,
  LiveScore,
  WeatherData,
  OddsMove,
  TeamNews,
  StandingsCatalogResponse,
  CompetitionTableData,
  MatchStandingsResponse,
  LiveMatchDetail,
  LiveHotResponse,
  DataHubStatus,
  GradeAResponse,
} from './types'

/** Get auth token from zustand store (lazy import to avoid circular deps) */
function getAuthToken(): string {
  try {
    // Access zustand store outside React
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    const { useAuthStore } = require('@/store/authStore')
    return useAuthStore.getState().getToken()
  } catch {
    return ''
  }
}

async function fetchApi<T>(
  endpoint: string,
  options?: RequestInit & { auth?: boolean; timeoutMs?: number },
): Promise<T> {
  const url = `${API_BASE_URL}${endpoint}`
  const { auth, timeoutMs = 18_000, signal: externalSignal, ...fetchOpts } = options ?? {}
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(fetchOpts.headers as Record<string, string> ?? {}),
  }

  // Attach auth token when available (unless explicitly disabled).
  // Needed on GET /api/matches too, so the server can unlock Grade A for
  // active subscribers via the paywall.
  if (auth !== false && !headers['Authorization']) {
    const token = getAuthToken()
    if (token) headers['Authorization'] = token
  }

  // Guard against stalled backend requests freezing buttons/spinners indefinitely.
  const controller = new AbortController()
  const onExternalAbort = () => controller.abort()
  if (externalSignal) {
    if (externalSignal.aborted) controller.abort()
    else externalSignal.addEventListener('abort', onExternalAbort, { once: true })
  }
  const timer = timeoutMs > 0 ? setTimeout(() => controller.abort(), timeoutMs) : null

  try {
    const res = await fetch(url, { ...fetchOpts, headers, signal: controller.signal })
    if (!res.ok) {
      const body = await res.text().catch(() => '')
      throw new Error(`API Error ${res.status}: ${res.statusText}${body ? ` - ${body}` : ''}`)
    }
    return res.json()
  } catch (err) {
    if (err instanceof DOMException && err.name === 'AbortError' && !externalSignal?.aborted) {
      throw new Error('Request timed out. Please try again.')
    }
    throw err
  } finally {
    if (timer !== null) clearTimeout(timer)
    if (externalSignal) externalSignal.removeEventListener('abort', onExternalAbort)
  }
}

// ---------------------------------------------------------------------------
// Matches
// ---------------------------------------------------------------------------
export async function getMatches(params: {
  date?: string
  sport?: string
  search?: string
  grade?: string
  page?: number
  per_page?: number
  sort?: string
}): Promise<ApiResponse<Match[]>> {
  const searchParams = new URLSearchParams()
  if (params.date) searchParams.set('date', params.date)
  if (params.sport && params.sport !== 'all') searchParams.set('sport', params.sport)
  if (params.search) searchParams.set('search', params.search)
  if (params.grade && params.grade !== 'all') searchParams.set('grade', params.grade)
  if (params.page) searchParams.set('page', String(params.page))
  if (params.per_page) searchParams.set('per_page', String(params.per_page))
  if (params.sort) searchParams.set('sort', params.sort)

  const qs = searchParams.toString()
  return fetchApi<ApiResponse<Match[]>>(`/api/matches${qs ? '?' + qs : ''}`)
}

export async function getGradeAMatches(params?: {
  date?: string
  sport?: string
}): Promise<GradeAResponse> {
  const sp = new URLSearchParams()
  if (params?.date) sp.set('date', params.date)
  if (params?.sport && params.sport !== 'all') sp.set('sport', params.sport)
  const qs = sp.toString()
  return fetchApi<GradeAResponse>(`/api/grade-a${qs ? '?' + qs : ''}`)
}

export async function getMatch(id: string): Promise<Match> {
  return fetchApi<Match>(`/api/matches/${id}`)
}

export async function lookupMatch(params: {
  id?: string
  eventId?: string
  sport?: string
  date?: string
  home?: string
  away?: string
}): Promise<Match> {
  const sp = new URLSearchParams()
  if (params.id) sp.set('id', params.id)
  if (params.eventId) sp.set('event_id', params.eventId)
  if (params.sport && params.sport !== 'all') sp.set('sport', params.sport)
  if (params.date) sp.set('date', params.date)
  if (params.home) sp.set('home', params.home)
  if (params.away) sp.set('away', params.away)
  return fetchApi<Match>(`/api/matches/lookup?${sp.toString()}`)
}

export function matchHref(
  match: Pick<Match, 'id' | 'eventId' | 'sport' | 'date' | 'homeTeam' | 'awayTeam' | 'locked'>,
  opts?: { from?: string; tab?: string },
): string {
  const sp = new URLSearchParams()
  if (match.sport) sp.set('sport', String(match.sport))
  if (match.date) sp.set('date', String(match.date).slice(0, 10))
  if (match.eventId) sp.set('event', String(match.eventId))
  if (match.id != null && String(match.id) !== '') sp.set('id', String(match.id))
  if (match.locked) {
    sp.set('locked', '1')
  } else {
    if (match.homeTeam) sp.set('home', match.homeTeam)
    if (match.awayTeam) sp.set('away', match.awayTeam)
  }
  if (opts?.from) sp.set('from', opts.from)
  if (opts?.tab) sp.set('tab', opts.tab)
  return `/match?${sp.toString()}`
}

// ---------------------------------------------------------------------------
// Stats
// ---------------------------------------------------------------------------
export async function getStats(days?: number): Promise<StatsData> {
  const qs = days ? `?days=${days}` : ''
  return fetchApi<StatsData>(`/api/stats${qs}`)
}

// ---------------------------------------------------------------------------
// Sports & Dates
// ---------------------------------------------------------------------------
export async function getAvailableSports(): Promise<string[]> {
  const res = await fetchApi<{ sports: string[] }>('/api/sports')
  return res.sports
}

export async function getAvailableDates(): Promise<string[]> {
  const res = await fetchApi<{ dates: string[] }>('/api/dates')
  return res.dates
}

// ---------------------------------------------------------------------------
// Live Scores
// ---------------------------------------------------------------------------
export async function getLiveScores(sport: string = 'all'): Promise<LiveScore[]> {
  try {
    const sp = encodeURIComponent(sport || 'all')
    const res = await fetchApi<{ scores: LiveScore[] }>(`/api/live-scores?sport=${sp}`)
    return res.scores ?? []
  } catch (err) {
    console.warn('[LiveScores] Fetch failed:', err instanceof Error ? err.message : err)
    return []
  }
}

export async function getLiveMatchDetail(params: {
  eventId: string
  sport: string
  home?: string | null
  away?: string | null
  date?: string | null
  homeScore?: number | null
  awayScore?: number | null
  minute?: string | null
  status?: string | null
  preHome?: number | null
  preDraw?: number | null
  preAway?: number | null
}): Promise<LiveMatchDetail> {
  const sp = new URLSearchParams()
  sp.set('event_id', params.eventId)
  sp.set('sport', params.sport)
  if (params.home) sp.set('home', params.home)
  if (params.away) sp.set('away', params.away)
  if (params.date) sp.set('date', params.date)
  if (params.homeScore != null) sp.set('home_score', String(params.homeScore))
  if (params.awayScore != null) sp.set('away_score', String(params.awayScore))
  if (params.minute) sp.set('minute', params.minute)
  if (params.status) sp.set('status', params.status)
  if (params.preHome != null) sp.set('pre_home', String(params.preHome))
  if (params.preDraw != null) sp.set('pre_draw', String(params.preDraw))
  if (params.preAway != null) sp.set('pre_away', String(params.preAway))
  return fetchApi(`/api/live-match?${sp.toString()}`)
}

export async function getLiveHotMatches(sport: string = 'all'): Promise<LiveHotResponse> {
  const sp = encodeURIComponent(sport || 'all')
  return fetchApi(`/api/live-hot?sport=${sp}`)
}

export async function getDataHubStatus(): Promise<DataHubStatus> {
  return fetchApi('/api/data-hub/status', { auth: false })
}

// ---------------------------------------------------------------------------
// User Bets (backed by Heroku API → Supabase)
// ---------------------------------------------------------------------------

export interface ApiBet {
  id: number
  home_team: string
  away_team: string
  match_date: string
  match_time?: string
  sport: string
  league?: string
  bet_selection: string
  odds_at_bet: number
  stake: number
  status: string          // pending | won | lost | void
  actual_result?: string
  home_score?: number | null
  away_score?: number | null
  profit?: number | null
  notes?: string
  created_at: string
  homeMedia?: MediaInfo | null
  awayMedia?: MediaInfo | null
}

export interface ApiBetStats {
  total_bets: number
  won?: number
  lost?: number
  pending?: number
  won_bets?: number
  lost_bets?: number
  pending_bets?: number
  void_count?: number
  win_rate: number | null
  total_staked: number
  total_profit: number
  roi: number | null
}

export async function getBets(params?: {
  status?: string
  days?: number
  limit?: number
}): Promise<{ bets: ApiBet[]; count: number }> {
  const sp = new URLSearchParams()
  if (params?.status) sp.set('status', params.status)
  if (params?.days) sp.set('days', String(params.days))
  if (params?.limit) sp.set('limit', String(params.limit))
  const qs = sp.toString()
  return fetchApi(`/api/bets${qs ? '?' + qs : ''}`)
}

export async function createBet(data: {
  home_team: string
  away_team: string
  match_date: string
  match_time?: string
  bet_selection: string
  odds_at_bet: number
  stake?: number
  sport?: string
  league?: string
  notes?: string
}): Promise<{ success: boolean; bet_id: number; message: string }> {
  return fetchApi('/api/bets', {
    method: 'POST',
    body: JSON.stringify(data),
  })
}

export async function settleBet(betId: number, data: {
  actual_result?: string
  home_score?: number
  away_score?: number
  status?: 'won' | 'lost' | 'void'
}): Promise<{ success: boolean; status?: string; profit?: number }> {
  return fetchApi(`/api/bets/${betId}`, {
    method: 'PUT',
    body: JSON.stringify(data),
  })
}

export async function autoSettleBets(): Promise<{
  settled: number
  checked: number
  details: { bet_id: number; match: string; status: string; score: string; profit: number }[]
}> {
  return fetchApi('/api/bets/auto-settle', { method: 'POST' })
}

export async function deleteBet(betId: number): Promise<{ success: boolean }> {
  return fetchApi(`/api/bets/${betId}`, { method: 'DELETE' })
}

export async function getBetStats(): Promise<ApiBetStats> {
  return fetchApi('/api/bets/stats')
}

// ---------------------------------------------------------------------------
// Weather (Open-Meteo via backend proxy with cache)
// ---------------------------------------------------------------------------
export async function getWeather(city: string, date?: string): Promise<WeatherData> {
  const sp = new URLSearchParams()
  sp.set('city', city)
  if (date) sp.set('date', date)
  return fetchApi(`/api/weather?${sp.toString()}`)
}

// ---------------------------------------------------------------------------
// League Standings (Football-Data.org via backend proxy)
// ---------------------------------------------------------------------------

export interface StandingRow {
  position: number
  team: string
  teamCrest: string
  played: number
  won: number
  draw: number
  lost: number
  goalsFor: number
  goalsAgainst: number
  goalDifference: number
  points: number
  form: string
}

export interface StandingsData {
  league: string
  leagueCode: string
  season: string
  standings: StandingRow[]
}

export async function getStandings(league: string = 'PL'): Promise<StandingsData> {
  return fetchApi(`/api/standings?league=${league}`)
}

export async function getAvailableLeagues(): Promise<{ leagues: { code: string; name: string }[] }> {
  return fetchApi('/api/standings/leagues')
}

// ---------------------------------------------------------------------------
// Separate League & Cup Standings (Livesport snapshots + cached live fallback)
// ---------------------------------------------------------------------------

export async function getStandingsCatalog(params?: {
  date?: string
  sport?: string
  category?: 'league' | 'cup'
}): Promise<StandingsCatalogResponse> {
  const sp = new URLSearchParams()
  if (params?.date) sp.set('date', params.date)
  if (params?.sport && params.sport !== 'all') sp.set('sport', params.sport)
  if (params?.category) sp.set('category', params.category)
  const qs = sp.toString()
  return fetchApi(`/api/standings/catalog${qs ? `?${qs}` : ''}`)
}

export async function getCompetitionTable(params: {
  tableId: string
  date?: string
  home?: string
  away?: string
}): Promise<CompetitionTableData> {
  const sp = new URLSearchParams()
  sp.set('table_id', params.tableId)
  if (params.date) sp.set('date', params.date)
  if (params.home) sp.set('home', params.home)
  if (params.away) sp.set('away', params.away)
  return fetchApi(`/api/standings/table?${sp.toString()}`)
}

export async function getMatchStandings(params: {
  sport: string
  home?: string
  away?: string
  date?: string
  eventId?: string | null
  league?: string | null
  country?: string | null
  tableId?: string | null
  competitionType?: string | null
  homeLeagueTableId?: string | null
  awayLeagueTableId?: string | null
}): Promise<MatchStandingsResponse> {
  const sp = new URLSearchParams()
  sp.set('sport', params.sport)
  if (params.home) sp.set('home', params.home)
  if (params.away) sp.set('away', params.away)
  if (params.date) sp.set('date', params.date)
  if (params.eventId) sp.set('event_id', params.eventId)
  if (params.league) sp.set('league', params.league)
  if (params.country) sp.set('country', params.country)
  if (params.tableId) sp.set('table_id', params.tableId)
  if (params.competitionType) sp.set('competition_type', params.competitionType)
  if (params.homeLeagueTableId) sp.set('home_league_table_id', params.homeLeagueTableId)
  if (params.awayLeagueTableId) sp.set('away_league_table_id', params.awayLeagueTableId)
  return fetchApi(`/api/standings/match?${sp.toString()}`)
}

// ---------------------------------------------------------------------------
// Team / League metadata (TheSportsDB via backend proxy)
// ---------------------------------------------------------------------------

export interface TeamInfo {
  name: string
  nameShort: string
  badge: string
  logo: string
  jersey: string
  stadium: string
  stadiumCapacity: string
  stadiumThumb: string
  country: string
  league: string
  description: string
  formedYear: string
  website: string
}

export async function getTeamInfo(team: string): Promise<TeamInfo> {
  return fetchApi(`/api/team-info?team=${encodeURIComponent(team)}`)
}

// ---------------------------------------------------------------------------
// Subscription / checkout (Pro Weekly $6.99 → Grade A access)
// ---------------------------------------------------------------------------

export type FeedbackCategory = 'bug' | 'feature' | 'billing' | 'other'

export async function submitFeedback(payload: {
  category: FeedbackCategory
  message: string
  email?: string
  pagePath?: string
}): Promise<{ success: boolean; id?: number; message?: string }> {
  return fetchApi('/api/feedback', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export interface SubscriptionStatus {
  active: boolean
  status: string
  current_period_end: string | null
  plan?: string
  isVip?: boolean
  isOwner?: boolean
  mcpAccess?: boolean
  paymentsConfigured?: boolean
}

export interface VipMcpKeyInfo {
  id?: string
  token_kind?: string
  token_prefix: string
  label?: string
  expires_at?: string | null
  last_used_at?: string | null
  created_at?: string
}

export interface VipMcpStatus {
  mcpAccess: boolean
  isVip: boolean
  isOwner: boolean
  plan: string
  status: string
  currentPeriodEnd: string | null
  endpoint: string
  activeKeys: VipMcpKeyInfo[]
  rateLimit: {
    hourUsed: number
    hourLimit: number
    dayUsed: number
    dayLimit: number
  }
}

export interface CreatedVipMcpKey {
  token: string
  prefix: string
  label: string
  createdAt: string
  endpoint: string
}

/** Fetch the current user's subscription status (requires auth). */
export async function getSubscriptionStatus(refresh = false): Promise<SubscriptionStatus> {
  const token = getAuthToken()
  const qs = refresh ? '?refresh=1' : ''
  return fetchApi<SubscriptionStatus>(`/api/subscription/status${qs}`, {
    headers: token ? { Authorization: token } : {},
  })
}

/** Create a Stripe Checkout session and return the redirect URL. */
export async function createCheckoutSession(
  email?: string,
  plan: 'weekly' | 'monthly' | 'quarterly' | 'vip' = 'weekly',
  promoCode?: string,
): Promise<{ url: string; id: string }> {
  const payload: Record<string, string | undefined> = { email, plan }
  if (promoCode && promoCode.trim()) {
    payload.promoCode = promoCode.trim().toUpperCase()
  }
  return fetchApi('/api/checkout', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export async function getVipMcpStatus(refresh = false): Promise<VipMcpStatus> {
  const token = getAuthToken()
  const qs = refresh ? '?refresh=1' : ''
  return fetchApi<VipMcpStatus>(`/api/vip-mcp/status${qs}`, {
    headers: token ? { Authorization: token } : {},
  })
}

export async function createVipMcpKey(label = 'Gemini / AI Client'): Promise<CreatedVipMcpKey> {
  const token = getAuthToken()
  return fetchApi<CreatedVipMcpKey>('/api/vip-mcp/keys', {
    method: 'POST',
    headers: token ? { Authorization: token } : {},
    body: JSON.stringify({ label }),
  })
}

export async function revokeVipMcpKeys(): Promise<{ revoked: boolean }> {
  const token = getAuthToken()
  return fetchApi<{ revoked: boolean }>('/api/vip-mcp/keys', {
    method: 'DELETE',
    headers: token ? { Authorization: token } : {},
  })
}

export async function approveVipOAuth(payload: {
  client_id: string
  redirect_uri: string
  code_challenge: string
  code_challenge_method: string
  state?: string
  scope?: string
}): Promise<{ redirectUrl: string }> {
  const token = getAuthToken()
  return fetchApi<{ redirectUrl: string }>('/api/vip-mcp/oauth/approve', {
    method: 'POST',
    headers: token ? { Authorization: token } : {},
    body: JSON.stringify(payload),
  })
}

// ---------------------------------------------------------------------------
// Match comments
// ---------------------------------------------------------------------------

export interface MatchComment {
  id: number
  body: string
  author: string
  createdAt: string
  /** Whether the signed-in reader wrote it, so deletion can be offered. */
  isMine: boolean
}

export interface CommentsResponse {
  comments: MatchComment[]
  /** False when the server has no database configured. */
  available: boolean
}

export async function getComments(matchId: string | number): Promise<CommentsResponse> {
  return fetchApi<CommentsResponse>(`/api/matches/${encodeURIComponent(String(matchId))}/comments`)
}

export async function addComment(
  matchId: string | number,
  body: string,
  author?: string,
): Promise<MatchComment> {
  return fetchApi<MatchComment>(
    `/api/matches/${encodeURIComponent(String(matchId))}/comments`,
    { method: 'POST', body: JSON.stringify({ body, author }) },
  )
}

export async function deleteComment(commentId: number): Promise<{ deleted: number }> {
  return fetchApi<{ deleted: number }>(`/api/comments/${commentId}`, { method: 'DELETE' })
}

// ---------------------------------------------------------------------------
// Reader preferences
// ---------------------------------------------------------------------------

export interface Preferences {
  sports: string[]
  leagues: string[]
  /** False until the questionnaire has been answered, even with empty answers. */
  onboarded: boolean
  available: boolean
}

export async function getPreferences(): Promise<Preferences> {
  return fetchApi<Preferences>('/api/preferences')
}

export async function savePreferences(
  sports: string[],
  leagues: string[],
): Promise<{ saved: boolean }> {
  return fetchApi<{ saved: boolean }>('/api/preferences', {
    method: 'PUT',
    body: JSON.stringify({ sports, leagues, onboarded: true }),
  })
}

// ---------------------------------------------------------------------------
// Dropping odds
// ---------------------------------------------------------------------------

export interface DroppingOddsEvent {
  matchId: number | string
  sport: string
  league: string
  homeTeam: string
  awayTeam: string
  homeLogo?: string
  awayLogo?: string
  homeMedia?: MediaInfo | null
  awayMedia?: MediaInfo | null
  eventDate: string
  eventTime: string
  matchUrl: string
  livesportUrl: string
  /** Side the price fell on: '1', 'X' or '2'. */
  outcome: string
  focusTeam: string
  openOdds: number | null
  currentOdds: number | null
  maxOdds: number | null
  dropPct: number | null
  /** Our pick on this event vs the move: with / against / none / locked (paywall). */
  ourRelation?: 'with' | 'against' | 'no_pick' | 'locked'
  ourPick?: string | null
  ourSource?: string | null
  /** Analysis attached by the pipeline; absent on roughly half the archive. */
  homeForm: string[]
  awayForm: string[]
  h2hCount: number | null
  h2hHomeWins: number | null
  h2hAwayWins: number | null
  h2hWinRate: number | null
  lastH2hDate: string
  lastH2hScore: string
  formAdvantage: boolean
  favorite: string
  advancedScore: number | null
  forebetPrediction: string
  forebetProbability: number | null
  enrichmentStatus: string
  scrapedAt: string
  detectedAt?: string | null
  kickoffUtc?: string | null
  kickoff_utc?: string | null
  /** True for server-masked Glass Wall teaser rows (#4..N on live dates). */
  locked?: boolean
  drop_pct?: number | null
  /** True for sharp moves (>=10% drop or historically profitable segment). */
  smartMoney?: boolean
  /** True when live Smart Money event details are reserved for Pro subscribers. */
  smartMoneyLocked?: boolean
  /** Historical verdict for moves in the same sport and side. */
  verdict?: DropVerdict
  cause?: import('./types').OddsMoveCause | null
  causeCategory?: string | null
  causeLabel?: string | null
  morningOdds?: number | null
  afternoonOdds?: number | null
  morningToAfternoonPct?: number | null
  velocity?: string | null
}

export interface MarketMoverEvent {
  matchId?: string
  sport: string
  homeTeam?: string
  awayTeam?: string
  match?: string
  league?: string
  eventDate: string
  eventTime?: string
  kickoffUtc?: string | null
  side?: 'home' | 'away' | 'draw' | string
  direction: 'down' | 'up' | string
  openOdds: number | null
  morningOdds?: number | null
  afternoonOdds?: number | null
  currentOdds: number | null
  changePct: number
  morningToAfternoonPct?: number | null
  velocity?: string | null
  predictionGrade?: string
  isTopPick?: boolean
  homeMedia?: MediaInfo | null
  awayMedia?: MediaInfo | null
  cause?: import('./types').OddsMoveCause | null
  causeCategory?: string | null
  causeLabel?: string | null
  locked?: boolean
}

export interface DropVerdict {
  verdict: 'warto' | 'nie_warto' | 'za_malo_danych'
  reason?: string
  reasonCode?: string
  /** English reason; `reason` stays Polish for the e-mails. */
  reasonEn?: string
  label?: string
  locked?: boolean
  segment?: string
  /** Settled moves the verdict rests on. */
  n?: number
  hitRate?: number | null
  /** ROI at the scraped price, and at a price 5% worse. */
  roi?: number | null
  roiRealistic?: number | null
}

export interface DroppingOddsResponse {
  isSubscriber?: boolean
  freePreviewCount?: number
  lockedCount?: number
  smartMoneyLockedCount?: number
  comparison?: { with: number; against: number; no_pick: number }
  date: string | null
  events: DroppingOddsEvent[]
  marketMovers?: MarketMoverEvent[]
  movementSummary?: {
    total: number
    drops: number
    rises: number
    withCause: number
    byCategory?: Record<string, number>
  }
  sportCounts: Record<string, number>
  availableDates: string[]
  /** History the verdicts were built from; null when no model exists yet. */
  model?: { settled?: number; dateRange?: { from: string; to: string } | null; generatedAt?: string } | null
  summary: {
    count: number
    medianDrop?: number | null
    maxDrop?: number | null
    bigMoves?: number
  }
}

export async function getDroppingOdds(params: {
  date?: string
  sport?: string
} = {}): Promise<DroppingOddsResponse> {
  const search = new URLSearchParams()
  if (params.date) search.set('date', params.date)
  if (params.sport && params.sport !== 'all') search.set('sport', params.sport)
  const qs = search.toString()
  return fetchApi<DroppingOddsResponse>(`/api/dropping-odds${qs ? '?' + qs : ''}`)
}

export interface OddsCompareOutcomeQuote {
  odds: number
  opening: number | null
  movement: 'UP' | 'DOWN' | null
  changePct: number | null
}

export interface OddsCompareBookmaker {
  slug: string
  name: string
  isSharp: boolean
  home: OddsCompareOutcomeQuote | null
  draw: OddsCompareOutcomeQuote | null
  away: OddsCompareOutcomeQuote | null
  homeOdds: number | null
  drawOdds: number | null
  awayOdds: number | null
  vigPct: number | null
}

export interface OddsCompareBestPrice {
  side: 'home' | 'draw' | 'away' | string
  bestOdds: number
  bestBook: string
  pinnacleOdds: number | null
  fairOdds: number | null
  fairProb: number | null
  vsPinnaclePct: number | null
  evVsFairPct: number | null
  isPositiveEv: boolean
}

export interface OddsCompareFairLine {
  source: string
  sourceMode: 'pinnacle' | 'lowest_vig' | string
  vigPct: number | null
  homeProb: number | null
  drawProb: number | null
  awayProb: number | null
  homeFairOdds: number | null
  drawFairOdds: number | null
  awayFairOdds: number | null
}

export interface OddsCompareResponse {
  eventId: string
  sport: string
  homeTeam: string
  awayTeam: string
  hasDraw: boolean
  bookmakerCount: number
  sharpBenchmark: string | null
  fairLine: OddsCompareFairLine | null
  bestPrices: Record<string, OddsCompareBestPrice>
  bookmakers: OddsCompareBookmaker[]
  oddsMove?: import('./types').OddsMove | null
  updatedAt?: string
}

export async function getOddsCompare(params: {
  eventId: string
  sport: string
  home?: string
  away?: string
  date?: string
}): Promise<OddsCompareResponse> {
  const sp = new URLSearchParams()
  sp.set('event_id', params.eventId)
  sp.set('sport', params.sport)
  if (params.home) sp.set('home', params.home)
  if (params.away) sp.set('away', params.away)
  if (params.date) sp.set('date', params.date)
  return fetchApi<OddsCompareResponse>(`/api/odds-compare?${sp.toString()}`)
}

// ============================================================================
// TOP picks – public track record. Settled picks are public; unsettled ones
// come back only for subscribers (server-side paywall), the rest as `locked`.
// ============================================================================
/** Closing line value aggregate. Headline numbers use Pinnacle closes only. */
export interface TopClv {
  avgPct: number | null
  beatClosePct: number | null
  /** Picks with a Pinnacle closing price and a CLV value. */
  n: number
  /** Earliest pick date that has a CLV value. */
  since?: string | null
  nOddsSafari?: number
  avgPctOddsSafari?: number | null
  /** Closing prices taken from an earlier check (no check in the last 25 min). */
  nApprox?: number
}

export interface TopWithdrawn {
  n: number
  availability: number
  price: number
}

export interface TopBankrollPoint {
  /** kickoffUtc (ISO) or the pick date when the kickoff is unknown. */
  t: string
  /** Bankroll staking stakePct % of the current bankroll. */
  value: number
  /** Same scale, flat 1 unit per pick. */
  flat: number
}

export interface TopBankroll {
  start: number
  points: TopBankrollPoint[]
  final: number | null
  maxDrawdownPct: number | null
}

export interface TopSummary {
  picks: number
  settled: number
  won: number
  pending: number
  hitRate: number | null
  /** Headline ROI, priced at the 2-way equivalent (hockey incl. OT). */
  roi: number | null
  profitUnits: number | null
  /** ROI / profit at the published price, for the methodology note. */
  roiAsStored?: number | null
  profitUnitsAsStored?: number | null
  /** Settled picks that could not be re-priced 2-way and are counted as published. */
  pricedAsStored?: number
  /** Older API versions returned a plain count. */
  withdrawn?: TopWithdrawn | number | null
  clv?: TopClv | null
  /** Only on the top-level summary. */
  bankroll?: TopBankroll | null
}

export type TopOddsMarket = '3way' | '2way' | '2way_equiv'
export type TopAvailStatus = 'ok' | 'block' | 'unknown' | 'stale'

export interface TopPick {
  date: string
  match: string
  homeMedia?: MediaInfo | null
  awayMedia?: MediaInfo | null
  /** Missing on withdrawn picks before kick-off for visitors (selectionLocked). */
  pick?: string
  odds?: number | null
  sport: string
  time?: string
  league?: string
  grade?: string
  signals?: string
  /** 'H2H: Arsenal 3-1-1 (last: 2026-04-12 Arsenal 2-1 Chelsea)' or 'No previous meetings'. */
  h2h?: string
  h2hLast?: string
  result?: { status: string; score?: string; reason?: string } | null
  availabilityNote?: string
  status?: 'won' | 'lost' | 'draw' | 'pending' | 'withdrawn' | 'void' | null
  odds2?: number | null
  oddsMarket?: TopOddsMarket | null
  kickoffUtc?: string | null
  kickoffApprox?: boolean | null
  publishedAt?: string | null
  stakePct?: number | null
  floorOdds?: number | null
  segment?: string | null
  rulesMode?: string | null
  learnedDecision?: string | null
  bestOdds?: number | null
  bestOddsSource?: string | null
  bestOddsAt?: string | null
  booksCount?: number | null
  closingOdds?: number | null
  closingSource?: string | null
  closingAt?: string | null
  closingApprox?: boolean | null
  closingMarket?: TopOddsMarket | null
  clvPct?: number | null
  oddsMove?: OddsMove | null
  teamNews?: TeamNews | null
  withdrawReason?: string | null
  withdrawKind?: 'availability' | 'price' | null
  withdrawnAt?: string | null
  availStatus?: TopAvailStatus | null
  availMinsToKick?: number | null
  availAgeMin?: number | null
  finalCheckMissed?: boolean | null
  /** Withdrawn pick whose selection stays hidden until kick-off. */
  selectionLocked?: boolean
}

/** `withdrawn` used to be a number; normalise both shapes. */
export function topWithdrawn(s: TopSummary | undefined | null): TopWithdrawn {
  const w = s?.withdrawn
  if (typeof w === 'number') return { n: w, availability: w, price: 0 }
  return { n: w?.n ?? 0, availability: w?.availability ?? 0, price: w?.price ?? 0 }
}

/** Pick status from the explicit field, else from the settled result. */
export function topStatus(p: TopPick): string {
  return p.status ?? p.result?.status ?? 'pending'
}

export interface TopLockedPreview {
  id: string
  locked: true
  date: string
  sport: string
  league?: string
  grade?: string
  time?: string
  kickoffUtc?: string | null
  kickoff_utc?: string | null
  publishedAt?: string | null
  odds?: number | null
  closingOdds?: number | null
  clvPct?: number | null
}

export interface TopDay {
  date: string
  summary: TopSummary
  picks: TopPick[]
  locked: number
  lockedPreviews?: TopLockedPreview[]
  lockedByGrade?: Record<string, number>
}

export interface TopMonthlyRow {
  month: string
  picks: number
  settled: number
  won: number
  lost: number
  pending: number
  void?: number
  hitRate: number | null
  roi: number | null
  profitUnits: number | null
  roiAsStored?: number | null
  profitUnitsAsStored?: number | null
  pricedAsStored?: number
  withdrawn?: TopWithdrawn | number | null
  clv?: TopClv | null
}

export interface TopGradeBucket {
  summary: TopSummary
  bySport: Record<string, TopSummary>
  byMonth?: TopMonthlyRow[]
}

/** Local kick-off time (24 h) from kickoffUtc, else the scraped time. */
export function topKickoff(p: { kickoffUtc?: string | null; time?: string }): string {
  if (p.kickoffUtc) {
    const d = new Date(p.kickoffUtc)
    if (!isNaN(d.getTime())) return d.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })
  }
  return p.time ?? ''
}
export interface TopTodayStatus {
  day: string
  state?: string | null
  candidates?: number | null
  picks?: number | null
  updatedAt?: string | null
}
/** One line for a day without picks; null when today has picks or no status. */
export function topTodayLine(t?: TopTodayStatus | null): string | null {
  if (!t) return null
  if (t.state === 'waiting_for_data') return "Waiting for today's data"
  if ((t.picks ?? 0) === 0) return `No pick passed every rule today (${t.candidates ?? 0} candidates checked)`
  return null
}
export interface TopResponse {
  isSubscriber: boolean
  freePreviewCount?: number
  totalLockedCount?: number
  todayStatus?: TopTodayStatus | null
  summary: TopSummary
  bySport: Record<string, TopSummary>
  byMonth?: TopMonthlyRow[]
  byGrade?: Record<string, TopGradeBucket>
  byPlan?: {
    pro?: { summary: TopSummary; byMonth?: TopMonthlyRow[] }
    free?: { summary: TopSummary; byMonth?: TopMonthlyRow[] }
  }
  days: TopDay[]
}

export async function getTopPicks(): Promise<TopResponse> {
  return fetchApi<TopResponse>('/api/top')
}

// ---------------------------------------------------------------------------
// Fan Favourites (/api/fan-favourites, SofaScore Fan Vote board)
// ---------------------------------------------------------------------------

export interface FanLastMatch {
  date?: string
  result?: string
  score?: string
  event?: string
}

export interface FanRecentMatch {
  date?: string
  opponent?: string
  venue?: string
  result?: string
  score?: string
  round?: string
  tournament?: string
  durationMin?: number | null
}

export interface FanDetails {
  tournament?: string
  category?: string
  round?: string
  surface?: string
  team?: FanRecentMatch[]
  opponent?: FanRecentMatch[]
}

export interface FanPick {
  details?: FanDetails | null
  id: string
  sport: string
  date?: string
  league?: string
  kickoff?: string | null
  time?: string | null
  band?: string
  /** Pending pick for a non-subscriber: only sport/league/kickoff/band. */
  locked?: boolean
  /** Kicked off or settled: not part of the upcoming list. */
  started?: boolean
  home?: string
  away?: string
  homeMedia?: MediaInfo | null
  awayMedia?: MediaInfo | null
  match?: string
  side?: 'home' | 'away'
  team?: string
  fanPct?: number
  oddsMove?: OddsMove | null
  teamNews?: TeamNews | null
  votes?: number
  sofascoreUrl?: string | null
  odds?: { home: number | null; draw: number | null; away: number | null }
  oddsMarket?: string | null
  bestPrice?: { price: number; bookmaker?: string | null; pinnacle?: number | null; books?: number | null }
  impliedPct?: number
  edgePct?: number
  limit?: { min: number; source: string }
  status?: 'pick' | 'watch'
  form?: { overall: string; venue: string; opponentOverall: string; opponentVenue: string; season?: string }
  h2h?: { total: number; wins: number; losses: number; lastScore?: string | null; lastDate?: string | null; line?: string; last?: string } | null
  /** Newest match of each team against any opponent (livesport dated form). */
  lastMatch?: { team: FanLastMatch | null; opponent: FanLastMatch | null } | null
  forebet?: { prob: number | null; pick?: string | null; exactScore?: string | null }
  modelProb?: number | null
  grade?: string | null
  availability?: { verdict: 'ok' | 'warn' | 'out' | 'unknown'; note?: string }
  result?: { status: 'won' | 'lost' | 'void'; score?: string | null; draw?: boolean } | null
}

export interface FanRecord {
  n: number
  won: number
  hitPct: number | null
  roiPct: number | null
  profitUnits: number | null
  avgOdds: number | null
}

export interface FanStats {
  rows: number
  withVote: number
  fanOk: number
  belowLimit: number
  noOdds: number
  picks: number
}

export interface FanResponse {
  isSubscriber: boolean
  days: { date: string; generatedAt?: string; sports: Record<string, { generatedAt?: string; watch: boolean; picks: FanPick[]; locked: number; upcoming?: number; stats?: FanStats | null }> }[]
  record: { all: FanRecord; bySport: Record<string, FanRecord>; byBand: Record<string, FanRecord> }
  historySince?: string | null
  thresholds?: { minVotes: number; fanPct: Record<string, number>; oddsLimit: Record<string, { min: number; source: string }> }
}

export async function getFanFavourites(): Promise<FanResponse> {
  return fetchApi<FanResponse>('/api/fan-favourites')
}

// ---------------------------------------------------------------------------
// Weekend Slip (/api/weekend-slip). Pending legs are locked for non-subscribers.
// ---------------------------------------------------------------------------
export interface WeekendLeg {
  id: string
  sport: string
  date: string
  kickoff: string | null
  status: 'pending' | 'won' | 'lost' | 'withdrawn'
  withdrawnReason?: string | null
  oddsMove?: OddsMove | null
  teamNews?: TeamNews | null
  locked?: boolean
  source?: 'top' | 'fan' | 'top+fan'
  league?: string
  match?: string
  home?: string
  away?: string
  homeMedia?: MediaInfo | null
  awayMedia?: MediaInfo | null
  pick?: string
  price?: number
  bookmaker?: string | null
  modelProb?: number | null
  fanPct?: number | null
  impliedPct?: number
  edgePct?: number | null
  limit?: { min: number; source: string }
  grade?: string | null
  availability?: string
  availabilityNote?: string
  score?: string | null
}

export interface WeekendSlip {
  id: string
  status: 'pending' | 'adjusted' | 'won' | 'lost' | 'void'
  adjusted?: boolean
  combinedOdds: number | null
  combinedModelProb: number | null
  combinedImpliedPct: number | null
  legs: WeekendLeg[]
  locked?: number
}

export interface WeekendRecord {
  slips: number
  won: number
  hitPct: number | null
  roiPct: number | null
  profitUnits: number | null
  legs: number
  legsWon: number
  void: number
}

export interface WeekendResponse {
  current: string
  weekends: { friday: string; days?: string[]; updatedAt?: string; slips: WeekendSlip[] }[]
  record: WeekendRecord
  note: string
  stakePct: number
  maxLegs: number
  isSubscriber: boolean
  freePreviewCount?: number
  totalLockedCount?: number
}

export async function getWeekendSlip(): Promise<WeekendResponse> {
  return fetchApi<WeekendResponse>('/api/weekend-slip')
}

// ---------------------------------------------------------------------------
// Team history (/api/teams/<name>, stored results, public)
// ---------------------------------------------------------------------------

export interface TeamGame {
  date: string
  opponent: string
  venue: 'home' | 'away'
  /** Team's score first. */
  score: string
  result: 'W' | 'D' | 'L'
}

export interface TeamRecord { w: number; d: number; l: number }

export interface TeamPickRow {
  date: string
  match: string
  pick: string | null
  odds: number | null
  status: string
}

export interface TeamHistory {
  team: string
  sport: string
  media?: MediaInfo | null
  aliases: string[]
  games: number
  last: TeamGame[]
  /** Newest first. */
  form: string
  home: TeamRecord
  away: TeamRecord
  ourPicks: { n: number; won: number; roi: number | null; picks: TeamPickRow[] }
  sources: string[]
}

export type TeamHistoryResult =
  | { found: true; data: TeamHistory }
  | { found: false; suggestions: string[] }

/** 404 is an answer here (unknown team + suggestions), not an error. */
export async function getTeamHistory(name: string, sport: string, limit = 10): Promise<TeamHistoryResult> {
  const qs = new URLSearchParams({ sport, limit: String(limit) })
  const res = await fetch(`${API_BASE_URL}/api/teams/${encodeURIComponent(name)}?${qs}`)
  if (res.status === 404) {
    const body = await res.json().catch(() => ({}))
    return { found: false, suggestions: Array.isArray(body?.suggestions) ? body.suggestions : [] }
  }
  if (!res.ok) throw new Error(`API Error ${res.status}`)
  return { found: true, data: await res.json() }
}

/** Link to the team page (static export: name and sport travel as query params). */
export function teamHref(name: string, sport: string): string {
  return `/team?${new URLSearchParams({ sport, name })}`
}

// Stripe Customer Portal: cancel or change the card without contacting us.
export async function openBillingPortal(): Promise<{ url: string }> {
  return fetchApi('/api/billing-portal', { method: 'POST' })
}

// ---------------------------------------------------------------------------
// Over/Under, BTTS & Sets O/U (/api/totals) + Multi-Source Lineups (/api/lineups)
// ---------------------------------------------------------------------------

export interface TotalsSideStats {
  n: number
  avgScored: number
  avgConceded: number
  avgTotal?: number
  overPct?: number
  bttsPct?: number
  scoredPct?: number
  last5Totals?: number[]
}

export interface TotalsH2HStats {
  n: number
  avgTotal?: number | null
  overPct?: number | null
  bttsPct?: number | null
  scores: string[]
}

export interface TotalsLineups {
  homeOut: string[]
  awayOut: string[]
  homeOutCount: number
  awayOutCount: number
  homeConfirmed: number
  awayConfirmed: number
  sources: string[]
}

export interface TotalsGameRow {
  date: string
  venue?: 'H' | 'A'
  opponent?: string
  score: string
  total: number
  btts: boolean
  status: 'hit' | 'miss' | 'push'
}

export interface TotalsCoverageSummary {
  homeHits: number
  homeN: number
  homePct: number | null
  awayHits: number
  awayN: number
  awayPct: number | null
  h2hHits: number
  h2hN: number
  h2hPct: number | null
  combinedHits: number
  combinedN: number
  combinedPct: number | null
  truncatedForFree?: boolean
  previewLimit?: number
  hiddenRowsCount?: number
}

export interface TotalsPick {
  id: string
  date: string
  sport: string
  league?: string
  time?: string
  kickoff?: string | null
  market: 'over_under' | 'btts' | 'sets_ou'
  line?: number | null
  grade: 'A' | 'B' | 'C'
  bookmaker?: string
  locked?: boolean
  edgeBand?: string
  home?: string
  away?: string
  match?: string
  homeMedia?: MediaInfo | null
  awayMedia?: MediaInfo | null
  side?: 'OVER' | 'UNDER' | 'YES' | 'NO'
  pickLabel?: string
  odds?: number
  overOdds?: number
  underOdds?: number
  yesOdds?: number
  noOdds?: number
  vigPct?: number | null
  modelPct?: number
  impliedPct?: number
  fairPct?: number
  edgePct?: number
  evPct?: number
  expectedTotal?: number | null
  forebet?: { avgGoals?: number; exactScore?: string; exactTotal?: number; exactBtts?: boolean } | null
  forebetAgrees?: boolean | null
  h2hAgrees?: boolean | null
  stats?: {
    home: TotalsSideStats
    away: TotalsSideStats
    h2h: TotalsH2HStats
    homeRecent?: TotalsGameRow[]
    awayRecent?: TotalsGameRow[]
    h2hRecent?: TotalsGameRow[]
    coverage?: TotalsCoverageSummary
  }
  lineups?: TotalsLineups | null
  result?: { status: 'won' | 'lost' | 'void'; score?: string } | null
}

export interface TotalsRecordRow {
  n: number
  won: number
  void: number
  hitPct: number | null
  roiPct: number | null
  profitUnits: number | null
  avgOdds: number | null
}

export interface TotalsDay {
  date: string
  generatedAt?: string
  stats?: { matchesScanned: number; withPinnacleLines: number; withLivesportLines: number }
  locked: number
  picks: TotalsPick[]
}

export interface TotalsResponse {
  isSubscriber: boolean
  freePreviewCount?: number
  totalLockedCount?: number
  updatedAt: string | null
  days: TotalsDay[]
  record: {
    all: TotalsRecordRow
    bySport: Record<string, TotalsRecordRow>
    byMarket: Record<string, TotalsRecordRow>
    byGrade: Record<string, TotalsRecordRow>
  }
}

export async function getTotalsBtts(params?: {
  sport?: string
  market?: string
  date?: string
}): Promise<TotalsResponse> {
  const sp = new URLSearchParams()
  if (params?.sport && params.sport !== 'all') sp.set('sport', params.sport)
  if (params?.market && params.market !== 'all') sp.set('market', params.market)
  if (params?.date) sp.set('date', params.date)
  const qs = sp.toString()
  return fetchApi<TotalsResponse>(`/api/totals${qs ? '?' + qs : ''}`)
}

export interface LineupsSummary {
  date: string | null
  updatedAt?: string | null
  sourcesCount: number
  teamsCount: number
  playersCount: number
  sources: Record<string, { teams: number; players: number }>
}

export async function getLineupsSummary(): Promise<LineupsSummary> {
  return fetchApi<LineupsSummary>('/api/lineups')
}

// ---------------------------------------------------------------------------
// Editorial Newsroom (/api/articles — Gemini 4 + Decision 1 + Nano Banana)
// ---------------------------------------------------------------------------

export interface ArticleDecisionManager {
  source?: string
  approveProb: number
  action: 'PUBLISH_STRONG' | 'PUBLISH_STANDARD' | 'WATCHLIST' | 'SKIP_TRAP' | string
  trapRisk: 'low' | 'medium' | 'high' | string
  editorialScore?: number
  confidence?: number
}

export interface ArticleSection {
  heading: string
  paragraphs: string[]
}

export interface ArticleModelPick {
  grade: string
  market?: string
  pickLabel?: string
  line?: number | null
  odds?: number | null
  bookmaker?: string | null
  edgePct?: number | null
  evPct?: number | null
  modelProbPct?: number | null
  locked?: boolean
}

export interface EditorialArticleLocale {
  headline?: string
  deck?: string
  tacticalAngle?: string
  quickVerdict?: string
  keyTakeaways?: string[]
  sections?: ArticleSection[]
  verdictSummary?: string
  riskNote?: string
}

export interface EditorialArticle {
  id: string
  slug: string
  date: string
  time?: string
  publishedAt: string
  sport: string
  league: string
  home: string
  away: string
  homeMedia?: MediaInfo | null
  awayMedia?: MediaInfo | null
  headline: string
  deck: string
  tacticalAngle?: string
  quickVerdict?: string
  riskNote?: string
  keyTakeaways: string[]
  sections: ArticleSection[]
  verdictSummary?: string
  pl?: EditorialArticleLocale | null
  keyMetrics?: { label: string; value: string }[]
  availability?: {
    home?: { player?: string; status?: string }[]
    away?: { player?: string; status?: string }[]
    homeAbsences?: { player?: string; status?: string }[]
    awayAbsences?: { player?: string; status?: string }[]
    expectedHome?: string[]
    expectedAway?: string[]
  } | null
  droppingOdds?: {
    dropPct?: number | null
    side?: string | null
    openOdds?: number | null
    currentOdds?: number | null
  } | null
  coverUrl?: string | null
  coverSource?: string
  readingTimeMin?: number
  writerModel?: string
  decisionManager?: ArticleDecisionManager | null
  modelPick?: ArticleModelPick | null
}

export interface ArticlesResponse {
  updatedAt: string | null
  isSubscriber: boolean
  count: number
  articles: EditorialArticle[]
}

export function articleCoverSrc(coverUrl?: string | null): string | null {
  if (!coverUrl) return null
  if (coverUrl.startsWith('http://') || coverUrl.startsWith('https://')) return coverUrl
  return `${API_BASE_URL}${coverUrl}`
}

export async function getArticles(params?: {
  sport?: string
  q?: string
  limit?: number
}): Promise<ArticlesResponse> {
  const sp = new URLSearchParams()
  if (params?.sport && params.sport !== 'all') sp.set('sport', params.sport)
  if (params?.q) sp.set('q', params.q)
  if (params?.limit) sp.set('limit', String(params.limit))
  const qs = sp.toString()
  return fetchApi<ArticlesResponse>(`/api/articles${qs ? '?' + qs : ''}`)
}

export async function getArticleBySlug(slug: string): Promise<EditorialArticle> {
  return fetchApi<EditorialArticle>(`/api/articles/${encodeURIComponent(slug)}`)
}

// ---------------------------------------------------------------------------
// Global Live Heartbeat + 7-Day Automated Proof Bar
// ---------------------------------------------------------------------------

export interface HeartbeatResponse {
  status: string
  updatedAt: string
  latestDate: string | null
  matchCount: number
  sportCount: number
  sports?: string[]
  droppingOddsCount: number
}

export async function getHeartbeat(): Promise<HeartbeatResponse> {
  return fetchApi<HeartbeatResponse>('/api/heartbeat', { auth: false })
}

export interface ProofLogEntry {
  id: string
  date: string
  sport: string
  league: string
  match: string
  side: string
  detectedAt: string
  detectedOdds: number | null
  currentOrCloseOdds: number | null
  dropPct: number | null
  clvPct: number | null
  status: string
  score?: string | null
  source: string
}

export interface BiggestCatch {
  openOdds: number
  currentOdds: number
  dropPct: number
  sport: string
  league: string
  match: string
  side: string
  detectedAt: string
  kickoffUtc?: string | null
  hoursBeforeKickoff?: number | null
}

export interface ProofBarResponse {
  windowDays: number
  since?: string
  until?: string
  generatedAt?: string
  avgClvBeatPct: number | null
  clvBasis: 'pinnacle_close' | 'market_move' | 'none'
  biggestCatch: BiggestCatch | null
  totalSignalsLogged: number
  topSignalsCount?: number
  droppingSignalsCount?: number
  totalsSignalsCount?: number
  settledCount?: number
  wonCount?: number
  lostCount?: number
  log: ProofLogEntry[]
}

export async function getProofBar(): Promise<ProofBarResponse> {
  return fetchApi<ProofBarResponse>('/api/proof-bar', { auth: false })
}

// ---------------------------------------------------------------------------
// Daily Free Pick Newsletter Lead Capture
// ---------------------------------------------------------------------------
export type NewsletterSource = 'article' | 'compare' | 'top' | 'home' | 'footer' | 'web'

export interface NewsletterSubscribeResponse {
  ok: boolean
  message: string
}

export async function subscribeNewsletter(
  email: string,
  source: NewsletterSource = 'web',
  honeypot: string = '',
): Promise<NewsletterSubscribeResponse> {
  return fetchApi<NewsletterSubscribeResponse>('/api/newsletter/subscribe', {
    method: 'POST',
    auth: false,
    body: JSON.stringify({ email, source, website: honeypot }),
  })
}
