import {
  getStaticArticles,
  getStaticArticlesBySport,
  type SeoSportFaq,
  type StaticArticle,
} from './staticArticles'

export interface SeoLeagueInfo {
  slug: string
  name: string
  shortName: string
  sportSlug: string
  sportName: string
  metaTitle: string
  metaDescription: string
  headline: string
  intro: string
  markets: string[]
  matchPatterns: string[]
  faqs: SeoSportFaq[]
}

export const SEO_LEAGUES: SeoLeagueInfo[] = [
  {
    slug: 'nba',
    name: 'NBA',
    shortName: 'NBA',
    sportSlug: 'basketball',
    sportName: 'Basketball',
    metaTitle: 'NBA Picks Today, Point Totals & Verified Odds',
    metaDescription:
      'Daily NBA predictions, point totals Over/Under 10-game hit tables, Pinnacle closing line tracking, and public settlement records on PicklyPro.',
    headline: 'NBA Picks Today, Point Totals & Verified Odds',
    intro:
      'Track NBA moneyline edges, game total Over/Under hit rates across recent 10-game splits, sharp line drops, and public pre-match timestamped results on PicklyPro.',
    markets: ['NBA Moneyline (Incl. OT)', 'Game Point Totals (O/U)', 'Team Totals', 'Smart Money Drops'],
    matchPatterns: ['nba'],
    faqs: [
      {
        question: 'How does PicklyPro price NBA moneyline picks?',
        answer:
          'Every NBA pick is priced 2-way including overtime against sharp bookmaker benchmarks such as Pinnacle, with entry odds and closing line value logged before tip-off.',
      },
      {
        question: 'Are NBA Over/Under hit tables updated daily?',
        answer:
          'Yes. Our Lines & Totals board refreshes daily with 10-game recent team splits and head-to-head total coverage at current bookmaker lines.',
      },
      {
        question: 'Can I audit past NBA picks before subscribing?',
        answer:
          'Yes. All settled NBA Grade A, B, and C picks stay permanently public on the Top Picks and Public Stats pages with full scores and flat-stake ROI.',
      },
    ],
  },
  {
    slug: 'nhl',
    name: 'NHL',
    shortName: 'NHL',
    sportSlug: 'hockey',
    sportName: 'Ice Hockey',
    metaTitle: 'NHL Picks Today, Goal Totals & Sharp Dropping Odds',
    metaDescription:
      'Daily NHL predictions, 2-way moneyline prices including overtime, Over/Under 5.5 and 6.5 goal trends, and audited public CLV on PicklyPro.',
    headline: 'NHL Picks Today, Goal Totals & Sharp Dropping Odds',
    intro:
      'Analyze NHL matchups with 2-way overtime-inclusive pricing, goal total coverage tables, goalie and lineup checks, and transparent post-game settlement.',
    markets: ['NHL Moneyline (2-Way OT)', 'Over/Under 5.5 & 6.5 Goals', 'Puck Line Value', 'Dropping Odds'],
    matchPatterns: ['nhl'],
    faqs: [
      {
        question: 'Do PicklyPro NHL picks include overtime and shootout?',
        answer:
          'Yes. Ice hockey selections on Top Picks are priced on a 2-way including overtime equivalent basis alongside the original published market price for transparent ROI comparison.',
      },
      {
        question: 'What happens if a starting NHL goalie is scratched late?',
        answer:
          'Pre-match lineup checks flag major late absences. When a key player is ruled out before puck drop, affected picks can be withdrawn transparently with a logged reason.',
      },
      {
        question: 'Where can I check NHL Over/Under 5.5 and 6.5 trends?',
        answer:
          'Open the Lines & Totals page and filter by Ice Hockey to inspect 10-game and H2H goal total hit rates anchored to Pinnacle odds.',
      },
    ],
  },
  {
    slug: 'premier-league',
    name: 'Premier League',
    shortName: 'Premier League',
    sportSlug: 'football',
    sportName: 'Football',
    metaTitle: 'Premier League Predictions, Over/Under 2.5 & Odds Today',
    metaDescription:
      'English Premier League match previews, Over/Under 2.5 goal hit tables, Both Teams to Score (BTTS) splits, sharp dropping odds, and public ROI on PicklyPro.',
    headline: 'Premier League Predictions, Over/Under 2.5 & Odds',
    intro:
      'Explore data-backed English Premier League previews covering 1X2 pricing, Over/Under 2.5 goals, BTTS coverage tables, confirmed team news, and Pinnacle closing line benchmarks.',
    markets: ['Match Result (1X2)', 'Over/Under 2.5 Goals', 'Both Teams to Score (BTTS)', 'Asian Handicap'],
    matchPatterns: ['premier league', 'epl', 'england - premier'],
    faqs: [
      {
        question: 'What Premier League markets does PicklyPro analyze?',
        answer:
          'PicklyPro tracks 1X2 match winners, Over/Under 2.5 and 3.5 goals, Both Teams to Score (BTTS), and sharp pre-match odds drops across all 38 matchweeks.',
      },
      {
        question: 'How are Premier League Over/Under 2.5 edges verified?',
        answer:
          'Every total pick displays recent 10-match club splits, head-to-head goal series, Pinnacle pricing, and full post-match settlement results.',
      },
      {
        question: 'Are Premier League previews free to read?',
        answer:
          'Yes. Match previews, Grade B and C reads, and the complete settled archive are free. Pre-match Grade A picks unlock with PicklyPro Pass.',
      },
    ],
  },
  {
    slug: 'champions-league',
    name: 'UEFA Champions League',
    shortName: 'Champions League',
    sportSlug: 'football',
    sportName: 'Football',
    metaTitle: 'UEFA Champions League Picks, BTTS & Odds Analysis',
    metaDescription:
      'Champions League match previews, BTTS and Over/Under 2.5 goal tables, sharp market movement, and pre-match timestamped picks on PicklyPro.',
    headline: 'UEFA Champions League Picks, BTTS & Odds Analysis',
    intro:
      'Prepare for European midweek nights with calibrated Champions League probabilities, multi-bookmaker odds comparisons, Smart Money alerts, and transparent post-match grading.',
    markets: ['UCL Match Result (1X2)', 'Over/Under 2.5 Goals', 'BTTS Splits', 'Smart Money Steam'],
    matchPatterns: ['champions league', 'ucl'],
    faqs: [
      {
        question: 'When do Champions League odds and previews update?',
        answer:
          'Odds, totals, and dropping odds refresh throughout the day ahead of kick-off, with pre-match editorial briefings published for headline fixtures.',
      },
      {
        question: 'Does PicklyPro track closing line value on Champions League games?',
        answer:
          'Yes. Because Champions League markets have massive liquidity, closing line value against Pinnacle is one of our cleanest benchmarks of pre-match edge.',
      },
      {
        question: 'Are knockout extra-time rules reflected in 1X2 settlement?',
        answer:
          'Football 1X2 and goal total picks settle strictly on 90 minutes plus stoppage time unless a specific qualification market is noted.',
      },
    ],
  },
  {
    slug: 'la-liga',
    name: 'La Liga',
    shortName: 'La Liga',
    sportSlug: 'football',
    sportName: 'Football',
    metaTitle: 'La Liga Predictions, Goal Totals & Sharp Odds',
    metaDescription:
      'Spanish La Liga match previews, Over/Under goal hit-rate tables, BTTS analysis, dropping odds alerts, and verified public ROI on PicklyPro.',
    headline: 'La Liga Predictions, Goal Totals & Sharp Odds',
    intro:
      'Follow Spanish La Liga fixtures with 10-match home and away goal splits, Pinnacle line benchmarks, early injury context, and audited settlement history.',
    markets: ['La Liga 1X2', 'Over/Under 2.5 Goals', 'BTTS Analysis', 'Closing Line Value'],
    matchPatterns: ['la liga', 'laliga'],
    faqs: [
      {
        question: 'Why are home and away splits important in La Liga?',
        answer:
          'Spanish clubs often show sharp contrasts between home scoring tempo and away defensive structure, making venue-adjusted 10-match splits critical for totals.',
      },
      {
        question: 'How can I compare La Liga odds across bookmakers?',
        answer:
          'Open the main PicklyPro Matches board and filter by Football to view multi-bookmaker prices and dropping odds movement before kick-off.',
      },
      {
        question: 'Are La Liga Grade B and C picks available for free?',
        answer:
          'Yes. Free visitors can read Grade B and C selections, editorial previews, and every settled Grade A result from past matchdays.',
      },
    ],
  },
  {
    slug: 'serie-a',
    name: 'Serie A',
    shortName: 'Serie A',
    sportSlug: 'football',
    sportName: 'Football',
    metaTitle: 'Serie A Predictions, Over/Under & Verified Picks',
    metaDescription:
      'Italian Serie A match previews, Over/Under 2.5 goal coverage tables, tactical lineup checks, sharp odds drops, and public ROI on PicklyPro.',
    headline: 'Serie A Predictions, Over/Under & Verified Picks',
    intro:
      'Inspect Italian Serie A fixtures through tactical form splits, Pinnacle-anchored goal lines, pre-match dropping odds, and timestamped public settlement records.',
    markets: ['Serie A 1X2', 'Over/Under 2.5 Goals', 'BTTS Trends', 'Dropping Odds Alerts'],
    matchPatterns: ['serie a'],
    faqs: [
      {
        question: 'What makes Serie A totals unique for statistical modeling?',
        answer:
          'Serie A combines structured tactical defenses with high-tempo attacking sides, creating clear variance between low-scoring and high-total matchups when split by recent form.',
      },
      {
        question: 'Does PicklyPro include Serie A team news before kick-off?',
        answer:
          'Yes. Editorial previews and Top Picks incorporate available lineup and injury feeds prior to kick-off.',
      },
      {
        question: 'Where can I see historical Serie A ROI?',
        answer:
          'Visit Top Picks and Public Stats to inspect settled football records, flat-stake ROI, hit rates, and closing line value.',
      },
    ],
  },
  {
    slug: 'bundesliga',
    name: 'Bundesliga',
    shortName: 'Bundesliga',
    sportSlug: 'football',
    sportName: 'Football',
    metaTitle: 'Bundesliga Predictions, High-Scoring Totals & Odds',
    metaDescription:
      'German Bundesliga match previews, Over/Under 2.5 and 3.5 goal hit rates, BTTS splits, sharp market movement, and audited picks on PicklyPro.',
    headline: 'Bundesliga Predictions, Over/Under & Sharp Odds',
    intro:
      'Track Germany top-flight fixtures with high-tempo goal total tables, BTTS hit rates, sharp Pinnacle pricing, and verified pre-match analytics.',
    markets: ['Bundesliga 1X2', 'Over/Under 2.5 & 3.5 Goals', 'BTTS Hit Rates', 'Smart Money Drops'],
    matchPatterns: ['bundesliga'],
    faqs: [
      {
        question: 'Does PicklyPro track Over 3.5 goals in the Bundesliga?',
        answer:
          'Yes. Our Lines & Totals engine evaluates the sharpest available Pinnacle lines, including Over/Under 2.5, 3.0, and 3.5 goals when clubs show strong scoring trends.',
      },
      {
        question: 'How does PicklyPro spot sharp Bundesliga line moves?',
        answer:
          'Our Dropping Odds monitor flags significant multi-bookmaker price drops within the final 3 hours before kick-off and compares them against historical ROI backtests.',
      },
      {
        question: 'Can I calculate my own Bundesliga +EV edges?',
        answer:
          'Yes. Use our free No-Vig Fair Odds and +EV calculators under the Calculators tab to evaluate any Bundesliga price in seconds.',
      },
    ],
  },
  {
    slug: 'atp-wta',
    name: 'ATP & WTA Tennis',
    shortName: 'ATP & WTA',
    sportSlug: 'tennis',
    sportName: 'Tennis',
    metaTitle: 'ATP & WTA Tennis Picks, Total Games & Dropping Odds',
    metaDescription:
      'Daily ATP, WTA, and Grand Slam tennis analytics featuring 2-way match winner odds, Over/Under total games and sets, sharp drops, and public ROI on PicklyPro.',
    headline: 'ATP & WTA Tennis Picks, Total Games & Dropping Odds',
    intro:
      'Evaluate ATP, WTA, and Grand Slam tennis matchups with surface-aware recent form, total games and sets coverage tables, sharp steam alerts, and public settlement.',
    markets: ['Match Winner (2-Way)', 'Total Games Over/Under', 'Total Sets Over/Under', 'Sharp Odds Drops'],
    matchPatterns: ['atp', 'wta', 'grand slam', 'challenger', 'tennis'],
    faqs: [
      {
        question: 'Are tennis retirements graded transparently on PicklyPro?',
        answer:
          'Yes. Voided or retired tennis matches are marked void in the public ledger and excluded from hit rate and ROI rather than being hidden.',
      },
      {
        question: 'Does PicklyPro cover both ATP and WTA tours?',
        answer:
          'Yes. We track ATP, WTA, Grand Slam, and major Challenger fixtures daily across match winner, total games, and total sets markets.',
      },
      {
        question: 'Why are dropping odds especially informative in tennis?',
        answer:
          'Individual fitness, court speed, and travel fatigue move sharp tennis markets rapidly. Monitoring pre-match price drops helps surface early market consensus.',
      },
    ],
  },
]

export function getSeoLeague(slug: string): SeoLeagueInfo | undefined {
  const norm = (slug || '').trim().toLowerCase()
  return SEO_LEAGUES.find((item) => item.slug === norm)
}

export function getStaticArticlesByLeague(league: SeoLeagueInfo): {
  articles: StaticArticle[]
  isFallback: boolean
} {
  const all = getStaticArticles()
  const matched = all.filter((art) => {
    const hay = `${art.league || ''} ${art.headline || ''}`.toLowerCase()
    return league.matchPatterns.some((pat) => hay.includes(pat))
  })
  if (matched.length > 0) {
    return { articles: matched.slice(0, 9), isFallback: false }
  }
  const bySport = getStaticArticlesBySport(league.sportSlug)
  return {
    articles: (bySport.length > 0 ? bySport : all).slice(0, 6),
    isFallback: true,
  }
}
