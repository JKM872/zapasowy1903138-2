"""Pinnacle sharp-vs-market multi-bookmaker odds comparator.

Queries multiple bookmakers in parallel via the existing pure-HTTP odds
GraphQL endpoint (zero extra infrastructure, $0 cost), strips vig from
Pinnacle's sharp line (or the lowest-vig book when Pinnacle is absent), and
calculates Best Available Odds, % vs Pinnacle, and +EV% vs Fair Probability
for every outcome — alongside opening -> current movement.
"""
from __future__ import annotations

import concurrent.futures
import os
import sys
import threading
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from livesport_odds_api import SPORT_BET_TYPES  # noqa: E402
from pinnacle_full_odds import (  # noqa: E402
    GRAPHQL_HASH,
    GRAPHQL_URL,
    implied_prob,
    remove_vig_three_way,
    remove_vig_two_way,
)

# (slug, bookmaker_id, display_name, is_sharp)
COMPARE_BOOKMAKERS: List[Tuple[str, str, str, bool]] = [
    ('pinnacle', '3', 'Pinnacle', True),
    ('bet365', '16', 'Bet365', False),
    ('unibet', '8', 'Unibet', False),
    ('bwin', '14', 'Bwin', False),
    ('william_hill', '43', 'William Hill', False),
    ('1xbet', '1', '1xBet', False),
    ('betfair', '24', 'Betfair', False),
    ('nordicbet', '165', 'NordicBet', False),
]

_HEADERS = {
    'User-Agent': (
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
        'AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36'
    ),
    'Accept': 'application/json',
    'Accept-Language': 'en-US,en;q=0.9,pl;q=0.8',
    'Origin': 'https://www.livesport.com',
    'Referer': 'https://www.livesport.com/',
    'x-geoip-code': 'PL',
    'x-geoip-subdivision': 'PL10',
}

_CACHE_TTL_S = 300.0
_CACHE_MAX = 128
_CACHE: Dict[Tuple[str, str], Tuple[float, List[Dict[str, Any]]]] = {}
_CACHE_LOCK = threading.Lock()


def _to_float(val: Any) -> Optional[float]:
    try:
        v = float(val)
    except (TypeError, ValueError):
        return None
    if v != v or v <= 1.0 or v > 100.0:
        return None
    return round(v, 3)


def _parse_outcome(item: Any) -> Optional[Dict[str, Any]]:
    if not isinstance(item, dict):
        return None
    val = _to_float(item.get('value'))
    if val is None:
        return None
    opening = _to_float(item.get('opening'))
    change = item.get('change') if isinstance(item.get('change'), dict) else {}
    movement = change.get('type') if change.get('type') in ('UP', 'DOWN') else None
    pct = None
    if opening and opening > 1.0:
        pct = round((val - opening) / opening * 100.0, 1)
    return {
        'odds': val,
        'opening': opening,
        'movement': movement,
        'changePct': pct,
    }


def _calc_vig(home: Optional[float], draw: Optional[float], away: Optional[float]) -> Optional[float]:
    parts = [implied_prob(x) for x in (home, draw, away) if x is not None and x > 1.0]
    if len(parts) < 2:
        return None
    return round(sum(p for p in parts if p is not None) - 100.0, 2)


def _fetch_one(
    event_id: str,
    bet_type: str,
    has_draw: bool,
    book: Tuple[str, str, str, bool],
    timeout: float,
) -> Optional[Dict[str, Any]]:
    slug, bid, name, is_sharp = book
    try:
        resp = requests.get(
            GRAPHQL_URL,
            params={
                '_hash': GRAPHQL_HASH,
                'eventId': event_id,
                'bookmakerId': bid,
                'betType': bet_type,
                'betScope': 'FULL_TIME',
            },
            headers=_HEADERS,
            timeout=timeout,
        )
        if resp.status_code != 200:
            return None
        payload = resp.json()
    except Exception:
        return None

    data = payload.get('data') if isinstance(payload, dict) else None
    if not isinstance(data, dict):
        return None
    odds_obj = data.get('findPrematchOddsForBookmaker')
    if not isinstance(odds_obj, dict):
        for val in data.values():
            if isinstance(val, dict) and ('home' in val or 'away' in val):
                odds_obj = val
                break
    if not isinstance(odds_obj, dict):
        return None

    h = _parse_outcome(odds_obj.get('home'))
    d = _parse_outcome(odds_obj.get('draw')) if has_draw else None
    a = _parse_outcome(odds_obj.get('away'))
    if not h and not a:
        return None

    h_val = h['odds'] if h else None
    d_val = d['odds'] if d else None
    a_val = a['odds'] if a else None
    return {
        'slug': slug,
        'name': name,
        'isSharp': is_sharp,
        'home': h,
        'draw': d,
        'away': a,
        'homeOdds': h_val,
        'drawOdds': d_val,
        'awayOdds': a_val,
        'vigPct': _calc_vig(h_val, d_val, a_val),
    }


def fetch_bookmaker_quotes(
    event_id: str,
    sport: str = 'football',
    timeout: float = 4.0,
) -> List[Dict[str, Any]]:
    """Fetch quotes across COMPARE_BOOKMAKERS concurrently with 5-minute TTL cache."""
    ev_id = str(event_id or '').strip()
    sp = str(sport or 'football').strip().lower()
    if not ev_id:
        return []
    key = (ev_id, sp)
    now = time.monotonic()
    with _CACHE_LOCK:
        hit = _CACHE.get(key)
        if hit and (now - hit[0]) < _CACHE_TTL_S:
            return hit[1]

    cfg = SPORT_BET_TYPES.get(sp, SPORT_BET_TYPES['football'])
    bet_type = cfg['betType']
    has_draw = bool(cfg['has_draw'])

    quotes: List[Dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(COMPARE_BOOKMAKERS)) as pool:
        futs = [
            pool.submit(_fetch_one, ev_id, bet_type, has_draw, book, timeout)
            for book in COMPARE_BOOKMAKERS
        ]
        for fut in futs:
            try:
                res = fut.result()
                if res:
                    quotes.append(res)
            except Exception:
                continue

    with _CACHE_LOCK:
        if len(_CACHE) >= _CACHE_MAX:
            _CACHE.clear()
        _CACHE[key] = (now, quotes)
    return quotes


def _quote_from_stored(stored_odds: Dict[str, Any], has_draw: bool) -> Optional[Dict[str, Any]]:
    h_val = _to_float(stored_odds.get('home') if stored_odds.get('home') is not None else stored_odds.get('home_odds'))
    d_val = (
        _to_float(stored_odds.get('draw') if stored_odds.get('draw') is not None else stored_odds.get('draw_odds'))
        if has_draw
        else None
    )
    a_val = _to_float(stored_odds.get('away') if stored_odds.get('away') is not None else stored_odds.get('away_odds'))
    if not h_val and not a_val:
        return None
    bm_raw = str(stored_odds.get('bookmaker') or stored_odds.get('source') or 'Market').strip()
    is_pin = bm_raw.lower() == 'pinnacle'
    return {
        'slug': 'pinnacle' if is_pin else bm_raw.lower().replace(' ', '_'),
        'name': 'Pinnacle' if is_pin else bm_raw,
        'isSharp': is_pin,
        'home': {'odds': h_val, 'opening': None, 'movement': None, 'changePct': None} if h_val else None,
        'draw': {'odds': d_val, 'opening': None, 'movement': None, 'changePct': None} if d_val else None,
        'away': {'odds': a_val, 'opening': None, 'movement': None, 'changePct': None} if a_val else None,
        'homeOdds': h_val,
        'drawOdds': d_val,
        'awayOdds': a_val,
        'vigPct': _calc_vig(h_val, d_val, a_val),
    }


def _fair_from_sharp(sharp: Dict[str, Any], has_draw: bool) -> Dict[str, Any]:
    h, d, a = sharp.get('homeOdds'), sharp.get('drawOdds'), sharp.get('awayOdds')
    if has_draw and d is not None:
        fh, fd, fa, vig = remove_vig_three_way(h, d, a)
    else:
        fh, fa, vig = remove_vig_two_way(h, a)
        fd = None

    def _fair_odds(p: Optional[float]) -> Optional[float]:
        return round(100.0 / p, 3) if p and p > 0 else None

    return {
        'source': sharp.get('name') or 'Pinnacle',
        'sourceMode': 'pinnacle' if sharp.get('slug') == 'pinnacle' else 'lowest_vig',
        'vigPct': vig,
        'homeProb': fh,
        'drawProb': fd,
        'awayProb': fa,
        'homeFairOdds': _fair_odds(fh),
        'drawFairOdds': _fair_odds(fd),
        'awayFairOdds': _fair_odds(fa),
    }


def compute_comparison(
    quotes: List[Dict[str, Any]],
    sport: str = 'football',
    stored_odds: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Pure comparison engine: sharp benchmark, No-Vig fair line, best odds & +EV%."""
    sp = str(sport or 'football').strip().lower()
    cfg = SPORT_BET_TYPES.get(sp, SPORT_BET_TYPES['football'])
    has_draw = bool(cfg['has_draw']) or any(q.get('drawOdds') is not None for q in (quotes or []))

    rows = [dict(q) for q in (quotes or []) if isinstance(q, dict) and (q.get('homeOdds') or q.get('awayOdds'))]
    if not rows and isinstance(stored_odds, dict):
        fb = _quote_from_stored(stored_odds, has_draw)
        if fb:
            rows = [fb]

    if not rows:
        return {
            'hasDraw': has_draw,
            'bookmakerCount': 0,
            'sharpBenchmark': None,
            'fairLine': None,
            'bestPrices': {},
            'bookmakers': [],
        }

    # Prefer Pinnacle as sharp benchmark; else lowest vig bookmaker with full outcome pricing
    pin = next((r for r in rows if r.get('slug') == 'pinnacle'), None)
    if pin is not None:
        sharp = pin
    else:
        complete = [r for r in rows if r.get('vigPct') is not None]
        sharp = min(complete, key=lambda r: float(r['vigPct'])) if complete else rows[0]

    fair = _fair_from_sharp(sharp, has_draw)

    # Sort Pinnacle first, then ascending by vigPct
    rows.sort(key=lambda r: (
        0 if r.get('slug') == 'pinnacle' else 1,
        float(r['vigPct']) if r.get('vigPct') is not None else 999.0,
        str(r.get('name') or ''),
    ))

    sides = ('home', 'draw', 'away') if has_draw else ('home', 'away')
    best_prices: Dict[str, Dict[str, Any]] = {}
    for side in sides:
        field_o = f'{side}Odds'
        cand = [r for r in rows if (r.get(field_o) or 0) > 1.0]
        if not cand:
            continue
        best_row = max(cand, key=lambda r: float(r[field_o]))
        best_o = float(best_row[field_o])
        pin_o = pin.get(field_o) if pin else None
        fair_p = fair.get(f'{side}Prob')
        fair_o = fair.get(f'{side}FairOdds')
        vs_pin = round((best_o / float(pin_o) - 1.0) * 100.0, 2) if (pin_o and float(pin_o) > 1.0) else None
        ev_pct = round((best_o * (float(fair_p) / 100.0) - 1.0) * 100.0, 2) if fair_p else None
        best_prices[side] = {
            'side': side,
            'bestOdds': round(best_o, 3),
            'bestBook': best_row.get('name'),
            'pinnacleOdds': round(float(pin_o), 3) if pin_o else None,
            'fairOdds': fair_o,
            'fairProb': fair_p,
            'vsPinnaclePct': vs_pin,
            'evVsFairPct': ev_pct,
            'isPositiveEv': bool(ev_pct is not None and ev_pct > 0.0),
        }

    return {
        'hasDraw': has_draw,
        'bookmakerCount': len(rows),
        'sharpBenchmark': sharp.get('name'),
        'fairLine': fair,
        'bestPrices': best_prices,
        'bookmakers': rows,
    }


def compare_match_odds(
    event_id: str,
    sport: str = 'football',
    home: str = '',
    away: str = '',
    day: str = '',
    stored_odds: Optional[Dict[str, Any]] = None,
    live_fetch: bool = True,
) -> Dict[str, Any]:
    """Compare Pinnacle sharp fair line against multiple bookmakers for one event."""
    quotes = fetch_bookmaker_quotes(event_id, sport) if (live_fetch and event_id) else []
    comp = compute_comparison(quotes, sport=sport, stored_odds=stored_odds)
    odds_move = None
    if day and home and away:
        try:
            import odds_movement as om
            tmp: Dict[str, Any] = {}
            om.enrich(tmp, day, sport, home, away, 'home')
            odds_move = tmp.get('oddsMove')
        except Exception:
            odds_move = None
    return {
        'eventId': event_id,
        'sport': str(sport or 'football').lower(),
        'homeTeam': home,
        'awayTeam': away,
        **comp,
        'oddsMove': odds_move,
        'updatedAt': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
    }
