"""Fan Favourites board for the website (/api/fan-favourites).

Reads ``results/fanvote_<day>.json`` (tools/fan_favourites.py). The newest
days come from raw GitHub like top_feed (Heroku sees repo files only after a
deploy). Picks without a stored result are settled on the fly against
``results/forebet_settled.json``.

Paywall like TOP: pending picks are reduced to sport/league/kickoff/band for
non-subscribers; settled picks are public. The record counts only
``status: "pick"`` entries (odds limit passed), flat 1 unit at the best price;
a football draw is a loss.
"""
from __future__ import annotations

import glob
import os
import re
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import fan_limits
import top_feed
from top_feed import _read_json, _remote_json
from tools import pricing

RESULTS_DIR = top_feed.RESULTS_DIR
_DAY_RE = re.compile(r'fanvote_(\d{4}-\d{2}-\d{2})\.json$')
MAX_DAYS = 14
BANDS = ['60-70', '70-80', '80-90', '90+']
_LOCKED_KEEP = ('id', 'sport', 'league', 'kickoff', 'time', 'band', 'date', 'grade')
_CACHE_TTL_S = 60.0
_CACHE_LOCK = threading.Lock()
_FAN_CACHE: Dict[Tuple[Any, ...], Tuple[float, Dict[str, Any]]] = {}


def _can_see(p: Dict[str, Any], is_subscriber: bool, public_open: bool) -> bool:
    if is_subscriber or _settled(p):
        return True
    if (p.get('grade') or '').strip().upper() == 'A':
        return False
    return bool(public_open)


def _is_plausible_score(sport: str, score: Any) -> bool:
    from result_store import is_plausible_score_str
    return is_plausible_score_str(sport, score)


def _sanitize_h2h(h2h: Any) -> Any:
    if not isinstance(h2h, dict):
        return h2h
    line = str(h2h.get('line') or '')
    no_evidence = (
        not h2h.get('edge')
        and h2h.get('wins') is None
        and h2h.get('losses') is None
        and not h2h.get('lastScore')
        and not h2h.get('lastDate')
    )
    phantom_even = (
        bool(re.search(r'\b0-\d+-0\s*\(even\)', line))
        and not h2h.get('lastScore')
        and h2h.get('last') in (None, '', 'No previous meetings')
    )
    if no_evidence or phantom_even:
        return {**h2h, 'total': 0, 'line': 'No previous meetings', 'last': 'No previous meetings'}
    return h2h


def _settled(p: Dict[str, Any]) -> Optional[str]:
    st = (p.get('result') or {}).get('status')
    return st if st in ('won', 'lost') else None


def _record(picks: List[Dict[str, Any]]) -> Dict[str, Any]:
    rs = [p for p in picks if p.get('status') == 'pick' and _settled(p)]
    n = len(rs)
    won = sum(1 for p in rs if _settled(p) == 'won')
    price = lambda p: (p.get('bestPrice') or {}).get('price') or 0  # noqa: E731
    profit = sum(price(p) - 1 for p in rs if _settled(p) == 'won') - (n - won)
    return {'n': n, 'won': won,
            'hitPct': round(100 * won / n, 1) if n else None,
            'roiPct': round(100 * profit / n, 1) if n else None,
            'profitUnits': round(profit, 2) if n else None,
            'avgOdds': round(sum(price(p) for p in rs) / n, 2) if n else None}


def _locked(p: Dict[str, Any]) -> Dict[str, Any]:
    v = {k: p.get(k) for k in _LOCKED_KEEP}
    v['locked'] = True
    return v


def _ko(p: Dict[str, Any]) -> Optional[datetime]:
    return pricing._parse_ts(p.get('kickoff'))


def _started(p: Dict[str, Any], now: datetime) -> bool:
    """Kicked off or settled (won/lost/void); unknown kickoff counts as upcoming."""
    ko = _ko(p)
    return bool((p.get('result') or {}).get('status')) or (ko is not None and ko <= now)


def _order(p: Dict[str, Any]):
    ko = _ko(p)
    return (ko is None, ko or datetime.max.replace(tzinfo=timezone.utc),
            -(p.get('fanPct') or 0), -(p.get('votes') or 0))


def _enrich(x, day, results_dir):
    try:
        import odds_movement as om
        om.enrich(x, x.get('date') or day, x.get('sport') or '', x.get('home') or '',
                  x.get('away') or '', x.get('side'),
                  root=os.path.dirname(os.path.abspath(results_dir)))
    except Exception:
        pass
    return x


def load_fan(results_dir: str = RESULTS_DIR, is_subscriber: bool = False,
             sport: Optional[str] = None, date: Optional[str] = None,
             remote: Optional[bool] = None, now: Optional[datetime] = None,
             public_open: bool = False) -> Dict[str, Any]:
    use_cache = now is None
    if remote is None:
        remote = top_feed._remote_auto(results_dir)
    cache_key = (os.path.abspath(results_dir), bool(is_subscriber), sport, date, bool(remote), bool(public_open))
    if use_cache:
        with _CACHE_LOCK:
            hit = _FAN_CACHE.get(cache_key)
            if hit and (time.monotonic() - hit[0]) < _CACHE_TTL_S:
                return hit[1]
    now = now or datetime.now(timezone.utc)
    paths = {}
    for p in glob.glob(os.path.join(results_dir, 'fanvote_*.json')):
        m = _DAY_RE.search(os.path.basename(p))
        if m:
            paths[m.group(1)] = p
    recent = {(now.date() - timedelta(days=i)).isoformat() for i in range(-1, top_feed.REMOTE_DAYS)}
    all_days = set(paths) | (recent if remote else set())
    enrich_cutoff = (now.date() - timedelta(days=2)).isoformat()
    index = None
    everything: List[Dict[str, Any]] = []
    days = []
    for day in sorted(all_days, reverse=True):
        raw = None
        if remote and day in recent:
            got = _remote_json(f'fanvote_{day}.json')
            raw = got if isinstance(got, dict) else None
        if raw is None and day in paths:
            raw = _read_json(paths[day])
        if not isinstance(raw, dict):
            continue
        include_day = (date == day) if date else (len(days) < MAX_DAYS)
        sports_out = {}
        for sp, blk in sorted((raw.get('sports') or {}).items()):
            picks = []
            for p in (blk or {}).get('picks') or []:
                if not isinstance(p, dict):
                    continue
                res_obj = p.get('result')
                if isinstance(res_obj, dict) and res_obj.get('status') in ('won', 'lost'):
                    if not _is_plausible_score(sp, res_obj.get('score')):
                        p = {**p, 'result': None}
                        res_obj = None
                if not res_obj:
                    if index is None:
                        index = top_feed.settle_index(results_dir, fast_if_cold=bool(os.environ.get('DYNO')))
                    res = top_feed.settle(day, {'match': p.get('match'), 'pick': p.get('team')}, index)
                    if res['status'] == 'void':
                        res_obj = {'status': 'void'}
                        p = {**p, 'result': res_obj}
                    elif res['status'] in ('won', 'lost', 'draw') and _is_plausible_score(sp, res.get('score')):
                        res_obj = {'status': 'won' if res['status'] == 'won' else 'lost',
                                   'score': res.get('score'), 'draw': res['status'] == 'draw'}
                        p = {**p, 'result': res_obj}
                # Keep only lightweight fields needed by _record() across all 70+ days.
                everything.append({
                    'sport': p.get('sport') or sp,
                    'band': p.get('band'),
                    'status': p.get('status'),
                    'result': res_obj,
                    'bestPrice': {'price': (p.get('bestPrice') or {}).get('price')},
                })
                if not include_day or (sport and sp != sport):
                    continue
                p_obj = dict(p)
                if 'h2h' in p_obj:
                    p_obj['h2h'] = _sanitize_h2h(p_obj.get('h2h'))
                if day >= enrich_cutoff:
                    p_obj = _enrich(p_obj, day, results_dir)
                picks.append(p_obj)
            if not include_day or (sport and sp != sport):
                continue
            picks = sorted(picks, key=_order)
            visible = [{**(p if _can_see(p, is_subscriber, public_open) else _locked(p)),
                        'locked': not _can_see(p, is_subscriber, public_open),
                        'started': _started(p, now)}
                       for p in picks]
            sports_out[sp] = {'generatedAt': (blk or {}).get('generatedAt'),
                              'watch': bool((blk or {}).get('watch')), 'picks': visible,
                              'stats': (blk or {}).get('stats') or None,
                              'locked': sum(1 for p in visible if p.get('locked')),
                              'upcoming': sum(1 for p in visible if not p['started'])}
        if not include_day:
            continue
        days.append({'date': day, 'generatedAt': raw.get('generatedAt'), 'sports': sports_out})
    if not date:
        days = days[:MAX_DAYS]
    by_sport: Dict[str, List[Dict[str, Any]]] = {}
    by_band: Dict[str, List[Dict[str, Any]]] = {b: [] for b in BANDS}
    for p in everything:
        by_sport.setdefault(p.get('sport') or 'unknown', []).append(p)
        if p.get('band') in by_band:
            by_band[p['band']].append(p)
    result = {
        'days': days,
        'record': {'all': _record(everything),
                   'bySport': {s: _record(v) for s, v in sorted(by_sport.items())},
                   'byBand': {b: _record(v) for b, v in by_band.items()}},
        'thresholds': {'minVotes': fan_limits.MIN_VOTES,
                       'fanPct': {**fan_limits.FAN_MIN, 'default': fan_limits.FAN_MIN_DEFAULT,
                                  'drawWithForm': fan_limits.FAN_MIN_1X2_WITH_FORM},
                       'oddsLimit': {s: fan_limits.odds_limit(s) for s in
                                     ('football', 'basketball', 'hockey', 'tennis', 'volleyball',
                                      'handball', 'baseball', 'rugby', 'table_tennis')}},
        'historySince': min(paths) if paths else (days[-1]['date'] if days else None),
        'isSubscriber': is_subscriber,
    }
    if use_cache:
        with _CACHE_LOCK:
            if len(_FAN_CACHE) >= 16:
                _FAN_CACHE.clear()
            _FAN_CACHE[cache_key] = (time.monotonic(), result)
    return result
