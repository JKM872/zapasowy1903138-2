// ============================================================================
// SPORTS DASHBOARD - TypeScript Types
// ============================================================================

/**
 * Sports the registry knows how to label and draw.
 *
 * The backend derives `sport` straight from the stored row, so a key that is not
 * listed here can still arrive. Never index the registry directly with a raw
 * value — use `getSportConfig`, which falls back gracefully. Leaving `baseball`
 * out is what made the sport tabs add up to 658 while "all" reported 670.
 */
export type Sport =
  | 'football'
  | 'basketball'
  | 'tennis'
  | 'hockey'
  | 'volleyball'
  | 'handball'
  | 'baseball'
  | 'table_tennis'

export type Prediction = '1' | 'X' | '2' | '1X' | 'X2' | '12' | null

export interface ForebetData {
  prediction: Prediction
  probability: number | null
  exactScore: string | null
  overUnder: string | null
  btts: string | null
  homeProb: number | null
  drawProb: number | null
  awayProb: number | null
}

export interface SofascoreData {
  home: number | null
  draw: number | null
  away: number | null
  votes: number
}

export interface OddsData {
  home: number | null
  draw: number | null
  away: number | null
  bookmaker: string | null
}

export interface H2HData {
  home: number
  draw: number
  away: number
  total: number
  winRate: number
  meetings?: { date: string; home: string; away: string; score: string; winner: string }[]
  last?: { date: string; score: string; winner: string; home: string; away: string } | null
  edge?: { team: string; wins: number; draws: number; losses: number; record: string; even: boolean } | null
  line?: string
}

export type GeminiRecommendation = 'HIGH' | 'MEDIUM' | 'LOW' | 'SKIP'

export interface GeminiAnalysis {
  prediction: string | null
  confidence: number | null
  reasoning: string | null
  reasoningLocked?: boolean
  recommendation?: GeminiRecommendation | null
  keyFactors?: string[]
  riskFactors?: string[]
}

export interface LiveScore {
  id: string
  eventId?: string
  homeTeam: string
  awayTeam: string
  homeScore: number
  awayScore: number
  status: 'scheduled' | 'live' | 'halftime' | 'finished'
  time: string
  minute?: string
  league: string
  country?: string
  sport: string
  periodScores?: [number, number][]
  homeLogo?: string | null
  awayLogo?: string | null
  homeMedia?: MediaInfo | null
  awayMedia?: MediaInfo | null
  predictionGrade?: 'A' | 'B' | 'C' | 'D' | string | null
  predictionLocked?: boolean
  hasPrediction?: boolean
  pick?: string | null
  pickLabel?: string | null
  pickOdds?: number | null
  pickStatus?: 'winning' | 'drawing' | 'losing' | 'won' | 'lost' | null
  odds?: OddsData | null
  confidence?: number | null
  preProbs?: { home: number | null; draw: number | null; away: number | null } | null
  ev?: number | null
  edge?: number | null
  exactScore?: string | null
  overUnder?: string | null
  btts?: string | null
  recommendation?: GeminiRecommendation | null
  homeForm?: string[]
  awayForm?: string[]
  dataSources?: string[]
  sourceIds?: Record<string, string>
}

export interface LiveStatRow {
  name: string
  home: string
  away: string
  homeNum: number | null
  awayNum: number | null
}

export interface LiveMatchEvent {
  minute: string
  side: 'home' | 'away'
  type: 'goal' | 'penalty' | 'own_goal' | 'red_card' | 'yellow_card' | 'substitution'
  player: string
  score: string
  playerOut?: string
  playerIn?: string
}

export interface LivePeriodScore {
  period: string
  home: number
  away: number
}

export interface LivePlayByPlayRow {
  period: string
  homeScore: number
  awayScore: number
  scoredBy: 'home' | 'away'
}

export interface LiveLineupPlayer {
  name: string
  number?: string
  position?: string
}

export interface LiveLineups {
  homeFormation: string
  awayFormation: string
  homeStarters: LiveLineupPlayer[]
  awayStarters: LiveLineupPlayer[]
  homeBench: LiveLineupPlayer[]
  awayBench: LiveLineupPlayer[]
  source?: string
  confirmed?: boolean
}

export interface LiveCommentaryRow {
  minute: string
  text: string
  icon?: string
}

export interface LiveProbPoint {
  ts: string
  minute: string
  homeScore: number | null
  awayScore: number | null
  home: number
  draw: number
  away: number
}

export interface LiveProbTriple {
  home: number
  draw: number
  away: number
}

export interface LiveComebackAlert {
  side: 'home' | 'away'
  rating: 'HIGH' | 'MEDIUM'
  reason: string
  preProb: number
  liveProb: number
  fairOdds: number
}

export interface DataHubAdapterStatus {
  name: string
  status: 'ok' | 'degraded' | 'idle' | string
  lastSuccessAt: string | null
  lastError: string | null
  lastCount: number
  latencyMs: number | null
}

export interface DataHubStatus {
  failoverReady: boolean
  activeSources: string[]
  adapters: DataHubAdapterStatus[]
  archive: {
    days: number
    matches: number
    withStats: number
    withLineups: number
    canonicalEntities: number
    latestDate: string | null
  }
  updatedAt: string
}

export interface LiveMatchAnalysis {
  preProbs: LiveProbTriple
  liveProbs: LiveProbTriple
  delta: LiveProbTriple
  pressureIndex: number
  signals: string[]
  comebackAlert?: LiveComebackAlert | null
}

export interface LiveMatchDetail {
  eventId: string
  sport: string
  status: 'scheduled' | 'live' | 'halftime' | 'finished'
  minute: string
  homeScore: number | null
  awayScore: number | null
  stats: LiveStatRow[]
  events: LiveMatchEvent[]
  substitutions?: LiveMatchEvent[]
  timeline?: LiveMatchEvent[]
  periodScores?: LivePeriodScore[]
  playByPlay?: LivePlayByPlayRow[]
  lineups?: LiveLineups
  commentary?: LiveCommentaryRow[]
  probHistory?: LiveProbPoint[]
  redCardsHome: number
  redCardsAway: number
  yellowCardsHome: number
  yellowCardsAway: number
  analysis: LiveMatchAnalysis
  source: string
  dataSources?: string[]
  sourceIds?: Record<string, string>
  updatedAt: string
}

export interface LiveHotMatch {
  eventId: string
  sport: string
  homeTeam: string
  awayTeam: string
  homeScore: number
  awayScore: number
  status: 'live' | 'halftime'
  minute: string
  league: string
  country: string
  hotScore: number
  redCardsHome: number
  redCardsAway: number
  analysis: LiveMatchAnalysis
  homeLogo?: string | null
  awayLogo?: string | null
  homeMedia?: MediaInfo | null
  awayMedia?: MediaInfo | null
  predictionGrade?: 'A' | 'B' | 'C' | 'D' | string | null
  predictionLocked?: boolean
  hasPrediction?: boolean
  pick?: string | null
  pickLabel?: string | null
  pickOdds?: number | null
  pickStatus?: 'winning' | 'drawing' | 'losing' | 'won' | 'lost' | null
  odds?: OddsData | null
  confidence?: number | null
  preProbs?: { home: number | null; draw: number | null; away: number | null } | null
  ev?: number | null
  edge?: number | null
  exactScore?: string | null
  overUnder?: string | null
  btts?: string | null
  recommendation?: GeminiRecommendation | null
  homeForm?: string[]
  awayForm?: string[]
  comebackAlert?: LiveComebackAlert | null
  dataSources?: string[]
  sourceIds?: Record<string, string>
}

export interface LiveHotResponse {
  sport: string
  count: number
  liveTotal: number
  matches: LiveHotMatch[]
  updatedAt: string
}

/** Scoring engine output (football + tennis) */
export interface ScoringData {
  pick: string
  prob: number
  ev: number
  edge: number
  kelly: number
  confidence: number
  dataQuality: number
}

/** Tennis-specific metadata */
export interface TennisData {
  surface: string
  rankingA: number | null
  rankingB: number | null
  probA: number
  probB: number
}

/** AI Prediction consensus block */
export interface AIConsensus {
  sources: number
  total: number
  strength: 'STRONG' | 'MODERATE' | 'WEAK' | 'DIVIDED' | 'UNKNOWN'
  predictions: Record<string, string>
}

/** AI Prediction risk block */
export interface AIRisk {
  score: number
  level: 'LOW' | 'MEDIUM' | 'HIGH'
  flags: string[]
}

/** Factor breakdown item */
export interface AIFactor {
  name: string
  value: number
  weight: number
  impact: 'positive' | 'neutral' | 'negative'
  quality: number
  description: string
  details?: Record<string, unknown>
}

/** Ultra PRO AI Prediction — full match analysis */
export interface AIPrediction {
  pick: string
  pickLabel: string
  compositeConfidence: number
  confidenceTier: 'VERY HIGH' | 'HIGH' | 'MEDIUM' | 'LOW' | 'VERY LOW'
  probHome: number
  probDraw: number
  probAway: number
  consensus: AIConsensus
  ev: number
  edge: number
  valueRating: 'EXCELLENT' | 'GOOD' | 'FAIR' | 'NONE'
  risk: AIRisk
  factors: AIFactor[]
  dataQuality: number
  dataQualityLabel: 'EXCELLENT' | 'GOOD' | 'FAIR' | 'POOR'
  availableSources: string[]
  missingSources: string[]
  keyArgumentsFor: string[]
  keyArgumentsAgainst: string[]
  verdict: string
  shortVerdict: string
  doNotBetReasons: string[]
}

/** Team logo / player photo resolved by the backend (outputs/media_cache.json). */
export interface MediaInfo {
  url: string
  source: 'thesportsdb' | 'wikimedia' | 'espn' | string | null
  license?: string | null
  author?: string | null
  attributionUrl?: string | null
}

export interface PicklySosSide {
  n?: number | null
  perf_elo?: number | null
  avg_opp_elo?: number | null
  games_won_pct?: number | null
  game_margin_per_set?: number | null
  tiebreak_win_rate?: number | null
  dominant_set_rate?: number | null
  court_minutes_4d?: number | null
  five_set_recent?: boolean | null
  [key: string]: unknown
}

export interface PicklyEngineData {
  version?: string | null
  model?: string | null
  competition_type?: string | null
  signals_used?: string[] | null
  sos?: {
    home?: PicklySosSide | null
    away?: PicklySosSide | null
  } | null
  sport_factors?: Record<string, Record<string, unknown>> | null
  fatigue?: {
    home_days_rest?: number | null
    away_days_rest?: number | null
    home_matches_7d?: number | null
    away_matches_7d?: number | null
  } | null
  standings?: {
    home?: PicklyStandingSummary | null
    away?: PicklyStandingSummary | null
  } | null
  [key: string]: unknown
}

export interface Match {
  id: string | number
  homeTeam: string
  awayTeam: string
  homeLogo?: string
  awayLogo?: string
  /** Player/team photo URLs (optional; individual sports render them as avatars). */
  homePhoto?: string
  awayPhoto?: string
  /** Backend media records (logo or photo + license/attribution); null when none. */
  homeMedia?: MediaInfo | null
  awayMedia?: MediaInfo | null
  time: string
  date: string
  sport: Sport
  league: string | null
  country: string | null
  matchUrl: string | null
  eventId?: string | null
  competitionType?: string | null
  competitionCategory?: 'league' | 'cup' | 'friendly' | 'unknown' | string | null
  standingsTableId?: string | null
  homeLeagueTableId?: string | null
  awayLeagueTableId?: string | null
  picklyEngine?: PicklyEngineData | null
  qualifies: boolean
  forebet: ForebetData | null
  sofascore: SofascoreData | null
  /** SofaScore event id (from the matched Fan Vote URL); powers official widget embeds */
  sofascoreEventId?: number | null
  odds: OddsData | null
  h2h: H2HData | null
  homeForm: string[]
  awayForm: string[]
  formAdvantage: boolean
  focusTeam: string
  gemini?: GeminiAnalysis | null
  scoring?: ScoringData | null
  tennis?: TennisData | null
  aiPrediction?: AIPrediction | null
  confidence?: number
  value_bet?: boolean
  /** Overall grade A-F. Basis for the Grade A/B freemium paywall. */
  predictionGrade?: string | null
  /** Availability agent: injuries, suspensions, stars left on the bench. */
  availability?: {
    verdict: 'ok' | 'downgrade' | 'drop'
    confirmedLineup: boolean
    note: string
    source?: string | null
    gradeBefore?: string | null
  }
  /** Availability signal for the picked side (information only, never changes the grade). */
  availabilityInfo?: {
    badge: string
    status: 'star_out' | 'star_doubtful' | 'reserves' | 'lineups_ok' | 'no_key_absence' | 'unknown'
    keyPlayers: string[]
  } | null
  oddsMove?: OddsMove | null
  fairOdds?: number | null
  bookmakerVigPct?: number | null
  teamNews?: TeamNews | null
  squadAnalysis?: SquadAnalysis | null
  /** Set by the backend paywall when premium (Grade A) data is masked for non-subscribers. */
  locked?: boolean
}

export interface GradeAResponse {
  date: string
  sport: string
  isSubscriber: boolean
  availableDates: string[]
  sportCounts: Record<string, number>
  summary: {
    total: number
    withOddsMove: number
    dropsForPick: number
    risesAgainstPick: number
    withCause: number
    withSquadData: number
  }
  matches: Match[]
}

export interface MatchFilters {
  geminiRecommendation?: GeminiRecommendation | 'all'
  gradeFilter?: 'all' | 'A'
  sport: Sport | 'all'
  /** Exact league name, set by the sidebar tree. Null means every league. */
  league: string | null
  date: Date | null
  minConfidence: number
  hasOdds: boolean
  hasPredictions: boolean
  hasSofascore: boolean
  search: string
  sortBy: 'time' | 'confidence' | 'sport'
  sortOrder: 'asc' | 'desc'
}

export interface MarketRecordSummary {
  n: number
  won: number
  void?: number
  hitPct: number | null
  roiPct: number | null
  profitUnits: number | null
  avgOdds?: number | null
}

export interface MatchWinnerGradeSummary {
  settled: number
  won: number
  hitRate: number | null
  roi: number | null
  profitUnits: number | null
}

export interface MatchWinnerMonthlyRow {
  month: string
  picks: number
  settled: number
  won: number
  lost: number
  pending: number
  hitRate: number | null
  roi: number | null
  profitUnits: number | null
  roiAsStored?: number | null
  profitUnitsAsStored?: number | null
}

export interface StatsData {
  total_matches: number
  matches_with_predictions: number
  matches_with_sofascore: number
  matches_with_odds: number
  accuracy_7d: number | null
  accuracy_30d: number | null
  roi_7d: number | null
  roi_30d: number | null
  match_winner?: {
    grade_a: MatchWinnerGradeSummary
    all_top: MatchWinnerGradeSummary
    monthly_grade_a?: MatchWinnerMonthlyRow[]
    monthly_all?: MatchWinnerMonthlyRow[]
    accuracy_7d: number | null
    roi_7d: number | null
    accuracy_30d: number | null
    roi_30d: number | null
  } | null
  totals_and_btts?: {
    over_under: MarketRecordSummary | null
    btts: MarketRecordSummary | null
    sets_ou: MarketRecordSummary | null
    grade_a: MarketRecordSummary | null
    all: MarketRecordSummary | null
  } | null
  sport_breakdown: SportStat[]
}

export interface SportStat {
  sport: Sport
  total: number
  with_predictions: number
  accuracy: number | null
}

export interface UserBet {
  id: string
  matchLabel: string
  match_id?: string
  match?: Match
  pick: string
  prediction?: string
  stake?: number
  odds?: number
  result: 'pending' | 'won' | 'lost' | 'void'
  profit?: number | null
  createdAt: string
  created_at?: string
}

export interface ApiResponse<T> {
  data: T
  date?: string
  source?: string
  sportCounts?: Record<string, number>
  meta?: {
    total: number
    page: number
    per_page: number
    pages?: number
  }
  stats?: {
    total: number
    qualifying: number
    formAdvantage: number
  }
  error?: string
}

// Weather data from Open-Meteo (via /api/weather)
export interface WeatherData {
  city: string
  date: string
  tempMax: number | null
  tempMin: number | null
  feelsLike: number | null
  precipitation: number | null
  windSpeed: number | null
  weatherCode: number | null
  description: string
  unit: string
}

/** Odds movement on one side (backend odds_movement.py). */
export interface OddsMoveSide {
  opening: number
  current: number
  changePct: number
  direction: 'up' | 'down' | 'flat'
  since?: string | null
  source?: string | null
}

export interface OddsMoveCause {
  category:
    | 'lineup_injury'
    | 'confirmed_xi'
    | 'fatigue_schedule'
    | 'cup_rotation'
    | 'motivation_context'
    | 'weather_pitch'
    | 'coach_offfield'
    | 'sharp_money'
    | 'market_unknown'
    | string
  label: string
  confidence: 'high' | 'medium' | 'low' | string
  summary: string
  signals?: string[]
  checkedAt?: string | null
}

export interface OddsTrajectoryPoint {
  ts: string
  price: number
}

/** Dropping on our pick = market agrees ("with"); rising = against. */
export interface OddsMove {
  pick: OddsMoveSide | null
  opponent: OddsMoveSide | null
  stance: 'with' | 'against' | 'flat' | null
  line: string
  noPick?: boolean
  morningOdds?: number | null
  afternoonOdds?: number | null
  morningToAfternoonPct?: number | null
  velocity?: string | null
  trajectory?: OddsTrajectoryPoint[]
  cause?: OddsMoveCause | null
}

export interface TeamNewsPlayer {
  name: string
  importance: 'star' | 'key' | 'other'
  status: 'out' | 'doubtful' | 'bench'
  reason?: string
}

export interface SquadPlayerIssue {
  name: string
  importance: 'star' | 'key' | 'other' | string
  status: 'out' | 'doubtful' | string
  reason: string
  isGoalie?: boolean
}

export interface SquadSideReport {
  team: string
  status: 'confirmed_xi' | 'expected_xi' | 'injury_report' | 'no_absences' | 'no_data' | string
  statusLabelPl: string
  statusLabelEn: string
  starters: string[]
  goalie: { name: string; status: string; reason: string } | null
  starsOut: SquadPlayerIssue[]
  keyOut: SquadPlayerIssue[]
  doubtful: SquadPlayerIssue[]
  otherOut: SquadPlayerIssue[]
  fatigue: { matches7d: number; daysSinceLast: number | null; high: boolean } | null
  severityScore: number
}

export interface SquadAnalysis {
  hasData: boolean
  home: SquadSideReport
  away: SquadSideReport
  edgeSide: 'home' | 'away' | 'even' | 'unknown' | string
  pickImpact: 'supports_pick' | 'weakens_pick' | 'neutral' | 'unknown' | string
  summaryPl: string
  summaryEn: string
}

export interface TeamNews {
  home: TeamNewsPlayer[]
  away: TeamNewsPlayer[]
  side?: 'home' | 'away' | null
  confirmedLineup: boolean
  lineup?: { home?: { name: string; star?: boolean }[] | null; away?: { name: string; star?: boolean }[] | null } | null
  source?: string | null
  checkedAt?: string | null
  badgePick: string
  badgeOpponent: string
  verdict?: string | null
  summary?: string | null
}

// ---------------------------------------------------------------------------
// Separate League & Cup Standings Tables (Livesport snapshots + live fallback)
// ---------------------------------------------------------------------------

export interface PicklyStandingSummary {
  rank?: number | null
  played?: number
  wins?: number
  draws?: number
  losses?: number
  points?: number | null
  ppg?: number | null
  total_teams?: number | null
}

export interface CompetitionStandingRow {
  position: number | null
  team: string
  teamId?: string | null
  played: number
  won: number
  wonReg?: number | null
  wonOt?: number
  draw: number
  lost: number
  lostReg?: number | null
  lostOt?: number
  goalsFor: number | null
  goalsAgainst: number | null
  goalDifference: number | null
  points: number | null
  ppg: number | null
  teamLogo?: string | null
  teamMedia?: MediaInfo | null
}

export interface StandingsCatalogItem {
  tableId: string
  sport: string
  category: 'league' | 'cup'
  competitionType: string
  league: string
  country: string
  stageId?: string | null
  sampleEventId?: string | null
  rowCount: number
  hasSnapshot: boolean
  updatedAt?: string
  leagueLogo?: string | null
  leagueMedia?: MediaInfo | null
}

export interface StandingsCatalogResponse {
  date: string
  leagues: StandingsCatalogItem[]
  cups: StandingsCatalogItem[]
  counts: {
    leagues: number
    cups: number
  }
  sports: string[]
}

export interface MatchStandingsComparison {
  rankDiff: number | null
  pointsDiff: number | null
  ppgDiff: number | null
  gdDiff: number | null
}

export interface CompetitionTableData {
  tableId: string
  sport: string
  category: 'league' | 'cup'
  competitionType: string
  league: string
  country: string
  stageId?: string | null
  source: 'snapshot' | 'livesport_live' | 'unavailable'
  rowCount: number
  hasDraws: boolean
  rows: CompetitionStandingRow[]
  homeRow: CompetitionStandingRow | null
  awayRow: CompetitionStandingRow | null
  comparison: MatchStandingsComparison | null
  updatedAt?: string
  leagueLogo?: string | null
  leagueMedia?: MediaInfo | null
}

export interface MatchStandingsResponse {
  date?: string
  sport: string
  isIndividual: boolean
  activeCategory: 'league' | 'cup' | null
  competitionType: string | null
  leagueTable: CompetitionTableData | null
  cupTable: CompetitionTableData | null
  homeLeagueTable?: CompetitionTableData | null
  awayLeagueTable?: CompetitionTableData | null
}
