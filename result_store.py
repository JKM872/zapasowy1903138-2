#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Result Store — Persistent storage for match results
=====================================================

Accumulates match results across multiple check_results.py runs.
Used by prediction_evaluator.py for backtesting.

File: outputs/result_store.json
Format: {match_url: {status, score_home, score_away, winner, checked_at, sport}}
"""

import json
import os
import re
from datetime import datetime
from typing import Any, Dict, Optional

VOID_STATUS_WORDS = (
    'retired', 'walkover', 'canceled', 'cancelled', 'abandoned',
    'postponed', 'awarded', 'defaulted', 'interrupted',
)
_SCORE_PAIR_RE = re.compile(r'^(\d+)\s*[-:]\s*(\d+)$')


def is_void_status(status: Any) -> bool:
    """Return True if a SofaScore status dict or string indicates void/retired/abandoned."""
    if isinstance(status, dict):
        parts = [str(status.get('type') or ''), str(status.get('description') or '')]
    else:
        parts = [str(status or '')]
    blob = ' '.join(parts).lower()
    return any(w in blob for w in VOID_STATUS_WORDS)


def is_plausible_score(sport: Any, score_home: Any, score_away: Any) -> bool:
    """Reject impossible partial mid-game scores (e.g. Q1 basketball, Set-1 volleyball/tennis)."""
    if not sport or score_home is None or score_away is None or score_home == '' or score_away == '':
        return True
    try:
        a, b = int(score_home), int(score_away)
    except (TypeError, ValueError):
        return True
    hi = max(a, b)
    sp = str(sport).strip().lower()
    if sp == 'basketball' and (hi < 45 or a == b):
        return False
    if sp in ('volleyball', 'table_tennis') and (hi < 3 or a == b):
        return False
    if sp == 'tennis' and (hi < 2 or a == b):
        return False
    if sp == 'handball' and hi < 15:
        return False
    return True


def is_plausible_score_str(sport: Any, score: Any) -> bool:
    """Convenience wrapper accepting '84-86' or '84:86' score strings."""
    if score is None or score == '':
        return True
    m = _SCORE_PAIR_RE.match(str(score).strip())
    if not m:
        return True
    return is_plausible_score(sport, m.group(1), m.group(2))


STORE_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    'outputs', 'result_store.json'
)


class ResultStore:
    """Thread-safe persistent result store."""

    def __init__(self, path: str = STORE_PATH):
        self.path = path
        self._data: Dict[str, Dict[str, Any]] = {}
        self._load()

    def _load(self):
        if os.path.isfile(self.path):
            try:
                with open(self.path, 'r', encoding='utf-8') as f:
                    self._data = json.load(f)
            except (json.JSONDecodeError, OSError):
                self._data = {}

    def save(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, 'w', encoding='utf-8') as f:
            json.dump(self._data, f, ensure_ascii=False, indent=1)

    def add_result(self, match_url: str, result: Dict[str, Any],
                   sport: str = '', home_team: str = '', away_team: str = '',
                   date: str = '') -> bool:
        """Add or update a result. Returns True if new/updated."""
        if not match_url:
            return False

        if result.get('status') == 'finished':
            if not is_plausible_score(sport, result.get('score_home'), result.get('score_away')):
                return False

        existing = self._data.get(match_url)
        if existing and existing.get('status') == 'finished':
            if is_plausible_score(existing.get('sport') or sport,
                                  existing.get('score_home'), existing.get('score_away')):
                return False  # Already have valid final result

        entry: Dict[str, Any] = {
            'status': result.get('status', 'unknown'),
            'score_home': result.get('score_home'),
            'score_away': result.get('score_away'),
            'winner': result.get('winner'),
            # Persisted so settling never has to infer it. Its absence meant
            # every result read back from here was judged against a missing
            # name and recorded as a loss.
            'winner_name': result.get('winner_name'),
            'checked_at': datetime.now().isoformat(),
            'sport': sport,
            'home_team': home_team,
            'away_team': away_team,
            'date': date,
            # Which resolver produced this, and whether it had to mirror the
            # source's home/away to match ours. Dropping these made a bad batch
            # impossible to tell from a good one: an entry written in the wrong
            # orientation looks exactly like a correct one, and cleaning up
            # after the schema fix meant deleting 70k rows instead of 740.
            'source': result.get('source'),
            'orientation_flipped': result.get('orientation_flipped'),
        }

        self._data[match_url] = entry
        return True

    def get_result(self, match_url: str) -> Optional[Dict[str, Any]]:
        return self._data.get(match_url)

    def get_all_finished(self) -> Dict[str, Dict[str, Any]]:
        return {url: r for url, r in self._data.items()
                if r.get('status') == 'finished'}

    def stats(self) -> Dict[str, int]:
        total = len(self._data)
        finished = sum(1 for r in self._data.values() if r.get('status') == 'finished')
        pending = sum(1 for r in self._data.values() if r.get('status') in ('not_finished', 'no_score'))
        errors = sum(1 for r in self._data.values() if r.get('status') == 'error')
        return {'total': total, 'finished': finished, 'pending': pending, 'errors': errors}

    def __len__(self):
        return len(self._data)

    def __contains__(self, match_url: str):
        return match_url in self._data
