"""
Read-only API feed loader for GET /api/totals (Over/Under, BTTS & Sets O/U).

Paywall & Encrypted Vault rules:
- When ``PICKLY_DATA_KEY`` is configured, full unredacted picks are decrypted
  in memory from ``outputs/vault/totals_btts.enc`` (remote GitHub raw or local),
  so pending Grade A picks never sit in plaintext on public GitHub.
- Settled picks remain 100% public for verifiable track-record auditing.
- Pending Grade A picks are visible in full to Pro subscribers only;
  non-subscribers see a locked placeholder (sport, league, market, line, edge band).
- Pending Grade B & C picks are visible to Free users, with the match-by-match
  coverage table capped at the first 3 preview rows (Pro unlocks all 10 + H2H).
"""
from __future__ import annotations

import copy
import json
import os
import statistics
import time
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from result_store import is_plausible_score_str
from tools import pro_vault

ROOT = Path(__file__).resolve().parent
DATA_PATH = ROOT / 'outputs' / 'totals_btts.json'
VAULT_PATH = ROOT / 'outputs' / 'vault' / 'totals_btts.enc'
REMOTE_VAULT_URL = 'https://raw.githubusercontent.com/JKM872/zapasowy1903138-2/main/outputs/vault/totals_btts.enc'
REMOTE_PUBLIC_URL = 'https://raw.githubusercontent.com/JKM872/zapasowy1903138-2/main/outputs/totals_btts.json'
_REMOTE_TTL_S = 120
_REMOTE_CACHE: Dict[str, Tuple[float, Any]] = {}
FREE_PREVIEW_ROWS = 3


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
        'kickoff_utc': p.get('kickoff'),
        'market': p.get('market'),
        'line': p.get('line'),
        'grade': p.get('grade'),
        'bookmaker': p.get('bookmaker'),
        'edgePct': p.get('edgePct'),
        'edgeBand': band,
        'locked': True,
    }


def _apply_free_coverage_preview(p: Dict[str, Any]) -> Dict[str, Any]:
    """Return a copy of a pending Grade B/C pick with coverage tables limited
    to FREE_PREVIEW_ROWS so Free visitors see the proof & Pro unlocks full tables."""
    out = copy.deepcopy(p)
    stats = out.get('stats')
    if isinstance(stats, dict):
        hidden_rows = 0
        for key in ('homeRecent', 'awayRecent', 'h2hRecent'):
            rows = stats.get(key)
            if isinstance(rows, list) and len(rows) > FREE_PREVIEW_ROWS:
                hidden_rows += len(rows) - FREE_PREVIEW_ROWS
                stats[key] = rows[:FREE_PREVIEW_ROWS]
        cov = stats.get('coverage') if isinstance(stats.get('coverage'), dict) else None
        if cov is not None:
            for key in ('homeGames', 'awayGames', 'h2hGames'):
                rows = cov.get(key)
                if isinstance(rows, list) and len(rows) > FREE_PREVIEW_ROWS:
                    hidden_rows += len(rows) - FREE_PREVIEW_ROWS
                    cov[key] = rows[:FREE_PREVIEW_ROWS]
            if hidden_rows > 0 or cov.get('truncatedForFree'):
                cov['truncatedForFree'] = True
                cov['previewLimit'] = FREE_PREVIEW_ROWS
                cov['hiddenRowsCount'] = max(hidden_rows, int(cov.get('hiddenRowsCount') or 0))
        elif hidden_rows > 0 or stats.get('truncatedForFree'):
            stats['truncatedForFree'] = True
            stats['previewLimit'] = FREE_PREVIEW_ROWS
            stats['hiddenRowsCount'] = max(hidden_rows, int(stats.get('hiddenRowsCount') or 0))
    return out


def _load_public_store(path: Path) -> Optional[Dict[str, Any]]:
    use_remote = (
        path.resolve() == DATA_PATH.resolve()
        and os.environ.get('TOP_FEED_REMOTE', '1') != '0'
    )
    if use_remote:
        now = time.monotonic()
        cached = _REMOTE_CACHE.get(REMOTE_PUBLIC_URL)
        if cached and now - cached[0] < _REMOTE_TTL_S:
            return cached[1]
        try:
            req = urllib.request.Request(REMOTE_PUBLIC_URL, headers={'User-Agent': 'pickly-totals/1'})
            with urllib.request.urlopen(req, timeout=4) as resp:
                data = json.loads(resp.read().decode('utf-8'))
            if isinstance(data, dict) and isinstance(data.get('days'), list):
                _REMOTE_CACHE[REMOTE_PUBLIC_URL] = (now, data)
                return data
        except Exception:
            pass
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except Exception:
        return None


def _summarize_record(picks: List[Dict[str, Any]]) -> Dict[str, Any]:
    settled = [p for p in picks if (p.get('result') or {}).get('status') in ('won', 'lost')]
    won = [p for p in settled if p['result']['status'] == 'won']
    void_n = sum(1 for p in picks if (p.get('result') or {}).get('status') == 'void')
    n = len(settled)
    profit = sum((float(p.get('odds') or 1.0) - 1.0) if p['result']['status'] == 'won' else -1.0 for p in settled)
    odds_vals = [float(p['odds']) for p in settled if p.get('odds')]
    return {
        'n': n,
        'won': len(won),
        'void': void_n,
        'hitPct': round(len(won) * 100.0 / n, 1) if n else None,
        'roiPct': round(profit * 100.0 / n, 1) if n else None,
        'profitUnits': round(profit, 2) if n else None,
        'avgOdds': round(statistics.mean(odds_vals), 2) if odds_vals else None,
    }


def _pick_key(day_date: Any, p: Dict[str, Any]) -> Tuple[Any, ...]:
    return (
        day_date,
        (p.get('sport') or '').lower(),
        p.get('home') or '',
        p.get('away') or '',
        p.get('market') or '',
        p.get('line'),
    )


def _sanitize_store(raw: Dict[str, Any], path: Path) -> Dict[str, Any]:
    has_bad = False
    for d in raw.get('days') or []:
        for p in d.get('picks') or []:
            r = p.get('result')
            if isinstance(r, dict) and r.get('status') in ('won', 'lost'):
                if not is_plausible_score_str(p.get('sport'), r.get('score')):
                    has_bad = True
                    break
        if has_bad:
            break
    if not has_bad:
        return raw

    out = copy.deepcopy(raw)
    pub = _load_public_store(path)
    by_id: Dict[str, Dict[str, Any]] = {}
    by_key: Dict[Tuple[Any, ...], Dict[str, Any]] = {}
    if isinstance(pub, dict):
        for d in pub.get('days') or []:
            dd = d.get('date')
            for p in d.get('picks') or []:
                r = p.get('result')
                if not isinstance(r, dict):
                    continue
                st = r.get('status')
                if st == 'void' or (st in ('won', 'lost') and is_plausible_score_str(p.get('sport'), r.get('score'))):
                    if p.get('id'):
                        by_id[str(p['id'])] = r
                    by_key[_pick_key(dd, p)] = r

    for d in out.get('days') or []:
        dd = d.get('date')
        for p in d.get('picks') or []:
            r = p.get('result')
            if isinstance(r, dict) and r.get('status') in ('won', 'lost'):
                if not is_plausible_score_str(p.get('sport'), r.get('score')):
                    rep = (by_id.get(str(p['id'])) if p.get('id') else None) or by_key.get(_pick_key(dd, p))
                    p['result'] = copy.deepcopy(rep) if rep is not None else None

    all_picks = [p for d in (out.get('days') or []) for p in (d.get('picks') or [])]
    sports = sorted({p.get('sport') for p in all_picks if p.get('sport')})
    mkts = sorted({p.get('market') for p in all_picks if p.get('market')})
    grades = sorted({p.get('grade') for p in all_picks if p.get('grade')})
    out['record'] = {
        'all': _summarize_record(all_picks),
        'bySport': {s: _summarize_record([p for p in all_picks if p.get('sport') == s]) for s in sports},
        'byMarket': {m: _summarize_record([p for p in all_picks if p.get('market') == m]) for m in mkts},
        'byGrade': {g: _summarize_record([p for p in all_picks if p.get('grade') == g]) for g in grades},
    }
    return out


def _load_raw_store(path: Path) -> Optional[Dict[str, Any]]:
    # Prefer encrypted vault when active (works for default path & custom tmp_path in tests)
    vault_p = path.parent / 'vault' / (path.stem + '.enc')
    use_remote = (
        path.resolve() == DATA_PATH.resolve()
        and os.environ.get('TOP_FEED_REMOTE', '1') != '0'
    )
    if pro_vault.is_vault_active():
        dec = pro_vault.read_vault(
            vault_p,
            remote_url=REMOTE_VAULT_URL if use_remote else None,
        )
        if isinstance(dec, dict) and isinstance(dec.get('days'), list):
            return dec
    return _load_public_store(path)


def load_totals(
    *,
    is_subscriber: bool = False,
    sport: Optional[str] = None,
    market: Optional[str] = None,
    date: Optional[str] = None,
    path: Path = DATA_PATH,
    free_preview: Optional[int] = None,
) -> Dict[str, Any]:
    empty = {
        'isSubscriber': is_subscriber,
        'updatedAt': None,
        'days': [],
        'freePreviewCount': 0,
        'totalLockedCount': 0,
        'record': {
            'all': {'n': 0, 'won': 0, 'void': 0, 'hitPct': None, 'roiPct': None, 'profitUnits': None, 'avgOdds': None},
            'bySport': {}, 'byMarket': {}, 'byGrade': {},
        },
    }
    raw = _load_raw_store(path)
    if not raw:
        return empty
    raw = _sanitize_store(raw, path)

    remaining_free = max(0, int(free_preview)) if free_preview is not None else None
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
            if is_subscriber or is_settled:
                out_picks.append(dict(p, locked=False))
                continue

            if remaining_free is not None:
                # Server-side Glass Wall mode: top N pending picks (with real team names)
                # stay unlocked for guests; all remaining pending picks become masked
                # teaser objects containing zero team names, picks, or odds.
                can_unlock = (
                    remaining_free > 0
                    and str(p.get('grade') or '').upper() != 'A'
                    and not p.get('vaultLocked')
                    and bool(p.get('home'))
                    and bool(p.get('away'))
                )
                if can_unlock:
                    remaining_free -= 1
                    out_picks.append(dict(_apply_free_coverage_preview(p), locked=False))
                else:
                    out_picks.append(_mask_pick(p))
                    locked_n += 1
            elif str(p.get('grade') or '').upper() == 'A':
                out_picks.append(_mask_pick(p))
                locked_n += 1
            else:
                out_picks.append(dict(_apply_free_coverage_preview(p), locked=False))
        out_days.append({
            'date': d.get('date'),
            'generatedAt': d.get('generatedAt'),
            'stats': d.get('stats'),
            'locked': locked_n,
            'picks': out_picks,
        })

    used_free = (max(0, int(free_preview)) - (remaining_free or 0)) if free_preview is not None and not is_subscriber else 0
    return {
        'isSubscriber': is_subscriber,
        'updatedAt': raw.get('updatedAt'),
        'days': out_days,
        'freePreviewCount': used_free,
        'totalLockedCount': sum(int(d.get('locked') or 0) for d in out_days),
        'record': raw.get('record') or empty['record'],
    }
