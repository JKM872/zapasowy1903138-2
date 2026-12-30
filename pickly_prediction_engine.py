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
import re
from typing import Any, Dict, List, Optional, Tuple

import competition_classifier as cc
import elo_ratings as er
import recency

ENGINE_VERSION = 'pickly_v2'
LEARNED_PARAMS_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), 'outputs', 'pickly_learned_params.json'
)
_LEARNED_CACHE: Dict[str, Any] = {'path': None, 'mtime': None, 'data': {}}
_PICKLY_FILE_CACHE: Dict[Tuple[str, str], Tuple[float, List[Dict[str, Any]]]] = {}
_LS_DAY_CACHE: Dict[Tuple[str, str], Tuple[float, List[Dict[str, Any]], Dict[str, Any]]] = {}


def load_learned_params(path: Optional[str] = None, force: bool = False) -> Dict[str, Any]:
    """Load promoted self-learned parameters from JSON with mtime caching."""
    target = path or LEARNED_PARAMS_PATH
    if not target or not os.path.isfile(target):
        return {}
    try:
        mtime = os.path.getmtime(target)
    except OSError:
        return {}
    if not force and _LEARNED_CACHE['path'] == target and _LEARNED_CACHE['mtime'] == mtime:
        return _LEARNED_CACHE['data']
    try:
        with open(target, encoding='utf-8') as fh:
            data = json.load(fh)
        if not isinstance(data, dict):
            data = {}
    except (OSError, ValueError):
        data = {}
    _LEARNED_CACHE['path'] = target
    _LEARNED_CACHE['mtime'] = mtime
    _LEARNED_CACHE['data'] = data
    return data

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
    'market': 0.32,
    'stat_model': 0.22,
    'season_form': 0.12,
    'form10': 0.08,
    'standings': 0.07,
    'h2h': 0.05,
    'elo': 0.07,
    'sofascore_rating': 0.04,
    'sofascore': 0.03,
}
_ENSEMBLE_WEIGHTS_TENNIS: Dict[str, float] = {
    'market': 0.34,
    'stat_model': 0.22,
    'season_form': 0.10,
    'form10': 0.09,
    'h2h': 0.07,
    'elo': 0.09,
    'sofascore_rating': 0.06,
    'sofascore': 0.03,
}
_ENSEMBLE_WEIGHTS_BASEBALL: Dict[str, float] = {
    'market': 0.42,
    'stat_model': 0.20,
    'season_form': 0.12,
    'standings': 0.09,
    'elo': 0.09,
    'h2h': 0.05,
    'sofascore': 0.03,
}
_DEFAULT_SOFASCORE_TEMP = 2.6
MIN_FINAL_TEMP = 0.95
MAX_SOFASCORE_WEIGHT = 0.10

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


def _apply_temperature(
    probs: Tuple[float, float, float],
    temp: float,
    two_way: bool,
) -> Tuple[float, float, float]:
    """Temperature scaling in log-probability space (temp > 1 softens overconfidence)."""
    t = max(0.25, min(6.0, float(temp or 1.0)))
    if abs(t - 1.0) < 1e-4:
        return _norm_probs(probs[0], probs[1], probs[2], two_way=two_way)
    inv_t = 1.0 / t
    ph = max(1e-6, probs[0]) ** inv_t
    pa = max(1e-6, probs[2]) ** inv_t
    pd = 0.0 if two_way else (max(1e-6, probs[1]) ** inv_t)
    return _norm_probs(ph, pd, pa, two_way=two_way)


def _blend_weighted_score(
    ov_val: Optional[float], ov_n: int,
    vn_val: Optional[float], vn_n: int,
    st_val: Optional[float], st_n: int,
    prior: float,
    m0: float = 4.0,
    se_val: Optional[float] = None,
    se_n: int = 0,
) -> float:
    """Blend full-season (35%), last-10 (30%), venue (22%), and standings (13%) with EB shrinkage."""
    num = 0.0
    den = 0.0
    if se_val is not None and se_n > 0:
        w = 0.35 * min(1.0, se_n / 12.0)
        num += w * se_val
        den += w
    if ov_val is not None and ov_n > 0:
        w = (0.30 if (se_val is not None and se_n > 0) else 0.50) * min(1.0, ov_n / 6.0)
        num += w * ov_val
        den += w
    if vn_val is not None and vn_n > 0:
        w = (0.22 if (se_val is not None and se_n > 0) else 0.35) * min(1.0, vn_n / 4.0)
        num += w * vn_val
        den += w
    if st_val is not None and st_n > 0:
        w = (0.13 if (se_val is not None and se_n > 0) else 0.15) * min(1.0, st_n / 8.0)
        num += w * st_val
        den += w
    if den <= 0.0:
        return prior
    obs = num / den
    eff_n = min(18.0, se_n * 0.45 + ov_n * 0.55 + vn_n * 0.35 + st_n * 0.15)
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
    base_draw: Optional[float] = None,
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
    ph2, pa2 = ih / tot, ia / tot
    if not two_way and base_draw is not None and 0.0 < base_draw < 0.6:
        return _norm_probs(ph2 * (1.0 - base_draw), base_draw, pa2 * (1.0 - base_draw), two_way=False)
    return ph2, 0.0, pa2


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
    def for_sport(
        cls,
        sport: str,
        root: Optional[str] = None,
        learned_params: Optional[Dict[str, Any]] = None,
    ) -> 'EloLookup':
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
        lp = learned_params if learned_params is not None else load_learned_params()
        elo_cfg = ((lp.get('sports') or {}).get(sport_l) or {}).get('elo') or {}

        default_ds = (draws / total) if (has_draw and total > 0) else 0.0
        default_ha = 0.0 if sport_l in _TWO_WAY_SPORTS - {'basketball', 'american_football'} else (40.0 if has_draw else 20.0)
        k_val = float(elo_cfg.get('k_factor', 24.0))
        ha_val = float(elo_cfg.get('home_adv', default_ha))
        ds_val = float(elo_cfg.get('draw_share', default_ds)) if has_draw else 0.0
        # Keep regulation draw share realistic if replay store uses final OT scores (e.g. hockey)
        if has_draw and ds_val <= 0.02 and sport_l in ('football', 'handball', 'rugby'):
            ds_val = {'football': 0.25, 'handball': 0.08, 'rugby': 0.04}[sport_l]
        elif sport_l == 'hockey' and ds_val <= 0.05:
            ds_val = 0.20
        model = er.EloModel(sport=sport_l, k=k_val, home_advantage=ha_val, draw_share=ds_val)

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
    h_se: Optional[Dict[str, Any]] = None,
    a_se: Optional[Dict[str, Any]] = None,
    core_cfg: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    bh, ba, max_g, total_line, rho = _POISSON_PARAMS.get(sport, _POISSON_PARAMS['football'])
    cfg = core_cfg or {}
    bh = float(cfg.get('base_home', bh))
    ba = float(cfg.get('base_away', ba))
    rho = float(cfg.get('rho_dc', rho))
    m0 = float(cfg.get('m0', 4.0))
    avg_base = max(0.2, (bh + ba) / 2.0)

    def _rel_factor(
        ov_val: Optional[float], ov_n: int,
        vn_val: Optional[float], vn_n: int,
        st_val: Optional[float], st_n: int,
        se_val: Optional[float], se_n: int,
        ov_base: float, vn_base: float,
    ) -> float:
        ob = max(0.2, float(ov_base))
        vb = max(0.2, float(vn_base))
        return _blend_weighted_score(
            (float(ov_val) / ob) if ov_val is not None else None, ov_n,
            (float(vn_val) / vb) if vn_val is not None else None, vn_n,
            (float(st_val) / ob) if st_val is not None else None, st_n,
            prior=1.0, m0=m0,
            se_val=(float(se_val) / ob) if se_val is not None else None, se_n=se_n,
        )

    h_att_rel = _rel_factor(
        h_ov.get('weighted_scored'), h_ov.get('comp_count', 0),
        h_vn.get('weighted_scored'), h_vn.get('comp_count', 0),
        (h_st or {}).get('gf_pg'), (h_st or {}).get('played', 0),
        (h_se or {}).get('weighted_scored'), (h_se or {}).get('comp_count', 0),
        ov_base=avg_base, vn_base=bh,
    )
    h_def_rel = _rel_factor(
        h_ov.get('weighted_conceded'), h_ov.get('comp_count', 0),
        h_vn.get('weighted_conceded'), h_vn.get('comp_count', 0),
        (h_st or {}).get('ga_pg'), (h_st or {}).get('played', 0),
        (h_se or {}).get('weighted_conceded'), (h_se or {}).get('comp_count', 0),
        ov_base=avg_base, vn_base=ba,
    )
    a_att_rel = _rel_factor(
        a_ov.get('weighted_scored'), a_ov.get('comp_count', 0),
        a_vn.get('weighted_scored'), a_vn.get('comp_count', 0),
        (a_st or {}).get('gf_pg'), (a_st or {}).get('played', 0),
        (a_se or {}).get('weighted_scored'), (a_se or {}).get('comp_count', 0),
        ov_base=avg_base, vn_base=ba,
    )
    a_def_rel = _rel_factor(
        a_ov.get('weighted_conceded'), a_ov.get('comp_count', 0),
        a_vn.get('weighted_conceded'), a_vn.get('comp_count', 0),
        (a_st or {}).get('ga_pg'), (a_st or {}).get('played', 0),
        (a_se or {}).get('weighted_conceded'), (a_se or {}).get('comp_count', 0),
        ov_base=avg_base, vn_base=bh,
    )

    lh = bh * h_att_rel * a_def_rel
    la = ba * a_att_rel * h_def_rel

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
    h_se: Optional[Dict[str, Any]] = None,
    a_se: Optional[Dict[str, Any]] = None,
    core_cfg: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    base_pts, home_adv, sigma, has_draw, default_line = _GAUSSIAN_PARAMS.get(
        sport, _GAUSSIAN_PARAMS['basketball']
    )
    cfg = core_cfg or {}
    base_pts = float(cfg.get('base_pts', base_pts))
    home_adv = float(cfg.get('home_adv', home_adv))
    sigma = max(1.0, float(cfg.get('sigma', sigma)))
    draw_width = max(0.25, float(cfg.get('draw_width', 0.5)))
    m0 = float(cfg.get('m0', 4.0))

    h_att = _blend_weighted_score(
        h_ov.get('weighted_scored'), h_ov.get('comp_count', 0),
        h_vn.get('weighted_scored'), h_vn.get('comp_count', 0),
        (h_st or {}).get('gf_pg'), (h_st or {}).get('played', 0),
        prior=base_pts, m0=m0,
        se_val=(h_se or {}).get('weighted_scored'), se_n=(h_se or {}).get('comp_count', 0),
    )
    h_def = _blend_weighted_score(
        h_ov.get('weighted_conceded'), h_ov.get('comp_count', 0),
        h_vn.get('weighted_conceded'), h_vn.get('comp_count', 0),
        (h_st or {}).get('ga_pg'), (h_st or {}).get('played', 0),
        prior=base_pts, m0=m0,
        se_val=(h_se or {}).get('weighted_conceded'), se_n=(h_se or {}).get('comp_count', 0),
    )
    a_att = _blend_weighted_score(
        a_ov.get('weighted_scored'), a_ov.get('comp_count', 0),
        a_vn.get('weighted_scored'), a_vn.get('comp_count', 0),
        (a_st or {}).get('gf_pg'), (a_st or {}).get('played', 0),
        prior=base_pts, m0=m0,
        se_val=(a_se or {}).get('weighted_scored'), se_n=(a_se or {}).get('comp_count', 0),
    )
    a_def = _blend_weighted_score(
        a_ov.get('weighted_conceded'), a_ov.get('comp_count', 0),
        a_vn.get('weighted_conceded'), a_vn.get('comp_count', 0),
        (a_st or {}).get('ga_pg'), (a_st or {}).get('played', 0),
        prior=base_pts, m0=m0,
        se_val=(a_se or {}).get('weighted_conceded'), se_n=(a_se or {}).get('comp_count', 0),
    )

    mu_h = max(0.5, ((h_att + a_def) / 2.0) + home_adv / 2.0)
    mu_a = max(0.5, ((a_att + h_def) / 2.0) - home_adv / 2.0)
    margin = mu_h - mu_a

    if has_draw:
        p_away = _norm_cdf((-draw_width - margin) / sigma)
        p_home = 1.0 - _norm_cdf((draw_width - margin) / sigma)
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
    core_cfg: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    cfg = core_cfg or {}
    sr_w = float(cfg.get('sr_weight', 0.45))
    if sport == 'tennis':
        sets_to_win = 3 if _is_grand_slam(league) else 2
        h_sr = _set_ratio(h_raw, 15)
        a_sr = _set_ratio(a_raw, 15)
        h_wr = h_ov.get('weighted_win_rate', 0.5)
        a_wr = a_ov.get('weighted_win_rate', 0.5)
        h_ov_str = (1.0 - sr_w) * h_wr + sr_w * (h_sr if h_sr is not None else h_wr)
        a_ov_str = (1.0 - sr_w) * a_wr + sr_w * (a_sr if a_sr is not None else a_wr)

        hs_sr = _set_ratio(h_surf_raw, 20)
        as_sr = _set_ratio(a_surf_raw, 20)
        hs_n = len(h_surf_raw)
        as_n = len(a_surf_raw)
        has_surf = hs_n >= 3 and as_n >= 3 and hs_sr is not None and as_sr is not None

        h_mom_adj = (h_ov.get('momentum', 0.0) - a_ov.get('momentum', 0.0)) * 0.04
        ret_adj = (-0.06 if h_ov.get('retirement_flag') else 0.0) + (0.06 if a_ov.get('retirement_flag') else 0.0)

        diff_ov = h_ov_str - a_ov_str
        num = 0.35 * diff_ov
        den = 0.35
        if has_surf:
            hs_wr = sum(1 for m in h_surf_raw[:15] if m.get('result') == 'W') / max(1, len(h_surf_raw[:15]))
            as_wr = sum(1 for m in a_surf_raw[:15] if m.get('result') == 'W') / max(1, len(a_surf_raw[:15]))
            diff_sf = (0.55 * hs_wr + 0.45 * hs_sr) - (0.55 * as_wr + 0.45 * as_sr)  # type: ignore[operator]
            num += 0.45 * diff_sf
            den += 0.45
        if h2h_prob_home is not None:
            num += 0.12 * (h2h_prob_home - 0.5)
            den += 0.12
        diff = (num / den) + h_mom_adj + ret_adj
        set_scale = float(cfg.get('set_scale', 0.65))
        p_set = _clamp(0.5 + diff * set_scale, 0.18, 0.82)
        p_home, dist = _bo_n_dist(p_set, sets_to_win)
        model_name = 'set_tennis_markov'
        line = 2.5 if sets_to_win == 2 else 3.5

    elif sport == 'volleyball':
        sets_to_win = 3
        h_sr = _set_ratio(h_raw, 15, fivb_weight=True)
        a_sr = _set_ratio(a_raw, 15, fivb_weight=True)
        v_sr_w = float(cfg.get('sr_weight', 0.60))
        h_str = v_sr_w * (h_sr if h_sr is not None else h_ov.get('weighted_win_rate', 0.5)) + (1.0 - v_sr_w) * h_ov.get('weighted_win_rate', 0.5)
        a_str = v_sr_w * (a_sr if a_sr is not None else a_ov.get('weighted_win_rate', 0.5)) + (1.0 - v_sr_w) * a_ov.get('weighted_win_rate', 0.5)
        if h_st and a_st and h_st.get('ppg') is not None and a_st.get('ppg') is not None:
            sp_diff = (float(h_st['ppg']) - float(a_st['ppg'])) / 3.0
        else:
            sp_diff = 0.0
        ha = float(cfg.get('home_adv', 0.05))
        set_scale = float(cfg.get('set_scale', 0.65))
        diff = (h_str - a_str) * 0.75 + sp_diff * 0.25 + ha
        p_set = _clamp(0.5 + diff * set_scale, 0.18, 0.82)
        p_home, dist = _bo_n_dist(p_set, sets_to_win)
        model_name = 'set_volleyball_fivb'
        line = 3.5

    else:
        sets_to_win = 3 if sport == 'table_tennis' else 2
        h_sr = _set_ratio(h_raw, 15)
        a_sr = _set_ratio(a_raw, 15)
        h_str = (1.0 - sr_w) * h_ov.get('weighted_win_rate', 0.5) + sr_w * (h_sr if h_sr is not None else h_ov.get('weighted_win_rate', 0.5))
        a_str = (1.0 - sr_w) * a_ov.get('weighted_win_rate', 0.5) + sr_w * (a_sr if a_sr is not None else a_ov.get('weighted_win_rate', 0.5))
        ha = float(cfg.get('home_adv', 0.0))
        set_scale = float(cfg.get('set_scale', 0.60))
        diff = (h_str - a_str) + (h_ov.get('momentum', 0.0) - a_ov.get('momentum', 0.0)) * 0.05 + ha
        p_set = _clamp(0.5 + diff * set_scale, 0.18, 0.82)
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
    h_se: Optional[Dict[str, Any]] = None,
    a_se: Optional[Dict[str, Any]] = None,
    core_cfg: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    cfg = core_cfg or {}
    exp = float(cfg.get('pyth_exp', 1.83))
    ha = float(cfg.get('home_adv', 0.03))
    m0 = float(cfg.get('m0', 5.0))
    base_runs = 4.5
    h_rs = _blend_weighted_score(
        h_ov.get('weighted_scored'), h_ov.get('comp_count', 0),
        h_vn.get('weighted_scored'), h_vn.get('comp_count', 0),
        (h_st or {}).get('gf_pg'), (h_st or {}).get('played', 0),
        prior=base_runs, m0=m0,
        se_val=(h_se or {}).get('weighted_scored'), se_n=(h_se or {}).get('comp_count', 0),
    )
    h_ra = _blend_weighted_score(
        h_ov.get('weighted_conceded'), h_ov.get('comp_count', 0),
        h_vn.get('weighted_conceded'), h_vn.get('comp_count', 0),
        (h_st or {}).get('ga_pg'), (h_st or {}).get('played', 0),
        prior=base_runs, m0=m0,
        se_val=(h_se or {}).get('weighted_conceded'), se_n=(h_se or {}).get('comp_count', 0),
    )
    a_rs = _blend_weighted_score(
        a_ov.get('weighted_scored'), a_ov.get('comp_count', 0),
        a_vn.get('weighted_scored'), a_vn.get('comp_count', 0),
        (a_st or {}).get('gf_pg'), (a_st or {}).get('played', 0),
        prior=base_runs, m0=m0,
        se_val=(a_se or {}).get('weighted_scored'), se_n=(a_se or {}).get('comp_count', 0),
    )
    a_ra = _blend_weighted_score(
        a_ov.get('weighted_conceded'), a_ov.get('comp_count', 0),
        a_vn.get('weighted_conceded'), a_vn.get('comp_count', 0),
        (a_st or {}).get('ga_pg'), (a_st or {}).get('played', 0),
        prior=base_runs, m0=m0,
        se_val=(a_se or {}).get('weighted_conceded'), se_n=(a_se or {}).get('comp_count', 0),
    )

    sh = (h_rs ** exp) / max(1e-6, (h_rs ** exp) + (h_ra ** exp))
    sa = (a_rs ** exp) / max(1e-6, (a_rs ** exp) + (a_ra ** exp))
    # Log5 head-to-head formula + MLB home-field edge
    denom = sh * (1.0 - sa) + sa * (1.0 - sh)
    p_home = (sh * (1.0 - sa)) / denom if denom > 0 else 0.5
    p_home = _clamp(p_home + ha, 0.15, 0.85)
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
    sofascore_deep: Optional[Dict[str, Any]] = None,
    learned_params: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Produce a complete sport-specific 1X2/2-way prediction (pickly_v2)."""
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

    lp = learned_params if learned_params is not None else load_learned_params()
    sp_lp = ((lp.get('sports') or {}).get(sport)) or {}
    core_cfg = sp_lp.get('core') or {}
    learned_version = sp_lp.get('version') or (lp.get('updated_at') if sp_lp else None)

    h_raw_ov = h2h_bundle.get('home_overall') or []
    a_raw_ov = h2h_bundle.get('away_overall') or []
    h_raw_vn = h2h_bundle.get('home_venue') or []
    a_raw_vn = h2h_bundle.get('away_venue') or []
    h_raw_sf = h2h_bundle.get('home_surface') or []
    a_raw_sf = h2h_bundle.get('away_surface') or []
    h2h_rows = h2h_bundle.get('h2h_overall') or []
    h2h_venue = h2h_bundle.get('h2h_venue') or []
    h2h_surface = h2h_bundle.get('h2h_surface') or []

    # Summarize BOTH last-10 and FULL SEASON with competition hierarchy & rest/fatigue
    h_ov = cc.summarize_last_n(h_raw_ov, n=10, target_type=comp_type, target_comp=league, sport=sport, ref_ts=ref_ts)
    a_ov = cc.summarize_last_n(a_raw_ov, n=10, target_type=comp_type, target_comp=league, sport=sport, ref_ts=ref_ts)
    h_vn = cc.summarize_last_n(h_raw_vn, n=10, target_type=comp_type, target_comp=league, sport=sport, ref_ts=ref_ts)
    a_vn = cc.summarize_last_n(a_raw_vn, n=10, target_type=comp_type, target_comp=league, sport=sport, ref_ts=ref_ts)
    h_se = cc.summarize_season(h_raw_ov, target_type=comp_type, target_comp=league, sport=sport, ref_ts=ref_ts, today_date=today)
    a_se = cc.summarize_season(a_raw_ov, target_type=comp_type, target_comp=league, sport=sport, ref_ts=ref_ts, today_date=today)
    h2h_full = cc.summarize_h2h_full(h2h_rows, h2h_venue, h2h_surface, home_team, away_team, today_date=today)

    ss_deep = sofascore_deep or {}

    # Fill missing standings from SofaScore pregame-form when Livesport has none
    if (not home_standing or not away_standing) and ss_deep.get('home_position') and ss_deep.get('away_position'):
        hp_pos, ap_pos = int(ss_deep['home_position']), int(ss_deep['away_position'])
        max_pos = max(hp_pos, ap_pos, 16)
        denom = max(1, max_pos - 1)
        home_standing = home_standing or {
            'rank': hp_pos, 'total_teams': max_pos,
            'rank_pct': round(max(0.0, min(1.0, 1.0 - (hp_pos - 1) / denom)), 4),
            'points': ss_deep.get('home_points'), 'ppg': None, 'played': 0, 'source': 'sofascore',
        }
        away_standing = away_standing or {
            'rank': ap_pos, 'total_teams': max_pos,
            'rank_pct': round(max(0.0, min(1.0, 1.0 - (ap_pos - 1) / denom)), 4),
            'points': ss_deep.get('away_points'), 'ppg': None, 'played': 0, 'source': 'sofascore',
        }

    # Recency-weighted H2H signal (overall + venue + tennis surface + SofaScore teamDuel fallback)
    h2h_probs, h2h_eff = _h2h_signal_probs(h2h_rows, home_team, away_team, two_way, today)
    if h2h_probs is not None and (h2h_full.get('venue_total') or 0) >= 2:
        vh, va = float(h2h_full['venue_home_wins']), float(h2h_full['venue_away_wins'])
        vt = float(h2h_full['venue_total'])
        vp = _norm_probs((vh + 0.8) / (vt + 1.6), h2h_probs[1], (va + 0.8) / (vt + 1.6), two_way=two_way)
        h2h_probs = _norm_probs(0.75 * h2h_probs[0] + 0.25 * vp[0], 0.75 * h2h_probs[1] + 0.25 * vp[1], 0.75 * h2h_probs[2] + 0.25 * vp[2], two_way=two_way)
    if h2h_probs is not None and sport == 'tennis' and (h2h_full.get('surface_total') or 0) >= 2:
        sh_w, sa_w = float(h2h_full['surface_home_wins']), float(h2h_full['surface_away_wins'])
        st_n = float(h2h_full['surface_total'])
        sp_p = _norm_probs((sh_w + 0.7) / (st_n + 1.4), 0.0, (sa_w + 0.7) / (st_n + 1.4), two_way=True)
        h2h_probs = _norm_probs(0.65 * h2h_probs[0] + 0.35 * sp_p[0], 0.0, 0.65 * h2h_probs[2] + 0.35 * sp_p[2], two_way=True)
    if h2h_probs is None and isinstance(ss_deep.get('ss_h2h'), dict):
        duel = ss_deep['ss_h2h']
        dtot = float(duel.get('total') or 0)
        if dtot >= 2:
            hw, aw, dr = float(duel.get('home_wins') or 0), float(duel.get('away_wins') or 0), float(duel.get('draws') or 0)
            if two_way:
                h2h_probs = _norm_probs((hw + 1.0) / (hw + aw + 2.0), 0.0, (aw + 1.0) / (hw + aw + 2.0), two_way=True)
            else:
                h2h_probs = _norm_probs((hw + 0.8) / (dtot + 2.0), (dr + 0.4) / (dtot + 2.0), (aw + 0.8) / (dtot + 2.0), two_way=False)
            h2h_eff = max(h2h_eff, dtot * 0.7)
    h2h_prob_home = h2h_probs[0] if h2h_probs else None

    # 1. Core sport-specific statistical model
    if sport in _POISSON_PARAMS:
        stat = _poisson_dixon_coles_model(
            sport, h_ov, a_ov, h_vn, a_vn,
            home_standing, away_standing, h2h_rows, home_team, away_team,
            h_se=h_se, a_se=a_se, core_cfg=core_cfg,
        )
    elif sport in _GAUSSIAN_PARAMS:
        stat = _gaussian_margin_model(
            sport, h_ov, a_ov, h_vn, a_vn, home_standing, away_standing,
            h_se=h_se, a_se=a_se, core_cfg=core_cfg,
        )
    elif sport in _SET_SPORTS:
        stat = _set_markov_model(
            sport, h_ov, a_ov, h_vn, a_vn,
            h_raw_ov, a_raw_ov, h_raw_sf, a_raw_sf,
            home_standing, away_standing, h2h_prob_home, league=league,
            core_cfg=core_cfg,
        )
    elif sport == 'baseball':
        stat = _pythagorean_baseball_model(
            h_ov, a_ov, h_vn, a_vn, home_standing, away_standing,
            h_se=h_se, a_se=a_se, core_cfg=core_cfg,
        )
    else:
        stat = _winrate_form_model(h_ov, a_ov, h2h_prob_home)

    signals: Dict[str, Tuple[float, float, float]] = {'stat_model': stat['probs']}
    base_draw = stat['probs'][1] if not two_way else 0.0

    # 2. Sharp market signal + steam line movement
    odds_d = odds or {}
    mkt = _market_probs(
        odds_d.get('home_odds'), odds_d.get('draw_odds'), odds_d.get('away_odds'),
        two_way=two_way,
        base_draw=base_draw if not two_way else None,
    )
    if mkt is not None:
        signals['market'] = mkt
    steam_pct = None
    open_mkt = _market_probs(
        odds_d.get('opening_home'), odds_d.get('opening_draw'), odds_d.get('opening_away'),
        two_way=two_way,
        base_draw=base_draw if not two_way else None,
    )
    if mkt is not None and open_mkt is not None:
        steam_pct = round((mkt[0] - open_mkt[0]) * 100.0, 2)

    # 3. Full-season form & goal/point differential signal
    if h_se['comp_count'] >= 3 and a_se['comp_count'] >= 3:
        se_diff = (h_se['weighted_win_rate'] - a_se['weighted_win_rate']) * 0.78
        if two_way:
            seh = _clamp(0.5 + se_diff * 0.5, 0.12, 0.88)
            signals['season_form'] = _norm_probs(seh, 0.0, 1.0 - seh, True)
        else:
            rem = max(0.35, 1.0 - base_draw)
            se_share = _clamp(0.5 + se_diff * 0.5, 0.12, 0.88)
            signals['season_form'] = _norm_probs(se_share * rem, base_draw, (1.0 - se_share) * rem, False)

    # 4. Last-10 competition-weighted form signal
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

    # 5. Live league standings signal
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

    # 6. Recency-weighted H2H signal
    if h2h_probs is not None:
        signals['h2h'] = h2h_probs

    # 7. Chronological Elo signal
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

    # 8. SofaScore deep quality signal (avgRating delta OR world ranking delta)
    hr_avg, ar_avg = ss_deep.get('home_avg_rating'), ss_deep.get('away_avg_rating')
    h_rank, a_rank = ss_deep.get('home_ranking'), ss_deep.get('away_ranking')
    rating_delta: Optional[float] = None
    if hr_avg is not None and ar_avg is not None:
        rating_delta = (float(hr_avg) - float(ar_avg)) / 0.80
    elif h_rank and a_rank and int(h_rank) > 0 and int(a_rank) > 0:
        rating_delta = math.log((float(a_rank) + 5.0) / (float(h_rank) + 5.0)) / 2.2
    if rating_delta is not None:
        r_share = _clamp(0.5 + rating_delta * 0.28, 0.14, 0.86)
        if two_way:
            signals['sofascore_rating'] = _norm_probs(r_share, 0.0, 1.0 - r_share, True)
        else:
            rem = max(0.35, 1.0 - base_draw)
            signals['sofascore_rating'] = _norm_probs(r_share * rem, base_draw, (1.0 - r_share) * rem, False)

    # 9. SofaScore Fan Vote (temperature-calibrated to cure crowd overconfidence!)
    ss_d = sofascore or {}
    ss_temp = float(sp_lp.get('sofascore_temp', _DEFAULT_SOFASCORE_TEMP))
    if ss_d.get('sofascore_found') and ss_d.get('sofascore_home_win_prob') is not None:
        try:
            ssh = float(ss_d['sofascore_home_win_prob']) / 100.0
            ssd = float(ss_d.get('sofascore_draw_prob') or 0.0) / 100.0
            ssa = float(ss_d['sofascore_away_win_prob']) / 100.0
            raw_ss = _norm_probs(ssh, ssd, ssa, two_way=two_way)
            signals['sofascore'] = _apply_temperature(raw_ss, ss_temp, two_way=two_way)
        except (TypeError, ValueError):
            pass

    # Choose learned sport weights (or balanced v2 defaults)
    if isinstance(sp_lp.get('weights'), dict) and sp_lp['weights']:
        w_map = {str(k): float(v) for k, v in sp_lp['weights'].items() if isinstance(v, (int, float)) and v >= 0}
        # Always allow sofascore_rating a modest share even if older learned set predates it
        if 'sofascore_rating' not in w_map:
            w_map['sofascore_rating'] = 0.04
    elif sport == 'tennis':
        w_map = dict(_ENSEMBLE_WEIGHTS_TENNIS)
    elif sport == 'baseball':
        w_map = dict(_ENSEMBLE_WEIGHTS_BASEBALL)
    else:
        w_map = dict(_ENSEMBLE_WEIGHTS_DEFAULT)

    # Cap crowd Fan Vote influence so noisy sentiment cannot overpower statistical/market signals
    if 'sofascore' in w_map and w_map['sofascore'] > MAX_SOFASCORE_WEIGHT:
        w_map['sofascore'] = MAX_SOFASCORE_WEIGHT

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

    # SofaScore injury / key-absence adjustment (bounded [-0.10, +0.10])
    inj_impact = _clamp(float(ss_deep.get('injury_impact') or 0.0), -0.10, 0.10)
    if abs(inj_impact) > 1e-4:
        eh = _clamp(eh + inj_impact, 0.04, 0.95)
        ea = _clamp(ea - inj_impact, 0.04, 0.95)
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

    # Final learned temperature calibration (guarded against over-sharpening T < 0.95)
    final_temp = max(MIN_FINAL_TEMP, float(sp_lp.get('temperature', 1.0)))
    eh, ed, ea = _apply_temperature((eh, ed, ea), final_temp, two_way=two_way)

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
            'version': ENGINE_VERSION,
            'learned_version': learned_version,
            'temperature': round(final_temp, 3),
            'sofascore_temp': round(ss_temp, 3),
            'model': stat.get('model'),
            'competition_type': comp_type,
            'uncertainty_factor': round(unc, 3),
            'signals_used': sorted(signals.keys()),
            'sub_models': sub_models,
            'steam_pct': steam_pct,
            'elo': elo_meta,
            'h2h_effective_n': round(h2h_eff, 2),
            'h2h_full': h2h_full,
            'home_10': h_ov,
            'away_10': a_ov,
            'home_season': h_se,
            'away_season': a_se,
            'home_venue_10': h_vn,
            'away_venue_10': a_vn,
            'standings': {
                'home': home_standing,
                'away': away_standing,
            } if (home_standing or away_standing) else None,
            'sofascore_deep': ss_deep if ss_deep.get('available') else None,
            'injury_impact': inj_impact if abs(inj_impact) > 1e-4 else 0.0,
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


def _match_tokens_simple(name: str) -> set:
    import unicodedata
    s = unicodedata.normalize('NFKD', str(name or '')).encode('ascii', 'ignore').decode('ascii').lower()
    parts = [p for p in re.findall(r'[a-z0-9]+', s) if p not in (
        'fc', 'sc', 'ac', 'as', 'if', 'sk', 'fk', 'nk', 'ks', 'mks', 'cf', 'cd', 'ca', 'club', 'team',
    )]
    toks = {p for p in parts if len(p) >= 4}
    return toks or {p for p in parts if len(p) >= 2}


def _tok_sim(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    hits = sum(1 for x in a if any(x == y or (len(x) >= 5 and y.startswith(x)) or (len(y) >= 5 and x.startswith(y)) for y in b))
    return hits / min(len(a), len(b))


def _load_cached_pickly_rows(sport: str, date_str: str, results_dir: str) -> List[Dict[str, Any]]:
    key = (date_str, sport)
    candidates = [
        os.path.join(results_dir, f'matches_{date_str}_{sport}_forebet.json'),
        os.path.join(results_dir, f'matches_{date_str}_{sport}_pickly.json'),
    ]
    for path in candidates:
        if not os.path.isfile(path):
            continue
        try:
            mtime = os.path.getmtime(path)
        except OSError:
            continue
        cached = _PICKLY_FILE_CACHE.get(key)
        if cached and cached[0] == mtime:
            return cached[1]
        try:
            data = json.load(open(path, encoding='utf-8-sig'))
            rows = data.get('matches', data) if isinstance(data, dict) else data
            if isinstance(rows, list) and rows:
                _PICKLY_FILE_CACHE[key] = (mtime, rows)
                return rows
        except (OSError, ValueError):
            continue
    return []


def lookup_or_predict_pickly(
    home_team: str,
    away_team: str,
    sport: str,
    date_str: str,
    odds: Optional[Dict[str, Any]] = None,
    sofascore: Optional[Dict[str, Any]] = None,
    results_dir: str = 'results',
    use_live_feed: bool = True,
) -> Dict[str, Any]:
    """Drop-in Forebet replacement: cache lookup first, pure-HTTP Livesport fallback second."""
    sport_l = (sport or 'football').lower()
    if sport_l == 'soccer':
        sport_l = 'football'
    elif sport_l == 'ice-hockey':
        sport_l = 'hockey'
    th, ta = _match_tokens_simple(home_team), _match_tokens_simple(away_team)

    # 1. Check today's PicklyPro Engine JSON output on disk
    for row in _load_cached_pickly_rows(sport_l, date_str, results_dir):
        rh = _match_tokens_simple(row.get('homeTeam') or '')
        ra = _match_tokens_simple(row.get('awayTeam') or '')
        direct = min(_tok_sim(th, rh), _tok_sim(ta, ra))
        rev = min(_tok_sim(th, ra), _tok_sim(ta, rh))
        if max(direct, rev) < 0.5:
            continue
        fb = row.get('forebet') or {}
        if fb.get('homeProb') is None or fb.get('awayProb') is None:
            continue
        flip = rev > direct
        hp, dp, ap = fb.get('homeProb'), fb.get('drawProb'), fb.get('awayProb')
        pred = fb.get('prediction')
        if flip:
            hp, ap = ap, hp
            pred = {'1': '2', '2': '1'}.get(str(pred), pred)
        return {
            'success': True,
            'found': True,
            'source': 'pickly_engine_cache',
            'prediction': pred,
            'probability': fb.get('probability'),
            'home_prob': hp,
            'draw_prob': dp,
            'away_prob': ap,
            'exact_score': fb.get('exactScore'),
            'avg_goals': fb.get('avgGoals'),
            'over_under': fb.get('overUnder'),
            'btts': fb.get('btts'),
        }

    # 2. Pure-HTTP Livesport live fallback (zero Selenium, zero Forebet)
    if not use_live_feed:
        return {'success': False, 'found': False, 'error': 'not_in_cache'}
    try:
        import time as _time
        import livesport_feed_client as lfc
        if sport_l not in lfc.LIVESPORT_SPORTS:
            return {'success': False, 'found': False, 'error': f'unsupported_sport:{sport_l}'}
        client = lfc.LivesportFeedClient()
        dk = (sport_l, date_str)
        cached_day = _LS_DAY_CACHE.get(dk)
        if cached_day and (_time.time() - cached_day[0]) < 1800:
            day_matches, bulk_odds = cached_day[1], cached_day[2]
        else:
            day_matches = client.fetch_day_matches(sport_l, date_str, include_started=True)
            bulk_odds = client.fetch_day_bulk_odds(sport_l, date_str)
            _LS_DAY_CACHE[dk] = (_time.time(), day_matches, bulk_odds)

        best_m, best_s, flip = None, 0.0, False
        for m in day_matches:
            mh = _match_tokens_simple(m.get('home_team') or '')
            ma = _match_tokens_simple(m.get('away_team') or '')
            d = min(_tok_sim(th, mh), _tok_sim(ta, ma))
            r = min(_tok_sim(th, ma), _tok_sim(ta, mh))
            sc, fl = (d, False) if d >= r else (r, True)
            if sc > best_s:
                best_m, best_s, flip = m, sc, fl
        if not best_m or best_s < 0.5:
            return {'success': False, 'found': False, 'error': 'not_found_on_livesport'}

        eid = best_m['event_id']
        h2h_b = client.fetch_h2h(eid, best_m['home_team'], best_m['away_team'], sport_l,
                                 current_surface=best_m.get('surface'), limit=50)
        h_st = a_st = None
        if sport_l not in ('tennis', 'table_tennis', 'badminton', 'darts', 'snooker', 'mma', 'boxing'):
            tbl = client.fetch_standings(eid, stage_id=best_m.get('stage_id'))
            if tbl:
                h_st = lfc.lookup_standing(tbl, best_m['home_team'], best_m.get('home_id'))
                a_st = lfc.lookup_standing(tbl, best_m['away_team'], best_m.get('away_id'))
        use_odds = odds or bulk_odds.get(eid)
        pred = predict_match(
            match=best_m,
            h2h_bundle=h2h_b,
            home_standing=h_st,
            away_standing=a_st,
            odds=use_odds,
            sofascore=sofascore,
        )
        hp, dp, ap = pred['home_prob'], pred['draw_prob'], pred['away_prob']
        pv = pred['prediction']
        if flip:
            hp, ap = ap, hp
            pv = {'1': '2', '2': '1'}.get(str(pv), pv)
        return {
            'success': True,
            'found': True,
            'source': 'pickly_engine_live',
            'prediction': pv,
            'probability': pred['probability'],
            'home_prob': hp,
            'draw_prob': dp,
            'away_prob': ap,
            'exact_score': pred['exact_score'],
            'avg_goals': pred['avg_goals'],
            'over_under': pred['over_under'],
            'btts': pred['btts'],
        }
    except Exception as e:
        return {'success': False, 'found': False, 'error': f'{type(e).__name__}: {e}'}


__all__ = [
    'ENGINE_VERSION',
    'LEARNED_PARAMS_PATH',
    'EloLookup',
    'load_learned_params',
    'lookup_or_predict_pickly',
    'predict_match',
]
