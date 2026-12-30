"""Tests for odds movement checkpoints (08:00 / 15:00 Warsaw), drops & rises, and 4-layer cause analyzer."""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timedelta, timezone

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import odds_movement as om
from tools import odds_cause_analyzer as oca


def test_extract_checkpoints_drop_and_rise_warsaw():
    # Winter CET = UTC+1 -> 07:00Z == 08:00 Warsaw, 14:00Z == 15:00 Warsaw
    pts = [
        {'ts': '2026-12-27T02:00:00Z', 'home': 2.00, 'away': 1.80},
        {'ts': '2026-12-27T07:07:00Z', 'home': 1.94, 'away': 1.86},
        {'ts': '2026-12-27T14:07:00Z', 'home': 1.74, 'away': 2.02},
        {'ts': '2026-12-27T18:07:00Z', 'home': 1.72, 'away': 2.05},
    ]
    drop = oca.extract_checkpoints(pts, 'home', min_pct=5.0)
    assert drop is not None
    assert drop['openOdds'] == 2.0
    assert drop['morningOdds'] == 1.94
    assert drop['afternoonOdds'] == 1.74
    assert drop['currentOdds'] == 1.72
    assert drop['changePct'] == -14.0
    assert drop['morningToAfternoonPct'] == pytest.approx(-10.3, abs=0.1)
    assert drop['direction'] == 'down'
    assert drop['velocity'] == 'sharp_steam'
    assert len(drop['trajectory']) == 4

    rise = oca.extract_checkpoints(pts, 'away', min_pct=5.0)
    assert rise is not None
    assert rise['openOdds'] == 1.8
    assert rise['morningOdds'] == 1.86
    assert rise['afternoonOdds'] == 2.02
    assert rise['currentOdds'] == 2.05
    assert rise['changePct'] == pytest.approx(13.9, abs=0.1)
    assert rise['direction'] == 'up'
    assert rise['velocity'] == 'sharp_drift'


def test_layer1_lineup_injury_for_drop_and_rise():
    avail = {
        'football|Arsenal|Chelsea': {
            'confirmed': True,
            'home': [{'name': 'Bukayo Saka', 'importance': 'star', 'status': 'out', 'reason': 'hamstring'}],
            'away': [{'name': 'Cole Palmer', 'importance': 'star', 'status': 'out', 'reason': 'ankle'}],
        }
    }
    drop_mv = {'sport': 'football', 'homeTeam': 'Arsenal', 'awayTeam': 'Chelsea', 'side': 'home', 'direction': 'down', 'changePct': -11.0}
    c_drop = oca.diagnose_mover(drop_mv, avail, {}, {}, '2026-12-27')
    assert c_drop['category'] == 'confirmed_xi'
    assert c_drop['confidence'] == 'high'
    assert 'Cole Palmer' in c_drop['summary']

    rise_mv = {'sport': 'football', 'homeTeam': 'Arsenal', 'awayTeam': 'Chelsea', 'side': 'home', 'direction': 'up', 'changePct': 12.0}
    c_rise = oca.diagnose_mover(rise_mv, avail, {}, {}, '2026-12-27')
    assert c_rise['category'] == 'confirmed_xi'
    assert c_rise['confidence'] == 'high'
    assert 'Bukayo Saka' in c_rise['summary']


def test_layer1_lineups_latest_fallback_and_goalie():
    lineups = {
        'boston bruins': [
            {'name': 'Jeremy Swayman', 'status': 'backup', 'reason': 'backup goalie', 'position': 'G'},
        ]
    }
    mv = {'sport': 'hockey', 'homeTeam': 'Boston Bruins', 'awayTeam': 'Toronto Maple Leafs', 'side': 'home', 'direction': 'up', 'changePct': 9.5}
    c = oca.diagnose_mover(mv, {}, lineups, {}, '2026-12-27')
    assert c['category'] == 'confirmed_xi'
    assert c['confidence'] == 'high'
    assert 'Jeremy Swayman' in c['summary']


def test_layer2_fatigue_and_cup_rotation():
    mv = {'sport': 'football', 'homeTeam': 'Team A', 'awayTeam': 'Team B', 'side': 'away', 'direction': 'down', 'changePct': -8.0}
    meta = {'picklyEngine': {'home_season': {'matches_7d': 4, 'fatigue_penalty': 0.08}, 'competition_type': 'league'}}
    c = oca.diagnose_mover(mv, {}, {}, meta, '2026-12-27')
    assert c['category'] == 'fatigue_schedule'
    assert c['confidence'] == 'medium'

    mv2 = {'sport': 'football', 'homeTeam': 'Team A', 'awayTeam': 'Team B', 'side': 'home', 'direction': 'up', 'changePct': 12.5, 'competitionType': 'domestic_cup'}
    c2 = oca.diagnose_mover(mv2, {}, {}, {'picklyEngine': {'competition_type': 'domestic_cup'}}, '2026-12-27')
    assert c2['category'] == 'cup_rotation'


def test_layer3_grounded_search_accepts_cited_and_rejects_unsourced():
    mv = {'sport': 'football', 'homeTeam': 'Alpha FC', 'awayTeam': 'Beta FC', 'side': 'home', 'direction': 'down', 'changePct': -11.5, 'openOdds': 2.1, 'currentOdds': 1.86}

    def fake_search(*args, **kwargs):
        assert 'query_override' in kwargs and 'Alpha FC' in kwargs['query_override']
        return [{'url': 'https://news.example.com/a', 'title': 'Alpha boost', 'snippet': 'Beta coach dismissed'}], 'tavily'

    good = oca.diagnose_mover(
        mv, {}, {}, {}, '2026-12-27',
        use_search=True,
        search_fn=fake_search,
        chat_fn=lambda p: json.dumps({
            'category': 'coach_offfield',
            'confidence': 'high',
            'summary': 'Beta coach dismissed ahead of the match per ESPN.',
            'urls': ['https://news.example.com/a'],
        }),
    )
    assert good['category'] == 'coach_offfield'
    assert good['confidence'] == 'high'
    assert 'espn' not in good['summary'].lower()

    bad = oca.diagnose_mover(
        mv, {}, {}, {}, '2026-12-27',
        use_search=True,
        search_fn=fake_search,
        chat_fn=lambda p: json.dumps({
            'category': 'lineup_injury',
            'confidence': 'high',
            'summary': 'Invented injury claim.',
            'urls': ['https://not-returned.example.com/fake'],
        }),
    )
    assert bad['category'] == 'sharp_money'
    assert bad['confidence'] == 'medium'


def test_end_to_end_analyze_day_and_odds_movement_enrich(tmp_path):
    root = str(tmp_path)
    day = '2026-12-27'
    res = tmp_path / 'results'
    out = tmp_path / 'outputs'
    res.mkdir()
    out.mkdir()
    snaps = {
        'hockey|Alpha vs Beta': [
            {'ts': f'{day}T07:07:00Z', 'home': 2.10, 'draw': 4.0, 'away': 1.75},
            {'ts': f'{day}T14:07:00Z', 'home': 1.85, 'draw': 4.1, 'away': 2.00},
        ]
    }
    (res / f'odds_snapshots_{day}_engine.json').write_text(json.dumps(snaps), encoding='utf-8')
    (res / f'availability_{day}.json').write_text(json.dumps({
        'hockey|Alpha|Beta': {
            'confirmed': False,
            'home': [],
            'away': [{'name': 'Top Scorer', 'importance': 'star', 'status': 'out', 'reason': 'flu'}],
        }
    }), encoding='utf-8')

    payload = oca.analyze_day(day, root=root, min_pct=5.0, use_search=False)
    assert (res / f'odds_causes_{day}.json').exists()
    assert payload['summary']['total'] == 1
    assert payload['summary']['withCause'] == 1
    mv = payload['movers']['hockey|Alpha vs Beta']
    # away moved +14.3% (larger magnitude than home -11.9%)
    assert mv['side'] == 'away' and mv['direction'] == 'up'
    assert mv['morningOdds'] == 1.75 and mv['afternoonOdds'] == 2.0
    assert mv['cause']['category'] == 'lineup_injury'
    assert 'Top Scorer' in mv['cause']['summary']

    om._CTX.clear()
    item = {}
    om.enrich(item, day, 'hockey', 'Alpha', 'Beta', 'home', root=root)
    assert item['oddsMove']['cause']['category'] == 'lineup_injury'
    assert 'morningOdds' not in item['oddsMove']  # never mix away prices onto home move
    lines = om.mail_lines(day, 'hockey', 'Alpha', 'Beta', 'home', news=False, root=root)
    assert any('Lineup / Injury News' in ln and 'Top Scorer' in ln for ln in lines)

    item_away = {}
    om.enrich(item_away, day, 'hockey', 'Alpha', 'Beta', 'away', root=root)
    assert item_away['oddsMove']['morningOdds'] == 1.75
    assert item_away['oddsMove']['afternoonOdds'] == 2.0


def test_api_odds_movements_and_dropping_odds_glass_wall(tmp_path, monkeypatch):
    import api_server
    root = str(tmp_path)
    future_day = (datetime.now(timezone.utc).date() + timedelta(days=1)).isoformat()
    res = tmp_path / 'results'
    out = tmp_path / 'outputs'
    res.mkdir()
    out.mkdir()
    movers = {}
    for i in range(5):
        movers[f'football|DropH{i} vs DropA{i}'] = {
            'sport': 'football', 'homeTeam': f'DropH{i}', 'awayTeam': f'DropA{i}',
            'match': f'DropH{i} vs DropA{i}', 'league': 'League D',
            'eventDate': future_day, 'eventTime': '18:00',
            'side': 'home', 'direction': 'down', 'openOdds': 2.0, 'currentOdds': 1.7 - i * 0.02,
            'changePct': -(15.0 + i), 'morningOdds': 1.98, 'afternoonOdds': 1.72,
            'cause': {'category': 'lineup_injury', 'label': 'Lineup / Injury News',
                      'confidence': 'high', 'summary': f'SecretPlayer{i} out'},
        }
        movers[f'football|RiseH{i} vs RiseA{i}'] = {
            'sport': 'football', 'homeTeam': f'RiseH{i}', 'awayTeam': f'RiseA{i}',
            'match': f'RiseH{i} vs RiseA{i}', 'league': 'League R',
            'eventDate': future_day, 'eventTime': '19:00',
            'side': 'away', 'direction': 'up', 'openOdds': 1.8, 'currentOdds': 2.1 + i * 0.03,
            'changePct': 16.0 + i, 'morningOdds': 1.85, 'afternoonOdds': 2.05,
            'cause': {'category': 'sharp_money', 'label': 'Sharp Market Move',
                      'confidence': 'medium', 'summary': f'RiseSecret{i}'},
        }
    (res / f'odds_causes_{future_day}.json').write_text(
        json.dumps({'date': future_day, 'summary': oca.summarize_movers(list(movers.values())), 'movers': movers}),
        encoding='utf-8',
    )
    monkeypatch.setattr(om, 'ROOT', root)
    monkeypatch.setattr(api_server, '_current_user_is_subscriber', lambda: False)
    om._CTX.clear()

    client = api_server.app.test_client()
    resp = client.get(f'/api/odds-movements?date={future_day}')
    assert resp.status_code == 200
    data = resp.get_json()
    assert data['summary']['drops'] == 5 and data['summary']['rises'] == 5
    unlocked_drops = [m for m in data['movers'] if m['direction'] == 'down' and not m['locked']]
    unlocked_rises = [m for m in data['movers'] if m['direction'] == 'up' and not m['locked']]
    locked_rows = [m for m in data['movers'] if m['locked']]
    assert len(unlocked_drops) == 3 and len(unlocked_rises) == 3 and len(locked_rows) == 4
    for lr in locked_rows:
        assert 'homeTeam' not in lr and 'awayTeam' not in lr and 'cause' not in lr
        assert lr['causeLabel'] in ('Lineup / Injury News', 'Sharp Market Move')


def test_odds_cause_analyzer_never_mixes_sports_and_includes_sport_in_search():
    snap = {
        'bySport': {
            'football': {
                'real madrid': [
                    {'name': 'Thibaut Courtois', 'status': 'out', 'reason': 'knee', 'position': 'GK', 'sport': 'football', 'leagueScope': 'football'},
                ],
            },
            'basketball': {
                'real madrid': [
                    {'name': 'Alberto Abalde', 'status': 'out', 'reason': 'foot', 'position': 'G', 'sport': 'basketball', 'leagueScope': 'euroleague'},
                ],
            },
        },
        'teams': {},
    }
    mv = {
        'sport': 'basketball', 'homeTeam': 'Real Madrid', 'awayTeam': 'Monaco',
        'league': 'EuroLeague', 'side': 'home', 'direction': 'up', 'changePct': 11.0,
        'openOdds': 1.70, 'currentOdds': 1.89,
    }
    c = oca.diagnose_mover(mv, {}, snap, {'league': 'EuroLeague'}, '2026-12-30')
    assert c['category'] == 'lineup_injury'
    assert 'Alberto Abalde' in c['summary']
    assert 'courtois' not in c['summary'].lower()

    # Verify Layer 3 search query includes exact sport
    captured = {}

    def fake_search(*args, **kwargs):
        captured['q'] = kwargs.get('query_override', '')
        return [], 'none'

    mv_no_lu = dict(mv, homeTeam='Unlisted Basket', awayTeam='Other Basket')
    oca.diagnose_mover(
        mv_no_lu, {}, snap, {'league': 'Liga ACB'}, '2026-12-30',
        use_search=True, search_fn=fake_search, chat_fn=lambda p: None,
    )
    assert 'basketball' in captured['q'].lower()
