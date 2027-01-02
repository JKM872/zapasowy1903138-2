#!/usr/bin/env python3
"""Non-destructive incremental merger for daily scraped match JSON files.

When scrapers run multiple times per day (e.g. 03:23, 07:23, 11:23, 15:23, 19:23 CET),
later runs skip matches that already kicked off while discovering newly listed matches
and freshly opened bookmaker odds. Copying the latest artifact over ``results/*.json``
wiped out earlier matches.

This tool merges incoming artifact JSON into the existing destination JSON:
- Preserves earlier matches that already started or dropped off the live page.
- Adds brand-new matches from the newer run.
- Upgrades existing matches with fresh valid odds, higher SofaScore vote counts,
  and newly populated H2H/form/Forebet/AI fields without ever downgrading valid
  odds to ``None``.

Usage:
    python3 tools/merge_daily_matches.py results/matches_2026-12-08_football_forebet.json artifacts/.../matches_2026-12-08_football_forebet.json
"""
from __future__ import annotations

import copy
import json
import os
import re
import shutil
import sys
import unicodedata
from typing import Any, Dict, List, Optional, Tuple


def _norm(val: Any) -> str:
    s = unicodedata.normalize('NFKD', str(val or '')).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+', ' ', s).strip()


def _match_key(row: Dict[str, Any]) -> Tuple[str, str]:
    home = row.get('homeTeam') or row.get('home_team') or ''
    away = row.get('awayTeam') or row.get('away_team') or ''
    return (_norm(home), _norm(away))


def _valid_odd(val: Any) -> bool:
    try:
        v = float(val)
    except (TypeError, ValueError):
        return False
    return v == v and v > 1.0


def _has_valid_odds(row: Dict[str, Any]) -> bool:
    odds = row.get('odds')
    if isinstance(odds, dict):
        if _valid_odd(odds.get('home')) and _valid_odd(odds.get('away')):
            return True
    return _valid_odd(row.get('home_odds')) and _valid_odd(row.get('away_odds'))


def _is_populated(val: Any) -> bool:
    if val is None or val == '':
        return False
    if isinstance(val, (list, dict)):
        return len(val) > 0
    return True


def _merge_nested_dict(old: Any, new: Any) -> Any:
    if not isinstance(old, dict):
        return copy.deepcopy(new) if _is_populated(new) else copy.deepcopy(old)
    if not isinstance(new, dict):
        return copy.deepcopy(old)
    out = copy.deepcopy(old)
    for k, v in new.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge_nested_dict(out[k], v)
        elif _is_populated(v):
            out[k] = copy.deepcopy(v)
    return out


def _merge_sofascore(old: Any, new: Any) -> Any:
    if not isinstance(old, dict):
        return copy.deepcopy(new)
    if not isinstance(new, dict):
        return copy.deepcopy(old)
    old_votes = int(old.get('votes') or 0)
    new_votes = int(new.get('votes') or 0)
    old_found = bool(old.get('found'))
    new_found = bool(new.get('found'))
    if new_found and (not old_found or new_votes >= old_votes):
        return _merge_nested_dict(old, new)
    if old_found and not new_found:
        return copy.deepcopy(old)
    return _merge_nested_dict(old, new) if new_votes >= old_votes else _merge_nested_dict(new, old)


_ODDS_FLAT_KEYS = ('home_odds', 'draw_odds', 'away_odds', 'bookmaker', 'odds_source', 'odds_note')
_NESTED_KEYS = (
    'forebet', 'h2h', 'form', 'ai', 'scoring',
    'picklyEngine', 'injuries', 'injuryCounts', 'dataQuality', 'aiDecision',
)
_DAILY_MATCH_RE = re.compile(r'^matches_\d{4}-\d{2}-\d{2}_.+\.json$')


def _merge_row(old: Dict[str, Any], new: Dict[str, Any]) -> Dict[str, Any]:
    merged = copy.deepcopy(old)
    new_has_odds = _has_valid_odds(new)
    old_has_odds = _has_valid_odds(old)

    for k, v in new.items():
        if k == 'odds':
            if new_has_odds or not old_has_odds:
                merged['odds'] = _merge_nested_dict(old.get('odds'), v)
            continue
        if k in _ODDS_FLAT_KEYS:
            if new_has_odds or not old_has_odds:
                if _is_populated(v):
                    merged[k] = copy.deepcopy(v)
            continue
        if k == 'sofascore':
            merged['sofascore'] = _merge_sofascore(old.get('sofascore'), v)
            continue
        if k in _NESTED_KEYS:
            merged[k] = _merge_nested_dict(old.get(k), v)
            continue
        if isinstance(v, bool):
            # Boolean qualification flags: trust the newer run if it had valid odds or old didn't.
            if new_has_odds or not old_has_odds or v:
                merged[k] = v
            continue
        if _is_populated(v):
            merged[k] = copy.deepcopy(v)

    return merged


def merge_documents(existing: Any, incoming: Any) -> Tuple[Any, Dict[str, int]]:
    """Merge *incoming* daily match document into *existing* without dropping earlier games."""
    is_dict = isinstance(incoming, dict) or isinstance(existing, dict)
    old_rows: List[Dict[str, Any]] = (
        (existing.get('matches') or []) if isinstance(existing, dict)
        else (existing if isinstance(existing, list) else [])
    )
    new_rows: List[Dict[str, Any]] = (
        (incoming.get('matches') or []) if isinstance(incoming, dict)
        else (incoming if isinstance(incoming, list) else [])
    )

    by_key: Dict[Tuple[str, str], Dict[str, Any]] = {}
    order: List[Tuple[str, str]] = []
    unnamed: List[Dict[str, Any]] = []
    unnamed_seen = set()

    def _add_unnamed(row: Dict[str, Any]) -> None:
        sig = json.dumps(row, sort_keys=True, default=str)
        if sig not in unnamed_seen:
            unnamed_seen.add(sig)
            unnamed.append(copy.deepcopy(row))

    for row in old_rows:
        if not isinstance(row, dict):
            continue
        k = _match_key(row)
        if not k[0] or not k[1]:
            _add_unnamed(row)
            continue
        if k not in by_key:
            order.append(k)
            by_key[k] = copy.deepcopy(row)
        else:
            by_key[k] = _merge_row(by_key[k], row)

    added = 0
    updated = 0
    for row in new_rows:
        if not isinstance(row, dict):
            continue
        k = _match_key(row)
        if not k[0] or not k[1]:
            _add_unnamed(row)
            continue
        if k not in by_key:
            order.append(k)
            by_key[k] = copy.deepcopy(row)
            added += 1
        else:
            by_key[k] = _merge_row(by_key[k], row)
            updated += 1

    merged_rows = [by_key[k] for k in order] + unnamed
    stats = {
        'prev': len(old_rows),
        'incoming': len(new_rows),
        'total': len(merged_rows),
        'added': added,
        'updated': updated,
    }

    if not is_dict:
        return merged_rows, stats

    base: Dict[str, Any] = copy.deepcopy(existing) if isinstance(existing, dict) else {}
    if isinstance(incoming, dict):
        for k, v in incoming.items():
            if k != 'matches' and _is_populated(v):
                base[k] = copy.deepcopy(v)
    base['matches'] = merged_rows
    return base, stats


def merge_file(dest_path: str, incoming_path: str) -> Dict[str, int]:
    fname = os.path.basename(dest_path)
    if not _DAILY_MATCH_RE.match(fname):
        print(f'  ⏭️ Skipping non-match file: {fname}')
        return {'prev': 0, 'incoming': 0, 'total': 0, 'added': 0, 'updated': 0}

    os.makedirs(os.path.dirname(os.path.abspath(dest_path)), exist_ok=True)
    if not os.path.isfile(dest_path):
        shutil.copy2(incoming_path, dest_path)
        try:
            doc = json.load(open(incoming_path, encoding='utf-8'))
            n = len(doc.get('matches') or []) if isinstance(doc, dict) else (len(doc) if isinstance(doc, list) else 0)
        except Exception:
            n = 0
        print(f'  → {fname}: new file ({n} matches)')
        return {'prev': 0, 'incoming': n, 'total': n, 'added': n, 'updated': 0}

    try:
        existing = json.load(open(dest_path, encoding='utf-8'))
    except Exception:
        shutil.copy2(incoming_path, dest_path)
        print(f'  → {fname}: replaced unreadable destination')
        return {'prev': 0, 'incoming': 0, 'total': 0, 'added': 0, 'updated': 0}

    try:
        incoming = json.load(open(incoming_path, encoding='utf-8'))
    except Exception as exc:
        print(f'  ⚠️ Skipping unreadable incoming {incoming_path}: {exc}')
        return {'prev': 0, 'incoming': 0, 'total': 0, 'added': 0, 'updated': 0}

    merged, stats = merge_documents(existing, incoming)
    if merged == existing:
        return stats
    with open(dest_path, 'w', encoding='utf-8') as fh:
        json.dump(merged, fh, ensure_ascii=False, indent=2, default=str)
        fh.write('\n')
    print(
        f"  → {fname}: prev={stats['prev']} incoming={stats['incoming']} "
        f"-> total={stats['total']} (+{stats['added']} new, ~{stats['updated']} updated)"
    )
    return stats


def main(argv: Optional[List[str]] = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    if len(args) != 2:
        print('Usage: python3 tools/merge_daily_matches.py <dest.json> <incoming.json>', file=sys.stderr)
        return 2
    merge_file(args[0], args[1])
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
