"""Unit tests for user coupon / bet settlement engine and auto-settle API."""
from __future__ import annotations

import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools import settle_user_bets as sub  # noqa: E402


class TestSelectionValidation:
    @pytest.mark.parametrize('sel', [
        '1', 'X', '2', '1X', 'X2', '12',
        'BTTS YES', 'BTTS NO', 'btts yes',
        'OVER 2.5', 'UNDER 2.5', 'OVER 215.5', 'OVER 2.5 SETS', 'under 3.5 sets',
        'OVER 2', 'UNDER 4',
    ])
    def test_valid_selections(self, sel):
        assert sub.is_valid_bet_selection(sel) is True

    @pytest.mark.parametrize('sel', [
        '', 'HOME', 'AWAY', 'DRAW', 'OVER', 'OVER abc', '3', 'BTTS MAYBE', None, 123,
    ])
    def test_invalid_selections(self, sel):
        assert sub.is_valid_bet_selection(sel) is False


class TestEvaluateBet:
    def test_1x2_and_double_chance(self):
        assert sub.evaluate_bet('1', stake=10, odds=2.2, home_score=2, away_score=1) == ('won', '1', 12.0)
        assert sub.evaluate_bet('X', stake=10, odds=3.4, home_score=1, away_score=1) == ('won', 'X', 24.0)
        assert sub.evaluate_bet('2', stake=10, odds=2.5, home_score=2, away_score=1) == ('lost', '1', -10.0)
        assert sub.evaluate_bet('1X', stake=10, odds=1.4, home_score=1, away_score=1) == ('won', 'X', 4.0)
        assert sub.evaluate_bet('X2', stake=10, odds=1.6, home_score=0, away_score=2) == ('won', '2', 6.0)
        assert sub.evaluate_bet('12', stake=10, odds=1.3, home_score=1, away_score=1) == ('lost', 'X', -10.0)

    def test_over_under_including_push_void_and_sets(self):
        assert sub.evaluate_bet('OVER 2.5', stake=10, odds=1.95, home_score=2, away_score=1) == ('won', '1', 9.5)
        assert sub.evaluate_bet('UNDER 2.5', stake=10, odds=1.90, home_score=2, away_score=1) == ('lost', '1', -10.0)
        # Integer line exact hit = push -> void (0 profit)
        assert sub.evaluate_bet('OVER 2.0', stake=25, odds=1.85, home_score=1, away_score=1) == ('void', 'X', 0.0)
        assert sub.evaluate_bet('OVER 2.5 SETS', stake=10, odds=2.30, home_score=2, away_score=1) == ('won', '1', 13.0)

    def test_btts(self):
        assert sub.evaluate_bet('BTTS YES', stake=10, odds=1.80, home_score=1, away_score=2) == ('won', '2', 8.0)
        assert sub.evaluate_bet('BTTS YES', stake=10, odds=1.80, home_score=2, away_score=0) == ('lost', '1', -10.0)
        assert sub.evaluate_bet('BTTS NO', stake=10, odds=2.05, home_score=2, away_score=0) == ('won', '1', 10.5)

    def test_explicit_manual_status_override(self):
        assert sub.evaluate_bet('OVER 2.5', stake=15, odds=2.10, explicit_status='won') == ('won', None, 16.5)
        assert sub.evaluate_bet('OVER 2.5', stake=15, odds=2.10, explicit_status='lost') == ('lost', None, -15.0)
        assert sub.evaluate_bet('OVER 2.5', stake=15, odds=2.10, explicit_status='void') == ('void', None, 0.0)


class TestFinishedScoreLookupAndAutoSettle:
    def test_lookup_exact_date_offset_and_swapped_sides(self, tmp_path):
        store = {
            'k1': {
                'status': 'finished',
                'sport': 'football',
                'date': '2026-12-03',
                'home_team': 'Arsenal',
                'away_team': 'Chelsea',
                'score_home': 3,
                'score_away': 1,
            },
        }
        p = tmp_path / 'result_store.json'
        p.write_text(json.dumps(store), encoding='utf-8')
        idx, aliases = sub._load_finished_index(p, tmp_path / 'missing_aliases.json')

        assert sub.find_finished_score('Arsenal', 'Chelsea', '2026-12-03', 'football', idx, aliases) == (3, 1)
        # +/- 1 day tolerance
        assert sub.find_finished_score('Arsenal', 'Chelsea', '2026-12-02', 'football', idx, aliases) == (3, 1)
        # Swapped sides should swap returned score tuple
        assert sub.find_finished_score('Chelsea', 'Arsenal', '2026-12-03', 'football', idx, aliases) == (1, 3)

    def test_auto_settle_endpoint_returns_503_without_supabase(self, client):
        resp = client.post('/api/bets/auto-settle')
        assert resp.status_code == 503
