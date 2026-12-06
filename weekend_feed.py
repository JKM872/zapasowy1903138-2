"""Weekend Slip for the website (/api/weekend-slip).

Reads ``results/weekend_<friday>.json`` (tools/weekend_slip.py); the current
weekend comes from raw GitHub like top_feed (Heroku sees repo files only after
a deploy). Pending legs are settled on the fly against
``results/forebet_settled.json``.

Paywall like TOP: for non-subscribers a leg that is not settled shows only
sport, kickoff and status; settled legs and finished slips are public. The
record counts finished slips (won/lost) at flat 1 unit on the combined odds.
"""
from __future__ import annotations

import copy
import glob
import os
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import top_feed
from top_feed import _read_json, _remote_json
from tools import weekend_slip

RESULTS_DIR = top_feed.RESULTS_DIR
_RE = re.compile(r'weekend_(\d{4}-\d{2}-\d{2})\.json$')
MAX_WEEKENDS = 8
_LOCKED_KEEP = ('id', 'sport', 'league', 'date', 'kickoff', 'edgePct', 'grade', 'status', 'withdrawnReason')


def _locked(leg: Dict[str, Any]) -> Dict[str, Any]:
    v = {k: leg.get(k) for k in _LOCKED_KEEP}
    v['kickoff_utc'] = leg.get('kickoff')
    v['locked'] = True
    return v


def _public(leg: Dict[str, Any], now: datetime) -> bool:
    """Settled or started legs are public; any other leg stays locked."""
    if leg.get('status') in ('won', 'lost', 'void'):
        return True
    ko = weekend_slip.pricing._parse_ts(leg.get('kickoff'))
    return ko is not None and ko <= now


def _record(slips: List[Dict[str, Any]]) -> Dict[str, Any]:
    done = [s for s in slips if s.get('status') in ('won', 'lost')]
    won = [s for s in done if s['status'] == 'won']
    n = len(done)
    profit = sum((s.get('combinedOdds') or 0) - 1 for s in won) - (n - len(won))
    legs = [l for s in slips for l in s.get('legs') or [] if l.get('status') in ('won', 'lost')]
    return {'slips': n, 'won': len(won),
            'hitPct': round(100 * len(won) / n, 1) if n else None,
            'roiPct': round(100 * profit / n, 1) if n else None,
            'profitUnits': round(profit, 2) if n else None,
            'legs': len(legs), 'legsWon': sum(1 for l in legs if l['status'] == 'won'),
            'void': sum(1 for s in slips if s.get('status') == 'void')}


def _enrich(x, day, results_dir):
    try:
        import odds_movement as om
        om.enrich(x, x.get('date') or day, x.get('sport') or '', x.get('home') or '',
                  x.get('away') or '', x.get('side'),
                  root=os.path.dirname(os.path.abspath(results_dir)))
    except Exception:
        pass
    return x


def load_weekend(results_dir: str = RESULTS_DIR, is_subscriber: bool = False,
                 friday: Optional[str] = None, remote: Optional[bool] = None,
                 now: Optional[datetime] = None,
                 free_preview: int = 0) -> Dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    if remote is None:
        remote = top_feed._remote_auto(results_dir)
    paths = {}
    for p in glob.glob(os.path.join(results_dir, 'weekend_*.json')):
        m = _RE.search(os.path.basename(p))
        if m:
            paths[m.group(1)] = p
    today = now.astimezone(weekend_slip._TZ).date()
    cur = weekend_slip.friday_of(today) or today - timedelta(days=(today.weekday() - 4) % 7)
    current = cur.isoformat()
    fridays = set(paths) | ({current} if remote else set())
    index = top_feed.settle_index(results_dir)
    weekends = []
    for fr in sorted(fridays, reverse=True):
        raw = None
        if remote and fr == current:
            got = _remote_json(f'weekend_{fr}.json')
            raw = got if isinstance(got, dict) else None
        if raw is None and fr in paths:
            raw = _read_json(paths[fr])
        if not isinstance(raw, dict):
            continue
        raw = copy.deepcopy(raw)
        slips = raw.get('slips') or []
        weekend_slip.settle_slips(slips, index)
        for s in slips:
            for leg in s.get('legs') or []:
                _enrich(leg, leg.get('date'), results_dir)
        weekends.append({**raw, 'slips': slips})
    record = _record([s for w in weekends for s in w['slips']])
    if friday:
        weekends = [w for w in weekends if w.get('friday') == friday]
    weekends = weekends[:MAX_WEEKENDS]
    remaining_free = max(0, int(free_preview))
    if not is_subscriber:
        for w in weekends:
            for s in w['slips']:
                out_legs = []
                for l in s['legs']:
                    if _public(l, now):
                        out_legs.append(dict(l, locked=False))
                    elif remaining_free > 0 and str(l.get('grade') or '').upper() != 'A':
                        remaining_free -= 1
                        out_legs.append(dict(l, locked=False))
                    else:
                        out_legs.append(_locked(l))
                s['legs'] = out_legs
                s['locked'] = sum(1 for l in s['legs'] if l.get('locked'))
    used_free = max(0, int(free_preview)) - remaining_free if not is_subscriber else 0
    total_locked = sum(int(s.get('locked') or 0) for w in weekends for s in w['slips'])
    return {'current': current, 'weekends': weekends, 'record': record,
            'note': weekend_slip.NOTE, 'stakePct': weekend_slip.STAKE_PCT,
            'maxLegs': weekend_slip.MAX_LEGS, 'isSubscriber': is_subscriber,
            'freePreviewCount': used_free, 'totalLockedCount': total_locked}
