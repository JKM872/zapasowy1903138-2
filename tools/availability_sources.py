"""Free availability & lineup sources beside SofaScore, driven by a registry.

The registry ``config/availability_sources.json`` maps sport -> league ->
ordered source names; each source names a fetcher in ``FETCHERS``. Adding a
source is one registry entry plus one fetcher function returning

    {normalised_team_name: [{'name', 'status': 'out|doubtful|plays',
                             'reason', 'source', 'url'}]}

Covers:
- RotoWire Lineups (Soccer across EPL/LaLiga/Bundesliga/Serie A/Ligue 1/UCL/MLS/LMX,
  NBA, NHL, MLB) + RotoWire JSON Injury Reports (EuroLeague, NCAA Basketball)
- SportsGambler global injuries (Football, Basketball, Hockey)
- ESPN public JSON injuries (NBA, WNBA, NHL, MLB, NFL)
- Transfermarkt injuries (17 top European football leagues)
- DailyFaceoff NHL starting goalies
- CBS Sports injuries (NBA, NHL)

Every fetcher is non-blocking: one GET with a timeout (<= 10 s), robots.txt
checked first (unreachable robots = skip, like urllib.robotparser), at most
one request per second per host, one cached copy of each page per day under
``results/cache/``. Any error returns ``{}`` so the scrapers that depend on
the same machine keep running.
"""
from __future__ import annotations

import html as _html
import json
import os
import re
import time
import unicodedata
import urllib.robotparser
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REGISTRY_PATH = os.path.join(ROOT, 'config', 'availability_sources.json')
CACHE_DIR = os.path.join(ROOT, 'results', 'cache')
UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/126.0 Safari/537.36')
STATS: Dict[str, int] = {}

_registry: Optional[Dict[str, Any]] = None
_robots: Dict[str, Optional[urllib.robotparser.RobotFileParser]] = {}
_last_hit: Dict[str, float] = {}
_parsed: Dict[str, Dict[str, List[Dict[str, Any]]]] = {}


def _stat(k: str) -> None:
    STATS[k] = STATS.get(k, 0) + 1


# ── registry ──────────────────────────────────────────────────────────────────

def registry() -> Dict[str, Any]:
    global _registry
    if _registry is None:
        try:
            _registry = json.load(open(REGISTRY_PATH, encoding='utf-8'))
        except Exception:
            _registry = {}
    return _registry


def sources_for(sport: str, league: Any = '', country: Any = '') -> List[str]:
    """Ordered source names for a sport/league; enabled sources only.

    League keys are tried as 'country|league', then 'league' (lower case);
    otherwise the sport's default list. 'sofascore' is always first when listed."""
    reg = registry()
    sp = (reg.get('sports') or {}).get(sport) or {}
    leagues = sp.get('leagues') or {}
    lg, co = str(league or '').strip().lower(), str(country or '').strip().lower()
    names = leagues.get(f'{co}|{lg}') or leagues.get(lg) or sp.get('default') or ['sofascore']
    out = []
    for n in names:
        meta = reg.get('sofascore') if n == 'sofascore' else (reg.get('sources') or {}).get(n)
        if meta and meta.get('enabled') and (n == 'sofascore' or meta.get('fetcher') in FETCHERS):
            out.append(n)
    return out


def source_meta(name: str) -> Dict[str, Any]:
    reg = registry()
    return (reg.get('sofascore') if name == 'sofascore' else (reg.get('sources') or {}).get(name)) or {}


# ── names ─────────────────────────────────────────────────────────────────────

_STOP = {'fc', 'cf', 'afc', 'sc', 'ac', 'fk', 'sk', 'cd', 'ud', 'sv', 'the', 'club', 'de', 'cp', 'bk', 'hc'}

_WOMEN_TOKENS = frozenset({
    'women', 'woman', 'ladies', 'fem', 'femenino', 'feminine',
    'frauen', 'donne', 'damer', 'kvinner', 'kobiety', 'wnba', 'wbbl', 'wpl',
})
_YOUTH_TOKENS = frozenset({
    'u17', 'u18', 'u19', 'u20', 'u21', 'u23', 'ii', 'iii',
    'reserves', 'youth', 'primavera', 'castilla', 'jong',
})
_PRO_NICKNAMES = frozenset({
    'thunder', 'bucks', 'flyers', 'celtics', 'lakers', 'clippers', 'pistons',
    'pelicans', 'wizards', 'raptors', 'nuggets', 'hawks', 'bulls', 'heat',
    'knicks', 'nets', 'magic', 'pacers', 'suns', 'spurs', 'grizzlies',
    'mavericks', 'rockets', 'warriors', 'timberwolves', 'blazers', 'kings',
    'jazz', 'hornets', 'cavaliers', 'sixers', '76ers',
    'bruins', 'leafs', 'rangers', 'islanders', 'devils', 'penguins', 'capitals',
    'hurricanes', 'panthers', 'lightning', 'blackhawks', 'blues', 'wild',
    'stars', 'avalanche', 'oilers', 'flames', 'canucks', 'kraken', 'ducks',
    'sharks', 'knights', 'predators', 'jets', 'senators', 'canadiens', 'sabres',
    'mammoth',
    'yankees', 'dodgers', 'mets', 'cubs', 'astros', 'braves', 'phillies',
    'padres', 'orioles', 'guardians', 'twins', 'mariners', 'royals', 'tigers',
    'brewers', 'diamondbacks', 'rockies', 'marlins', 'nationals', 'pirates',
    'reds', 'cardinals', 'angels', 'athletics', 'rays',
})
_BENIGN_CLUB_EXTRAS = frozenset({
    'basketball', 'baloncesto', 'basket', 'bc', 'kk', 'kb', 'cb', 'bbc',
    'as', 'olimpia', 'olympique', 'eintracht', 'borussia', 'sporting',
    'atletico', 'united', 'city', 'hotspur', 'albion', 'athletic',
    'mozzart', 'bet', 'mts', 'meridianbet', 'beko', 'ldlc', 'munich',
    'munchen', 'madrid', 'kaunas', 'tel', 'aviv', 'bologna', 'berlin',
    'fc', 'cf', 'sc', 'ac', 'fk', 'sk', 'hc', 'hk', 'ok', 'vc',
})
_EUROLEAGUE_EXCLUDE_RE = re.compile(
    r'\b(?:nba|wnba|ncaa|cba|wcba|nbl|kbl|b\.league|pba|g\s+league|lnbp|nbb)\b',
    re.IGNORECASE,
)

_CBS_NBA_TEAMS: Dict[str, str] = {
    'ATL': 'Atlanta Hawks', 'BOS': 'Boston Celtics', 'BKN': 'Brooklyn Nets',
    'CHA': 'Charlotte Hornets', 'CHI': 'Chicago Bulls', 'CLE': 'Cleveland Cavaliers',
    'DAL': 'Dallas Mavericks', 'DEN': 'Denver Nuggets', 'DET': 'Detroit Pistons',
    'GS': 'Golden State Warriors', 'GSW': 'Golden State Warriors',
    'HOU': 'Houston Rockets', 'IND': 'Indiana Pacers',
    'LAC': 'Los Angeles Clippers', 'LAL': 'Los Angeles Lakers',
    'MEM': 'Memphis Grizzlies', 'MIA': 'Miami Heat', 'MIL': 'Milwaukee Bucks',
    'MIN': 'Minnesota Timberwolves',
    'NO': 'New Orleans Pelicans', 'NOP': 'New Orleans Pelicans',
    'NY': 'New York Knicks', 'NYK': 'New York Knicks',
    'OKC': 'Oklahoma City Thunder', 'ORL': 'Orlando Magic',
    'PHI': 'Philadelphia 76ers', 'PHO': 'Phoenix Suns', 'PHX': 'Phoenix Suns',
    'POR': 'Portland Trail Blazers',
    'SA': 'San Antonio Spurs', 'SAS': 'San Antonio Spurs',
    'SAC': 'Sacramento Kings', 'TOR': 'Toronto Raptors',
    'UTA': 'Utah Jazz', 'WAS': 'Washington Wizards',
}
_CBS_NHL_TEAMS: Dict[str, str] = {
    'ANA': 'Anaheim Ducks', 'BOS': 'Boston Bruins', 'BUF': 'Buffalo Sabres',
    'CGY': 'Calgary Flames', 'CAR': 'Carolina Hurricanes', 'CHI': 'Chicago Blackhawks',
    'COL': 'Colorado Avalanche', 'CBJ': 'Columbus Blue Jackets', 'DAL': 'Dallas Stars',
    'DET': 'Detroit Red Wings', 'EDM': 'Edmonton Oilers', 'FLA': 'Florida Panthers',
    'LA': 'Los Angeles Kings', 'LAK': 'Los Angeles Kings',
    'MIN': 'Minnesota Wild', 'MTL': 'Montreal Canadiens', 'MON': 'Montreal Canadiens',
    'NSH': 'Nashville Predators', 'NJ': 'New Jersey Devils', 'NJD': 'New Jersey Devils',
    'NYI': 'New York Islanders', 'NYR': 'New York Rangers', 'OTT': 'Ottawa Senators',
    'PHI': 'Philadelphia Flyers', 'PIT': 'Pittsburgh Penguins',
    'SJ': 'San Jose Sharks', 'SJS': 'San Jose Sharks',
    'SEA': 'Seattle Kraken', 'STL': 'St Louis Blues',
    'TB': 'Tampa Bay Lightning', 'TBL': 'Tampa Bay Lightning',
    'TOR': 'Toronto Maple Leafs', 'UTA': 'Utah Hockey Club',
    'VAN': 'Vancouver Canucks', 'VGK': 'Vegas Golden Knights', 'LV': 'Vegas Golden Knights',
    'WSH': 'Washington Capitals', 'WAS': 'Washington Capitals', 'WPG': 'Winnipeg Jets',
}


def norm(name: Any) -> str:
    s = unicodedata.normalize('NFKD', str(name or '')).encode('ascii', 'ignore').decode().lower()
    s = re.sub(r'[^a-z0-9 ]+', ' ', s)
    return ' '.join(t for t in s.split() if t not in _STOP)


def _raw_tokens(name: Any) -> List[str]:
    s = unicodedata.normalize('NFKD', str(name or '')).encode('ascii', 'ignore').decode().lower()
    return re.findall(r'[a-z0-9]+', s)


def _is_women_team(name: Any) -> bool:
    toks = _raw_tokens(name)
    if not toks:
        return False
    if any(t in _WOMEN_TOKENS for t in toks):
        return True
    return len(toks) >= 2 and toks[-1] in ('w', 'k')


def _youth_tag(name: Any) -> Optional[str]:
    toks = _raw_tokens(name)
    if not toks:
        return None
    for t in toks:
        if t in _YOUTH_TOKENS:
            return t
    if len(toks) >= 2 and toks[-1] == 'b' and len(toks[-2]) > 1:
        return 'b'
    return None


def source_sport_and_scope(source_name: str, meta: Optional[Dict[str, Any]] = None) -> Tuple[Optional[str], Optional[str]]:
    """Map a registry source name (and optional meta) to (sport, leagueScope)."""
    sn = str(source_name or '').strip().lower()
    if sn.startswith('rotowire_soccer_') or sn.startswith('transfermarkt_') or sn == 'sportsgambler_football':
        return 'football', 'football'
    if sn in ('rotowire_nba', 'espn_nba', 'cbssports_nba'):
        return 'basketball', 'nba'
    if sn == 'espn_wnba':
        return 'basketball', 'wnba'
    if sn == 'rotowire_euroleague':
        return 'basketball', 'euroleague'
    if sn == 'rotowire_ncaab':
        return 'basketball', 'ncaab'
    if sn in ('rotowire_nhl', 'espn_nhl', 'cbssports_nhl', 'dailyfaceoff_goalies'):
        return 'hockey', 'nhl'
    if sn in ('rotowire_mlb', 'espn_mlb'):
        return 'baseball', 'mlb'
    if sn == 'espn_nfl':
        return 'american_football', 'nfl'
    if isinstance(meta, dict):
        url = str(meta.get('url') or '').lower()
        path = str(meta.get('path') or '').lower()
        sp = infer_row_sport({'url': url or path, 'source': sn})
        sc = infer_row_league_scope({'url': url or path, 'source': sn})
        return sp, sc
    return None, None


def infer_row_sport(row: Dict[str, Any]) -> Optional[str]:
    """Infer sport for a lineup/injury row; returns None only for untagged synthetic rows."""
    if not isinstance(row, dict):
        return None
    exp = str(row.get('sport') or '').strip().lower()
    if exp:
        return exp
    url = str(row.get('url') or '').lower()
    src = str(row.get('source') or '').lower()
    if '/soccer/' in url or '/injuries/football' in url or 'transfermarkt' in url or src == 'transfermarkt':
        return 'football'
    if any(p in url for p in ('/basketball/', '/nba/', '/wnba/', '/euro/', '/cbasketball/')):
        return 'basketball'
    if '/hockey/' in url or '/nhl/' in url or 'dailyfaceoff' in url or src == 'dailyfaceoff':
        return 'hockey'
    if '/baseball/' in url or '/mlb/' in url:
        return 'baseball'
    if '/nfl/' in url:
        return 'american_football'
    return None


def infer_row_league_scope(row: Dict[str, Any]) -> Optional[str]:
    """Infer leagueScope for a lineup/injury row; returns None when untagged."""
    if not isinstance(row, dict):
        return None
    exp = str(row.get('leagueScope') or '').strip().lower()
    if exp:
        return exp
    url = str(row.get('url') or '').lower()
    src = str(row.get('source') or '').lower()
    if '/wnba' in url:
        return 'wnba'
    if '/nba' in url:
        return 'nba'
    if '/euro/' in url:
        return 'euroleague'
    if '/cbasketball/' in url:
        return 'ncaab'
    if '/nhl' in url or 'dailyfaceoff' in url or src == 'dailyfaceoff':
        return 'nhl'
    if '/mlb' in url or '/baseball/' in url:
        return 'mlb'
    if '/nfl' in url:
        return 'nfl'
    if '/soccer/' in url or 'transfermarkt' in url or '/injuries/football' in url or src == 'transfermarkt':
        return 'football'
    return None


def _league_scope_compatible(
    row_scope: Optional[str],
    sport: str,
    league: str,
    team_is_women: bool,
) -> bool:
    if not row_scope:
        return True
    lg = str(league or '').lower()
    if row_scope == 'wnba':
        return team_is_women or ('wnba' in lg)
    if team_is_women and row_scope in ('nba', 'nhl', 'mlb', 'nfl', 'ncaab', 'euroleague', 'football'):
        return False
    if lg:
        if row_scope == 'nba':
            return 'nba' in lg and 'wnba' not in lg and 'g league' not in lg
        if row_scope == 'nhl':
            return 'nhl' in lg
        if row_scope == 'mlb':
            return 'mlb' in lg
        if row_scope == 'nfl':
            return 'nfl' in lg
        if row_scope == 'ncaab':
            return 'ncaa' in lg
        if row_scope == 'euroleague':
            return not _EUROLEAGUE_EXCLUDE_RE.search(lg)
    return True


def surname(name: Any) -> str:
    toks = norm(name).split()
    return toks[-1] if toks else ''


def match_team(team: str, table: Dict[str, Any]) -> Optional[str]:
    """Strict team match: exact first, else guarded token-subset matching.

    Blocks cross-gender ('Jiangsu Phoenix K' vs 'phoenix suns'), cross-youth
    ('Barcelona B' vs 'barcelona'), ambiguous matches, and bare single-city
    overmatches ('Newcastle Eagles' vs 'newcastle', 'Lyon-Villeurbanne' vs 'lyon').
    """
    t = norm(team)
    if not t or not table:
        return None
    t_w = _is_women_team(team)
    t_y = _youth_tag(team)
    if t in table and _is_women_team(t) == t_w and _youth_tag(t) == t_y:
        return t
    tt = set(t.split())
    hits: List[str] = []
    for k in table:
        if not k:
            continue
        if _is_women_team(k) != t_w or _youth_tag(k) != t_y:
            continue
        kt = set(k.split())
        if not kt:
            continue
        if kt <= tt or tt <= kt:
            if min(len(kt), len(tt)) == 1:
                shorter = kt if len(kt) <= len(tt) else tt
                extra = tt ^ kt
                if next(iter(shorter)) not in _PRO_NICKNAMES and not (extra <= _BENIGN_CLUB_EXTRAS):
                    continue
            hits.append(k)
    return hits[0] if len(hits) == 1 else None


def lookup_team_rows(
    snapshot_or_teams: Any,
    sport: str,
    team: str,
    league: str = '',
) -> Tuple[Optional[str], List[Dict[str, Any]]]:
    """Sport- and league-isolated team lookup across snapshots or plain team dicts."""
    if not isinstance(snapshot_or_teams, dict) or not team:
        return None, []
    sp = str(sport or '').strip().lower()
    if isinstance(snapshot_or_teams.get('bySport'), dict) and sp:
        base_table = snapshot_or_teams['bySport'].get(sp) or {}
        if not isinstance(base_table, dict) or not base_table:
            return None, []
    elif isinstance(snapshot_or_teams.get('teams'), dict):
        base_table = snapshot_or_teams['teams']
    else:
        base_table = snapshot_or_teams

    team_w = _is_women_team(team)
    filtered: Dict[str, List[Dict[str, Any]]] = {}
    for tk, rows in base_table.items():
        if not isinstance(rows, list):
            continue
        kept = []
        for r in rows:
            if not isinstance(r, dict):
                continue
            r_sp = infer_row_sport(r)
            if sp and r_sp is not None and r_sp != sp:
                continue
            r_scope = infer_row_league_scope(r)
            if not _league_scope_compatible(r_scope, sp, league, team_w):
                continue
            kept.append(r)
        if kept:
            filtered[tk] = kept
    if not filtered:
        return None, []
    k = match_team(team, filtered)
    if not k:
        return None, []
    return k, filtered[k]


# ── fetching ──────────────────────────────────────────────────────────────────

def _today() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def _allowed(url: str, timeout: float) -> bool:
    host = '/'.join(url.split('/')[:3])
    if host not in _robots:
        rp = urllib.robotparser.RobotFileParser()
        try:
            import requests
            r = requests.get(host + '/robots.txt', headers={'User-Agent': UA}, timeout=timeout)
            if r.status_code >= 500:
                raise IOError(r.status_code)
            rp.parse(r.text.splitlines() if r.status_code < 400 else [])
            _robots[host] = rp
        except Exception:
            _stat('robots_unreachable')
            _robots[host] = None
    rp = _robots[host]
    return bool(rp and rp.can_fetch(UA, url))


def fetch_page(name: str, url: str, timeout: float = 10, day: Optional[str] = None,
               extra_headers: Optional[Dict[str, str]] = None) -> Optional[str]:
    """Cached GET (one copy per page per day); None on any error or robots deny."""
    day = day or _today()
    path = os.path.join(CACHE_DIR, f'avail_src_{name}_{day}.html')
    try:
        if os.path.exists(path):
            return open(path, encoding='utf-8').read()
    except Exception:
        pass
    timeout = min(float(timeout or 10), 10.0)
    try:
        if not _allowed(url, timeout):
            _stat(f'{name}_robots_skip')
            return None
        import requests
        host = url.split('/')[2]
        wait = 1.0 - (time.monotonic() - _last_hit.get(host, 0.0))
        if wait > 0:
            time.sleep(wait)
        _last_hit[host] = time.monotonic()
        headers = {'User-Agent': UA, 'Accept-Language': 'en'}
        if extra_headers:
            headers.update(extra_headers)
        r = requests.get(url, headers=headers, timeout=timeout)
        if r.status_code != 200 or not r.text:
            _stat(f'{name}_http_{r.status_code}')
            return None
        txt = r.text
    except Exception:
        _stat(f'{name}_error')
        return None
    try:
        os.makedirs(CACHE_DIR, exist_ok=True)
        with open(path, 'w', encoding='utf-8') as fh:
            fh.write(txt)
    except Exception:
        pass
    return txt


def _strip(s: str) -> str:
    return ' '.join(_html.unescape(re.sub(r'<[^>]+>', ' ', s or '')).split())


# ── parsers (pure, tested on saved pages) ─────────────────────────────────────

_RW_STATUS = {
    'out': 'out', 'ofs': 'out', 'ir': 'out', 'ir-lt': 'out', 'ir-nr': 'out',
    'susp': 'out', 'suspended': 'out', 'ltir': 'out', 'il': 'out', 'il-10': 'out',
    'il-15': 'out', 'il-60': 'out', 'not expected to play': 'out',
    'ques': 'doubtful', 'questionable': 'doubtful', 'gtd': 'doubtful',
    'game time decision': 'doubtful', 'doubt': 'doubtful', 'doubtful': 'doubtful',
    'dtd': 'doubtful', 'day-to-day': 'doubtful',
    'prob': 'plays', 'probable': 'plays',
}

_EUROLEAGUE_TEAMS: Dict[str, str] = {
    'rmb': 'Real Madrid', 'bar': 'Barcelona', 'fcb': 'Barcelona',
    'oly': 'Olympiacos', 'pao': 'Panathinaikos', 'fnb': 'Fenerbahce',
    'efs': 'Anadolu Efes', 'mac': 'Maccabi Tel Aviv', 'mil': 'Olimpia Milano',
    'vir': 'Virtus Bologna', 'bay': 'Bayern Munich', 'alb': 'Alba Berlin',
    'zal': 'Zalgiris Kaunas', 'bas': 'Baskonia', 'par': 'Partizan',
    'czv': 'Crvena Zvezda', 'mon': 'Monaco', 'asv': 'ASVEL',
    'prs': 'Paris Basketball', 'val': 'Valencia', 'dub': 'Dubai Basketball',
    'hap': 'Hapoel Tel Aviv',
}


def parse_rotowire(page: str, source: str, url: str = '') -> Dict[str, List[Dict[str, Any]]]:
    """RotoWire lineups page (NBA / NHL / Soccer / MLB / NFL) -> {team: rows}.

    Starters of an expected/confirmed line-up and a highlighted goalie/pitcher are
    'plays'; players with an injury tag (Out, IR, Ques, GTD, Susp ...) are out or
    doubtful."""
    out: Dict[str, List[Dict[str, Any]]] = {}
    if not page:
        return out
    blocks = re.split(r'<div class="lineup is-(?:nba|nhl|soccer|mlb|nfl)[^"]*"', page)[1:]
    for b in blocks:
        names = {}
        for side in ('visit', 'home'):
            m = re.search(r'class="lineup__mteam is-%s[^"]*"[^>]*>(.*?)<span' % side, b, re.S)
            if not m:
                m = re.search(r'class="lineup__mteam is-%s[^"]*"[^>]*>(.*?)</div>' % side, b, re.S)
            names[side] = _strip(m.group(1)) if m else ''
        for side in ('visit', 'home'):
            m = re.search(r'<ul class="lineup__list is-%s[^"]*">(.*?)</ul>' % side, b, re.S)
            team = norm(names.get(side))
            if not m or not team:
                continue
            ul = m.group(1)
            st = re.search(r'lineup__status is-([\w-]+)', ul)
            lineup_kind = st.group(1) if st else ''
            rows: List[Dict[str, Any]] = []
            g = re.search(
                r'lineup__player-highlight-name">\s*<a[^>]*>(.*?)</a>.*?is-(confirmed|likely|expected|unconfirmed)',
                ul, re.S,
            )
            if g:
                rows.append({
                    'name': _strip(g.group(1)),
                    'status': 'plays' if g.group(2) in ('confirmed', 'likely') else 'doubtful',
                    'reason': f'starting goalie ({g.group(2)})',
                    'source': source, 'url': url,
                })
            middle = ul.find('lineup__title is-middle')
            for li in re.finditer(r'<li class="lineup__player[^"]*"[^>]*>(.*?)</li>', ul, re.S):
                item_html = li.group(1)
                a = re.search(r'<a[^>]*title="([^"]+)"', item_html)
                if not a:
                    a = re.search(r'<a[^>]*>([^<]+)</a>', item_html)
                if not a:
                    continue
                pos_m = re.search(r'lineup__pos[^"]*"[^>]*>([^<]+)<', item_html)
                pos = pos_m.group(1).strip() if pos_m else None
                inj = re.search(r'lineup__inj">([^<]+)<', item_html)
                tag = (inj.group(1).strip().lower() if inj else '')
                if tag:
                    status = _RW_STATUS.get(tag, 'doubtful')
                    reason = inj.group(1).strip()
                elif middle < 0 or li.start() < middle:
                    status, reason = 'plays', f'{lineup_kind or "expected"} line-up'
                else:
                    continue
                row: Dict[str, Any] = {
                    'name': _html.unescape(a.group(1).strip()),
                    'status': status,
                    'reason': reason,
                    'source': source,
                    'url': url,
                }
                if pos:
                    row['position'] = pos
                rows.append(row)
            if rows:
                seen, uniq = set(), []
                for r in rows:   # a starter tagged "Ques" also appears under MAY NOT PLAY
                    k = (r['name'], r['status'])
                    if k not in seen:
                        seen.add(k)
                        uniq.append(r)
                out.setdefault(team, []).extend(uniq)
    return out


def parse_rotowire_injury_json(
    data: Any,
    source: str = 'rotowire',
    url: str = '',
    team_map: Optional[Dict[str, str]] = None,
) -> Dict[str, List[Dict[str, Any]]]:
    """Parse RotoWire ``tables/injury-report.php?team=ALL&pos=ALL`` JSON arrays
    (EuroLeague, NCAA Basketball)."""
    out: Dict[str, List[Dict[str, Any]]] = {}
    if not isinstance(data, list):
        return out
    for item in data:
        if not isinstance(item, dict):
            continue
        raw_team = str(item.get('team') or '').strip()
        if not raw_team:
            continue
        mapped = (team_map or {}).get(raw_team.lower(), raw_team)
        team = norm(mapped)
        player = _html.unescape(str(item.get('player') or '').strip())
        if not team or not player:
            continue
        raw_st = str(item.get('status') or '').strip()
        st_low = raw_st.lower()
        status = _RW_STATUS.get(st_low)
        if status is None:
            status = 'out' if ('out' in st_low or 'ir' in st_low or 'susp' in st_low) else 'doubtful'
        if status == 'plays':
            continue
        injury = _strip(str(item.get('injury') or ''))
        reason = f'{raw_st} ({injury})' if injury and raw_st else (injury or raw_st or 'injury')
        row: Dict[str, Any] = {
            'name': player, 'status': status, 'reason': reason,
            'source': source, 'url': url,
        }
        if item.get('position'):
            row['position'] = str(item['position']).strip()
        out.setdefault(team, []).append(row)
    return out


def parse_sportsgambler_injuries(
    page: str,
    source: str = 'sportsgambler',
    url: str = '',
) -> Dict[str, List[Dict[str, Any]]]:
    """Parse SportsGambler ``/injuries/<sport>/`` pages (Football, Basketball, Hockey)."""
    out: Dict[str, List[Dict[str, Any]]] = {}
    if not page:
        return out
    chunks = re.split(r'<h3 class="injuries-title[^"]*"', page)[1:]
    for ch in chunks:
        tm = re.search(r'>(.*?)</h3>', ch, re.S)
        team = norm(_strip(tm.group(1))) if tm else ''
        if not team:
            continue
        rows: List[Dict[str, Any]] = []
        for row_m in re.finditer(r'class="inj-container"[^>]*>(.*?)</div>', ch, re.S):
            blk = row_m.group(1)
            pl = re.search(r'class="inj-player"[^>]*>(.*?)</span>', blk, re.S)
            if not pl:
                continue
            name = _strip(pl.group(1))
            if not name or name.lower() in ('name', 'player'):
                continue
            info_m = re.search(r'class="inj-info"[^>]*>(.*?)</span>', blk, re.S)
            pos_m = re.search(r'class="inj-position[^"]*"[^>]*>(.*?)</span>', blk, re.S)
            type_m = re.search(r'class="inj-type\s+([^"]+)"', blk)
            info = _strip(info_m.group(1)) if info_m else 'injury'
            pos = _strip(pos_m.group(1)) if pos_m else None
            tcls = (type_m.group(1).lower() if type_m else '')
            status = 'doubtful' if ('doubt' in tcls or 'question' in tcls or 'ques' in info.lower()) else 'out'
            rec: Dict[str, Any] = {
                'name': name, 'status': status, 'reason': info or 'injury',
                'source': source, 'url': url,
            }
            if pos and pos != '-':
                rec['position'] = pos
            rows.append(rec)
        if rows:
            out.setdefault(team, []).extend(rows)
    return out


def parse_cbssports_injuries(
    page: str,
    source: str = 'cbssports',
    url: str = '',
) -> Dict[str, List[Dict[str, Any]]]:
    """Parse CBS Sports ``/<league>/injuries/`` HTML tables (NBA / NHL)."""
    out: Dict[str, List[Dict[str, Any]]] = {}
    if not page:
        return out
    sections = re.split(r'<div class="TableBaseWrapper"', page)[1:]
    for sec in sections:
        tm = re.search(r'class="TeamName"[^>]*>(.*?)</span>', sec, re.S)
        raw_tm = tm.group(1) if tm else ''
        code_m = re.search(r'href="[^"]*/(nba|nhl)/teams/([A-Z0-9]+)/', raw_tm, re.I)
        mapped_name = ''
        if code_m:
            lg_code, tm_code = code_m.group(1).lower(), code_m.group(2).upper()
            mapped_name = (_CBS_NBA_TEAMS if lg_code == 'nba' else _CBS_NHL_TEAMS).get(tm_code, '')
        if mapped_name:
            team = norm(mapped_name)
        else:
            a_m = re.search(r'<a[^>]*>([^<]+)<', raw_tm, re.S)
            team = norm(_strip(a_m.group(1))) if a_m else ''
        if not team:
            continue
        rows: List[Dict[str, Any]] = []
        for tr in re.finditer(r'<tr class="TableBase-bodyTr"[^>]*>(.*?)</tr>', sec, re.S):
            tds = re.findall(r'<td[^>]*>(.*?)</td>', tr.group(1), re.S)
            if len(tds) < 4:
                continue
            long_name = re.search(r'CellPlayerName--long[^>]*>.*?<a[^>]*>([^<]+)<', tds[0], re.S)
            name = _strip(long_name.group(1)) if long_name else _strip(tds[0])
            pos = _strip(tds[1]) if len(tds) > 1 else ''
            injury = _strip(tds[3]) if len(tds) > 3 else ''
            st_txt = _strip(tds[4]) if len(tds) > 4 else ''
            if not name:
                continue
            low = st_txt.lower()
            if 'probable' in low:
                continue
            status = 'out' if ('out' in low or 'ir' in low or 'indefinitely' in low or 'expected to be out' in low) else 'doubtful'
            rec: Dict[str, Any] = {
                'name': name, 'status': status,
                'reason': f'{injury} ({st_txt[:90]})'.strip(' ()') or 'injury',
                'source': source, 'url': url,
            }
            if pos:
                rec['position'] = pos
            rows.append(rec)
        if rows:
            out.setdefault(team, []).extend(rows)
    return out


def parse_dailyfaceoff(page: str, url: str = '') -> Dict[str, List[Dict[str, Any]]]:
    out: Dict[str, List[Dict[str, Any]]] = {}
    m = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', page or '', re.S)
    if not m:
        return out
    try:
        games = ((json.loads(m.group(1)).get('props') or {}).get('pageProps') or {}).get('data') or []
    except Exception:
        return out
    for g in games:
        for side in ('home', 'away'):
            team, goalie = g.get(f'{side}TeamName'), g.get(f'{side}GoalieName')
            strength = str(g.get(f'{side}NewsStrengthName') or '').lower()
            if not team or not goalie:
                continue
            status = 'plays' if strength in ('confirmed', 'likely') else 'doubtful'
            out.setdefault(norm(team), []).append({
                'name': goalie, 'status': status, 'reason': f'starting goalie ({strength or "unconfirmed"})',
                'source': 'dailyfaceoff', 'url': url})
    return out


def parse_transfermarkt(page: str, url: str = '') -> Dict[str, List[Dict[str, Any]]]:
    out: Dict[str, List[Dict[str, Any]]] = {}
    t = re.search(r'<table class="items">(.*?)</table>\s*</div>', page or '', re.S)
    body = t.group(1) if t else (page or '')
    for row in re.finditer(r'<tr class="(?:odd|even)">(.*?)</tr>\s*(?=<tr class="(?:odd|even)">|</tbody>)', body, re.S):
        r = row.group(1)
        p = re.search(r'<td class="hauptlink">\s*<a title="([^"]+)"', r)
        c = re.search(r'<a title="([^"]+)" href="/[^"]+/startseite/verein/', r)
        inj = re.findall(r'<td class="links">(.*?)</td>', r, re.S)
        if not p or not c:
            continue
        out.setdefault(norm(_html.unescape(c.group(1))), []).append({
            'name': _html.unescape(p.group(1)), 'status': 'out',
            'reason': _strip(inj[-1]) if inj else 'injury', 'source': 'transfermarkt', 'url': url})
    return out


# ── fetchers ──────────────────────────────────────────────────────────────────

def _cached_parse(key: str, fn: Callable[[], Dict[str, Any]]) -> Dict[str, Any]:
    if key not in _parsed:
        try:
            _parsed[key] = fn() or {}
        except Exception:
            _stat(f'{key}_parse_error')
            _parsed[key] = {}
    return _parsed[key]


def _src(name: str) -> Dict[str, Any]:
    return (registry().get('sources') or {}).get(name) or {}


def rotowire_nba(day: Optional[str] = None) -> Dict[str, List[Dict[str, Any]]]:
    s = _src('rotowire_nba')
    url = s.get('url') or 'https://www.rotowire.com/basketball/nba-lineups.php'
    return _cached_parse('rotowire_nba', lambda: parse_rotowire(
        fetch_page('rotowire_nba', url, s.get('timeout', 10), day) or '', 'rotowire', url))


def rotowire_nhl(day: Optional[str] = None) -> Dict[str, List[Dict[str, Any]]]:
    s = _src('rotowire_nhl')
    url = s.get('url') or 'https://www.rotowire.com/hockey/nhl-lineups.php'
    return _cached_parse('rotowire_nhl', lambda: parse_rotowire(
        fetch_page('rotowire_nhl', url, s.get('timeout', 10), day) or '', 'rotowire', url))


def rotowire_soccer(league_code: str = 'EPL', day: Optional[str] = None) -> Dict[str, List[Dict[str, Any]]]:
    code = str(league_code or 'EPL').upper()
    key = f'rotowire_soccer_{code.lower()}'
    s = _src(key)
    url = s.get('url') or f'https://www.rotowire.com/soccer/lineups.php?league={code}'
    return _cached_parse(key, lambda: parse_rotowire(
        fetch_page(key, url, s.get('timeout', 10), day) or '', 'rotowire', url))


def rotowire_mlb(day: Optional[str] = None) -> Dict[str, List[Dict[str, Any]]]:
    s = _src('rotowire_mlb')
    url = s.get('url') or 'https://www.rotowire.com/baseball/daily-lineups.php'
    return _cached_parse('rotowire_mlb', lambda: parse_rotowire(
        fetch_page('rotowire_mlb', url, s.get('timeout', 10), day) or '', 'rotowire', url))


def rotowire_injury_json(
    key: str,
    url: str,
    referer: str,
    timeout: float = 10,
    day: Optional[str] = None,
    team_map: Optional[Dict[str, str]] = None,
) -> Dict[str, List[Dict[str, Any]]]:
    def _get():
        raw = fetch_page(key, url, timeout, day, extra_headers={'Referer': referer})
        if not raw:
            return {}
        try:
            data = json.loads(raw)
        except ValueError:
            return {}
        return parse_rotowire_injury_json(data, 'rotowire', referer, team_map=team_map)
    return _cached_parse(key, _get)


def sportsgambler_injuries(sport_key: str, url: str, timeout: float = 10, day: Optional[str] = None) -> Dict[str, List[Dict[str, Any]]]:
    key = f'sportsgambler_{sport_key}'
    return _cached_parse(key, lambda: parse_sportsgambler_injuries(
        fetch_page(key, url, timeout, day) or '', 'sportsgambler', url))


def cbssports_injuries(league_key: str, url: str, timeout: float = 10, day: Optional[str] = None) -> Dict[str, List[Dict[str, Any]]]:
    key = f'cbssports_{league_key}'
    return _cached_parse(key, lambda: parse_cbssports_injuries(
        fetch_page(key, url, timeout, day) or '', 'cbssports', url))


def dailyfaceoff_goalies(day: Optional[str] = None) -> Dict[str, List[Dict[str, Any]]]:
    s = _src('dailyfaceoff_goalies')
    url = s.get('url') or 'https://www.dailyfaceoff.com/starting-goalies'
    return _cached_parse('dailyfaceoff', lambda: parse_dailyfaceoff(
        fetch_page('dailyfaceoff', url, s.get('timeout', 10), day) or '', url))


def transfermarkt_injuries(league_code: str, day: Optional[str] = None) -> Dict[str, List[Dict[str, Any]]]:
    code = str(league_code or '').upper()
    meta = next((v for v in (registry().get('sources') or {}).values()
                 if v.get('fetcher') == 'transfermarkt_injuries' and v.get('league_code') == code), {})
    url = meta.get('url') or f'https://www.transfermarkt.com/x/verletztespieler/wettbewerb/{code}'
    return _cached_parse(f'tm_{code}', lambda: parse_transfermarkt(
        fetch_page(f'transfermarkt_{code}', url, meta.get('timeout', 10), day) or '', url))


_ESPN_STATUS = {'out': 'out', 'injured reserve': 'out', 'suspension': 'out', 'suspended': 'out',
                'doubtful': 'doubtful', 'questionable': 'doubtful', 'day-to-day': 'doubtful',
                'game time decision': 'doubtful', 'probable': 'plays', 'active': 'plays'}


def parse_espn_injuries(data: Any, url: str = '') -> Dict[str, List[Dict[str, Any]]]:
    """ESPN public ``/sports/<sport>/<league>/injuries`` JSON -> {team: rows}.
    Unknown statuses (e.g. '7-day IL', 'Out For Season') with 'out'/'il' count as out."""
    out: Dict[str, List[Dict[str, Any]]] = {}
    for t in (data or {}).get('injuries') or []:
        team = norm(t.get('displayName'))
        if not team:
            continue
        rows = []
        for i in t.get('injuries') or []:
            a = i.get('athlete') or {}
            name = a.get('displayName') or a.get('shortName')
            raw = str(i.get('status') or (i.get('type') or {}).get('description') or '').strip()
            st = _ESPN_STATUS.get(raw.lower())
            if st is None:
                low = raw.lower()
                st = 'out' if ('out' in low or ' il' in f' {low}' or 'reserve' in low) else 'doubtful'
            if not name or st == 'plays':
                continue
            pos = ((a.get('position') or {}).get('abbreviation')) or None
            rows.append({'name': name, 'status': st, 'reason': raw + (f" ({i.get('shortComment')[:120]})"
                         if i.get('shortComment') else ''), 'position': pos, 'date': i.get('date'),
                         'source': 'espn', 'url': url})
        if rows:
            out[team] = rows
    return out


def espn_injuries(path: str, timeout: float = 10, day: Optional[str] = None) -> Dict[str, List[Dict[str, Any]]]:
    url = f'https://site.api.espn.com/apis/site/v2/sports/{path}/injuries'

    def _get():
        import requests
        r = requests.get(url, timeout=min(float(timeout or 10), 10.0), headers={'User-Agent': UA})
        _stat(f'espn_http_{r.status_code}')
        return parse_espn_injuries(r.json() if r.status_code == 200 else {}, url)
    return _cached_parse(f'espn_{path}', _get)


FETCHERS: Dict[str, Callable[..., Dict[str, List[Dict[str, Any]]]]] = {
    'espn_injuries': lambda meta, day=None: espn_injuries(meta.get('path'), meta.get('timeout', 10), day),
    'rotowire_nba': lambda meta, day=None: rotowire_nba(day),
    'rotowire_nhl': lambda meta, day=None: rotowire_nhl(day),
    'rotowire_soccer': lambda meta, day=None: rotowire_soccer(meta.get('league_code', 'EPL'), day),
    'rotowire_mlb': lambda meta, day=None: rotowire_mlb(day),
    'rotowire_euroleague': lambda meta, day=None: rotowire_injury_json(
        'rotowire_euroleague',
        meta.get('url') or 'https://www.rotowire.com/euro/tables/injury-report.php?team=ALL&pos=ALL',
        'https://www.rotowire.com/euro/injury-report.php',
        meta.get('timeout', 10),
        day,
        team_map=_EUROLEAGUE_TEAMS,
    ),
    'rotowire_ncaab': lambda meta, day=None: rotowire_injury_json(
        'rotowire_ncaab',
        meta.get('url') or 'https://www.rotowire.com/cbasketball/tables/injury-report.php?team=ALL&pos=ALL',
        'https://www.rotowire.com/cbasketball/injury-report.php',
        meta.get('timeout', 10),
        day,
    ),
    'sportsgambler_injuries': lambda meta, day=None: sportsgambler_injuries(
        meta.get('sport_key', 'football'),
        meta.get('url', ''),
        meta.get('timeout', 10),
        day,
    ),
    'cbssports_injuries': lambda meta, day=None: cbssports_injuries(
        meta.get('league_key', 'nba'),
        meta.get('url', ''),
        meta.get('timeout', 10),
        day,
    ),
    'dailyfaceoff_goalies': lambda meta, day=None: dailyfaceoff_goalies(day),
    'transfermarkt_injuries': lambda meta, day=None: transfermarkt_injuries(meta.get('league_code'), day),
}


def rows_for_match(sport: str, league: Any, country: Any, home: str, away: str,
                   day: Optional[str] = None) -> Dict[str, Any]:
    """{'home': rows, 'away': rows, 'sources': [names that matched a team]} from
    every enabled non-SofaScore source for this sport/league. Never raises."""
    sp = str(sport or '').strip().lower()
    lg = str(league or '')
    res: Dict[str, Any] = {'home': [], 'away': [], 'sources': []}
    for name in sources_for(sport, league, country):
        if name == 'sofascore':
            continue
        meta = source_meta(name)
        src_sp, src_scope = source_sport_and_scope(name, meta)
        if sp and src_sp and src_sp != sp:
            continue
        try:
            table = FETCHERS[meta['fetcher']](meta, day) or {}
        except Exception:
            _stat(f'{name}_error')
            continue
        hit = False
        for side, team in (('home', home), ('away', away)):
            if not _league_scope_compatible(src_scope, sp, lg, _is_women_team(team)):
                continue
            k = match_team(team, table)
            if k:
                hit = True
                have = {surname(r['name']) for r in res[side]}
                for r in table[k]:
                    if surname(r['name']) not in have:
                        item = dict(r)
                        if src_sp:
                            item['sport'] = src_sp
                        if src_scope:
                            item['leagueScope'] = src_scope
                        res[side].append(item)
                        have.add(surname(r['name']))
        if hit:
            res['sources'].append(name)
            _stat(f'{name}_match')
    return res
