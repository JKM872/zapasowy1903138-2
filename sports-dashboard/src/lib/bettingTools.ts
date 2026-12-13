export type BettingToolSlug =
  | 'odds-converter'
  | 'no-vig-calculator'
  | 'ev-calculator'
  | 'kelly-calculator'
  | 'clv-calculator'

export interface BettingToolFaq {
  question: string
  answer: string
}

export interface BettingToolConfig {
  slug: BettingToolSlug
  shortName: string
  badge: string
  metaTitle: string
  metaDescription: string
  h1: string
  intro: string
  formulaSummary: string
  useCases: string[]
  faqs: BettingToolFaq[]
  keywords: string[]
}

export function americanToDecimal(american: number): number | null {
  if (!Number.isFinite(american) || american === 0 || (american > -100 && american < 100)) {
    return null
  }
  if (american > 0) {
    return Number((1 + american / 100).toFixed(4))
  }
  return Number((1 + 100 / Math.abs(american)).toFixed(4))
}

export function decimalToAmerican(decimal: number): string {
  if (!Number.isFinite(decimal) || decimal <= 1.001) return '-'
  if (decimal >= 2) {
    return `+${Math.round((decimal - 1) * 100)}`
  }
  return `${Math.round(-100 / (decimal - 1))}`
}

export function decimalToFractional(decimal: number): string {
  if (!Number.isFinite(decimal) || decimal <= 1.001) return '-'
  const profit = decimal - 1
  const den = 100
  const num = Math.round(profit * den)
  const gcd = (a: number, b: number): number => (b === 0 ? a : gcd(b, a % b))
  const g = gcd(Math.abs(num), den) || 1
  return `${Math.round(num / g)}/${Math.round(den / g)}`
}

export function decimalToImpliedPct(decimal: number): number | null {
  if (!Number.isFinite(decimal) || decimal <= 1.001) return null
  return Number(((1 / decimal) * 100).toFixed(2))
}

export function calculateNoVig(oddsA: number, oddsB: number) {
  if (!Number.isFinite(oddsA) || !Number.isFinite(oddsB) || oddsA <= 1.001 || oddsB <= 1.001) {
    return null
  }
  const impA = 1 / oddsA
  const impB = 1 / oddsB
  const overround = impA + impB
  const fairProbA = impA / overround
  const fairProbB = impB / overround
  return {
    overroundPct: Number((overround * 100).toFixed(2)),
    vigPct: Number(((overround - 1) * 100).toFixed(2)),
    fairProbA: Number((fairProbA * 100).toFixed(2)),
    fairProbB: Number((fairProbB * 100).toFixed(2)),
    fairDecimalA: Number((1 / fairProbA).toFixed(3)),
    fairDecimalB: Number((1 / fairProbB).toFixed(3)),
  }
}

export function calculateEv(bookOdds: number, fairProbPct: number, stake: number) {
  if (
    !Number.isFinite(bookOdds) ||
    !Number.isFinite(fairProbPct) ||
    !Number.isFinite(stake) ||
    bookOdds <= 1.001 ||
    fairProbPct <= 0 ||
    fairProbPct >= 100 ||
    stake <= 0
  ) {
    return null
  }
  const p = fairProbPct / 100
  const evPct = (p * bookOdds - 1) * 100
  const evAmount = (evPct / 100) * stake
  const impliedProbPct = (1 / bookOdds) * 100
  const edgePct = fairProbPct - impliedProbPct
  return {
    evPct: Number(evPct.toFixed(2)),
    evAmount: Number(evAmount.toFixed(2)),
    edgePct: Number(edgePct.toFixed(2)),
    impliedProbPct: Number(impliedProbPct.toFixed(2)),
  }
}

export function calculateKelly(
  bookOdds: number,
  fairProbPct: number,
  bankroll: number,
  multiplier: number,
) {
  if (
    !Number.isFinite(bookOdds) ||
    !Number.isFinite(fairProbPct) ||
    !Number.isFinite(bankroll) ||
    !Number.isFinite(multiplier) ||
    bookOdds <= 1.001 ||
    fairProbPct <= 0 ||
    fairProbPct >= 100 ||
    bankroll <= 0 ||
    multiplier <= 0
  ) {
    return null
  }
  const b = bookOdds - 1
  const p = fairProbPct / 100
  const q = 1 - p
  const rawKelly = (b * p - q) / b
  const fullKellyPct = Math.max(0, rawKelly * 100)
  const adjustedKellyPct = fullKellyPct * multiplier
  const stakeAmount = (adjustedKellyPct / 100) * bankroll
  const impliedProbPct = (1 / bookOdds) * 100
  return {
    fullKellyPct: Number(fullKellyPct.toFixed(2)),
    adjustedKellyPct: Number(adjustedKellyPct.toFixed(2)),
    stakeAmount: Number(stakeAmount.toFixed(2)),
    edgePct: Number((fairProbPct - impliedProbPct).toFixed(2)),
  }
}

export function calculateClv(betOdds: number, closingOdds: number) {
  if (
    !Number.isFinite(betOdds) ||
    !Number.isFinite(closingOdds) ||
    betOdds <= 1.001 ||
    closingOdds <= 1.001
  ) {
    return null
  }
  const betImpliedPct = (1 / betOdds) * 100
  const closingImpliedPct = (1 / closingOdds) * 100
  const clvPct = ((betOdds / closingOdds) - 1) * 100
  return {
    clvPct: Number(clvPct.toFixed(2)),
    betImpliedPct: Number(betImpliedPct.toFixed(2)),
    closingImpliedPct: Number(closingImpliedPct.toFixed(2)),
    beatClosing: clvPct > 0,
  }
}

export const BETTING_TOOLS: BettingToolConfig[] = [
  {
    slug: 'odds-converter',
    shortName: 'Odds Converter',
    badge: 'Implied Probability',
    metaTitle: 'Free Odds Converter & Implied Probability Calculator',
    metaDescription:
      'Convert American, Decimal, and Fractional betting odds into exact implied win probability instantly. Free sports analytics tool by PicklyPro.',
    h1: 'Odds Converter & Implied Probability Calculator',
    intro:
      'Convert between Decimal, American, and Fractional odds in real time and inspect the break-even implied probability required to profit on any sports market.',
    formulaSummary:
      'Implied probability equals 1 divided by decimal odds, multiplied by 100. For example, decimal 2.00 (+100 American) requires a 50.0% win rate to break even.',
    useCases: [
      'Translate US American lines (-110, +145) into European Decimal prices before comparing bookmakers.',
      'Check the exact break-even win percentage before backing a pre-match favorite or underdog.',
      'Benchmark bookmaker prices against PicklyPro calibrated win probabilities on Top Picks.',
    ],
    faqs: [
      {
        question: 'How do you convert American odds to Decimal odds?',
        answer:
          'For positive American odds (+150), divide by 100 and add 1 to get 2.50. For negative odds (-110), divide 100 by the absolute value and add 1 to get 1.909.',
      },
      {
        question: 'What is implied probability in sports betting?',
        answer:
          'Implied probability is the win percentage suggested by a bookmaker price, including their built-in margin (vig). Beating true probability consistently is how long-term edges form.',
      },
      {
        question: 'Does implied probability remove the bookmaker vig?',
        answer:
          'No. Raw implied probabilities across all outcomes add up to more than 100%. Use our free No-Vig Fair Odds Calculator to strip out bookmaker margin.',
      },
    ],
    keywords: ['odds converter', 'american to decimal odds', 'implied probability calculator', 'sports betting odds'],
  },
  {
    slug: 'no-vig-calculator',
    shortName: 'No-Vig Calculator',
    badge: 'Fair Odds & Margin',
    metaTitle: 'Free No-Vig Fair Odds Calculator (Remove Sportsbook Margin)',
    metaDescription:
      'Strip out sportsbook vig and overround from any two-way Pinnacle or bookmaker line to find true fair probabilities and no-vig decimal odds.',
    h1: 'No-Vig Fair Odds Calculator',
    intro:
      'Enter both sides of a two-way market (such as Pinnacle moneyline, spread, or Over/Under) to remove the bookmaker hold and calculate true fair win probabilities.',
    formulaSummary:
      'Overround equals (1 / Odds A) + (1 / Odds B). Dividing each raw implied probability by the overround yields fair no-vig probabilities that sum to 100%.',
    useCases: [
      'De-vig sharp Pinnacle closing lines to find the market true probability before shopping soft sportsbooks.',
      'Measure whether a sportsbook charges a tight 2% hold or an expensive 7% recreational margin.',
      'Feed the fair no-vig probability straight into the Positive EV or Kelly Criterion calculator.',
    ],
    faqs: [
      {
        question: 'Why do sharp bettors de-vig Pinnacle odds?',
        answer:
          'Pinnacle operates with high limits and low margins, making its closing prices the closest public proxy to true market probability across global sports.',
      },
      {
        question: 'What is a good sportsbook vig percentage?',
        answer:
          'Sharp exchanges and low-margin books often sit between 2% and 3.5% on major markets. Recreational books frequently charge 4.5% to 8% or more on totals and player props.',
      },
      {
        question: 'How does PicklyPro use no-vig pricing?',
        answer:
          'PicklyPro benchmarks Over/Under totals and Top Picks against Pinnacle lines and logs closing line value publicly after every settled match.',
      },
    ],
    keywords: ['no vig calculator', 'fair odds calculator', 'devig calculator', 'pinnacle no vig'],
  },
  {
    slug: 'ev-calculator',
    shortName: '+EV Calculator',
    badge: 'Expected Value',
    metaTitle: 'Free Positive EV (+EV) Betting Calculator',
    metaDescription:
      'Calculate exact Expected Value (+EV %), expected dollar profit, and probability edge on any sports bet using bookmaker odds and fair win probability.',
    h1: 'Positive EV (+EV) Betting Calculator',
    intro:
      'Measure whether a sportsbook price offers positive expected value by comparing the offered odds against your estimated or no-vig fair win probability.',
    formulaSummary:
      'Expected Value (%) equals (Fair Win Probability x Decimal Odds) minus 1, multiplied by 100. Any positive result represents a mathematically profitable long-term price.',
    useCases: [
      'Quantify exact expected ROI percentage before placing a pre-match single wager.',
      'Compare two competing sportsbook prices (for example 1.95 vs 2.05) to see how much EV line shopping adds.',
      'Filter out negative-EV favorites that win often but lose money over a full season.',
    ],
    faqs: [
      {
        question: 'What does +5% EV mean on a $100 stake?',
        answer:
          'A +5% EV wager has an average long-run profit of $5 per $100 staked if you repeated the same edge hundreds of times at fair probabilities.',
      },
      {
        question: 'Can a positive EV pick still lose?',
        answer:
          'Yes. Single matches have high short-term variance. Expected value measures long-run mathematical edge across a large sample of settled selections.',
      },
      {
        question: 'Where do I get a reliable fair win probability?',
        answer:
          'You can derive fair probabilities by de-vigging sharp Pinnacle lines with our No-Vig Calculator or inspecting calibrated model probabilities on PicklyPro Top Picks.',
      },
    ],
    keywords: ['ev calculator', 'positive ev betting calculator', 'expected value sports betting', 'betting edge calculator'],
  },
  {
    slug: 'kelly-calculator',
    shortName: 'Kelly Calculator',
    badge: 'Bankroll Staking',
    metaTitle: 'Free Kelly Criterion Calculator (Full, Half & Quarter Kelly)',
    metaDescription:
      'Compute optimal sports betting stake sizes with Full Kelly, Half Kelly, and Quarter Kelly bankroll management. Protect against drawdowns with PicklyPro.',
    h1: 'Kelly Criterion & Quarter-Kelly Stake Calculator',
    intro:
      'Calculate disciplined stake sizing based on your bankroll, offered odds, and true win probability. Supports Full Kelly, Half Kelly (0.5x), and Quarter Kelly (0.25x).',
    formulaSummary:
      'Full Kelly fraction equals ((Decimal Odds - 1) x Fair Probability - (1 - Fair Probability)) divided by (Decimal Odds - 1). Fractional Kelly scales this down to reduce variance.',
    useCases: [
      'Prevent over-betting on longshots or thin edges that cause painful bankroll drawdowns.',
      'Match PicklyPro Quarter-Kelly staking discipline used in our public Top Picks bankroll charts.',
      'Automatically output $0 stake whenever a price has zero or negative mathematical edge.',
    ],
    faqs: [
      {
        question: 'Why do professionals prefer Quarter Kelly over Full Kelly?',
        answer:
          'Full Kelly maximizes theoretical growth only when probability estimates are exact. Quarter Kelly (0.25x) preserves most of the growth while cutting bankroll volatility dramatically.',
      },
      {
        question: 'What should I stake when Kelly returns 0%?',
        answer:
          'A 0% Kelly result means the offered odds are worse than or equal to fair value. Disciplined bettors pass on the match instead of forcing action.',
      },
      {
        question: 'How does PicklyPro size Top Picks in its public record?',
        answer:
          'PicklyPro tracks flat 1-unit ROI alongside disciplined fractional Kelly stake guidance and publishes max drawdown openly on the Top Picks page.',
      },
    ],
    keywords: ['kelly criterion calculator', 'quarter kelly calculator', 'sports betting bankroll calculator', 'stake sizing'],
  },
  {
    slug: 'clv-calculator',
    shortName: 'CLV Calculator',
    badge: 'Closing Line Value',
    metaTitle: 'Free CLV Calculator (Closing Line Value Sports Betting)',
    metaDescription:
      'Calculate exact Closing Line Value (CLV %) by comparing your bet entry odds against the sharp closing line before kick-off. Free tool by PicklyPro.',
    h1: 'Closing Line Value (CLV) Calculator',
    intro:
      'Compare the odds you took early against the sharp closing price right before kick-off to see whether your picks consistently beat the closing market.',
    formulaSummary:
      'Simple CLV (%) equals ((Your Entry Decimal Odds / Closing Decimal Odds) - 1) multiplied by 100. Positive CLV confirms you bought a better price than the final market consensus.',
    useCases: [
      'Audit whether a winning or losing week came from real market edge or short-term luck.',
      'Evaluate dropping odds alerts by checking how much the closing line moved in your favor.',
      'Track long-term pricing skill across Football, NBA, NHL, and Tennis selections.',
    ],
    faqs: [
      {
        question: 'Why is Closing Line Value the best predictor of long-term ROI?',
        answer:
          'Closing odds incorporate maximum betting volume, confirmed lineups, and sharp market information. Consistently beating the closing price correlates strongly with sustainable profit.',
      },
      {
        question: 'What is a strong average CLV percentage?',
        answer:
          'Sustaining +2% to +4% average CLV against sharp closing books over hundreds of picks is a strong indicator of a genuine pre-match edge.',
      },
      {
        question: 'Does PicklyPro publish CLV on its own picks?',
        answer:
          'Yes. Every settled Grade A, B, and C pick on PicklyPro Top Picks logs entry odds, sharp closing odds, and CLV percentage publicly.',
      },
    ],
    keywords: ['clv calculator', 'closing line value calculator', 'beating the closing line', 'sharp betting analytics'],
  },
]

export function getBettingTool(slug: string): BettingToolConfig | undefined {
  return BETTING_TOOLS.find((t) => t.slug === slug)
}
