"""Unit tests for PicklyPro Continuous Self-Learning Engine."""
from __future__ import annotations

import json
import math
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pickly_self_learn as psl  # noqa: E402


def _make_synthetic_games(n: int = 240, sport: str = 'football'):
    games = []
    teams = ['alpha', 'beta', 'gamma', 'delta', 'epsilon', 'zeta']
    for i in range(n):
        day = f'2026-{(i // 28) + 1:02d}-{(i % 28) + 1:02d}'
        hi = i % len(teams)
        ai = (i + 1 + (i // 6)) % len(teams)
        if hi == ai:
            ai = (ai + 1) % len(teams)
        if hi < ai:
            sh, sa, w = 2, 0, 'home'
        elif i % 5 == 0 and sport == 'football':
            sh, sa, w = 1, 1, 'draw'
        else:
            sh, sa, w = 0, 2, 'away'
        games.append({
            'date': day, 'sport': sport,
            'home': teams[hi].title(), 'away': teams[ai].title(),
            'hk': teams[hi], 'ak': teams[ai],
            'sh': float(sh), 'sa': float(sa), 'winner': w,
        })
    return games


class TestChronologicalSplit:
    def test_strict_date_ordering_no_leakage(self):
        rows = _make_synthetic_games(100)
        train, test, cutoff = psl._chronological_split(rows, train_frac=0.75)
        assert train and test
        assert max(r['date'] for r in train) < cutoff
        assert min(r['date'] for r in test) >= cutoff


class TestOptimizers:
    def test_elo_and_core_optimization(self):
        games = _make_synthetic_games(240, 'football')
        _, _, cutoff = psl._chronological_split(games, 0.75)
        elo = psl.optimize_elo(games, cutoff, 'football', two_way=False, has_draws_in_data=True)
        assert elo['k_factor'] in (12.0, 18.0, 24.0, 32.0, 40.0)
        assert elo['test_log_loss'] < 1.5
        snaps = psl._build_rolling_snapshots(games, two_way=False)
        core = psl.optimize_core('football', snaps, cutoff, two_way=False, has_draws=True)
        assert core['base_home'] > 0 and core['base_away'] > 0
        assert core['test_log_loss'] < 1.5

    def test_ensemble_optimization_improves_logloss(self):
        # Construct rows where market is informative and sofascore is noisy/overconfident
        rows = []
        for i in range(180):
            day = f'2026-{(i // 28) + 1:02d}-{(i % 28) + 1:02d}'
            target = 0 if i % 3 != 2 else 2
            mkt = (0.78, 0.0, 0.22) if target == 0 else (0.24, 0.0, 0.76)
            weak = (0.50, 0.0, 0.50)
            noisy_ss = (0.05, 0.0, 0.95) if target == 0 else (0.95, 0.0, 0.05)
            rows.append({
                'date': day, 'home': f'H{i}', 'away': f'A{i}', 'target': target,
                'signals': {'market': mkt, 'form10': weak, 'stat_model': weak},
                'ss_raw': noisy_ss,
                'odds': (1.28, 0.0, 4.5) if target == 0 else (4.2, 0.0, 1.32),
                'forebet': None,
            })
        res = psl.optimize_ensemble('tennis', rows)
        assert res is not None
        assert res['weights']['market'] > res['weights']['form10']
        assert res['weights']['sofascore'] <= psl.MAX_SOFASCORE_WEIGHT
        assert res['temperature'] >= psl.MIN_FINAL_TEMP
        assert res['sofascore_temp'] >= 2.5
        assert res['metrics']['challenger']['log_loss'] <= res['metrics']['default']['log_loss']

    def test_hockey_3way_signals_projected_to_2way_ot_targets(self):
        rows = []
        for i in range(200):
            day = f'2026-{(i // 28) + 1:02d}-{(i % 28) + 1:02d}'
            target = 0 if i % 5 != 0 else 2  # 2-way OT/SO winners only (no draws)
            mkt3 = (0.58, 0.24, 0.18) if target == 0 else (0.18, 0.24, 0.58)
            weak3 = (0.38, 0.24, 0.38)
            fb3 = (0.46, 0.24, 0.30) if target == 0 else (0.32, 0.24, 0.44)
            rows.append({
                'date': day, 'home': f'H{i}', 'away': f'A{i}', 'target': target,
                'signals': {'market': mkt3, 'form10': weak3, 'stat_model': weak3},
                'ss_raw': None,
                'odds': (1.70, 4.0, 4.8) if target == 0 else (4.8, 4.0, 1.70),
                'forebet': fb3,
            })
        res = psl.optimize_ensemble('hockey', rows)
        assert res is not None
        assert res['data_two_way'] is True
        assert res['weights']['market'] >= 0.25
        assert res['metrics']['challenger']['bets'] == 0
        assert res['metrics']['challenger_mkt']['n'] == res['metrics']['market']['n']
        assert res['metrics']['forebet_mkt']['n'] == res['metrics']['market']['n']


class TestPromotionGate:
    def test_promotes_when_strictly_better(self):
        cand = {
            'test_n': 120,
            'metrics': {
                'challenger': {'log_loss': 0.610},
                'default': {'log_loss': 0.640},
                'champion': {'log_loss': 0.625},
            },
        }
        ok, reason = psl.evaluate_promotion('tennis', cand, {'weights': {'market': 1.0}})
        assert ok is True
        assert 'beat_champion' in reason

    def test_rejects_when_worse_or_too_small(self):
        worse = {
            'test_n': 120,
            'metrics': {
                'challenger': {'log_loss': 0.630},
                'default': {'log_loss': 0.620},
                'champion': {'log_loss': 0.625},
            },
        }
        ok, reason = psl.evaluate_promotion('tennis', worse, {'weights': {'market': 1.0}})
        assert ok is False
        assert 'kept_champion' in reason

        small = {
            'test_n': 25,
            'metrics': {'challenger': {'log_loss': 0.500}, 'default': {'log_loss': 0.700}},
        }
        ok2, reason2 = psl.evaluate_promotion('rugby', small, None)
        assert ok2 is False
        assert 'insufficient_test_n' in reason2

    def test_end_to_end_learning_writes_params_and_report(self, tmp_path):
        games = _make_synthetic_games(200, 'tennis')
        rs = {}
        for i, g in enumerate(games):
            rs[f'https://example.com/{i}'] = {
                'status': 'finished', 'sport': 'tennis',
                'date': g['date'], 'home_team': g['home'], 'away_team': g['away'],
                'score_home': 2 if g['winner'] == 'home' else 0,
                'score_away': 0 if g['winner'] == 'home' else 2,
                'winner': g['winner'],
            }
        rs_path = tmp_path / 'result_store.json'
        rs_path.write_text(json.dumps(rs), encoding='utf-8')
        res_dir = tmp_path / 'results'
        res_dir.mkdir()
        out_p = tmp_path / 'learned.json'
        rep_p = tmp_path / 'report.md'
        res = psl.run_learning(
            result_store_path=str(rs_path),
            results_dir=str(res_dir),
            out_path=str(out_p),
            report_path=str(rep_p),
            sports=['tennis'],
            promote=True,
        )
        assert out_p.exists() and rep_p.exists()
        assert 'tennis' in res['payload']['sports']


def test_sos_signal_loaded_and_combat_cricket_supported(tmp_path):
    assert 'mma' in psl.SUPPORTED_SPORTS
    assert 'boxing' in psl.SUPPORTED_SPORTS
    assert 'cricket' in psl.SUPPORTED_SPORTS
    assert 'sos' in psl.DEFAULT_PRIOR_WEIGHTS['default']
    assert 'sos' in psl.DEFAULT_PRIOR_WEIGHTS['tennis']

    # Winner-only MMA result_store records (no numeric score) must be accepted
    rs_mma = {}
    for i in range(180):
        day = f'2026-{(i // 28) + 1:02d}-{(i % 28) + 1:02d}'
        w = 'home' if i % 3 != 0 else 'away'
        rs_mma[f'https://example.com/mma/{i}'] = {
            'status': 'finished', 'sport': 'mma',
            'date': day, 'home_team': f'FighterH{i % 6}', 'away_team': f'FighterA{(i + 1) % 6}',
            'score_home': None, 'score_away': None, 'winner': w,
        }
    rs_path = tmp_path / 'result_store.json'
    rs_path.write_text(json.dumps(rs_mma), encoding='utf-8')
    res_dir = tmp_path / 'results'
    res_dir.mkdir()

    # Synthetic pickly_engine rows with sub_models.sos for MMA
    rows = []
    for i in range(180):
        day = f'2026-{(i // 28) + 1:02d}-{(i % 28) + 1:02d}'
        w = 'home' if i % 3 != 0 else 'away'
        sos_h = 74.0 if w == 'home' else 26.0
        rows.append({
            'homeTeam': f'FighterH{i % 6}', 'awayTeam': f'FighterA{(i + 1) % 6}',
            'matchUrl': f'https://example.com/mma/{i}',
            'source': 'pickly_engine',
            'odds': {'home': 1.45 if w == 'home' else 2.85, 'away': 2.85 if w == 'home' else 1.45},
            'picklyEngine': {
                'sub_models': {
                    'stat_model': {'home': 52.0, 'away': 48.0},
                    'sos': {'home': sos_h, 'away': 100.0 - sos_h},
                }
            },
        })
    (res_dir / 'matches_2026-01-01_mma_pickly.json').write_text(
        json.dumps({'source': 'pickly_engine', 'matches': rows}), encoding='utf-8'
    )
    by_sport, by_url, by_key = psl.load_result_store(str(rs_path))
    assert len(by_sport['mma']) == 180
    ens = psl.load_ensemble_rows(str(res_dir), by_url, by_key, {}, {}, {})
    assert len(ens['mma']) == 180
    assert 'sos' in ens['mma'][0]['signals']
    opt = psl.optimize_ensemble('mma', ens['mma'])
    assert opt is not None and 'sos' in opt['weights'] and opt['weights']['sos'] > 0

