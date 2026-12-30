"""Tests for Pinnacle multi-book comparator, professional squad analysis, and upgraded Engine emails."""
from __future__ import annotations

import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import email_notifier as en
import odds_movement as om
from tools import odds_compare as oc
from tools import squad_analysis as sa


def _q(slug, name, is_sharp, h, d, a, vig):
    return {
        'slug': slug, 'name': name, 'isSharp': is_sharp,
        'home': {'odds': h, 'opening': h + 0.1, 'movement': 'DOWN', 'changePct': -2.0},
        'draw': {'odds': d, 'opening': d, 'movement': None, 'changePct': 0.0} if d else None,
        'away': {'odds': a, 'opening': a, 'movement': None, 'changePct': 0.0},
        'homeOdds': h, 'drawOdds': d, 'awayOdds': a, 'vigPct': vig,
    }


def test_compute_comparison_pinnacle_benchmark_and_best_prices():
    quotes = [
        _q('bwin', 'Bwin', False, 4.50, 3.10, 1.80, 10.04),
        _q('1xbet', '1xBet', False, 4.50, 3.00, 1.83, 10.20),
        _q('pinnacle', 'Pinnacle', True, 4.30, 3.00, 1.80, 12.14),
    ]
    comp = oc.compute_comparison(quotes, sport='football')
    assert comp['bookmakerCount'] == 3
    assert comp['sharpBenchmark'] == 'Pinnacle'
    # Pinnacle is always sorted first
    assert comp['bookmakers'][0]['slug'] == 'pinnacle'
    assert comp['bookmakers'][0]['isSharp'] is True
    # Fair probs sum to ~100%
    fl = comp['fairLine']
    assert fl['sourceMode'] == 'pinnacle'
    assert pytest.approx(fl['homeProb'] + fl['drawProb'] + fl['awayProb'], abs=0.2) == 100.0
    # Best prices per outcome
    bp = comp['bestPrices']
    assert bp['home']['bestOdds'] == 4.50
    assert bp['home']['vsPinnaclePct'] == pytest.approx(4.65, abs=0.05)
    assert bp['draw']['bestOdds'] == 3.10 and bp['draw']['bestBook'] == 'Bwin'
    assert bp['away']['bestOdds'] == 1.83 and bp['away']['bestBook'] == '1xBet'


def test_compare_match_odds_offline_fallback():
    res = oc.compare_match_odds(
        event_id='',
        sport='basketball',
        home='Team A',
        away='Team B',
        stored_odds={'home': 1.75, 'away': 2.10, 'bookmaker': 'Pinnacle'},
        live_fetch=False,
    )
    assert res['bookmakerCount'] == 1
    assert res['hasDraw'] is False
    assert res['bestPrices']['home']['bestOdds'] == 1.75
    assert res['fairLine']['vigPct'] is not None


def test_api_odds_compare_endpoint(monkeypatch):
    import api_server
    monkeypatch.setattr(oc, 'fetch_bookmaker_quotes', lambda eid, sp: [
        _q('pinnacle', 'Pinnacle', True, 2.00, 3.40, 3.80, 5.73),
        _q('william_hill', 'William Hill', False, 2.12, 3.30, 3.70, 4.50),
    ])
    client = api_server.app.test_client()
    bad = client.get('/api/odds-compare')
    assert bad.status_code == 400
    ok = client.get('/api/odds-compare?event_id=abc123&sport=football&home=A&away=B')
    assert ok.status_code == 200
    data = ok.get_json()
    assert data['sharpBenchmark'] == 'Pinnacle'
    assert data['bestPrices']['home']['bestOdds'] == 2.12
    assert data['bestPrices']['home']['bestBook'] == 'William Hill'


def test_squad_analysis_detects_edge_goalie_fatigue_and_scrubs_vendors():
    avail = {
        'hockey|Boston Bruins|Toronto Maple Leafs': {
            'confirmed': True,
            'lineup': {'home': [{'name': 'David Pastrnak'}], 'away': [{'name': 'Auston Matthews'}]},
            'home': [],
            'away': [
                {'name': 'William Nylander', 'importance': 'star', 'status': 'out', 'reason': 'knee via ESPN'},
                {'name': 'Mitchell Marner', 'importance': 'key', 'status': 'doubtful', 'reason': 'illness'},
            ],
        }
    }
    lineups = {
        'toronto maple leafs': [
            {'name': 'Joseph Woll', 'status': 'backup', 'reason': 'backup goalie', 'position': 'G'},
        ]
    }
    match = {
        'picklyEngine': {
            'away_season': {'matches_7d': 4, 'days_since_last': 1.0, 'fatigue_penalty': 0.08},
        }
    }
    rep = sa.analyze_squads(
        match, '2026-12-29', 'hockey', 'Boston Bruins', 'Toronto Maple Leafs',
        pick_side='home', avail_store=avail, lineups_teams=lineups,
    )
    assert rep['hasData'] is True
    assert rep['edgeSide'] == 'home'
    assert rep['pickImpact'] == 'supports_pick'
    assert rep['away']['goalie']['status'] == 'backup'
    assert rep['away']['fatigue']['high'] is True
    assert rep['away']['severityScore'] > rep['home']['severityScore']
    assert 'William Nylander' in rep['summaryPl']
    assert 'William Nylander' in rep['summaryEn']
    assert 'espn' not in json.dumps(rep).lower()


def test_email_renders_checkpoints_cause_fair_and_squad_analysis(tmp_path, monkeypatch):
    root = str(tmp_path)
    day = '2026-12-29'
    res = tmp_path / 'results'
    res.mkdir()
    (res / f'odds_snapshots_{day}_engine.json').write_text(json.dumps({
        'football|Alpha FC vs Beta FC': [
            {'ts': f'{day}T07:07:00Z', 'home': 2.15, 'draw': 3.30, 'away': 3.50},
            {'ts': f'{day}T14:07:00Z', 'home': 1.90, 'draw': 3.40, 'away': 4.10},
        ]
    }), encoding='utf-8')
    (res / f'odds_causes_{day}.json').write_text(json.dumps({
        'date': day,
        'movers': {
            'football|Alpha FC vs Beta FC': {
                'sport': 'football', 'homeTeam': 'Alpha FC', 'awayTeam': 'Beta FC',
                'side': 'home', 'direction': 'down', 'openOdds': 2.15,
                'morningOdds': 2.15, 'afternoonOdds': 1.90, 'currentOdds': 1.90,
                'changePct': -11.6, 'morningToAfternoonPct': -11.6,
                'cause': {
                    'category': 'lineup_injury',
                    'label': 'Lineup / Injury News',
                    'confidence': 'high',
                    'summary': 'Beta FC missing Star Striker (ankle)',
                },
            }
        },
    }), encoding='utf-8')
    (res / f'availability_{day}.json').write_text(json.dumps({
        'football|Alpha FC|Beta FC': {
            'confirmed': True,
            'lineup': {'home': [{'name': 'Keeper H'}], 'away': [{'name': 'Keeper A'}]},
            'home': [],
            'away': [{'name': 'Star Striker', 'importance': 'star', 'status': 'out', 'reason': 'ankle'}],
        }
    }), encoding='utf-8')

    monkeypatch.setattr(om, 'ROOT', root)
    monkeypatch.setattr(sa, 'ROOT', root)
    om._CTX.clear()
    sa._AVAIL_CACHE.clear()

    match = {
        'sport': 'football', 'home_team': 'Alpha FC', 'away_team': 'Beta FC',
        'match_date': day, 'match_time': '19:00',
        'home_odds': 1.90, 'draw_odds': 3.40, 'away_odds': 4.10,
        'scoring_pick': '1', 'scoring_prob': 66.0, 'prediction_grade': 'A',
        'qualifies': True,
    }
    mv_html = en._odds_move_html(match, day, 'Alpha FC', 'Beta FC', 'home')
    assert '08:00 2.15' in mv_html
    assert '15:00 1.90' in mv_html
    assert 'Fair bez marży' in mv_html
    assert 'Skład / Kontuzje' in mv_html
    assert 'Star Striker' in mv_html

    sq_html = en._squad_analysis_html(match, day, 'Alpha FC', 'Beta FC', 'home')
    assert 'Profesjonalna analiza składów' in sq_html
    assert 'Star Striker' in sq_html
    assert 'Przewaga kadrowa za typem' in sq_html
