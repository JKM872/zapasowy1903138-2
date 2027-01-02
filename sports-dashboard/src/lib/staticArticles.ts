import fs from 'node:fs'
import path from 'node:path'

export const SITE_ORIGIN = 'https://picklypro.com'
export const API_ORIGIN = process.env.NEXT_PUBLIC_API_URL || 'https://pickly-67e87ed00f70.herokuapp.com'

export interface StaticArticleSection {
  heading: string
  paragraphs: string[]
}

export interface StaticArticleMetric {
  label: string
  value: string
  hint?: string
}

export interface StaticArticleModelPick {
  grade?: string
  market?: string
  line?: number | string
  bookmaker?: string
  locked?: boolean
  vaultLocked?: boolean
  pickLabel?: string
  odds?: number
  edgePct?: number
  evPct?: number
  modelProbPct?: number
}

export interface StaticArticleDecisionManager {
  source?: string
  approveProb?: number
  action?: string
  trapRisk?: string
  editorialScore?: number
  confidence?: number
}

export interface StaticArticleLocale {
  headline?: string
  deck?: string
  tacticalAngle?: string
  quickVerdict?: string
  riskNote?: string
  keyTakeaways?: string[]
  sections?: StaticArticleSection[]
  verdictSummary?: string
}

export interface StaticArticle {
  id: string
  slug: string
  date: string
  time?: string
  publishedAt: string
  sport: string
  league: string
  home: string
  away: string
  headline: string
  deck: string
  tacticalAngle?: string
  quickVerdict?: string
  riskNote?: string
  keyTakeaways: string[]
  sections: StaticArticleSection[]
  verdictSummary?: string
  pl?: StaticArticleLocale | null
  keyMetrics: StaticArticleMetric[]
  coverPath?: string | null
  coverSource?: string | null
  readingTimeMin?: number
  writerModel?: string
  decisionManager?: StaticArticleDecisionManager
  modelPick?: StaticArticleModelPick
}

export interface SeoSportFaq {
  question: string
  answer: string
}

export interface SeoSportInfo {
  slug: string
  name: string
  shortLabel: string
  headline: string
  metaTitle: string
  metaDescription: string
  intro: string
  markets: string[]
  faqs: SeoSportFaq[]
}

export const SEO_SPORTS: SeoSportInfo[] = [
  {
    slug: 'football',
    name: 'Football',
    shortLabel: 'Football',
    headline: 'Football Picks, Over/Under Stats & Dropping Odds',
    metaTitle: 'Football Picks, Over/Under Stats & Dropping Odds',
    metaDescription:
      'Daily football match previews, Over/Under 2.5 goal hit-rate tables, BTTS splits, sharp dropping odds, and timestamped public ROI on PicklyPro.',
    intro:
      'PicklyPro tracks European and global football leagues across 1X2, Over/Under goal totals, Both Teams to Score, and Asian Handicap lines. Every selection is timestamped before kick-off and graded publicly against closing odds.',
    markets: ['Match Result (1X2)', 'Over/Under 2.5 Goals', 'Both Teams to Score (BTTS)', 'Asian Handicap'],
    faqs: [
      {
        question: 'Which football leagues and markets does PicklyPro cover?',
        answer:
          'PicklyPro covers major European domestic leagues, international competitions, and top global divisions across 1X2, Over/Under totals, BTTS, and Asian Handicap markets.',
      },
      {
        question: 'How are football Over/Under hit rates calculated?',
        answer:
          'Hit rates combine verified recent club fixtures and head-to-head series at matching goal lines, displayed alongside calibrated model projections and bookmaker prices.',
      },
      {
        question: 'Are football picks tracked after final whistle?',
        answer:
          'Yes. Every published signal is logged prior to kick-off and settled publicly on the Stats and Dropping Odds pages with closing line value and flat-stake ROI.',
      },
    ],
  },
  {
    slug: 'basketball',
    name: 'Basketball',
    shortLabel: 'Basketball',
    headline: 'Basketball Picks, Point Totals & Line Movement',
    metaTitle: 'Basketball Picks, Point Totals & Line Movement',
    metaDescription:
      'NBA and global basketball analytics featuring point spread projections, team total hit rates, sharp odds drops, and verified public settlement on PicklyPro.',
    intro:
      'PicklyPro analyzes NBA, EuroLeague, and domestic basketball slates using pace-adjusted scoring projections, team total coverage trends, and Pinnacle benchmark pricing. All signals are logged pre-tipoff.',
    markets: ['Moneyline', 'Point Spreads', 'Game Totals (Over/Under)', 'Team Totals'],
    faqs: [
      {
        question: 'Does PicklyPro track NBA and European basketball lines?',
        answer:
          'Yes. Daily cards include NBA, EuroLeague, and major national basketball leagues with automated pace and scoring projection comparisons.',
      },
      {
        question: 'How does PicklyPro evaluate basketball Over/Under totals?',
        answer:
          'Each matchup pairs recent 10-game and H2H scoring splits with model expected point totals to measure line discrepancies before tip-off.',
      },
      {
        question: 'Where can I check settled basketball results?',
        answer:
          'All settled basketball signals appear in the public Stats archive and Dropping Odds ledger with verified timestamps and odds.',
      },
    ],
  },
  {
    slug: 'tennis',
    name: 'Tennis',
    shortLabel: 'Tennis',
    headline: 'Tennis Picks, Matchups & Sharp Odds Drops',
    metaTitle: 'Tennis Picks, Matchups & Sharp Odds Drops',
    metaDescription:
      'ATP and WTA tennis previews, surface-aware form checks, total games hit rates, sharp line movements, and verified public results on PicklyPro.',
    intro:
      'PicklyPro monitors ATP, WTA, and Challenger schedules across match winner, total games, and set spread markets. Steam moves and opening-to-closing line shifts are recorded transparently.',
    markets: ['Match Winner', 'Total Games Over/Under', 'Game Handicap', 'Set Spreads'],
    faqs: [
      {
        question: 'Which tennis tours are covered on PicklyPro?',
        answer:
          'PicklyPro tracks ATP, WTA, Grand Slam, and selected Challenger fixtures with opening and live market odds comparison.',
      },
      {
        question: 'Does PicklyPro track sharp odds drops in tennis?',
        answer:
          'Yes. Significant pre-match price contractions on key markets appear on the Dropping Odds feed alongside bookmaker spread history.',
      },
      {
        question: 'How are tennis Grade A selections handled?',
        answer:
          'High-conviction Grade A selections stay locked behind PicklyPro Pass prior to the first serve and reveal in public proof logs once settled.',
      },
    ],
  },
  {
    slug: 'hockey',
    name: 'Ice Hockey',
    shortLabel: 'Hockey',
    headline: 'Ice Hockey Picks, NHL Goal Totals & Line Trends',
    metaTitle: 'Ice Hockey Picks, NHL Goal Totals & Line Trends',
    metaDescription:
      'NHL and European ice hockey analytics featuring 5.5 and 6.0 total trends, moneyline prices, sharp steam alerts, and public ROI on PicklyPro.',
    intro:
      'PicklyPro covers NHL and leading European hockey competitions across Moneyline, Regulation Time, Puck Line, and Over/Under goal totals. Every call is recorded before puck drop.',
    markets: ['Moneyline (OT Included)', 'Regulation 3-Way (1X2)', 'Goal Totals (5.5 / 6.0)', 'Puck Line (-1.5 / +1.5)'],
    faqs: [
      {
        question: 'What hockey markets does PicklyPro analyze daily?',
        answer:
          'Daily coverage spans Moneyline, 60-minute regulation 1X2, goal totals such as Over/Under 5.5 and 6.0, and puck line handicaps.',
      },
      {
        question: 'Does PicklyPro calculate hockey Over/Under line hit rates?',
        answer:
          'Yes. Recent club scoring trends and head-to-head results are evaluated directly against the active bookmaker goal line.',
      },
      {
        question: 'Are NHL and European leagues both included?',
        answer:
          'Yes. Both NHL schedules and top European leagues appear in the live dashboard, Totals hub, and automated match previews.',
      },
    ],
  },
  {
    slug: 'baseball',
    name: 'Baseball',
    shortLabel: 'Baseball',
    headline: 'Baseball Picks, Run Totals & Market Pricing',
    metaTitle: 'Baseball Picks, Run Totals & Market Pricing',
    metaDescription:
      'MLB and international baseball match coverage with run-line trends, Over/Under run totals, sharp odds tracking, and verified results on PicklyPro.',
    intro:
      'PicklyPro follows MLB and major international baseball slates with moneyline, run line, and total runs pricing. Line efficiency is benchmarked against sharp opening and closing numbers.',
    markets: ['Moneyline', 'Run Line (-1.5 / +1.5)', 'Total Runs Over/Under', 'First 5 Innings'],
    faqs: [
      {
        question: 'Which baseball markets are supported on PicklyPro?',
        answer:
          'PicklyPro tracks Moneyline, Run Line spreads, and full-game Total Runs Over/Under prices across active schedules.',
      },
      {
        question: 'How does PicklyPro measure value in baseball odds?',
        answer:
          'Value is evaluated by comparing calibrated win and total-run projections against sharp market benchmarks before first pitch.',
      },
      {
        question: 'Are baseball picks graded with public closing odds?',
        answer:
          'Yes. Completed games settle automatically into the public performance ledger with recorded entry odds and closing line value.',
      },
    ],
  },
  {
    slug: 'volleyball',
    name: 'Volleyball',
    shortLabel: 'Volleyball',
    headline: 'Volleyball Picks, Set Spreads & Total Points',
    metaTitle: 'Volleyball Picks, Set Spreads & Total Points',
    metaDescription:
      'Club and international volleyball odds comparison, total points trends, set handicaps, and verified pre-match results on PicklyPro.',
    intro:
      'PicklyPro tracks leading European and international volleyball competitions across match winner, set spreads, and total match points. Every preview and signal carries a pre-match timestamp.',
    markets: ['Match Winner', 'Set Handicap', 'Total Points Over/Under', 'First Set Winner'],
    faqs: [
      {
        question: 'Does Pickly cover domestic and international volleyball?',
        answer:
          'Yes. Major European leagues, Champions League fixtures, and national team tournaments are tracked whenever odds coverage is active.',
      },
      {
        question: 'Which volleyball markets show on the Lines & Totals page?',
        answer:
          'Match total points and team scoring consistency metrics appear alongside bookmaker prices on the Totals and match detail views.',
      },
      {
        question: 'Are volleyball results verified publicly?',
        answer:
          'Yes. Every graded selection feeds directly into PicklyPro public accuracy and flat-stake ROI reporting.',
      },
    ],
  },
  {
    slug: 'handball',
    name: 'Handball',
    shortLabel: 'Handball',
    headline: 'Handball Picks, Goal Lines & Odds Movement',
    metaTitle: 'Handball Picks, Goal Lines & Odds Movement',
    metaDescription:
      'European handball analytics covering 1X2 odds, Over/Under team and match goal totals, sharp market drops, and verified public settlement on PicklyPro.',
    intro:
      'PicklyPro analyzes top European handball divisions and continental tournaments across 1X2, Asian Handicap, and high-scoring goal total lines with transparent historical grading.',
    markets: ['Match Result (1X2)', 'Goal Totals Over/Under', 'Handicap Spreads', 'Draw No Bet'],
    faqs: [
      {
        question: 'What makes handball analytics useful on PicklyPro?',
        answer:
          'Handball markets often show crisp Over/Under goal-line gaps across domestic leagues that benefit from recent scoring sample comparisons.',
      },
      {
        question: 'Which competitions are tracked for handball?',
        answer:
          'Top German, French, Spanish, Scandinavian, and EHF Champions League fixtures are tracked throughout the season.',
      },
      {
        question: 'Can free users browse handball odds and statistics?',
        answer:
          'Yes. Free accounts can view market odds, match schedules, public stats, and Grade B/C picks while Grade A unlocks with PicklyPro Pass.',
      },
    ],
  },
  {
    slug: 'rugby',
    name: 'Rugby',
    shortLabel: 'Rugby',
    headline: 'Rugby Picks, Handicap Lines & Point Totals',
    metaTitle: 'Rugby Picks, Handicap Lines & Point Totals',
    metaDescription:
      'Rugby Union and Rugby League match odds, handicap trends, total points markets, sharp price drops, and verified results on PicklyPro.',
    intro:
      'PicklyPro monitors international and club Rugby Union and Rugby League fixtures across match result, point handicaps, and Over/Under scoring totals with pre-kickoff logging.',
    markets: ['Match Result (1X2)', 'Point Handicap', 'Total Points Over/Under', 'Winning Margin'],
    faqs: [
      {
        question: 'Does Pickly cover both Rugby Union and Rugby League?',
        answer:
          'Yes. Active club competitions and international test matches appear in the rugby schedule feed with odds and line tracking.',
      },
      {
        question: 'How does PicklyPro track line value in rugby?',
        answer:
          'Market movements and historical scoring ranges are compared against sharp opening numbers to flag notable pricing shifts.',
      },
      {
        question: 'Where are settled rugby results stored?',
        answer:
          'Every settled signal joins the public PicklyPro Stats database with flat-stake ROI and closing line value tracking.',
      },
    ],
  },
  {
    slug: 'mma',
    name: 'MMA',
    shortLabel: 'MMA',
    headline: 'MMA Picks, Bout Odds & Sharp Market Drops',
    metaTitle: 'MMA Picks, Bout Odds & Sharp Market Drops',
    metaDescription:
      'UFC and major MMA fight card analytics, moneyline odds movements, round totals, sharp steam tracking, and public settlement on PicklyPro.',
    intro:
      'PicklyPro follows UFC and global MMA cards with fight-winner moneyline odds, total rounds pricing, and pre-fight steam detection logged cleanly prior to walkouts.',
    markets: ['Fight Winner (Moneyline)', 'Total Rounds Over/Under', 'Fight Goes the Distance', 'Method of Victory'],
    faqs: [
      {
        question: 'Which MMA promotions are tracked on PicklyPro?',
        answer:
          'PicklyPro focuses on UFC and major international MMA cards where sharp moneyline and total rounds markets are actively priced.',
      },
      {
        question: 'How does Dropping Odds help with MMA betting markets?',
        answer:
          'MMA moneylines often move sharply during fight week. PicklyPro records percentage drops and opening-to-current pricing shifts in real time.',
      },
      {
        question: 'Are MMA picks included in PicklyPro public stats?',
        answer:
          'Yes. All pre-fight logged MMA signals are graded publicly once official bout results are finalized.',
      },
    ],
  },
]

const SEO_SPORT_MAP = new Map<string, SeoSportInfo>(
  SEO_SPORTS.map((s) => [s.slug, s]),
)

export function getSeoSport(slug: string): SeoSportInfo | undefined {
  return SEO_SPORT_MAP.get(slug.toLowerCase())
}

function resolveArticlesJsonPath(): string | null {
  const candidates = [
    path.resolve(process.cwd(), '..', 'outputs', 'articles.json'),
    path.resolve(process.cwd(), 'outputs', 'articles.json'),
  ]
  for (const candidate of candidates) {
    if (fs.existsSync(candidate)) {
      return candidate
    }
  }
  return null
}

function sanitizeStaticArticle(raw: StaticArticle): StaticArticle {
  const cleanedMetrics = Array.isArray(raw.keyMetrics)
    ? raw.keyMetrics.filter((m) => (m?.label || '').toLowerCase() !== 'lineup alerts')
    : []
  const cleaned: StaticArticle = {
    ...raw,
    keyMetrics: cleanedMetrics,
  }
  const grade = (raw.modelPick?.grade || '').toUpperCase()
  if (grade !== 'A') {
    return cleaned
  }
  return {
    ...cleaned,
    modelPick: {
      grade: 'A',
      market: raw.modelPick?.market,
      line: raw.modelPick?.line,
      bookmaker: raw.modelPick?.bookmaker,
      locked: true,
      vaultLocked: true,
    },
  }
}

export function staticCoverUrl(slug: string, coverPath?: string | null): string | null {
  if (!coverPath) return null
  return `${API_ORIGIN}/api/articles/${encodeURIComponent(slug)}/cover`
}

let cachedArticles: StaticArticle[] | null = null

export function getStaticArticles(): StaticArticle[] {
  if (cachedArticles) return cachedArticles
  const filePath = resolveArticlesJsonPath()
  if (!filePath) {
    cachedArticles = []
    return cachedArticles
  }
  try {
    const rawText = fs.readFileSync(filePath, 'utf-8')
    const parsed = JSON.parse(rawText) as { articles?: StaticArticle[] }
    const list = Array.isArray(parsed.articles) ? parsed.articles : []
    cachedArticles = list
      .filter((a) => a && typeof a.slug === 'string' && a.slug.trim().length > 0)
      .map(sanitizeStaticArticle)
      .sort((a, b) => (b.publishedAt || b.date || '').localeCompare(a.publishedAt || a.date || ''))
    return cachedArticles
  } catch {
    cachedArticles = []
    return cachedArticles
  }
}

export function getStaticArticleBySlug(slug: string): StaticArticle | undefined {
  return getStaticArticles().find((a) => a.slug === slug)
}

export function getStaticArticlesBySport(sport: string): StaticArticle[] {
  const key = sport.toLowerCase()
  return getStaticArticles().filter((a) => (a.sport || '').toLowerCase() === key)
}

export function getRelatedStaticArticles(article: StaticArticle, limit = 4): StaticArticle[] {
  const all = getStaticArticles().filter((a) => a.slug !== article.slug)
  const sameSport = all.filter((a) => (a.sport || '').toLowerCase() === (article.sport || '').toLowerCase())
  const others = all.filter((a) => (a.sport || '').toLowerCase() !== (article.sport || '').toLowerCase())
  return [...sameSport, ...others].slice(0, limit)
}
