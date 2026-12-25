// ============================================================================
// Probability & pick normalization helpers
// ============================================================================
import { getSportConfig } from './constants'
import type { Match } from './types'

/**
 * Normalise backend pick codes to the standard market outcome keys ('1', 'X', '2').
 * Tennis and table-tennis scoring engines emit 'A'/'B' for player 1 / player 2,
 * while football/team sports emit '1'/'X'/'2'. Normalising in one place keeps
 * row highlights, odds buttons, modal headers and the analysis slip consistent.
 */
export function normalizeOutcome(pick: unknown): string | null {
  if (pick == null) return null
  const p = String(pick).trim().toUpperCase()
  if (!p) return null
  if (p === 'A' || p === 'HOME' || p === 'H') return '1'
  if (p === 'B' || p === 'AWAY') return '2'
  if (p === 'DRAW' || p === 'D') return 'X'
  return p
}

/**
 * The model's probability for one outcome, as a 0-1 fraction, or null when no
 * source covers it.
 *
 * API fields mix scales: `aiPrediction.prob*`, `forebet.*Prob`, `scoring.prob`
 * and `tennis.prob*` all arrive as percentages. Converting in one place keeps
 * the "6900%" class of bug from coming back.
 */
export function outcomeProbability(match: Match, outcome: string): number | null {
  const normOutcome = normalizeOutcome(outcome) ?? outcome

  // Only trust aiPrediction when it actually has source data (0% data quality
  // falls back to a dummy 33/33/33 split, even on two-way sports like table tennis).
  const ai = match.aiPrediction
  if (ai && ai.dataQuality > 0 && (ai.consensus?.total ?? 0) > 0) {
    const v = normOutcome === '1' ? ai.probHome : normOutcome === 'X' ? ai.probDraw : ai.probAway
    if (v != null && v > 0) return v / 100
  }

  const fb = match.forebet
  if (fb) {
    const v = normOutcome === '1' ? fb.homeProb : normOutcome === 'X' ? fb.drawProb : fb.awayProb
    if (v != null && v > 0) return v / 100
  }

  // Tennis carries its own two-way split.
  if (match.tennis) {
    const v = normOutcome === '1' ? match.tennis.probA : normOutcome === '2' ? match.tennis.probB : null
    if (v != null && v > 0) return v / 100
  }

  // Scoring engine reports a probability for its pick; on 2-way sports the
  // complementary outcome is simply 1 - prob.
  if (match.scoring && match.scoring.prob > 0) {
    const pick = normalizeOutcome(match.scoring.pick)
    if (pick === normOutcome) return match.scoring.prob / 100
    if (!getSportConfig(match.sport).hasDraw && (pick === '1' || pick === '2') && (normOutcome === '1' || normOutcome === '2')) {
      return Math.max(0.01, (100 - match.scoring.prob) / 100)
    }
  }

  return null
}

/** Probability implied by decimal odds, ignoring the bookmaker's margin. */
export function impliedProbability(odds: number): number | null {
  if (!Number.isFinite(odds) || odds <= 1) return null
  return 1 / odds
}

/**
 * Expected value per unit staked: `p * odds - 1`. Positive means the model
 * thinks the price is too high, which is the only reason to be interested.
 */
export function expectedValue(probability: number, odds: number): number {
  return probability * odds - 1
}
