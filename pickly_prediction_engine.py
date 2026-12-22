"""PicklyPro Quantitative Prediction Engine (Forebet-free, sport-specific).

Pure Python stdlib + repository modules (`competition_classifier`, `elo_ratings`,
`recency`). Combines:
  1. Sport-specific statistical core models:
       - Poisson + Dixon-Coles matrix (football, hockey OT, futsal, floorball, bandy, field_hockey)
       - Gaussian score-margin model (basketball, handball, rugby, rugby_league, american_football, water_polo)
       - Best-of-N Markov set/frame/map model (tennis w/ real surface, volleyball FIVB, table_tennis, badminton, beach_volleyball, darts, snooker, esports)
       - Pythagorean log5 run model (baseball)
       - Time-decayed win-rate model (cricket, mma, boxing)
  2. Sharp market probabilities (vig-removed Pinnacle / Livesport / Superbet) + steam tracking
  3. Last-10 competition-weighted form (league vs international cup vs domestic cup vs local cup vs friendly)
  4. Live league standings (rank percentile & PPG delta)
  5. Recency-weighted H2H (overall + venue + surface)
  6. Chronological Elo ratings replayed from outputs/team_index/<sport>.json.gz
  7. SofaScore Fan Vote (when available and verified)
  8. Schedule fatigue / rest-day penalty & cup-rotation uncertainty dampening
"""
from __future__ import annotations

import gzip
import json
import math
import os
from typing import Any, Dict, List, Optional, Tuple

import competition_classifier as cc
import elo_ratings as er
import recency

# ---------------------------------------------------------------------------
# Sport configurations
# ---------------------------------------------------------------------------

_POISSON_PARAMS: Dict[str, Tuple[float, float, int, float, float]] = {
    # sport: (base_home, base_away, max_goals, total_line, rho_dc)
    'football':     (1.48, 1.15, 9,  2.5, -0.08),
    'hockey':       (2.95, 2.55, 11, 5.5, -0.02),
    'futsal':       (3.30, 2.75, 14, 5.5,  0.00),
    'floorball':    (5.40, 4.70, 16, 9.5,  0.00),
    'bandy':        (4.60, 3.80, 15, 8.5,  0.00),
    'field_hockey': (2.20, 1.85, 10, 4.5, -0.03),
}

_GAUSSIAN_PARAMS: Dict[str, Tuple[float, float, float, bool, float]] = {
    # sport: (base_pts, home_adv, sigma, has_draw, default_line)
    'basketball':        (82.0, 3.0, 12.0, False, 160.5),
    'handball':          (28.5, 1.6,  5.2, True,   56.5),
    'rugby':             (23.5, 3.5, 13.5, True,   46.5),
    'rugby_league':      (21.0, 2.8, 12.0, True,   42.5),
    'american_football': (22.5, 2.5, 13.5, False,  44.5),
    'water_polo':        (10.5, 0.9,  3.8, True,   20.5),
}

_TWO_WAY_SPORTS = frozenset({
    'tennis', 'basketball', 'volleyball', 'baseball', 'table_tennis',
    'american_football', 'cricket', 'darts', 'snooker', 'boxing',
    'beach_volleyball', 'badminton', 'mma', 'esports',
})

_SET_SPORTS = frozenset({
    'tennis', 'volleyball', 'table_tennis', 'badminton',
    'beach_volleyball', 'darts', 'snooker', 'esports',
})

_ENSEMBLE_WEIGHTS_DEFAULT: Dict[str, float] = {
    'stat_model': 0.30,
    'market': 0.26,
    'form10': 0.14,
    'standings': 0.10,
    'h2h': 0.08,
    'elo': 0.07,
    'sofascore': 0.05,
}
_ENSEMBLE_WEIGHTS_TENNIS: Dict[str, float] = {
    'stat_model': 0.34,
    'market': 0.25,
    'form10': 0.16,
    'h2h': 0.10,
    'elo': 0.09,
    'sofascore': 0.06,
}
_ENSEMBLE_WEIGHTS_BASEBALL: Dict[str, float] = {
    'market': 0.38,
    'stat_model': 0.24,
    'standings': 0.14,
    'elo': 0.10,
    'h2h': 0.08,
    'sofascore': 0.06,
}

_GRAND_SLAM_RE_WORDS = (
    'australian open', 'french open', 'roland garros', 'wimbledon', 'us open',
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def _norm_cdf(z: float) -> float:
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def _poisson_pmf(lam: float, k: int) -> float:
    if lam <= 0.0:
        return 1.0 if k == 0 else 0.0
    return math.exp(-lam + k * math.log(lam) - math.lgamma(k + 1))


def _dixon_coles_tau(i: int, j: int, lh: float, la: float, rho: float) -> float:
    if rho == 0.0:
        return 1.0
    if i == 0 and j == 0:
        return max(0.05, 1.0 - lh * la * rho)
    if i == 0 and j == 1:
        return max(0.05, 1.0 + lh * rho)
    if i == 1 and j == 0:
        return max(0.05, 1.0 + la * rho)
    if i == 1 and j == 1:
        return max(0.05, 1.0 - rho)
    return 1.0


def _shrink(obs: Optional[float], n: float, prior: float, m0: float = 4.0) -> float:
    if obs is None or n <= 0:
        return prior
    return (obs * n + prior * m0) / (n + m0)


def _norm_probs(ph: float, pd: float, pa: float, two_way: bool) -> Tuple[float, float, float]:
    ph = max(1e-4, ph)
    pa = max(1e-4, pa)
    pd = 0.0 if two_way else max(1e-4, pd)
    tot = ph + pd + pa
    return ph / tot, pd / tot, pa / tot


def _round_int_probs(ph: float, pd: float, pa: float, two_way: bool) -> Tuple[int, Optional[int], int]:
    """Convert probabilities summing to 1.0 into exact integer percentages summing to 100."""
    ph, pd, pa = _norm_probs(ph, pd, pa, two_way)
    if two_way:
        ih = int(round(ph * 100.0))
        ih = max(1, min(99, ih))
        return ih, None, 100 - ih
    raw = [ph * 100.0, pd * 100.0, pa * 100.0]
    floors = [int(math.floor(x)) for x in raw]
    rem = 100 - sum(floors)
    order = sorted(range(3), key=lambda i: -(raw[i] - floors[i]))
    for idx in order[:max(0, rem)]:
        floors[idx] += 1
    return floors[0], floors[1], floors[2]


def _blend_weighted_score(
    ov_val: Optional[float], ov_n: int,
    vn_val: Optional[float], vn_n: int,
    st_val: Optional[float], st_n: int,
    prior: float,
    m0: float = 4.0,
) -> float:
    """Blend overall (50%), venue (35%), and standings (15%) with Empirical-Bayes shrinkage."""
    num = 0.0
    den = 0.0
    if ov_val is not None and ov_n > 0:
        w = 0.50 * min(1.0, ov_n / 6.0)
        num += w * ov_val
        den += w
    if vn_val is not None and vn_n > 0:
        w = 0.35 * min(1.0, vn_n / 4.0)
        num += w * vn_val
        den += w
    if st_val is not None and st_n > 0:
        w = 0.15 * min(1.0, st_n / 8.0)
        num += w * st_val
        den += w
    if den <= 0.0:
        return prior
    obs = num / den
    eff_n = min(10.0, ov_n * 0.6 + vn_n * 0.4 + st_n * 0.15)
    return _shrink(obs, eff_n, prior, m0=m0)


def _h2h_scoring_avg(
    h2h_rows: List[Dict[str, Any]],
    home_team: str,
    away_team: str,
    decay: float = 0.90,
) -> Tuple[Optional[float], Optional[float], int]:
    if not h2h_rows:
        return None, None, 0
    wh = wa = wd = 0.0
    cnt = 0
    for i, r in enumerate(h2h_rows[:10]):
        ku, kt = r.get('ku'), r.get('kt')
        if ku is None or kt is None:
            continue
        rh = str(r.get('home') or '')
        oh = recency.name_overlap(rh, home_team)
        oa = recency.name_overlap(rh, away_team)
        if max(oh, oa) < 0.3:
            continue
        w = decay ** i
        if oh >= oa:
            wh += float(ku) * w
            wa += float(kt) * w
        else:
            wh += float(kt) * w
            wa += float(ku) * w
        wd += w
        cnt += 1
    if wd <= 0:
        return None, None, 0
    return wh / wd, wa / wd, cnt


def _h2h_signal_probs(
    h2h_rows: List[Dict[str, Any]],
    home_team: str,
    away_team: str,
    two_way: bool,
    today_date: Any,
    decay: float = 0.90,
) -> Tuple[Optional[Tuple[float, float, float]], float]:
    """Return recency-weighted H2H probability triplet and effective match count."""
    if not h2h_rows:
        return None, 0.0
    hw = dw = aw = eff = 0.0
    for i, r in enumerate(h2h_rows[:10]):
        d = recency.parse_ls_date(r.get('date'))
        age_w = recency.h2h_weight(d, today_date) if d else 1.0
        if age_w == 0.0:
            continue
        w = (age_w if age_w is not None else 1.0) * (decay ** i)
        winner = r.get('winner')
        if winner == 'draw':
            if not two_way:
                dw += w
                eff += w
        elif winner in ('home', 'away'):
            wname = r.get('home') if winner == 'home' else r.get('away')
            oh = recency.name_overlap(wname or '', home_team)
            oa = recency.name_overlap(wname or '', away_team)
            if oh >= 0.4 and oh >= oa:
                hw += w
                eff += w
            elif oa >= 0.4 and oa > oh:
                aw += w
                eff += w
    if eff < 1.2:
        return None, eff
    # Smooth toward neutral prior (prior strength = 2.0 virtual games)
    if two_way:
        prior = 1.0
        tot = hw + aw + 2.0 * prior
        return ((hw + prior) / tot, 0.0, (aw + prior) / tot), eff
    prior_h, prior_d, prior_a = 0.8, 0.4, 0.8
    tot = hw + dw + aw + prior_h + prior_d + prior_a
    return ((hw + prior_h) / tot, (dw + prior_d) / tot, (aw + prior_a) / tot), eff


def _set_ratio(matches: List[Dict[str, Any]], max_n: int = 10, fivb_weight: bool = False) -> Optional[float]:
    """Compute sets/legs/maps won ratio across last `max_n` competitive matches."""
    if not matches:
        return None
    ws = 0.0
    tot = 0.0
    used = 0
    for i, m in enumerate(matches[:max_n]):
        if m.get('comp_type') == 'friendly':
            continue
        gf, ga = m.get('gf'), m.get('ga')
        if gf is None or ga is None:
            continue
        gfv, gav = float(gf), float(ga)
        if gfv + gav <= 0:
            continue
        w = 0.88 ** i
        if fivb_weight and (max(gfv, gav) == 3):
            # FIVB points-weighted match dominance: 3-0 -> 1.0, 3-1 -> 0.85, 3-2 -> 0.65
            diff = gfv - gav
            ratio = {3: 1.0, 2: 0.85, 1: 0.65, -1: 0.35, -2: 0.15, -3: 0.0}.get(int(round(diff)), gfv / (gfv + gav))
        else:
            ratio = gfv / (gfv + gav)
        ws += ratio * w
        tot += w
        used += 1
    if tot <= 0 or used == 0:
        return None
    return ws / tot


def _is_grand_slam(league: str) -> bool:
    low = (league or '').lower()
    if any(w in low for w in ('women', 'wta', 'double', 'junior', 'wheelchair')):
        return False
    return any(w in low for w in _GRAND_SLAM_RE_WORDS)


def _binomial_pmf(n: int, k: int, p: float) -> float:
    return math.comb(n, k) * (p ** k) * ((1.0 - p) ** (n - k))


def _bo_n_dist(p_set: float, sets_to_win: int) -> Tuple[float, Dict[Tuple[int, int], float]]:
    """Exact Best-of-(2*sets_to_win - 1) score distribution."""
    p = _clamp(p_set, 0.05, 0.95)
    dist: Dict[Tuple[int, int], float] = {}
    p_home = 0.0
    for opp in range(sets_to_win):
        prob = _binomial_pmf(sets_to_win - 1 + opp, sets_to_win - 1, p) * p
        dist[(sets_to_win, opp)] = prob
        p_home += prob
    for own in range(sets_to_win):
        prob = _binomial_pmf(sets_to_win - 1 + own, sets_to_win - 1, 1.0 - p) * (1.0 - p)
        dist[(own, sets_to_win)] = prob
    return p_home, dist


def _market_probs(
    home_odds: Optional[float],
    draw_odds: Optional[float],
    away_odds: Optional[float],
    two_way: bool,
) -> Optional[Tuple[float, float, float]]:
    try:
        ho = float(home_odds) if home_odds else 0.0
        ao = float(away_odds) if away_odds else 0.0
        do = float(draw_odds) if draw_odds else 0.0
    except (TypeError, ValueError):
        return None
    if ho <= 1.0 or ao <= 1.0:
        return None
    if not two_way and do > 1.0:
        ih, idr, ia = 1.0 / ho, 1.0 / do, 1.0 / ao
        tot = ih + idr + ia
        return ih / tot, idr / tot, ia / tot
    ih, ia = 1.0 / ho, 1.0 / ao
    tot = ih + ia
    return ih / tot, 0.0, ia / tot


# ---------------------------------------------------------------------------
# Chronological Elo lookup
# ---------------------------------------------------------------------------

def _fold_key(name: str) -> str:
    try:
        from tools.team_names import fold
        return fold(name or '')
    except Exception:
        return ' '.join(str(name or '').strip().lower().split())


class EloLookup:
    """In-memory Elo pool built chronologically from outputs/team_index/<sport>.json.gz."""

    def __init__(self, sport: str, model: Optional[er.EloModel] = None,
                 aliases: Optional[Dict[str, str]] = None) -> None:
        self.sport = (sport or 'football').lower()
        self.model = model
        self.aliases = aliases or {}

    @classmethod
    def for_sport(cls, sport: str, root: Optional[str] = None) -> 'EloLookup':
        sport_l = (sport or 'football').lower()
        base = root or os.path.dirname(os.path.abspath(__file__))
        idx_path = os.path.join(base, 'outputs', 'team_index', f'{sport_l}.json.gz')
        if not os.path.isfile(idx_path):
            return cls(sport_l, None, {})
        try:
            with gzip.open(idx_path, 'rt', encoding='utf-8') as fh:
                doc = json.load(fh)
        except (OSError, ValueError):
            return cls(sport_l, None, {})

        aliases: Dict[str, str] = {}
        alias_path = os.path.join(base, 'outputs', 'team_aliases.json')
        if os.path.isfile(alias_path):
            try:
                raw_a = json.load(open(alias_path, encoding='utf-8')).get('aliases') or {}
                prefix = f'{sport_l}|'
                for k, v in raw_a.items():
                    if k.startswith(prefix):
                        aliases[k[len(prefix):]] = v
            except (OSError, ValueError):
                pass

        games = doc.get('games') or []
        if not games:
            return cls(sport_l, None, aliases)

        # Replay in strict chronological order
        games_sorted = sorted(games, key=lambda g: str(g[0] or ''))
        total = draws = 0
        has_draw = sport_l in er.DRAW_SPORTS
        if has_draw:
            for g in games_sorted:
                if len(g) < 5:
                    continue
                total += 1
                if g[3] == g[4]:
                    draws += 1
        draw_share = (draws / total) if (has_draw and total > 0) else 0.0
        ha = 0.0 if sport_l in _TWO_WAY_SPORTS - {'basketball', 'american_football'} else (40.0 if has_draw else 20.0)
        model = er.EloModel(sport=sport_l, k=24.0, home_advantage=ha, draw_share=draw_share)

        for g in games_sorted:
            if len(g) < 5:
                continue
            hk, ak, sh, sa = g[1], g[2], g[3], g[4]
            if not hk or not ak:
                continue
            winner = 'home' if sh > sa else ('away' if sa > sh else 'draw')
            model.update(str(hk), str(ak), winner)

        return cls(sport_l, model, aliases)

    def _resolve(self, name: str) -> str:
        fk = _fold_key(name)
        return self.aliases.get(fk, fk)

    def predict(self, home_team: str, away_team: str, min_played: int = 3) -> Optional[Tuple[float, float, float]]:
        if self.model is None:
            return None
        hk = self._resolve(home_team)
        ak = self._resolve(away_team)
        if not hk or not ak:
            return None
        if self.model.matches_played(hk) < min_played or self.model.matches_played(ak) < min_played:
            return None
        return self.model.predict(hk, ak)

    def ratings_pair(self, home_team: str, away_team: str) -> Dict[str, Any]:
        if self.model is None:
            return {}
        hk = self._resolve(home_team)
        ak = self._resolve(away_team)
        return {
            'home': round(self.model.rating(hk), 1),
            'away': round(self.model.rating(ak), 1),
            'home_n': self.model.matches_played(hk),
            'away_n': self.model.matches_played(ak),
        }


# ---------------------------------------------------------------------------
# 5 Sport-Specific Core Statistical Models
# ---------------------------------------------------------------------------

def _poisson_dixon_coles_model(
    sport: str,
    h_ov: Dict[str, Any], a_ov: Dict[str, Any],
    h_vn: Dict[str, Any], a_vn: Dict[str, Any],
    h_st: Optional[Dict[str, Any]], a_st: Optional[Dict[str, Any]],
    h2h_rows: List[Dict[str, Any]],
    home_team: str, away_team: str,
) -> Dict[str, Any]:
    bh, ba, max_g, total_line, rho = _POISSON_PARAMS.get(sport, _POISSON_PARAMS['football'])
    avg_base = (bh + ba) / 2.0

    h_att = _blend_weighted_score(
        h_ov.get('weighted_scored'), h_ov.get('comp_count', 0),
        h_vn.get('weighted_scored'), h_vn.get('comp_count', 0),
        (h_st or {}).get('gf_pg'), (h_st or {}).get('played', 0),
        prior=bh,
    )
    h_def = _blend_weighted_score(
        h_ov.get('weighted_conceded'), h_ov.get('comp_count', 0),
        h_vn.get('weighted_conceded'), h_vn.get('comp_count', 0),
        (h_st or {}).get('ga_pg'), (h_st or {}).get('played', 0),
        prior=ba,
    )
    a_att = _blend_weighted_score(
        a_ov.get('weighted_scored'), a_ov.get('comp_count', 0),
        a_vn.get('weighted_scored'), a_vn.get('comp_count', 0),
        (a_st or {}).get('gf_pg'), (a_st or {}).get('played', 0),
        prior=ba,
    )
    a_def = _blend_weighted_score(
        a_ov.get('weighted_conceded'), a_ov.get('comp_count', 0),
        a_vn.get('weighted_conceded'), a_vn.get('comp_count', 0),
        (a_st or {}).get('ga_pg'), (a_st or {}).get('played', 0),
        prior=bh,
    )

    lh = bh * (h_att / avg_base) * (a_def / avg_base)
    la = ba * (a_att / avg_base) * (h_def / avg_base)

    # Blend in H2H scoring rate when >= 3 H2H meetings exist (up to 15%)
    hh_h, hh_a, hh_n = _h2h_scoring_avg(h2h_rows, home_team, away_team)
    if hh_n >= 3 and hh_h is not None and hh_a is not None:
        hw_frac = min(0.15, hh_n * 0.03)
        lh = (1.0 - hw_frac) * lh + hw_frac * hh_h
        la = (1.0 - hw_frac) * la + hw_frac * hh_a

    # Keep lambdas realistic per sport
    lh = _clamp(lh, 0.25, max_g * 0.72)
    la = _clamp(la, 0.20, max_g * 0.72)

    # Build joint Dixon-Coles matrix
    p_home = p_draw = p_away = p_over = p_btts = 0.0
    best_sc = (0, 0)
    best_p = -1.0
    total_mass = 0.0
    pmf_h = [_poisson_pmf(lh, i) for i in range(max_g + 1)]
    pmf_a = [_poisson_pmf(la, j) for j in range(max_g + 1)]

    for i in range(max_g + 1):
        for j in range(max_g + 1):
            p = pmf_h[i] * pmf_a[j] * _dixon_coles_tau(i, j, lh, la, rho)
            total_mass += p
            if p > best_p:
                best_p = p
                best_sc = (i, j)
            if i > j:
                p_home += p
            elif i == j:
                p_draw += p
            else:
                p_away += p
            if (i + j) > total_line:
                p_over += p
            if i > 0 and j > 0:
                p_btts += p

    if total_mass <= 0:
        total_mass = 1.0
    p_home /= total_mass
    p_draw /= total_mass
    p_away /= total_mass
    p_over /= total_mass
    p_btts /= total_mass

    ou_label = f'Over {total_line}' if p_over >= 0.5 else f'Under {total_line}'
    ou_prob = round(max(p_over, 1.0 - p_over) * 100.0, 1)
    btts_label = None
    btts_prob = None
    if sport == 'football':
        btts_label = 'Yes' if p_btts >= 0.5 else 'No'
        btts_prob = round(max(p_btts, 1.0 - p_btts) * 100.0, 1)

    return {
        'model': 'poisson_ot' if sport == 'hockey' else 'poisson_dixon_coles',
        'probs': (p_home, p_draw, p_away),
        'exact_score': f'{best_sc[0]}-{best_sc[1]}',
        'avg_goals': round(lh + la, 2),
        'lambda_home': round(lh, 3),
        'lambda_away': round(la, 3),
        'over_under': ou_label,
        'over_under_prob': ou_prob,
        'btts': btts_label,
        'btts_prob': btts_prob,
    }


def _gaussian_margin_model(
    sport: str,
    h_ov: Dict[str, Any], a_ov: Dict[str, Any],
    h_vn: Dict[str, Any], a_vn: Dict[str, Any],
    h_st: Optional[Dict[str, Any]], a_st: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    base_pts, home_adv, sigma, has_draw, default_line = _GAUSSIAN_PARAMS.get(
        sport, _GAUSSIAN_PARAMS['basketball']
    )
    h_att = _blend_weighted_score(
        h_ov.get('weighted_scored'), h_ov.get('comp_count', 0),
        h_vn.get('weighted_scored'), h_vn.get('comp_count', 0),
        (h_st or {}).get('gf_pg'), (h_st or {}).get('played', 0),
        prior=base_pts,
    )
    h_def = _blend_weighted_score(
        h_ov.get('weighted_conceded'), h_ov.get('comp_count', 0),
        h_vn.get('weighted_conceded'), h_vn.get('comp_count', 0),
        (h_st or {}).get('ga_pg'), (h_st or {}).get('played', 0),
        prior=base_pts,
    )
    a_att = _blend_weighted_score(
        a_ov.get('weighted_scored'), a_ov.get('comp_count', 0),
        a_vn.get('weighted_scored'), a_vn.get('comp_count', 0),
        (a_st or {}).get('gf_pg'), (a_st or {}).get('played', 0),
        prior=base_pts,
    )
    a_def = _blend_weighted_score(
        a_ov.get('weighted_conceded'), a_ov.get('comp_count', 0),
        a_vn.get('weighted_conceded'), a_vn.get('comp_count', 0),
        (a_st or {}).get('ga_pg'), (a_st or {}).get('played', 0),
        prior=base_pts,
    )

    mu_h = max(0.5, ((h_att + a_def) / 2.0) + home_adv / 2.0)
    mu_a = max(0.5, ((a_att + h_def) / 2.0) - home_adv / 2.0)
    margin = mu_h - mu_a

    if has_draw:
        p_away = _norm_cdf((-0.5 - margin) / sigma)
        p_home = 1.0 - _norm_cdf((0.5 - margin) / sigma)
        p_draw = max(0.01, 1.0 - p_home - p_away)
        p_home, p_draw, p_away = _norm_probs(p_home, p_draw, p_away, two_way=False)
    else:
        p_home = _norm_cdf(margin / sigma)
        p_draw = 0.0
        p_away = 1.0 - p_home
        p_home, p_draw, p_away = _norm_probs(p_home, p_draw, p_away, two_way=True)

    total_est = mu_h + mu_a
    # Compare estimated total against baseline line (rounded .5)
    line = default_line
    total_sigma = sigma * 1.15
    p_over = 1.0 - _norm_cdf((line - total_est) / total_sigma)
    ou_label = f'Over {line}' if p_over >= 0.5 else f'Under {line}'

    return {
        'model': 'gaussian_margin',
        'probs': (p_home, p_draw, p_away),
        'exact_score': f'{int(round(mu_h))}-{int(round(mu_a))}',
        'avg_goals': round(total_est, 1),
        'over_under': ou_label,
        'over_under_prob': round(max(p_over, 1.0 - p_over) * 100.0, 1),
        'btts': None,
        'btts_prob': None,
    }


def _set_markov_model(
    sport: str,
    h_ov: Dict[str, Any], a_ov: Dict[str, Any],
    h_vn: Dict[str, Any], a_vn: Dict[str, Any],
    h_raw: List[Dict[str, Any]], a_raw: List[Dict[str, Any]],
    h_surf_raw: List[Dict[str, Any]], a_surf_raw: List[Dict[str, Any]],
    h_st: Optional[Dict[str, Any]], a_st: Optional[Dict[str, Any]],
    h2h_prob_home: Optional[float],
    league: str = '',
) -> Dict[str, Any]:
    if sport == 'tennis':
        sets_to_win = 3 if _is_grand_slam(league) else 2
        h_sr = _set_ratio(h_raw, 10)
        a_sr = _set_ratio(a_raw, 10)
        h_wr = h_ov.get('weighted_win_rate', 0.5)
        a_wr = a_ov.get('weighted_win_rate', 0.5)
        h_ov_str = 0.55 * h_wr + 0.45 * (h_sr if h_sr is not None else h_wr)
        a_ov_str = 0.55 * a_wr + 0.45 * (a_sr if a_sr is not None else a_wr)

        hs_sr = _set_ratio(h_surf_raw, 10)
        as_sr = _set_ratio(a_surf_raw, 10)
        hs_n = len(h_surf_raw)
        as_n = len(a_surf_raw)
        has_surf = hs_n >= 3 and as_n >= 3 and hs_sr is not None and as_sr is not None

        h_mom_adj = (h_ov.get('momentum', 0.0) - a_ov.get('momentum', 0.0)) * 0.04
        ret_adj = (-0.06 if h_ov.get('retirement_flag') else 0.0) + (0.06 if a_ov.get('retirement_flag') else 0.0)

        diff_ov = h_ov_str - a_ov_str
        num = 0.35 * diff_ov
        den = 0.35
        if has_surf:
            hs_wr = sum(1 for m in h_surf_raw[:10] if m.get('result') == 'W') / max(1, len(h_surf_raw[:10]))
            as_wr = sum(1 for m in a_surf_raw[:10] if m.get('result') == 'W') / max(1, len(a_surf_raw[:10]))
            diff_sf = (0.55 * hs_wr + 0.45 * hs_sr) - (0.55 * as_wr + 0.45 * as_sr)  # type: ignore[operator]
            num += 0.45 * diff_sf
            den += 0.45
        if h2h_prob_home is not None:
            num += 0.12 * (h2h_prob_home - 0.5)
            den += 0.12
        diff = (num / den) + h_mom_adj + ret_adj
        p_set = _clamp(0.5 + diff * 0.65, 0.18, 0.82)
        p_home, dist = _bo_n_dist(p_set, sets_to_win)
        model_name = 'set_tennis_markov'
        line = 2.5 if sets_to_win == 2 else 3.5

    elif sport == 'volleyball':
        sets_to_win = 3
        h_sr = _set_ratio(h_raw, 10, fivb_weight=True)
        a_sr = _set_ratio(a_raw, 10, fivb_weight=True)
        h_str = 0.60 * (h_sr if h_sr is not None else h_ov.get('weighted_win_rate', 0.5)) + 0.40 * h_ov.get('weighted_win_rate', 0.5)
        a_str = 0.60 * (a_sr if a_sr is not None else a_ov.get('weighted_win_rate', 0.5)) + 0.40 * a_ov.get('weighted_win_rate', 0.5)
        if h_st and a_st and h_st.get('ppg') is not None and a_st.get('ppg') is not None:
            sp_diff = (float(h_st['ppg']) - float(a_st['ppg'])) / 3.0
        else:
            sp_diff = 0.0
        diff = (h_str - a_str) * 0.75 + sp_diff * 0.25 + 0.05  # modest home court advantage
        p_set = _clamp(0.5 + diff * 0.65, 0.18, 0.82)
        p_home, dist = _bo_n_dist(p_set, sets_to_win)
        model_name = 'set_volleyball_fivb'
        line = 3.5

    else:
        # Table tennis / badminton / beach volleyball / darts / snooker / esports
        sets_to_win = 3 if sport == 'table_tennis' else 2
        h_sr = _set_ratio(h_raw, 10)
        a_sr = _set_ratio(a_raw, 10)
        h_str = 0.55 * h_ov.get('weighted_win_rate', 0.5) + 0.45 * (h_sr if h_sr is not None else h_ov.get('weighted_win_rate', 0.5))
        a_str = 0.55 * a_ov.get('weighted_win_rate', 0.5) + 0.45 * (a_sr if a_sr is not None else a_ov.get('weighted_win_rate', 0.5))
        diff = (h_str - a_str) + (h_ov.get('momentum', 0.0) - a_ov.get('momentum', 0.0)) * 0.05
        p_set = _clamp(0.5 + diff * 0.60, 0.18, 0.82)
        p_home, dist = _bo_n_dist(p_set, sets_to_win)
        model_name = 'set_generic_markov'
        line = (2.5 if sets_to_win == 2 else 3.5)

    best_sc = max(dist.items(), key=lambda kv: kv[1])[0]
    exp_sets = sum((s[0] + s[1]) * pr for s, pr in dist.items())
    p_over = sum(pr for s, pr in dist.items() if (s[0] + s[1]) > line)
    p_home, _, p_away = _norm_probs(p_home, 0.0, 1.0 - p_home, two_way=True)

    return {
        'model': model_name,
        'probs': (p_home, 0.0, p_away),
        'exact_score': f'{best_sc[0]}-{best_sc[1]}',
        'avg_goals': round(exp_sets, 2),
        'set_prob': round(p_set, 4),
        'over_under': f'Over {line}' if p_over >= 0.5 else f'Under {line}',
        'over_under_prob': round(max(p_over, 1.0 - p_over) * 100.0, 1),
        'btts': None,
        'btts_prob': None,
    }


def _pythagorean_baseball_model(
    h_ov: Dict[str, Any], a_ov: Dict[str, Any],
    h_vn: Dict[str, Any], a_vn: Dict[str, Any],
    h_st: Optional[Dict[str, Any]], a_st: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    exp = 1.83
    base_runs = 4.5
    h_rs = _blend_weighted_score(
        h_ov.get('weighted_scored'), h_ov.get('comp_count', 0),
        h_vn.get('weighted_scored'), h_vn.get('comp_count', 0),
        (h_st or {}).get('gf_pg'), (h_st or {}).get('played', 0),
        prior=base_runs, m0=5.0,
    )
    h_ra = _blend_weighted_score(
        h_ov.get('weighted_conceded'), h_ov.get('comp_count', 0),
        h_vn.get('weighted_conceded'), h_vn.get('comp_count', 0),
        (h_st or {}).get('ga_pg'), (h_st or {}).get('played', 0),
        prior=base_runs, m0=5.0,
    )
    a_rs = _blend_weighted_score(
        a_ov.get('weighted_scored'), a_ov.get('comp_count', 0),
        a_vn.get('weighted_scored'), a_vn.get('comp_count', 0),
        (a_st or {}).get('gf_pg'), (a_st or {}).get('played', 0),
        prior=base_runs, m0=5.0,
    )
    a_ra = _blend_weighted_score(
        a_ov.get('weighted_conceded'), a_ov.get('comp_count', 0),
        a_vn.get('weighted_conceded'), a_vn.get('comp_count', 0),
        (a_st or {}).get('ga_pg'), (a_st or {}).get('played', 0),
        prior=base_runs, m0=5.0,
    )

    sh = (h_rs ** exp) / max(1e-6, (h_rs ** exp) + (h_ra ** exp))
    sa = (a_rs ** exp) / max(1e-6, (a_rs ** exp) + (a_ra ** exp))
    # Log5 head-to-head formula + ~3% MLB home-field edge
    denom = sh * (1.0 - sa) + sa * (1.0 - sh)
    p_home = (sh * (1.0 - sa)) / denom if denom > 0 else 0.5
    p_home = _clamp(p_home + 0.03, 0.15, 0.85)
    p_home, _, p_away = _norm_probs(p_home, 0.0, 1.0 - p_home, two_way=True)

    mu_h = ((h_rs + a_ra) / 2.0) + 0.15
    mu_a = ((a_rs + h_ra) / 2.0) - 0.15
    total = max(2.0, mu_h + mu_a)
    line = 8.5
    p_over = 1.0 - _norm_cdf((line - total) / 3.4)

    return {
        'model': 'pythagorean_log5',
        'probs': (p_home, 0.0, p_away),
        'exact_score': f'{int(round(max(0.0, mu_h)))}-{int(round(max(0.0, mu_a)))}',
        'avg_goals': round(total, 2),
        'over_under': f'Over {line}' if p_over >= 0.5 else f'Under {line}',
        'over_under_prob': round(max(p_over, 1.0 - p_over) * 100.0, 1),
        'btts': None,
        'btts_prob': None,
    }


def _winrate_form_model(
    h_ov: Dict[str, Any], a_ov: Dict[str, Any],
    h2h_prob_home: Optional[float],
) -> Dict[str, Any]:
    diff = (h_ov.get('weighted_win_rate', 0.5) - a_ov.get('weighted_win_rate', 0.5)) * 0.70
    diff += (h_ov.get('momentum', 0.0) - a_ov.get('momentum', 0.0)) * 0.08
    if h2h_prob_home is not None:
        diff += (h2h_prob_home - 0.5) * 0.25
    p_home = _clamp(0.5 + diff, 0.15, 0.85)
    p_home, _, p_away = _norm_probs(p_home, 0.0, 1.0 - p_home, two_way=True)
    return {
        'model': 'winrate_form',
        'probs': (p_home, 0.0, p_away),
        'exact_score': None,
        'avg_goals': None,
        'over_under': None,
        'over_under_prob': None,
        'btts': None,
        'btts_prob': None,
    }


# ---------------------------------------------------------------------------
# Public Entry Point: Multi-Signal Bayesian Ensemble
# ---------------------------------------------------------------------------

def predict_match(
    match: Dict[str, Any],
    h2h_bundle: Dict[str, Any],
    home_standing: Optional[Dict[str, Any]] = None,
    away_standing: Optional[Dict[str, Any]] = None,
    elo_lookup: Optional[EloLookup] = None,
    odds: Optional[Dict[str, Any]] = None,
    sofascore: Optional[Dict[str, Any]] = None,
    today_date: Any = None,
) -> Dict[str, Any]:
    """Produce a complete sport-specific 1X2/2-way prediction with transparent breakdown."""
    from datetime import date as _date
    today = today_date or _date.today()

    sport = (match.get('sport') or 'football').lower()
    two_way = sport in _TWO_WAY_SPORTS
    home_team = str(match.get('home_team') or '')
    away_team = str(match.get('away_team') or '')
    league = str(match.get('league') or match.get('raw_league') or '')
    comp_type = match.get('competition_type') or cc.classify_competition(
        league, country=str(match.get('country') or ''), sport=sport
    )
    ref_ts = match.get('kickoff_ts')

    h_raw_ov = h2h_bundle.get('home_overall') or []
    a_raw_ov = h2h_bundle.get('away_overall') or []
    h_raw_vn = h2h_bundle.get('home_venue') or []
    a_raw_vn = h2h_bundle.get('away_venue') or []
    h_raw_sf = h2h_bundle.get('home_surface') or []
    a_raw_sf = h2h_bundle.get('away_surface') or []
    h2h_rows = h2h_bundle.get('h2h_overall') or []

    # Summarize last 10 matches with competition hierarchy & rest/fatigue
    h_ov = cc.summarize_last_n(h_raw_ov, n=10, target_type=comp_type, target_comp=league, sport=sport, ref_ts=ref_ts)
    a_ov = cc.summarize_last_n(a_raw_ov, n=10, target_type=comp_type, target_comp=league, sport=sport, ref_ts=ref_ts)
    h_vn = cc.summarize_last_n(h_raw_vn, n=10, target_type=comp_type, target_comp=league, sport=sport, ref_ts=ref_ts)
    a_vn = cc.summarize_last_n(a_raw_vn, n=10, target_type=comp_type, target_comp=league, sport=sport, ref_ts=ref_ts)

    # Recency-weighted H2H signal
    h2h_probs, h2h_eff = _h2h_signal_probs(h2h_rows, home_team, away_team, two_way, today)
    h2h_prob_home = h2h_probs[0] if h2h_probs else None

    # 1. Core sport-specific statistical model
    if sport in _POISSON_PARAMS:
        stat = _poisson_dixon_coles_model(
            sport, h_ov, a_ov, h_vn, a_vn,
            home_standing, away_standing, h2h_rows, home_team, away_team,
        )
    elif sport in _GAUSSIAN_PARAMS:
        stat = _gaussian_margin_model(
            sport, h_ov, a_ov, h_vn, a_vn, home_standing, away_standing,
        )
    elif sport in _SET_SPORTS:
        stat = _set_markov_model(
            sport, h_ov, a_ov, h_vn, a_vn,
            h_raw_ov, a_raw_ov, h_raw_sf, a_raw_sf,
            home_standing, away_standing, h2h_prob_home, league=league,
        )
    elif sport == 'baseball':
        stat = _pythagorean_baseball_model(h_ov, a_ov, h_vn, a_vn, home_standing, away_standing)
    else:
        stat = _winrate_form_model(h_ov, a_ov, h2h_prob_home)

    signals: Dict[str, Tuple[float, float, float]] = {'stat_model': stat['probs']}
    base_draw = stat['probs'][1] if not two_way else 0.0

    # 2. Sharp market signal + steam line movement
    odds_d = odds or {}
    mkt = _market_probs(
        odds_d.get('home_odds'), odds_d.get('draw_odds'), odds_d.get('away_odds'),
        two_way=two_way,
    )
    if mkt is not None:
        signals['market'] = mkt
    steam_pct = None
    open_mkt = _market_probs(
        odds_d.get('opening_home'), odds_d.get('opening_draw'), odds_d.get('opening_away'),
        two_way=two_way,
    )
    if mkt is not None and open_mkt is not None:
        steam_pct = round((mkt[0] - open_mkt[0]) * 100.0, 2)

    # 3. Last-10 competition-weighted form signal
    if h_ov['comp_count'] > 0 and a_ov['comp_count'] > 0:
        f_diff = (h_ov['weighted_win_rate'] - a_ov['weighted_win_rate']) * 0.72
        if h_vn['comp_count'] > 0 and a_vn['comp_count'] > 0:
            f_diff = 0.60 * f_diff + 0.40 * (h_vn['weighted_win_rate'] - a_vn['weighted_win_rate']) * 0.72
        f_diff += (h_ov['momentum'] - a_ov['momentum']) * 0.06
        if two_way:
            fh = _clamp(0.5 + f_diff * 0.5, 0.12, 0.88)
            signals['form10'] = _norm_probs(fh, 0.0, 1.0 - fh, True)
        else:
            rem = max(0.35, 1.0 - base_draw)
            fh_share = _clamp(0.5 + f_diff * 0.5, 0.12, 0.88)
            signals['form10'] = _norm_probs(fh_share * rem, base_draw, (1.0 - fh_share) * rem, False)

    # 4. Live league standings signal
    if home_standing and away_standing:
        rp_diff = float(home_standing.get('rank_pct', 0.5)) - float(away_standing.get('rank_pct', 0.5))
        hp, ap = home_standing.get('ppg'), away_standing.get('ppg')
        if hp is not None and ap is not None:
            ppg_max = max(1.0, float(hp), float(ap), 2.5 if sport == 'football' else 1.0)
            s_diff = 0.55 * rp_diff + 0.45 * ((float(hp) - float(ap)) / ppg_max)
        else:
            s_diff = rp_diff
        if two_way:
            sh = _clamp(0.5 + s_diff * 0.42, 0.15, 0.85)
            signals['standings'] = _norm_probs(sh, 0.0, 1.0 - sh, True)
        else:
            rem = max(0.35, 1.0 - base_draw)
            sh_share = _clamp(0.5 + s_diff * 0.42, 0.15, 0.85)
            signals['standings'] = _norm_probs(sh_share * rem, base_draw, (1.0 - sh_share) * rem, False)

    # 5. Recency-weighted H2H signal
    if h2h_probs is not None:
        signals['h2h'] = h2h_probs

    # 6. Chronological Elo signal
    elo_meta: Dict[str, Any] = {}
    if elo_lookup is not None:
        ep = elo_lookup.predict(home_team, away_team)
        if ep is not None:
            if two_way:
                ep_tot = ep[0] + ep[2]
                signals['elo'] = _norm_probs(ep[0] / ep_tot, 0.0, ep[2] / ep_tot, True) if ep_tot > 0 else (0.5, 0.0, 0.5)
            else:
                signals['elo'] = _norm_probs(ep[0], ep[1], ep[2], False)
            elo_meta = elo_lookup.ratings_pair(home_team, away_team)

    # 7. SofaScore Fan Vote signal
    ss_d = sofascore or {}
    if ss_d.get('sofascore_found') and ss_d.get('sofascore_home_win_prob') is not None:
        try:
            ssh = float(ss_d['sofascore_home_win_prob']) / 100.0
            ssd = float(ss_d.get('sofascore_draw_prob') or 0.0) / 100.0
            ssa = float(ss_d['sofascore_away_win_prob']) / 100.0
            signals['sofascore'] = _norm_probs(ssh, ssd, ssa, two_way=two_way)
        except (TypeError, ValueError):
            pass

    # Choose sport-specific ensemble weights and renormalize over available signals
    if sport == 'tennis':
        w_map = _ENSEMBLE_WEIGHTS_TENNIS
    elif sport == 'baseball':
        w_map = _ENSEMBLE_WEIGHTS_BASEBALL
    else:
        w_map = _ENSEMBLE_WEIGHTS_DEFAULT

    eh = ed = ea = w_tot = 0.0
    for sig_name, probs in signals.items():
        w = w_map.get(sig_name, 0.0)
        if w <= 0:
            continue
        eh += w * probs[0]
        ed += w * probs[1]
        ea += w * probs[2]
        w_tot += w
    if w_tot > 0:
        eh, ed, ea = _norm_probs(eh / w_tot, ed / w_tot, ea / w_tot, two_way=two_way)
    else:
        eh, ed, ea = stat['probs']

    # Fatigue adjustment (away_fatigue - home_fatigue shifts toward fresher side)
    fatigue_diff = (a_ov.get('fatigue_penalty', 0.0) - h_ov.get('fatigue_penalty', 0.0)) * 0.50
    if abs(fatigue_diff) > 1e-4:
        eh = _clamp(eh + fatigue_diff, 0.05, 0.94)
        ea = _clamp(ea - fatigue_diff, 0.05, 0.94)
        eh, ed, ea = _norm_probs(eh, ed, ea, two_way=two_way)

    # Competition-context uncertainty dampening (cup rotation risk) + low-sample shrinkage
    unc = cc.cup_uncertainty_factor(comp_type)
    min_sample = min(h_ov['comp_count'], a_ov['comp_count'])
    if min_sample < 4:
        unc *= (0.78 + 0.055 * min_sample)
    if unc < 0.999:
        prior_h, prior_d, prior_a = (0.5, 0.0, 0.5) if two_way else (0.40, 0.25, 0.35)
        eh = unc * eh + (1.0 - unc) * prior_h
        ed = unc * ed + (1.0 - unc) * prior_d
        ea = unc * ea + (1.0 - unc) * prior_a
        eh, ed, ea = _norm_probs(eh, ed, ea, two_way=two_way)

    hp_i, dp_i, ap_i = _round_int_probs(eh, ed, ea, two_way=two_way)
    if two_way:
        if hp_i >= ap_i:
            prediction, favorite, fav_prob = '1', 'home', float(hp_i)
        else:
            prediction, favorite, fav_prob = '2', 'away', float(ap_i)
    else:
        best_val = max(hp_i, dp_i or 0, ap_i)
        if best_val == hp_i:
            prediction, favorite, fav_prob = '1', 'home', float(hp_i)
        elif best_val == (dp_i or 0):
            prediction = 'X'
            favorite = 'home' if hp_i >= ap_i else 'away'
            fav_prob = float(max(hp_i, ap_i))
        else:
            prediction, favorite, fav_prob = '2', 'away', float(ap_i)

    gap = abs(hp_i - ap_i)
    fair_odds = {
        'home': round(100.0 / hp_i, 2) if hp_i > 0 else None,
        'draw': round(100.0 / dp_i, 2) if (dp_i and dp_i > 0) else None,
        'away': round(100.0 / ap_i, 2) if ap_i > 0 else None,
    }

    # Sub-model breakdown rounded for transparency
    sub_models = {
        k: {'home': round(v[0] * 100.0, 1), 'draw': round(v[1] * 100.0, 1) if not two_way else None, 'away': round(v[2] * 100.0, 1)}
        for k, v in signals.items()
    }

    return {
        'prediction': prediction,
        'probability': float(max(hp_i, dp_i or 0, ap_i)),
        'home_prob': hp_i,
        'draw_prob': dp_i,
        'away_prob': ap_i,
        'favorite': favorite,
        'fav_prob': fav_prob,
        'gap': gap,
        'exact_score': stat.get('exact_score'),
        'avg_goals': stat.get('avg_goals'),
        'over_under': stat.get('over_under'),
        'over_under_prob': stat.get('over_under_prob'),
        'btts': stat.get('btts'),
        'btts_prob': stat.get('btts_prob'),
        'fair_odds': fair_odds,
        'confidence': round(float(max(hp_i, dp_i or 0, ap_i)), 1),
        'pickly_engine': {
            'version': 'pickly_v1',
            'model': stat.get('model'),
            'competition_type': comp_type,
            'uncertainty_factor': round(unc, 3),
            'signals_used': sorted(signals.keys()),
            'sub_models': sub_models,
            'steam_pct': steam_pct,
            'elo': elo_meta,
            'h2h_effective_n': round(h2h_eff, 2),
            'home_10': h_ov,
            'away_10': a_ov,
            'home_venue_10': h_vn,
            'away_venue_10': a_vn,
            'standings': {
                'home': home_standing,
                'away': away_standing,
            } if (home_standing or away_standing) else None,
            'fatigue': {
                'home_days_rest': h_ov.get('days_since_last'),
                'away_days_rest': a_ov.get('days_since_last'),
                'home_matches_7d': h_ov.get('matches_7d'),
                'away_matches_7d': a_ov.get('matches_7d'),
                'home_penalty': h_ov.get('fatigue_penalty'),
                'away_penalty': a_ov.get('fatigue_penalty'),
            },
            'over_under': stat.get('over_under'),
            'over_under_prob': stat.get('over_under_prob'),
            'btts': stat.get('btts'),
            'btts_prob': stat.get('btts_prob'),
            'fair_odds': fair_odds,
        },
    }


__all__ = ['EloLookup', 'predict_match']
