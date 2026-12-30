"""Professional zero-network pre-match squad & lineup analyzer.

Aggregates structured lineup/injury stores we already maintain:
  1. results/availability_<day>.json (confirmed XI, star/key absences, AI note)
  2. outputs/lineups_latest.json (expected XI, starting goalies, injuries)
  3. match.picklyEngine.sofascore_deep.injuries / match.injuries
  4. match.picklyEngine.home_season / away_season (7-day fixture fatigue)

Returns a bilingual (PL + EN) squad comparison report with severity score,
squad edge, and pick impact — scrubbed of all third-party data vendor names.
"""
from __future__ import annotations

import json
import os
import re
import sys
import unicodedata
from typing import Any, Dict, List, Optional, Tuple

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

_VENDOR_PAT = re.compile(
    r'\b(livesport|flashscore|sofascore|forebet|espn|thesportsdb|oddssafari|rotowire|'
    r'sportsgambler|dailyfaceoff|transfermarkt|cbs sports|cbssports|aiscore|pinnacle)\b',
    re.IGNORECASE,
)

_AVAIL_CACHE: Dict[str, Tuple[Optional[float], Dict[str, Any]]] = {}
_LINEUPS_CACHE: Dict[str, Any] = {'mtime': None, 'data': {}}
_GOALIE_SPORTS = frozenset({
    'football', 'hockey', 'handball', 'futsal', 'floorball',
    'bandy', 'water_polo', 'field_hockey',
})

_STATUS_PL = {
    'confirmed_xi': 'Potwierdzony skład',
    'expected_xi': 'Przewidywany skład',
    'injury_report': 'Raport absencji',
    'no_absences': 'Brak zgłoszonych absencji',
    'no_data': 'Brak danych kadrowych',
}
_STATUS_EN = {
    'confirmed_xi': 'Confirmed lineup',
    'expected_xi': 'Expected lineup',
    'injury_report': 'Injury report',
    'no_absences': 'No absences reported',
    'no_data': 'No squad data',
}


def _clean_text(text: Any, max_len: int = 220) -> str:
    s = ' '.join(str(text or '').split())
    if not s:
        return ''
    s = _VENDOR_PAT.sub('official report', s)
    s = re.sub(r'\bvia\s+official report\b', '', s, flags=re.IGNORECASE)
    return ' '.join(s.split())[:max_len]


def _norm(name: Any) -> str:
    s = unicodedata.normalize('NFKD', str(name or '')).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+', ' ', s).strip()


def _load_avail(day: str, root: str) -> Dict[str, Any]:
    path = os.path.join(root, 'results', f'availability_{day}.json')
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        return {}
    hit = _AVAIL_CACHE.get(path)
    if hit and hit[0] == mtime:
        return hit[1]
    try:
        data = json.load(open(path, encoding='utf-8-sig'))
        data = data if isinstance(data, dict) else {}
    except Exception:
        data = {}
    _AVAIL_CACHE[path] = (mtime, data)
    return data


def _load_lineups(root: str) -> Dict[str, Any]:
    path = os.path.join(root, 'outputs', 'lineups_latest.json')
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        return {}
    if _LINEUPS_CACHE.get('path') == path and _LINEUPS_CACHE.get('mtime') == mtime:
        return _LINEUPS_CACHE.get('data') or {}
    try:
        raw = json.load(open(path, encoding='utf-8-sig'))
        data = raw if isinstance(raw, dict) else {}
    except Exception:
        data = {}
    _LINEUPS_CACHE.update(path=path, mtime=mtime, data=data)
    return data


def _find_avail(store: Dict[str, Any], sport: str, home: str, away: str) -> Optional[Dict[str, Any]]:
    if not isinstance(store, dict):
        return None
    direct = store.get(f'{sport}|{home}|{away}')
    if isinstance(direct, dict):
        return direct
    nh, na = _norm(home), _norm(away)
    for k, rec in store.items():
        parts = str(k).split('|')
        if len(parts) != 3 or parts[0] != sport or not isinstance(rec, dict):
            continue
        if _norm(parts[1]) == nh and _norm(parts[2]) == na:
            return rec
    return None


def _lookup_lineup_rows(
    lineups_store: Dict[str, Any],
    sport: str,
    team: str,
    league: str = '',
) -> List[Dict[str, Any]]:
    if not isinstance(lineups_store, dict) or not team:
        return []
    try:
        from tools import availability_sources as avs
        _k, rows = avs.lookup_team_rows(lineups_store, sport, team, league=league)
    except Exception:
        return []
    return [r for r in rows if isinstance(r, dict) and r.get('name')]


def _num(x: Any) -> float:
    try:
        v = float(x)
        return v if v == v else 0.0
    except (TypeError, ValueError):
        return 0.0


def _build_side(
    team: str,
    side: str,
    sport: str,
    avail: Dict[str, Any],
    lineup_rows: List[Dict[str, Any]],
    deep_injuries: List[Dict[str, Any]],
    season_block: Dict[str, Any],
) -> Dict[str, Any]:
    has_goalie_role = str(sport or '').lower() in _GOALIE_SPORTS
    starters: List[str] = []
    starter_seen = set()
    goalie: Optional[Dict[str, Any]] = None

    # Confirmed XI from availability_<day>.json
    confirmed = bool(avail.get('confirmed'))
    conf_lineup = (avail.get('lineup') or {}).get(side) if isinstance(avail.get('lineup'), dict) else None
    if isinstance(conf_lineup, list):
        for p in conf_lineup:
            nm = str(p.get('name') if isinstance(p, dict) else p or '').strip()
            sig = _norm(nm)
            if nm and sig not in starter_seen:
                starter_seen.add(sig)
                starters.append(nm[:50])

    stars_out: List[Dict[str, Any]] = []
    key_out: List[Dict[str, Any]] = []
    doubtful: List[Dict[str, Any]] = []
    other_out: List[Dict[str, Any]] = []
    seen_issue = set()

    def _add_issue(name: str, importance: str, status: str, reason: str, is_goalie: bool = False) -> None:
        nm = _clean_text(name, 60)
        sig = _norm(nm)
        if not nm or sig in seen_issue:
            return
        seen_issue.add(sig)
        imp = importance if importance in ('star', 'key', 'other') else 'other'
        st = 'doubtful' if status == 'doubtful' else 'out'
        item = {
            'name': nm,
            'importance': imp,
            'status': st,
            'reason': _clean_text(reason or st, 80),
            'isGoalie': bool(is_goalie),
        }
        if st == 'doubtful':
            doubtful.append(item)
        elif imp == 'star':
            stars_out.append(item)
        elif imp == 'key':
            key_out.append(item)
        else:
            other_out.append(item)

    # 1. Availability absences
    for p in (avail.get(side) or []):
        if isinstance(p, dict) and p.get('name'):
            reason = str(p.get('reason') or p.get('status') or '')
            _add_issue(
                p['name'],
                str(p.get('importance') or 'other'),
                str(p.get('status') or 'out'),
                reason,
                is_goalie=has_goalie_role and ('goalie' in reason.lower() or 'goalkeeper' in reason.lower()),
            )

    # 2. Expected lineups & goalies from outputs/lineups_latest.json
    has_expected_xi = False
    for r in lineup_rows:
        nm = str(r.get('name') or '').strip()
        st = str(r.get('status') or '').lower()
        reason = str(r.get('reason') or st)
        pos = str(r.get('position') or '').upper()
        is_g = has_goalie_role and (pos in ('G', 'GK') or 'goalie' in reason.lower() or 'goalkeeper' in reason.lower())
        if st == 'plays':
            has_expected_xi = True
            if is_g and goalie is None:
                goalie = {'name': _clean_text(nm, 50), 'status': 'starter', 'reason': _clean_text(reason, 60)}
            sig = _norm(nm)
            if nm and sig not in starter_seen:
                starter_seen.add(sig)
                starters.append(_clean_text(nm, 50))
        elif st in ('out', 'doubtful', 'bench', 'backup'):
            if is_g and goalie is None:
                goalie = {'name': _clean_text(nm, 50), 'status': st, 'reason': _clean_text(reason, 60)}
            _add_issue(nm, 'star' if is_g else 'key', 'doubtful' if st == 'doubtful' else 'out', reason, is_goalie=is_g)

    # 3. Deep injuries embedded on match JSON
    for p in (deep_injuries or []):
        if isinstance(p, dict) and p.get('name'):
            _add_issue(p['name'], 'key', str(p.get('status') or 'out'), str(p.get('reason') or 'missing'))

    # 4. Fatigue metrics from engine season summary
    matches_7d = int(_num(season_block.get('matches_7d')))
    days_since = _num(season_block.get('days_since_last')) if season_block.get('days_since_last') is not None else None
    fatigue_pen = _num(season_block.get('fatigue_penalty'))
    fatigue_high = bool(matches_7d >= 3 or fatigue_pen >= 0.05)
    fatigue = (
        {'matches7d': matches_7d, 'daysSinceLast': round(days_since, 1) if days_since is not None else None, 'high': fatigue_high}
        if (matches_7d > 0 or days_since is not None)
        else None
    )

    # Severity score 0..10
    score = (
        len(stars_out) * 3.0
        + len(key_out) * 1.5
        + sum(1.5 if p['importance'] == 'star' else 0.75 for p in doubtful)
        + (2.5 if (goalie and goalie.get('status') in ('backup', 'out')) else 0.0)
        + (1.0 if fatigue_high else 0.0)
    )
    severity = round(min(10.0, score), 2)

    has_issues = bool(stars_out or key_out or doubtful or other_out)
    if confirmed and starters:
        st_code = 'confirmed_xi'
    elif has_expected_xi and starters:
        st_code = 'expected_xi'
    elif has_issues:
        st_code = 'injury_report'
    elif avail and not avail.get('unknown'):
        st_code = 'no_absences'
    else:
        st_code = 'no_data'

    return {
        'team': team,
        'status': st_code,
        'statusLabelPl': _STATUS_PL[st_code],
        'statusLabelEn': _STATUS_EN[st_code],
        'starters': starters[:11],
        'goalie': goalie,
        'starsOut': stars_out[:5],
        'keyOut': key_out[:6],
        'doubtful': doubtful[:5],
        'otherOut': other_out[:4],
        'fatigue': fatigue,
        'severityScore': severity,
    }


def analyze_squads(
    match: Dict[str, Any],
    day: str,
    sport: str,
    home: str,
    away: str,
    pick_side: Optional[str] = None,
    *,
    root: str = ROOT,
    avail_store: Optional[Dict[str, Any]] = None,
    lineups_teams: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Build structured home/away squad analysis with severity, edge, and pick impact."""
    sp = str(sport or 'football').lower()
    d = str(day or '')[:10]
    a_store = avail_store if isinstance(avail_store, dict) else (_load_avail(d, root) if d else {})
    l_teams = lineups_teams if isinstance(lineups_teams, dict) else _load_lineups(root)

    avail = _find_avail(a_store, sp, home, away) or {}
    pe = match.get('picklyEngine') if isinstance(match.get('picklyEngine'), dict) else (
        match.get('pickly_engine') if isinstance(match.get('pickly_engine'), dict) else {}
    )
    deep_inj = (pe.get('sofascore_deep') or {}).get('injuries') if isinstance(pe.get('sofascore_deep'), dict) else None
    if not isinstance(deep_inj, dict):
        deep_inj = match.get('injuries') if isinstance(match.get('injuries'), dict) else {}

    h_season = pe.get('home_season') if isinstance(pe.get('home_season'), dict) else {}
    a_season = pe.get('away_season') if isinstance(pe.get('away_season'), dict) else {}

    league = str(match.get('league') or '')
    home_rep = _build_side(
        home, 'home', sp, avail, _lookup_lineup_rows(l_teams, sp, home, league=league),
        deep_inj.get('home') if isinstance(deep_inj.get('home'), list) else [], h_season,
    )
    away_rep = _build_side(
        away, 'away', sp, avail, _lookup_lineup_rows(l_teams, sp, away, league=league),
        deep_inj.get('away') if isinstance(deep_inj.get('away'), list) else [], a_season,
    )

    has_data = bool(
        home_rep['status'] != 'no_data'
        or away_rep['status'] != 'no_data'
        or (home_rep['fatigue'] and home_rep['fatigue'].get('high'))
        or (away_rep['fatigue'] and away_rep['fatigue'].get('high'))
    )

    diff = away_rep['severityScore'] - home_rep['severityScore']
    if not has_data:
        edge_side = 'unknown'
    elif diff >= 1.5:
        edge_side = 'home'
    elif diff <= -1.5:
        edge_side = 'away'
    else:
        edge_side = 'even'

    if pick_side not in ('home', 'away') or edge_side == 'unknown':
        pick_impact = 'unknown'
    elif edge_side == 'even':
        pick_impact = 'neutral'
    elif edge_side == pick_side:
        pick_impact = 'supports_pick'
    else:
        pick_impact = 'weakens_pick'

    def _top_missing(rep: Dict[str, Any]) -> str:
        items = (rep['starsOut'] + rep['keyOut'] + rep['doubtful'])[:2]
        return ', '.join(f"{p['name']} ({p['reason']})" for p in items)

    if not has_data:
        summary_pl = 'Brak jeszcze potwierdzonych raportów kadrowych dla tego spotkania.'
        summary_en = 'No confirmed squad or injury reports available yet for this fixture.'
    elif edge_side == 'home':
        miss = _top_missing(away_rep)
        summary_pl = f"Przewaga kadrowa: {home}" + (f" ({away} bez: {miss})." if miss else f" (wyższe obciążenie rywala).")
        summary_en = f"Squad edge: {home}" + (f" ({away} missing: {miss})." if miss else " (higher opponent fatigue).")
    elif edge_side == 'away':
        miss = _top_missing(home_rep)
        summary_pl = f"Przewaga kadrowa: {away}" + (f" ({home} bez: {miss})." if miss else " (wyższe obciążenie rywala).")
        summary_en = f"Squad edge: {away}" + (f" ({home} missing: {miss})." if miss else " (higher opponent fatigue).")
    else:
        summary_pl = 'Równowaga kadrowa — brak istotnej przewagi po stronie absencji.'
        summary_en = 'Balanced squads — no material net absence edge detected.'

    return {
        'hasData': has_data,
        'home': home_rep,
        'away': away_rep,
        'edgeSide': edge_side,
        'pickImpact': pick_impact,
        'summaryPl': _clean_text(summary_pl),
        'summaryEn': _clean_text(summary_en),
    }
