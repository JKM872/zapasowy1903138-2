"""Multi-Source Live Sports Data Hub ($0 budget).

Aggregates free public sports feeds with canonical entity matching, automatic
failover, field-level fusion, and adapter health telemetry:
  - Livesport (primary global multi-sport coverage)
  - NHL Official Web API (api-web.nhle.com)
  - MLB Official Stats API (statsapi.mlb.com)
  - ESPN Public Site API (site.api.espn.com)

Zero external dependencies beyond Python stdlib and existing repo helpers.
"""
from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from tools.team_names import fold

logger = logging.getLogger('multi_source_hub')

_USER_AGENT = 'PicklyPro-DataHub/1.0'
_DEFAULT_TIMEOUT = 6.0
_SECONDARY_SCORES_TTL = 25.0
_SECONDARY_DETAIL_TTL = 20.0
_ARCHIVE_SUMMARY_TTL = 60.0

_SOURCE_PRIORITY: Tuple[str, ...] = ('nhl', 'mlb', 'espn')

_NHL_ABBREV_TO_FULL: Dict[str, str] = {
    'ANA': 'Anaheim Ducks',
    'ARI': 'Arizona Coyotes',
    'BOS': 'Boston Bruins',
    'BUF': 'Buffalo Sabres',
    'CGY': 'Calgary Flames',
    'CAR': 'Carolina Hurricanes',
    'CHI': 'Chicago Blackhawks',
    'COL': 'Colorado Avalanche',
    'CBJ': 'Columbus Blue Jackets',
    'DAL': 'Dallas Stars',
    'DET': 'Detroit Red Wings',
    'EDM': 'Edmonton Oilers',
    'FLA': 'Florida Panthers',
    'LAK': 'Los Angeles Kings',
    'MIN': 'Minnesota Wild',
    'MTL': 'Montreal Canadiens',
    'NSH': 'Nashville Predators',
    'NJD': 'New Jersey Devils',
    'NYI': 'New York Islanders',
    'NYR': 'New York Rangers',
    'OTT': 'Ottawa Senators',
    'PHI': 'Philadelphia Flyers',
    'PIT': 'Pittsburgh Penguins',
    'SJS': 'San Jose Sharks',
    'SEA': 'Seattle Kraken',
    'STL': 'St. Louis Blues',
    'TBL': 'Tampa Bay Lightning',
    'TOR': 'Toronto Maple Leafs',
    'UTA': 'Utah Hockey Club',
    'VAN': 'Vancouver Canucks',
    'VGK': 'Vegas Golden Knights',
    'WSH': 'Washington Capitals',
    'WPG': 'Winnipeg Jets',
}

_NHL_NICKNAME_TO_FULL: Dict[str, str] = {
    fold(full.split()[-1], 'hockey'): fold(full, 'hockey')
    for full in _NHL_ABBREV_TO_FULL.values()
}
_NHL_NICKNAME_TO_FULL.update({
    'red wings': 'detroit red wings',
    'blue jackets': 'columbus blue jackets',
    'maple leafs': 'toronto maple leafs',
    'golden knights': 'vegas golden knights',
    'hockey club': 'utah hockey club',
    'mammoth': 'utah hockey club',
})

_CANONICAL_ABBREV_REPLACEMENTS: Tuple[Tuple[str, str], ...] = (
    (r'\bman utd\b', 'manchester united'),
    (r'\bmanchester utd\b', 'manchester united'),
    (r'\bman city\b', 'manchester city'),
    (r'\bla lakers\b', 'los angeles lakers'),
    (r'\bla clippers\b', 'los angeles clippers'),
    (r'\bla kings\b', 'los angeles kings'),
    (r'\bla dodgers\b', 'los angeles dodgers'),
    (r'\bla angels\b', 'los angeles angels'),
    (r'\bny knicks\b', 'new york knicks'),
    (r'\bny nets\b', 'brooklyn nets'),
    (r'\bny yankees\b', 'new york yankees'),
    (r'\bny mets\b', 'new york mets'),
    (r'\bny rangers\b', 'new york rangers'),
    (r'\bny islanders\b', 'new york islanders'),
    (r'\bgs warriors\b', 'golden state warriors'),
    (r'\bokc thunder\b', 'oklahoma city thunder'),
    (r'\bsa spurs\b', 'san antonio spurs'),
    (r'\bst louis\b', 'st louis'),
    (r'\binter milan\b', 'inter milano'),
    (r'\bfc internazionale\b', 'inter milano'),
    (r'\binter\b', 'inter milano'),
    (r'\bwolverhampton wanderers\b', 'wolverhampton'),
    (r'\bwolves\b', 'wolverhampton'),
    (r'\bbrighton and hove albion\b', 'brighton'),
    (r'\bbrighton hove albion\b', 'brighton'),
    (r'\bnottingham forest\b', 'nottingham forest'),
    (r'\bwest ham united\b', 'west ham'),
    (r'\btottenham hotspur\b', 'tottenham'),
    (r'\bnewcastle united\b', 'newcastle'),
    (r'\bparis saint germain\b', 'psg'),
    (r'\bparis sg\b', 'psg'),
)

# Keep 'ac' OUT of generic tokens so 'AC Milan' never matches 'Inter Milan'.
_CLUB_GENERIC_TOKENS = frozenset({
    'fc', 'cf', 'sc', 'afc', 'fk', 'sk', 'bk', 'if', 'nk', 'cd', 'ud', 'sd',
    'rc', 'rcd', 'as', 'ss', 'us', 'sv', 'tsv', 'bsc', 'fsv', 'bc', 'hc', 'ec',
})

_DIVISION_MARKERS = frozenset({'w', 'ii', 'b', 'u19', 'u20', 'u21', 'u23'})

_DISAMBIG_TOKENS = frozenset({
    'united', 'utd', 'city', 'real', 'atletico', 'inter', 'ac', 'sporting',
    'athletic', 'dynamo', 'lokomotiv', 'spartak', 'cska', 'lakers', 'clippers',
    'giants', 'jets', 'rangers', 'islanders', 'devils', 'mets', 'yankees',
    'cubs', 'sox', 'w', 'ii', 'b', 'u19', 'u20', 'u21', 'u23',
})

_ESPN_SCOREBOARD_LEAGUES: Dict[str, List[str]] = {
    'football': [
        'soccer/eng.1',
        'soccer/esp.1',
        'soccer/ita.1',
        'soccer/ger.1',
        'soccer/fra.1',
        'soccer/uefa.champions',
        'soccer/uefa.europa',
        'soccer/ned.1',
        'soccer/por.1',
        'soccer/usa.1',
    ],
    'basketball': [
        'basketball/nba',
        'basketball/wnba',
        'basketball/mens-college-basketball',
    ],
    'hockey': ['hockey/nhl'],
    'baseball': ['baseball/mlb'],
}

_ESPN_LEAGUE_LABELS: Dict[str, Tuple[str, str]] = {
    'soccer/eng.1': ('Premier League', 'England'),
    'soccer/esp.1': ('LaLiga', 'Spain'),
    'soccer/ita.1': ('Serie A', 'Italy'),
    'soccer/ger.1': ('Bundesliga', 'Germany'),
    'soccer/fra.1': ('Ligue 1', 'France'),
    'soccer/uefa.champions': ('Champions League', 'Europe'),
    'soccer/uefa.europa': ('Europa League', 'Europe'),
    'soccer/ned.1': ('Eredivisie', 'Netherlands'),
    'soccer/por.1': ('Primeira Liga', 'Portugal'),
    'soccer/usa.1': ('MLS', 'USA'),
    'basketball/nba': ('NBA', 'USA'),
    'basketball/wnba': ('WNBA', 'USA'),
    'basketball/mens-college-basketball': ('NCAAB', 'USA'),
    'hockey/nhl': ('NHL', 'USA'),
    'baseball/mlb': ('MLB', 'USA'),
}

_lock = threading.Lock()
_adapter_health: Dict[str, Dict[str, Any]] = {
    name: {
        'name': name,
        'status': 'idle',
        'lastSuccessAt': None,
        'lastError': None,
        'lastCount': 0,
        'latencyMs': None,
    }
    for name in ('livesport', 'nhl', 'mlb', 'espn')
}
_secondary_scores_cache: Dict[str, Dict[str, Any]] = {}
_secondary_detail_cache: Dict[str, Dict[str, Any]] = {}
_archive_summary_cache: Dict[str, Any] = {'sig': None, 'ts': 0.0, 'data': None}


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def _http_get_json(url: str, timeout: float = _DEFAULT_TIMEOUT) -> Any:
    """Fetch JSON over HTTPS. Kept minimal for clean test monkeypatching."""
    req = urllib.request.Request(url, headers={'User-Agent': _USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode('utf-8'))


def _allowed_logo(url: Any) -> str:
    if not isinstance(url, str) or not url.strip():
        return ''
    try:
        from team_logo_resolver import allowed_media_url
        return url.strip() if allowed_media_url(url.strip()) else ''
    except Exception:
        return ''


def _record_adapter_health(
    name: str,
    ok: bool,
    count: int = 0,
    latency_ms: Optional[int] = None,
    error: Optional[str] = None,
    status_override: Optional[str] = None,
) -> None:
    with _lock:
        entry = _adapter_health.setdefault(name, {
            'name': name,
            'status': 'idle',
            'lastSuccessAt': None,
            'lastError': None,
            'lastCount': 0,
            'latencyMs': None,
        })
        if status_override:
            entry['status'] = status_override
        elif ok:
            entry['status'] = 'ok'
        else:
            entry['status'] = 'degraded'
        if ok:
            entry['lastSuccessAt'] = _now_iso()
            entry['lastError'] = None
        elif error:
            entry['lastError'] = str(error)[:240]
        entry['lastCount'] = int(count)
        if latency_ms is not None:
            entry['latencyMs'] = int(latency_ms)


# ---------------------------------------------------------------------------
# Canonical Entity Normalization & Matching
# ---------------------------------------------------------------------------

def canonical_team_key(name: str, sport: str = 'football') -> str:
    """Produce a normalized, disambiguation-safe canonical team key."""
    sp = (sport or 'football').strip().lower()
    raw = str(name or '').strip()
    if not raw:
        return ''
    if sp == 'hockey':
        up = raw.upper()
        if up in _NHL_ABBREV_TO_FULL:
            return fold(_NHL_ABBREV_TO_FULL[up], sp)
    s = fold(raw, sp)
    if not s:
        return ''
    s = s.replace('&', ' ')
    s = re.sub(r'\s+', ' ', s).strip()
    if sp == 'hockey' and s in _NHL_NICKNAME_TO_FULL:
        return _NHL_NICKNAME_TO_FULL[s]
    for pat, repl in _CANONICAL_ABBREV_REPLACEMENTS:
        if sp == 'football' and repl in ('los angeles lakers', 'los angeles clippers', 'new york knicks', 'brooklyn nets', 'golden state warriors', 'oklahoma city thunder', 'san antonio spurs'):
            continue
        s = re.sub(pat, repl, s)
    tokens = [t for t in s.split() if t]
    filtered = [t for t in tokens if t not in _CLUB_GENERIC_TOKENS]
    if filtered:
        tokens = filtered
    return ' '.join(tokens)


def _token_set(key: str) -> set:
    return {t for t in key.split() if t}


def teams_match(name_a: str, name_b: str, sport: str = 'football') -> bool:
    """Strict cross-source team match with explicit disambiguation guards."""
    ka = canonical_team_key(name_a, sport)
    kb = canonical_team_key(name_b, sport)
    if not ka or not kb:
        return False
    if ka == kb:
        return True

    ta = _token_set(ka)
    tb = _token_set(kb)

    # Women / reserves / youth teams must never collide with senior men's teams.
    if (ta & _DIVISION_MARKERS) != (tb & _DIVISION_MARKERS):
        return False

    # Conflicting identity tokens (e.g. City vs United, Lakers vs Clippers, Real vs Atletico).
    da = ta & _DISAMBIG_TOKENS
    db = tb & _DISAMBIG_TOKENS
    if da != db and (da or db):
        return False

    ma = {t for t in ta if len(t) >= 3}
    mb = {t for t in tb if len(t) >= 3}
    if not ma or not mb:
        return False
    return ma.issubset(mb) or mb.issubset(ma)


def canonical_match_key(sport: str, home: str, away: str) -> str:
    sp = (sport or 'football').strip().lower()
    return f"{sp}|{canonical_team_key(home, sp)}|{canonical_team_key(away, sp)}"


# ---------------------------------------------------------------------------
# Shared Stat / Detail Helpers
# ---------------------------------------------------------------------------

def _empty_detail(event_id: str = '', source: Optional[str] = None) -> Dict[str, Any]:
    return {
        'eventId': event_id,
        'stats': [],
        'events': [],
        'substitutions': [],
        'timeline': [],
        'periodScores': [],
        'playByPlay': [],
        'lineups': {
            'homeFormation': '',
            'awayFormation': '',
            'homeStarters': [],
            'awayStarters': [],
            'homeBench': [],
            'awayBench': [],
        },
        'commentary': [],
        'redCardsHome': 0,
        'redCardsAway': 0,
        'yellowCardsHome': 0,
        'yellowCardsAway': 0,
        'goalsHome': 0,
        'goalsAway': 0,
        'dataSources': [source] if source else [],
    }


def _parse_stat_num(val: Any) -> Optional[float]:
    if val is None:
        return None
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        return float(val)
    s = str(val).strip().replace('%', '').replace(',', '.')
    if not s:
        return None
    if '-' in s and re.match(r'^\d+-\d+$', s):
        s = s.split('-', 1)[0]
    try:
        return float(s)
    except ValueError:
        return None


def _make_stat_row(name: str, home_val: Any, away_val: Any) -> Dict[str, Any]:
    hs = '' if home_val is None else str(home_val)
    aws = '' if away_val is None else str(away_val)
    return {
        'name': str(name).strip(),
        'home': hs,
        'away': aws,
        'homeNum': _parse_stat_num(home_val),
        'awayNum': _parse_stat_num(away_val),
    }


def _toi_seconds(toi: Any) -> int:
    s = str(toi or '').strip()
    if ':' not in s:
        return 0
    try:
        mm, ss = s.split(':', 1)
        return int(mm) * 60 + int(ss)
    except ValueError:
        return 0


# ---------------------------------------------------------------------------
# Adapter 1: NHL Official Web API (api-web.nhle.com)
# ---------------------------------------------------------------------------

def _nhl_team_full_name(team_obj: Dict[str, Any]) -> str:
    abbrev = str(team_obj.get('abbrev') or '').strip().upper()
    if abbrev in _NHL_ABBREV_TO_FULL:
        return _NHL_ABBREV_TO_FULL[abbrev]
    place = (team_obj.get('placeName') or {}).get('default') if isinstance(team_obj.get('placeName'), dict) else ''
    name = (team_obj.get('name') or {}).get('default') if isinstance(team_obj.get('name'), dict) else ''
    return ' '.join(p for p in (str(place or '').strip(), str(name or '').strip()) if p) or abbrev


def fetch_nhl_live_scores(date_str: Optional[str] = None) -> List[Dict[str, Any]]:
    t0 = time.monotonic()
    url = f'https://api-web.nhle.com/v1/score/{date_str}' if date_str else 'https://api-web.nhle.com/v1/score/now'
    try:
        data = _http_get_json(url)
    except Exception as e:
        _record_adapter_health('nhl', ok=False, count=0, latency_ms=int((time.monotonic() - t0) * 1000), error=str(e))
        return []

    rows: List[Dict[str, Any]] = []
    for g in (data.get('games') or []) if isinstance(data, dict) else []:
        if not isinstance(g, dict) or not g.get('id'):
            continue
        gid = str(g['id'])
        state = str(g.get('gameState') or '').upper()
        clock = g.get('clock') if isinstance(g.get('clock'), dict) else {}
        pdesc = g.get('periodDescriptor') if isinstance(g.get('periodDescriptor'), dict) else {}
        period_num = pdesc.get('number') or g.get('period') or 0

        if state in ('LIVE', 'CRIT'):
            status = 'live'
            if clock.get('inIntermission'):
                minute = 'INT'
            else:
                tr = str(clock.get('timeRemaining') or '').strip()
                minute = f'P{period_num} {tr}'.strip() if period_num else (tr or 'LIVE')
        elif state in ('FINAL', 'OFF'):
            status = 'finished'
            minute = 'FT'
        else:
            status = 'scheduled'
            st_utc = str(g.get('startTimeUTC') or '')
            minute = st_utc[11:16] if len(st_utc) >= 16 else ''

        away = g.get('awayTeam') if isinstance(g.get('awayTeam'), dict) else {}
        home = g.get('homeTeam') if isinstance(g.get('homeTeam'), dict) else {}

        period_map: Dict[int, List[int]] = {}
        for goal in g.get('goals') or []:
            if not isinstance(goal, dict):
                continue
            pnum = int(goal.get('period') or (goal.get('periodDescriptor') or {}).get('number') or 0)
            if pnum <= 0:
                continue
            pair = period_map.setdefault(pnum, [0, 0])
            if str(goal.get('teamAbbrev') or '').upper() == str(home.get('abbrev') or '').upper():
                pair[0] += 1
            else:
                pair[1] += 1
        period_scores = [period_map[k] for k in sorted(period_map)]

        home_logo = _allowed_logo(home.get('logo'))
        away_logo = _allowed_logo(away.get('logo'))

        row: Dict[str, Any] = {
            'id': f'nhl:{gid}',
            'eventId': f'nhl:{gid}',
            'homeTeam': _nhl_team_full_name(home),
            'awayTeam': _nhl_team_full_name(away),
            'homeScore': int(home.get('score') or 0),
            'awayScore': int(away.get('score') or 0),
            'status': status,
            'time': minute,
            'minute': minute,
            'league': 'NHL',
            'country': 'USA',
            'sport': 'hockey',
            'periodScores': period_scores,
            'sourceIds': {'nhl': gid},
            'dataSources': ['nhl'],
        }
        if home_logo:
            row['homeLogo'] = home_logo
        if away_logo:
            row['awayLogo'] = away_logo
        rows.append(row)

    _record_adapter_health('nhl', ok=True, count=len(rows), latency_ms=int((time.monotonic() - t0) * 1000))
    return rows


def _sum_nhl_skaters(team_stats: Dict[str, Any], field: str) -> int:
    total = 0
    for grp in ('forwards', 'defense'):
        for p in team_stats.get(grp) or []:
            if isinstance(p, dict):
                try:
                    total += int(p.get(field) or 0)
                except (TypeError, ValueError):
                    pass
    return total


def _nhl_lineup_side(team_stats: Dict[str, Any]) -> Tuple[List[Dict[str, str]], List[Dict[str, str]]]:
    goalies: List[Dict[str, Any]] = [p for p in (team_stats.get('goalies') or []) if isinstance(p, dict)]
    skaters: List[Dict[str, Any]] = [
        p for grp in ('forwards', 'defense') for p in (team_stats.get(grp) or []) if isinstance(p, dict)
    ]
    skaters.sort(key=lambda p: -_toi_seconds(p.get('toi')))

    def _fmt(p: Dict[str, Any]) -> Dict[str, str]:
        nm = p.get('name', {}).get('default') if isinstance(p.get('name'), dict) else str(p.get('name') or '')
        return {
            'name': str(nm or '').strip(),
            'number': str(p.get('sweaterNumber') if p.get('sweaterNumber') is not None else ''),
            'position': str(p.get('position') or '').strip(),
        }

    starters = [_fmt(p) for p in (goalies[:1] + skaters[:5]) if p.get('name')]
    bench = [_fmt(p) for p in (goalies[1:] + skaters[5:]) if p.get('name')]
    return starters, bench


def fetch_nhl_match_detail(nhl_game_id: str) -> Dict[str, Any]:
    gid = str(nhl_game_id or '').strip()
    if not gid:
        return _empty_detail('', None)

    landing: Dict[str, Any] = {}
    boxscore: Dict[str, Any] = {}
    with ThreadPoolExecutor(max_workers=2) as pool:
        f_land = pool.submit(_http_get_json, f'https://api-web.nhle.com/v1/gamecenter/{gid}/landing')
        f_box = pool.submit(_http_get_json, f'https://api-web.nhle.com/v1/gamecenter/{gid}/boxscore')
        try:
            res = f_land.result()
            if isinstance(res, dict):
                landing = res
        except Exception as e:
            logger.debug('NHL landing failed (%s): %s', gid, e)
        try:
            res = f_box.result()
            if isinstance(res, dict):
                boxscore = res
        except Exception as e:
            logger.debug('NHL boxscore failed (%s): %s', gid, e)

    if not landing and not boxscore:
        return _empty_detail(f'nhl:{gid}', None)

    detail = _empty_detail(f'nhl:{gid}', 'nhl')
    src = boxscore or landing
    home_meta = src.get('homeTeam') if isinstance(src.get('homeTeam'), dict) else {}
    away_meta = src.get('awayTeam') if isinstance(src.get('awayTeam'), dict) else {}
    home_abbrev = str(home_meta.get('abbrev') or '').upper()

    pbg = boxscore.get('playerByGameStats') if isinstance(boxscore.get('playerByGameStats'), dict) else {}
    h_pstats = pbg.get('homeTeam') if isinstance(pbg.get('homeTeam'), dict) else {}
    a_pstats = pbg.get('awayTeam') if isinstance(pbg.get('awayTeam'), dict) else {}

    stats: List[Dict[str, Any]] = []
    if h_pstats or a_pstats:
        h_sog = _sum_nhl_skaters(h_pstats, 'sog') or home_meta.get('sog')
        a_sog = _sum_nhl_skaters(a_pstats, 'sog') or away_meta.get('sog')
        if h_sog is not None or a_sog is not None:
            stats.append(_make_stat_row('Shots on goal', h_sog or 0, a_sog or 0))
        for label, field in (
            ('Hits', 'hits'),
            ('Blocked shots', 'blockedShots'),
            ('Penalty minutes', 'pim'),
            ('Giveaways', 'giveaways'),
            ('Takeaways', 'takeaways'),
            ('Power-play goals', 'powerPlayGoals'),
        ):
            hv = _sum_nhl_skaters(h_pstats, field)
            av = _sum_nhl_skaters(a_pstats, field)
            if hv or av:
                stats.append(_make_stat_row(label, hv, av))
        h_st, h_be = _nhl_lineup_side(h_pstats)
        a_st, a_be = _nhl_lineup_side(a_pstats)
        if h_st or a_st:
            detail['lineups'] = {
                'homeFormation': '',
                'awayFormation': '',
                'homeStarters': h_st,
                'awayStarters': a_st,
                'homeBench': h_be,
                'awayBench': a_be,
                'source': 'nhl',
                'confirmed': True,
            }
    elif home_meta.get('sog') is not None or away_meta.get('sog') is not None:
        stats.append(_make_stat_row('Shots on goal', home_meta.get('sog') or 0, away_meta.get('sog') or 0))
    detail['stats'] = stats

    summary = landing.get('summary') if isinstance(landing.get('summary'), dict) else {}
    events: List[Dict[str, Any]] = []
    period_scores: List[Dict[str, Any]] = []
    goals_h = 0
    goals_a = 0
    yellow_h = 0
    yellow_a = 0
    red_h = 0
    red_a = 0

    for grp in summary.get('scoring') or []:
        if not isinstance(grp, dict):
            continue
        pnum = (grp.get('periodDescriptor') or {}).get('number') or ''
        ptype = (grp.get('periodDescriptor') or {}).get('periodType') or 'REG'
        plabel = ptype if ptype in ('OT', 'SO') else f'P{pnum}'
        ph = 0
        pa = 0
        for g in grp.get('goals') or []:
            if not isinstance(g, dict):
                continue
            ta = g.get('teamAbbrev', {}).get('default') if isinstance(g.get('teamAbbrev'), dict) else g.get('teamAbbrev')
            side = 'home' if str(ta or '').upper() == home_abbrev else 'away'
            if side == 'home':
                ph += 1
                goals_h += 1
            else:
                pa += 1
                goals_a += 1
            pname = g.get('name', {}).get('default') if isinstance(g.get('name'), dict) else str(g.get('name') or '')
            events.append({
                'minute': f"{plabel} {g.get('timeInPeriod') or ''}".strip(),
                'side': side,
                'type': 'goal',
                'player': str(pname or '').strip(),
                'score': f"{g.get('homeScore', goals_h)}-{g.get('awayScore', goals_a)}",
            })
        if pnum or ph or pa:
            period_scores.append({'period': plabel, 'home': ph, 'away': pa})

    for grp in summary.get('penalties') or []:
        if not isinstance(grp, dict):
            continue
        pnum = (grp.get('periodDescriptor') or {}).get('number') or ''
        ptype = (grp.get('periodDescriptor') or {}).get('periodType') or 'REG'
        plabel = ptype if ptype in ('OT', 'SO') else f'P{pnum}'
        for pen in grp.get('penalties') or []:
            if not isinstance(pen, dict):
                continue
            ta = pen.get('teamAbbrev', {}).get('default') if isinstance(pen.get('teamAbbrev'), dict) else pen.get('teamAbbrev')
            side = 'home' if str(ta or '').upper() == home_abbrev else 'away'
            dur = int(pen.get('duration') or 2)
            is_major = dur >= 5
            if side == 'home':
                red_h += 1 if is_major else 0
                yellow_h += 0 if is_major else 1
            else:
                red_a += 1 if is_major else 0
                yellow_a += 0 if is_major else 1
            actor = pen.get('committedByPlayer') if isinstance(pen.get('committedByPlayer'), dict) else {}
            pname = f"{actor.get('firstName', {}).get('default', '')} {actor.get('lastName', {}).get('default', '')}".strip()
            desc = str(pen.get('descKey') or f'{dur}m penalty').strip()
            events.append({
                'minute': f"{plabel} {pen.get('timeInPeriod') or ''}".strip(),
                'side': side,
                'type': 'red_card' if is_major else 'yellow_card',
                'player': f'{pname} ({desc})'.strip() if pname else desc,
                'score': '',
            })

    detail['events'] = events
    detail['timeline'] = list(events)
    detail['periodScores'] = period_scores
    detail['goalsHome'] = goals_h
    detail['goalsAway'] = goals_a
    detail['yellowCardsHome'] = yellow_h
    detail['yellowCardsAway'] = yellow_a
    detail['redCardsHome'] = red_h
    detail['redCardsAway'] = red_a
    return detail


# ---------------------------------------------------------------------------
# Adapter 2: ESPN Public Site API (site.api.espn.com)
# ---------------------------------------------------------------------------

def _fetch_espn_scoreboard(league_path: str, sport: str, date_str: Optional[str]) -> List[Dict[str, Any]]:
    url = f'https://site.api.espn.com/apis/site/v2/sports/{league_path}/scoreboard'
    if date_str:
        url += f"?dates={date_str.replace('-', '')}"
    data = _http_get_json(url)
    league_name, country = _ESPN_LEAGUE_LABELS.get(league_path, (league_path, ''))
    rows: List[Dict[str, Any]] = []
    for ev in (data.get('events') or []) if isinstance(data, dict) else []:
        if not isinstance(ev, dict) or not ev.get('id'):
            continue
        eid = str(ev['id'])
        comps = ev.get('competitions') or []
        if not comps or not isinstance(comps[0], dict):
            continue
        comp = comps[0]
        competitors = comp.get('competitors') or []
        home = next((c for c in competitors if c.get('homeAway') == 'home'), None)
        away = next((c for c in competitors if c.get('homeAway') == 'away'), None)
        if not home or not away:
            continue
        ht = home.get('team') if isinstance(home.get('team'), dict) else {}
        at = away.get('team') if isinstance(away.get('team'), dict) else {}
        home_name = str(ht.get('displayName') or ht.get('shortDisplayName') or '').strip()
        away_name = str(at.get('displayName') or at.get('shortDisplayName') or '').strip()
        if not home_name or not away_name:
            continue

        st_obj = (comp.get('status') or ev.get('status') or {})
        st_type = st_obj.get('type') if isinstance(st_obj.get('type'), dict) else {}
        st_state = str(st_type.get('state') or '').lower()
        st_name = str(st_type.get('name') or '').upper()
        if st_state == 'in':
            status = 'halftime' if 'HALFTIME' in st_name else 'live'
            minute = str(st_obj.get('displayClock') or st_type.get('shortDetail') or 'LIVE').strip()
        elif st_state == 'post':
            status = 'finished'
            minute = 'FT'
        else:
            status = 'scheduled'
            ev_date = str(ev.get('date') or '')
            minute = ev_date[11:16] if len(ev_date) >= 16 else ''

        def _sc(c: Dict[str, Any]) -> int:
            try:
                return int(float(c.get('score') or 0))
            except (TypeError, ValueError):
                return 0

        h_ls = home.get('linescores') or []
        a_ls = away.get('linescores') or []
        period_scores: List[List[int]] = []
        for idx in range(min(len(h_ls), len(a_ls))):
            try:
                hv = int(float((h_ls[idx] or {}).get('value') or 0))
                av = int(float((a_ls[idx] or {}).get('value') or 0))
                period_scores.append([hv, av])
            except (TypeError, ValueError):
                continue

        comp_id = f'{league_path}:{eid}'
        row: Dict[str, Any] = {
            'id': f'espn:{comp_id}',
            'eventId': f'espn:{comp_id}',
            'homeTeam': home_name,
            'awayTeam': away_name,
            'homeScore': _sc(home),
            'awayScore': _sc(away),
            'status': status,
            'time': minute,
            'minute': minute,
            'league': league_name,
            'country': country,
            'sport': sport,
            'periodScores': period_scores,
            'sourceIds': {'espn': comp_id},
            'dataSources': ['espn'],
        }
        # Respect team_logo_resolver ESPN opt-in policy (MEDIA_ALLOW_ESPN=1).
        h_logo = _allowed_logo(ht.get('logo'))
        a_logo = _allowed_logo(at.get('logo'))
        if h_logo:
            row['homeLogo'] = h_logo
        if a_logo:
            row['awayLogo'] = a_logo
        rows.append(row)
    return rows


def fetch_espn_live_scores(sport: str = 'all', date_str: Optional[str] = None) -> List[Dict[str, Any]]:
    t0 = time.monotonic()
    sp = (sport or 'all').strip().lower()
    targets: List[Tuple[str, str]] = []
    if sp == 'all':
        for s_key, leagues in _ESPN_SCOREBOARD_LEAGUES.items():
            for lp in leagues:
                targets.append((lp, s_key))
    elif sp in _ESPN_SCOREBOARD_LEAGUES:
        targets = [(lp, sp) for lp in _ESPN_SCOREBOARD_LEAGUES[sp]]
    if not targets:
        return []

    rows: List[Dict[str, Any]] = []
    errors: List[str] = []
    with ThreadPoolExecutor(max_workers=min(8, len(targets))) as pool:
        futs = {pool.submit(_fetch_espn_scoreboard, lp, s_key, date_str): lp for lp, s_key in targets}
        for fut, lp in futs.items():
            try:
                rows.extend(fut.result())
            except Exception as e:
                errors.append(f'{lp}: {e}')

    lat = int((time.monotonic() - t0) * 1000)
    if rows or not errors:
        _record_adapter_health('espn', ok=True, count=len(rows), latency_ms=lat)
    else:
        _record_adapter_health('espn', ok=False, count=0, latency_ms=lat, error=errors[0])
    return rows


def fetch_espn_match_detail(
    espn_composite_id: str,
    sport: str = 'football',
    home: str = '',
    away: str = '',
) -> Dict[str, Any]:
    raw = str(espn_composite_id or '').strip()
    if ':' not in raw:
        return _empty_detail(f'espn:{raw}' if raw else '', None)
    league_path, eid = raw.split(':', 1)
    url = f'https://site.api.espn.com/apis/site/v2/sports/{league_path}/summary?event={eid}'
    try:
        data = _http_get_json(url)
    except Exception as e:
        logger.debug('ESPN summary failed (%s): %s', raw, e)
        return _empty_detail(f'espn:{raw}', None)
    if not isinstance(data, dict):
        return _empty_detail(f'espn:{raw}', None)

    detail = _empty_detail(f'espn:{raw}', 'espn')
    comps = ((data.get('header') or {}).get('competitions') or [])
    comp = comps[0] if comps and isinstance(comps[0], dict) else {}
    competitors = comp.get('competitors') or []
    h_comp = next((c for c in competitors if c.get('homeAway') == 'home'), {})
    a_comp = next((c for c in competitors if c.get('homeAway') == 'away'), {})
    home_team_id = str((h_comp.get('team') or {}).get('id') or '')
    home_team_name = str((h_comp.get('team') or {}).get('displayName') or home or '')
    away_team_name = str((a_comp.get('team') or {}).get('displayName') or away or '')

    # Period / quarter / half scores
    h_ls = h_comp.get('linescores') or []
    a_ls = a_comp.get('linescores') or []
    prefix = 'Q' if sport == 'basketball' else 'P'
    period_scores: List[Dict[str, Any]] = []
    for idx in range(min(len(h_ls), len(a_ls))):
        try:
            period_scores.append({
                'period': f'{prefix}{idx + 1}',
                'home': int(float((h_ls[idx] or {}).get('value') or 0)),
                'away': int(float((a_ls[idx] or {}).get('value') or 0)),
            })
        except (TypeError, ValueError):
            continue
    detail['periodScores'] = period_scores

    # Team statistics from boxscore.teams
    bx_teams = ((data.get('boxscore') or {}).get('teams') or [])
    if len(bx_teams) >= 2:
        h_box = next((t for t in bx_teams if t.get('homeAway') == 'home'), None)
        a_box = next((t for t in bx_teams if t.get('homeAway') == 'away'), None)
        if not h_box or not a_box:
            t0_name = str((bx_teams[0].get('team') or {}).get('displayName') or '')
            if home_team_name and teams_match(t0_name, home_team_name, sport):
                h_box, a_box = bx_teams[0], bx_teams[1]
            else:
                h_box, a_box = bx_teams[1], bx_teams[0]
        h_stats: Dict[str, Tuple[str, str]] = {}
        for st in (h_box.get('statistics') or []):
            if not isinstance(st, dict):
                continue
            k = str(st.get('name') or st.get('label') or '').strip()
            lbl = str(st.get('label') or st.get('name') or '').strip()
            if k:
                h_stats[k] = (lbl, str(st.get('displayValue') or ''))
        a_stats: Dict[str, str] = {}
        for st in (a_box.get('statistics') or []):
            if not isinstance(st, dict):
                continue
            k = str(st.get('name') or st.get('label') or '').strip()
            if k:
                a_stats[k] = str(st.get('displayValue') or '')
        stats_rows: List[Dict[str, Any]] = []
        for k, (lbl, hv) in h_stats.items():
            if k in a_stats:
                stats_rows.append(_make_stat_row(lbl, hv, a_stats[k]))
        detail['stats'] = stats_rows

    # Key events (goals, cards, substitutions)
    events: List[Dict[str, Any]] = []
    subs: List[Dict[str, Any]] = []
    timeline: List[Dict[str, Any]] = []
    goals_h = goals_a = yc_h = yc_a = rc_h = rc_a = 0
    for ke in data.get('keyEvents') or []:
        if not isinstance(ke, dict):
            continue
        etype_txt = str((ke.get('type') or {}).get('text') or ke.get('text') or '').lower()
        t_obj = ke.get('team') if isinstance(ke.get('team'), dict) else {}
        tid = str(t_obj.get('id') or '')
        side = 'home' if (home_team_id and tid == home_team_id) else (
            'home' if (home_team_name and teams_match(str(t_obj.get('displayName') or ''), home_team_name, sport)) else 'away'
        )
        minute = str((ke.get('clock') or {}).get('displayValue') or '').strip()
        participants = ke.get('participants') or []
        p_names = [
            str((p.get('athlete') or {}).get('displayName') or '').strip()
            for p in participants if isinstance(p, dict) and (p.get('athlete') or {}).get('displayName')
        ]
        player = p_names[0] if p_names else str(ke.get('shortText') or ke.get('text') or '').strip()[:60]

        if 'substitution' in etype_txt:
            sub_row = {
                'minute': minute,
                'side': side,
                'type': 'substitution',
                'player': player,
                'score': '',
                'playerIn': p_names[0] if len(p_names) >= 1 else '',
                'playerOut': p_names[1] if len(p_names) >= 2 else '',
            }
            subs.append(sub_row)
            timeline.append(sub_row)
            continue
        if 'red card' in etype_txt:
            kind = 'red_card'
            if side == 'home':
                rc_h += 1
            else:
                rc_a += 1
        elif 'yellow card' in etype_txt:
            kind = 'yellow_card'
            if side == 'home':
                yc_h += 1
            else:
                yc_a += 1
        elif 'own goal' in etype_txt:
            kind = 'own_goal'
            if side == 'home':
                goals_h += 1
            else:
                goals_a += 1
        elif 'penalty' in etype_txt and ('scored' in etype_txt or 'goal' in etype_txt or ke.get('scoringPlay')):
            kind = 'penalty'
            if side == 'home':
                goals_h += 1
            else:
                goals_a += 1
        elif 'goal' in etype_txt or ke.get('scoringPlay'):
            kind = 'goal'
            if side == 'home':
                goals_h += 1
            else:
                goals_a += 1
        else:
            continue
        row = {
            'minute': minute,
            'side': side,
            'type': kind,
            'player': player,
            'score': f'{goals_h}-{goals_a}' if kind in ('goal', 'penalty', 'own_goal') else '',
        }
        events.append(row)
        timeline.append(row)

    detail['events'] = events
    detail['substitutions'] = subs
    detail['timeline'] = timeline
    detail['goalsHome'] = goals_h
    detail['goalsAway'] = goals_a
    detail['yellowCardsHome'] = yc_h
    detail['yellowCardsAway'] = yc_a
    detail['redCardsHome'] = rc_h
    detail['redCardsAway'] = rc_a

    # Lineups via existing tested ESPN parser
    try:
        from livesport_feed_client import parse_espn_summary_lineups
        parsed_li = parse_espn_summary_lineups(data, home_team_name or home, away_team_name or away)
        if parsed_li.get('homeStarters') or parsed_li.get('awayStarters'):
            detail['lineups'] = parsed_li
    except Exception as e:
        logger.debug('ESPN lineup parse skipped (%s): %s', raw, e)

    return detail


# ---------------------------------------------------------------------------
# Adapter 3: MLB Official Stats API (statsapi.mlb.com)
# ---------------------------------------------------------------------------

def fetch_mlb_live_scores(date_str: Optional[str] = None) -> List[Dict[str, Any]]:
    t0 = time.monotonic()
    url = 'https://statsapi.mlb.com/api/v1/schedule?sportId=1&hydrate=linescore,team'
    if date_str:
        url += f'&date={date_str}'
    try:
        data = _http_get_json(url)
    except Exception as e:
        _record_adapter_health('mlb', ok=False, count=0, latency_ms=int((time.monotonic() - t0) * 1000), error=str(e))
        return []

    rows: List[Dict[str, Any]] = []
    for d_blk in (data.get('dates') or []) if isinstance(data, dict) else []:
        for g in d_blk.get('games') or []:
            if not isinstance(g, dict) or not g.get('gamePk'):
                continue
            pk = str(g['gamePk'])
            teams = g.get('teams') if isinstance(g.get('teams'), dict) else {}
            home = teams.get('home') if isinstance(teams.get('home'), dict) else {}
            away = teams.get('away') if isinstance(teams.get('away'), dict) else {}
            home_name = str((home.get('team') or {}).get('name') or '').strip()
            away_name = str((away.get('team') or {}).get('name') or '').strip()
            if not home_name or not away_name:
                continue

            abs_state = str((g.get('status') or {}).get('abstractGameState') or '').lower()
            ls = g.get('linescore') if isinstance(g.get('linescore'), dict) else {}
            if abs_state == 'live':
                status = 'live'
                half = str(ls.get('inningHalf') or '')[:3]
                ord_in = str(ls.get('currentInningOrdinal') or '')
                minute = f'{half} {ord_in}'.strip() or 'LIVE'
            elif abs_state == 'final':
                status = 'finished'
                minute = 'FT'
            else:
                status = 'scheduled'
                gd = str(g.get('gameDate') or '')
                minute = gd[11:16] if len(gd) >= 16 else ''

            period_scores: List[List[int]] = []
            for inn in ls.get('innings') or []:
                if not isinstance(inn, dict):
                    continue
                hr = (inn.get('home') or {}).get('runs')
                ar = (inn.get('away') or {}).get('runs')
                if hr is not None or ar is not None:
                    period_scores.append([int(hr or 0), int(ar or 0)])

            rows.append({
                'id': f'mlb:{pk}',
                'eventId': f'mlb:{pk}',
                'homeTeam': home_name,
                'awayTeam': away_name,
                'homeScore': int(home.get('score') or 0),
                'awayScore': int(away.get('score') or 0),
                'status': status,
                'time': minute,
                'minute': minute,
                'league': 'MLB',
                'country': 'USA',
                'sport': 'baseball',
                'periodScores': period_scores,
                'sourceIds': {'mlb': pk},
                'dataSources': ['mlb'],
            })

    _record_adapter_health('mlb', ok=True, count=len(rows), latency_ms=int((time.monotonic() - t0) * 1000))
    return rows


def fetch_mlb_match_detail(game_pk: str) -> Dict[str, Any]:
    pk = str(game_pk or '').strip()
    if not pk:
        return _empty_detail('', None)
    try:
        data = _http_get_json(f'https://statsapi.mlb.com/api/v1.1/game/{pk}/feed/live')
    except Exception as e:
        logger.debug('MLB live feed failed (%s): %s', pk, e)
        return _empty_detail(f'mlb:{pk}', None)
    if not isinstance(data, dict):
        return _empty_detail(f'mlb:{pk}', None)

    detail = _empty_detail(f'mlb:{pk}', 'mlb')
    live = data.get('liveData') if isinstance(data.get('liveData'), dict) else {}
    ls = live.get('linescore') if isinstance(live.get('linescore'), dict) else {}
    bx = live.get('boxscore') if isinstance(live.get('boxscore'), dict) else {}
    bx_teams = bx.get('teams') if isinstance(bx.get('teams'), dict) else {}
    h_team = bx_teams.get('home') if isinstance(bx_teams.get('home'), dict) else {}
    a_team = bx_teams.get('away') if isinstance(bx_teams.get('away'), dict) else {}

    h_bat = ((h_team.get('teamStats') or {}).get('batting') or {})
    a_bat = ((a_team.get('teamStats') or {}).get('batting') or {})
    h_ls_t = ((ls.get('teams') or {}).get('home') or {})
    a_ls_t = ((ls.get('teams') or {}).get('away') or {})

    stats: List[Dict[str, Any]] = []
    for label, hv, av in (
        ('Runs', h_ls_t.get('runs', h_bat.get('runs')), a_ls_t.get('runs', a_bat.get('runs'))),
        ('Hits', h_ls_t.get('hits', h_bat.get('hits')), a_ls_t.get('hits', a_bat.get('hits'))),
        ('Errors', h_ls_t.get('errors'), a_ls_t.get('errors')),
        ('Left on base', h_bat.get('leftOnBase'), a_bat.get('leftOnBase')),
        ('Home runs', h_bat.get('homeRuns'), a_bat.get('homeRuns')),
        ('Strikeouts', h_bat.get('strikeOuts'), a_bat.get('strikeOuts')),
        ('Base on balls', h_bat.get('baseOnBalls'), a_bat.get('baseOnBalls')),
    ):
        if hv is not None or av is not None:
            stats.append(_make_stat_row(label, hv or 0, av or 0))
    detail['stats'] = stats

    period_scores: List[Dict[str, Any]] = []
    for inn in ls.get('innings') or []:
        if not isinstance(inn, dict):
            continue
        hr = (inn.get('home') or {}).get('runs')
        ar = (inn.get('away') or {}).get('runs')
        if hr is not None or ar is not None:
            period_scores.append({
                'period': f"I{inn.get('num') or len(period_scores) + 1}",
                'home': int(hr or 0),
                'away': int(ar or 0),
            })
    detail['periodScores'] = period_scores

    all_plays = ((live.get('plays') or {}).get('allPlays') or [])
    scoring_idx = set((live.get('plays') or {}).get('scoringPlays') or [])
    events: List[Dict[str, Any]] = []
    for idx, play in enumerate(all_plays):
        if not isinstance(play, dict) or (idx not in scoring_idx and not (play.get('about') or {}).get('isScoringPlay')):
            continue
        about = play.get('about') or {}
        res = play.get('result') or {}
        side = 'home' if str(about.get('halfInning') or '').lower() == 'bottom' else 'away'
        inning = about.get('inning') or ''
        half_lbl = 'Bot' if side == 'home' else 'Top'
        events.append({
            'minute': f'{half_lbl} {inning}'.strip(),
            'side': side,
            'type': 'goal',
            'player': str(res.get('description') or res.get('event') or 'Run scored')[:90],
            'score': f"{res.get('homeScore', 0)}-{res.get('awayScore', 0)}",
        })
    detail['events'] = events
    detail['timeline'] = list(events)

    def _mlb_batting_lineup(team_blk: Dict[str, Any]) -> List[Dict[str, str]]:
        players = team_blk.get('players') if isinstance(team_blk.get('players'), dict) else {}
        out: List[Dict[str, str]] = []
        for pid in team_blk.get('battingOrder') or []:
            p = players.get(f'ID{pid}') or {}
            person = p.get('person') if isinstance(p.get('person'), dict) else {}
            pos = p.get('position') if isinstance(p.get('position'), dict) else {}
            name = str(person.get('fullName') or '').strip()
            if name:
                out.append({
                    'name': name,
                    'number': str(p.get('jerseyNumber') or ''),
                    'position': str(pos.get('abbreviation') or ''),
                })
        return out

    hs = _mlb_batting_lineup(h_team)
    aws = _mlb_batting_lineup(a_team)
    if hs or aws:
        detail['lineups'] = {
            'homeFormation': '',
            'awayFormation': '',
            'homeStarters': hs,
            'awayStarters': aws,
            'homeBench': [],
            'awayBench': [],
            'source': 'mlb',
            'confirmed': True,
        }
    return detail


# ---------------------------------------------------------------------------
# Fusion, Failover & Health Telemetry
# ---------------------------------------------------------------------------

def _append_unique(dst: List[str], items: List[str]) -> List[str]:
    out = list(dst)
    for item in items:
        if item and item not in out:
            out.append(item)
    return out


def merge_live_score_sources(
    primary_rows: List[Dict[str, Any]],
    secondary_by_source: Dict[str, List[Dict[str, Any]]],
) -> List[Dict[str, Any]]:
    """Fuse Livesport rows with NHL/MLB/ESPN feeds using canonical team matching."""
    merged: List[Dict[str, Any]] = []
    for r in primary_rows or []:
        if not isinstance(r, dict):
            continue
        item = dict(r)
        eid = str(item.get('eventId') or item.get('id') or '').strip()
        sids = dict(item.get('sourceIds') or {})
        if eid and 'livesport' not in sids and not eid.startswith(('nhl:', 'mlb:', 'espn:')):
            sids['livesport'] = eid
        item['sourceIds'] = sids
        item['dataSources'] = _append_unique(list(item.get('dataSources') or ['livesport']), [])
        merged.append(item)

    status_rank = {'scheduled': 0, 'live': 1, 'halftime': 1, 'finished': 2}

    for source_name in _SOURCE_PRIORITY:
        for sr in secondary_by_source.get(source_name) or []:
            if not isinstance(sr, dict):
                continue
            sp = str(sr.get('sport') or '').lower()
            sh = str(sr.get('homeTeam') or '')
            sa = str(sr.get('awayTeam') or '')
            if not sh or not sa:
                continue

            match_idx = None
            for idx, cur in enumerate(merged):
                if str(cur.get('sport') or '').lower() != sp:
                    continue
                if teams_match(cur.get('homeTeam') or '', sh, sp) and teams_match(cur.get('awayTeam') or '', sa, sp):
                    match_idx = idx
                    break

            if match_idx is None:
                copy_sr = dict(sr)
                copy_sr['sourceIds'] = dict(sr.get('sourceIds') or {})
                copy_sr['dataSources'] = _append_unique(list(sr.get('dataSources') or [source_name]), [source_name])
                merged.append(copy_sr)
                continue

            cur = merged[match_idx]
            cur['sourceIds'] = {**(cur.get('sourceIds') or {}), **(sr.get('sourceIds') or {})}
            cur['dataSources'] = _append_unique(list(cur.get('dataSources') or []), [source_name])

            if not cur.get('homeLogo') and _allowed_logo(sr.get('homeLogo')):
                cur['homeLogo'] = _allowed_logo(sr.get('homeLogo'))
            if not cur.get('awayLogo') and _allowed_logo(sr.get('awayLogo')):
                cur['awayLogo'] = _allowed_logo(sr.get('awayLogo'))
            if not cur.get('periodScores') and sr.get('periodScores'):
                cur['periodScores'] = list(sr.get('periodScores') or [])

            cur_rank = status_rank.get(str(cur.get('status') or 'scheduled').lower(), 0)
            sec_rank = status_rank.get(str(sr.get('status') or 'scheduled').lower(), 0)
            if cur_rank == 0 and sec_rank > 0:
                cur['status'] = sr.get('status')
                cur['homeScore'] = sr.get('homeScore', cur.get('homeScore'))
                cur['awayScore'] = sr.get('awayScore', cur.get('awayScore'))
                cur['minute'] = sr.get('minute') or cur.get('minute')
                cur['time'] = sr.get('time') or cur.get('time')

    return merged


def _fetch_secondary_scores_cached(sport: str) -> Dict[str, List[Dict[str, Any]]]:
    sp = (sport or 'football').strip().lower()
    now = time.time()
    with _lock:
        cached = _secondary_scores_cache.get(sp)
        if cached and now - cached['ts'] < _SECONDARY_SCORES_TTL:
            return cached['data']

    tasks: Dict[str, Any] = {}
    if sp in ('hockey', 'all'):
        tasks['nhl'] = (fetch_nhl_live_scores, ())
    if sp in ('baseball', 'all'):
        tasks['mlb'] = (fetch_mlb_live_scores, ())
    if sp in ('football', 'basketball', 'hockey', 'baseball', 'all'):
        tasks['espn'] = (fetch_espn_live_scores, (sp,))

    secondary: Dict[str, List[Dict[str, Any]]] = {}
    if tasks:
        with ThreadPoolExecutor(max_workers=min(4, len(tasks))) as pool:
            futs = {pool.submit(fn, *args): name for name, (fn, args) in tasks.items()}
            for fut, name in futs.items():
                try:
                    secondary[name] = fut.result() or []
                except Exception as e:
                    _record_adapter_health(name, ok=False, count=0, error=str(e))
                    secondary[name] = []

    with _lock:
        _secondary_scores_cache[sp] = {'ts': now, 'data': secondary}
    return secondary


def enrich_live_scores_with_secondary_sources(
    livesport_rows: List[Dict[str, Any]],
    sport: str,
    livesport_error: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Fuse Livesport live rows with NHL Official, MLB Official & ESPN feeds."""
    ls_rows = list(livesport_rows or [])
    if livesport_error and not ls_rows:
        _record_adapter_health('livesport', ok=False, count=0, error=livesport_error)
    else:
        _record_adapter_health(
            'livesport',
            ok=bool(ls_rows),
            count=len(ls_rows),
            status_override='ok' if ls_rows else 'idle',
        )
    secondary = _fetch_secondary_scores_cached(sport)
    return merge_live_score_sources(ls_rows, secondary)


def fuse_match_details(
    base_detail: Dict[str, Any],
    secondary_details: List[Tuple[str, Dict[str, Any]]],
) -> Dict[str, Any]:
    """Backfill empty detail fields from secondary sources without overwriting primary data."""
    out = dict(base_detail or _empty_detail())
    used_sources: List[str] = list(out.get('dataSources') or [])
    if not used_sources and (out.get('stats') or out.get('events') or out.get('timeline') or out.get('commentary')):
        used_sources.append('livesport')

    for src_name, sec in secondary_details:
        if not isinstance(sec, dict):
            continue
        contributed = False
        if not out.get('stats') and sec.get('stats'):
            out['stats'] = list(sec['stats'])
            contributed = True
        if not out.get('events') and sec.get('events'):
            out['events'] = list(sec['events'])
            out['goalsHome'] = sec.get('goalsHome', out.get('goalsHome', 0))
            out['goalsAway'] = sec.get('goalsAway', out.get('goalsAway', 0))
            out['yellowCardsHome'] = sec.get('yellowCardsHome', out.get('yellowCardsHome', 0))
            out['yellowCardsAway'] = sec.get('yellowCardsAway', out.get('yellowCardsAway', 0))
            out['redCardsHome'] = sec.get('redCardsHome', out.get('redCardsHome', 0))
            out['redCardsAway'] = sec.get('redCardsAway', out.get('redCardsAway', 0))
            contributed = True
        if not out.get('substitutions') and sec.get('substitutions'):
            out['substitutions'] = list(sec['substitutions'])
            contributed = True
        if not out.get('timeline') and sec.get('timeline'):
            out['timeline'] = list(sec['timeline'])
            contributed = True
        if not out.get('periodScores') and sec.get('periodScores'):
            out['periodScores'] = list(sec['periodScores'])
            contributed = True
        cur_li = out.get('lineups') if isinstance(out.get('lineups'), dict) else {}
        sec_li = sec.get('lineups') if isinstance(sec.get('lineups'), dict) else {}
        if not (cur_li.get('homeStarters') or cur_li.get('awayStarters')) and (
            sec_li.get('homeStarters') or sec_li.get('awayStarters')
        ):
            out['lineups'] = dict(sec_li)
            contributed = True
        if not out.get('commentary') and sec.get('commentary'):
            out['commentary'] = list(sec['commentary'])
            contributed = True
        if contributed:
            used_sources = _append_unique(used_sources, [src_name])

    out['dataSources'] = used_sources
    return out


def _fetch_secondary_detail_cached(
    provider: str,
    pid: str,
    sport: str,
    home: str = '',
    away: str = '',
) -> Dict[str, Any]:
    key = f'{provider}|{pid}'
    now = time.time()
    with _lock:
        cached = _secondary_detail_cache.get(key)
        if cached and now - cached['ts'] < _SECONDARY_DETAIL_TTL:
            return cached['data']
    if provider == 'nhl':
        det = fetch_nhl_match_detail(pid)
    elif provider == 'mlb':
        det = fetch_mlb_match_detail(pid)
    elif provider == 'espn':
        det = fetch_espn_match_detail(pid, sport=sport, home=home, away=away)
    else:
        det = _empty_detail('', None)
    with _lock:
        _secondary_detail_cache[key] = {'ts': now, 'data': det}
    return det


def fetch_and_fuse_secondary_details(
    base_detail: Dict[str, Any],
    sport: str,
    source_ids: Dict[str, str],
    home: str = '',
    away: str = '',
) -> Dict[str, Any]:
    """Fetch secondary details only when needed to fill missing fields."""
    if not isinstance(source_ids, dict):
        return base_detail
    cur_li = base_detail.get('lineups') if isinstance(base_detail.get('lineups'), dict) else {}
    needs_fill = (
        not base_detail.get('stats')
        or not (base_detail.get('timeline') or base_detail.get('events'))
        or not (cur_li.get('homeStarters') or cur_li.get('awayStarters'))
        or not base_detail.get('periodScores')
    )
    if not needs_fill:
        return base_detail

    providers = [(p, str(source_ids[p])) for p in _SOURCE_PRIORITY if source_ids.get(p)]
    if not providers:
        return base_detail

    fetched: List[Tuple[str, Dict[str, Any]]] = []
    with ThreadPoolExecutor(max_workers=min(3, len(providers))) as pool:
        futs = [
            (p, pool.submit(_fetch_secondary_detail_cached, p, pid, sport, home, away))
            for p, pid in providers
        ]
        for p, fut in futs:
            try:
                fetched.append((p, fut.result()))
            except Exception as e:
                logger.debug('Secondary detail fetch failed (%s): %s', p, e)
    return fuse_match_details(base_detail, fetched)


def get_hub_status(results_dir: str = 'results', outputs_dir: Optional[str] = None) -> Dict[str, Any]:
    """Return live adapter health, failover status, and historical archive totals."""
    res_path = Path(results_dir)
    out_path = Path(outputs_dir) if outputs_dir else res_path.parent / 'outputs'
    archive_files = sorted(res_path.glob('sports_archive_*.json')) if res_path.is_dir() else []
    entities_file = out_path / 'canonical_entities.json'
    sig = (
        tuple((p.name, p.stat().st_mtime) for p in archive_files),
        entities_file.stat().st_mtime if entities_file.exists() else 0.0,
    )
    now = time.time()
    archive_summary: Dict[str, Any]
    with _lock:
        if _archive_summary_cache['sig'] == sig and now - _archive_summary_cache['ts'] < _ARCHIVE_SUMMARY_TTL and _archive_summary_cache['data']:
            archive_summary = dict(_archive_summary_cache['data'])
        else:
            archive_summary = {}

    if not archive_summary:
        total_matches = 0
        with_stats = 0
        with_lineups = 0
        latest_date = None
        for p in archive_files:
            try:
                doc = json.loads(p.read_text(encoding='utf-8'))
                matches = doc.get('matches') or []
                total_matches += len(matches)
                with_stats += sum(1 for m in matches if m.get('stats'))
                with_lineups += sum(1 for m in matches if (m.get('lineups') or {}).get('homeStarters') or (m.get('lineups') or {}).get('awayStarters'))
                d = doc.get('date') or p.stem.replace('sports_archive_', '')
                if not latest_date or d > latest_date:
                    latest_date = d
            except Exception:
                continue
        entity_count = 0
        if entities_file.exists():
            try:
                ent = json.loads(entities_file.read_text(encoding='utf-8'))
                entity_count = len((ent.get('entities') if isinstance(ent, dict) else None) or {})
            except Exception:
                entity_count = 0
        archive_summary = {
            'days': len(archive_files),
            'matches': total_matches,
            'withStats': with_stats,
            'withLineups': with_lineups,
            'canonicalEntities': entity_count,
            'latestDate': latest_date,
        }
        with _lock:
            _archive_summary_cache.update(sig=sig, ts=now, data=archive_summary)

    with _lock:
        adapters = [dict(_adapter_health[k]) for k in ('livesport', 'espn', 'nhl', 'mlb')]

    return {
        'failoverReady': True,
        'activeSources': [a['name'] for a in adapters if a['status'] == 'ok'],
        'adapters': adapters,
        'archive': archive_summary,
        'updatedAt': _now_iso(),
    }


__all__ = [
    'canonical_team_key',
    'canonical_match_key',
    'teams_match',
    'fetch_nhl_live_scores',
    'fetch_nhl_match_detail',
    'fetch_espn_live_scores',
    'fetch_espn_match_detail',
    'fetch_mlb_live_scores',
    'fetch_mlb_match_detail',
    'merge_live_score_sources',
    'enrich_live_scores_with_secondary_sources',
    'fuse_match_details',
    'fetch_and_fuse_secondary_details',
    'get_hub_status',
]
