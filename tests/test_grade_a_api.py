"""Tests for /api/grade-a, /api/matches?grade=A, fair odds, and cross-provider Stripe lookup."""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime
from types import SimpleNamespace

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import api_server  # noqa: E402
import subscription_store  # noqa: E402

DAY = datetime.now().strftime('%Y-%m-%d')


@pytest.fixture
def grade_a_env(tmp_path, monkeypatch):
    res_dir = tmp_path / 'results'
    res_dir.mkdir()
    matches = [
        {
            'homeTeam': 'Alpha FC',
            'awayTeam': 'Beta FC',
            'time': '18:00',
            'date': DAY,
            'sport': 'football',
            'league': 'Test Liga',
            'competitionType': 'league',
            'predictionGrade': 'A',
            'qualifies': True,
            'odds': {'home': 1.90, 'draw': 3.50, 'away': 4.10, 'bookmaker': 'Pinnacle'},
            'scoring': {'pick': '1', 'prob': 56.0, 'ev': 0.06, 'edge': 4.2, 'kelly': 1.5, 'confidence': 75, 'dataQuality': 0.9},
            'picklyEngine': {'version': 'pickly_v2', 'model': 'poisson_dixon_coles'},
        },
        {
            'homeTeam': 'Friendly A',
            'awayTeam': 'Friendly B',
            'time': '16:00',
            'date': DAY,
            'sport': 'football',
            'league': 'Club Friendly',
            'competitionType': 'friendly',
            'predictionGrade': 'A',
            'qualifies': True,
            'odds': {'home': 1.80, 'draw': 3.60, 'away': 4.20},
            'scoring': {'pick': '1', 'prob': 58.0, 'ev': 0.04, 'edge': 3.0},
        },
        {
            'homeTeam': 'Gamma FC',
            'awayTeam': 'Delta FC',
            'time': '17:00',
            'date': DAY,
            'sport': 'football',
            'league': 'Test Liga',
            'competitionType': 'league',
            'predictionGrade': 'B',
            'qualifies': True,
            'odds': {'home': 2.00, 'draw': 3.30, 'away': 3.70},
            'scoring': {'pick': '1', 'prob': 52.0, 'ev': 0.03, 'edge': 2.0},
        },
        {
            'homeTeam': 'Hoops One',
            'awayTeam': 'Hoops Two',
            'time': '20:00',
            'date': DAY,
            'sport': 'basketball',
            'league': 'Test Basket',
            'competitionType': 'league',
            'predictionGrade': 'A',
            'qualifies': True,
            'odds': {'home': 1.65, 'away': 2.30},
            'scoring': {'pick': '1', 'prob': 63.0, 'ev': 0.04, 'edge': 3.1},
        },
    ]
    (res_dir / f'matches_{DAY}_football_forebet.json').write_text(json.dumps(matches[:3]), encoding='utf-8')
    (res_dir / f'matches_{DAY}_basketball_forebet.json').write_text(json.dumps([matches[3]]), encoding='utf-8')

    import odds_movement as om
    (res_dir / f'odds_snapshots_{DAY}_engine.json').write_text(
        json.dumps({
            'football|Alpha FC vs Beta FC': [
                {'ts': f'{DAY}T07:05:00Z', 'home': 2.15, 'draw': 3.35, 'away': 3.60},
                {'ts': f'{DAY}T14:10:00Z', 'home': 1.90, 'draw': 3.50, 'away': 4.10},
            ],
        }),
        encoding='utf-8',
    )
    (res_dir / f'odds_causes_{DAY}.json').write_text(
        json.dumps({
            'date': DAY,
            'movers': {
                'football|Alpha FC vs Beta FC': {
                    'sport': 'football',
                    'homeTeam': 'Alpha FC',
                    'awayTeam': 'Beta FC',
                    'side': 'home',
                    'morningOdds': 2.15,
                    'afternoonOdds': 1.90,
                    'cause': {'category': 'confirmed_xi', 'summary': 'Key striker confirmed.'},
                },
            },
        }),
        encoding='utf-8',
    )
    monkeypatch.setattr(api_server, 'RESULTS_DIR', str(res_dir))
    monkeypatch.setattr(api_server, 'SUPABASE_AVAILABLE', False)
    monkeypatch.setattr(api_server, 'resolve_logos_for_page', lambda *_a, **_k: None)
    monkeypatch.setattr(api_server, '_apply_availability', lambda *_a, **_k: None)
    monkeypatch.setattr(om, 'ROOT', str(tmp_path))
    om._CTX.clear()
    api_server.app.config['TESTING'] = True
    return api_server.app.test_client()


def test_grade_a_endpoint_masks_for_free_user(grade_a_env, monkeypatch):
    monkeypatch.setattr(api_server, '_current_user_is_subscriber', lambda: False)
    resp = grade_a_env.get(f'/api/grade-a?date={DAY}')
    assert resp.status_code == 200
    body = resp.get_json()
    assert body['isSubscriber'] is False
    # Friendly excluded; Alpha FC + Hoops One remain
    assert body['summary']['total'] == 2
    assert body['sportCounts'] == {'football': 1, 'basketball': 1}
    assert body['summary']['dropsForPick'] == 1
    assert body['summary']['withCause'] == 1
    for m in body['matches']:
        assert m['locked'] is True
        assert m['homeTeam'] == ''
        assert m['awayTeam'] == ''
        assert m['odds']['home'] is None
        assert m['oddsMove'] is None
        assert m['squadAnalysis'] is None
        assert m['picklyEngine'] is None
        assert m['fairOdds'] is None
        assert m['bookmakerVigPct'] is None


def test_grade_a_endpoint_unlocks_for_subscriber(grade_a_env, monkeypatch):
    monkeypatch.setattr(api_server, '_current_user_is_subscriber', lambda: True)
    resp = grade_a_env.get(f'/api/grade-a?date={DAY}')
    assert resp.status_code == 200
    body = resp.get_json()
    assert body['isSubscriber'] is True
    assert len(body['matches']) == 2
    fb = next(m for m in body['matches'] if m['sport'] == 'football')
    assert fb['homeTeam'] == 'Alpha FC'
    assert fb.get('locked') is not True
    assert fb['odds']['home'] == 1.90
    assert isinstance(fb['fairOdds'], float) and fb['fairOdds'] > 1.90
    assert isinstance(fb['bookmakerVigPct'], float) and fb['bookmakerVigPct'] > 0
    assert fb['oddsMove']['stance'] == 'with'
    assert fb['oddsMove']['morningOdds'] == 2.15
    assert fb['oddsMove']['afternoonOdds'] == 1.90
    assert fb['oddsMove']['cause']['category'] == 'confirmed_xi'


def test_matches_grade_filter_and_board_priority(grade_a_env, monkeypatch):
    monkeypatch.setattr(api_server, '_current_user_is_subscriber', lambda: True)
    board = grade_a_env.get(f'/api/matches?date={DAY}&sort=board').get_json()
    assert board['gradeCounts'].get('A') == 3
    assert board['gradeCounts'].get('B') == 1
    # Grade A placed ahead of Grade B even when Grade B has earlier kickoff (17:00 vs 18:00)
    fb_rows = [m for m in board['data'] if m['sport'] == 'football']
    assert fb_rows[-1]['predictionGrade'] == 'B'

    only_a = grade_a_env.get(f'/api/matches?date={DAY}&grade=A').get_json()
    assert len(only_a['data']) == 3
    assert all(m['predictionGrade'] == 'A' for m in only_a['data'])


def test_stripe_cross_provider_email_fallback():
    class FakeStripe:
        class Customer:
            @staticmethod
            def search(query, limit=5):
                return SimpleNamespace(data=[])

            @staticmethod
            def list(email=None, limit=10):
                return SimpleNamespace(data=[
                    {'id': 'cus_inactive', 'email': email, 'metadata': {'user_id': 'old_uid_1'}},
                    {'id': 'cus_active', 'email': email, 'metadata': {'user_id': 'old_uid_2'}},
                ])

        class Subscription:
            @staticmethod
            def list(customer, status='all', limit=1):
                if customer == 'cus_active' and status == 'active':
                    return SimpleNamespace(data=[{'id': 'sub_live', 'status': 'active'}])
                return SimpleNamespace(data=[])

    cid = subscription_store._find_stripe_customer_id(FakeStripe, 'new_fb_uid', email='owner@pickly.app')
    assert cid == 'cus_active'
