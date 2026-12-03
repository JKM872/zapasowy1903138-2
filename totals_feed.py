"""
Read-only API feed loader for GET /api/totals (Over/Under, BTTS & Sets O/U).

Paywall rule (mirrors TOP & Fan Favourites):
- Settled picks, Grade B, and Grade C picks are always public.
- Pending Grade A picks are visible in full to subscribers; non-subscribers see
  the locked placeholder (sport, league, market, line, edge band) without the
  picked side or team names.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parent
DATA_PATH = ROOT / 'outputs' / 'totals_btts.json'


def _mask_pick(p: Dict[str, Any]) -> Dict[str, Any]:
    edge = p.get('edgePct') or 0
    band = '8%+' if edge >= 8 else '6–8%'
    return {
        'id': p.get('id'),
        'date': p.get('date'),
        'sport': p.get('sport'),
        'league': p.get('league'),
        'time': p.get('time'),
        'kickoff': p.get('kickoff'),
        'market': p.get('market'),
        'line': p.get('line'),
        'grade': p.get('grade'),
        'bookmaker': p.get('bookmaker'),
        'edgeBand': band,
        'locked': True,
    }


def load_totals(
    *,
    is_subscriber: bool = False,
    sport: Optional[str] = None,
    market: Optional[str] = None,
    date: Optional[str] = None,
    path: Path = DATA_PATH,
) -> Dict[str, Any]:
    empty = {
        'isSubscriber': is_subscriber,
        'updatedAt': None,
        'days': [],
        'record': {'all': {'n': 0, 'won': 0, 'void': 0, 'hitPct': None, 'roiPct': None, 'profitUnits': None, 'avgOdds': None},
                   'bySport': {}, 'byMarket': {}, 'byGrade': {}},
    }
    if not path.exists():
        return empty
    try:
        raw = json.loads(path.read_text(encoding='utf-8'))
    except Exception:
        return empty

    out_days: List[Dict[str, Any]] = []
    for d in raw.get('days') or []:
        if date and d.get('date') != date:
            continue
        picks_in = d.get('picks') or []
        out_picks: List[Dict[str, Any]] = []
        locked_n = 0
        for p in picks_in:
            if sport and sport != 'all' and p.get('sport') != sport:
                continue
            if market and market != 'all' and p.get('market') != market:
                continue
            is_settled = bool((p.get('result') or {}).get('status'))
            if not is_subscriber and not is_settled and p.get('grade') == 'A':
                out_picks.append(_mask_pick(p))
                locked_n += 1
            else:
                out_picks.append(dict(p, locked=False))
        out_days.append({
            'date': d.get('date'),
            'generatedAt': d.get('generatedAt'),
            'stats': d.get('stats'),
            'locked': locked_n,
            'picks': out_picks,
        })

    return {
        'isSubscriber': is_subscriber,
        'updatedAt': raw.get('updatedAt'),
        'days': out_days,
        'record': raw.get('record') or empty['record'],
    }
