'use client'

import { useRef, useState } from 'react'
import { Calculator } from 'lucide-react'
import {
  americanToDecimal,
  calculateClv,
  calculateEv,
  calculateKelly,
  calculateNoVig,
  decimalToAmerican,
  decimalToFractional,
  decimalToImpliedPct,
  type BettingToolSlug,
} from '@/lib/bettingTools'
import { trackFunnelEvent } from '@/lib/analytics'

interface BettingCalculatorClientProps {
  slug: BettingToolSlug
}

function ResultTile({
  label,
  value,
  highlight = 'neutral',
  hint,
}: {
  label: string
  value: string
  highlight?: 'emerald' | 'red' | 'neutral'
  hint?: string
}) {
  const color =
    highlight === 'emerald'
      ? 'text-emerald-500'
      : highlight === 'red'
        ? 'text-red-500'
        : 'text-foreground'

  return (
    <div className="rounded-lg border border-border/80 bg-background/70 p-3.5 space-y-1">
      <p className="text-[11px] font-medium uppercase tracking-wide text-muted-foreground">{label}</p>
      <p className={`text-xl font-bold tabular-nums sm:text-2xl ${color}`}>{value}</p>
      {hint && <p className="text-[11px] text-muted-foreground">{hint}</p>}
    </div>
  )
}

export function BettingCalculatorClient({ slug }: BettingCalculatorClientProps) {
  const trackedRef = useRef(false)
  const markUsed = () => {
    if (!trackedRef.current) {
      trackedRef.current = true
      trackFunnelEvent('calculator_used', { tool: slug }, 'tools')
    }
  }

  // Odds Converter state
  const [oddsMode, setOddsMode] = useState<'decimal' | 'american'>('decimal')
  const [oddsInput, setOddsInput] = useState('1.91')

  // No-Vig state
  const [noVigA, setNoVigA] = useState('1.91')
  const [noVigB, setNoVigB] = useState('1.95')

  // EV state
  const [evOdds, setEvOdds] = useState('2.10')
  const [evProb, setEvProb] = useState('52')
  const [evStake, setEvStake] = useState('100')

  // Kelly state
  const [kellyOdds, setKellyOdds] = useState('2.10')
  const [kellyProb, setKellyProb] = useState('52')
  const [kellyBankroll, setKellyBankroll] = useState('1000')
  const [kellyMult, setKellyMult] = useState('0.25')

  // CLV state
  const [clvEntry, setClvEntry] = useState('2.15')
  const [clvClose, setClvClose] = useState('1.98')

  const inputCls =
    'h-10 w-full min-w-0 rounded-lg border border-border bg-background px-3 text-sm tabular-nums text-foreground focus:border-emerald-500 focus:outline-none focus:ring-2 focus:ring-emerald-500/25'

  return (
    <section
      aria-label="Interactive Betting Calculator"
      className="rounded-xl border border-emerald-500/30 bg-card p-4 sm:p-6 space-y-5"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-emerald-500">
          <Calculator className="h-4 w-4" />
          Live Instant Calculator
        </span>
        <span className="text-[11px] text-muted-foreground">Updates automatically as you type</span>
      </div>

      {slug === 'odds-converter' && (() => {
        const raw = Number(oddsInput)
        const dec = oddsMode === 'decimal' ? (Number.isFinite(raw) && raw > 1.001 ? raw : null) : americanToDecimal(raw)
        const imp = dec ? decimalToImpliedPct(dec) : null
        return (
          <div className="space-y-4">
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => { setOddsMode('decimal'); setOddsInput('1.91'); markUsed() }}
                className={`rounded-lg px-3 py-1.5 text-xs font-semibold border transition-colors ${
                  oddsMode === 'decimal'
                    ? 'border-emerald-500 bg-emerald-500/15 text-emerald-500'
                    : 'border-border text-muted-foreground hover:text-foreground'
                }`}
              >
                Decimal Input
              </button>
              <button
                type="button"
                onClick={() => { setOddsMode('american'); setOddsInput('-110'); markUsed() }}
                className={`rounded-lg px-3 py-1.5 text-xs font-semibold border transition-colors ${
                  oddsMode === 'american'
                    ? 'border-emerald-500 bg-emerald-500/15 text-emerald-500'
                    : 'border-border text-muted-foreground hover:text-foreground'
                }`}
              >
                American Input
              </button>
              <button
                type="button"
                onClick={() => { setOddsMode('american'); setOddsInput('+145'); markUsed() }}
                className="rounded-lg border border-border px-2.5 py-1.5 text-xs text-muted-foreground hover:bg-accent hover:text-foreground transition-colors"
              >
                Preset: +145
              </button>
              <button
                type="button"
                onClick={() => { setOddsMode('decimal'); setOddsInput('2.25'); markUsed() }}
                className="rounded-lg border border-border px-2.5 py-1.5 text-xs text-muted-foreground hover:bg-accent hover:text-foreground transition-colors"
              >
                Preset: 2.25
              </button>
            </div>

            <div className="max-w-xs space-y-1.5">
              <label htmlFor="calc-odds-input" className="text-xs font-medium text-foreground">
                {oddsMode === 'decimal' ? 'Decimal Odds (e.g. 1.91)' : 'American Odds (e.g. -110 or +145)'}
              </label>
              <input
                id="calc-odds-input"
                type="text"
                inputMode="decimal"
                value={oddsInput}
                onChange={(e) => { setOddsInput(e.target.value); markUsed() }}
                className={inputCls}
              />
            </div>

            <div className="grid gap-3 grid-cols-2 lg:grid-cols-4">
              <ResultTile label="Decimal Odds" value={dec ? dec.toFixed(3) : '-'} />
              <ResultTile label="American Odds" value={dec ? decimalToAmerican(dec) : '-'} />
              <ResultTile label="Fractional Odds" value={dec ? decimalToFractional(dec) : '-'} />
              <ResultTile
                label="Implied Probability"
                value={imp != null ? `${imp.toFixed(2)}%` : '-'}
                highlight="emerald"
                hint="Break-even win rate"
              />
            </div>
          </div>
        )
      })()}

      {slug === 'no-vig-calculator' && (() => {
        const res = calculateNoVig(Number(noVigA), Number(noVigB))
        return (
          <div className="space-y-4">
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => { setNoVigA('1.91'); setNoVigB('1.91'); markUsed() }}
                className="rounded-lg border border-border px-2.5 py-1.5 text-xs text-muted-foreground hover:bg-accent hover:text-foreground transition-colors"
              >
                Standard -110 / -110 (1.91 / 1.91)
              </button>
              <button
                type="button"
                onClick={() => { setNoVigA('1.95'); setNoVigB('1.95'); markUsed() }}
                className="rounded-lg border border-border px-2.5 py-1.5 text-xs text-muted-foreground hover:bg-accent hover:text-foreground transition-colors"
              >
                Sharp Pinnacle (1.95 / 1.95)
              </button>
              <button
                type="button"
                onClick={() => { setNoVigA('1.65'); setNoVigB('2.35'); markUsed() }}
                className="rounded-lg border border-border px-2.5 py-1.5 text-xs text-muted-foreground hover:bg-accent hover:text-foreground transition-colors"
              >
                Favorite / Dog (1.65 / 2.35)
              </button>
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-1.5">
                <label htmlFor="novig-a" className="text-xs font-medium text-foreground">
                  Side A Decimal Odds (e.g. Over / Home)
                </label>
                <input
                  id="novig-a"
                  type="number"
                  step="0.01"
                  min="1.01"
                  value={noVigA}
                  onChange={(e) => { setNoVigA(e.target.value); markUsed() }}
                  className={inputCls}
                />
              </div>
              <div className="space-y-1.5">
                <label htmlFor="novig-b" className="text-xs font-medium text-foreground">
                  Side B Decimal Odds (e.g. Under / Away)
                </label>
                <input
                  id="novig-b"
                  type="number"
                  step="0.01"
                  min="1.01"
                  value={noVigB}
                  onChange={(e) => { setNoVigB(e.target.value); markUsed() }}
                  className={inputCls}
                />
              </div>
            </div>

            <div className="grid gap-3 grid-cols-2 lg:grid-cols-4">
              <ResultTile
                label="Side A Fair Prob"
                value={res ? `${res.fairProbA.toFixed(2)}%` : '-'}
                highlight="emerald"
                hint={res ? `Fair odds: ${res.fairDecimalA.toFixed(3)}` : undefined}
              />
              <ResultTile
                label="Side B Fair Prob"
                value={res ? `${res.fairProbB.toFixed(2)}%` : '-'}
                highlight="emerald"
                hint={res ? `Fair odds: ${res.fairDecimalB.toFixed(3)}` : undefined}
              />
              <ResultTile
                label="Bookmaker Vig"
                value={res ? `${res.vigPct.toFixed(2)}%` : '-'}
                highlight={res && res.vigPct > 5 ? 'red' : 'neutral'}
                hint="Sportsbook hold"
              />
              <ResultTile
                label="Total Overround"
                value={res ? `${res.overroundPct.toFixed(2)}%` : '-'}
                hint="100% is zero margin"
              />
            </div>
          </div>
        )
      })()}

      {slug === 'ev-calculator' && (() => {
        const res = calculateEv(Number(evOdds), Number(evProb), Number(evStake))
        return (
          <div className="space-y-4">
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => { setEvOdds('2.10'); setEvProb('52'); setEvStake('100'); markUsed() }}
                className="rounded-lg border border-border px-2.5 py-1.5 text-xs text-muted-foreground hover:bg-accent hover:text-foreground transition-colors"
              >
                +EV Underdog (2.10 @ 52%)
              </button>
              <button
                type="button"
                onClick={() => { setEvOdds('1.85'); setEvProb('58'); setEvStake('100'); markUsed() }}
                className="rounded-lg border border-border px-2.5 py-1.5 text-xs text-muted-foreground hover:bg-accent hover:text-foreground transition-colors"
              >
                Grade A Favorite (1.85 @ 58%)
              </button>
            </div>

            <div className="grid gap-3 sm:grid-cols-3">
              <div className="space-y-1.5">
                <label htmlFor="ev-odds" className="text-xs font-medium text-foreground">
                  Bookmaker Decimal Odds
                </label>
                <input
                  id="ev-odds"
                  type="number"
                  step="0.01"
                  min="1.01"
                  value={evOdds}
                  onChange={(e) => { setEvOdds(e.target.value); markUsed() }}
                  className={inputCls}
                />
              </div>
              <div className="space-y-1.5">
                <label htmlFor="ev-prob" className="text-xs font-medium text-foreground">
                  True / Fair Win Prob (%)
                </label>
                <input
                  id="ev-prob"
                  type="number"
                  step="0.5"
                  min="1"
                  max="99"
                  value={evProb}
                  onChange={(e) => { setEvProb(e.target.value); markUsed() }}
                  className={inputCls}
                />
              </div>
              <div className="space-y-1.5">
                <label htmlFor="ev-stake" className="text-xs font-medium text-foreground">
                  Stake Amount ($)
                </label>
                <input
                  id="ev-stake"
                  type="number"
                  step="10"
                  min="1"
                  value={evStake}
                  onChange={(e) => { setEvStake(e.target.value); markUsed() }}
                  className={inputCls}
                />
              </div>
            </div>

            <div className="grid gap-3 grid-cols-2 lg:grid-cols-4">
              <ResultTile
                label="Expected Value (%)"
                value={res ? `${res.evPct > 0 ? '+' : ''}${res.evPct.toFixed(2)}%` : '-'}
                highlight={res ? (res.evPct > 0 ? 'emerald' : 'red') : 'neutral'}
              />
              <ResultTile
                label="Expected Profit"
                value={res ? `${res.evAmount >= 0 ? '+$' : '-$'}${Math.abs(res.evAmount).toFixed(2)}` : '-'}
                highlight={res ? (res.evAmount > 0 ? 'emerald' : 'red') : 'neutral'}
              />
              <ResultTile
                label="Probability Edge"
                value={res ? `${res.edgePct > 0 ? '+' : ''}${res.edgePct.toFixed(2)}%` : '-'}
                hint="Fair minus implied"
              />
              <ResultTile
                label="Book Implied Prob"
                value={res ? `${res.impliedProbPct.toFixed(2)}%` : '-'}
              />
            </div>
          </div>
        )
      })()}

      {slug === 'kelly-calculator' && (() => {
        const res = calculateKelly(
          Number(kellyOdds),
          Number(kellyProb),
          Number(kellyBankroll),
          Number(kellyMult),
        )
        return (
          <div className="space-y-4">
            <div className="flex flex-wrap gap-2">
              {[
                { label: 'Quarter Kelly (0.25x)', val: '0.25' },
                { label: 'Half Kelly (0.50x)', val: '0.5' },
                { label: 'Full Kelly (1.0x)', val: '1' },
              ].map((opt) => (
                <button
                  key={opt.val}
                  type="button"
                  onClick={() => { setKellyMult(opt.val); markUsed() }}
                  className={`rounded-lg px-3 py-1.5 text-xs font-semibold border transition-colors ${
                    kellyMult === opt.val
                      ? 'border-emerald-500 bg-emerald-500/15 text-emerald-500'
                      : 'border-border text-muted-foreground hover:text-foreground'
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>

            <div className="grid gap-3 sm:grid-cols-3">
              <div className="space-y-1.5">
                <label htmlFor="kelly-odds" className="text-xs font-medium text-foreground">
                  Decimal Odds
                </label>
                <input
                  id="kelly-odds"
                  type="number"
                  step="0.01"
                  min="1.01"
                  value={kellyOdds}
                  onChange={(e) => { setKellyOdds(e.target.value); markUsed() }}
                  className={inputCls}
                />
              </div>
              <div className="space-y-1.5">
                <label htmlFor="kelly-prob" className="text-xs font-medium text-foreground">
                  Estimated Win Prob (%)
                </label>
                <input
                  id="kelly-prob"
                  type="number"
                  step="0.5"
                  min="1"
                  max="99"
                  value={kellyProb}
                  onChange={(e) => { setKellyProb(e.target.value); markUsed() }}
                  className={inputCls}
                />
              </div>
              <div className="space-y-1.5">
                <label htmlFor="kelly-bankroll" className="text-xs font-medium text-foreground">
                  Total Bankroll ($)
                </label>
                <input
                  id="kelly-bankroll"
                  type="number"
                  step="50"
                  min="1"
                  value={kellyBankroll}
                  onChange={(e) => { setKellyBankroll(e.target.value); markUsed() }}
                  className={inputCls}
                />
              </div>
            </div>

            <div className="grid gap-3 grid-cols-2 lg:grid-cols-4">
              <ResultTile
                label="Recommended Stake"
                value={res ? `$${res.stakeAmount.toFixed(2)}` : '-'}
                highlight={res && res.stakeAmount > 0 ? 'emerald' : 'neutral'}
                hint={`${kellyMult}x Kelly multiplier`}
              />
              <ResultTile
                label="Adjusted Bankroll %"
                value={res ? `${res.adjustedKellyPct.toFixed(2)}%` : '-'}
                highlight={res && res.adjustedKellyPct > 0 ? 'emerald' : 'neutral'}
              />
              <ResultTile
                label="Full Kelly %"
                value={res ? `${res.fullKellyPct.toFixed(2)}%` : '-'}
              />
              <ResultTile
                label="Probability Edge"
                value={res ? `${res.edgePct > 0 ? '+' : ''}${res.edgePct.toFixed(2)}%` : '-'}
                highlight={res ? (res.edgePct > 0 ? 'emerald' : 'red') : 'neutral'}
              />
            </div>
          </div>
        )
      })()}

      {slug === 'clv-calculator' && (() => {
        const res = calculateClv(Number(clvEntry), Number(clvClose))
        return (
          <div className="space-y-4">
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => { setClvEntry('2.15'); setClvClose('1.98'); markUsed() }}
                className="rounded-lg border border-border px-2.5 py-1.5 text-xs text-muted-foreground hover:bg-accent hover:text-foreground transition-colors"
              >
                Steam Move: 2.15 to 1.98
              </button>
              <button
                type="button"
                onClick={() => { setClvEntry('1.85'); setClvClose('1.96'); markUsed() }}
                className="rounded-lg border border-border px-2.5 py-1.5 text-xs text-muted-foreground hover:bg-accent hover:text-foreground transition-colors"
              >
                Negative CLV: 1.85 to 1.96
              </button>
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-1.5">
                <label htmlFor="clv-entry" className="text-xs font-medium text-foreground">
                  Your Entry Decimal Odds
                </label>
                <input
                  id="clv-entry"
                  type="number"
                  step="0.01"
                  min="1.01"
                  value={clvEntry}
                  onChange={(e) => { setClvEntry(e.target.value); markUsed() }}
                  className={inputCls}
                />
              </div>
              <div className="space-y-1.5">
                <label htmlFor="clv-close" className="text-xs font-medium text-foreground">
                  Sharp Closing Decimal Odds
                </label>
                <input
                  id="clv-close"
                  type="number"
                  step="0.01"
                  min="1.01"
                  value={clvClose}
                  onChange={(e) => { setClvClose(e.target.value); markUsed() }}
                  className={inputCls}
                />
              </div>
            </div>

            <div className="grid gap-3 grid-cols-2 lg:grid-cols-4">
              <ResultTile
                label="Closing Line Value"
                value={res ? `${res.clvPct > 0 ? '+' : ''}${res.clvPct.toFixed(2)}%` : '-'}
                highlight={res ? (res.beatClosing ? 'emerald' : 'red') : 'neutral'}
                hint={res ? (res.beatClosing ? 'Beat the closing line' : 'Worse than closing line') : undefined}
              />
              <ResultTile
                label="Entry Implied Prob"
                value={res ? `${res.betImpliedPct.toFixed(2)}%` : '-'}
              />
              <ResultTile
                label="Closing Implied Prob"
                value={res ? `${res.closingImpliedPct.toFixed(2)}%` : '-'}
              />
              <ResultTile
                label="Market Verdict"
                value={res ? (res.beatClosing ? 'Sharp Entry' : 'Late Entry') : '-'}
                highlight={res ? (res.beatClosing ? 'emerald' : 'red') : 'neutral'}
              />
            </div>
          </div>
        )
      })()}
    </section>
  )
}
