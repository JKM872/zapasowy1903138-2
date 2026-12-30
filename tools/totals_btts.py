"""
Over/Under, BTTS & Sets O/U Engine (Pinnacle + LiveSport + Forebet + H2H/Form)
==============================================================================
Analyzes every daily match against REAL bookmaker total & BTTS lines:

  1. Bookmaker lines (never invented):
     - Pinnacle direct guest API (`guest.api.arcadia.pinnacle.com`) across
       football, basketball, hockey, handball, baseball, tennis (Sets O/U +
       Games O/U), and volleyball (Sets O/U + Points O/U).
     - LiveSport GraphQL multi-bookmaker fallback (Pinnacle -> bet365 ->
       Unibet -> Betfair -> NordicBet -> 1xBet) for Football BTTS and any
       match not matched on Pinnacle direct API.
  2. Full historical scoring & set distribution from `outputs/team_index/<sport>.json.gz`
     (400 days of real scored games: overall, venue-specific Home/Away, H2H
     meetings vs the exact bookmaker line, last-5 totals sparkline).
  3. Statistical prediction (Forebet `avgGoals` & `exactScore`) + multi-source
     lineup/injury context (RotoWire, SportsGambler, ESPN, Transfermarkt, CBS).
  4. Probabilistic edge model:
     - Football / Hockey / Baseball O/U: exact Poisson survival blended with
       empirical Over rate vs the exact bookmaker line + H2H + Forebet.
     - Football BTTS: Poisson (1 - e^-lH)(1 - e^-lA) blended with empirical
       home/away/H2H BTTS rates + Forebet exactScore.
     - Basketball / Handball / Rugby O/U: Gaussian CDF (mu, sigma) blended
       with empirical Over rate vs exact line + H2H + Forebet.
     - Tennis / Volleyball Sets O/U: empirical sets-over-line rate (3-set /
       4+-set rate from exact set scores) + H2H + Forebet exactScore sets.
  5. Honest auto-settlement against `outputs/result_store.json` (integer push
     = void), persisting daily board + public track record in
     `outputs/totals_btts.json`.

Usage:
    python tools/totals_btts.py [--date YYYY-MM-DD] [--max-ls-odds 120]
"""
from __future__ import annotations

import argparse
import glob
import gzip
import hashlib
import json
import math
import os
import re
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.team_names import fold, player_alternative  # noqa: E402

OUTPUT_PATH = ROOT / 'outputs' / 'totals_btts.json'
RESULTS_DIR = ROOT / 'results'
TEAM_INDEX_DIR = ROOT / 'outputs' / 'team_index'
ALIASES_PATH = ROOT / 'outputs' / 'team_aliases.json'
RESULT_STORE_PATH = ROOT / 'outputs' / 'result_store.json'

PINNACLE_API = 'https://guest.api.arcadia.pinnacle.com/0.1'
PINNACLE_KEY = os.getenv('PINNACLE_GUEST_KEY', 'CmX2KcMrXuFmNg6YFbmTxE0y9CIrOi0R')
PINNACLE_SPORT_IDS = {
    'football': 29,
    'basketball': 4,
    'hockey': 19,
    'tennis': 33,
    'volleyball': 34,
    'handball': 18,
    'baseball': 3,
}

# Bookmaker sharpness priority on LiveSport GraphQL (top 3 sharpest books keeps runtime fast)
LS_BOOKMAKERS = [
    ('pinnacle', '3'),
    ('bet365', '16'),
    ('unibet', '8'),
]
LS_GRAPHQL_URL = 'https://global.ds.lsapp.eu/odds/pq_graphql'
LINEUPS_SNAPSHOT_PATH = ROOT / 'outputs' / 'lineups_latest.json'

SPORTS = ('football', 'basketball', 'hockey', 'handball', 'volleyball', 'tennis', 'baseball')
MIN_ODDS = 1.50
MAX_ODDS = 4.50
MIN_BALANCED_SIDE_ODDS = 1.45   # Both sides of the bookmaker main line must be playable (no lopsided alts)
# Restrict Grade A to proven profitable segments; all other segments cap at Grade B.
GRADE_A_OU_SPORTS = {'football'}
GRADE_A_SETS_SPORTS = {'tennis'}
GRADE_A_BTTS_SIDES = {'YES'}
KEEP_DAYS = 45

# Strict minimum bookmaker full-match lines per sport (rejects artificially low lines & half/quarter props)
MIN_LINE_BY_SPORT: Dict[str, float] = {
    'football': 2.0,
    'hockey': 4.5,
    'basketball': 120.5,
    'handball': 45.5,
    'baseball': 6.5,
    'tennis': 2.5,      # sets O/U
    'volleyball': 3.5,  # sets O/U
}

# Reject Pinnacle non-full-match / special prop matchups (corners, bookings, 7-inning doubleheaders, etc.)
_PROP_MATCHUP_RE = re.compile(
    r'\((?:corners?|bookings?|cards?|shots?|offsides?|throw[- ]?ins?|7\s*innings?|5\s*innings?|1st\s*half|2nd\s*half|aces?|double\s*faults?)\)',
    re.IGNORECASE,
)
UA = (
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
    '(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36'
)


# ---------------------------------------------------------------------------
# Math & odds utilities
# ---------------------------------------------------------------------------

def american_to_decimal(price: Any) -> Optional[float]:
    """Convert Pinnacle American odds (-112, +105) or decimal odds to decimal float."""
    if price is None:
        return None
    try:
        p = float(price)
    except (TypeError, ValueError):
        return None
    if p == 0:
        return None
    # Already decimal (e.g. 1.89)
    if 1.01 <= p <= 50.0:
        return round(p, 3)
    if p >= 100:
        return round(1.0 + p / 100.0, 3)
    if p <= -100:
        return round(1.0 + 100.0 / abs(p), 3)
    return None


def remove_vig_two_way(odd_a: Optional[float], odd_b: Optional[float]) -> Tuple[Optional[float], Optional[float], Optional[float]]:
    """Return (fair_prob_a_0_1, fair_prob_b_0_1, vig_pct)."""
    if not odd_a or not odd_b or odd_a <= 1.0 or odd_b <= 1.0:
        return None, None, None
    ia, ib = 1.0 / odd_a, 1.0 / odd_b
    tot = ia + ib
    if tot <= 0:
        return None, None, None
    return ia / tot, ib / tot, round((tot - 1.0) * 100.0, 2)


def poisson_cdf(k: int, lam: float) -> float:
    """P(X <= k) for X ~ Poisson(lam)."""
    if lam <= 0:
        return 1.0 if k >= 0 else 0.0
    if k < 0:
        return 0.0
    term = math.exp(-lam)
    total = term
    for i in range(1, k + 1):
        term *= lam / i
        total += term
    return min(1.0, max(0.0, total))


def poisson_over_prob(line: float, lam: float) -> Tuple[float, float]:
    """Return (P(total > line), P(total < line)) for integer/half-integer total lines.
    For integer lines (e.g. 2.0), computes push-adjusted conditional win probability
    P(over | not push) and P(under | not push)."""
    if lam <= 0:
        return 0.0, 1.0
    if abs(line - round(line)) < 1e-6:
        k = int(round(line))
        p_under = poisson_cdf(k - 1, lam)
        p_push = poisson_cdf(k, lam) - p_under
        p_over = max(0.0, 1.0 - poisson_cdf(k, lam))
        denom = max(1e-6, 1.0 - p_push)
        return p_over / denom, p_under / denom
    k = math.floor(line)
    p_under = poisson_cdf(k, lam)
    p_over = max(0.0, 1.0 - p_under)
    return p_over, p_under


def normal_over_prob(line: float, mu: float, sigma: float) -> float:
    """P(X > line) for X ~ Normal(mu, sigma^2)."""
    s = max(1e-3, sigma)
    z = (line - mu) / (s * math.sqrt(2.0))
    return min(0.98, max(0.02, 0.5 * math.erfc(z)))


def parse_exact_score(score: Any) -> Optional[Tuple[int, int]]:
    if not score or not isinstance(score, str):
        return None
    m = re.search(r'(\d+)\s*[-:]\s*(\d+)', score)
    if not m:
        return None
    return int(m.group(1)), int(m.group(2))


def clamp_prob(p: float) -> float:
    return min(0.92, max(0.08, p))


# ---------------------------------------------------------------------------
# Team index history loader (400-day scored games)
# ---------------------------------------------------------------------------

class TeamScoreHistory:
    """Fast read-only query layer over `outputs/team_index/<sport>.json.gz`."""

    def __init__(self, index_dir: Path = TEAM_INDEX_DIR, aliases_path: Path = ALIASES_PATH):
        self.index_dir = index_dir
        self._aliases: Dict[str, str] = {}
        if aliases_path.exists():
            try:
                self._aliases = json.loads(aliases_path.read_text(encoding='utf-8')).get('aliases') or {}
            except Exception:
                self._aliases = {}
        self._sports: Dict[str, Dict[str, Any]] = {}

    def _load(self, sport: str) -> Optional[Dict[str, Any]]:
        if sport in self._sports:
            return self._sports[sport]
        p = self.index_dir / f'{sport}.json.gz'
        if not p.exists():
            self._sports[sport] = {}
            return None
        try:
            with gzip.open(p, 'rt', encoding='utf-8') as fh:
                raw = json.load(fh)
        except Exception:
            self._sports[sport] = {}
            return None
        games = raw.get('games') or []
        by_team: Dict[str, List[int]] = {}
        for i, g in enumerate(games):
            by_team.setdefault(g[1], []).append(i)
            by_team.setdefault(g[2], []).append(i)
        by_tok: Dict[str, List[str]] = {}
        key_toks: Dict[str, frozenset] = {}
        for k in by_team:
            ts = frozenset(k.split())
            key_toks[k] = ts
            for t in ts:
                by_tok.setdefault(t, []).append(k)
        idx = {
            'teams': raw.get('teams') or {}, 'games': games,
            'byTeam': by_team, 'byTok': by_tok, 'keyToks': key_toks,
        }
        self._sports[sport] = idx
        return idx

    def resolve_key(self, name: str, sport: str) -> Optional[str]:
        idx = self._load(sport)
        if not idx or not name:
            return None
        by_team = idx['byTeam']
        for cand in (fold(name, sport), player_alternative(name, sport)):
            if not cand:
                continue
            mapped = self._aliases.get(f'{sport}|{cand}', cand)
            if mapped in by_team:
                return mapped
            if cand in by_team:
                return cand
        # O(1)-ish token index subset fallback (only scans keys sharing the rarest token)
        f = fold(name, sport)
        toks = frozenset(f.split())
        if not toks:
            return None
        by_tok = idx['byTok']
        key_toks = idx['keyToks']
        cands = [by_tok.get(t) or [] for t in toks]
        if not any(cands):
            return None
        pool_keys = min((c for c in cands if c), key=len)
        hits = [k for k in pool_keys if toks <= key_toks[k] or key_toks[k] <= toks]
        return hits[0] if len(hits) == 1 else None

    def team_games(self, name: str, sport: str, before_date: str, limit: int = 15) -> List[Dict[str, Any]]:
        """Most recent finished games for *name* strictly before *before_date*."""
        idx = self._load(sport)
        key = self.resolve_key(name, sport)
        if not idx or not key:
            return []
        games = idx['games']
        teams_map = idx.get('teams') or {}
        out: List[Dict[str, Any]] = []
        for gi in reversed(idx['byTeam'].get(key, ())):
            g = games[gi]
            if g[0] >= before_date:
                continue
            is_home = (g[1] == key)
            opp_key = g[2] if is_home else g[1]
            opp_names = teams_map.get(opp_key) or []
            opp_label = opp_names[0] if opp_names else opp_key.title()
            scored = int(g[3] if is_home else g[4])
            conceded = int(g[4] if is_home else g[3])
            out.append({
                'date': g[0],
                'venue': 'home' if is_home else 'away',
                'opponent': opp_label,
                'scored': scored,
                'conceded': conceded,
                'total': scored + conceded,
                'btts': scored > 0 and conceded > 0,
                'score': f'{g[3]}-{g[4]}',
            })
            if len(out) >= limit:
                break
        return out

    def h2h_games(self, home: str, away: str, sport: str, before_date: str, limit: int = 10) -> List[Dict[str, Any]]:
        idx = self._load(sport)
        hk = self.resolve_key(home, sport)
        ak = self.resolve_key(away, sport)
        if not idx or not hk or not ak or hk == ak:
            return []
        games = idx['games']
        out: List[Dict[str, Any]] = []
        for gi in reversed(idx['byTeam'].get(hk, ())):
            g = games[gi]
            if g[0] >= before_date:
                continue
            if {g[1], g[2]} == {hk, ak}:
                sh, sa = int(g[3]), int(g[4])
                out.append({
                    'date': g[0],
                    'score': f'{sh}-{sa}',
                    'total': sh + sa,
                    'btts': sh > 0 and sa > 0,
                })
                if len(out) >= limit:
                    break
        return out


# ---------------------------------------------------------------------------
# Bookmaker odds fetchers (Pinnacle Direct API + LiveSport GraphQL)
# ---------------------------------------------------------------------------

def _pinnacle_http_get(url: str, timeout: int = 25) -> Any:
    hdr = {'X-API-Key': PINNACLE_KEY, 'Accept': 'application/json', 'User-Agent': UA}
    try:
        from curl_cffi import requests as cr  # type: ignore
        r = cr.get(url, headers=hdr, impersonate='chrome124', timeout=timeout)
        if r.status_code == 200:
            return r.json()
    except Exception:
        pass
    r = requests.get(url, headers=hdr, timeout=timeout)
    return r.json() if r.status_code == 200 else None


def fetch_pinnacle_totals_board(sport: str) -> List[Dict[str, Any]]:
    """Fetch all Pinnacle full-match O/U lines for *sport* in 2 requests.

    Returns list of::
        {
          'home', 'away', 'homeFold', 'awayFold', 'startTime', 'league',
          'totals': [{'line': 2.5, 'over': 1.89, 'under': 1.91, 'isAlternate': False, 'kind': 'points'|'sets'|'games'}]
        }
    """
    sid = PINNACLE_SPORT_IDS.get(sport)
    if not sid:
        return []
    try:
        matchups = _pinnacle_http_get(f'{PINNACLE_API}/sports/{sid}/matchups?withSpecials=false') or []
        markets = _pinnacle_http_get(f'{PINNACLE_API}/sports/{sid}/markets/straight?primaryOnly=false&withSpecials=false') or []
    except Exception:
        return []
    if not isinstance(matchups, list) or not isinstance(markets, list):
        return []

    by_mid: Dict[int, List[Dict[str, Any]]] = {}
    for mk in markets:
        if not isinstance(mk, dict) or mk.get('type') != 'total' or mk.get('period') != 0:
            continue
        mid = mk.get('matchupId')
        if mid is None:
            continue
        prices = mk.get('prices') or []
        over_p = next((p for p in prices if p.get('designation') == 'over'), None)
        under_p = next((p for p in prices if p.get('designation') == 'under'), None)
        if not over_p or not under_p:
            continue
        line = over_p.get('points') if over_p.get('points') is not None else mk.get('points')
        o_dec = american_to_decimal(over_p.get('price'))
        u_dec = american_to_decimal(under_p.get('price'))
        if line is None or not o_dec or not u_dec:
            continue
        line_f = float(line)
        # Classify Sets vs Games/Points on tennis & volleyball
        if sport == 'tennis':
            kind = 'sets' if line_f <= 4.5 else 'games'
        elif sport == 'volleyball':
            kind = 'sets' if line_f <= 4.5 else 'points'
        else:
            kind = 'totals'
        by_mid.setdefault(int(mid), []).append({
            'line': line_f,
            'over': o_dec,
            'under': u_dec,
            'isAlternate': bool(mk.get('isAlternate')),
            'kind': kind,
        })

    board: List[Dict[str, Any]] = []
    for mu in matchups:
        if not isinstance(mu, dict) or mu.get('isLive'):
            continue
        mid = mu.get('id')
        if mid is None or int(mid) not in by_mid:
            continue
        parts = mu.get('participants') or []
        home = next((p.get('name') for p in parts if p.get('alignment') == 'home'), None)
        away = next((p.get('name') for p in parts if p.get('alignment') == 'away'), None)
        if not home or not away:
            continue
        if _PROP_MATCHUP_RE.search(home) or _PROP_MATCHUP_RE.search(away):
            continue
        lines = by_mid[int(mid)]
        # Deduplicate by (kind, line), preferring non-alternate
        dedup: Dict[Tuple[str, float], Dict[str, Any]] = {}
        for ln in lines:
            k = (ln['kind'], ln['line'])
            if k not in dedup or (dedup[k]['isAlternate'] and not ln['isAlternate']):
                dedup[k] = ln
        board.append({
            'home': home,
            'away': away,
            'homeFold': fold(home, sport),
            'awayFold': fold(away, sport),
            'startTime': mu.get('startTime'),
            'league': (mu.get('league') or {}).get('name') or '',
            'totals': list(dedup.values()),
        })
    return board


def _fold_match_score(fa: str, fb: str, ta: frozenset, tb: frozenset, alt_a: str = '') -> float:
    if not fa or not fb:
        return 0.0
    if fa == fb or (alt_a and alt_a == fb):
        return 1.0
    if not ta or not tb:
        return 0.0
    inter = len(ta & tb)
    if inter == 0:
        return 0.0
    if ta <= tb or tb <= ta:
        return 0.85
    return inter / max(len(ta), len(tb))


def find_pinnacle_totals(home: str, away: str, sport: str, board: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Find best matching Pinnacle totals entry for (home, away) using pre-folded names."""
    if not board:
        return None
    fh, fa = fold(home, sport), fold(away, sport)
    ah, aa = player_alternative(home, sport), player_alternative(away, sport)
    th, ta = frozenset(fh.split()), frozenset(fa.split())
    best_row = None
    best_score = 0.0
    for row in board:
        rh, ra = row['homeFold'], row['awayFold']
        rth = row.get('_ht')
        if rth is None:
            rth = row['_ht'] = frozenset(rh.split())
            row['_at'] = frozenset(ra.split())
        rta = row['_at']
        s_dir = min(_fold_match_score(fh, rh, th, rth, ah), _fold_match_score(fa, ra, ta, rta, aa))
        if s_dir >= 1.0:
            return row
        s_rev = min(_fold_match_score(fh, ra, th, rta, ah), _fold_match_score(fa, rh, ta, rth, aa))
        sc = max(s_dir, s_rev)
        if sc >= 0.72 and sc > best_score:
            best_score = sc
            best_row = row
    return best_row


def _extract_ls_event_id(url: Optional[str]) -> Optional[str]:
    if not url:
        return None
    m = re.search(r'[?&]mid=([A-Za-z0-9]+)', url)
    return m.group(1) if m else None


import threading as _threading
_ls_tls = _threading.local()


def _ls_session() -> requests.Session:
    s = getattr(_ls_tls, 'session', None)
    if s is None:
        s = requests.Session()
        s.headers.update({
            'User-Agent': UA, 'Accept': 'application/json',
            'Origin': 'https://www.livesport.com', 'Referer': 'https://www.livesport.com/',
            'x-geoip-code': 'PL', 'x-geoip-subdivision': 'PL10',
        })
        _ls_tls.session = s
    return s


def fetch_livesport_markets(
    event_id: str,
    sport: str,
    *,
    need_ou: bool = True,
    need_btts: bool = False,
    timeout: int = 4,
) -> Dict[str, Any]:
    """Query LiveSport GraphQL across top sharp bookmakers using keep-alive sessions."""
    out: Dict[str, Any] = {'totals': [], 'btts': None, 'bookmaker': None, 'bttsBookmaker': None}
    if not event_id:
        return out
    sess = _ls_session()
    scopes = ['FULL_TIME_INCLUDING_OT', 'FULL_TIME'] if sport in ('basketball', 'hockey', 'baseball') else ['FULL_TIME']

    if need_ou:
        for bname, bid in LS_BOOKMAKERS:
            found = False
            for scope in scopes:
                try:
                    r = sess.get(LS_GRAPHQL_URL, params={
                        '_hash': 'ope2', 'eventId': event_id, 'bookmakerId': bid,
                        'betType': 'OVER_UNDER', 'betScope': scope,
                    }, timeout=timeout)
                    if r.status_code != 200:
                        continue
                    raw = (r.json().get('data') or {}).get('findPrematchOddsForBookmaker') or {}
                    lines = []
                    for opp in raw.get('opportunities') or []:
                        hv = (opp.get('handicap') or {}).get('value')
                        ov = (opp.get('over') or {}).get('value')
                        uv = (opp.get('under') or {}).get('value')
                        if hv is None or ov is None or uv is None:
                            continue
                        try:
                            lf, of, uf = float(hv), float(ov), float(uv)
                        except (TypeError, ValueError):
                            continue
                        kind = (
                            ('sets' if lf <= 4.5 else 'games') if sport == 'tennis' else
                            ('sets' if lf <= 4.5 else 'points') if sport == 'volleyball' else
                            'totals'
                        )
                        lines.append({'line': lf, 'over': of, 'under': uf, 'isAlternate': False, 'kind': kind})
                    if lines:
                        out['totals'] = lines
                        out['bookmaker'] = bname
                        found = True
                        break
                except Exception:
                    continue
            if found:
                break

    if need_btts and sport == 'football':
        for bname, bid in LS_BOOKMAKERS:
            try:
                r = sess.get(LS_GRAPHQL_URL, params={
                    '_hash': 'ope2', 'eventId': event_id, 'bookmakerId': bid,
                    'betType': 'BOTH_TEAMS_TO_SCORE', 'betScope': 'FULL_TIME',
                }, timeout=timeout)
                if r.status_code != 200:
                    continue
                raw = (r.json().get('data') or {}).get('findPrematchOddsForBookmaker') or {}
                yv = (raw.get('yes') or {}).get('value')
                nv = (raw.get('no') or {}).get('value')
                if yv and nv:
                    out['btts'] = {'yes': float(yv), 'no': float(nv)}
                    out['bttsBookmaker'] = bname
                    break
            except Exception:
                continue
    return out


# ---------------------------------------------------------------------------
# Statistical Modeling (Over/Under Totals, BTTS, Over/Under Sets)
# ---------------------------------------------------------------------------

def _pick_main_line(lines: List[Dict[str, Any]], kind: str, sport: str = '') -> Optional[Dict[str, Any]]:
    """Select the primary balanced bookmaker line (closest to 50/50 fair odds),
    strictly enforcing per-sport minimum full-game line floors and playable odds
    on both sides so artificially low alternate lines are never selected."""
    min_line = MIN_LINE_BY_SPORT.get(sport, 0.0)
    cands = [
        x for x in lines
        if x.get('kind') == kind
        and float(x.get('line') or 0) >= min_line
        and float(x.get('over') or 0) >= MIN_BALANCED_SIDE_ODDS
        and float(x.get('under') or 0) >= MIN_BALANCED_SIDE_ODDS
    ]
    if not cands:
        return None
    non_alt = [x for x in cands if not x.get('isAlternate')]
    pool = non_alt or cands
    return min(pool, key=lambda x: abs((x['over'] or 2.0) - (x['under'] or 2.0)))


def _game_cover_status(total: int, btts: bool, *, market: str, side: str, line: Optional[float]) -> str:
    if market == 'btts':
        ok = btts if side == 'YES' else (not btts)
        return 'hit' if ok else 'miss'
    if line is None:
        return 'push'
    if abs(total - float(line)) < 1e-6:
        return 'push'
    ok = (total > float(line)) if side == 'OVER' else (total < float(line))
    return 'hit' if ok else 'miss'


def _build_coverage_tables(
    home_games: List[Dict[str, Any]],
    away_games: List[Dict[str, Any]],
    h2h_games: List[Dict[str, Any]],
    *,
    market: str,
    side: str,
    line: Optional[float],
    limit: int = 10,
) -> Dict[str, Any]:
    def _rows(games: List[Dict[str, Any]], include_opp: bool) -> Tuple[List[Dict[str, Any]], int, int]:
        rows: List[Dict[str, Any]] = []
        hits = 0
        decided = 0
        for g in games[:limit]:
            st = _game_cover_status(g['total'], bool(g.get('btts')), market=market, side=side, line=line)
            if st == 'hit':
                hits += 1
                decided += 1
            elif st == 'miss':
                decided += 1
            row: Dict[str, Any] = {
                'date': g['date'],
                'score': g['score'],
                'total': g['total'],
                'btts': bool(g.get('btts')),
                'status': st,
            }
            if include_opp:
                row['venue'] = 'H' if g.get('venue') == 'home' else 'A'
                row['opponent'] = g.get('opponent') or ''
            rows.append(row)
        return rows, hits, decided

    h_rows, h_hits, h_dec = _rows(home_games, True)
    a_rows, a_hits, a_dec = _rows(away_games, True)
    x_rows, x_hits, x_dec = _rows(h2h_games, False)
    comb_hits = h_hits + a_hits + x_hits
    comb_dec = h_dec + a_dec + x_dec
    return {
        'homeRecent': h_rows,
        'awayRecent': a_rows,
        'h2hRecent': x_rows,
        'coverage': {
            'homeHits': h_hits, 'homeN': h_dec, 'homePct': round(h_hits * 100.0 / h_dec, 1) if h_dec else None,
            'awayHits': a_hits, 'awayN': a_dec, 'awayPct': round(a_hits * 100.0 / a_dec, 1) if a_dec else None,
            'h2hHits': x_hits, 'h2hN': x_dec, 'h2hPct': round(x_hits * 100.0 / x_dec, 1) if x_dec else None,
            'combinedHits': comb_hits, 'combinedN': comb_dec,
            'combinedPct': round(comb_hits * 100.0 / comb_dec, 1) if comb_dec else None,
        },
    }


def _summarize_team_totals(games: List[Dict[str, Any]], line: float, venue: str) -> Dict[str, Any]:
    if not games:
        return {'n': 0}
    totals = [g['total'] for g in games]
    scored = [g['scored'] for g in games]
    conceded = [g['conceded'] for g in games]
    over_n = sum(1 for t in totals if t > line)
    under_n = sum(1 for t in totals if t < line)
    btts_n = sum(1 for g in games if g['btts'])
    scored_n = sum(1 for g in games if g['scored'] > 0)
    conceded_n = sum(1 for g in games if g['conceded'] > 0)
    v_games = [g for g in games if g['venue'] == venue]
    v_scored = statistics.mean([g['scored'] for g in v_games]) if len(v_games) >= 3 else statistics.mean(scored)
    v_conceded = statistics.mean([g['conceded'] for g in v_games]) if len(v_games) >= 3 else statistics.mean(conceded)
    v_over = (sum(1 for g in v_games if g['total'] > line) / len(v_games)) if len(v_games) >= 3 else (over_n / len(games))
    return {
        'n': len(games),
        'venueN': len(v_games),
        'avgScored': round(statistics.mean(scored), 2),
        'avgConceded': round(statistics.mean(conceded), 2),
        'avgTotal': round(statistics.mean(totals), 2),
        'stdTotal': round(statistics.pstdev(totals), 2) if len(totals) >= 3 else 0.0,
        'venueAvgScored': round(v_scored, 2),
        'venueAvgConceded': round(v_conceded, 2),
        'overCount': over_n,
        'underCount': under_n,
        'overRate': round(over_n / len(games), 4),
        'venueOverRate': round(v_over, 4),
        'bttsRate': round(btts_n / len(games), 4),
        'scoredRate': round(scored_n / len(games), 4),
        'concededRate': round(conceded_n / len(games), 4),
        'last5Totals': totals[:5],
    }


def _forebet_signals(forebet: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if not isinstance(forebet, dict):
        return {}
    out: Dict[str, Any] = {}
    avg = forebet.get('avgGoals')
    try:
        if avg is not None and float(avg) > 0:
            out['avgGoals'] = round(float(avg), 2)
    except (TypeError, ValueError):
        pass
    ex = parse_exact_score(forebet.get('exactScore'))
    if ex:
        out['exactScore'] = f'{ex[0]}-{ex[1]}'
        out['exactTotal'] = ex[0] + ex[1]
        out['exactBtts'] = (ex[0] > 0 and ex[1] > 0)
    return out


def _grade_pick(
    *,
    edge_pct: float,
    price: float,
    min_games: int,
    forebet_agrees: Optional[bool],
    h2h_agrees: Optional[bool],
    sport: str = '',
    market_type: str = '',
    side: str = '',
) -> Optional[str]:
    if not (MIN_ODDS <= price <= MAX_ODDS):
        return None
    grade_a_eligible = True
    mkt = (market_type or '').strip().lower()
    sp = (sport or '').strip().lower()
    sd = (side or '').strip().upper()
    if mkt == 'over_under' and sp and sp not in GRADE_A_OU_SPORTS:
        grade_a_eligible = False
    elif mkt == 'sets_ou' and sp and sp not in GRADE_A_SETS_SPORTS:
        grade_a_eligible = False
    elif mkt == 'btts' and sd and sd not in GRADE_A_BTTS_SIDES:
        grade_a_eligible = False
    if (
        grade_a_eligible
        and edge_pct >= 6.0
        and min_games >= 6
        and price >= 1.55
        and (forebet_agrees is True or h2h_agrees is True)
    ):
        return 'A'
    if edge_pct >= 3.0 and min_games >= 4 and price >= 1.50:
        return 'B'
    if edge_pct >= 0.5 and min_games >= 3:
        return 'C'
    return None


def analyze_over_under(
    *,
    sport: str,
    market_type: str,   # 'over_under' | 'sets_ou'
    line: float,
    over_odds: float,
    under_odds: float,
    bookmaker: str,
    home_games: List[Dict[str, Any]],
    away_games: List[Dict[str, Any]],
    h2h_games: List[Dict[str, Any]],
    forebet: Optional[Dict[str, Any]],
) -> Optional[Dict[str, Any]]:
    """Compute probabilistic Over/Under recommendation vs the exact bookmaker line."""
    min_line = MIN_LINE_BY_SPORT.get(sport)
    if min_line is not None and line < min_line:
        return None
    if min(over_odds, under_odds) < MIN_BALANCED_SIDE_ODDS:
        return None
    fair_over, fair_under, vig = remove_vig_two_way(over_odds, under_odds)
    if fair_over is None or fair_under is None:
        return None

    hs = _summarize_team_totals(home_games, line, 'home')
    as_ = _summarize_team_totals(away_games, line, 'away')
    min_games = min(hs['n'], as_['n'])
    fb = _forebet_signals(forebet)
    if min_games < 3:
        return None

    h2h_n = len(h2h_games)
    h2h_over = (sum(1 for g in h2h_games if g['total'] > line) / h2h_n) if h2h_n else None
    h2h_avg = round(statistics.mean([g['total'] for g in h2h_games]), 2) if h2h_n else None

    emp_over = 0.5 * (0.65 * hs['overRate'] + 0.35 * hs['venueOverRate']) + \
               0.5 * (0.65 * as_['overRate'] + 0.35 * as_['venueOverRate'])

    # Sport-specific parametric expectation & distribution
    if market_type == 'sets_ou':
        # Direct empirical sets rate (exact set totals in team_index)
        raw_over = emp_over
        if h2h_over is not None and h2h_n >= 2:
            raw_over = 0.82 * raw_over + 0.18 * h2h_over
        if fb.get('exactTotal') is not None:
            fb_sig = 0.65 if fb['exactTotal'] > line else 0.35
            raw_over = 0.85 * raw_over + 0.15 * fb_sig
        expected_total = round(0.5 * (hs['avgTotal'] + as_['avgTotal']), 2)
    elif sport in ('football', 'hockey', 'baseball'):
        lam_h = 0.5 * (hs['venueAvgScored'] + as_['venueAvgConceded'])
        lam_a = 0.5 * (as_['venueAvgScored'] + hs['venueAvgConceded'])
        lam = max(0.3, lam_h + lam_a)
        if h2h_avg is not None and h2h_n >= 3:
            lam = 0.85 * lam + 0.15 * h2h_avg
        if fb.get('avgGoals') and (0.4 * line <= fb['avgGoals'] <= 2.2 * line):
            lam = 0.80 * lam + 0.20 * fb['avgGoals']
        p_pois_over, _ = poisson_over_prob(line, lam)
        raw_over = 0.58 * p_pois_over + 0.32 * emp_over + (0.10 * h2h_over if (h2h_over is not None and h2h_n >= 2) else 0.10 * emp_over)
        expected_total = round(lam, 2)
    else:
        # Basketball, Handball, Rugby (continuous-like point totals -> Gaussian CDF)
        mu_pace = 0.5 * (hs['avgTotal'] + as_['avgTotal'])
        mu_matchup = 0.5 * (hs['venueAvgScored'] + as_['venueAvgConceded']) + \
                     0.5 * (as_['venueAvgScored'] + hs['venueAvgConceded'])
        mu = 0.55 * mu_pace + 0.45 * mu_matchup
        if h2h_avg is not None and h2h_n >= 3:
            mu = 0.85 * mu + 0.15 * h2h_avg
        if fb.get('avgGoals') and (0.70 * line <= fb['avgGoals'] <= 1.30 * line):
            mu = 0.80 * mu + 0.20 * fb['avgGoals']
        sigma_floor = {'basketball': 12.0, 'handball': 5.8, 'rugby': 9.5, 'volleyball': 16.0}.get(sport, 8.0)
        sigma = max(sigma_floor, 0.5 * (hs['stdTotal'] + as_['stdTotal']))
        p_norm_over = normal_over_prob(line, mu, sigma)
        raw_over = 0.55 * p_norm_over + 0.35 * emp_over + (0.10 * h2h_over if (h2h_over is not None and h2h_n >= 2) else 0.10 * emp_over)
        expected_total = round(mu, 1)

    # Market shrinkage (22% weight on sharp bookmaker fair probability prevents wild extremes)
    model_over = clamp_prob(0.78 * raw_over + 0.22 * fair_over)
    model_under = 1.0 - model_over

    ev_over = model_over * over_odds - 1.0
    ev_under = model_under * under_odds - 1.0
    if ev_over >= ev_under:
        side = 'OVER'
        model_prob = model_over
        price = over_odds
        fair_prob = fair_over
    else:
        side = 'UNDER'
        model_prob = model_under
        price = under_odds
        fair_prob = fair_under

    implied_pct = round(100.0 / price, 1)
    model_pct = round(model_prob * 100.0, 1)
    fair_pct = round(fair_prob * 100.0, 1)
    edge_pct = round(model_pct - implied_pct, 1)
    ev_pct = round((model_prob * price - 1.0) * 100.0, 1)

    # Agreement signals
    fb_agrees: Optional[bool] = None
    fb_ref = fb.get('exactTotal') if market_type == 'sets_ou' else (fb.get('avgGoals') or fb.get('exactTotal'))
    if fb_ref is not None and abs(fb_ref - line) >= (0.15 if line < 10 else 1.5):
        fb_agrees = (fb_ref > line) if side == 'OVER' else (fb_ref < line)

    h2h_agrees: Optional[bool] = None
    if h2h_over is not None and h2h_n >= 3:
        h2h_agrees = (h2h_over >= 0.60) if side == 'OVER' else (h2h_over <= 0.40)

    grade = _grade_pick(
        edge_pct=edge_pct, price=price, min_games=min_games,
        forebet_agrees=fb_agrees, h2h_agrees=h2h_agrees,
        sport=sport, market_type=market_type, side=side,
    )
    if not grade:
        return None

    cov = _build_coverage_tables(
        home_games, away_games, h2h_games,
        market=market_type, side=side, line=line, limit=10,
    )

    return {
        'market': market_type,
        'line': line,
        'side': side,
        'pickLabel': f'{side} {line:g}' + (' sets' if market_type == 'sets_ou' else ''),
        'odds': round(price, 2),
        'overOdds': round(over_odds, 2),
        'underOdds': round(under_odds, 2),
        'bookmaker': bookmaker,
        'vigPct': vig,
        'modelPct': model_pct,
        'impliedPct': implied_pct,
        'fairPct': fair_pct,
        'edgePct': edge_pct,
        'evPct': ev_pct,
        'expectedTotal': expected_total,
        'grade': grade,
        'forebet': fb or None,
        'forebetAgrees': fb_agrees,
        'h2hAgrees': h2h_agrees,
        'stats': {
            'home': {
                'n': hs['n'], 'avgScored': hs['avgScored'], 'avgConceded': hs['avgConceded'],
                'avgTotal': hs['avgTotal'], 'overPct': round(hs['overRate'] * 100, 1),
                'last5Totals': hs['last5Totals'],
            },
            'away': {
                'n': as_['n'], 'avgScored': as_['avgScored'], 'avgConceded': as_['avgConceded'],
                'avgTotal': as_['avgTotal'], 'overPct': round(as_['overRate'] * 100, 1),
                'last5Totals': as_['last5Totals'],
            },
            'h2h': {
                'n': h2h_n,
                'avgTotal': h2h_avg,
                'overPct': round(h2h_over * 100, 1) if h2h_over is not None else None,
                'scores': [g['score'] for g in h2h_games[:5]],
            },
            **cov,
        },
    }


def analyze_btts(
    *,
    yes_odds: float,
    no_odds: float,
    bookmaker: str,
    home_games: List[Dict[str, Any]],
    away_games: List[Dict[str, Any]],
    h2h_games: List[Dict[str, Any]],
    forebet: Optional[Dict[str, Any]],
) -> Optional[Dict[str, Any]]:
    """Compute probabilistic Football BTTS Yes/No edge vs bookmaker odds."""
    fair_yes, fair_no, vig = remove_vig_two_way(yes_odds, no_odds)
    if fair_yes is None or fair_no is None:
        return None
    hs = _summarize_team_totals(home_games, 2.5, 'home')
    as_ = _summarize_team_totals(away_games, 2.5, 'away')
    min_games = min(hs['n'], as_['n'])
    if min_games < 3:
        return None

    lam_h = max(0.15, 0.5 * (hs['venueAvgScored'] + as_['venueAvgConceded']))
    lam_a = max(0.15, 0.5 * (as_['venueAvgScored'] + hs['venueAvgConceded']))
    p_pois_yes = (1.0 - math.exp(-lam_h)) * (1.0 - math.exp(-lam_a))
    emp_yes = 0.5 * hs['bttsRate'] + 0.5 * as_['bttsRate']

    h2h_n = len(h2h_games)
    h2h_btts = (sum(1 for g in h2h_games if g['btts']) / h2h_n) if h2h_n else None
    raw_yes = 0.52 * p_pois_yes + 0.38 * emp_yes + (0.10 * h2h_btts if (h2h_btts is not None and h2h_n >= 2) else 0.10 * emp_yes)

    fb = _forebet_signals(forebet)
    if 'exactBtts' in fb:
        raw_yes = 0.86 * raw_yes + 0.14 * (0.68 if fb['exactBtts'] else 0.32)

    model_yes = clamp_prob(0.78 * raw_yes + 0.22 * fair_yes)
    model_no = 1.0 - model_yes

    if model_yes * yes_odds >= model_no * no_odds:
        side, model_prob, price, fair_prob = 'YES', model_yes, yes_odds, fair_yes
    else:
        side, model_prob, price, fair_prob = 'NO', model_no, no_odds, fair_no

    implied_pct = round(100.0 / price, 1)
    model_pct = round(model_prob * 100.0, 1)
    fair_pct = round(fair_prob * 100.0, 1)
    edge_pct = round(model_pct - implied_pct, 1)
    ev_pct = round((model_prob * price - 1.0) * 100.0, 1)

    fb_agrees = (fb['exactBtts'] if side == 'YES' else not fb['exactBtts']) if 'exactBtts' in fb else None
    h2h_agrees = ((h2h_btts >= 0.60) if side == 'YES' else (h2h_btts <= 0.40)) if (h2h_btts is not None and h2h_n >= 3) else None

    grade = _grade_pick(
        edge_pct=edge_pct, price=price, min_games=min_games,
        forebet_agrees=fb_agrees, h2h_agrees=h2h_agrees,
        sport='football', market_type='btts', side=side,
    )
    if not grade:
        return None

    cov = _build_coverage_tables(
        home_games, away_games, h2h_games,
        market='btts', side=side, line=None, limit=10,
    )

    return {
        'market': 'btts',
        'line': None,
        'side': side,
        'pickLabel': f'BTTS {side}',
        'odds': round(price, 2),
        'yesOdds': round(yes_odds, 2),
        'noOdds': round(no_odds, 2),
        'bookmaker': bookmaker,
        'vigPct': vig,
        'modelPct': model_pct,
        'impliedPct': implied_pct,
        'fairPct': fair_pct,
        'edgePct': edge_pct,
        'evPct': ev_pct,
        'expectedTotal': round(lam_h + lam_a, 2),
        'grade': grade,
        'forebet': fb or None,
        'forebetAgrees': fb_agrees,
        'h2hAgrees': h2h_agrees,
        'stats': {
            'home': {
                'n': hs['n'], 'avgScored': hs['avgScored'], 'avgConceded': hs['avgConceded'],
                'bttsPct': round(hs['bttsRate'] * 100, 1), 'scoredPct': round(hs['scoredRate'] * 100, 1),
                'last5Totals': hs['last5Totals'],
            },
            'away': {
                'n': as_['n'], 'avgScored': as_['avgScored'], 'avgConceded': as_['avgConceded'],
                'bttsPct': round(as_['bttsRate'] * 100, 1), 'scoredPct': round(as_['scoredRate'] * 100, 1),
                'last5Totals': as_['last5Totals'],
            },
            'h2h': {
                'n': h2h_n,
                'bttsPct': round(h2h_btts * 100, 1) if h2h_btts is not None else None,
                'scores': [g['score'] for g in h2h_games[:5]],
            },
            **cov,
        },
    }


# ---------------------------------------------------------------------------
# Settlement & Track Record
# ---------------------------------------------------------------------------

def settle_pick(pick: Dict[str, Any], score_home: int, score_away: int) -> Dict[str, Any]:
    """Return {'status': 'won'|'lost'|'void', 'score': 'sh-sa'}."""
    score_str = f'{score_home}-{score_away}'
    market = pick.get('market')
    side = str(pick.get('side') or '').upper()
    if market == 'btts':
        both = (score_home > 0 and score_away > 0)
        won = both if side == 'YES' else (not both)
        return {'status': 'won' if won else 'lost', 'score': score_str}
    line = pick.get('line')
    if line is None:
        return {'status': 'void', 'score': score_str}
    total = score_home + score_away
    if abs(total - float(line)) < 1e-6:
        return {'status': 'void', 'score': score_str}
    won = (total > float(line)) if side == 'OVER' else (total < float(line))
    return {'status': 'won' if won else 'lost', 'score': score_str}


def _summarize_record(picks: List[Dict[str, Any]]) -> Dict[str, Any]:
    settled = [p for p in picks if (p.get('result') or {}).get('status') in ('won', 'lost')]
    won = [p for p in settled if p['result']['status'] == 'won']
    void_n = sum(1 for p in picks if (p.get('result') or {}).get('status') == 'void')
    n = len(settled)
    profit = sum((float(p.get('odds') or 1.0) - 1.0) if p['result']['status'] == 'won' else -1.0 for p in settled)
    return {
        'n': n,
        'won': len(won),
        'void': void_n,
        'hitPct': round(len(won) * 100.0 / n, 1) if n else None,
        'roiPct': round(profit * 100.0 / n, 1) if n else None,
        'profitUnits': round(profit, 2) if n else None,
        'avgOdds': round(statistics.mean([float(p['odds']) for p in settled if p.get('odds')]), 2) if n else None,
    }


def settle_store_days(store: Dict[str, Any], result_store_path: Path = RESULT_STORE_PATH) -> int:
    """Settle pending picks across days in *store* using `outputs/result_store.json`."""
    if not result_store_path.exists():
        return 0
    try:
        rstore = json.loads(result_store_path.read_text(encoding='utf-8'))
    except Exception:
        return 0
    from result_store import is_plausible_score
    # Index finished games by (date, sport, folded_home, folded_away)
    by_key: Dict[Tuple[str, str, str, str], Tuple[int, int]] = {}
    for v in (rstore.values() if isinstance(rstore, dict) else []):
        if not isinstance(v, dict) or v.get('status') != 'finished':
            continue
        sh, sa = v.get('score_home'), v.get('score_away')
        if sh is None or sa is None:
            continue
        sp = str(v.get('sport') or '').lower()
        if not is_plausible_score(sp, sh, sa):
            continue
        dt = str(v.get('date') or '')[:10]
        fh, fa = fold(v.get('home_team'), sp), fold(v.get('away_team'), sp)
        if dt and sp and fh and fa:
            by_key[(dt, sp, fh, fa)] = (int(sh), int(sa))

    settled_count = 0
    for day_obj in store.get('days') or []:
        dt = day_obj.get('date')
        for p in day_obj.get('picks') or []:
            if (p.get('result') or {}).get('status') in ('won', 'lost', 'void'):
                continue
            sp = p.get('sport', '')
            fh, fa = fold(p.get('home'), sp), fold(p.get('away'), sp)
            sc = by_key.get((dt, sp, fh, fa))
            if sc is None and (dt, sp, fa, fh) in by_key:
                r = by_key[(dt, sp, fa, fh)]
                sc = (r[1], r[0])
            if sc is not None:
                p['result'] = settle_pick(p, sc[0], sc[1])
                settled_count += 1
    return settled_count


# ---------------------------------------------------------------------------
# Fixture loading + Availability enrichment
# ---------------------------------------------------------------------------

def _load_daily_matches(day: str, results_dir: Path = RESULTS_DIR) -> List[Dict[str, Any]]:
    """Merge Forebet + LiveSport daily match files for *day* without duplicates."""
    merged: Dict[Tuple[str, str, str], Dict[str, Any]] = {}
    files = sorted(results_dir.glob(f'matches_{day}_*.json'))
    for f in files:
        if 'table_tennis' in f.name:
            continue
        try:
            raw = json.loads(f.read_text(encoding='utf-8-sig'))
        except Exception:
            continue
        rows = raw.get('matches') if isinstance(raw, dict) else raw
        file_sport = raw.get('sport') if isinstance(raw, dict) else None
        if not file_sport:
            m = re.match(r'^matches_\d{4}-\d{2}-\d{2}_([a-z_]+?)(?:_forebet)?\.json$', f.name)
            file_sport = m.group(1) if m else ''
        for row in rows or []:
            if not isinstance(row, dict):
                continue
            sp = str(row.get('sport') or file_sport or '').strip().lower()
            if sp not in SPORTS:
                continue
            home = str(row.get('homeTeam') or row.get('home_team') or '').strip()
            away = str(row.get('awayTeam') or row.get('away_team') or '').strip()
            if not home or not away:
                continue
            if sp == 'tennis' and ('/' in home or '/' in away):
                continue
            key = (sp, fold(home, sp), fold(away, sp))
            rev_key = (sp, fold(away, sp), fold(home, sp))
            existing = merged.get(key) or merged.get(rev_key)
            if existing:
                if not existing.get('matchUrl') and row.get('matchUrl'):
                    existing['matchUrl'] = row['matchUrl']
                if not existing.get('forebet') and isinstance(row.get('forebet'), dict):
                    existing['forebet'] = row['forebet']
                if not existing.get('league') and row.get('league'):
                    existing['league'] = row['league']
                if not existing.get('time') and row.get('time'):
                    existing['time'] = row['time']
                continue
            merged[key] = {
                'sport': sp,
                'home': home,
                'away': away,
                'league': str(row.get('league') or ''),
                'time': str(row.get('time') or ''),
                'matchUrl': str(row.get('matchUrl') or row.get('livesportUrl') or ''),
                'forebet': row.get('forebet') if isinstance(row.get('forebet'), dict) else None,
            }
    return list(merged.values())


def _load_lineups_snapshot(path: Path = LINEUPS_SNAPSHOT_PATH) -> Dict[str, Any]:
    if not path.exists():
        return {}
    try:
        raw = json.loads(path.read_text(encoding='utf-8'))
        return raw if isinstance(raw, dict) else {}
    except Exception:
        return {}


def _lineup_context_fast(
    match: Dict[str, Any],
    lineups_table: Dict[str, Any],
) -> Optional[Dict[str, Any]]:
    """O(1) sport/league-isolated lineup lookup from `outputs/lineups_latest.json`."""
    if not lineups_table:
        return None
    try:
        from tools import availability_sources as avs
        sp = str(match.get('sport') or '').lower()
        lg = str(match.get('league') or '')
        _hk, hrows = avs.lookup_team_rows(lineups_table, sp, match['home'], league=lg)
        _ak, arows = avs.lookup_team_rows(lineups_table, sp, match['away'], league=lg)
        if not hrows and not arows:
            return None
        home_out = [r['name'] for r in hrows if r.get('status') == 'out']
        away_out = [r['name'] for r in arows if r.get('status') == 'out']
        home_starters = sum(1 for r in hrows if r.get('status') == 'plays')
        away_starters = sum(1 for r in arows if r.get('status') == 'plays')
        sources = sorted({str(r.get('source')) for r in (hrows + arows) if r.get('source')})
        if not home_out and not away_out and not home_starters and not away_starters:
            return None
        return {
            'homeOut': home_out[:4],
            'awayOut': away_out[:4],
            'homeOutCount': len(home_out),
            'awayOutCount': len(away_out),
            'homeConfirmed': home_starters,
            'awayConfirmed': away_starters,
            'sources': sources,
        }
    except Exception:
        return None


def _pick_id(day: str, sport: str, home: str, away: str, market: str, line: Any) -> str:
    raw = f'{day}|{sport}|{fold(home, sport)}|{fold(away, sport)}|{market}|{line}'
    return hashlib.sha1(raw.encode('utf-8')).hexdigest()[:12]


# ---------------------------------------------------------------------------
# Main daily builder
# ---------------------------------------------------------------------------

def build_day(
    day: str,
    *,
    max_ls_odds: int = 80,
    with_lineups: bool = True,
    results_dir: Path = RESULTS_DIR,
) -> Dict[str, Any]:
    matches = _load_daily_matches(day, results_dir)
    history = TeamScoreHistory()
    lineups_table = _load_lineups_snapshot() if with_lineups else {}

    # 1. Fetch Pinnacle full-match totals board once per sport (always all 7 sports!)
    pinnacle_boards: Dict[str, List[Dict[str, Any]]] = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        futs = {sp: pool.submit(fetch_pinnacle_totals_board, sp) for sp in SPORTS}
        for sp, fut in futs.items():
            try:
                pinnacle_boards[sp] = fut.result() or []
            except Exception:
                pinnacle_boards[sp] = []

    # 2. Match scraped daily fixtures to Pinnacle, AND append live upcoming Pinnacle
    #    fixtures (within day .. day+1) not yet in daily scraped files so the board
    #    always carries live Pinnacle lines across all 7 sports (incl. Sets O/U).
    pinnacle_hits: Dict[int, Dict[str, Any]] = {}
    matched_pinnacle_keys: set = set()
    for idx, m in enumerate(matches):
        sp = m['sport']
        pm = find_pinnacle_totals(m['home'], m['away'], sp, pinnacle_boards.get(sp, []))
        if pm:
            pinnacle_hits[idx] = pm
            matched_pinnacle_keys.add((sp, pm['homeFold'], pm['awayFold']))

    next_day = (datetime.strptime(day, '%Y-%m-%d').date() + timedelta(days=1)).isoformat()
    for sp, board in pinnacle_boards.items():
        for pm in board:
            st = str(pm.get('startTime') or '')[:10]
            if st and st not in (day, next_day):
                continue
            pk = (sp, pm['homeFold'], pm['awayFold'])
            if pk in matched_pinnacle_keys:
                continue
            if sp == 'tennis' and ('/' in pm['home'] or '/' in pm['away']):
                continue
            idx = len(matches)
            matches.append({
                'sport': sp,
                'home': pm['home'],
                'away': pm['away'],
                'league': pm.get('league') or '',
                'time': str(pm.get('startTime') or '')[11:16],
                'matchUrl': '',
                'forebet': None,
            })
            pinnacle_hits[idx] = pm
            matched_pinnacle_keys.add(pk)

    # 3. Queue LiveSport GraphQL lookups (for Football BTTS & non-Pinnacle O/U) with 30s cap
    ls_queue: List[Tuple[int, str, str, bool, bool]] = []
    for idx, m in enumerate(matches):
        eid = _extract_ls_event_id(m.get('matchUrl'))
        if not eid:
            continue
        sp = m['sport']
        need_ou = idx not in pinnacle_hits
        need_btts = (sp == 'football')
        if need_ou or need_btts:
            ls_queue.append((idx, eid, sp, need_ou, need_btts))

    ls_queue.sort(key=lambda x: (
        0 if matches[x[0]].get('forebet') else 1,
        0 if x[2] == 'football' else 1,
        x[0],
    ))
    ls_results: Dict[int, Dict[str, Any]] = {}
    ls_deadline = time.monotonic() + 25.0
    pool = ThreadPoolExecutor(max_workers=8)
    try:
        futs = [
            (idx, pool.submit(fetch_livesport_markets, eid, sp, need_ou=need_ou, need_btts=need_btts))
            for idx, eid, sp, need_ou, need_btts in ls_queue[:max_ls_odds]
        ]
        for idx, fut in futs:
            rem = ls_deadline - time.monotonic()
            if rem <= 0:
                break
            try:
                ls_results[idx] = fut.result(timeout=min(4.0, rem)) or {}
            except Exception:
                pass
    finally:
        pool.shutdown(wait=False, cancel_futures=True)

    # 4. Analyze every match with real bookmaker lines
    picks: List[Dict[str, Any]] = []
    stats_counts = {
        'matchesScanned': len(matches),
        'withPinnacleLines': len(pinnacle_hits),
        'withLivesportLines': sum(1 for v in ls_results.values() if v.get('totals') or v.get('btts')),
    }

    for idx, m in enumerate(matches):
        sp = m['sport']
        home, away = m['home'], m['away']
        hg = history.team_games(home, sp, day, limit=15)
        ag = history.team_games(away, sp, day, limit=15)
        h2h = history.h2h_games(home, away, sp, day, limit=10)
        if min(len(hg), len(ag)) < 3:
            continue

        pm = pinnacle_hits.get(idx)
        lsm = ls_results.get(idx) or {}
        totals_lines = (pm['totals'] if pm else None) or lsm.get('totals') or []
        ou_book = 'pinnacle' if pm else (lsm.get('bookmaker') or 'livesport')
        kickoff = (pm.get('startTime') if pm else None) or None

        candidate_analyses: List[Dict[str, Any]] = []

        if sp in ('tennis', 'volleyball'):
            sets_ln = _pick_main_line(totals_lines, 'sets', sp)
            if sets_ln:
                an = analyze_over_under(
                    sport=sp, market_type='sets_ou',
                    line=sets_ln['line'], over_odds=sets_ln['over'], under_odds=sets_ln['under'],
                    bookmaker=ou_book, home_games=hg, away_games=ag, h2h_games=h2h, forebet=m.get('forebet'),
                )
                if an:
                    candidate_analyses.append(an)
        else:
            main_ln = _pick_main_line(totals_lines, 'totals', sp)
            if main_ln:
                an = analyze_over_under(
                    sport=sp, market_type='over_under',
                    line=main_ln['line'], over_odds=main_ln['over'], under_odds=main_ln['under'],
                    bookmaker=ou_book, home_games=hg, away_games=ag, h2h_games=h2h, forebet=m.get('forebet'),
                )
                if an:
                    candidate_analyses.append(an)

        if sp == 'football' and lsm.get('btts'):
            btts_q = lsm['btts']
            an_b = analyze_btts(
                yes_odds=btts_q['yes'], no_odds=btts_q['no'],
                bookmaker=lsm.get('bttsBookmaker') or 'livesport',
                home_games=hg, away_games=ag, h2h_games=h2h, forebet=m.get('forebet'),
            )
            if an_b:
                candidate_analyses.append(an_b)

        if not candidate_analyses:
            continue

        lineup_info = _lineup_context_fast(m, lineups_table) if with_lineups else None

        for an in candidate_analyses:
            rec = {
                'id': _pick_id(day, sp, home, away, an['market'], an['line']),
                'date': day,
                'sport': sp,
                'league': m.get('league') or (pm.get('league') if pm else '') or '',
                'time': m.get('time') or '',
                'kickoff': kickoff,
                'home': home,
                'away': away,
                'match': f'{home} vs {away}',
                **an,
                'lineups': lineup_info,
                'result': None,
            }
            picks.append(rec)

    grade_rank = {'A': 0, 'B': 1, 'C': 2}
    picks.sort(key=lambda p: (grade_rank.get(p['grade'], 9), -(p.get('edgePct') or 0.0)))

    return {
        'date': day,
        'generatedAt': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'stats': stats_counts,
        'picks': picks,
    }


def _vault_path_for(output_path: Path) -> Path:
    return output_path.parent / 'vault' / (output_path.stem + '.enc')


def update_store(
    day: str,
    *,
    output_path: Path = OUTPUT_PATH,
    max_ls_odds: int = 120,
    with_lineups: bool = True,
) -> Dict[str, Any]:
    """Run daily totals/BTTS analysis, settle past days, compute public record, save JSON (+ encrypted Pro vault)."""
    from tools import pro_vault

    vault_p = _vault_path_for(output_path)
    existing: Dict[str, Any] = {'days': []}
    dec = pro_vault.read_vault(vault_p)
    if isinstance(dec, dict) and isinstance(dec.get('days'), list):
        existing = dec
    elif output_path.exists():
        try:
            existing = json.loads(output_path.read_text(encoding='utf-8'))
        except Exception:
            existing = {'days': []}

    day_entry = build_day(day, max_ls_odds=max_ls_odds, with_lineups=with_lineups)
    old_days = [d for d in (existing.get('days') or []) if d.get('date') != day]
    # Keep previously settled results if re-running the same day
    prev_today = next((d for d in (existing.get('days') or []) if d.get('date') == day), None)
    if prev_today:
        prev_by_id = {p['id']: p for p in (prev_today.get('picks') or []) if p.get('id')}
        for p in day_entry['picks']:
            old_p = prev_by_id.get(p['id'])
            if old_p and old_p.get('result'):
                p['result'] = old_p['result']

    days = sorted([day_entry] + old_days, key=lambda d: d.get('date', ''), reverse=True)[:KEEP_DAYS]
    store: Dict[str, Any] = {
        'updatedAt': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'days': days,
    }

    settled_now = settle_store_days(store)

    all_picks = [p for d in days for p in (d.get('picks') or [])]
    record = {
        'all': _summarize_record(all_picks),
        'bySport': {sp: _summarize_record([p for p in all_picks if p.get('sport') == sp])
                    for sp in sorted({p.get('sport', '') for p in all_picks if p.get('sport')})},
        'byMarket': {mk: _summarize_record([p for p in all_picks if p.get('market') == mk])
                     for mk in ('over_under', 'btts', 'sets_ou')},
        'byGrade': {gr: _summarize_record([p for p in all_picks if p.get('grade') == gr])
                    for gr in ('A', 'B', 'C')},
    }
    store['record'] = record
    store['settledThisRun'] = settled_now

    output_path.parent.mkdir(parents=True, exist_ok=True)
    if pro_vault.is_vault_active():
        pro_vault.write_vault(vault_p, store)
        public_store = pro_vault.redact_totals_store_for_public(store)
        tmp = output_path.with_suffix('.tmp')
        tmp.write_text(json.dumps(public_store, ensure_ascii=False, indent=2), encoding='utf-8')
        os.replace(tmp, output_path)
    else:
        tmp = output_path.with_suffix('.tmp')
        tmp.write_text(json.dumps(store, ensure_ascii=False, indent=2), encoding='utf-8')
        os.replace(tmp, output_path)
    return store


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description='Build outputs/totals_btts.json (O/U, BTTS & Sets O/U).')
    ap.add_argument('--date', default='', help='YYYY-MM-DD (default: today UTC)')
    ap.add_argument('--max-ls-odds', type=int, default=140, help='Max LiveSport GraphQL odds lookups')
    ap.add_argument('--no-lineups', action='store_true', help='Skip live lineup/injury fetch')
    args = ap.parse_args(argv)
    day = args.date.strip() or datetime.now(timezone.utc).date().isoformat()
    store = update_store(day, max_ls_odds=args.max_ls_odds, with_lineups=not args.no_lineups)
    today_obj = next((d for d in store['days'] if d['date'] == day), {})
    picks = today_obj.get('picks') or []
    by_mk: Dict[str, int] = {}
    by_gr: Dict[str, int] = {}
    for p in picks:
        by_mk[p['market']] = by_mk.get(p['market'], 0) + 1
        by_gr[p['grade']] = by_gr.get(p['grade'], 0) + 1
    print(
        f"totals_btts {day}: scanned={today_obj.get('stats', {}).get('matchesScanned', 0)}, "
        f"pinnacle={today_obj.get('stats', {}).get('withPinnacleLines', 0)}, "
        f"livesport={today_obj.get('stats', {}).get('withLivesportLines', 0)}, "
        f"picks={len(picks)} (markets={by_mk}, grades={by_gr}, settled_now={store.get('settledThisRun', 0)})"
    )
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
