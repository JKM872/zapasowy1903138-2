"""Deep SofaScore enrichment routed purely through SOFASCORE_RELAY / _api_get_json.

Zero Selenium, zero browser. Extracts structured pre-match intelligence:
  - Event metadata (rankings, ground/surface, team IDs, tournament/season IDs)
  - /event/{id}/pregame-form (league position, points, avgRating, form string)
  - /event/{id}/lineups (missingPlayers / injuries / suspensions, football & basketball)
  - /event/{id}/h2h (teamDuel fallback when Livesport H2H is empty)

Respects orientation ('direct' vs 'reversed') by swapping every home/away field
and negating injury_impact when reversed. Never raises.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

_DEEP_CACHE: Dict[Tuple[int, str, bool], Dict[str, Any]] = {}
_INJURY_SPORTS = frozenset({'football', 'basketball'})


def clear_cache() -> None:
    _DEEP_CACHE.clear()


def _safe_float(val: Any) -> Optional[float]:
    if val is None or val == '':
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _safe_int(val: Any) -> Optional[int]:
    if val is None or val == '':
        return None
    try:
        return int(val)
    except (TypeError, ValueError):
        return None


def _norm_ground_surface(ground: Any) -> Optional[str]:
    low = str(ground or '').lower().strip()
    if not low:
        return None
    if 'indoor' in low and 'hard' in low:
        return 'indoor'
    if 'clay' in low:
        return 'clay'
    if 'grass' in low:
        return 'grass'
    if 'indoor' in low or 'carpet' in low:
        return 'indoor'
    if 'hard' in low:
        return 'hard'
    return None


def _parse_form_chars(raw: Any) -> List[str]:
    if not isinstance(raw, list):
        return []
    out: List[str] = []
    for x in raw:
        c = str(x or '').upper()[:1]
        if c in ('W', 'D', 'L'):
            out.append(c)
    return out


def _empty_result(event_id: int, orientation: str) -> Dict[str, Any]:
    return {
        'available': False,
        'event_id': event_id,
        'orientation': orientation,
        'home_ranking': None,
        'away_ranking': None,
        'ground_type': None,
        'home_team_id': None,
        'away_team_id': None,
        'tournament_name': None,
        'season_id': None,
        'home_position': None,
        'away_position': None,
        'home_points': None,
        'away_points': None,
        'home_avg_rating': None,
        'away_avg_rating': None,
        'home_form_ss': [],
        'away_form_ss': [],
        'missing_home': 0,
        'missing_away': 0,
        'doubtful_home': 0,
        'doubtful_away': 0,
        'key_missing_home': 0,
        'key_missing_away': 0,
        'injuries': None,
        'injury_impact': 0.0,
        'ss_h2h': None,
    }


def _swap_home_away(res: Dict[str, Any]) -> None:
    pairs = (
        ('home_ranking', 'away_ranking'),
        ('home_team_id', 'away_team_id'),
        ('home_position', 'away_position'),
        ('home_points', 'away_points'),
        ('home_avg_rating', 'away_avg_rating'),
        ('home_form_ss', 'away_form_ss'),
        ('missing_home', 'missing_away'),
        ('doubtful_home', 'doubtful_away'),
        ('key_missing_home', 'key_missing_away'),
    )
    for hk, ak in pairs:
        res[hk], res[ak] = res[ak], res[hk]
    if isinstance(res.get('injuries'), dict):
        res['injuries'] = {
            'home': list(res['injuries'].get('away') or []),
            'away': list(res['injuries'].get('home') or []),
        }
    if isinstance(res.get('ss_h2h'), dict):
        h2h = res['ss_h2h']
        res['ss_h2h'] = {
            'home_wins': h2h.get('away_wins', 0),
            'away_wins': h2h.get('home_wins', 0),
            'draws': h2h.get('draws', 0),
            'total': h2h.get('total', 0),
        }
    res['injury_impact'] = round(-float(res.get('injury_impact') or 0.0), 4)


def _count_absences(rows: List[Dict[str, Any]]) -> Tuple[int, int, int]:
    """Return (confirmed_missing, doubtful, key_missing)."""
    confirmed = [r for r in rows or [] if isinstance(r, dict) and r.get('type') != 'doubtful']
    doubtful = [r for r in rows or [] if isinstance(r, dict) and r.get('type') == 'doubtful']
    has_key_flag = any(r.get('key') is not None for r in confirmed)
    if has_key_flag:
        key_missing = sum(1 for r in confirmed if r.get('key'))
    else:
        key_missing = len(confirmed) // 2
    return len(confirmed), len(doubtful), key_missing


def fetch_deep_enrichment(
    event_id: int,
    orientation: str,
    sport: str,
    event_obj: Optional[Dict[str, Any]] = None,
    need_h2h: bool = False,
    ss_module: Any = None,
) -> Dict[str, Any]:
    """Fetch deep pre-match SofaScore signals via ``sofascore_scraper._api_get_json``.

    *orientation* must be ``'direct'`` or ``'reversed'``. If ``'reversed'``, all
    home/away fields are swapped to match the caller's fixture ordering and
    ``injury_impact`` is negated.
    """
    try:
        eid = int(event_id)
    except (TypeError, ValueError):
        return _empty_result(0, orientation)
    orient = orientation if orientation in ('direct', 'reversed') else 'direct'
    cache_key = (eid, orient, bool(need_h2h))
    if cache_key in _DEEP_CACHE:
        return dict(_DEEP_CACHE[cache_key])

    res = _empty_result(eid, orient)
    sport_l = (sport or 'football').lower()
    try:
        if ss_module is None:
            import sofascore_scraper as ss_module
        if ss_module.is_sofascore_unreachable():
            return res

        # 1. Event metadata (reuse caller's cached event_obj -> 0 extra HTTP calls)
        ev = event_obj
        if not isinstance(ev, dict):
            ev_data = ss_module._api_get_json(f'https://api.sofascore.com/api/v1/event/{eid}', timeout=10)
            ev = (ev_data or {}).get('event') if isinstance(ev_data, dict) else None
        if isinstance(ev, dict):
            ht = ev.get('homeTeam') or {}
            at = ev.get('awayTeam') or {}
            res['home_ranking'] = _safe_int(ht.get('ranking'))
            res['away_ranking'] = _safe_int(at.get('ranking'))
            res['home_team_id'] = _safe_int(ht.get('id'))
            res['away_team_id'] = _safe_int(at.get('id'))
            res['ground_type'] = _norm_ground_surface(ev.get('groundType')) or (ev.get('groundType') or None)
            tourn = ev.get('tournament') or {}
            res['tournament_name'] = tourn.get('name') or None
            res['season_id'] = _safe_int((ev.get('season') or {}).get('id'))
            if any(res[k] is not None for k in ('home_ranking', 'away_ranking', 'ground_type', 'home_team_id')):
                res['available'] = True

        # 2. Pregame form (1 relay call)
        pf = ss_module._api_get_json(f'https://api.sofascore.com/api/v1/event/{eid}/pregame-form', timeout=10)
        if isinstance(pf, dict):
            ht_pf = pf.get('homeTeam') or {}
            at_pf = pf.get('awayTeam') or {}
            res['home_position'] = _safe_int(ht_pf.get('position'))
            res['away_position'] = _safe_int(at_pf.get('position'))
            res['home_points'] = _safe_int(ht_pf.get('value'))
            res['away_points'] = _safe_int(at_pf.get('value'))
            res['home_avg_rating'] = _safe_float(ht_pf.get('avgRating'))
            res['away_avg_rating'] = _safe_float(at_pf.get('avgRating'))
            res['home_form_ss'] = _parse_form_chars(ht_pf.get('form'))
            res['away_form_ss'] = _parse_form_chars(at_pf.get('form'))
            if any(res[k] is not None for k in ('home_position', 'away_position', 'home_avg_rating', 'away_avg_rating')) \
                    or res['home_form_ss'] or res['away_form_ss']:
                res['available'] = True

        # 3. Missing players / injuries / suspensions (football & basketball only, 1 relay call)
        if sport_l in _INJURY_SPORTS:
            mp = ss_module.get_missing_players(eid) or {}
            if mp.get('available'):
                h_list = list(mp.get('home') or [])
                a_list = list(mp.get('away') or [])
                mh, dh, kh = _count_absences(h_list)
                ma, da, ka = _count_absences(a_list)
                res['missing_home'] = mh
                res['missing_away'] = ma
                res['doubtful_home'] = dh
                res['doubtful_away'] = da
                res['key_missing_home'] = kh
                res['key_missing_away'] = ka
                res['injuries'] = {'home': h_list[:5], 'away': a_list[:5]}
                raw_impact = (ka - kh) * 0.025 + (da - dh) * 0.008
                res['injury_impact'] = round(max(-0.10, min(0.10, raw_impact)), 4)
                res['available'] = True

        # 4. H2H teamDuel fallback (1 relay call, only when requested)
        if need_h2h:
            h2h_data = ss_module._api_get_json(f'https://api.sofascore.com/api/v1/event/{eid}/h2h', timeout=10)
            if isinstance(h2h_data, dict):
                duel = h2h_data.get('teamDuel') or {}
                if duel.get('homeWins') is not None or duel.get('awayWins') is not None:
                    hw = _safe_int(duel.get('homeWins')) or 0
                    aw = _safe_int(duel.get('awayWins')) or 0
                    dr = _safe_int(duel.get('draws')) or 0
                    res['ss_h2h'] = {'home_wins': hw, 'away_wins': aw, 'draws': dr, 'total': hw + aw + dr}
                    res['available'] = True

        if orient == 'reversed':
            _swap_home_away(res)
    except Exception:
        return res

    _DEEP_CACHE[cache_key] = dict(res)
    return res


__all__ = ['clear_cache', 'fetch_deep_enrichment']
