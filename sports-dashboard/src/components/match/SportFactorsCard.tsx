// ============================================================================
// SportFactorsCard – Opponent-Adjusted Strength (SOS) & sport-specific factors
// ============================================================================
'use client'

import { FlaskConical, ShieldAlert } from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { cn } from '@/lib/utils'
import type { Match } from '@/lib/types'

const MODEL_LABELS: Record<string, string> = {
  poisson_dixon_coles: 'Dixon-Coles Poisson',
  poisson_ot: 'Hockey 60-Min OT',
  gaussian_margin: 'Score-Margin Model',
  set_tennis_markov: 'Tennis Set & Games Markov',
  set_volleyball_fivb: 'Volleyball FIVB Markov',
  set_generic_markov: 'Set / Frame Markov',
  pythagorean_log5: 'Baseball Log5',
  combat_mma_boxing: 'Combat MMA / Boxing',
  cricket_format: 'Cricket Format Model',
}

interface FactorTile {
  label: string
  value: string
  sub?: string
  tone?: 'default' | 'positive' | 'warning'
}

function asNum(v: unknown): number | null {
  if (typeof v === 'boolean' || v == null) return null
  const n = Number(v)
  return Number.isFinite(n) ? n : null
}

function asRec(v: unknown): Record<string, unknown> | null {
  return v != null && typeof v === 'object' && !Array.isArray(v)
    ? (v as Record<string, unknown>)
    : null
}

function fmtSideFlag(h: unknown, a: unknown, homeName: string, awayName: string): string {
  const hb = Boolean(h)
  const ab = Boolean(a)
  if (hb && ab) return 'Both sides'
  if (hb) return homeName
  if (ab) return awayName
  return 'None'
}

function buildFactorTiles(match: Match): FactorTile[] {
  const sf = asRec(match.picklyEngine?.sport_factors)
  if (!sf) return []
  const tiles: FactorTile[] = []
  const homeShort = match.homeTeam || 'Home'
  const awayShort = match.awayTeam || 'Away'

  const td = asRec(sf.tennis_deep)
  if (td) {
    const hg = asNum(td.home_games_pct)
    const ag = asNum(td.away_games_pct)
    if (hg != null && ag != null) {
      tiles.push({ label: 'Games Won %', value: `${(hg * 100).toFixed(1)}% vs ${(ag * 100).toFixed(1)}%` })
    }
    const hm = asNum(td.home_game_margin_set)
    const am = asNum(td.away_game_margin_set)
    if (hm != null && am != null) {
      tiles.push({
        label: 'Game Margin / Set',
        value: `${hm >= 0 ? '+' : ''}${hm.toFixed(1)} vs ${am >= 0 ? '+' : ''}${am.toFixed(1)}`,
      })
    }
    const ht = asNum(td.home_tiebreak_rate)
    const at = asNum(td.away_tiebreak_rate)
    if (ht != null && at != null) {
      tiles.push({ label: 'Tiebreak Win %', value: `${(ht * 100).toFixed(0)}% vs ${(at * 100).toFixed(0)}%` })
    }
    const hdom = asNum(td.home_dominant_set_rate)
    const adom = asNum(td.away_dominant_set_rate)
    if (hdom != null && adom != null) {
      tiles.push({ label: 'Dominant Sets %', value: `${(hdom * 100).toFixed(0)}% vs ${(adom * 100).toFixed(0)}%` })
    }
    const hc = asNum(td.home_court_min_4d)
    const ac = asNum(td.away_court_min_4d)
    if (hc != null && ac != null && (hc > 0 || ac > 0)) {
      tiles.push({
        label: '4-Day Court Load',
        value: `${Math.round(hc)}m vs ${Math.round(ac)}m`,
        tone: Math.max(hc, ac) >= 240 ? 'warning' : 'default',
      })
    }
    const eg = asNum(td.expected_games)
    const el = asNum(td.expected_games_line)
    if (eg != null && el != null) {
      tiles.push({ label: 'Expected Games', value: `~${eg.toFixed(1)}`, sub: `Line ${el.toFixed(1)}` })
    }
  }

  const hd = asRec(sf.hockey_deep)
  if (hd) {
    tiles.push({
      label: '60-Min Reg Goals',
      value: hd.reg_scores_used ? 'Active' : 'Fallback',
      tone: hd.reg_scores_used ? 'positive' : 'default',
    })
    const b2b = fmtSideFlag(hd.b2b_home, hd.b2b_away, homeShort, awayShort)
    tiles.push({ label: 'Back-to-Back', value: b2b, tone: b2b !== 'None' ? 'warning' : 'default' })
    const ot = asNum(hd.ot_luck_diff)
    if (ot != null) {
      tiles.push({
        label: 'OT / SO Luck Diff',
        value: `${ot > 0 ? '+' : ''}${Math.round(ot)}`,
        sub: 'Home minus away',
      })
    }
    const sh = asNum(hd.sos_adj_home)
    const sa = asNum(hd.sos_adj_away)
    if (sh != null && sa != null) {
      tiles.push({ label: 'SOS Goal Factor', value: `${sh.toFixed(2)} vs ${sa.toFixed(2)}` })
    }
  }

  const bd = asRec(sf.basketball_deep)
  if (bd) {
    const b2b = fmtSideFlag(bd.b2b_home, bd.b2b_away, homeShort, awayShort)
    tiles.push({ label: 'Back-to-Back', value: b2b, tone: b2b !== 'None' ? 'warning' : 'default' })
    const rest = asNum(bd.rest_margin_shift)
    if (rest != null) {
      tiles.push({
        label: 'Fatigue Shift',
        value: `${rest > 0 ? '+' : ''}${rest.toFixed(1)} pts`,
        tone: Math.abs(rest) >= 1.2 ? 'warning' : 'default',
      })
    }
    const sosShift = asNum(bd.sos_margin_shift)
    if (sosShift != null) {
      tiles.push({
        label: 'SOS Margin Shift',
        value: `${sosShift > 0 ? '+' : ''}${sosShift.toFixed(1)} pts`,
      })
    }
  }

  const vd = asRec(sf.volleyball_deep)
  if (vd) {
    const hr = asNum(vd.home_rally_pts_pct)
    const ar = asNum(vd.away_rally_pts_pct)
    if (hr != null && ar != null) {
      tiles.push({ label: 'Rally Points Won %', value: `${(hr * 100).toFixed(1)}% vs ${(ar * 100).toFixed(1)}%` })
    }
    const five = fmtSideFlag(vd.home_five_set_recent, vd.away_five_set_recent, homeShort, awayShort)
    tiles.push({ label: 'Recent 5-Set Load', value: five, tone: five !== 'None' ? 'warning' : 'default' })
  }

  const hbd = asRec(sf.handball_deep)
  if (hbd) {
    const sm = asNum(hbd.sos_margin_shift)
    if (sm != null) {
      tiles.push({ label: 'SOS Margin Shift', value: `${sm > 0 ? '+' : ''}${sm.toFixed(2)} goals` })
    }
    const pdw = asNum(hbd.pace_draw_width)
    if (pdw != null) {
      tiles.push({ label: 'Pace Draw Width', value: pdw.toFixed(2) })
    }
  }

  const fd = asRec(sf.football_deep)
  if (fd) {
    const hc = asNum(fd.home_clean_sheet_rate)
    const ac = asNum(fd.away_clean_sheet_rate)
    if (hc != null && ac != null) {
      tiles.push({ label: 'Clean Sheet Rate', value: `${(hc * 100).toFixed(0)}% vs ${(ac * 100).toFixed(0)}%` })
    }
    const sh = asNum(fd.sos_adj_home)
    const sa = asNum(fd.sos_adj_away)
    if (sh != null && sa != null) {
      tiles.push({ label: 'SOS Goal Factor', value: `${sh.toFixed(2)} vs ${sa.toFixed(2)}` })
    }
  }

  const bad = asRec(sf.baseball_deep)
  if (bad) {
    const bp = asNum(bad.bullpen_adj)
    if (bp != null) {
      tiles.push({
        label: 'Bullpen Load Adj',
        value: `${bp > 0 ? '+' : ''}${(bp * 100).toFixed(1)}%`,
        tone: Math.abs(bp) >= 0.01 ? 'warning' : 'default',
      })
    }
    const sAdj = asNum(bad.sos_prob_adj)
    if (sAdj != null) {
      tiles.push({
        label: 'SOS Prob Adj',
        value: `${sAdj > 0 ? '+' : ''}${(sAdj * 100).toFixed(1)}%`,
      })
    }
  }

  const cd = asRec(sf.combat_deep)
  if (cd) {
    const ch = asRec(cd.home)
    const ca = asRec(cd.away)
    const method = typeof cd.expected_method === 'string' ? cd.expected_method : null
    const fp = asNum(cd.finish_prob_pct)
    if (method) {
      tiles.push({
        label: 'Expected Method',
        value: method,
        sub: fp != null ? `${fp.toFixed(0)}% finish chance` : undefined,
        tone: 'positive',
      })
    }
    const hko = asNum(ch?.ko_rate)
    const hsub = asNum(ch?.sub_rate)
    const ako = asNum(ca?.ko_rate)
    const asub = asNum(ca?.sub_rate)
    if (hko != null && hsub != null && ako != null && asub != null) {
      tiles.push({
        label: 'KO / Sub Rate',
        value: `${(hko * 100).toFixed(0)}%/${(hsub * 100).toFixed(0)}% vs ${(ako * 100).toFixed(0)}%/${(asub * 100).toFixed(0)}%`,
      })
    }
    const hChin = asNum(ch?.chin_pen) ?? 0
    const aChin = asNum(ca?.chin_pen) ?? 0
    if (hChin > 0 || aChin > 0) {
      tiles.push({
        label: 'Chin Fragility Alert',
        value: fmtSideFlag(hChin > 0, aChin > 0, homeShort, awayShort),
        tone: 'warning',
      })
    }
    const hl = asNum(ch?.layoff_days)
    const al = asNum(ca?.layoff_days)
    if (hl != null && al != null) {
      tiles.push({
        label: 'Layoff Days',
        value: `${Math.round(hl)}d vs ${Math.round(al)}d`,
        tone: Math.max(hl, al) > 365 || Math.min(hl, al) < 45 ? 'warning' : 'default',
      })
    }
    if (cd.title_or_long) {
      tiles.push({ label: 'Championship Cardio', value: '5-rd / Title', tone: 'positive' })
    }
  }

  const crd = asRec(sf.cricket_deep)
  if (crd) {
    if (typeof crd.format === 'string' && crd.format) {
      tiles.push({ label: 'Match Format', value: crd.format, tone: 'positive' })
    }
    const hr = asNum(crd.home_avg_runs)
    const ar = asNum(crd.away_avg_runs)
    if (hr != null && ar != null) {
      tiles.push({ label: 'Format Avg Runs', value: `${Math.round(hr)} vs ${Math.round(ar)}` })
    }
    const hd = asNum(crd.home_dominance)
    const ad = asNum(crd.away_dominance)
    if (hd != null && ad != null) {
      tiles.push({
        label: 'Dominance Index',
        value: `${hd >= 0 ? '+' : ''}${hd.toFixed(2)} vs ${ad >= 0 ? '+' : ''}${ad.toFixed(2)}`,
        sub: 'Wickets & runs margin',
      })
    }
    const ha = asNum(crd.home_adv)
    if (ha != null) {
      tiles.push({ label: 'Format Home Adv', value: `+${(ha * 100).toFixed(1)}%` })
    }
  }

  const md = asRec(sf.margin_deep)
  if (md) {
    const sm = asNum(md.sos_margin_shift)
    if (sm != null) {
      tiles.push({ label: 'SOS Margin Shift', value: `${sm > 0 ? '+' : ''}${sm.toFixed(2)} pts` })
    }
  }

  return tiles
}

export function SportFactorsCard({ match }: { match: Match }) {
  if (match.locked || !match.picklyEngine) return null

  const pe = match.picklyEngine
  const sosH = pe.sos?.home
  const sosA = pe.sos?.away
  const hp = asNum(sosH?.perf_elo)
  const ap = asNum(sosA?.perf_elo)
  const hn = asNum(sosH?.n)
  const an = asNum(sosA?.n)
  const ho = asNum(sosH?.avg_opp_elo)
  const ao = asNum(sosA?.avg_opp_elo)
  const hasSos =
    hp != null && ap != null && (hn == null || hn >= 2) && (an == null || an >= 2)

  const tiles = buildFactorTiles(match)
  if (!hasSos && tiles.length === 0) return null

  const modelKey = typeof pe.model === 'string' ? pe.model : ''
  const modelLabel = MODEL_LABELS[modelKey] ?? (modelKey ? modelKey.replace(/_/g, ' ') : '')
  const sosTotal = hasSos ? Math.max(1, hp! + ap!) : 2
  const homeBarPct = hasSos
    ? Math.max(18, Math.min(82, 50 + ((hp! - ap!) / Math.max(160, Math.abs(hp! - ap!) * 2.5)) * 32))
    : 50
  const eloDiff = hasSos ? hp! - ap! : 0
  const tougherTeam =
    ho != null && ao != null && Math.abs(ho - ao) >= 20
      ? ho > ao
        ? match.homeTeam
        : match.awayTeam
      : null

  return (
    <div className="min-w-0 rounded-xl border bg-card p-3 sm:p-4 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-sm font-medium">
          <FlaskConical className="h-4 w-4 text-indigo-500" />
          Sport-Specific Factors &amp; SOS
        </div>
        {modelLabel && (
          <Badge variant="outline" className="border-indigo-500/30 bg-indigo-500/10 text-[10px] font-semibold text-indigo-700 dark:text-indigo-300">
            {modelLabel}
          </Badge>
        )}
      </div>

      {hasSos && (
        <div className="rounded-lg border bg-muted/30 p-3 space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <span className="font-medium text-muted-foreground">Opponent-Adjusted Strength (SOS)</span>
            <Badge
              variant="secondary"
              className="tabular-nums text-[10px]"
            >
              {eloDiff >= 0 ? '+' : ''}{Math.round(eloDiff)} Elo {eloDiff >= 0 ? `(${match.homeTeam})` : `(${match.awayTeam})`}
            </Badge>
          </div>
          <div className="grid grid-cols-2 gap-3 text-xs tabular-nums">
            <div className="min-w-0">
              <p className="truncate font-semibold">{match.homeTeam}</p>
              <p className="text-sm font-bold">{hp!.toFixed(1)} Elo</p>
              {ho != null && (
                <p className="text-[10px] text-muted-foreground">Avg opp: {Math.round(ho)} Elo</p>
              )}
            </div>
            <div className="min-w-0 text-right">
              <p className="truncate font-semibold">{match.awayTeam}</p>
              <p className="text-sm font-bold">{ap!.toFixed(1)} Elo</p>
              {ao != null && (
                <p className="text-[10px] text-muted-foreground">Avg opp: {Math.round(ao)} Elo</p>
              )}
            </div>
          </div>
          <div className="flex h-2 w-full overflow-hidden rounded-full bg-muted" aria-label={`SOS split ${Math.round((hp! / sosTotal) * 100)}% vs ${Math.round((ap! / sosTotal) * 100)}%`}>
            <div className="bg-emerald-500 transition-all" style={{ width: `${homeBarPct}%` }} />
            <div className="bg-rose-500 transition-all" style={{ width: `${100 - homeBarPct}%` }} />
          </div>
          {tougherTeam && (
            <p className="text-[10px] text-muted-foreground">
              Tougher recent schedule: <span className="font-medium text-foreground">{tougherTeam}</span>
            </p>
          )}
        </div>
      )}

      {tiles.length > 0 && (
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-4">
          {tiles.map((t) => (
            <div
              key={t.label}
              className={cn(
                'min-w-0 rounded-lg border p-2.5 text-center',
                t.tone === 'warning'
                  ? 'border-amber-500/35 bg-amber-500/10'
                  : t.tone === 'positive'
                    ? 'border-emerald-500/30 bg-emerald-500/10'
                    : 'bg-muted/35',
              )}
            >
              <p className="flex items-center justify-center gap-1 text-[10px] text-muted-foreground">
                {t.tone === 'warning' && <ShieldAlert className="h-3 w-3 shrink-0 text-amber-500" />}
                <span className="truncate">{t.label}</span>
              </p>
              <p className="mt-0.5 truncate text-xs font-bold tabular-nums sm:text-sm" title={t.value}>
                {t.value}
              </p>
              {t.sub && <p className="text-[10px] text-muted-foreground">{t.sub}</p>}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
