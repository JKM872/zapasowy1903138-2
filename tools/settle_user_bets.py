"""
User Coupon / Bet Settlement Engine (Auto via result_store + Manual)
====================================================================
Evaluates & settles user picks stored in Supabase `user_bets` (or local JSON)
across 1X2, Double Chance, Over/Under (goals/points/sets), and BTTS markets.

Used in two places:
  1. GitHub Actions (`check_results.yml` — runs 3x daily after result_store
     updates, settling all finished pending coupons automatically).
  2. Live Flask API (`POST /api/bets/auto-settle` & `PUT /api/bets/<id>` —
     instant 1-click auto-settle or manual settle from My Picks).

Usage (CLI / GitHub Actions):
    python tools/settle_user_bets.py
"""
from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.team_names import fold, player_alternative  # noqa: E402

RESULT_STORE_PATH = ROOT / 'outputs' / 'result_store.json'
ALIASES_PATH = ROOT / 'outputs' / 'team_aliases.json'

_OU_RE = re.compile(r'^(OVER|UNDER)\s+(\d+(?:\.\d+)?)(?:\s+sets?)?$', re.IGNORECASE)
_OU_LOOSE_RE = re.compile(r'^(O|U|OVER|UNDER)\s*(\d+(?:\.\d+)?)(?:\s+(GOALS?|POINTS?|PTS|SETS?))?$', re.IGNORECASE)
_FIXED_SELECTIONS = frozenset({'1', 'X', '2', '1X', 'X2', '12', 'BTTS YES', 'BTTS NO'})


def normalize_bet_selection(
    selection: Any,
    home_team: str = '',
    away_team: str = '',
) -> str:
    """Normalize UI / pick labels into canonical market selections."""
    if not isinstance(selection, str):
        return ''
    raw = ' '.join(selection.strip().split())
    if not raw:
        return ''
    up = raw.upper()

    if home_team and up == ' '.join(home_team.strip().upper().split()):
        return '1'
    if away_team and up == ' '.join(away_team.strip().upper().split()):
        return '2'

    if up in ('1', 'HOME', 'H', 'HOME WIN'):
        return '1'
    if up in ('2', 'AWAY', 'A', 'AWAY WIN'):
        return '2'
    if up in ('X', 'DRAW', 'D'):
        return 'X'
    if up in ('1X', 'X2', '12'):
        return up
    if up in ('BTTS YES', 'BTTS', 'GG', 'YES'):
        return 'BTTS YES'
    if up in ('BTTS NO', 'NG', 'NO'):
        return 'BTTS NO'

    m = _OU_LOOSE_RE.match(up)
    if m:
        side = 'OVER' if m.group(1) in ('O', 'OVER') else 'UNDER'
        line = m.group(2)
        unit = (m.group(3) or '').upper()
        if unit.startswith('SET'):
            return f'{side} {line} SETS'
        return f'{side} {line}'

    return up


def is_valid_bet_selection(selection: Any) -> bool:
    """True for 1/X/2, 1X/X2/12, BTTS YES/NO, or OVER/UNDER <line> [sets]."""
    if not isinstance(selection, str):
        return False
    s = ' '.join(selection.strip().upper().split())
    if s in _FIXED_SELECTIONS:
        return True
    return bool(_OU_RE.match(s))


def evaluate_bet(
    bet_selection: str,
    *,
    stake: float = 10.0,
    odds: float = 1.0,
    home_score: Optional[int] = None,
    away_score: Optional[int] = None,
    actual_result: Optional[str] = None,
    explicit_status: Optional[str] = None,
) -> Tuple[str, Optional[str], float]:
    """Return ``(status, actual_result, profit)`` where status in ('won', 'lost', 'void')."""
    if explicit_status in ('won', 'lost', 'void'):
        st = explicit_status
        derived_res = actual_result
        if derived_res is None and home_score is not None and away_score is not None:
            derived_res = '1' if home_score > away_score else ('2' if away_score > home_score else 'X')
        profit = round(stake * (odds - 1.0), 2) if st == 'won' else (0.0 if st == 'void' else round(-stake, 2))
        return st, derived_res, profit

    sel = ' '.join(str(bet_selection or '').strip().upper().split())

    # Derive 1/X/2 result from score when available
    res = actual_result
    if home_score is not None and away_score is not None:
        res = '1' if home_score > away_score else ('2' if away_score > home_score else 'X')

    status = 'lost'
    m_ou = _OU_RE.match(sel)
    if m_ou and home_score is not None and away_score is not None:
        side = m_ou.group(1).upper()
        line = float(m_ou.group(2))
        total = home_score + away_score
        if abs(total - line) < 1e-6:
            status = 'void'
        elif (side == 'OVER' and total > line) or (side == 'UNDER' and total < line):
            status = 'won'
        else:
            status = 'lost'
    elif sel in ('BTTS YES', 'BTTS NO') and home_score is not None and away_score is not None:
        both = (home_score > 0 and away_score > 0)
        status = 'won' if ((sel == 'BTTS YES' and both) or (sel == 'BTTS NO' and not both)) else 'lost'
    elif sel == '1X' and res in ('1', 'X'):
        status = 'won'
    elif sel == 'X2' and res in ('X', '2'):
        status = 'won'
    elif sel == '12' and res in ('1', '2'):
        status = 'won'
    elif sel == (res or '').upper():
        status = 'won'
    else:
        status = 'lost'

    profit = round(stake * (odds - 1.0), 2) if status == 'won' else (0.0 if status == 'void' else round(-stake, 2))
    return status, res, profit


def _load_finished_index(
    result_store_path: Path = RESULT_STORE_PATH,
    aliases_path: Path = ALIASES_PATH,
) -> Tuple[Dict[Tuple[str, str, str, str], Tuple[int, int]], Dict[str, str]]:
    aliases: Dict[str, str] = {}
    if aliases_path.exists():
        try:
            aliases = json.loads(aliases_path.read_text(encoding='utf-8')).get('aliases') or {}
        except Exception:
            aliases = {}

    by_key: Dict[Tuple[str, str, str, str], Tuple[int, int]] = {}
    if not result_store_path.exists():
        return by_key, aliases
    try:
        store = json.loads(result_store_path.read_text(encoding='utf-8'))
    except Exception:
        return by_key, aliases

    from result_store import is_plausible_score
    for v in (store.values() if isinstance(store, dict) else []):
        if not isinstance(v, dict) or v.get('status') != 'finished':
            continue
        sh, sa = v.get('score_home'), v.get('score_away')
        if sh is None or sa is None:
            continue
        sp = str(v.get('sport') or '').strip().lower()
        if not is_plausible_score(sp, sh, sa):
            continue
        dt = str(v.get('date') or '')[:10]
        fh = fold(v.get('home_team'), sp)
        fa = fold(v.get('away_team'), sp)
        if not (dt and sp and fh and fa):
            continue
        ah = aliases.get(f'{sp}|{fh}', fh)
        aa = aliases.get(f'{sp}|{fa}', fa)
        by_key[(dt, sp, fh, fa)] = (int(sh), int(sa))
        by_key[(dt, sp, ah, aa)] = (int(sh), int(sa))
    return by_key, aliases


def find_finished_score(
    home_team: str,
    away_team: str,
    match_date: str,
    sport: str,
    index: Dict[Tuple[str, str, str, str], Tuple[int, int]],
    aliases: Dict[str, str],
) -> Optional[Tuple[int, int]]:
    """Lookup final (home_score, away_score) for a bet in the finished-results index.
    Tolerates +-1 day for UTC/local midnight crossover and detects swapped sides."""
    sp = (sport or 'football').strip().lower()
    dt = str(match_date or '')[:10]
    if len(dt) != 10:
        return None
    try:
        d0 = datetime.strptime(dt, '%Y-%m-%d').date()
        dates = [dt, (d0 + timedelta(days=1)).isoformat(), (d0 - timedelta(days=1)).isoformat()]
    except ValueError:
        dates = [dt]

    h_cands = {fold(home_team, sp), player_alternative(home_team, sp)} - {''}
    a_cands = {fold(away_team, sp), player_alternative(away_team, sp)} - {''}
    h_cands |= {aliases.get(f'{sp}|{c}', c) for c in list(h_cands)}
    a_cands |= {aliases.get(f'{sp}|{c}', c) for c in list(a_cands)}

    for d in dates:
        for hc in h_cands:
            for ac in a_cands:
                if (d, sp, hc, ac) in index:
                    return index[(d, sp, hc, ac)]
                if (d, sp, ac, hc) in index:
                    sh, sa = index[(d, sp, ac, hc)]
                    return (sa, sh)
    return None


def auto_settle_bets(
    supabase_mgr: Any,
    *,
    user_id: Optional[str] = None,
    result_store_path: Path = RESULT_STORE_PATH,
) -> Dict[str, Any]:
    """Settle pending bets in Supabase `user_bets` against finished scores.

    When *user_id* is None (GitHub Actions mode), settles pending bets for ALL users.
    """
    if supabase_mgr is None:
        return {'settled': 0, 'checked': 0, 'details': []}

    index, aliases = _load_finished_index(result_store_path)
    if not index:
        return {'settled': 0, 'checked': 0, 'details': []}

    try:
        q = supabase_mgr.client.table('user_bets').select('*').eq('status', 'pending')
        if user_id:
            q = q.eq('user_id', user_id)
        pending = (q.limit(500).execute().data) or []
    except Exception as exc:
        print(f'[WARN] auto_settle_bets query failed: {exc}')
        return {'settled': 0, 'checked': 0, 'details': []}

    details: List[Dict[str, Any]] = []
    for bet in pending:
        sc = find_finished_score(
            bet.get('home_team', ''),
            bet.get('away_team', ''),
            bet.get('match_date', ''),
            bet.get('sport', 'football'),
            index,
            aliases,
        )
        if sc is None:
            continue
        sh, sa = sc
        status, actual_res, profit = evaluate_bet(
            bet.get('bet_selection', ''),
            stake=float(bet.get('stake') or 10.0),
            odds=float(bet.get('odds_at_bet') or 1.0),
            home_score=sh,
            away_score=sa,
        )
        ok = supabase_mgr.update_bet_result(
            bet_id=int(bet['id']),
            actual_result=actual_res or '',
            home_score=sh,
            away_score=sa,
            user_id=bet.get('user_id'),
            status_override=status,
        )
        if ok:
            details.append({
                'bet_id': int(bet['id']),
                'match': f"{bet.get('home_team')} vs {bet.get('away_team')}",
                'status': status,
                'score': f'{sh}-{sa}',
                'profit': profit,
            })
    return {'settled': len(details), 'checked': len(pending), 'details': details}


def main() -> int:
    try:
        from supabase_manager import SupabaseManager
        sb = SupabaseManager()
    except Exception as exc:
        print(f'WARNING settle_user_bets skipped (Supabase unavailable): {exc}')
        return 0
    res = auto_settle_bets(sb, user_id=None)
    print(f"settle_user_bets: checked={res['checked']}, settled={res['settled']}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
