#!/usr/bin/env python3
"""PicklyPro Continuous Self-Learning Engine (pure Python stdlib).

Learns and validates per-sport mathematical parameters with strict chronological
walk-forward splits (zero lookahead leakage):
  - Module A: Elo (K, home_adv, draw_share) and core statistical parameters
              (Poisson Dixon-Coles, Gaussian margin, Set Markov, Pythagorean)
              on outputs/result_store.json (264k+ settled matches).
  - Module B: SofaScore Fan Vote temperature, simplex ensemble weights, and
              final probability temperature on results/matches_*_{forebet,pickly}.json
              joined with result_store.json + forebet_settled.json (42k+ matches).
  - Module C: Champion-Challenger promotion gate (--promote) that updates
              outputs/pickly_learned_params.json ONLY when out-of-sample test
              Log-Loss strictly improves over the current champion (or default).

Usage:
    python pickly_self_learn.py --promote
    python pickly_self_learn.py --sports football,tennis,basketball
"""
from __future__ import annotations

import argparse
import glob
import json
import math
import os
import re
from collections import defaultdict, deque
from datetime import datetime, timezone
from typing import Any, Deque, Dict, List, Optional, Tuple

import elo_ratings as er
import pickly_prediction_engine as ppe

OUTCOMES = ('home', 'draw', 'away')
TWO_WAY_SPORTS = frozenset({
    'tennis', 'basketball', 'volleyball', 'baseball', 'table_tennis',
    'mma', 'boxing', 'cricket',
})
SUPPORTED_SPORTS = (
    'football', 'tennis', 'basketball', 'hockey',
    'volleyball', 'handball', 'table_tennis', 'baseball', 'rugby',
    'mma', 'boxing', 'cricket',
)

POISSON_SPORTS = frozenset({'football', 'hockey'})
GAUSSIAN_SPORTS = frozenset({'basketball', 'handball', 'rugby'})
SET_SPORTS = frozenset({'tennis', 'volleyball', 'table_tennis'})
COMBAT_SPORTS = frozenset({'mma', 'boxing'})
WINRATE_CORE_SPORTS = frozenset({'mma', 'boxing', 'cricket'})

MAX_SOFASCORE_WEIGHT = 0.10
MIN_FINAL_TEMP = 0.95

DEFAULT_PRIOR_WEIGHTS: Dict[str, Dict[str, float]] = {
    'default': {
        'market': 0.32,
        'stat_model': 0.19,
        'season_form': 0.11,
        'form10': 0.07,
        'standings': 0.06,
        'h2h': 0.05,
        'elo': 0.08,
        'sos': 0.06,
        'sofascore': 0.03,
        'sofascore_rating': 0.03,
    },
    'tennis': {
        'market': 0.32,
        'stat_model': 0.18,
        'sos': 0.14,
        'season_form': 0.08,
        'form10': 0.07,
        'h2h': 0.06,
        'elo': 0.08,
        'sofascore': 0.03,
        'sofascore_rating': 0.04,
    },
    'baseball': {
        'market': 0.41,
        'stat_model': 0.17,
        'sos': 0.06,
        'season_form': 0.11,
        'standings': 0.08,
        'elo': 0.09,
        'h2h': 0.05,
        'sofascore': 0.03,
    },
    'mma': {
        'market': 0.36,
        'stat_model': 0.22,
        'sos': 0.18,
        'form10': 0.08,
        'elo': 0.08,
        'h2h': 0.05,
        'sofascore': 0.03,
    },
    'boxing': {
        'market': 0.36,
        'stat_model': 0.22,
        'sos': 0.18,
        'form10': 0.08,
        'elo': 0.08,
        'h2h': 0.05,
        'sofascore': 0.03,
    },
    'cricket': {
        'market': 0.36,
        'stat_model': 0.20,
        'sos': 0.12,
        'season_form': 0.09,
        'form10': 0.08,
        'elo': 0.07,
        'h2h': 0.05,
        'sofascore': 0.03,
    },
}


# ---------------------------------------------------------------------------
# Helpers & Metrics
# ---------------------------------------------------------------------------

def _norm(s: Any) -> str:
    return ' '.join(re.findall(r'[a-z0-9]+', str(s or '').lower()))


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def _norm_p(ph: float, pd: float, pa: float, two_way: bool) -> Tuple[float, float, float]:
    ph = max(1e-5, ph)
    pa = max(1e-5, pa)
    pd = 0.0 if two_way else max(1e-5, pd)
    tot = ph + pd + pa
    return ph / tot, pd / tot, pa / tot


def _project_2way(p: Tuple[float, float, float]) -> Tuple[float, float, float]:
    """Project a 3-way (1/X/2) probability triplet into 2-way (home/away) OT/SO space."""
    return _norm_p(p[0] + 0.5 * p[1], 0.0, p[2] + 0.5 * p[1], True)


def _temp_scale(p: Tuple[float, float, float], temp: float, two_way: bool) -> Tuple[float, float, float]:
    t = max(0.25, min(6.0, float(temp or 1.0)))
    if abs(t - 1.0) < 1e-4:
        return _norm_p(p[0], p[1], p[2], two_way)
    inv_t = 1.0 / t
    return _norm_p(
        max(1e-6, p[0]) ** inv_t,
        0.0 if two_way else (max(1e-6, p[1]) ** inv_t),
        max(1e-6, p[2]) ** inv_t,
        two_way,
    )


def _poisson_probs(lh: float, la: float, rho: float, max_g: int = 8) -> Tuple[float, float, float]:
    pmf_h = [ppe._poisson_pmf(lh, i) for i in range(max_g + 1)]
    pmf_a = [ppe._poisson_pmf(la, j) for j in range(max_g + 1)]
    ph = pd = pa = 0.0
    for i in range(max_g + 1):
        for j in range(max_g + 1):
            p = pmf_h[i] * pmf_a[j] * ppe._dixon_coles_tau(i, j, lh, la, rho)
            if i > j:
                ph += p
            elif i == j:
                pd += p
            else:
                pa += p
    return _norm_p(ph, pd, pa, False)


def _metrics(probs_list: List[Tuple[float, float, float]], targets: List[int],
             odds_list: Optional[List[Optional[Tuple[float, float, float]]]] = None) -> Dict[str, Any]:
    n = len(targets)
    if n == 0:
        return {'n': 0, 'log_loss': None, 'brier': None, 'accuracy': None, 'ece': None, 'roi': None, 'bets': 0}
    ll = br = 0.0
    hits = 0
    bins: List[List[Tuple[float, float]]] = [[] for _ in range(10)]
    bets = 0
    pnl = 0.0
    for i, (p, t) in enumerate(zip(probs_list, targets)):
        pt = max(1e-6, min(1.0, p[t]))
        ll += -math.log(pt)
        br += (p[0] - (1.0 if t == 0 else 0.0)) ** 2 + (p[1] - (1.0 if t == 1 else 0.0)) ** 2 + (p[2] - (1.0 if t == 2 else 0.0)) ** 2
        pred_idx = 0 if (p[0] >= p[1] and p[0] >= p[2]) else (1 if p[1] >= p[2] else 2)
        if pred_idx == t:
            hits += 1
        conf = p[pred_idx]
        b = min(9, int(conf * 10.0))
        bins[b].append((conf, 1.0 if pred_idx == t else 0.0))
        if odds_list is not None:
            o = odds_list[i]
            if o is not None and o[pred_idx] and o[pred_idx] > 1.01:
                ev = conf * o[pred_idx] - 1.0
                if ev >= 0.02:
                    bets += 1
                    pnl += (o[pred_idx] - 1.0) if pred_idx == t else -1.0
    ece = sum((len(b) / n) * abs(sum(c for c, _ in b) / len(b) - sum(y for _, y in b) / len(b)) for b in bins if b)
    return {
        'n': n,
        'log_loss': round(ll / n, 5),
        'brier': round(br / n, 5),
        'accuracy': round(hits / n, 4),
        'ece': round(ece, 4),
        'bets': bets,
        'roi': round(pnl / bets, 4) if bets else 0.0,
    }


def _chronological_split(rows: List[Dict[str, Any]], train_frac: float = 0.75) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], str]:
    """Split strictly by date so no future match ever leaks into training."""
    ordered = sorted(rows, key=lambda r: (r['date'], r.get('home', ''), r.get('away', '')))
    if len(ordered) < 2:
        return ordered, [], ''
    split_idx = max(1, min(len(ordered) - 1, int(len(ordered) * train_frac)))
    cutoff = ordered[split_idx]['date']
    train = [r for r in ordered if r['date'] < cutoff]
    test = [r for r in ordered if r['date'] >= cutoff]
    if not train or not test:
        return ordered[:split_idx], ordered[split_idx:], ordered[split_idx]['date']
    return train, test, cutoff


def _form_pts(seq: Any) -> Optional[float]:
    if not seq or not isinstance(seq, list):
        return None
    tab = {'W': 1.0, 'D': 0.45, 'L': 0.0}
    vals = [tab.get(str(x).upper()[:1]) for x in seq]
    vals = [v for v in vals if v is not None]
    if not vals:
        return None
    return sum(vals) / len(vals)


# ---------------------------------------------------------------------------
# Data Loading
# ---------------------------------------------------------------------------

def load_result_store(path: str) -> Tuple[Dict[str, List[Dict[str, Any]]], Dict[str, Dict[str, Any]], Dict[Tuple[str, str, str, str], Dict[str, Any]]]:
    """Load result_store.json grouped chronologically by sport + lookup indexes."""
    by_sport: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    by_url: Dict[str, Dict[str, Any]] = {}
    by_key: Dict[Tuple[str, str, str, str], Dict[str, Any]] = {}
    if not os.path.isfile(path):
        return by_sport, by_url, by_key
    raw = json.load(open(path, encoding='utf-8'))
    for url, v in raw.items():
        if not isinstance(v, dict) or v.get('status') != 'finished':
            continue
        sp = str(v.get('sport') or '').lower()
        if sp not in SUPPORTED_SPORTS:
            continue
        w = v.get('winner')
        if w not in OUTCOMES:
            continue
        sh, sa = v.get('score_home'), v.get('score_away')
        if sh is None or sa is None:
            if sp in COMBAT_SPORTS and w in ('home', 'away'):
                sh_f, sa_f = (1.0, 0.0) if w == 'home' else (0.0, 1.0)
            else:
                continue
        else:
            try:
                sh_f, sa_f = float(sh), float(sa)
            except (TypeError, ValueError):
                continue
            if sh_f < 0 or sa_f < 0:
                continue
        d = str(v.get('date') or v.get('match_date') or v.get('checked_at') or '')[:10]
        h = str(v.get('home_team') or '').strip()
        a = str(v.get('away_team') or '').strip()
        if not d or not h or not a:
            continue
        if sp in TWO_WAY_SPORTS and w == 'draw':
            continue
        rec = {
            'date': d, 'sport': sp, 'home': h, 'away': a,
            'hk': _norm(h), 'ak': _norm(a),
            'sh': sh_f, 'sa': sa_f, 'winner': w,
        }
        by_sport[sp].append(rec)
        by_url[url] = rec
        by_key[(d, sp, rec['hk'], rec['ak'])] = rec
    for sp in by_sport:
        by_sport[sp].sort(key=lambda r: (r['date'], r['hk'], r['ak']))
    return by_sport, by_url, by_key


def _build_rolling_snapshots(games: List[Dict[str, Any]], two_way: bool) -> List[Dict[str, Any]]:
    """Single chronological pass attaching strictly pre-match rolling team histories."""
    last10_gf: Dict[str, Deque[float]] = defaultdict(lambda: deque(maxlen=10))
    last10_ga: Dict[str, Deque[float]] = defaultdict(lambda: deque(maxlen=10))
    last10_pts: Dict[str, Deque[float]] = defaultdict(lambda: deque(maxlen=10))
    season_gf: Dict[str, Deque[float]] = defaultdict(lambda: deque(maxlen=35))
    season_ga: Dict[str, Deque[float]] = defaultdict(lambda: deque(maxlen=35))
    season_pts: Dict[str, Deque[float]] = defaultdict(lambda: deque(maxlen=35))
    venue_gf: Dict[Tuple[str, bool], Deque[float]] = defaultdict(lambda: deque(maxlen=10))
    venue_ga: Dict[Tuple[str, bool], Deque[float]] = defaultdict(lambda: deque(maxlen=10))
    h2h_hist: Dict[Tuple[str, str], Deque[int]] = defaultdict(lambda: deque(maxlen=10))

    snaps: List[Dict[str, Any]] = []
    for g in games:
        hk, ak = g['hk'], g['ak']
        h_n10, a_n10 = len(last10_gf[hk]), len(last10_gf[ak])
        h_nse, a_nse = len(season_gf[hk]), len(season_gf[ak])
        h_vn, a_vn = len(venue_gf[(hk, True)]), len(venue_gf[(ak, False)])
        pair = (hk, ak) if hk <= ak else (ak, hk)
        hh = list(h2h_hist[pair])
        hh_hw = sum(1 for x in hh if (x == 0 and hk <= ak) or (x == 2 and hk > ak))
        hh_aw = sum(1 for x in hh if (x == 2 and hk <= ak) or (x == 0 and hk > ak))
        hh_dr = sum(1 for x in hh if x == 1)

        snaps.append({
            **g,
            'h_n10': h_n10, 'a_n10': a_n10,
            'h_gf10': (sum(last10_gf[hk]) / h_n10) if h_n10 else None,
            'h_ga10': (sum(last10_ga[hk]) / h_n10) if h_n10 else None,
            'h_wr10': (sum(last10_pts[hk]) / h_n10) if h_n10 else None,
            'a_gf10': (sum(last10_gf[ak]) / a_n10) if a_n10 else None,
            'a_ga10': (sum(last10_ga[ak]) / a_n10) if a_n10 else None,
            'a_wr10': (sum(last10_pts[ak]) / a_n10) if a_n10 else None,
            'h_nse': h_nse, 'a_nse': a_nse,
            'h_gfse': (sum(season_gf[hk]) / h_nse) if h_nse else None,
            'h_gase': (sum(season_ga[hk]) / h_nse) if h_nse else None,
            'h_wrse': (sum(season_pts[hk]) / h_nse) if h_nse else None,
            'a_gfse': (sum(season_gf[ak]) / a_nse) if a_nse else None,
            'a_gase': (sum(season_ga[ak]) / a_nse) if a_nse else None,
            'a_wrse': (sum(season_pts[ak]) / a_nse) if a_nse else None,
            'h_v_n': h_vn, 'a_v_n': a_vn,
            'h_v_gf': (sum(venue_gf[(hk, True)]) / h_vn) if h_vn else None,
            'h_v_ga': (sum(venue_ga[(hk, True)]) / h_vn) if h_vn else None,
            'a_v_gf': (sum(venue_gf[(ak, False)]) / a_vn) if a_vn else None,
            'a_v_ga': (sum(venue_ga[(ak, False)]) / a_vn) if a_vn else None,
            'h2h_n': len(hh), 'h2h_hw': hh_hw, 'h2h_aw': hh_aw, 'h2h_dr': hh_dr,
        })

        # Update histories AFTER recording the pre-match snapshot
        sh, sa, w = g['sh'], g['sa'], g['winner']
        hp = 1.0 if w == 'home' else (0.0 if w == 'away' else (0.45 if not two_way else 0.5))
        ap = 1.0 if w == 'away' else (0.0 if w == 'home' else (0.45 if not two_way else 0.5))
        last10_gf[hk].append(sh); last10_ga[hk].append(sa); last10_pts[hk].append(hp)
        last10_gf[ak].append(sa); last10_ga[ak].append(sh); last10_pts[ak].append(ap)
        season_gf[hk].append(sh); season_ga[hk].append(sa); season_pts[hk].append(hp)
        season_gf[ak].append(sa); season_ga[ak].append(sh); season_pts[ak].append(ap)
        venue_gf[(hk, True)].append(sh); venue_ga[(hk, True)].append(sa)
        venue_gf[(ak, False)].append(sa); venue_ga[(ak, False)].append(sh)
        res_code = 0 if w == 'home' else (2 if w == 'away' else 1)
        if hk <= ak:
            h2h_hist[pair].append(res_code)
        else:
            h2h_hist[pair].append(2 - res_code)
    return snaps


# ---------------------------------------------------------------------------
# Module A: Elo & Core Statistical Optimization
# ---------------------------------------------------------------------------

def _encode_elo_games(
    games: List[Dict[str, Any]], cutoff: str, two_way: bool
) -> Tuple[int, List[Tuple[int, int, int, float, bool]]]:
    """Encode games to compact integer tuples for fast exact Elo grid search."""
    team_ids: Dict[str, int] = {}
    encoded: List[Tuple[int, int, int, float, bool]] = []
    for g in games:
        w = g['winner']
        t = 0 if w == 'home' else (1 if w == 'draw' else 2)
        if two_way and t == 1:
            continue
        hk, ak = g['hk'], g['ak']
        hi = team_ids.get(hk)
        if hi is None:
            hi = len(team_ids)
            team_ids[hk] = hi
        ai = team_ids.get(ak)
        if ai is None:
            ai = len(team_ids)
            team_ids[ak] = ai
        actual = 1.0 if t == 0 else (0.0 if t == 2 else 0.5)
        encoded.append((hi, ai, t, actual, g['date'] < cutoff))
    return len(team_ids), encoded


def _eval_elo_indexed(
    n_teams: int,
    encoded: List[Tuple[int, int, int, float, bool]],
    k: float,
    ha: float,
    ds: float,
    two_way: bool,
) -> Tuple[float, float]:
    ratings = [1500.0] * n_teams
    played = [0] * n_teams
    tr_ll = te_ll = 0.0
    tr_n = te_n = 0
    _log = math.log
    _exp = math.exp
    ln10_400 = -math.log(10.0) / 400.0
    use_ds = 0.0 if two_way else ds
    for hi, ai, t, actual, is_tr in encoded:
        rh = ratings[hi]
        ra = ratings[ai]
        p_raw = 1.0 / (1.0 + _exp(ln10_400 * (rh - ra + ha)))
        if played[hi] >= 3 and played[ai] >= 3:
            if use_ds <= 0.0:
                pt = p_raw if t == 0 else (1.0 - p_raw if t == 2 else 1e-6)
            else:
                closeness = 1.0 - abs(p_raw - 0.5) * 2.0
                p_draw = use_ds * closeness
                if t == 1:
                    pt = p_draw
                elif t == 0:
                    pt = p_raw * (1.0 - p_draw)
                else:
                    pt = (1.0 - p_raw) * (1.0 - p_draw)
            loss = -_log(pt if pt > 1e-6 else 1e-6)
            if is_tr:
                tr_ll += loss
                tr_n += 1
            else:
                te_ll += loss
                te_n += 1
        delta = k * (actual - p_raw)
        ratings[hi] = rh + delta
        ratings[ai] = ra - delta
        played[hi] += 1
        played[ai] += 1
    return (tr_ll / tr_n if tr_n else 9.9), (te_ll / te_n if te_n else 9.9)


def _eval_elo(games: List[Dict[str, Any]], cutoff: str, k: float, ha: float, ds: float, two_way: bool) -> Tuple[float, float]:
    n_teams, encoded = _encode_elo_games(games, cutoff, two_way)
    return _eval_elo_indexed(n_teams, encoded, k, ha, ds, two_way)


def optimize_elo(games: List[Dict[str, Any]], cutoff: str, sport: str, two_way: bool, has_draws_in_data: bool) -> Dict[str, Any]:
    use_two_way = two_way or (not has_draws_in_data)
    ha_grid = [0.0] if sport in ('tennis', 'table_tennis', 'mma', 'boxing') else ([0.0, 20.0, 40.0, 60.0, 80.0])
    ds_grid = [0.0] if use_two_way else [0.12, 0.18, 0.24, 0.28]
    if sport == 'handball' and not use_two_way:
        ds_grid = [0.05, 0.08, 0.11, 0.14]
    k_grid = [12.0, 18.0, 24.0, 32.0, 40.0]

    n_teams, encoded = _encode_elo_games(games, cutoff, use_two_way)
    # Coordinate refinement + local neighborhood check: mathematically grounded & ~5x faster than 100 full passes
    best_k, best_ha = 24.0, (0.0 if sport in ('tennis', 'table_tennis', 'mma', 'boxing') else 40.0)
    best_ds = 0.0 if use_two_way else ds_grid[len(ds_grid) // 2]
    best_tr, best_te = _eval_elo_indexed(n_teams, encoded, best_k, best_ha, best_ds, use_two_way)
    for _ in range(2):
        for k in k_grid:
            tr_ll, te_ll = _eval_elo_indexed(n_teams, encoded, k, best_ha, best_ds, use_two_way)
            if tr_ll < best_tr:
                best_tr, best_te, best_k = tr_ll, te_ll, k
        for ha in ha_grid:
            tr_ll, te_ll = _eval_elo_indexed(n_teams, encoded, best_k, ha, best_ds, use_two_way)
            if tr_ll < best_tr:
                best_tr, best_te, best_ha = tr_ll, te_ll, ha
        for ds in ds_grid:
            tr_ll, te_ll = _eval_elo_indexed(n_teams, encoded, best_k, best_ha, ds, use_two_way)
            if tr_ll < best_tr:
                best_tr, best_te, best_ds = tr_ll, te_ll, ds
    best = (best_tr, best_te, best_k, best_ha, best_ds)
    out = {
        'k_factor': best[2],
        'home_adv': best[3],
        'draw_share': best[4] if has_draws_in_data else (0.20 if sport == 'hockey' else (0.25 if sport == 'football' else (0.08 if sport == 'handball' else 0.0))),
        'train_log_loss': round(best[0], 5),
        'test_log_loss': round(best[1], 5),
        'data_two_way': use_two_way,
    }
    return out


def _core_predict_snap(sport: str, s: Dict[str, Any], cfg: Dict[str, float], use_two_way: bool) -> Tuple[float, float, float]:
    m0 = cfg.get('m0', 5.0)
    sb = cfg.get('season_blend', 0.45)

    def _rate(gf10, n10, gfse, nse, vgf, vn, prior):
        num = den = 0.0
        if gfse is not None and nse > 0:
            w = sb * min(1.0, nse / 12.0)
            num += w * gfse; den += w
        if gf10 is not None and n10 > 0:
            w = (1.0 - sb) * 0.70 * min(1.0, n10 / 6.0)
            num += w * gf10; den += w
        if vgf is not None and vn > 0:
            w = (1.0 - sb) * 0.30 * min(1.0, vn / 4.0)
            num += w * vgf; den += w
        if den <= 0:
            return prior
        eff_n = min(18.0, nse * 0.45 + n10 * 0.55 + vn * 0.30)
        return (num / den * eff_n + prior * m0) / (eff_n + m0)

    if sport in POISSON_SPORTS:
        bh = cfg.get('base_home', 1.48 if sport == 'football' else 2.95)
        ba = cfg.get('base_away', 1.15 if sport == 'football' else 2.55)
        avg = max(0.2, (bh + ba) / 2.0)
        rho = cfg.get('rho_dc', -0.08 if sport == 'football' else -0.02)

        def _rel(gf10, n10, gfse, nse, vgf, vn, vn_base):
            vb = max(0.2, vn_base)
            num = den = 0.0
            if gfse is not None and nse > 0:
                w = sb * min(1.0, nse / 12.0)
                num += w * (gfse / avg); den += w
            if gf10 is not None and n10 > 0:
                w = (1.0 - sb) * 0.70 * min(1.0, n10 / 6.0)
                num += w * (gf10 / avg); den += w
            if vgf is not None and vn > 0:
                w = (1.0 - sb) * 0.30 * min(1.0, vn / 4.0)
                num += w * (vgf / vb); den += w
            if den <= 0:
                return 1.0
            eff_n = min(18.0, nse * 0.45 + n10 * 0.55 + vn * 0.30)
            return ((num / den) * eff_n + 1.0 * m0) / (eff_n + m0)

        h_att = _rel(s['h_gf10'], s['h_n10'], s['h_gfse'], s['h_nse'], s['h_v_gf'], s['h_v_n'], bh)
        h_def = _rel(s['h_ga10'], s['h_n10'], s['h_gase'], s['h_nse'], s['h_v_ga'], s['h_v_n'], ba)
        a_att = _rel(s['a_gf10'], s['a_n10'], s['a_gfse'], s['a_nse'], s['a_v_gf'], s['a_v_n'], ba)
        a_def = _rel(s['a_ga10'], s['a_n10'], s['a_gase'], s['a_nse'], s['a_v_ga'], s['a_v_n'], bh)
        lh = _clamp(bh * h_att * a_def, 0.25, 6.5 if sport == 'football' else 8.0)
        la = _clamp(ba * a_att * h_def, 0.20, 6.5 if sport == 'football' else 8.0)
        ph, pd, pa = _poisson_probs(lh, la, rho, max_g=8 if sport == 'football' else 10)
        if use_two_way:
            return _norm_p(ph + 0.5 * pd, 0.0, pa + 0.5 * pd, True)
        return ph, pd, pa

    if sport in GAUSSIAN_SPORTS:
        base_pts = cfg.get('base_pts', 82.0 if sport == 'basketball' else (28.5 if sport == 'handball' else 23.5))
        ha = cfg.get('home_adv', 3.0 if sport == 'basketball' else (1.6 if sport == 'handball' else 3.5))
        sigma = max(1.0, cfg.get('sigma', 12.0 if sport == 'basketball' else (5.2 if sport == 'handball' else 13.5)))
        dw = cfg.get('draw_width', 0.5)
        h_att = _rate(s['h_gf10'], s['h_n10'], s['h_gfse'], s['h_nse'], s['h_v_gf'], s['h_v_n'], base_pts)
        h_def = _rate(s['h_ga10'], s['h_n10'], s['h_gase'], s['h_nse'], s['h_v_ga'], s['h_v_n'], base_pts)
        a_att = _rate(s['a_gf10'], s['a_n10'], s['a_gfse'], s['a_nse'], s['a_v_gf'], s['a_v_n'], base_pts)
        a_def = _rate(s['a_ga10'], s['a_n10'], s['a_gase'], s['a_nse'], s['a_v_ga'], s['a_v_n'], base_pts)
        margin = ((h_att + a_def) / 2.0 + ha / 2.0) - ((a_att + h_def) / 2.0 - ha / 2.0)
        if use_two_way:
            ph = ppe._norm_cdf(margin / sigma)
            return _norm_p(ph, 0.0, 1.0 - ph, True)
        pa = ppe._norm_cdf((-dw - margin) / sigma)
        ph = 1.0 - ppe._norm_cdf((dw - margin) / sigma)
        pd = max(0.01, 1.0 - ph - pa)
        return _norm_p(ph, pd, pa, False)

    if sport in SET_SPORTS:
        sets_to_win = 3 if sport in ('volleyball', 'table_tennis') else 2
        sr_w = cfg.get('sr_weight', 0.45)
        ha = cfg.get('home_adv', 0.05 if sport == 'volleyball' else 0.0)
        scale = cfg.get('set_scale', 0.62)

        def _s_str(wr10, n10, wrse, nse, gfse, gase):
            wr = _rate(wr10, n10, wrse, nse, None, 0, 0.5)
            sr = (gfse / (gfse + gase)) if (gfse is not None and gase is not None and gfse + gase > 0) else wr
            return (1.0 - sr_w) * wr + sr_w * sr

        diff = _s_str(s['h_wr10'], s['h_n10'], s['h_wrse'], s['h_nse'], s['h_gfse'], s['h_gase']) \
             - _s_str(s['a_wr10'], s['a_n10'], s['a_wrse'], s['a_nse'], s['a_gfse'], s['a_gase']) + ha
        p_set = _clamp(0.5 + diff * scale, 0.18, 0.82)
        ph, _ = ppe._bo_n_dist(p_set, sets_to_win)
        return _norm_p(ph, 0.0, 1.0 - ph, True)

    if sport in WINRATE_CORE_SPORTS:
        wr_scale = cfg.get('wr_scale', 0.65)
        ha = 0.0 if sport in COMBAT_SPORTS else cfg.get('home_adv', 0.025)
        h_wr = _rate(s['h_wr10'], s['h_n10'], s['h_wrse'], s['h_nse'], None, 0, 0.5)
        a_wr = _rate(s['a_wr10'], s['a_n10'], s['a_wrse'], s['a_nse'], None, 0, 0.5)
        ph = _clamp(0.5 + (h_wr - a_wr) * wr_scale + ha, 0.15, 0.85)
        return _norm_p(ph, 0.0, 1.0 - ph, True)

    # Pythagorean baseball
    exp = cfg.get('pyth_exp', 1.83)
    ha = cfg.get('home_adv', 0.03)
    h_rs = max(0.5, _rate(s['h_gf10'], s['h_n10'], s['h_gfse'], s['h_nse'], s['h_v_gf'], s['h_v_n'], 4.5))
    h_ra = max(0.5, _rate(s['h_ga10'], s['h_n10'], s['h_gase'], s['h_nse'], s['h_v_ga'], s['h_v_n'], 4.5))
    a_rs = max(0.5, _rate(s['a_gf10'], s['a_n10'], s['a_gfse'], s['a_nse'], s['a_v_gf'], s['a_v_n'], 4.5))
    a_ra = max(0.5, _rate(s['a_ga10'], s['a_n10'], s['a_gase'], s['a_nse'], s['a_v_ga'], s['a_v_n'], 4.5))
    sh = (h_rs ** exp) / (h_rs ** exp + h_ra ** exp)
    sa = (a_rs ** exp) / (a_rs ** exp + a_ra ** exp)
    denom = sh * (1.0 - sa) + sa * (1.0 - sh)
    ph = _clamp(((sh * (1.0 - sa)) / denom if denom > 0 else 0.5) + ha, 0.15, 0.85)
    return _norm_p(ph, 0.0, 1.0 - ph, True)


def optimize_core(sport: str, snaps: List[Dict[str, Any]], cutoff: str, two_way: bool, has_draws: bool) -> Dict[str, Any]:
    use_two_way = two_way or (not has_draws)
    train_s = [s for s in snaps if s['date'] < cutoff and s['h_n10'] >= 3 and s['a_n10'] >= 3]
    test_s = [s for s in snaps if s['date'] >= cutoff and s['h_n10'] >= 3 and s['a_n10'] >= 3]
    if len(train_s) < 100 or len(test_s) < 50:
        return {}
    # Subsample deterministically if huge so optimization stays fast
    if len(train_s) > 12000:
        step = max(1, len(train_s) // 12000)
        train_s = train_s[::step]
    if len(test_s) > 6000:
        step = max(1, len(test_s) // 6000)
        test_s = test_s[::step]

    def _ll(rows, cfg):
        tot = 0.0
        for s in rows:
            t = 0 if s['winner'] == 'home' else (1 if s['winner'] == 'draw' else 2)
            p = _core_predict_snap(sport, s, cfg, use_two_way)
            tot += -math.log(max(1e-6, p[t]))
        return tot / len(rows)

    cfg: Dict[str, float] = {}
    if sport in POISSON_SPORTS:
        bh = round(sum(s['sh'] for s in train_s) / len(train_s), 3)
        ba = round(sum(s['sa'] for s in train_s) / len(train_s), 3)
        cfg = {'base_home': bh, 'base_away': ba, 'rho_dc': -0.08 if sport == 'football' else -0.02, 'm0': 5.0, 'season_blend': 0.45}
        grid = [('rho_dc', [-0.14, -0.08, -0.04, 0.0, 0.04]),
                ('m0', [4.0, 7.0, 11.0, 16.0]),
                ('season_blend', [0.25, 0.45, 0.65, 0.80])]
    elif sport in GAUSSIAN_SPORTS:
        avg_pts = round(sum((s['sh'] + s['sa']) / 2.0 for s in train_s) / len(train_s), 2)
        margins = [s['sh'] - s['sa'] for s in train_s]
        emp_ha = round(sum(margins) / len(margins), 2)
        mean_m = sum(margins) / len(margins)
        emp_sig = round(math.sqrt(max(1.0, sum((x - mean_m) ** 2 for x in margins) / len(margins))), 2)
        cfg = {'base_pts': avg_pts, 'home_adv': emp_ha, 'sigma': emp_sig, 'draw_width': 0.5, 'm0': 5.0, 'season_blend': 0.45}
        grid = [('sigma', [round(emp_sig * f, 2) for f in (0.85, 1.0, 1.15, 1.30)]),
                ('home_adv', [round(emp_ha * f, 2) for f in (0.5, 0.8, 1.0, 1.2)]),
                ('m0', [4.0, 8.0, 14.0]),
                ('season_blend', [0.25, 0.45, 0.65])]
        if not use_two_way:
            grid.append(('draw_width', [0.5, 0.8, 1.1, 1.4]))
    elif sport in SET_SPORTS:
        cfg = {'sr_weight': 0.45, 'set_scale': 0.60, 'home_adv': 0.04 if sport == 'volleyball' else 0.0, 'm0': 5.0, 'season_blend': 0.45}
        grid = [('set_scale', [0.25, 0.35, 0.45, 0.55, 0.65]),
                ('sr_weight', [0.20, 0.40, 0.60, 0.80]),
                ('m0', [4.0, 8.0, 14.0]),
                ('season_blend', [0.25, 0.45, 0.65])]
        if sport == 'volleyball':
            grid.append(('home_adv', [0.0, 0.03, 0.06, 0.09]))
    elif sport in WINRATE_CORE_SPORTS:
        cfg = {
            'wr_scale': 0.65,
            'home_adv': 0.0 if sport in COMBAT_SPORTS else 0.025,
            'm0': 6.0,
            'season_blend': 0.50,
        }
        grid = [
            ('wr_scale', [0.45, 0.65, 0.85]),
            ('m0', [4.0, 8.0, 12.0]),
            ('season_blend', [0.25, 0.50, 0.75]),
        ]
        if sport not in COMBAT_SPORTS:
            grid.append(('home_adv', [0.0, 0.025, 0.05]))
    else:
        cfg = {'pyth_exp': 1.83, 'home_adv': 0.03, 'm0': 6.0, 'season_blend': 0.50}
        grid = [('pyth_exp', [1.4, 1.83, 2.2]),
                ('home_adv', [0.0, 0.025, 0.045]),
                ('m0', [5.0, 10.0, 18.0]),
                ('season_blend', [0.35, 0.55, 0.75])]

    best_ll = _ll(train_s, cfg)
    for key, vals in grid:
        best_v = cfg[key]
        for v in vals:
            cand = dict(cfg); cand[key] = v
            ll = _ll(train_s, cand)
            if ll < best_ll:
                best_ll = ll
                best_v = v
        cfg[key] = best_v

    test_ll = _ll(test_s, cfg)
    return {**cfg, 'train_log_loss': round(best_ll, 5), 'test_log_loss': round(test_ll, 5), 'test_n': len(test_s)}


# ---------------------------------------------------------------------------
# Module B: Ensemble Weights & Calibration Optimization
# ---------------------------------------------------------------------------

def _build_elo_lookup_map(games: List[Dict[str, Any]], elo_cfg: Dict[str, Any], two_way: bool) -> Dict[Tuple[str, str, str], Tuple[float, float, float]]:
    """Pre-match chronological Elo probabilities keyed by (date, hk, ak)."""
    model = er.EloModel(
        sport='x',
        k=float(elo_cfg.get('k_factor', 24.0)),
        home_advantage=float(elo_cfg.get('home_adv', 0.0 if two_way else 40.0)),
        draw_share=0.0 if two_way else float(elo_cfg.get('draw_share', 0.22)),
    )
    out: Dict[Tuple[str, str, str], Tuple[float, float, float]] = {}
    for g in games:
        hk, ak, w = g['hk'], g['ak'], g['winner']
        if model.matches_played(hk) >= 3 and model.matches_played(ak) >= 3:
            out[(g['date'], hk, ak)] = model.predict(hk, ak)
        model.update(hk, ak, w)
    return out


def load_ensemble_rows(
    results_dir: str,
    by_url: Dict[str, Dict[str, Any]],
    by_key: Dict[Tuple[str, str, str, str], Dict[str, Any]],
    snaps_by_key: Dict[str, Dict[Tuple[str, str, str, str], Dict[str, Any]]],
    elo_maps: Dict[str, Dict[Tuple[str, str, str], Tuple[float, float, float]]],
    core_cfgs: Dict[str, Dict[str, Any]],
) -> Dict[str, List[Dict[str, Any]]]:
    fs_path = os.path.join(results_dir, 'forebet_settled.json')
    fs: Dict[str, Any] = {}
    if os.path.isfile(fs_path):
        try:
            fs = json.load(open(fs_path, encoding='utf-8'))
        except (OSError, ValueError):
            fs = {}

    out: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    files = sorted(glob.glob(os.path.join(results_dir, 'matches_*_forebet.json')))
    files += sorted(glob.glob(os.path.join(results_dir, 'matches_*_pickly.json')))
    for path in files:
        bn = os.path.basename(path)
        m = re.match(r'matches_(\d{4}-\d{2}-\d{2})_([a-z_]+)_(forebet|pickly)\.json$', bn)
        if not m:
            continue
        day, sport = m.group(1), m.group(2)
        if sport not in SUPPORTED_SPORTS:
            continue
        two_way = sport in TWO_WAY_SPORTS
        try:
            data = json.load(open(path, encoding='utf-8-sig'))
        except (OSError, ValueError):
            continue
        rows = data.get('matches', data) if isinstance(data, dict) else data
        for r in rows or []:
            if not isinstance(r, dict):
                continue
            h, a = str(r.get('homeTeam') or ''), str(r.get('awayTeam') or '')
            hk, ak = _norm(h), _norm(a)
            settled = fs.get(f'{day}|{sport}|{h}|{a}')
            winner = settled.get('winner') if (isinstance(settled, dict) and settled.get('status') == 'settled') else None
            if winner not in OUTCOMES:
                rec = by_url.get(str(r.get('matchUrl') or '')) or by_key.get((day, sport, hk, ak))
                winner = rec['winner'] if rec else None
            if winner not in OUTCOMES or (two_way and winner == 'draw'):
                continue
            target = 0 if winner == 'home' else (1 if winner == 'draw' else 2)

            swapped = (r.get('sidesReversed') is True)
            o = r.get('odds') or {}
            oh, od, oa = (o.get('away'), o.get('draw'), o.get('home')) if swapped else (o.get('home'), o.get('draw'), o.get('away'))
            signals: Dict[str, Tuple[float, float, float]] = {}
            odds_triplet: Optional[Tuple[float, float, float]] = None
            if oh and oa and float(oh) > 1.0 and float(oa) > 1.0 and (two_way or (od and float(od) > 1.0)):
                ih, ia = 1.0 / float(oh), 1.0 / float(oa)
                idr = 0.0 if two_way else 1.0 / float(od)
                signals['market'] = _norm_p(ih, idr, ia, two_way)
                odds_triplet = (float(oh), 0.0 if two_way else float(od), float(oa))

            snap = (snaps_by_key.get(sport) or {}).get((day, sport, hk, ak))
            pe_sub = ((r.get('picklyEngine') or {}).get('sub_models')) or {}
            if isinstance(pe_sub.get('stat_model'), dict):
                sm = pe_sub['stat_model']
                signals['stat_model'] = _norm_p(
                    float(sm.get('home') or 50) / 100.0,
                    float(sm.get('draw') or 0) / 100.0,
                    float(sm.get('away') or 50) / 100.0,
                    two_way,
                )
            elif snap and snap['h_n10'] >= 2 and snap['a_n10'] >= 2:
                signals['stat_model'] = _core_predict_snap(sport, snap, core_cfgs.get(sport) or {}, two_way)

            if isinstance(pe_sub.get('sos'), dict):
                sp_sos = pe_sub['sos']
                signals['sos'] = _norm_p(
                    float(sp_sos.get('home') or 50) / 100.0,
                    float(sp_sos.get('draw') or 0) / 100.0,
                    float(sp_sos.get('away') or 50) / 100.0,
                    two_way,
                )

            ep = (elo_maps.get(sport) or {}).get((day, hk, ak))
            if ep is not None:
                signals['elo'] = _norm_p(ep[0], 0.0 if two_way else ep[1], ep[2], two_way)

            # Form10 (undo legacy swap!)
            fm = r.get('form') or {}
            hf_raw, af_raw = (fm.get('away'), fm.get('home')) if swapped else (fm.get('home'), fm.get('away'))
            hfp, afp = _form_pts(hf_raw), _form_pts(af_raw)
            if hfp is not None and afp is not None:
                diff = (hfp - afp) * 0.72
                if two_way:
                    fh = _clamp(0.5 + diff * 0.5, 0.12, 0.88)
                    signals['form10'] = _norm_p(fh, 0.0, 1.0 - fh, True)
                else:
                    bd = 0.25 if sport == 'football' else (0.10 if sport == 'handball' else 0.18)
                    fh_s = _clamp(0.5 + diff * 0.5, 0.12, 0.88)
                    signals['form10'] = _norm_p(fh_s * (1.0 - bd), bd, (1.0 - fh_s) * (1.0 - bd), False)

            # Full-season form from snapshot or JSON
            h_se_p = _form_pts(fm.get('awaySeason' if swapped else 'homeSeason'))
            a_se_p = _form_pts(fm.get('homeSeason' if swapped else 'awaySeason'))
            if (h_se_p is None or a_se_p is None) and snap and snap['h_nse'] >= 3 and snap['a_nse'] >= 3:
                h_se_p, a_se_p = snap['h_wrse'], snap['a_wrse']
            if h_se_p is not None and a_se_p is not None:
                diff = (h_se_p - a_se_p) * 0.78
                if two_way:
                    sh = _clamp(0.5 + diff * 0.5, 0.12, 0.88)
                    signals['season_form'] = _norm_p(sh, 0.0, 1.0 - sh, True)
                else:
                    bd = 0.25 if sport == 'football' else (0.10 if sport == 'handball' else 0.18)
                    sh_s = _clamp(0.5 + diff * 0.5, 0.12, 0.88)
                    signals['season_form'] = _norm_p(sh_s * (1.0 - bd), bd, (1.0 - sh_s) * (1.0 - bd), False)

            # H2H
            h2h = r.get('h2h') or {}
            if (h2h.get('total') or 0) >= 2:
                hw = float(h2h.get('awayWins' if swapped else 'homeWins') or 0)
                aw = float(h2h.get('homeWins' if swapped else 'awayWins') or 0)
                tot = float(h2h['total'])
                if two_way:
                    signals['h2h'] = _norm_p((hw + 1.0) / (hw + aw + 2.0), 0.0, (aw + 1.0) / (hw + aw + 2.0), True)
                else:
                    dr = max(0.0, tot - hw - aw)
                    signals['h2h'] = _norm_p((hw + 0.8) / (tot + 2.0), (dr + 0.4) / (tot + 2.0), (aw + 0.8) / (tot + 2.0), False)
            elif snap and snap['h2h_n'] >= 2:
                hw, aw, dr = float(snap['h2h_hw']), float(snap['h2h_aw']), float(snap['h2h_dr'])
                if two_way:
                    signals['h2h'] = _norm_p((hw + 1.0) / (hw + aw + 2.0), 0.0, (aw + 1.0) / (hw + aw + 2.0), True)
                else:
                    tot = hw + aw + dr
                    signals['h2h'] = _norm_p((hw + 0.8) / (tot + 2.0), (dr + 0.4) / (tot + 2.0), (aw + 0.8) / (tot + 2.0), False)

            # Raw SofaScore Fan Vote (will be temperature-calibrated per sport)
            ss = r.get('sofascore') or {}
            ss_raw: Optional[Tuple[float, float, float]] = None
            if ss.get('homeProb') is not None and ss.get('awayProb') is not None:
                sh_v = float(ss['homeProb']) / 100.0
                sa_v = float(ss['awayProb']) / 100.0
                sd_v = 0.0 if two_way else max(0.0, 1.0 - sh_v - sa_v)
                ss_raw = _norm_p(sh_v, sd_v, sa_v, two_way)

            # Forebet baseline (for honest comparison on legacy rows only)
            fb_base: Optional[Tuple[float, float, float]] = None
            if r.get('source') != 'pickly_engine':
                fb = r.get('forebet') or {}
                if fb.get('homeProb') is not None and fb.get('awayProb') is not None:
                    fh = float(fb['homeProb']) / 100.0
                    fa = float(fb['awayProb']) / 100.0
                    fd = 0.0 if two_way else float(fb.get('drawProb') or 0.0) / 100.0
                    fb_base = _norm_p(fh, fd, fa, two_way)

            if len(signals) < 2:
                continue
            out[sport].append({
                'date': day, 'home': h, 'away': a, 'target': target,
                'signals': signals, 'ss_raw': ss_raw, 'odds': odds_triplet,
                'forebet': fb_base,
            })
    return out


def _blend_row(row: Dict[str, Any], weights: Dict[str, float], ss_temp: float, temp: float, two_way: bool) -> Tuple[float, float, float]:
    eh = ed = ea = w_tot = 0.0
    for k, p in row['signals'].items():
        w = weights.get(k, 0.0)
        if w > 0:
            eh += w * p[0]; ed += w * p[1]; ea += w * p[2]; w_tot += w
    if row.get('ss_raw') is not None and weights.get('sofascore', 0.0) > 0:
        w = weights['sofascore']
        sp = _temp_scale(row['ss_raw'], ss_temp, two_way)
        eh += w * sp[0]; ed += w * sp[1]; ea += w * sp[2]; w_tot += w
    if w_tot <= 0:
        p = (0.5, 0.0, 0.5) if two_way else (0.4, 0.25, 0.35)
    else:
        p = _norm_p(eh / w_tot, ed / w_tot, ea / w_tot, two_way)
    return _temp_scale(p, temp, two_way)


def optimize_ensemble(
    sport: str,
    rows: List[Dict[str, Any]],
    champion: Optional[Dict[str, Any]] = None,
) -> Optional[Dict[str, Any]]:
    two_way = sport in TWO_WAY_SPORTS
    draw_count = sum(1 for r in rows if r['target'] == 1)
    data_two_way = two_way or (draw_count < max(10, int(0.02 * len(rows))))
    eval_two_way = data_two_way

    if data_two_way and not two_way:
        work_rows: List[Dict[str, Any]] = []
        for r in rows:
            if r['target'] == 1:
                continue
            proj_sigs = {k: _project_2way(v) for k, v in (r.get('signals') or {}).items()}
            work_rows.append({
                **r,
                'signals': proj_sigs,
                'ss_raw': _project_2way(r['ss_raw']) if r.get('ss_raw') is not None else None,
                'forebet': _project_2way(r['forebet']) if r.get('forebet') is not None else None,
                # Do not compute fake ROI from 3-way regulation odds settled on 2-way OT/SO winners
                'odds': None,
            })
    else:
        work_rows = rows

    train, test, cutoff = _chronological_split(work_rows, train_frac=0.70)
    if len(train) < 60 or len(test) < 30:
        return None

    # 1. Fit SofaScore Fan Vote temperature on train
    ss_train = [r for r in train if r.get('ss_raw') is not None]
    best_ss_temp = 2.6
    if len(ss_train) >= 30:
        best_ll = 9.9
        for cand_t in (1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.5):
            ll = sum(-math.log(max(1e-6, _temp_scale(r['ss_raw'], cand_t, eval_two_way)[r['target']])) for r in ss_train) / len(ss_train)
            if ll < best_ll:
                best_ll = ll
                best_ss_temp = cand_t

    prior_w = dict(DEFAULT_PRIOR_WEIGHTS.get(sport, DEFAULT_PRIOR_WEIGHTS['default']))
    # Active keys present in train
    present_keys = [k for k in prior_w if any((k in r['signals']) for r in train) or (k == 'sofascore' and ss_train)]
    if not present_keys:
        return None

    def _norm_w(wm: Dict[str, float]) -> Dict[str, float]:
        tot = sum(max(0.0, wm.get(k, 0.0)) for k in present_keys)
        if tot <= 0:
            raw = {k: 1.0 / len(present_keys) for k in present_keys}
        else:
            raw = {k: max(0.0, wm.get(k, 0.0)) / tot for k in present_keys}
        if 'sofascore' in raw and len(present_keys) > 1 and raw['sofascore'] > MAX_SOFASCORE_WEIGHT:
            raw['sofascore'] = MAX_SOFASCORE_WEIGHT
            rest_keys = [k for k in present_keys if k != 'sofascore']
            rest_tot = sum(raw[k] for k in rest_keys)
            rem = 1.0 - MAX_SOFASCORE_WEIGHT
            if rest_tot > 0:
                for k in rest_keys:
                    raw[k] = raw[k] / rest_tot * rem
            else:
                for k in rest_keys:
                    raw[k] = rem / len(rest_keys)
        return {k: round(raw[k], 4) for k in present_keys}

    weights = _norm_w(prior_w)

    def _obj(wm: Dict[str, float], temp: float) -> float:
        ll = sum(-math.log(max(1e-6, _blend_row(r, wm, best_ss_temp, temp, eval_two_way)[r['target']])) for r in train) / len(train)
        reg = 0.015 * sum((wm.get(k, 0.0) - prior_w.get(k, 0.0)) ** 2 for k in present_keys)
        return ll + reg

    # 2. Coordinate descent over simplex weights (L2-shrunk toward prior)
    best_obj = _obj(weights, 1.0)
    for step in (0.12, 0.06, 0.03):
        improved = True
        rounds = 0
        while improved and rounds < 3:
            improved = False
            rounds += 1
            for k in present_keys:
                for delta in (step, -step):
                    cand = dict(weights)
                    cand[k] = max(0.0, cand.get(k, 0.0) + delta)
                    cand = _norm_w(cand)
                    val = _obj(cand, 1.0)
                    if val < best_obj - 1e-6:
                        best_obj = val
                        weights = cand
                        improved = True

    # 3. Fit final probability temperature T on train (never over-sharpen below 0.95)
    best_temp = 1.0
    best_t_ll = 9.9
    for cand_t in [round(MIN_FINAL_TEMP + 0.05 * i, 2) for i in range(18)]:  # 0.95 .. 1.80
        ll = sum(-math.log(max(1e-6, _blend_row(r, weights, best_ss_temp, cand_t, eval_two_way)[r['target']])) for r in train) / len(train)
        if ll < best_t_ll:
            best_t_ll = ll
            best_temp = cand_t

    # Held-out test evaluation
    te_targets = [r['target'] for r in test]
    te_odds = [r['odds'] for r in test]
    m_chall = _metrics([_blend_row(r, weights, best_ss_temp, best_temp, eval_two_way) for r in test], te_targets, te_odds)
    m_default = _metrics([_blend_row(r, prior_w, 2.6, 1.0, eval_two_way) for r in test], te_targets, te_odds)

    mkt_rows = [r for r in test if 'market' in r['signals']]
    m_mkt = _metrics([r['signals']['market'] for r in mkt_rows], [r['target'] for r in mkt_rows], [r['odds'] for r in mkt_rows])
    m_chall_mkt = _metrics([_blend_row(r, weights, best_ss_temp, best_temp, eval_two_way) for r in mkt_rows], [r['target'] for r in mkt_rows], [r['odds'] for r in mkt_rows])
    fb_mkt_rows = [r for r in mkt_rows if r.get('forebet') is not None]
    m_fb_mkt = _metrics([r['forebet'] for r in fb_mkt_rows], [r['target'] for r in fb_mkt_rows], [r['odds'] for r in fb_mkt_rows])
    fb_rows = [r for r in test if r.get('forebet') is not None]
    m_fb = _metrics([r['forebet'] for r in fb_rows], [r['target'] for r in fb_rows], [r['odds'] for r in fb_rows])

    m_champ = None
    if isinstance(champion, dict) and isinstance(champion.get('weights'), dict):
        cw = champion['weights']
        csst = float(champion.get('sofascore_temp', 2.6))
        ct = float(champion.get('temperature', 1.0))
        m_champ = _metrics([_blend_row(r, cw, csst, ct, eval_two_way) for r in test], te_targets, te_odds)

    return {
        'cutoff': cutoff,
        'train_n': len(train),
        'test_n': len(test),
        'data_two_way': data_two_way,
        'weights': weights,
        'sofascore_temp': best_ss_temp,
        'temperature': best_temp,
        'metrics': {
            'challenger': m_chall,
            'default': m_default,
            'champion': m_champ,
            'market': m_mkt,
            'challenger_mkt': m_chall_mkt,
            'forebet_mkt': m_fb_mkt,
            'forebet': m_fb,
        },
    }


def evaluate_promotion(
    sport: str,
    candidate: Dict[str, Any],
    champion: Optional[Dict[str, Any]],
    min_test_n: int = 60,
    min_gain: float = 0.0005,
) -> Tuple[bool, str]:
    """Champion-Challenger promotion gate on identical out-of-sample test split."""
    te_n = int(candidate.get('test_n') or 0)
    if te_n < min_test_n:
        return False, f'insufficient_test_n ({te_n} < {min_test_n})'
    m = candidate.get('metrics') or {}
    c_ll = (m.get('challenger') or {}).get('log_loss')
    d_ll = (m.get('default') or {}).get('log_loss')
    ch_ll = (m.get('champion') or {}).get('log_loss')
    if c_ll is None:
        return False, 'missing_challenger_ll'
    if champion and ch_ll is not None:
        if c_ll < ch_ll - min_gain:
            return True, f'beat_champion ({c_ll:.5f} < {ch_ll:.5f})'
        return False, f'kept_champion ({c_ll:.5f} >= {ch_ll:.5f})'
    if d_ll is not None and c_ll < d_ll - min_gain:
        return True, f'beat_default ({c_ll:.5f} < {d_ll:.5f})'
    return False, f'kept_default ({c_ll:.5f} >= {d_ll})'


# ---------------------------------------------------------------------------
# Report & Main Runner
# ---------------------------------------------------------------------------

def render_report(payload: Dict[str, Any], decisions: Dict[str, Dict[str, Any]]) -> str:
    now = payload.get('updated_at', '')
    lines = [
        f'# PicklyPro Continuous Self-Learning Report',
        f'',
        f'- Updated: `{now}`',
        f'- Result Store games analyzed: **{payload.get("dataset_stats", {}).get("result_store_games", 0):,}**',
        f'- Joined matches with odds/signals: **{payload.get("dataset_stats", {}).get("ensemble_rows", 0):,}**',
        f'',
        '| Sport | Test N | Pickly v2 LL | Default LL | Market LL | Forebet LL | Pickly Acc | Market Acc | ROI (EV>=2%) | T | SS_T | Status |',
        '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|',
    ]
    for sp in sorted(decisions):
        d = decisions[sp]
        m = d.get('metrics') or {}
        mc, md, mm, mf = m.get('challenger') or {}, m.get('default') or {}, m.get('market') or {}, m.get('forebet') or {}
        fmt_ll = lambda x: f'{x:.4f}' if isinstance(x, (int, float)) else '—'
        fmt_pct = lambda x: f'{100 * x:.1f}%' if isinstance(x, (int, float)) else '—'
        lines.append(
            f"| {sp} | {d.get('test_n', 0)} | {fmt_ll(mc.get('log_loss'))} | {fmt_ll(md.get('log_loss'))} | "
            f"{fmt_ll(mm.get('log_loss'))} | {fmt_ll(mf.get('log_loss'))} | {fmt_pct(mc.get('accuracy'))} | "
            f"{fmt_pct(mm.get('accuracy'))} | {fmt_pct(mc.get('roi'))} | {d.get('temperature', 1.0):.2f} | "
            f"{d.get('sofascore_temp', 2.6):.1f} | {d.get('decision', '')} |"
        )
    lines.append('')
    lines.extend([
        '## Apples-to-Apples Benchmark (Market-Odds Subset Only)',
        '',
        '| Sport | Mkt N | Pickly v2 LL | Market LL | Forebet LL | Pickly Acc | Market Acc | Forebet Acc |',
        '|---|---:|---:|---:|---:|---:|---:|---:|',
    ])
    for sp in sorted(decisions):
        m = (decisions[sp].get('metrics') or {})
        mcm = m.get('challenger_mkt') or {}
        mm = m.get('market') or {}
        mfm = m.get('forebet_mkt') or {}
        fmt_ll = lambda x: f'{x:.4f}' if isinstance(x, (int, float)) else '—'
        fmt_pct = lambda x: f'{100 * x:.1f}%' if isinstance(x, (int, float)) else '—'
        lines.append(
            f"| {sp} | {mm.get('n', 0)} | {fmt_ll(mcm.get('log_loss'))} | {fmt_ll(mm.get('log_loss'))} | "
            f"{fmt_ll(mfm.get('log_loss'))} | {fmt_pct(mcm.get('accuracy'))} | "
            f"{fmt_pct(mm.get('accuracy'))} | {fmt_pct(mfm.get('accuracy'))} |"
        )
    lines.append('')
    return '\n'.join(lines)


def run_learning(
    result_store_path: str = 'outputs/result_store.json',
    results_dir: str = 'results',
    out_path: str = 'outputs/pickly_learned_params.json',
    report_path: str = 'results/pickly_learning_report.md',
    sports: Optional[List[str]] = None,
    promote: bool = False,
) -> Dict[str, Any]:
    target_sports = sports or list(SUPPORTED_SPORTS)
    by_sport, by_url, by_key = load_result_store(result_store_path)

    existing: Dict[str, Any] = {}
    if os.path.isfile(out_path):
        try:
            existing = json.load(open(out_path, encoding='utf-8'))
        except (OSError, ValueError):
            existing = {}
    prev_sports = (existing.get('sports') or {}) if isinstance(existing, dict) else {}

    elo_results: Dict[str, Dict[str, Any]] = {}
    core_results: Dict[str, Dict[str, Any]] = {}
    snaps_by_key: Dict[str, Dict[Tuple[str, str, str, str], Dict[str, Any]]] = {}
    elo_maps: Dict[str, Dict[Tuple[str, str, str], Tuple[float, float, float]]] = {}

    for sp in target_sports:
        games = by_sport.get(sp) or []
        if len(games) < 120:
            continue
        two_way = sp in TWO_WAY_SPORTS
        has_draws = sum(1 for g in games if g['winner'] == 'draw') >= max(10, int(0.02 * len(games)))
        _, _, cutoff = _chronological_split(games, train_frac=0.75)
        print(f'[Stage A] {sp}: {len(games):,} games (cutoff={cutoff}, has_draws={has_draws})')
        elo_cfg = optimize_elo(games, cutoff, sp, two_way, has_draws)
        elo_results[sp] = elo_cfg
        snaps = _build_rolling_snapshots(games, two_way=two_way or (not has_draws))
        snaps_by_key[sp] = {(s['date'], sp, s['hk'], s['ak']): s for s in snaps}
        elo_maps[sp] = _build_elo_lookup_map(games, elo_cfg, two_way=two_way or (not has_draws))
        core_cfg = optimize_core(sp, snaps, cutoff, two_way, has_draws)
        if core_cfg:
            core_results[sp] = core_cfg
        print(f"   Elo K={elo_cfg['k_factor']} HA={elo_cfg['home_adv']} DS={elo_cfg['draw_share']} "
              f"test_LL={elo_cfg['test_log_loss']} | Core test_LL={core_cfg.get('test_log_loss')}")

    ens_by_sport = load_ensemble_rows(results_dir, by_url, by_key, snaps_by_key, elo_maps, core_results)
    now_iso = datetime.now(timezone.utc).isoformat()
    new_sports = dict(prev_sports)
    decisions: Dict[str, Dict[str, Any]] = {}

    for sp in target_sports:
        rows = ens_by_sport.get(sp) or []
        champ = prev_sports.get(sp)
        res = optimize_ensemble(sp, rows, champion=champ)
        if not res:
            # Still store Elo/core params if Stage A succeeded and sport has no champion yet
            if sp in elo_results and sp not in new_sports:
                new_sports[sp] = {
                    'elo': elo_results[sp],
                    'core': core_results.get(sp) or {},
                    'sofascore_temp': 2.6,
                    'temperature': 1.0,
                    'promoted_at': now_iso,
                    'version': f'stageA-{now_iso[:10]}',
                }
            continue
        ok, reason = evaluate_promotion(sp, res, champ)
        print(f'[Stage B] {sp}: test_n={res["test_n"]} chall_LL={res["metrics"]["challenger"]["log_loss"]} '
              f'mkt_LL={res["metrics"]["market"].get("log_loss")} fb_LL={res["metrics"]["forebet"].get("log_loss")} '
              f'-> {"PROMOTE" if ok else "KEEP"} ({reason})')
        decisions[sp] = {**res, 'decision': ('PROMOTED ' if (ok and promote) else ('WOULD_PROMOTE ' if ok else 'KEPT ')) + reason}
        if promote and ok:
            new_sports[sp] = {
                'elo': elo_results.get(sp) or (champ or {}).get('elo') or {},
                'core': core_results.get(sp) or (champ or {}).get('core') or {},
                'weights': res['weights'],
                'sofascore_temp': res['sofascore_temp'],
                'temperature': res['temperature'],
                'metrics': res['metrics'],
                'promoted_at': now_iso,
                'version': f'v2-{now_iso[:10]}',
            }
        elif promote and sp in elo_results and sp in new_sports and not new_sports[sp].get('elo'):
            new_sports[sp]['elo'] = elo_results[sp]
            new_sports[sp]['core'] = core_results.get(sp) or {}

    payload = {
        'engine': 'pickly_v2',
        'updated_at': now_iso,
        'dataset_stats': {
            'result_store_games': sum(len(v) for v in by_sport.values()),
            'ensemble_rows': sum(len(v) for v in ens_by_sport.values()),
        },
        'sports': new_sports,
    }
    if promote or not os.path.isfile(out_path):
        os.makedirs(os.path.dirname(out_path) or '.', exist_ok=True)
        with open(out_path, 'w', encoding='utf-8') as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)
    os.makedirs(os.path.dirname(report_path) or '.', exist_ok=True)
    report_md = render_report(payload, decisions)
    with open(report_path, 'w', encoding='utf-8') as fh:
        fh.write(report_md)
    print('\n' + report_md)
    return {'payload': payload, 'decisions': decisions, 'report': report_md}


def main() -> None:
    ap = argparse.ArgumentParser(description='PicklyPro Continuous Self-Learning Engine')
    ap.add_argument('--result-store', default='outputs/result_store.json')
    ap.add_argument('--results-dir', default='results')
    ap.add_argument('--out', default='outputs/pickly_learned_params.json')
    ap.add_argument('--report', default='results/pickly_learning_report.md')
    ap.add_argument('--sports', default='all')
    ap.add_argument('--promote', action='store_true')
    args = ap.parse_args()
    sports = None if args.sports.strip().lower() == 'all' else [s.strip().lower() for s in args.sports.split(',') if s.strip()]
    run_learning(
        result_store_path=args.result_store,
        results_dir=args.results_dir,
        out_path=args.out,
        report_path=args.report,
        sports=sports,
        promote=args.promote,
    )


if __name__ == '__main__':
    main()
