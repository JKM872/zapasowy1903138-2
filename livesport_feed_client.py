"""Pure-HTTP Livesport / Flashscore structured feed client.

Replaces Selenium / Puppeteer / Forebet with fast, deterministic HTTP feed
parsing across every active head-to-head sport on Livesport:
  - f_{sid}_{day}_2_pl_1     : full day schedule + leagues + stage IDs
  - fo_{sid}_{day}_2_pl_1_0  : bulk opening & current odds
  - df_hh_1_{event_id}       : up to 50 overall / ~25 home / ~25 away / H2H /
                               exact tennis surfaces with competition labels
  - df_to_1_{event_id}       : live league standings (cached per stage_id)

Never uses Forebet or any Cloudflare bypass logic.
"""
from __future__ import annotations

import os
import random
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import requests

from competition_classifier import classify_competition

FEED_BASE = os.getenv('LIVESPORT_FEED_BASE', 'https://local-global.flashscore.ninja/2/x/feed/')
FEED_HEADERS = {
    'Referer': 'https://www.livesport.com/',
    'Origin': 'https://www.livesport.com',
    'x-fsign': 'SW9D1eZo',
    'User-Agent': (
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
        'AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'
    ),
    'Accept': '*/*',
    'Accept-Language': 'en-US,en;q=0.9,pl;q=0.8',
}

# Full registry of 24 active head-to-head Livesport sports.
LIVESPORT_SPORTS: Dict[str, Dict[str, Any]] = {
    # Core 8 — emit matches_<date>_<sport>_forebet.json for zero-break PicklyPro compat
    'football':          {'sid': 1,  'two_way': False, 'model': 'poisson',        'sofascore': 'football',          'pinnacle': 29, 'group': 'core'},
    'tennis':            {'sid': 2,  'two_way': True,  'model': 'set_tennis',     'sofascore': 'tennis',            'pinnacle': 33, 'group': 'core'},
    'basketball':        {'sid': 3,  'two_way': True,  'model': 'gaussian',       'sofascore': 'basketball',        'pinnacle': 4,  'group': 'core'},
    'hockey':            {'sid': 4,  'two_way': False, 'model': 'poisson_ot',     'sofascore': 'ice-hockey',        'pinnacle': 19, 'group': 'core'},
    'baseball':          {'sid': 6,  'two_way': True,  'model': 'pythagorean',    'sofascore': 'baseball',          'pinnacle': 3,  'group': 'core'},
    'handball':          {'sid': 7,  'two_way': False, 'model': 'gaussian',       'sofascore': 'handball',          'pinnacle': 18, 'group': 'core'},
    'rugby':             {'sid': 8,  'two_way': False, 'model': 'gaussian',       'sofascore': 'rugby',             'pinnacle': 27, 'group': 'core'},
    'volleyball':        {'sid': 12, 'two_way': True,  'model': 'set_volleyball', 'sofascore': 'volleyball',        'pinnacle': 34, 'group': 'core'},
    # Core 9th + extended Livesport sports — emit matches_<date>_<sport>_pickly.json
    'table_tennis':      {'sid': 25, 'two_way': True,  'model': 'set_generic',    'sofascore': 'table-tennis',      'pinnacle': None, 'group': 'core_pickly'},
    'american_football': {'sid': 5,  'two_way': True,  'model': 'gaussian',       'sofascore': 'american-football', 'pinnacle': 15,   'group': 'extended_team'},
    'floorball':         {'sid': 9,  'two_way': False, 'model': 'poisson',        'sofascore': 'floorball',         'pinnacle': None, 'group': 'extended_team'},
    'bandy':             {'sid': 10, 'two_way': False, 'model': 'poisson',        'sofascore': 'bandy',             'pinnacle': None, 'group': 'extended_team'},
    'futsal':            {'sid': 11, 'two_way': False, 'model': 'poisson',        'sofascore': 'futsal',            'pinnacle': None, 'group': 'extended_team'},
    'cricket':           {'sid': 13, 'two_way': True,  'model': 'cricket',        'sofascore': 'cricket',           'pinnacle': None, 'group': 'extended_team'},
    'darts':             {'sid': 14, 'two_way': True,  'model': 'set_generic',    'sofascore': 'darts',             'pinnacle': None, 'group': 'extended_individual'},
    'snooker':           {'sid': 15, 'two_way': True,  'model': 'set_generic',    'sofascore': 'snooker',           'pinnacle': None, 'group': 'extended_individual'},
    'boxing':            {'sid': 16, 'two_way': True,  'model': 'combat',         'sofascore': 'boxing',            'pinnacle': 6,    'group': 'extended_individual'},
    'beach_volleyball':  {'sid': 17, 'two_way': True,  'model': 'set_generic',    'sofascore': 'beach-volleyball',  'pinnacle': None, 'group': 'extended_individual'},
    'rugby_league':      {'sid': 19, 'two_way': False, 'model': 'gaussian',       'sofascore': 'rugby',             'pinnacle': None, 'group': 'extended_team'},
    'badminton':         {'sid': 21, 'two_way': True,  'model': 'set_generic',    'sofascore': 'badminton',         'pinnacle': None, 'group': 'extended_individual'},
    'water_polo':        {'sid': 22, 'two_way': False, 'model': 'gaussian',       'sofascore': 'water-polo',        'pinnacle': None, 'group': 'extended_team'},
    'field_hockey':      {'sid': 24, 'two_way': False, 'model': 'poisson',        'sofascore': 'field-hockey',      'pinnacle': None, 'group': 'extended_team'},
    'mma':               {'sid': 28, 'two_way': True,  'model': 'combat',         'sofascore': 'mma',               'pinnacle': 22,   'group': 'extended_individual'},
    'esports':           {'sid': 36, 'two_way': True,  'model': 'set_generic',    'sofascore': 'esports',           'pinnacle': None, 'group': 'extended_individual'},
}

CORE_FOREBET_COMPAT_SPORTS = frozenset({
    'football', 'basketball', 'volleyball', 'handball',
    'hockey', 'tennis', 'baseball', 'rugby',
})

EXTENDED_TEAM_SPORTS: List[str] = [
    k for k, v in LIVESPORT_SPORTS.items() if v['group'] == 'extended_team'
]
EXTENDED_INDIVIDUAL_SPORTS: List[str] = [
    k for k, v in LIVESPORT_SPORTS.items() if v['group'] == 'extended_individual'
]
SPORT_ALIASES: Dict[str, List[str]] = {
    'all': list(LIVESPORT_SPORTS.keys()),
    'core': sorted(CORE_FOREBET_COMPAT_SPORTS) + ['table_tennis'],
    'extended_team': EXTENDED_TEAM_SPORTS,
    'extended_individual': EXTENDED_INDIVIDUAL_SPORTS,
}


def resolve_sport_list(spec: str) -> List[str]:
    """Expand a sport name, comma-separated list, or alias into valid sport keys."""
    out: List[str] = []
    seen = set()
    for raw in (spec or '').split(','):
        key = raw.strip().lower()
        if not key:
            continue
        if key == 'soccer':
            key = 'football'
        elif key == 'ice-hockey':
            key = 'hockey'
        expanded = SPORT_ALIASES.get(key, [key])
        for sp in expanded:
            if sp in LIVESPORT_SPORTS and sp not in seen:
                seen.add(sp)
                out.append(sp)
    return out


def _kv_dict(token: str) -> Dict[str, str]:
    d: Dict[str, str] = {}
    for kv in token.split('¬'):
        if '÷' in kv:
            k, v = kv.split('÷', 1)
            d.setdefault(k, v)
    return d


def _safe_int(val: Any) -> Optional[int]:
    if val is None or val == '':
        return None
    try:
        return int(str(val).strip())
    except (TypeError, ValueError):
        return None


def _safe_odd(val: Any) -> Optional[float]:
    if val is None or val == '':
        return None
    try:
        f = float(str(val).strip())
        return round(f, 3) if f > 1.0 else None
    except (TypeError, ValueError):
        return None


def _parse_surface(league_label: str) -> Optional[str]:
    low = (league_label or '').lower()
    if 'indoor' in low and 'hard' in low:
        return 'indoor'
    if 'clay' in low or 'ziemna' in low or 'cegl' in low:
        return 'clay'
    if 'grass' in low or 'traw' in low:
        return 'grass'
    if 'indoor' in low or 'hala' in low or 'carpet' in low:
        return 'indoor'
    if 'hard' in low or 'twarda' in low:
        return 'hard'
    return None


def _parse_league_name(za: str, zy: str) -> Tuple[str, str]:
    country = (zy or '').strip()
    league = (za or '').strip()
    if ':' in league:
        prefix, rest = league.split(':', 1)
        if not country:
            country = prefix.strip().title()
        league = rest.strip()
    return country, league


def _norm_tokens(name: Any) -> set:
    return set(re.findall(r'[a-z0-9]+', str(name or '').lower()))


def _token_overlap(a: str, b: str) -> float:
    ta, tb = _norm_tokens(a), _norm_tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / max(len(ta), len(tb))


def _parse_score_pair(d: Dict[str, str]) -> Tuple[Optional[int], Optional[int]]:
    ku = _safe_int(d.get('KU'))
    kt = _safe_int(d.get('KT'))
    if ku is not None and kt is not None:
        return ku, kt
    kl = str(d.get('KL') or '').strip()
    m = re.match(r'^(\d+)\s*[:\-]\s*(\d+)$', kl)
    if m:
        return int(m.group(1)), int(m.group(2))
    return None, None


def _map_wis(wis_raw: str, gf: Optional[int], ga: Optional[int],
             won_star: Optional[bool]) -> Tuple[Optional[str], bool]:
    """Map Livesport WIS code to (W/D/L, is_ot)."""
    w = (wis_raw or '').strip().lower()
    if w == 'w':
        return 'W', False
    if w in ('wo', 'wp', 'w_ot', 'w_pen'):
        return 'W', True
    if w == 'd':
        return 'D', False
    if w in ('lo', 'lp', 'l_ot', 'l_pen'):
        return 'L', True
    if w == 'l':
        return 'L', False
    if won_star is True:
        return 'W', False
    if won_star is False:
        return 'L', False
    if gf is not None and ga is not None:
        if gf > ga:
            return 'W', False
        if gf < ga:
            return 'L', False
        return 'D', False
    return None, False


def _match_surface_section(ka_low: str, target_surface: Optional[str]) -> bool:
    if not target_surface:
        return False
    ts = target_surface.lower().strip()
    if ts == 'indoor':
        return 'indoor' in ka_low or 'carpet' in ka_low
    if ts == 'clay':
        return 'clay' in ka_low
    if ts == 'grass':
        return 'grass' in ka_low
    if ts == 'hard':
        return 'hard' in ka_low and 'indoor' not in ka_low
    return ts in ka_low


def _date_offset(date_str: str) -> int:
    today = datetime.now(timezone.utc).date()
    target = datetime.strptime(date_str, '%Y-%m-%d').date()
    return (target - today).days


def _parse_stat_num(raw: Any) -> Optional[float]:
    s = str(raw or '').strip().replace('%', '').replace(',', '.')
    if not s:
        return None
    m = re.search(r'-?\d+(?:\.\d+)?', s)
    if not m:
        return None
    try:
        return float(m.group(0))
    except ValueError:
        return None


def _compute_live_minute(
    status_code: str,
    period_code: str,
    ao_ts: Optional[int],
    sport_l: str,
) -> str:
    if status_code == '3':
        return 'FT'
    if status_code != '2':
        return ''
    if period_code in ('38', '46', '10', '11'):
        return 'HT'
    if sport_l == 'football':
        if ao_ts is not None:
            elapsed = max(1, int((time.time() - ao_ts) // 60) + 1)
            if period_code == '12':
                return str(min(45, elapsed))
            if period_code == '13':
                return str(45 + min(45, elapsed))
            if period_code in ('43', '44'):
                return str(90 + min(30, elapsed))
        return 'LIVE'
    period_map = {
        'football': {'12': '1H', '13': '2H', '43': 'ET', '44': 'ET'},
        'hockey': {'14': 'P1', '15': 'P2', '16': 'P3', '43': 'OT', '44': 'SO'},
        'basketball': {'14': 'Q1', '15': 'Q2', '16': 'Q3', '17': 'Q4', '43': 'OT'},
        'handball': {'12': '1H', '13': '2H', '43': 'ET'},
        'volleyball': {'14': 'S1', '15': 'S2', '16': 'S3', '17': 'S4', '18': 'S5'},
        'tennis': {'14': 'S1', '15': 'S2', '16': 'S3', '17': 'S4', '18': 'S5'},
        'table_tennis': {'14': 'S1', '15': 'S2', '16': 'S3', '17': 'S4', '18': 'S5'},
    }
    return period_map.get(sport_l, {}).get(period_code, 'LIVE')


# ---------------------------------------------------------------------------
# Pure parsing functions (easily unit-tested without network)
# ---------------------------------------------------------------------------

def parse_day_feed(text: str, sport: str) -> List[Dict[str, Any]]:
    """Parse f_{sid}_{day}_2_pl_1 feed text into a list of match dicts."""
    if not text:
        return []
    sport_l = sport.lower()
    cur_country = ''
    cur_league = ''
    cur_raw_za = ''
    cur_slug = ''
    cur_stage_id = ''
    cur_zee = ''
    out: List[Dict[str, Any]] = []

    for tok in text.split('~'):
        if not tok:
            continue
        if tok.startswith('ZA÷') or '¬ZA÷' in tok:
            d = _kv_dict(tok)
            cur_raw_za = d.get('ZA', '')
            cur_country, cur_league = _parse_league_name(cur_raw_za, d.get('ZY', ''))
            cur_slug = d.get('ZL', '')
            cur_stage_id = d.get('ZE', '')
            cur_zee = d.get('ZEE', '')
            continue
        if not tok.startswith('AA÷'):
            continue

        d = _kv_dict(tok)
        event_id = (d.get('AA') or '').strip()
        home_team = (d.get('AE') or '').strip()
        away_team = (d.get('AF') or '').strip()
        if not event_id or not home_team or not away_team:
            continue

        ts = _safe_int(d.get('AD'))
        kickoff_utc = None
        match_date = None
        match_time = None
        if ts is not None:
            dt = datetime.fromtimestamp(ts, timezone.utc)
            kickoff_utc = dt.strftime('%Y-%m-%dT%H:%M:%SZ')
            match_date = dt.strftime('%Y-%m-%d')
            match_time = dt.strftime('%H:%M')

        status_code = str(d.get('AB') or '').strip()
        started = status_code != '1'
        finished = status_code == '3'
        period_code = str(d.get('AC') or '').strip()
        home_score = _safe_int(d.get('AG'))
        away_score = _safe_int(d.get('AH'))
        if status_code == '3':
            live_status = 'finished'
        elif status_code == '2' and period_code in ('38', '46', '10', '11'):
            live_status = 'halftime'
        elif status_code == '2':
            live_status = 'live'
        else:
            live_status = 'scheduled'
        minute = _compute_live_minute(status_code, period_code, _safe_int(d.get('AO')), sport_l)
        period_scores: List[List[int]] = []
        for hk, ak in (('BA', 'BB'), ('BC', 'BD'), ('BE', 'BF'), ('BG', 'BH'), ('BI', 'BJ')):
            hp, ap = _safe_int(d.get(hk)), _safe_int(d.get(ak))
            if hp is not None and ap is not None:
                period_scores.append([hp, ap])

        surface = _parse_surface(cur_raw_za) if sport_l == 'tennis' else None
        comp_type = classify_competition(
            cur_raw_za or cur_league,
            country=cur_country,
            league_slug=cur_slug,
            sport=sport_l,
        )

        home_img = (d.get('OA') or '').strip()
        away_img = (d.get('OB') or '').strip()
        home_logo = f'https://static.flashscore.com/res/image/data/{home_img}' if home_img and '.' in home_img else None
        away_logo = f'https://static.flashscore.com/res/image/data/{away_img}' if away_img and '.' in away_img else None

        out.append({
            'event_id': event_id,
            'sport': sport_l,
            'home_team': home_team,
            'away_team': away_team,
            'home_id': (d.get('PX') or '').strip() or None,
            'away_id': (d.get('PY') or '').strip() or None,
            'home_slug': (d.get('WU') or '').strip() or None,
            'away_slug': (d.get('WV') or '').strip() or None,
            'home_logo': home_logo,
            'away_logo': away_logo,
            'kickoff_ts': ts,
            'kickoff_utc': kickoff_utc,
            'match_date': match_date,
            'match_time': match_time,
            'status_code': status_code,
            'period_code': period_code,
            'started': started,
            'finished': finished,
            'live_status': live_status,
            'home_score': home_score,
            'away_score': away_score,
            'minute': minute,
            'period_scores': period_scores,
            'league': cur_league or cur_raw_za,
            'raw_league': cur_raw_za,
            'country': cur_country,
            'league_slug': cur_slug,
            'stage_id': cur_stage_id or None,
            'tournament_id': cur_zee or None,
            'match_url': f'https://www.livesport.com/pl/mecz/{event_id}/',
            'surface': surface,
            'competition_type': comp_type,
        })
    return out


def parse_bulk_odds_feed(text: str) -> Dict[str, Dict[str, Any]]:
    """Parse fo_{sid}_{day}_2_pl_1_0 into {event_id: odds_dict}."""
    if not text:
        return {}
    out: Dict[str, Dict[str, Any]] = {}
    for tok in text.split('~'):
        if not tok.startswith('AA÷'):
            continue
        d = _kv_dict(tok)
        event_id = (d.get('AA') or '').strip()
        if not event_id or event_id in out:
            continue
        home_odds = _safe_odd(d.get('XA'))
        draw_odds = _safe_odd(d.get('XB'))
        away_odds = _safe_odd(d.get('XC'))
        if not (home_odds and away_odds):
            continue
        out[event_id] = {
            'home_odds': home_odds,
            'draw_odds': draw_odds,
            'away_odds': away_odds,
            'opening_home': _safe_odd(d.get('YA')),
            'opening_draw': _safe_odd(d.get('YB')),
            'opening_away': _safe_odd(d.get('YC')),
            'bookmaker_id': (d.get('ODA') or '').strip() or None,
        }
    return out


def _empty_h2h_bundle() -> Dict[str, Any]:
    return {
        'home_overall': [],
        'away_overall': [],
        'home_venue': [],
        'away_venue': [],
        'h2h_overall': [],
        'h2h_venue': [],
        'home_surface': [],
        'away_surface': [],
        'h2h_surface': [],
        'surface_found': None,
    }


def _parse_combat_finish(kl: str, kr: str = '') -> Tuple[Optional[str], Optional[int]]:
    """Parse MMA/Boxing finish method and round from Livesport KL/KR tags."""
    raw = f'{kl or ""} | {kr or ""}'.strip()
    low = raw.lower()
    if not low or low == '|':
        return None, None
    round_num: Optional[int] = None
    m_rd = re.search(r'round\s*(\d+)', low)
    if m_rd:
        try:
            round_num = int(m_rd.group(1))
        except ValueError:
            round_num = None
    method: Optional[str] = None
    if any(k in low for k in ('no contest', 'disqual', ' dq', 'dq ')):
        method = 'dq_nc'
    elif any(k in low for k in ('technical ko', 'tko', ' ko', 'ko ', 'knockout', 'ko/tko', 'corner stoppage', 'doctor stoppage')):
        method = 'ko_tko'
    elif any(k in low for k in ('submission', 'sub -', 'sub ')):
        method = 'submission'
    elif any(k in low for k in ('points', 'decision', 'unanimous', 'split', 'majority', 'draw')):
        method = 'decision'
    return method, round_num


def _parse_cricket_aq(aq_raw: Optional[str]) -> Tuple[Optional[str], Optional[int]]:
    """Parse cricket win-margin text from AQ÷ (e.g. 'won by 7 wickets.' / 'won by 42 runs.')."""
    s = str(aq_raw or '').strip().lower()
    if not s:
        return None, None
    m_w = re.search(r'(?:by|o)\s+(\d+)\s+wicket', s)
    if m_w:
        try:
            return 'wickets', int(m_w.group(1))
        except ValueError:
            return None, None
    m_r = re.search(r'(?:by|o)\s+(\d+)\s+run', s)
    if m_r:
        try:
            return 'runs', int(m_r.group(1))
        except ValueError:
            return None, None
    return None, None


def parse_period_summary_feed(text: str) -> Dict[str, Any]:
    """Parse df_su_1_{event_id} set/period game scores and match duration."""
    empty: Dict[str, Any] = {'sets': [], 'duration_min': None}
    if not text:
        return empty
    sets: List[Tuple[int, int]] = []
    duration_min: Optional[int] = None
    # Collect key/values across all ~ blocks
    merged: Dict[str, str] = {}
    for tok in text.split('~'):
        if not tok:
            continue
        for k, v in _kv_dict(tok).items():
            merged.setdefault(k, v)
    for hk, ak in (('BA', 'BB'), ('BC', 'BD'), ('BE', 'BF'), ('BG', 'BH'), ('BI', 'BJ')):
        hp, ap = _safe_int(merged.get(hk)), _safe_int(merged.get(ak))
        if hp is not None and ap is not None:
            sets.append((hp, ap))
    rb = str(merged.get('RB') or '').strip()
    if rb:
        m_hm = re.match(r'^(\d+):(\d+)$', rb)
        if m_hm:
            duration_min = int(m_hm.group(1)) * 60 + int(m_hm.group(2))
        else:
            duration_min = _safe_int(rb)
    return {'sets': sets, 'duration_min': duration_min}


def _parse_team_row(
    d: Dict[str, str],
    tracked_team: str,
    sport_l: str,
    default_at_home: Optional[bool] = None,
) -> Optional[Dict[str, Any]]:
    ts = _safe_int(d.get('KC'))
    date_ddmmyyyy = ''
    date_iso = ''
    if ts is not None:
        dt = datetime.fromtimestamp(ts, timezone.utc)
        date_ddmmyyyy = dt.strftime('%d.%m.%Y')
        date_iso = dt.strftime('%Y-%m-%d')

    home_raw = str(d.get('KJ') or '')
    away_raw = str(d.get('KK') or '')
    home_won_star = home_raw.startswith('*')
    away_won_star = away_raw.startswith('*')
    row_home = home_raw.lstrip('*').strip()
    row_away = away_raw.lstrip('*').strip()
    if not row_home or not row_away:
        return None

    ku, kt = _parse_score_pair(d)

    # CRITICAL: '*' marks the match WINNER, NOT the tracked team.
    # Determine orientation strictly from KS ('home'/'away'), with name fallback.
    ks = str(d.get('KS') or '').strip().lower()
    if ks == 'home':
        at_home = True
    elif ks == 'away':
        at_home = False
    elif tracked_team:
        oh = _token_overlap(row_home, tracked_team)
        oa = _token_overlap(row_away, tracked_team)
        if max(oh, oa) > 0:
            at_home = oh >= oa
        elif default_at_home is not None:
            at_home = default_at_home
        else:
            at_home = True
    else:
        at_home = True if default_at_home is None else default_at_home

    if ku is not None and kt is not None:
        gf, ga = (ku, kt) if at_home else (kt, ku)
        score_str = f'{ku}-{kt}'
    else:
        gf, ga = None, None
        score_str = ''

    won_star = (home_won_star if at_home else away_won_star) if (home_won_star or away_won_star) else None
    result, is_ot = _map_wis(str(d.get('WIS') or ''), gf, ga, won_star)
    if result is None:
        return None

    # Tennis retirement / walkover detection (e.g. 0:0 or unfinished set score with '*' winner)
    retirement = False
    if sport_l == 'tennis' and ku is not None and kt is not None:
        if (ku == 0 and kt == 0) or (max(ku, kt) < 2 and (home_won_star or away_won_star)):
            retirement = True

    comp_name = str(d.get('KF') or '').strip()
    country = str(d.get('KH') or '').strip()
    comp_code = str(d.get('KI') or '').strip()
    comp_type = classify_competition(comp_name, country=country, comp_code=comp_code, sport=sport_l)
    opponent = row_away if at_home else row_home

    # Per-match surface (already present in KD/KE tags at zero extra HTTP cost)
    match_surface = None
    if sport_l == 'tennis':
        match_surface = _parse_surface(f"{d.get('KD', '')} {d.get('KE', '')}")

    # Regulation 60-min score for hockey (already present in KX/KY tags at zero extra HTTP cost)
    reg_gf: Optional[int] = None
    reg_ga: Optional[int] = None
    kx, ky = _safe_int(d.get('KX')), _safe_int(d.get('KY'))
    if kx is not None and ky is not None:
        reg_gf, reg_ga = (kx, ky) if at_home else (ky, kx)
    elif sport_l == 'hockey' and not is_ot and gf is not None and ga is not None:
        reg_gf, reg_ga = gf, ga

    finish_method: Optional[str] = None
    finish_round: Optional[int] = None
    raw_result_desc = ''
    if sport_l in ('mma', 'boxing'):
        raw_result_desc = str(d.get('KL') or '').strip()
        finish_method, finish_round = _parse_combat_finish(raw_result_desc, str(d.get('KR') or ''))

    row_out: Dict[str, Any] = {
        'event_id': (d.get('KP') or '').strip() or None,
        'date': date_ddmmyyyy,
        'date_iso': date_iso,
        'timestamp': ts,
        'result': result,
        'ot': is_ot,
        'retirement': retirement,
        'at_home': at_home,
        'home': row_home,
        'away': row_away,
        'opponent': opponent,
        'score': score_str,
        'gf': gf,
        'ga': ga,
        'reg_gf': reg_gf,
        'reg_ga': reg_ga,
        'match_surface': match_surface,
        'competition': comp_name,
        'event': comp_name,
        'country': country,
        'comp_code': comp_code,
        'comp_type': comp_type,
    }
    if sport_l in ('mma', 'boxing'):
        row_out['finish_method'] = finish_method
        row_out['finish_round'] = finish_round
        row_out['raw_result_desc'] = raw_result_desc
    if sport_l == 'cricket':
        margin_type, margin_val = _parse_cricket_aq(d.get('AQ'))
        row_out['margin_type'] = margin_type
        row_out['margin_val'] = margin_val
    return row_out


def _parse_h2h_row(d: Dict[str, str], sport_l: str) -> Optional[Dict[str, Any]]:
    ts = _safe_int(d.get('KC'))
    date_ddmmyyyy = ''
    date_iso = ''
    if ts is not None:
        dt = datetime.fromtimestamp(ts, timezone.utc)
        date_ddmmyyyy = dt.strftime('%d.%m.%Y')
        date_iso = dt.strftime('%Y-%m-%d')

    home_raw = str(d.get('KJ') or '')
    away_raw = str(d.get('KK') or '')
    home_won_star = home_raw.startswith('*')
    away_won_star = away_raw.startswith('*')
    row_home = home_raw.lstrip('*').strip()
    row_away = away_raw.lstrip('*').strip()
    if not row_home or not row_away:
        return None

    ku, kt = _parse_score_pair(d)
    if home_won_star and not away_won_star:
        winner = 'home'
    elif away_won_star and not home_won_star:
        winner = 'away'
    elif ku is not None and kt is not None:
        if ku > kt:
            winner = 'home'
        elif kt > ku:
            winner = 'away'
        else:
            winner = 'draw'
    else:
        return None

    comp_name = str(d.get('KF') or '').strip()
    country = str(d.get('KH') or '').strip()
    comp_code = str(d.get('KI') or '').strip()
    comp_type = classify_competition(comp_name, country=country, comp_code=comp_code, sport=sport_l)
    score_str = f'{ku}-{kt}' if (ku is not None and kt is not None) else ''

    return {
        'event_id': (d.get('KP') or '').strip() or None,
        'date': date_ddmmyyyy,
        'date_iso': date_iso,
        'timestamp': ts,
        'home': row_home,
        'away': row_away,
        'score': score_str,
        'ku': ku,
        'kt': kt,
        'winner': winner,
        'competition': comp_name,
        'country': country,
        'comp_type': comp_type,
    }


def parse_h2h_feed(
    text: str,
    home_team: str,
    away_team: str,
    sport: str,
    current_surface: Optional[str] = None,
    limit: int = 50,
) -> Dict[str, Any]:
    """Parse df_hh_1_{event_id} into structured form, venue, surface, and H2H lists."""
    bundle = _empty_h2h_bundle()
    if not text:
        return bundle
    sport_l = (sport or 'football').lower()

    cur_ka = ''
    cur_kb = ''
    cur_slot: Optional[str] = None
    last_matches_idx_by_ka: Dict[str, int] = {}

    def _classify_section(ka: str, kb: str) -> Optional[str]:
        ka_l = ka.lower().strip()
        kb_l = kb.lower().strip()
        is_h2h = 'head-to-head' in kb_l or 'h2h' in kb_l
        is_last = 'last matches' in kb_l or kb_l.startswith('last ')

        if not (is_h2h or is_last):
            return None

        # Overall (or All surfaces for tennis; empty KA for MMA/Boxing)
        if ka_l in ('', 'overall', 'all surfaces', 'all'):
            if is_h2h:
                return 'h2h_overall'
            idx = last_matches_idx_by_ka.get(ka_l, 0)
            last_matches_idx_by_ka[ka_l] = idx + 1
            return 'home_overall' if idx == 0 else ('away_overall' if idx == 1 else None)

        # Venue sections: "<Team A> - Home", "<Team B> - Away"
        if ' - home' in ka_l or ka_l.endswith('home'):
            if is_h2h:
                return 'h2h_venue' if not bundle['h2h_venue'] else None
            return 'home_venue'
        if ' - away' in ka_l or ka_l.endswith('away'):
            if is_h2h:
                return 'h2h_venue' if not bundle['h2h_venue'] else None
            return 'away_venue'

        # Tennis exact surface sections (Clay, Hard, Grass, Indoor)
        if sport_l == 'tennis' and current_surface and _match_surface_section(ka_l, current_surface):
            bundle['surface_found'] = ka.strip()
            if is_h2h:
                return 'h2h_surface'
            idx = last_matches_idx_by_ka.get(ka_l, 0)
            last_matches_idx_by_ka[ka_l] = idx + 1
            return 'home_surface' if idx == 0 else ('away_surface' if idx == 1 else None)

        return None

    for tok in text.split('~'):
        if not tok:
            continue
        if tok.startswith('KA÷') or '¬KA÷' in tok:
            d = _kv_dict(tok)
            if 'KA' in d:
                cur_ka = d['KA']
                cur_kb = ''
                cur_slot = None
                continue
        if tok.startswith('KB÷') or '¬KB÷' in tok:
            d = _kv_dict(tok)
            if 'KB' in d:
                cur_kb = d['KB']
                cur_slot = _classify_section(cur_ka, cur_kb)
                continue
        if not cur_slot:
            continue
        if not (tok.startswith('KC÷') or '¬KC÷' in tok):
            continue
        if len(bundle[cur_slot]) >= limit:
            continue

        d = _kv_dict(tok)
        if cur_slot.startswith('h2h_'):
            parsed = _parse_h2h_row(d, sport_l)
        else:
            tracked = home_team if cur_slot.startswith('home_') else away_team
            default_home = (
                True if cur_slot == 'home_venue'
                else (False if cur_slot == 'away_venue' else None)
            )
            parsed = _parse_team_row(d, tracked, sport_l, default_at_home=default_home)
        if parsed:
            bundle[cur_slot].append(parsed)

    # Sort newest first if timestamps present (feed is normally newest-first already)
    for k in ('home_overall', 'away_overall', 'home_venue', 'away_venue',
              'h2h_overall', 'h2h_venue', 'home_surface', 'away_surface', 'h2h_surface'):
        if any(r.get('timestamp') for r in bundle[k]):
            bundle[k].sort(key=lambda r: -(r.get('timestamp') or 0))

    return bundle


def parse_standings_feed(text: str) -> Dict[str, Dict[str, Any]]:
    """Parse df_to_1_{event_id} standings feed into {team_id_or_lower_name: row_dict}."""
    if not text:
        return {}
    rows: List[Dict[str, Any]] = []
    for tok in text.split('~'):
        if 'TR÷' not in tok or 'TN÷' not in tok:
            continue
        d = _kv_dict(tok)
        rank = _safe_int(d.get('TR'))
        name = (d.get('TN') or '').strip()
        if rank is None or not name:
            continue
        played = _safe_int(d.get('TM')) or 0
        wins = _safe_int(d.get('TW')) or 0
        wins_reg = _safe_int(d.get('TWR'))
        wins_ot = _safe_int(d.get('TWO')) or 0
        draws = _safe_int(d.get('TDR')) or 0
        losses = _safe_int(d.get('TL')) or 0
        losses_reg = _safe_int(d.get('TLR'))
        losses_ot = _safe_int(d.get('TLO')) or 0
        points = _safe_int(d.get('TP'))
        ppg_raw = d.get('TPK')
        try:
            ppg = float(ppg_raw) if ppg_raw not in (None, '') else None
        except (TypeError, ValueError):
            ppg = None
        if ppg is None and points is not None and played > 0:
            ppg = round(points / played, 3)

        gf = ga = None
        tg = str(d.get('TG') or '').strip()
        m = re.match(r'^(\d+)\s*:\s*(\d+)$', tg)
        if m:
            gf, ga = int(m.group(1)), int(m.group(2))

        rows.append({
            'rank': rank,
            'name': name,
            'team_id': (d.get('TI') or '').strip() or None,
            'played': played,
            'wins': wins,
            'wins_reg': wins_reg if wins_reg is not None else wins,
            'wins_ot': wins_ot,
            'draws': draws,
            'losses': losses,
            'losses_reg': losses_reg if losses_reg is not None else losses,
            'losses_ot': losses_ot,
            'gf': gf,
            'ga': ga,
            'gf_pg': round(gf / played, 3) if (gf is not None and played > 0) else None,
            'ga_pg': round(ga / played, 3) if (ga is not None and played > 0) else None,
            'points': points,
            'ppg': ppg,
        })

    if not rows:
        return {}
    total_teams = max(r['rank'] for r in rows) if rows else len(rows)
    total_teams = max(total_teams, len(rows))
    denom = max(1, total_teams - 1)

    table: Dict[str, Dict[str, Any]] = {}
    for r in rows:
        r['total_teams'] = total_teams
        r['rank_pct'] = round(max(0.0, min(1.0, 1.0 - (r['rank'] - 1) / denom)), 4)
        if r['team_id']:
            table[f"id:{r['team_id']}"] = r
        table[f"name:{r['name'].lower()}"] = r
    return table


def lookup_standing(
    table: Dict[str, Dict[str, Any]],
    team_name: str,
    team_id: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Find a team's row inside a parsed standings table."""
    if not table:
        return None
    if team_id and f'id:{team_id}' in table:
        return table[f'id:{team_id}']
    low = (team_name or '').strip().lower()
    if low and f'name:{low}' in table:
        return table[f'name:{low}']
    if not low:
        return None
    best, best_score = None, 0.0
    for k, row in table.items():
        if not k.startswith('name:'):
            continue
        sc = _token_overlap(low, row['name'])
        if sc > best_score:
            best, best_score = row, sc
    return best if best_score >= 0.6 else None


def find_latest_league_match(matches: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Return the most recent domestic/national league match dict with an event_id."""
    for row in matches or []:
        if not isinstance(row, dict):
            continue
        if row.get('comp_type') == 'league' and row.get('event_id'):
            return row
    return None


def parse_live_stats_feed(text: str) -> List[Dict[str, Any]]:
    """Parse df_st_1_{event_id} full-match cumulative stats (ignores 1st/2nd half sub-sections)."""
    if not text:
        return []
    in_match = False
    saw_match = False
    seen: set = set()
    out: List[Dict[str, Any]] = []
    for tok in text.split('~'):
        if not tok:
            continue
        if tok.startswith('SE÷') or '¬SE÷' in tok:
            d = _kv_dict(tok)
            sec = str(d.get('SE') or '').strip().lower()
            if sec == 'match':
                in_match = True
                saw_match = True
            elif saw_match:
                break
            else:
                in_match = False
            continue
        if not in_match or 'SG÷' not in tok:
            continue
        d = _kv_dict(tok)
        name = str(d.get('SG') or '').strip()
        if not name:
            continue
        key = name.lower()
        if key in seen:
            continue
        seen.add(key)
        h_raw = str(d.get('SH') or '').strip()
        a_raw = str(d.get('SI') or '').strip()
        out.append({
            'name': name,
            'home': h_raw,
            'away': a_raw,
            'homeNum': _parse_stat_num(h_raw),
            'awayNum': _parse_stat_num(a_raw),
        })
    return out


def parse_live_events_feed(text: str) -> Dict[str, Any]:
    """Parse df_sui_1_{event_id} for goals and cards (skips routine substitutions)."""
    empty = {
        'events': [],
        'substitutions': [],
        'timeline': [],
        'periodScores': [],
        'redCardsHome': 0,
        'redCardsAway': 0,
        'yellowCardsHome': 0,
        'yellowCardsAway': 0,
        'goalsHome': 0,
        'goalsAway': 0,
    }
    if not text:
        return empty
    events: List[Dict[str, Any]] = []
    substitutions: List[Dict[str, Any]] = []
    timeline: List[Dict[str, Any]] = []
    period_scores: List[Dict[str, Any]] = []
    rc_h = rc_a = yc_h = yc_a = g_h = g_a = 0
    for tok in text.split('~'):
        if 'AC÷' in tok and 'IG÷' in tok and 'IH÷' in tok:
            pd = _kv_dict(tok)
            p_lbl = str(pd.get('AC') or '').strip()
            ig, ih = _safe_int(pd.get('IG')), _safe_int(pd.get('IH'))
            if p_lbl and ig is not None and ih is not None:
                period_scores.append({'period': p_lbl, 'home': ig, 'away': ih})
            continue
        if 'III÷' not in tok or 'IK÷' not in tok:
            continue
        d = _kv_dict(tok)
        kind_raw = str(d.get('IK') or '').strip()
        kind_l = kind_raw.lower()
        side_raw = str(d.get('IA') or '').strip()
        side = 'home' if side_raw == '1' else ('away' if side_raw == '2' else '')
        if not side:
            continue
        if 'substitution' in kind_l:
            m_out = re.search(r'IE÷6¬IF÷([^¬]+)', tok)
            m_in = re.search(r'IE÷7¬IF÷([^¬]+)', tok)
            p_out = m_out.group(1).strip() if m_out else str(d.get('IF') or '').strip()
            p_in = m_in.group(1).strip() if m_in else ''
            sub = {
                'minute': str(d.get('IB') or '').strip(),
                'side': side,
                'type': 'substitution',
                'player': p_out or p_in,
                'playerOut': p_out,
                'playerIn': p_in,
                'score': '',
            }
            substitutions.append(sub)
            timeline.append(sub)
            continue
        ev_type = ''
        if 'own goal' in kind_l:
            ev_type = 'own_goal'
        elif 'penalty' in kind_l and 'miss' not in kind_l:
            ev_type = 'penalty'
        elif 'goal' in kind_l:
            ev_type = 'goal'
        elif 'yellow/red' in kind_l or 'red card' in kind_l or '2nd yellow' in kind_l:
            ev_type = 'red_card'
        elif 'yellow card' in kind_l:
            ev_type = 'yellow_card'
        else:
            continue
        if ev_type in ('goal', 'penalty', 'own_goal'):
            if side == 'home':
                g_h += 1
            else:
                g_a += 1
        elif ev_type == 'red_card':
            if side == 'home':
                rc_h += 1
            else:
                rc_a += 1
        elif ev_type == 'yellow_card':
            if side == 'home':
                yc_h += 1
            else:
                yc_a += 1
        inx = str(d.get('INX') or '').strip()
        iox = str(d.get('IOX') or '').strip()
        score_str = f'{inx}-{iox}' if (inx != '' and iox != '') else ''
        item = {
            'minute': str(d.get('IB') or '').strip(),
            'side': side,
            'type': ev_type,
            'player': str(d.get('IF') or '').strip(),
            'score': score_str,
        }
        events.append(item)
        timeline.append(item)
    return {
        'events': events,
        'substitutions': substitutions,
        'timeline': timeline,
        'periodScores': period_scores,
        'redCardsHome': rc_h,
        'redCardsAway': rc_a,
        'yellowCardsHome': yc_h,
        'yellowCardsAway': yc_a,
        'goalsHome': g_h,
        'goalsAway': g_a,
    }


def parse_play_by_play_feed(text: str) -> List[Dict[str, Any]]:
    """Parse df_mh_1_{event_id} scoring sequence (basketball, volleyball, tennis, handball)."""
    if not text:
        return []
    cur_period = ''
    out: List[Dict[str, Any]] = []
    for tok in text.split('~'):
        if not tok:
            continue
        if 'HA÷' in tok:
            d = _kv_dict(tok)
            if d.get('HA'):
                cur_period = str(d['HA']).strip()
            continue
        if 'HC÷' not in tok or 'HE÷' not in tok:
            continue
        d = _kv_dict(tok)
        hs, aws = _safe_int(d.get('HC')), _safe_int(d.get('HE'))
        if hs is None or aws is None:
            continue
        hk = str(d.get('HK') or '').strip()
        scored_by = 'home' if hk == '1' else ('away' if hk == '2' else '')
        if not scored_by:
            if out:
                scored_by = 'home' if hs > out[-1]['homeScore'] else 'away'
            else:
                scored_by = 'home' if hs >= aws else 'away'
        out.append({
            'period': cur_period or 'LIVE',
            'homeScore': hs,
            'awayScore': aws,
            'scoredBy': scored_by,
        })
    return out


def parse_live_lineups_feed(text: str) -> Dict[str, Any]:
    """Gracefully parse df_li_1_{event_id} formations, starters, and bench."""
    res: Dict[str, Any] = {
        'homeFormation': '',
        'awayFormation': '',
        'homeStarters': [],
        'awayStarters': [],
        'homeBench': [],
        'awayBench': [],
    }
    if not text or len(text.strip()) < 10:
        return res
    section = 'starters'
    for tok in text.split('~'):
        if not tok:
            continue
        d = _kv_dict(tok)
        if d.get('LC'):
            sec = str(d['LC']).strip().lower()
            if 'sub' in sec or 'bench' in sec:
                section = 'bench'
            elif 'start' in sec or 'lineup' in sec:
                section = 'starters'
        if d.get('LT'):
            side_hint = str(d.get('LF') or '').strip()
            if side_hint == '1' and not res['homeFormation']:
                res['homeFormation'] = str(d['LT']).strip()
            elif side_hint == '2' and not res['awayFormation']:
                res['awayFormation'] = str(d['LT']).strip()
        name = str(d.get('LI') or '').strip()
        side = str(d.get('LF') or '').strip()
        if not name or side not in ('1', '2'):
            continue
        player = {'name': name, 'number': str(d.get('LJ') or '').strip()}
        if side == '1':
            res['homeStarters' if section == 'starters' else 'homeBench'].append(player)
        else:
            res['awayStarters' if section == 'starters' else 'awayBench'].append(player)
    return res


def parse_live_commentary_feed(text: str) -> List[Dict[str, Any]]:
    """Gracefully parse df_lc_1_{event_id} live text commentary rows."""
    if not text or len(text.strip()) < 10:
        return []
    out: List[Dict[str, Any]] = []
    for tok in text.split('~'):
        if 'MD÷' not in tok and 'MB÷' not in tok:
            continue
        d = _kv_dict(tok)
        md = str(d.get('MD') or '').strip()
        mb = str(d.get('MB') or '').strip()
        if md:
            msg = md
            minute = mb or str(d.get('MA') or d.get('IB') or '').strip()
        else:
            # Backwards compatibility: synthetic payloads using MA=minute, MB=text
            if not mb or re.match(r"^\d{1,3}(?:\+\d{1,2})?'?$", mb):
                continue
            msg = mb
            minute = str(d.get('MA') or d.get('IB') or '').strip()
        item: Dict[str, Any] = {'minute': minute, 'text': msg}
        icon = str(d.get('MC') or '').strip()
        if icon:
            item['icon'] = icon
        out.append(item)
    return out


_ESPN_SB_CACHE: Dict[str, Tuple[float, List[Dict[str, Any]]]] = {}
_ESPN_LINEUP_CACHE: Dict[str, Tuple[float, Dict[str, Any]]] = {}
_ESPN_CACHE_LOCK = threading.Lock()
_ESPN_SB_TTL = 120.0
_ESPN_LINEUP_TTL = 180.0

_ESPN_LEAGUES_BY_SPORT: Dict[str, List[str]] = {
    'football': [
        'soccer/eng.1', 'soccer/eng.2', 'soccer/esp.1', 'soccer/ita.1',
        'soccer/ger.1', 'soccer/fra.1', 'soccer/uefa.champions',
        'soccer/uefa.europa', 'soccer/uefa.europa.conf', 'soccer/ned.1',
        'soccer/por.1', 'soccer/tur.1', 'soccer/usa.1', 'soccer/caf.nations',
        'soccer/mex.1', 'soccer/bra.1',
    ],
    'basketball': [
        'basketball/nba', 'basketball/mens-college-basketball', 'basketball/wnba',
    ],
    'hockey': ['hockey/nhl'],
    'baseball': ['baseball/mlb'],
}


def _empty_lineups() -> Dict[str, Any]:
    return {
        'homeFormation': '',
        'awayFormation': '',
        'homeStarters': [],
        'awayStarters': [],
        'homeBench': [],
        'awayBench': [],
    }


def _team_matches_espn(target: str, candidate: str) -> bool:
    if not target or not candidate:
        return False
    tl = target.strip().lower()
    cl = candidate.strip().lower()
    if tl == cl or tl in cl or cl in tl:
        return True
    return _token_overlap(tl, cl) >= 0.5


def parse_espn_summary_lineups(
    summary_json: Dict[str, Any],
    home_team: str,
    away_team: str,
) -> Dict[str, Any]:
    """Extract formations, starters, and bench from ESPN public summary JSON."""
    res: Dict[str, Any] = {
        **_empty_lineups(),
        'source': 'espn',
        'confirmed': True,
    }
    if not isinstance(summary_json, dict):
        return res

    rosters = summary_json.get('rosters') or []
    if isinstance(rosters, list) and rosters:
        for ros in rosters:
            if not isinstance(ros, dict):
                continue
            ha = str(ros.get('homeAway') or '').strip().lower()
            tname = str((ros.get('team') or {}).get('displayName') or '').strip()
            if ha not in ('home', 'away'):
                if _team_matches_espn(home_team, tname):
                    ha = 'home'
                elif _team_matches_espn(away_team, tname):
                    ha = 'away'
                else:
                    continue
            formation = str(ros.get('formation') or '').strip()
            if formation:
                res[f'{ha}Formation'] = formation
            for pl in (ros.get('roster') or []):
                if not isinstance(pl, dict):
                    continue
                ath = pl.get('athlete') if isinstance(pl.get('athlete'), dict) else {}
                name = str(ath.get('displayName') or ath.get('shortName') or '').strip()
                if not name:
                    continue
                pos = ''
                if isinstance(pl.get('position'), dict):
                    pos = str(pl['position'].get('abbreviation') or '').strip()
                elif isinstance(ath.get('position'), dict):
                    pos = str(ath['position'].get('abbreviation') or '').strip()
                entry = {
                    'name': name,
                    'number': str(pl.get('jersey') or ath.get('jersey') or '').strip(),
                    'position': pos,
                }
                bucket = f'{ha}Starters' if pl.get('starter') else f'{ha}Bench'
                res[bucket].append(entry)
        return res

    box_players = ((summary_json.get('boxscore') or {}).get('players') or [])
    if isinstance(box_players, list) and box_players:
        # Optional home/away hints from header.competitions[0].competitors
        ha_by_team: Dict[str, str] = {}
        try:
            comps = ((summary_json.get('header') or {}).get('competitions') or [{}])[0].get('competitors') or []
            for c in comps:
                tname = str((c.get('team') or {}).get('displayName') or '').strip().lower()
                ha_val = str(c.get('homeAway') or '').strip().lower()
                if tname and ha_val in ('home', 'away'):
                    ha_by_team[tname] = ha_val
        except Exception:
            pass

        for bp in box_players:
            if not isinstance(bp, dict):
                continue
            tname = str((bp.get('team') or {}).get('displayName') or '').strip()
            ha = ha_by_team.get(tname.lower(), '')
            if ha not in ('home', 'away'):
                if _team_matches_espn(home_team, tname):
                    ha = 'home'
                elif _team_matches_espn(away_team, tname):
                    ha = 'away'
                else:
                    continue
            stats = bp.get('statistics') or []
            athletes = (stats[0].get('athletes') if (stats and isinstance(stats[0], dict)) else []) or []
            for row in athletes:
                if not isinstance(row, dict):
                    continue
                ath = row.get('athlete') if isinstance(row.get('athlete'), dict) else {}
                name = str(ath.get('displayName') or ath.get('shortName') or '').strip()
                if not name:
                    continue
                pos = str((ath.get('position') or {}).get('abbreviation') or '').strip() if isinstance(ath.get('position'), dict) else ''
                entry = {
                    'name': name,
                    'number': str(ath.get('jersey') or '').strip(),
                    'position': pos,
                }
                bucket = f'{ha}Starters' if row.get('starter') else f'{ha}Bench'
                res[bucket].append(entry)
    return res


def _fetch_espn_scoreboard_events(sport_path: str, date_compact: str, timeout: int = 4) -> List[Dict[str, Any]]:
    cache_key = f'{sport_path}|{date_compact}'
    now = time.monotonic()
    with _ESPN_CACHE_LOCK:
        hit = _ESPN_SB_CACHE.get(cache_key)
        if hit and now - hit[0] < _ESPN_SB_TTL:
            return hit[1]
    url = f'https://site.api.espn.com/apis/site/v2/sports/{sport_path}/scoreboard'
    if date_compact:
        url = f'{url}?dates={date_compact}'
    events: List[Dict[str, Any]] = []
    try:
        r = requests.get(url, timeout=timeout, headers={'User-Agent': FEED_HEADERS['User-Agent']})
        if r.status_code == 200:
            raw_evs = (r.json() or {}).get('events') or []
            for ev in raw_evs:
                eid = str(ev.get('id') or '').strip()
                comps = ((ev.get('competitions') or [{}])[0].get('competitors') or [])
                h_name = a_name = ''
                for c in comps:
                    nm = str((c.get('team') or {}).get('displayName') or '').strip()
                    if str(c.get('homeAway') or '').lower() == 'home':
                        h_name = nm
                    elif str(c.get('homeAway') or '').lower() == 'away':
                        a_name = nm
                if eid and h_name and a_name:
                    events.append({'id': eid, 'home': h_name, 'away': a_name})
    except Exception:
        events = []
    with _ESPN_CACHE_LOCK:
        _ESPN_SB_CACHE[cache_key] = (now, events)
        if len(_ESPN_SB_CACHE) > 200:
            oldest = next(iter(_ESPN_SB_CACHE))
            _ESPN_SB_CACHE.pop(oldest, None)
    return events


def fetch_espn_live_lineups(
    sport: str,
    home_team: str,
    away_team: str,
    date_str: Optional[str] = None,
    timeout: int = 6,
) -> Dict[str, Any]:
    """Free public ESPN summary fallback for live/recent formations, starters & bench."""
    sp = (sport or '').strip().lower()
    paths = _ESPN_LEAGUES_BY_SPORT.get(sp)
    if not paths or not home_team or not away_team:
        return _empty_lineups()

    date_compact = ''
    if date_str:
        m = re.match(r'^(\d{4})-(\d{2})-(\d{2})', str(date_str).strip())
        if m:
            date_compact = f'{m.group(1)}{m.group(2)}{m.group(3)}'

    cache_key = f'{sp}|{date_compact}|{home_team.strip().lower()}|{away_team.strip().lower()}'
    now = time.monotonic()
    with _ESPN_CACHE_LOCK:
        hit = _ESPN_LINEUP_CACHE.get(cache_key)
        if hit and now - hit[0] < _ESPN_LINEUP_TTL:
            return dict(hit[1])

    matched_path = ''
    matched_eid = ''
    try:
        sb_timeout = min(4, max(2, timeout))
        with ThreadPoolExecutor(max_workers=4) as pool:
            futs = {
                pool.submit(_fetch_espn_scoreboard_events, p, date_compact, sb_timeout): p
                for p in paths
            }
            for fut in as_completed(futs):
                p = futs[fut]
                try:
                    evs = fut.result()
                except Exception:
                    continue
                for ev in evs:
                    if (
                        (_team_matches_espn(home_team, ev['home']) and _team_matches_espn(away_team, ev['away']))
                        or (_team_matches_espn(home_team, ev['away']) and _team_matches_espn(away_team, ev['home']))
                    ):
                        matched_path = p
                        matched_eid = ev['id']
                        break
                if matched_eid:
                    break
    except Exception:
        return _empty_lineups()

    result = _empty_lineups()
    if matched_path and matched_eid:
        try:
            url = f'https://site.api.espn.com/apis/site/v2/sports/{matched_path}/summary?event={matched_eid}'
            r = requests.get(url, timeout=timeout, headers={'User-Agent': FEED_HEADERS['User-Agent']})
            if r.status_code == 200:
                parsed = parse_espn_summary_lineups(r.json(), home_team, away_team)
                if parsed.get('homeStarters') or parsed.get('awayStarters'):
                    result = parsed
        except Exception:
            pass

    with _ESPN_CACHE_LOCK:
        _ESPN_LINEUP_CACHE[cache_key] = (now, result)
        if len(_ESPN_LINEUP_CACHE) > 250:
            oldest = next(iter(_ESPN_LINEUP_CACHE))
            _ESPN_LINEUP_CACHE.pop(oldest, None)
    return dict(result)


def standings_rows_sorted(table: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Return deduplicated, rank-sorted rows from a parsed standings table."""
    if not table:
        return []
    seen: set = set()
    rows: List[Dict[str, Any]] = []
    for row in table.values():
        if not isinstance(row, dict):
            continue
        key = (str(row.get('team_id') or ''), str(row.get('name') or '').strip().lower(), row.get('rank'))
        if key in seen:
            continue
        seen.add(key)
        gf = row.get('gf')
        ga = row.get('ga')
        gd = (gf - ga) if (gf is not None and ga is not None) else None
        rows.append({
            'position': row.get('rank'),
            'team': row.get('name') or '',
            'teamId': row.get('team_id'),
            'played': row.get('played') or 0,
            'won': row.get('wins') or 0,
            'wonReg': row.get('wins_reg'),
            'wonOt': row.get('wins_ot') or 0,
            'draw': row.get('draws') or 0,
            'lost': row.get('losses') or 0,
            'lostReg': row.get('losses_reg'),
            'lostOt': row.get('losses_ot') or 0,
            'goalsFor': gf,
            'goalsAgainst': ga,
            'goalDifference': gd,
            'points': row.get('points'),
            'ppg': row.get('ppg'),
        })
    rows.sort(key=lambda r: (r.get('position') if r.get('position') is not None else 9999, r.get('team', '').lower()))
    return rows


# ---------------------------------------------------------------------------
# HTTP Client
# ---------------------------------------------------------------------------

class LivesportFeedClient:
    """Thread-safe HTTP client for Livesport/Flashscore structured feeds."""

    def __init__(
        self,
        base_url: str = FEED_BASE,
        request_delay: float = 0.08,
        timeout: int = 20,
        max_retries: int = 3,
        use_curl_fallback: bool = True,
    ) -> None:
        self.base_url = base_url.rstrip('/') + '/'
        self.request_delay = max(0.0, float(request_delay))
        self.timeout = int(timeout)
        self.max_retries = max(1, int(max_retries))
        self.use_curl_fallback = bool(use_curl_fallback)
        self.last_error: Optional[str] = None
        self._local = threading.local()
        self._lock = threading.Lock()
        self._last_req_ts = 0.0
        self._standings_cache: Dict[str, Dict[str, Dict[str, Any]]] = {}
        self._period_cache: Dict[str, Dict[str, Any]] = {}
        self.stats: Dict[str, int] = {'requests': 0, 'errors': 0, 'retries': 0, 'standings_hits': 0, 'period_hits': 0}

    def _session(self) -> requests.Session:
        sess = getattr(self._local, 'session', None)
        if sess is None:
            sess = requests.Session()
            sess.headers.update(FEED_HEADERS)
            adapter = requests.adapters.HTTPAdapter(pool_connections=16, pool_maxsize=16)
            sess.mount('https://', adapter)
            sess.mount('http://', adapter)
            self._local.session = sess
        return sess

    def _pace(self) -> None:
        if self.request_delay <= 0:
            return
        with self._lock:
            now = time.monotonic()
            wait = self.request_delay - (now - self._last_req_ts)
            if wait > 0:
                time.sleep(wait)
                now = time.monotonic()
            self._last_req_ts = now

    def _fetch_text(self, feed_path: str) -> str:
        url = self.base_url + feed_path.lstrip('/')
        for attempt in range(self.max_retries):
            self._pace()
            with self._lock:
                self.stats['requests'] += 1
            try:
                resp = self._session().get(url, timeout=self.timeout)
                if resp.status_code == 200:
                    return resp.text
                if resp.status_code == 404:
                    return ''
                if resp.status_code in (429, 500, 502, 503, 504):
                    self.last_error = f'HTTP {resp.status_code}'
                    with self._lock:
                        self.stats['retries'] += 1
                    if attempt + 1 < self.max_retries:
                        time.sleep(min(8.0, (0.6 * (2 ** attempt)) + random.uniform(0.0, 0.4)))
                    continue
                # Fallback to curl_cffi for unexpected TLS/403 responses
                self.last_error = f'HTTP {resp.status_code}'
                if self.use_curl_fallback:
                    curl_txt = self._fetch_curl_cffi(url)
                    if curl_txt:
                        self.last_error = None
                        return curl_txt
            except Exception as exc:
                self.last_error = str(exc)[:200]
                with self._lock:
                    self.stats['retries'] += 1
                if self.use_curl_fallback:
                    curl_txt = self._fetch_curl_cffi(url)
                    if curl_txt:
                        self.last_error = None
                        return curl_txt
                if attempt + 1 < self.max_retries:
                    time.sleep(min(8.0, (0.5 * (2 ** attempt)) + random.uniform(0.0, 0.3)))
        with self._lock:
            self.stats['errors'] += 1
        return ''

    def _fetch_curl_cffi(self, url: str) -> str:
        try:
            from curl_cffi import requests as curl_requests
            r = curl_requests.get(url, headers=FEED_HEADERS, impersonate='chrome', timeout=self.timeout)
            if r.status_code == 200:
                return r.text
        except Exception:
            pass
        return ''

    def fetch_day_matches(
        self,
        sport: str,
        date_str: str,
        include_started: bool = False,
    ) -> List[Dict[str, Any]]:
        sport_l = sport.lower()
        cfg = LIVESPORT_SPORTS.get(sport_l)
        if not cfg:
            raise ValueError(f'Unknown Livesport sport: {sport}')
        sid = cfg['sid']
        try:
            offset = _date_offset(date_str)
        except ValueError:
            offset = 0
        days = sorted({d for d in (offset - 1, offset, offset + 1) if -1 <= d <= 7})
        if not days:
            days = [0]

        seen: set = set()
        matches: List[Dict[str, Any]] = []
        for day in days:
            raw = self._fetch_text(f'f_{sid}_{day}_2_pl_1')
            for m in parse_day_feed(raw, sport_l):
                if m['event_id'] in seen:
                    continue
                if m.get('match_date') != date_str:
                    continue
                if not include_started and m.get('started'):
                    continue
                seen.add(m['event_id'])
                matches.append(m)
        matches.sort(key=lambda m: (m.get('kickoff_ts') or 0, m.get('home_team') or ''))
        return matches

    def fetch_day_bulk_odds(self, sport: str, date_str: str) -> Dict[str, Dict[str, Any]]:
        sport_l = sport.lower()
        cfg = LIVESPORT_SPORTS.get(sport_l)
        if not cfg:
            return {}
        sid = cfg['sid']
        try:
            offset = _date_offset(date_str)
        except ValueError:
            offset = 0
        days = sorted({d for d in (offset - 1, offset, offset + 1) if -1 <= d <= 7})
        if not days:
            days = [0]

        merged: Dict[str, Dict[str, Any]] = {}
        for day in days:
            raw = self._fetch_text(f'fo_{sid}_{day}_2_pl_1_0')
            parsed = parse_bulk_odds_feed(raw)
            for eid, val in parsed.items():
                merged.setdefault(eid, val)
        return merged

    def fetch_h2h(
        self,
        event_id: str,
        home_team: str,
        away_team: str,
        sport: str,
        current_surface: Optional[str] = None,
        limit: int = 50,
    ) -> Dict[str, Any]:
        raw = self._fetch_text(f'df_hh_1_{event_id}')
        return parse_h2h_feed(raw, home_team, away_team, sport,
                              current_surface=current_surface, limit=limit)

    def fetch_period_summary(self, event_id: str) -> Dict[str, Any]:
        """Fetch and cache df_su_1_{event_id} set/period game scores & duration."""
        eid = (event_id or '').strip()
        if not eid:
            return {'sets': [], 'duration_min': None}
        with self._lock:
            cached = self._period_cache.get(eid)
            if cached is not None:
                self.stats['period_hits'] += 1
                return cached
        raw = self._fetch_text(f'df_su_1_{eid}')
        parsed = parse_period_summary_feed(raw)
        with self._lock:
            self._period_cache[eid] = parsed
            if len(self._period_cache) > 6000:
                oldest = next(iter(self._period_cache))
                self._period_cache.pop(oldest, None)
        return parsed

    def enrich_bundle_period_scores(
        self,
        bundle: Dict[str, Any],
        sport: str,
        max_per_side: int = 8,
    ) -> Dict[str, Any]:
        """Attach oriented per-set games/rally-points and duration to recent Tennis/Volleyball rows."""
        sport_l = (sport or '').lower()
        if sport_l not in ('tennis', 'volleyball') or not isinstance(bundle, dict):
            return bundle

        target_ids: List[str] = []
        seen_ids: set = set()
        lists_to_scan = ('home_overall', 'away_overall', 'home_surface', 'away_surface')
        for slot in lists_to_scan:
            cap = max_per_side if slot.endswith('_overall') else min(5, max_per_side)
            for row in (bundle.get(slot) or [])[:cap]:
                eid = str(row.get('event_id') or '').strip() if isinstance(row, dict) else ''
                if eid and eid not in seen_ids:
                    seen_ids.add(eid)
                    target_ids.append(eid)

        if not target_ids:
            return bundle

        summaries: Dict[str, Dict[str, Any]] = {}
        for eid in target_ids:
            summaries[eid] = self.fetch_period_summary(eid)

        for slot in ('home_overall', 'away_overall', 'home_surface', 'away_surface', 'home_venue', 'away_venue'):
            for row in (bundle.get(slot) or []):
                if not isinstance(row, dict):
                    continue
                eid = str(row.get('event_id') or '').strip()
                summ = summaries.get(eid)
                if not summ or not summ.get('sets'):
                    continue
                at_home = bool(row.get('at_home', True))
                oriented = [(h, a) if at_home else (a, h) for h, a in summ['sets']]
                row['sets_detail'] = oriented
                row['games_for'] = sum(x[0] for x in oriented)
                row['games_against'] = sum(x[1] for x in oriented)
                row['duration_min'] = summ.get('duration_min')
                if sport_l == 'tennis':
                    row['tiebreaks_won'] = sum(1 for own, opp in oriented if own == 7 and opp == 6)
                    row['tiebreaks_lost'] = sum(1 for own, opp in oriented if own == 6 and opp == 7)
                    row['dominant_sets'] = sum(1 for own, opp in oriented if own >= 6 and opp <= 2)
                    row['blown_sets'] = sum(1 for own, opp in oriented if opp >= 6 and own <= 2)
                elif sport_l == 'volleyball':
                    row['five_setter'] = len(oriented) >= 5
                    row['dominant_sets'] = sum(1 for own, opp in oriented if own >= 25 and (own - opp) >= 7)
        return bundle

    def fetch_standings(
        self,
        event_id: str,
        stage_id: Optional[str] = None,
    ) -> Dict[str, Dict[str, Any]]:
        cache_key = stage_id or ''
        if cache_key:
            with self._lock:
                if cache_key in self._standings_cache:
                    self.stats['standings_hits'] += 1
                    return self._standings_cache[cache_key]
        raw = self._fetch_text(f'df_to_1_{event_id}')
        table = parse_standings_feed(raw)
        if cache_key:
            with self._lock:
                self._standings_cache[cache_key] = table
        return table

    def fetch_live_scores(self, sport: str) -> List[Dict[str, Any]]:
        """Fetch live and finished match scores for today from Livesport day feed."""
        sport_l = (sport or 'football').lower()
        cfg = LIVESPORT_SPORTS.get(sport_l)
        if not cfg:
            return []
        raw = self._fetch_text(f"f_{cfg['sid']}_0_2_pl_1")
        out: List[Dict[str, Any]] = []
        for m in parse_day_feed(raw, sport_l):
            ls = m.get('live_status')
            if ls not in ('live', 'halftime', 'finished'):
                continue
            hs, aws = m.get('home_score'), m.get('away_score')
            if hs is None or aws is None:
                continue
            out.append({
                'id': m['event_id'],
                'eventId': m['event_id'],
                'homeTeam': m['home_team'],
                'awayTeam': m['away_team'],
                'homeScore': hs,
                'awayScore': aws,
                'status': ls,
                'time': m.get('minute') or '',
                'minute': m.get('minute') or '',
                'league': m.get('league') or '',
                'country': m.get('country') or '',
                'sport': sport_l,
                'periodScores': m.get('period_scores') or [],
                'homeLogo': m.get('home_logo'),
                'awayLogo': m.get('away_logo'),
            })
        return out

    def fetch_live_match_detail(self, event_id: str, sport: str = 'football') -> Dict[str, Any]:
        """Fetch live cumulative stats, timeline, play-by-play, lineups, and commentary."""
        sp = (sport or 'football').strip().lower()
        st_raw = self._fetch_text(f'df_st_1_{event_id}')
        ev_raw = self._fetch_text(f'df_sui_1_{event_id}')
        stats = parse_live_stats_feed(st_raw)
        ev_info = parse_live_events_feed(ev_raw)
        play_by_play: List[Dict[str, Any]] = []
        if sp in ('basketball', 'volleyball', 'tennis', 'table_tennis', 'handball'):
            play_by_play = parse_play_by_play_feed(self._fetch_text(f'df_mh_1_{event_id}'))
        lineups: Dict[str, Any] = {
            'homeFormation': '', 'awayFormation': '',
            'homeStarters': [], 'awayStarters': [],
            'homeBench': [], 'awayBench': [],
        }
        commentary: List[Dict[str, Any]] = []
        if sp == 'football':
            lineups = parse_live_lineups_feed(self._fetch_text(f'df_li_1_{event_id}'))
            commentary = parse_live_commentary_feed(self._fetch_text(f'df_lc_1_{event_id}'))
        return {
            'eventId': event_id,
            'stats': stats,
            'playByPlay': play_by_play,
            'lineups': lineups,
            'commentary': commentary,
            **ev_info,
        }


__all__ = [
    'CORE_FOREBET_COMPAT_SPORTS',
    'EXTENDED_INDIVIDUAL_SPORTS',
    'EXTENDED_TEAM_SPORTS',
    'FEED_BASE',
    'FEED_HEADERS',
    'LIVESPORT_SPORTS',
    'SPORT_ALIASES',
    'LivesportFeedClient',
    'fetch_espn_live_lineups',
    'find_latest_league_match',
    'lookup_standing',
    'parse_bulk_odds_feed',
    'parse_day_feed',
    'parse_espn_summary_lineups',
    'parse_h2h_feed',
    'parse_live_commentary_feed',
    'parse_live_events_feed',
    'parse_live_lineups_feed',
    'parse_live_stats_feed',
    'parse_period_summary_feed',
    'parse_play_by_play_feed',
    'parse_standings_feed',
    'resolve_sport_list',
    'standings_rows_sorted',
]
