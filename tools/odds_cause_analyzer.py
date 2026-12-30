"""Odds movement & cause intelligence across BOTH drops and rises.

Reads already-collected snapshots (engine / lookahead / fan / top / live),
dropping-odds archives, and TOP live checks, extracts Warsaw-time checkpoints
(Open -> 08:00 -> 15:00 -> Current), and diagnoses WHY a price moved using a
4-layer zero-cost pipeline with strict anti-hallucination validation:

  Layer 1: Structured lineups & injury stores (availability_<day>.json,
           outputs/lineups_latest.json, match picklyEngine.sofascore_deep).
  Layer 2: Schedule congestion / fatigue & cup rotation metadata.
  Layer 3: Budgeted grounded web search (Tavily/Brave) + free Groq synthesis
           requiring cited returned URLs for any news claim.
  Layer 4: Honest fallback (sharp_money / market_unknown) when unconfirmed.

Public summaries and signals are scrubbed of third-party data provider names.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import odds_movement as om  # noqa: E402
from h2h_summary import _norm as _h2h_norm  # noqa: E402

WARSAW_TZ = ZoneInfo('Europe/Warsaw')

CAUSE_LABELS: Dict[str, str] = {
    'lineup_injury': 'Lineup / Injury News',
    'confirmed_xi': 'Confirmed Lineup / Goalie',
    'fatigue_schedule': 'Fixture Fatigue / Schedule',
    'cup_rotation': 'Cup / Rotation Risk',
    'motivation_context': 'Table / Motivation Context',
    'weather_pitch': 'Weather / Conditions',
    'coach_offfield': 'Coach / Off-Field News',
    'sharp_money': 'Sharp Market Move',
    'market_unknown': 'Unconfirmed Market Move',
}

NEWS_CATEGORIES = {
    'lineup_injury',
    'confirmed_xi',
    'fatigue_schedule',
    'cup_rotation',
    'motivation_context',
    'weather_pitch',
    'coach_offfield',
}

ALL_CATEGORIES = NEWS_CATEGORIES | {'sharp_money', 'market_unknown'}
_GOALIE_SPORTS = frozenset({
    'football', 'hockey', 'handball', 'futsal', 'floorball',
    'bandy', 'water_polo', 'field_hockey',
})

_PROVIDER_PAT = re.compile(
    r'\b(livesport|flashscore|sofascore|forebet|espn|thesportsdb|oddssafari|rotowire|'
    r'sportsgambler|dailyfaceoff|transfermarkt|cbs sports|cbssports|aiscore|pinnacle)\b',
    re.IGNORECASE,
)

_SEARCH_PROMPT = """You classify WHY betting odds moved using ONLY the web results below.
Match: {home} vs {away} ({sport}, {league}), {day}.
Market move: {side} odds moved {open_odds:.2f} -> {current_odds:.2f} ({change_pct:+.1f}%, {direction_word}).
Allowed categories:
- lineup_injury: injury, suspension, illness, or missing key player/star
- confirmed_xi: confirmed starting lineup or starting goalie announcement
- fatigue_schedule: congested schedule, back-to-back games, travel fatigue
- cup_rotation: coach rotating squad / resting starters for cup or fixture priority
- motivation_context: standings pressure, title/relegation race, dead rubber
- weather_pitch: weather, pitch, snow, rain, or surface conditions
- coach_offfield: coach change, club turmoil, off-field news
- sharp_money: no news catalyst found; move appears purely market-driven
- market_unknown: results do not explain the odds move

Rules:
- Every news claim MUST cite at least one exact url from RESULTS.
- Do NOT mention betting sites, data vendors, or scraper names.
- Summary must be 1-2 short factual English sentences (max 220 chars).
- If results do not explain this specific match's odds move, return category "market_unknown" and empty urls.

Answer ONLY valid JSON:
{{"category":"...","confidence":"high|medium|low","summary":"...","urls":["..."]}}

RESULTS:
{results}"""


def _sanitize_public_text(text: Any, max_len: int = 240) -> str:
    s = ' '.join(str(text or '').split())
    if not s:
        return ''
    s = _PROVIDER_PAT.sub('official report', s)
    s = re.sub(r'\bvia\s+official report\b', '', s, flags=re.IGNORECASE)
    s = ' '.join(s.split()).strip(' .,-:;')
    if s and not s.endswith('.'):
        s += '.'
    return s[:max_len]


def _parse_iso(ts: Any) -> Optional[datetime]:
    raw = str(ts or '').strip()
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(raw.replace('Z', '+00:00'))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _num(x: Any) -> Optional[float]:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if v == v else None


def _thin_trajectory(pts: List[Dict[str, Any]], col: str, max_points: int = 8) -> List[Dict[str, Any]]:
    valid = [
        {'ts': str(p.get('ts') or ''), 'price': round(float(p[col]), 3)}
        for p in pts
        if (_num(p.get(col)) or 0) > 1.0
    ]
    if len(valid) <= max_points:
        return valid
    step = (len(valid) - 1) / float(max_points - 1)
    idxs = sorted({min(len(valid) - 1, round(i * step)) for i in range(max_points)})
    return [valid[i] for i in idxs]


def _closest_checkpoint(
    pts: List[Dict[str, Any]],
    col: str,
    target_hour: float,
    min_hour: float,
    max_hour: float,
    tz: ZoneInfo,
) -> Optional[float]:
    best_dist: Optional[float] = None
    best_price: Optional[float] = None
    for p in pts:
        price = _num(p.get(col))
        if not price or price <= 1.0:
            continue
        dt = _parse_iso(p.get('ts'))
        if dt is None:
            continue
        local = dt.astimezone(tz)
        h = local.hour + local.minute / 60.0
        if h < min_hour or h > max_hour:
            continue
        dist = abs(h - target_hour)
        if best_dist is None or dist < best_dist:
            best_dist = dist
            best_price = round(price, 3)
    return best_price


def _velocity_tag(change_pct: float, m2a_pct: Optional[float]) -> str:
    if change_pct <= -10.0 or (m2a_pct is not None and m2a_pct <= -7.0):
        return 'sharp_steam'
    if change_pct >= 10.0 or (m2a_pct is not None and m2a_pct >= 7.0):
        return 'sharp_drift'
    if change_pct < 0:
        return 'steady_drop'
    if change_pct > 0:
        return 'steady_rise'
    return 'flat'


def extract_checkpoints(
    pts: List[Dict[str, Any]],
    col: str,
    min_pct: float = 5.0,
    tz_name: str = 'Europe/Warsaw',
) -> Optional[Dict[str, Any]]:
    """Compute Open -> 08:00 -> 15:00 -> Current checkpoints for one outcome."""
    valid = [p for p in (pts or []) if (_num(p.get(col)) or 0) > 1.0]
    if len(valid) < 2:
        return None
    valid.sort(key=lambda r: str(r.get('ts') or ''))
    open_odds = round(float(valid[0][col]), 3)
    curr_odds = round(float(valid[-1][col]), 3)
    change_pct = round((curr_odds - open_odds) / open_odds * 100.0, 1)
    direction = 'down' if change_pct <= -min_pct else ('up' if change_pct >= min_pct else 'flat')
    tz = ZoneInfo(tz_name)
    morning_odds = _closest_checkpoint(valid, col, 8.0, 5.0, 10.5, tz)
    afternoon_odds = _closest_checkpoint(valid, col, 15.0, 13.0, 17.5, tz)
    m2a_pct = None
    if morning_odds and afternoon_odds and morning_odds > 1.0:
        m2a_pct = round((afternoon_odds - morning_odds) / morning_odds * 100.0, 1)
    return {
        'side': col,
        'openOdds': open_odds,
        'morningOdds': morning_odds,
        'afternoonOdds': afternoon_odds,
        'currentOdds': curr_odds,
        'changePct': change_pct,
        'morningToAfternoonPct': m2a_pct,
        'direction': direction,
        'velocity': _velocity_tag(change_pct, m2a_pct),
        'firstTs': str(valid[0].get('ts') or '') or None,
        'lastTs': str(valid[-1].get('ts') or '') or None,
        'snapshots': len(valid),
        'trajectory': _thin_trajectory(valid, col),
    }


def _read_json(path: str) -> Any:
    try:
        with open(path, encoding='utf-8-sig') as fh:
            return json.load(fh)
    except Exception:
        return None


def _load_match_meta(day: str, root: str) -> Dict[Tuple[str, str, str], Dict[str, Any]]:
    meta: Dict[Tuple[str, str, str], Dict[str, Any]] = {}
    res_dir = os.path.join(root, 'results')
    for suffix in ('_forebet.json', '_pickly.json'):
        prefix = f'matches_{day}_'
        for path in sorted(glob.glob(os.path.join(res_dir, f'{prefix}*{suffix}'))):
            base = os.path.basename(path)
            sport = base[len(prefix):-len(suffix)]
            raw = _read_json(path)
            rows = raw.get('matches') if isinstance(raw, dict) else raw
            for m in rows if isinstance(rows, list) else []:
                if not isinstance(m, dict):
                    continue
                h = str(m.get('homeTeam') or '')
                a = str(m.get('awayTeam') or '')
                nh, na = _h2h_norm(h), _h2h_norm(a)
                if not nh or not na:
                    continue
                key = (sport, nh, na)
                if key in meta:
                    continue
                meta[key] = {
                    'sport': sport,
                    'homeTeam': h,
                    'awayTeam': a,
                    'league': m.get('league') or '',
                    'matchTime': m.get('time') or '',
                    'kickoffUtc': m.get('kickoffUtc'),
                    'predictionGrade': m.get('predictionGrade') or '',
                    'qualifies': bool(m.get('qualifies')),
                    'competitionType': m.get('competitionType') or '',
                    'picklyEngine': m.get('picklyEngine') if isinstance(m.get('picklyEngine'), dict) else {},
                }
    return meta


def _find_meta(
    meta: Dict[Tuple[str, str, str], Dict[str, Any]],
    sport: str,
    home: str,
    away: str,
) -> Dict[str, Any]:
    nh, na = _h2h_norm(home), _h2h_norm(away)
    hit = meta.get((sport, nh, na))
    if hit:
        return hit
    rev = meta.get((sport, na, nh))
    if rev:
        return rev
    for (sp, rh, ra), val in meta.items():
        if sp != sport:
            continue
        if (rh == nh or rh in nh or nh in rh) and (ra == na or ra in na or na in ra):
            return val
    return {}


def _load_top_keys(day: str, root: str) -> set:
    keys = set()
    for t in om._load_top_day(day, root):
        h, _, a = str(t.get('match') or '').partition(' vs ')
        sp = str(t.get('sport') or '')
        if sp and h and a:
            keys.add((sp, _h2h_norm(h), _h2h_norm(a)))
    return keys


def collect_movers(day: str, root: str = ROOT, min_pct: float = 5.0) -> List[Dict[str, Any]]:
    """Collect significant drops AND rises across snapshots, dropping-odds archive, and top_live."""
    index = om.build_index(day, root)
    meta = _load_match_meta(day, root)
    top_keys = _load_top_keys(day, root)
    movers: Dict[Tuple[str, str, str], Dict[str, Any]] = {}

    def _upsert(rec: Dict[str, Any]) -> None:
        key = (rec['sport'], _h2h_norm(rec['homeTeam']), _h2h_norm(rec['awayTeam']))
        if not key[1] or not key[2]:
            return
        prev = movers.get(key)
        if prev is None or abs(rec['changePct']) > abs(prev['changePct']):
            movers[key] = rec

    # 1. Own multi-timestamp snapshots (captures BOTH drops and rises!)
    for k, pts in (index.get('snaps') or {}).items():
        sport, _, match_str = str(k).partition('|')
        home, _, away = match_str.partition(' vs ')
        if not sport or not home or not away:
            continue
        by_side: Dict[str, Dict[str, Any]] = {}
        for col in ('home', 'away', 'draw'):
            cp = extract_checkpoints(pts, col, min_pct=min_pct)
            if cp and cp['direction'] != 'flat':
                by_side[col] = cp
        if not by_side:
            continue
        best = max(by_side.values(), key=lambda c: abs(c['changePct']))
        other_col = 'away' if best['side'] == 'home' else ('home' if best['side'] == 'away' else None)
        other = by_side.get(other_col) if other_col else None
        m_info = _find_meta(meta, sport, home, away)
        key = (sport, _h2h_norm(home), _h2h_norm(away))
        _upsert({
            'sport': sport,
            'homeTeam': home,
            'awayTeam': away,
            'match': f'{home} vs {away}',
            'league': m_info.get('league') or '',
            'eventDate': day,
            'eventTime': m_info.get('matchTime') or '',
            'kickoffUtc': m_info.get('kickoffUtc'),
            'predictionGrade': m_info.get('predictionGrade') or '',
            'qualifies': bool(m_info.get('qualifies')),
            'isTopPick': key in top_keys,
            'competitionType': m_info.get('competitionType') or '',
            'source': 'snapshots',
            **best,
            'otherSide': {
                'side': other['side'],
                'openOdds': other['openOdds'],
                'currentOdds': other['currentOdds'],
                'changePct': other['changePct'],
                'direction': other['direction'],
            } if other else None,
        })

    # 2. Dropping-odds archive (fills gaps where snapshots had <2 points)
    outcome_to_col = {'1': 'home', '2': 'away', 'X': 'draw'}
    for sport, rows in (index.get('drop') or {}).items():
        for r in rows or []:
            home = str(r.get('home') or '')
            away = str(r.get('away') or '')
            outs = r.get('outcomes') or {}
            best_mv = None
            for out_code, mv in outs.items():
                col = outcome_to_col.get(out_code)
                pct = _num((mv or {}).get('changePct'))
                if not col or pct is None or abs(pct) < min_pct:
                    continue
                if best_mv is None or abs(pct) > abs(best_mv[1]['changePct']):
                    best_mv = (col, mv)
            if not best_mv:
                continue
            col, mv = best_mv
            pct = float(mv['changePct'])
            direction = 'down' if pct < 0 else 'up'
            m_info = _find_meta(meta, sport, home, away)
            key = (sport, _h2h_norm(home), _h2h_norm(away))
            _upsert({
                'sport': sport,
                'homeTeam': home,
                'awayTeam': away,
                'match': f'{home} vs {away}',
                'league': m_info.get('league') or '',
                'eventDate': day,
                'eventTime': m_info.get('matchTime') or '',
                'kickoffUtc': m_info.get('kickoffUtc'),
                'predictionGrade': m_info.get('predictionGrade') or '',
                'qualifies': bool(m_info.get('qualifies')),
                'isTopPick': key in top_keys,
                'competitionType': m_info.get('competitionType') or '',
                'source': 'archive',
                'side': col,
                'openOdds': mv.get('opening'),
                'morningOdds': None,
                'afternoonOdds': None,
                'currentOdds': mv.get('current'),
                'changePct': pct,
                'morningToAfternoonPct': None,
                'direction': direction,
                'velocity': _velocity_tag(pct, None),
                'firstTs': mv.get('since'),
                'lastTs': mv.get('since'),
                'snapshots': 2,
                'trajectory': [
                    {'ts': str(mv.get('since') or ''), 'price': mv.get('opening')},
                    {'ts': str(mv.get('since') or ''), 'price': mv.get('current')},
                ],
                'otherSide': None,
            })

    # 3. TOP live checks
    top_map = {f"{t.get('sport')}|{t.get('match')}": t for t in om._load_top_day(day, root)}
    for k, rec in (index.get('live') or {}).items():
        checks = [c for c in (rec or {}).get('checks') or [] if (_num(c.get('best')) or 0) > 1.0]
        if len(checks) < 2:
            continue
        sport, _, match_str = str(k).partition('|')
        home, _, away = match_str.partition(' vs ')
        t_row = top_map.get(k) or {}
        side = om.side_of_pick(t_row.get('pick'), home, away) or 'home'
        pts = [{'ts': c.get('at'), side: c['best']} for c in checks]
        cp = extract_checkpoints(pts, side, min_pct=min_pct)
        if not cp or cp['direction'] == 'flat':
            continue
        m_info = _find_meta(meta, sport, home, away)
        key = (sport, _h2h_norm(home), _h2h_norm(away))
        _upsert({
            'sport': sport,
            'homeTeam': home,
            'awayTeam': away,
            'match': f'{home} vs {away}',
            'league': m_info.get('league') or t_row.get('league') or '',
            'eventDate': day,
            'eventTime': m_info.get('matchTime') or t_row.get('time') or '',
            'kickoffUtc': m_info.get('kickoffUtc') or t_row.get('kickoffUtc'),
            'predictionGrade': m_info.get('predictionGrade') or t_row.get('grade') or '',
            'qualifies': True,
            'isTopPick': key in top_keys or bool(t_row),
            'competitionType': m_info.get('competitionType') or '',
            'source': 'top_live',
            **cp,
            'otherSide': None,
        })

    out = list(movers.values())
    out.sort(key=lambda r: (
        0 if (r.get('isTopPick') or r.get('predictionGrade') in ('A', 'B')) else 1,
        -abs(float(r.get('changePct') or 0)),
        str(r.get('match') or ''),
    ))
    return out


def _drifting_sides(mover: Dict[str, Any]) -> List[str]:
    """Which team(s) are weakened by the market move."""
    side = mover.get('side')
    direction = mover.get('direction')
    if side == 'home':
        return ['away'] if direction == 'down' else ['home']
    if side == 'away':
        return ['home'] if direction == 'down' else ['away']
    return ['home', 'away']


def _find_avail_record(avail_store: Dict[str, Any], sport: str, home: str, away: str) -> Optional[Dict[str, Any]]:
    if not isinstance(avail_store, dict):
        return None
    direct = avail_store.get(f'{sport}|{home}|{away}')
    if isinstance(direct, dict):
        return direct
    nh, na = _h2h_norm(home), _h2h_norm(away)
    for k, rec in avail_store.items():
        parts = str(k).split('|')
        if len(parts) != 3 or parts[0] != sport or not isinstance(rec, dict):
            continue
        if _h2h_norm(parts[1]) == nh and _h2h_norm(parts[2]) == na:
            return rec
    return None


def _lookup_lineup_absences(
    lineups_store: Dict[str, Any],
    sport: str,
    team: str,
    league: str = '',
) -> List[Dict[str, Any]]:
    if not isinstance(lineups_store, dict) or not team:
        return []
    try:
        from tools import availability_sources as avs
        _key, rows = avs.lookup_team_rows(lineups_store, sport, team, league=league)
    except Exception:
        return []
    has_goalie_role = str(sport or '').lower() in _GOALIE_SPORTS
    out = []
    for p in rows:
        if not isinstance(p, dict) or not p.get('name'):
            continue
        st = str(p.get('status') or '').lower()
        if st in ('out', 'doubtful', 'bench', 'backup'):
            reason = str(p.get('reason') or st)
            is_goalie = has_goalie_role and (
                'goalie' in reason.lower()
                or 'goalkeeper' in reason.lower()
                or str(p.get('position') or '').upper() in ('G', 'GK')
            )
            out.append({
                'name': str(p['name'])[:60],
                'importance': 'star' if is_goalie else 'key',
                'status': 'doubtful' if st == 'doubtful' else 'out',
                'reason': reason[:80],
                'isGoalie': is_goalie,
            })
    return out


def _build_cause(
    category: str,
    confidence: str,
    summary: str,
    signals: Optional[List[str]] = None,
    checked_at: Optional[str] = None,
) -> Dict[str, Any]:
    cat = category if category in ALL_CATEGORIES else 'market_unknown'
    return {
        'category': cat,
        'label': CAUSE_LABELS[cat],
        'confidence': confidence if confidence in ('high', 'medium', 'low') else 'low',
        'summary': _sanitize_public_text(summary),
        'signals': [_sanitize_public_text(s, max_len=120).rstrip('.') for s in (signals or []) if s][:4],
        'checkedAt': checked_at or datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
    }


def _parse_search_cause(txt: Optional[str], allowed_urls: List[str]) -> Optional[Dict[str, Any]]:
    if not txt or not allowed_urls:
        return None
    hit = re.search(r'\{.*\}', txt, re.S)
    if not hit:
        return None
    try:
        d = json.loads(hit.group(0))
    except Exception:
        return None
    cat = str(d.get('category') or '').strip()
    summary = str(d.get('summary') or '').strip()
    if cat not in ALL_CATEGORIES or not summary:
        return None
    cited = [u for u in (d.get('urls') or []) if isinstance(u, str) and u in set(allowed_urls)]
    if cat in NEWS_CATEGORIES and not cited:
        return None
    if cat == 'market_unknown':
        return None
    conf = str(d.get('confidence') or 'medium').lower()
    if conf not in ('high', 'medium', 'low'):
        conf = 'medium'
    return _build_cause(cat, conf, summary, signals=['Verified pre-match news' if cited else 'Market repricing'])


def diagnose_mover(
    mover: Dict[str, Any],
    avail_store: Dict[str, Any],
    lineups_teams: Dict[str, Any],
    match_meta: Dict[str, Any],
    day: str,
    *,
    use_search: bool = False,
    search_fn: Optional[Callable[..., Tuple[List[Dict[str, str]], Optional[str]]]] = None,
    chat_fn: Optional[Callable[[str], Optional[str]]] = None,
    search_counter: Optional[Dict[str, int]] = None,
    max_search: int = 25,
) -> Dict[str, Any]:
    """Run 4-layer diagnosis to explain a drop or rise without hallucination."""
    sport = str(mover.get('sport') or '')
    home = str(mover.get('homeTeam') or '')
    away = str(mover.get('awayTeam') or '')
    change_pct = float(mover.get('changePct') or 0.0)
    direction = str(mover.get('direction') or 'flat')
    drifting = _drifting_sides(mover)
    now_iso = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')

    # ── Layer 1: Structured lineups & injuries (zero API cost) ──
    avail = _find_avail_record(avail_store, sport, home, away) or {}
    confirmed = bool(avail.get('confirmed'))
    pe = (match_meta.get('picklyEngine') or {}) if isinstance(match_meta, dict) else {}
    ss_inj = ((pe.get('sofascore_deep') or {}).get('injuries') or {}) if isinstance(pe, dict) else {}

    has_goalie_role = sport.lower() in _GOALIE_SPORTS
    league = str(mover.get('league') or (match_meta.get('league') if isinstance(match_meta, dict) else '') or '')
    side_absences: Dict[str, List[Dict[str, Any]]] = {'home': [], 'away': []}
    for s, team in (('home', home), ('away', away)):
        rows: List[Dict[str, Any]] = []
        seen = set()
        for p in (avail.get(s) or []):
            if isinstance(p, dict) and p.get('name'):
                nm = str(p['name']).strip()
                sig = nm.lower()
                if sig not in seen:
                    seen.add(sig)
                    r_txt = str(p.get('reason') or p.get('status') or 'out')[:80]
                    rows.append({
                        'name': nm[:60],
                        'importance': p.get('importance') or 'other',
                        'status': p.get('status') or 'out',
                        'reason': r_txt,
                        'isGoalie': has_goalie_role and ('goalie' in r_txt.lower() or 'goalkeeper' in r_txt.lower()),
                    })
        for p in _lookup_lineup_absences(lineups_teams, sport, team, league=league):
            sig = p['name'].lower()
            if sig not in seen:
                seen.add(sig)
                rows.append(p)
        if isinstance(ss_inj, dict):
            for p in (ss_inj.get(s) or []):
                if isinstance(p, dict) and p.get('name'):
                    nm = str(p['name']).strip()
                    sig = nm.lower()
                    if sig not in seen:
                        seen.add(sig)
                        rows.append({
                            'name': nm[:60],
                            'importance': 'key',
                            'status': 'out',
                            'reason': str(p.get('reason') or 'missing')[:80],
                            'isGoalie': False,
                        })
        side_absences[s] = rows

    def _score_abs(ps: List[Dict[str, Any]]) -> Tuple[int, int, bool]:
        stars = sum(1 for p in ps if p.get('importance') == 'star')
        keys = sum(1 for p in ps if p.get('importance') == 'key')
        goalie = any(bool(p.get('isGoalie')) for p in ps)
        return stars, keys, goalie

    for s in drifting:
        ps = side_absences.get(s) or []
        team = home if s == 'home' else away
        stars, keys, has_goalie = _score_abs(ps)
        if stars >= 1 or keys >= 2 or has_goalie:
            notable = [p for p in ps if p.get('importance') in ('star', 'key')][:3]
            names_txt = ', '.join(f"{p['name']} ({p['reason']})" for p in notable)
            cat = 'confirmed_xi' if (confirmed or has_goalie) else 'lineup_injury'
            move_verb = 'shortened' if direction == 'down' else 'drifted'
            fav_team = away if s == 'home' else home
            extra = f" — price {move_verb} against {team}" if mover.get('side') != 'draw' else ''
            summary = f"{team} missing {names_txt}{extra}"
            if mover.get('side') != 'draw' and direction == 'down':
                summary = f"{team} missing {names_txt} — backing shifted toward {fav_team}"
            signals = [f"{len(notable)} notable absence{'s' if len(notable) != 1 else ''} for {team}"]
            if confirmed:
                signals.append('Confirmed lineup available')
            return _build_cause(cat, 'high', summary, signals=signals, checked_at=now_iso)

    for s in drifting:
        ps = [p for p in (side_absences.get(s) or []) if p.get('importance') in ('star', 'key')]
        if len(ps) == 1:
            team = home if s == 'home' else away
            p = ps[0]
            return _build_cause(
                'lineup_injury',
                'medium',
                f"{team} lists {p['name']} as {p['status']} ({p['reason']})",
                signals=[f"Single key absence reported for {team}"],
                checked_at=now_iso,
            )

    # ── Layer 2: Schedule fatigue & cup rotation (zero API cost) ──
    comp_type = str(pe.get('competition_type') or mover.get('competitionType') or '').lower()
    for s in drifting:
        se = pe.get(f'{s}_season') if isinstance(pe.get(f'{s}_season'), dict) else {}
        team = home if s == 'home' else away
        matches_7d = int(_num(se.get('matches_7d')) or 0)
        fatigue_pen = float(_num(se.get('fatigue_penalty')) or 0.0)
        if matches_7d >= 3 or fatigue_pen >= 0.05:
            return _build_cause(
                'fatigue_schedule',
                'medium',
                f"{team} facing a congested schedule ({matches_7d} games in 7 days)",
                signals=[f"Elevated fatigue load for {team}"],
                checked_at=now_iso,
            )
    if comp_type in ('domestic_cup', 'local_cup', 'friendly') and abs(change_pct) >= 10.0:
        comp_lbl = comp_type.replace('_', ' ')
        return _build_cause(
            'cup_rotation',
            'medium',
            f"Large {comp_lbl} move ({change_pct:+.1f}%) consistent with possible squad rotation",
            signals=[f"Competition type: {comp_lbl}"],
            checked_at=now_iso,
        )

    # ── Layer 3: Budgeted grounded web search + free Groq synthesis ──
    used_searches = (search_counter or {}).get('used', 0)
    if use_search and abs(change_pct) >= 8.0 and used_searches < max_search:
        if search_fn is None:
            from tools import web_search as _ws
            search_fn = _ws.search
        if chat_fn is None:
            try:
                import groq_client
                chat_fn = lambda p: groq_client.chat(p, max_tokens=260, log=lambda *_: None)
            except Exception:
                chat_fn = None
        if chat_fn is not None:
            q_override = (
                f'"{home}" "{away}" {sport} injury OR lineup OR squad OR rested OR coach OR suspension OR odds {day}'
            )
            try:
                results, _prov = search_fn(
                    f'cause|{sport}|{home}|{away}',
                    sport, home, away, day,
                    tier='ab',
                    query_override=q_override,
                )
            except Exception:
                results = []
            if search_counter is not None and results is not None:
                search_counter['used'] = used_searches + 1
            if results:
                body = '\n'.join(
                    f"- url: {r.get('url')}\n  title: {r.get('title')}\n  text: {r.get('snippet')}"
                    for r in results[:5]
                )
                direction_word = 'drop' if direction == 'down' else 'rise'
                prompt = _SEARCH_PROMPT.format(
                    home=home, away=away, sport=sport,
                    league=mover.get('league') or '',
                    day=day, side=mover.get('side') or 'home',
                    open_odds=float(mover.get('openOdds') or 0.0),
                    current_odds=float(mover.get('currentOdds') or 0.0),
                    change_pct=change_pct,
                    direction_word=direction_word,
                    results=body,
                )
                try:
                    reply = chat_fn(prompt)
                except Exception:
                    reply = None
                parsed = _parse_search_cause(reply, [r.get('url', '') for r in results if r.get('url')])
                if parsed:
                    return parsed

    # ── Layer 4: Honest market fallback ──
    direction_word = 'drop' if direction == 'down' else 'rise'
    if abs(change_pct) >= 10.0:
        return _build_cause(
            'sharp_money',
            'medium',
            f"Sharp {direction_word} ({change_pct:+.1f}%) with no confirmed injury or lineup news — consistent with sharp market repricing",
            signals=[f"Velocity: {mover.get('velocity') or direction_word}"],
            checked_at=now_iso,
        )
    return _build_cause(
        'market_unknown',
        'low',
        f"Line moved {change_pct:+.1f}% with no verified public catalyst yet",
        signals=['Monitoring pre-match lineups and news'],
        checked_at=now_iso,
    )


def summarize_movers(movers: List[Dict[str, Any]]) -> Dict[str, Any]:
    by_cat: Dict[str, int] = {}
    drops = 0
    rises = 0
    with_cause = 0
    for m in movers:
        if m.get('direction') == 'down':
            drops += 1
        elif m.get('direction') == 'up':
            rises += 1
        cat = str(((m.get('cause') or {}).get('category')) or 'market_unknown')
        by_cat[cat] = by_cat.get(cat, 0) + 1
        if cat not in ('market_unknown',):
            with_cause += 1
    return {
        'total': len(movers),
        'drops': drops,
        'rises': rises,
        'withCause': with_cause,
        'byCategory': by_cat,
    }


def analyze_day(
    day: str,
    root: str = ROOT,
    *,
    min_pct: float = 5.0,
    use_search: bool = False,
    max_search: int = 25,
    output_path: Optional[str] = None,
    write_file: bool = True,
) -> Dict[str, Any]:
    movers = collect_movers(day, root=root, min_pct=min_pct)
    meta = _load_match_meta(day, root)
    avail_store = _read_json(os.path.join(root, 'results', f'availability_{day}.json')) or {}
    lineups_raw = _read_json(os.path.join(root, 'outputs', 'lineups_latest.json')) or {}
    lineups_teams = lineups_raw if isinstance(lineups_raw, dict) else {}

    search_counter = {'used': 0}
    out_movers: Dict[str, Dict[str, Any]] = {}
    for mv in movers:
        m_info = _find_meta(meta, mv['sport'], mv['homeTeam'], mv['awayTeam'])
        mv['cause'] = diagnose_mover(
            mv,
            avail_store=avail_store,
            lineups_teams=lineups_teams,
            match_meta=m_info,
            day=day,
            use_search=use_search,
            search_counter=search_counter,
            max_search=max_search,
        )
        out_movers[f"{mv['sport']}|{mv['match']}"] = mv

    payload = {
        'date': day,
        'generatedAt': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'minPct': min_pct,
        'searchesUsed': search_counter['used'],
        'summary': summarize_movers(list(out_movers.values())),
        'movers': out_movers,
    }
    if write_file:
        dst = output_path or os.path.join(root, 'results', f'odds_causes_{day}.json')
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        tmp = dst + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=1)
        os.replace(tmp, dst)
    return payload


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description='Analyze odds drops, rises, checkpoints and causes.')
    ap.add_argument('day', nargs='?', default=datetime.now(WARSAW_TZ).date().isoformat())
    ap.add_argument('--min-pct', type=float, default=5.0)
    ap.add_argument('--use-search', action='store_true')
    ap.add_argument('--max-search', type=int, default=25)
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--output', default='')
    args = ap.parse_args(argv)

    res = analyze_day(
        args.day,
        root=ROOT,
        min_pct=args.min_pct,
        use_search=args.use_search,
        max_search=args.max_search,
        output_path=args.output or None,
        write_file=not args.dry_run,
    )
    s = res['summary']
    print(
        f"odds_cause_analyzer {args.day}: total={s['total']} "
        f"(drops={s['drops']}, rises={s['rises']}, withCause={s['withCause']}, "
        f"searches={res['searchesUsed']}) | byCategory={s['byCategory']}"
    )
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
