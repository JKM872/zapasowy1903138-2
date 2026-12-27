"""Pure-Python dynamic live win probability & momentum analyzer.

Zero I/O, zero external dependencies. Combines current score, elapsed minute,
pre-match probabilities, red cards, and live match statistics (shots on target,
total shots, corners, possession, xG) into calibrated live probabilities and
concise momentum signals.
"""
from __future__ import annotations

import math
import re
from typing import Any, Dict, List, Optional, Tuple


_DEFAULT_PRE_PROBS: Dict[str, Tuple[float, float, float]] = {
    'football': (43.0, 27.0, 30.0),
    'hockey': (40.0, 22.0, 38.0),
    'handball': (46.0, 10.0, 44.0),
    'basketball': (52.0, 0.0, 48.0),
    'volleyball': (50.0, 0.0, 50.0),
    'tennis': (50.0, 0.0, 50.0),
    'table_tennis': (50.0, 0.0, 50.0),
    'baseball': (52.0, 0.0, 48.0),
}

_REG_MINUTES: Dict[str, float] = {
    'football': 90.0,
    'hockey': 60.0,
    'handball': 60.0,
    'basketball': 44.0,
}

_BASE_TOTAL_GOALS: Dict[str, float] = {
    'football': 2.65,
    'hockey': 5.60,
}


def _parse_minute(minute: Any, sport: str, status: str) -> float:
    total = _REG_MINUTES.get(sport, 90.0)
    if status == 'finished':
        return total
    s = str(minute or '').strip().upper()
    if s in ('HT', 'BT', 'INT'):
        return total * 0.5
    if s == 'FT':
        return total
    m = re.match(r'^(\d+)(?:\+(\d+))?', s)
    if m:
        base = float(m.group(1))
        return max(0.0, min(total * 1.1, base))
    q = re.match(r'^([PQS])(\d)$', s)
    if q:
        idx = int(q.group(2))
        if q.group(1) == 'Q':
            return min(total, (idx - 0.5) * (total / 4.0))
        if q.group(1) == 'P':
            return min(total, (idx - 0.5) * (total / 3.0))
    return total * 0.35 if status == 'live' else 0.0


def _normalize_pre_probs(sport: str, pre_probs: Optional[Dict[str, Optional[float]]]) -> Dict[str, float]:
    dh, dd, da = _DEFAULT_PRE_PROBS.get(sport, (50.0, 0.0, 50.0))
    has_draw = dd > 0.0
    if isinstance(pre_probs, dict):
        try:
            ph = float(pre_probs.get('home')) if pre_probs.get('home') is not None else dh
            pd = float(pre_probs.get('draw')) if (has_draw and pre_probs.get('draw') is not None) else (dd if has_draw else 0.0)
            pa = float(pre_probs.get('away')) if pre_probs.get('away') is not None else da
            if ph >= 0 and pd >= 0 and pa >= 0 and (ph + pd + pa) > 0:
                total = ph + pd + pa
                return {'home': 100.0 * ph / total, 'draw': 100.0 * pd / total, 'away': 100.0 * pa / total}
        except (TypeError, ValueError):
            pass
    return {'home': dh, 'draw': dd, 'away': da}


def _stat_pair(stats: List[Dict[str, Any]], keywords: Tuple[str, ...]) -> Tuple[Optional[float], Optional[float]]:
    for row in stats or []:
        if not isinstance(row, dict):
            continue
        name = str(row.get('name') or '').strip().lower()
        if any(k in name for k in keywords):
            hn = row.get('homeNum')
            an = row.get('awayNum')
            if isinstance(hn, (int, float)) and isinstance(an, (int, float)):
                return float(hn), float(an)
    return None, None


def _poisson_pmf(lam: float, k: int) -> float:
    if lam <= 0:
        return 1.0 if k == 0 else 0.0
    return math.exp(-lam) * (lam ** k) / math.factorial(k)


def _normal_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def _round_triple(ph: float, pd: float, pa: float) -> Dict[str, float]:
    s = ph + pd + pa
    if s <= 0:
        return {'home': 50.0, 'draw': 0.0, 'away': 50.0}
    rh = round(100.0 * ph / s, 1)
    rd = round(100.0 * pd / s, 1) if pd > 0 else 0.0
    ra = round(max(0.0, 100.0 - rh - rd), 1)
    return {'home': rh, 'draw': rd, 'away': ra}


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def analyze_live_match(
    sport: str,
    status: str,
    home_score: Optional[int],
    away_score: Optional[int],
    minute: Any = None,
    stats: Optional[List[Dict[str, Any]]] = None,
    events_info: Optional[Dict[str, Any]] = None,
    pre_probs: Optional[Dict[str, Optional[float]]] = None,
) -> Dict[str, Any]:
    """Compute dynamic live win probabilities, momentum/pressure index, and signals."""
    sp = (sport or 'football').strip().lower()
    st = (status or 'scheduled').strip().lower()
    pre_raw = _normalize_pre_probs(sp, pre_probs)
    pre_out = _round_triple(pre_raw['home'], pre_raw['draw'], pre_raw['away'])

    stat_list = stats if isinstance(stats, list) else []
    ev = events_info if isinstance(events_info, dict) else {}

    sot_h, sot_a = _stat_pair(stat_list, ('shots on target', 'celne'))
    sh_h, sh_a = _stat_pair(stat_list, ('total shots', 'strzały'))
    cor_h, cor_a = _stat_pair(stat_list, ('corner', 'rożne'))
    pos_h, pos_a = _stat_pair(stat_list, ('possession', 'posiadanie'))
    xg_h, xg_a = _stat_pair(stat_list, ('expected goals', 'xg'))
    stat_rc_h, stat_rc_a = _stat_pair(stat_list, ('red card', 'czerwone'))

    red_h = int(ev.get('redCardsHome') or (stat_rc_h or 0))
    red_a = int(ev.get('redCardsAway') or (stat_rc_a or 0))

    # Weighted pressure / momentum index in [-100, +100]
    p_num = 0.0
    p_den = 0.0
    if sot_h is not None and sot_a is not None and (sot_h + sot_a) > 0:
        p_num += 3.0 * ((sot_h - sot_a) / (sot_h + sot_a + 1.0))
        p_den += 3.0
    if sh_h is not None and sh_a is not None and (sh_h + sh_a) > 0:
        p_num += 2.0 * ((sh_h - sh_a) / (sh_h + sh_a + 2.0))
        p_den += 2.0
    if cor_h is not None and cor_a is not None and (cor_h + cor_a) > 0:
        p_num += 1.5 * ((cor_h - cor_a) / (cor_h + cor_a + 2.0))
        p_den += 1.5
    if pos_h is not None and pos_a is not None and (pos_h + pos_a) > 0:
        p_num += 1.5 * ((pos_h - pos_a) / 100.0)
        p_den += 1.5
    if xg_h is not None and xg_a is not None and (xg_h + xg_a) > 0:
        p_num += 3.5 * ((xg_h - xg_a) / (xg_h + xg_a + 0.5))
        p_den += 3.5
    if red_h != red_a:
        p_num += 2.5 * _clamp(red_a - red_h, -2, 2) / 2.0
        p_den += 2.5

    pressure_index = int(round(_clamp((p_num / p_den) * 100.0, -100.0, 100.0))) if p_den > 0 else 0

    signals: List[str] = []
    if red_a > red_h:
        signals.append(f'Red card disadvantage: Away (-{red_a - red_h})')
    elif red_h > red_a:
        signals.append(f'Red card disadvantage: Home (-{red_h - red_a})')
    if xg_h is not None and xg_a is not None and abs(xg_h - xg_a) >= 0.7:
        lead = 'Home' if xg_h > xg_a else 'Away'
        signals.append(f'Strong xG edge: {lead} ({xg_h:.2f} vs {xg_a:.2f})')
    if sot_h is not None and sot_a is not None and abs(sot_h - sot_a) >= 3:
        lead = 'Home' if sot_h > sot_a else 'Away'
        signals.append(f'Shots on target dominance: {lead} {int(sot_h)}–{int(sot_a)}')
    if cor_h is not None and cor_a is not None and abs(cor_h - cor_a) >= 4:
        lead = 'Home' if cor_h > cor_a else 'Away'
        signals.append(f'Corner pressure: {lead} {int(cor_h)}–{int(cor_a)}')

    if st == 'finished' and home_score is not None and away_score is not None:
        if home_score > away_score:
            live_out = {'home': 100.0, 'draw': 0.0, 'away': 0.0}
        elif away_score > home_score:
            live_out = {'home': 0.0, 'draw': 0.0, 'away': 100.0}
        else:
            live_out = {'home': 0.0, 'draw': 100.0, 'away': 0.0} if pre_out['draw'] > 0 else {'home': 50.0, 'draw': 0.0, 'away': 50.0}
        return {
            'preProbs': pre_out,
            'liveProbs': live_out,
            'delta': {k: round(live_out[k] - pre_out[k], 1) for k in ('home', 'draw', 'away')},
            'pressureIndex': pressure_index,
            'signals': signals[:4],
            'comebackAlert': None,
        }

    if st not in ('live', 'halftime') or home_score is None or away_score is None:
        return {
            'preProbs': pre_out,
            'liveProbs': pre_out,
            'delta': {'home': 0.0, 'draw': 0.0, 'away': 0.0},
            'pressureIndex': pressure_index,
            'signals': signals[:4],
            'comebackAlert': None,
        }

    cur_min = _parse_minute(minute, sp, st)
    diff = home_score - away_score
    total_min = _REG_MINUTES.get(sp, 90.0)
    rem = max(0.03, min(1.0, (total_min - cur_min) / total_min))

    if sp in ('football', 'hockey'):
        base_tot = _BASE_TOTAL_GOALS[sp]
        # Allocate full-match scoring rates proportionally to non-draw pre-match share
        share_denom = max(1.0, pre_raw['home'] + pre_raw['away'])
        h_share = _clamp(pre_raw['home'] / share_denom, 0.20, 0.80)
        lam_h = base_tot * h_share * rem
        lam_a = base_tot * (1.0 - h_share) * rem

        if sp == 'football' and (red_h or red_a):
            lam_h *= (0.76 ** red_h) * (1.22 ** red_a)
            lam_a *= (0.76 ** red_a) * (1.22 ** red_h)

        # Bounded momentum adjustment from cumulative live stats
        p_adj = math.exp(0.18 * (pressure_index / 100.0))
        lam_h *= p_adj
        lam_a /= p_adj

        max_g = 9
        ph_pmf = [_poisson_pmf(lam_h, k) for k in range(max_g + 1)]
        pa_pmf = [_poisson_pmf(lam_a, k) for k in range(max_g + 1)]
        p_home = p_draw = p_away = 0.0
        for gh, wh in enumerate(ph_pmf):
            for ga, wa in enumerate(pa_pmf):
                final_diff = diff + gh - ga
                w = wh * wa
                if final_diff > 0:
                    p_home += w
                elif final_diff < 0:
                    p_away += w
                else:
                    p_draw += w
        live_out = _round_triple(p_home, p_draw, p_away)
    elif sp in ('basketball', 'handball'):
        full_sigma = 11.5 if sp == 'basketball' else 6.2
        sigma = max(0.75, full_sigma * math.sqrt(rem))
        p_h_pre = _clamp((pre_raw['home'] + 0.5 * pre_raw['draw']) / 100.0, 0.05, 0.95)
        # Inverse error approximation via normal quantile proxy
        mu_full = (p_h_pre - 0.5) * 2.5 * full_sigma
        mu_rem = mu_full * rem + (0.012 * pressure_index * full_sigma * rem)
        exp_diff = diff + mu_rem
        if sp == 'handball':
            p_home = 1.0 - _normal_cdf((0.5 - exp_diff) / sigma)
            p_away = _normal_cdf((-0.5 - exp_diff) / sigma)
            p_draw = max(0.0, 1.0 - p_home - p_away)
            live_out = _round_triple(p_home, p_draw, p_away)
        else:
            p_home = 1.0 - _normal_cdf(-exp_diff / sigma)
            live_out = _round_triple(p_home, 0.0, 1.0 - p_home)
    else:
        # 2-way set/run sports (volleyball, tennis, table_tennis, baseball)
        p0 = _clamp(pre_raw['home'] / 100.0, 0.05, 0.95)
        log_odds = math.log(p0 / (1.0 - p0))
        lead_weight = 0.45 if sp == 'baseball' else 0.85
        log_odds += lead_weight * diff + 0.25 * (pressure_index / 100.0)
        p_home = _clamp(1.0 / (1.0 + math.exp(-log_odds)), 0.02, 0.98)
        live_out = _round_triple(p_home, 0.0, 1.0 - p_home)

    # Extra signal & explicit Comeback / Live Value Alert when a favorite or
    # clearly dominant side is level or behind.
    comeback_alert: Optional[Dict[str, Any]] = None
    xg_edge_home = (xg_h - xg_a) if (xg_h is not None and xg_a is not None) else None
    sot_edge_home = (sot_h - sot_a) if (sot_h is not None and sot_a is not None) else None

    if pre_raw['home'] >= 55.0 and diff <= 0 and pressure_index >= 25:
        signals.append('Pre-match favorite pushing hard while level/behind')
    elif pre_raw['away'] >= 55.0 and diff >= 0 and pressure_index <= -25:
        signals.append('Pre-match favorite pushing hard while level/behind')

    def _build_comeback(side: str) -> Optional[Dict[str, Any]]:
        is_home = side == 'home'
        is_trailing = (diff < 0) if is_home else (diff > 0)
        is_level = diff == 0
        if not (is_trailing or is_level):
            return None
        pre_side = pre_raw[side]
        side_pressure = pressure_index if is_home else -pressure_index
        has_red_adv = (red_a > red_h) if is_home else (red_h > red_a)
        side_xg_edge = xg_edge_home if (is_home and xg_edge_home is not None) else (
            -xg_edge_home if (not is_home and xg_edge_home is not None) else None
        )
        side_sot_edge = sot_edge_home if (is_home and sot_edge_home is not None) else (
            -sot_edge_home if (not is_home and sot_edge_home is not None) else None
        )

        fav_push = pre_side >= 55.0 and (side_pressure >= 22 or has_red_adv or (side_xg_edge is not None and side_xg_edge >= 0.55))
        dom_push = side_pressure >= 38 and (side_sot_edge is not None and side_sot_edge >= 3)
        if not (fav_push or dom_push):
            return None

        rating = 'HIGH' if (
            is_trailing and (pre_side >= 60.0 or side_pressure >= 38 or has_red_adv)
        ) else 'MEDIUM'
        state_lbl = 'Trailing' if is_trailing else 'Level'
        if fav_push and has_red_adv:
            reason = f'{state_lbl} favorite with man advantage'
        elif fav_push and side_xg_edge is not None and side_xg_edge >= 0.55:
            reason = f'{state_lbl} favorite dominating xG (+{side_xg_edge:.2f})'
        elif fav_push:
            reason = f'{state_lbl} favorite dominating play (pressure {side_pressure:+d})'
        else:
            reason = f'{state_lbl} side dominating shots on target (+{int(side_sot_edge or 0)})'

        live_prob = live_out[side]
        return {
            'side': side,
            'rating': rating,
            'reason': reason,
            'preProb': round(pre_side, 1),
            'liveProb': live_prob,
            'fairOdds': round(100.0 / max(5.0, live_prob), 2),
        }

    comeback_alert = _build_comeback('home') or _build_comeback('away')

    return {
        'preProbs': pre_out,
        'liveProbs': live_out,
        'delta': {k: round(live_out[k] - pre_out[k], 1) for k in ('home', 'draw', 'away')},
        'pressureIndex': pressure_index,
        'signals': signals[:4],
        'comebackAlert': comeback_alert,
    }


__all__ = ['analyze_live_match']
