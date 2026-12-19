"""Unit tests for Over/Under, BTTS & Sets O/U analytical engine and API feed."""
from __future__ import annotations

import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools import totals_btts as tb
import totals_feed as tf


def _mk_games(scores, venue='home'):
    out = []
    for i, (s, c) in enumerate(scores):
        out.append({
            'date': f'2026-11-{20 - i:02d}',
            'venue': venue if i % 2 == 0 else ('away' if venue == 'home' else 'home'),
            'opponent': f'opp{i}',
            'scored': s,
            'conceded': c,
            'total': s + c,
            'btts': s > 0 and c > 0,
            'score': f'{s}-{c}',
        })
    return out


class TestMathAndOdds:
    def test_american_to_decimal(self):
        assert tb.american_to_decimal(-110) == pytest.approx(1.909, abs=0.005)
        assert tb.american_to_decimal(120) == pytest.approx(2.20, abs=0.005)
        assert tb.american_to_decimal(1.85) == 1.85
        assert tb.american_to_decimal(None) is None

    def test_remove_vig(self):
        fa, fb, vig = tb.remove_vig_two_way(1.91, 1.91)
        assert fa == pytest.approx(0.5, abs=0.001)
        assert fb == pytest.approx(0.5, abs=0.001)
        assert vig == pytest.approx(4.71, abs=0.1)

    def test_poisson_over_half_and_integer_line(self):
        po, pu = tb.poisson_over_prob(2.5, 3.2)
        assert 0.60 < po < 0.70 and po + pu == pytest.approx(1.0)
        # Integer line pushes excluded cleanly
        po2, pu2 = tb.poisson_over_prob(2.0, 3.0)
        assert po2 + pu2 == pytest.approx(1.0) and po2 > pu2


class TestAnalyzers:
    def test_football_over_2_5_detects_grade_a_value(self):
        # High-scoring teams averaging ~3.8 goals vs bookmaker 2.5 at 2.00
        hg = _mk_games([(3, 1), (2, 2), (3, 2), (2, 1), (4, 1), (2, 1), (3, 1), (2, 2)], 'home')
        ag = _mk_games([(2, 2), (1, 3), (2, 1), (3, 1), (2, 2), (1, 2), (3, 2), (2, 1)], 'away')
        h2h = [{'date': '2026-09-01', 'score': '3-1', 'total': 4, 'btts': True},
               {'date': '2026-04-01', 'score': '2-2', 'total': 4, 'btts': True},
               {'date': '2025-11-01', 'score': '2-1', 'total': 3, 'btts': True}]
        res = tb.analyze_over_under(
            sport='football', market_type='over_under',
            line=2.5, over_odds=2.00, under_odds=1.88, bookmaker='pinnacle',
            home_games=hg, away_games=ag, h2h_games=h2h,
            forebet={'avgGoals': 3.4, 'exactScore': '2-1'},
        )
        assert res is not None
        assert res['side'] == 'OVER'
        assert res['grade'] == 'A'
        assert res['edgePct'] >= 6.0
        assert res['forebetAgrees'] is True
        assert res['h2hAgrees'] is True

    def test_football_btts_detects_yes_edge(self):
        hg = _mk_games([(2, 1), (1, 1), (3, 2), (2, 2), (1, 2), (2, 1), (1, 1)], 'home')
        ag = _mk_games([(1, 2), (2, 1), (1, 1), (2, 2), (1, 3), (2, 1), (1, 1)], 'away')
        h2h = [{'date': '2026-08-01', 'score': '2-1', 'total': 3, 'btts': True},
               {'date': '2026-02-01', 'score': '1-1', 'total': 2, 'btts': True},
               {'date': '2025-09-01', 'score': '2-2', 'total': 4, 'btts': True}]
        res = tb.analyze_btts(
            yes_odds=2.05, no_odds=1.82, bookmaker='bet365',
            home_games=hg, away_games=ag, h2h_games=h2h,
            forebet={'exactScore': '2-1'},
        )
        assert res is not None
        assert res['market'] == 'btts'
        assert res['side'] == 'YES'
        assert res['grade'] == 'A'

    def test_tennis_sets_over_2_5(self):
        # Both players frequently go 3 sets (2-1 / 1-2) vs generous +135 (2.35) Over 2.5 sets
        hg = _mk_games([(2, 1), (1, 2), (2, 1), (2, 1), (2, 0), (1, 2), (2, 1)], 'home')
        ag = _mk_games([(1, 2), (2, 1), (2, 1), (1, 2), (2, 1), (2, 0), (1, 2)], 'away')
        h2h = [{'date': '2026-09-01', 'score': '2-1', 'total': 3, 'btts': True},
               {'date': '2026-05-01', 'score': '1-2', 'total': 3, 'btts': True},
               {'date': '2026-01-01', 'score': '2-1', 'total': 3, 'btts': True}]
        res = tb.analyze_over_under(
            sport='tennis', market_type='sets_ou',
            line=2.5, over_odds=2.35, under_odds=1.62, bookmaker='pinnacle',
            home_games=hg, away_games=ag, h2h_games=h2h,
            forebet={'exactScore': '2-1'},
        )
        assert res is not None
        assert res['market'] == 'sets_ou'
        assert res['side'] == 'OVER'
        assert res['pickLabel'] == 'OVER 2.5 sets'

    def test_basketball_points_under_gaussian(self):
        # Slow-paced teams averaging ~140 pts vs 156.5 line
        hg = _mk_games([(70, 68), (72, 65), (69, 71), (74, 66), (68, 67), (71, 70), (66, 68)], 'home')
        ag = _mk_games([(68, 72), (65, 70), (70, 69), (67, 73), (64, 71), (72, 68), (69, 67)], 'away')
        res = tb.analyze_over_under(
            sport='basketball', market_type='over_under',
            line=156.5, over_odds=1.88, under_odds=1.94, bookmaker='pinnacle',
            home_games=hg, away_games=ag, h2h_games=[],
            forebet={'avgGoals': 141.0, 'exactScore': '72-69'},
        )
        assert res is not None
        assert res['side'] == 'UNDER'
        assert res['expectedTotal'] < 148.0


class TestSettlementAndPaywall:
    def test_settle_over_under_push_and_btts(self):
        assert tb.settle_pick({'market': 'over_under', 'line': 2.5, 'side': 'OVER'}, 2, 1)['status'] == 'won'
        assert tb.settle_pick({'market': 'over_under', 'line': 2.5, 'side': 'OVER'}, 1, 1)['status'] == 'lost'
        assert tb.settle_pick({'market': 'over_under', 'line': 2.0, 'side': 'OVER'}, 1, 1)['status'] == 'void'
        assert tb.settle_pick({'market': 'btts', 'side': 'YES'}, 1, 1)['status'] == 'won'
        assert tb.settle_pick({'market': 'btts', 'side': 'NO'}, 2, 0)['status'] == 'won'

    def test_totals_feed_masks_pending_grade_a_for_visitors(self, tmp_path):
        data = {
            'updatedAt': '2026-12-03T12:00:00Z',
            'days': [{
                'date': '2026-12-03',
                'picks': [
                    {'id': 'a1', 'date': '2026-12-03', 'sport': 'football', 'league': 'EPL',
                     'home': 'Arsenal', 'away': 'Chelsea', 'market': 'over_under', 'line': 2.5,
                     'side': 'OVER', 'grade': 'A', 'edgePct': 8.5, 'result': None},
                    {'id': 'b1', 'date': '2026-12-03', 'sport': 'football', 'league': 'EPL',
                     'home': 'Liverpool', 'away': 'Everton', 'market': 'btts', 'line': None,
                     'side': 'YES', 'grade': 'B', 'edgePct': 4.5, 'result': None},
                ],
            }],
            'record': {'all': {'n': 0}},
        }
        p = tmp_path / 'totals_btts.json'
        p.write_text(json.dumps(data), encoding='utf-8')

        visitor = tf.load_totals(is_subscriber=False, path=p)
        assert visitor['days'][0]['locked'] == 1
        assert visitor['days'][0]['picks'][0]['locked'] is True
        assert 'home' not in visitor['days'][0]['picks'][0]
        assert visitor['days'][0]['picks'][1]['locked'] is False

        sub = tf.load_totals(is_subscriber=True, path=p)
        assert sub['days'][0]['locked'] == 0
        assert sub['days'][0]['picks'][0]['home'] == 'Arsenal'


class TestLineGuardsAndCoverageTables:
    def test_rejects_below_minimum_bookmaker_lines(self):
        hg = _mk_games([(3, 1), (2, 1), (3, 0), (2, 2), (4, 1), (2, 1)], 'home')
        ag = _mk_games([(2, 1), (1, 2), (2, 1), (3, 1), (2, 0), (1, 2)], 'away')
        # Football line 1.5 is below MIN_LINE_BY_SPORT['football'] (2.0)
        assert tb.analyze_over_under(
            sport='football', market_type='over_under',
            line=1.5, over_odds=1.70, under_odds=2.10, bookmaker='pinnacle',
            home_games=hg, away_games=ag, h2h_games=[], forebet=None,
        ) is None
        # Hockey line 3.5 is below MIN_LINE_BY_SPORT['hockey'] (4.5)
        assert tb.analyze_over_under(
            sport='hockey', market_type='over_under',
            line=3.5, over_odds=1.75, under_odds=2.05, bookmaker='pinnacle',
            home_games=hg, away_games=ag, h2h_games=[], forebet=None,
        ) is None

    def test_prop_matchup_filter_blocks_corners_and_partial_innings(self):
        assert tb._PROP_MATCHUP_RE.search('Al Duhail (Corners)') is not None
        assert tb._PROP_MATCHUP_RE.search('Aguilas de Mexicali (7 Innings)') is not None
        assert tb._PROP_MATCHUP_RE.search('Arsenal') is None

    def test_coverage_tables_attached_with_exact_hit_miss_push(self):
        hg = _mk_games([(2, 1), (1, 1), (3, 0), (0, 1), (2, 0)], 'home')
        ag = _mk_games([(2, 2), (3, 1), (1, 0), (2, 1), (1, 1)], 'away')
        h2h = [
            {'date': '2026-09-01', 'score': '2-1', 'total': 3, 'btts': True},
            {'date': '2026-04-01', 'score': '1-1', 'total': 2, 'btts': True},
        ]
        res = tb.analyze_over_under(
            sport='football', market_type='over_under',
            line=2.5, over_odds=2.10, under_odds=1.80, bookmaker='pinnacle',
            home_games=hg, away_games=ag, h2h_games=h2h,
            forebet={'avgGoals': 3.2, 'exactScore': '2-1'},
        )
        assert res is not None
        cov = res['stats']['coverage']
        assert cov['homeN'] == 5 and cov['awayN'] == 5 and cov['h2hN'] == 2
        assert len(res['stats']['homeRecent']) == 5
        assert len(res['stats']['awayRecent']) == 5
        assert len(res['stats']['h2hRecent']) == 2
        statuses = {r['status'] for r in res['stats']['homeRecent']}
        assert statuses <= {'hit', 'miss', 'push'}

    def test_grade_a_restricted_to_profitable_markets_sports_and_sides(self):
        # Basketball O/U with strong edge caps at Grade B (never A)
        hg_bb = _mk_games([(70, 68), (72, 65), (69, 71), (74, 66), (68, 67), (71, 70), (66, 68)], 'home')
        ag_bb = _mk_games([(68, 72), (65, 70), (70, 69), (67, 73), (64, 71), (72, 68), (69, 67)], 'away')
        res_bb = tb.analyze_over_under(
            sport='basketball', market_type='over_under',
            line=156.5, over_odds=1.88, under_odds=1.94, bookmaker='pinnacle',
            home_games=hg_bb, away_games=ag_bb, h2h_games=[],
            forebet={'avgGoals': 140.0, 'exactScore': '70-68'},
        )
        assert res_bb is not None and res_bb['grade'] == 'B'

        # Hockey O/U with strong edge caps at Grade B (never A)
        hg_hk = _mk_games([(4, 3), (5, 2), (4, 3), (3, 4), (5, 3), (4, 2), (4, 3)], 'home')
        ag_hk = _mk_games([(3, 4), (4, 3), (5, 2), (4, 3), (3, 4), (4, 3), (5, 2)], 'away')
        res_hk = tb.analyze_over_under(
            sport='hockey', market_type='over_under',
            line=5.5, over_odds=2.00, under_odds=1.88, bookmaker='pinnacle',
            home_games=hg_hk, away_games=ag_hk, h2h_games=[],
            forebet={'avgGoals': 7.0, 'exactScore': '4-3'},
        )
        assert res_hk is not None and res_hk['grade'] == 'B'

        # Volleyball sets_ou caps at Grade B (only tennis sets_ou can earn A)
        hg_vb = _mk_games([(3, 2), (2, 3), (3, 2), (3, 2), (2, 3), (3, 2), (3, 2)], 'home')
        ag_vb = _mk_games([(2, 3), (3, 2), (3, 2), (2, 3), (3, 2), (3, 2), (2, 3)], 'away')
        res_vb = tb.analyze_over_under(
            sport='volleyball', market_type='sets_ou',
            line=3.5, over_odds=2.10, under_odds=1.75, bookmaker='pinnacle',
            home_games=hg_vb, away_games=ag_vb, h2h_games=[],
            forebet={'exactScore': '3-2'},
        )
        assert res_vb is not None and res_vb['grade'] == 'B'

        # Football BTTS NO caps at Grade B (only BTTS YES can earn A)
        hg_no = _mk_games([(1, 0), (0, 0), (2, 0), (0, 1), (1, 0), (0, 0), (2, 0)], 'home')
        ag_no = _mk_games([(0, 1), (0, 0), (1, 0), (0, 2), (0, 1), (1, 0), (0, 0)], 'away')
        res_no = tb.analyze_btts(
            yes_odds=1.80, no_odds=2.10, bookmaker='pinnacle',
            home_games=hg_no, away_games=ag_no, h2h_games=[],
            forebet={'exactScore': '1-0'},
        )
        assert res_no is not None and res_no['side'] == 'NO' and res_no['grade'] == 'B'
