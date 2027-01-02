"""Unit tests for tools/merge_daily_matches.py."""
import json

from tools import merge_daily_matches as mdm


def test_preserves_morning_matches_and_adds_afternoon_matches():
    morning = {
        'date': '2026-12-08',
        'sport': 'football',
        'generatedAt': '2026-12-08T03:23:00Z',
        'matches': [
            {'homeTeam': 'Early FC', 'awayTeam': 'Dawn United', 'time': '08:00',
             'odds': {'home': 1.80, 'draw': 3.50, 'away': 4.40}},
            {'homeTeam': 'Midday FC', 'awayTeam': 'Noon City', 'time': '14:00',
             'odds': {'home': None, 'draw': None, 'away': None},
             'sofascore': {'found': True, 'votes': 45, 'homeProb': 72}},
        ],
    }
    afternoon = {
        'date': '2026-12-08',
        'sport': 'football',
        'generatedAt': '2026-12-08T10:23:00Z',
        'matches': [
            {'homeTeam': 'Midday FC', 'awayTeam': 'Noon City', 'time': '14:00',
             'odds': {'home': 1.85, 'draw': 3.40, 'away': 4.20, 'bookmaker': 'Pinnacle'},
             'sofascore': {'found': True, 'votes': 320, 'homeProb': 75}},
            {'homeTeam': 'Evening FC', 'awayTeam': 'Night Rovers', 'time': '20:45',
             'odds': {'home': 2.10, 'draw': 3.20, 'away': 3.50}},
        ],
    }
    merged, stats = mdm.merge_documents(morning, afternoon)
    assert stats == {'prev': 2, 'incoming': 2, 'total': 3, 'added': 1, 'updated': 1}
    assert merged['generatedAt'] == '2026-12-08T10:23:00Z'
    by_home = {m['homeTeam']: m for m in merged['matches']}
    assert set(by_home) == {'Early FC', 'Midday FC', 'Evening FC'}
    assert by_home['Early FC']['odds']['home'] == 1.80
    assert by_home['Midday FC']['odds']['home'] == 1.85
    assert by_home['Midday FC']['odds']['bookmaker'] == 'Pinnacle'
    assert by_home['Midday FC']['sofascore']['votes'] == 320
    assert by_home['Evening FC']['odds']['home'] == 2.10


def test_never_downgrades_valid_odds_or_sofascore_votes():
    existing = {
        'matches': [
            {'homeTeam': 'Alpha', 'awayTeam': 'Beta',
             'odds': {'home': 1.95, 'draw': None, 'away': 1.90, 'bookmaker': 'Pinnacle'},
             'sofascore': {'found': True, 'votes': 500, 'homeProb': 80}},
        ],
    }
    degraded = {
        'matches': [
            {'homeTeam': 'Alpha', 'awayTeam': 'Beta',
             'odds': {'home': None, 'draw': None, 'away': None},
             'sofascore': {'found': False, 'votes': 0}},
        ],
    }
    merged, _ = mdm.merge_documents(existing, degraded)
    row = merged['matches'][0]
    assert row['odds']['home'] == 1.95
    assert row['odds']['away'] == 1.90
    assert row['sofascore']['found'] is True
    assert row['sofascore']['votes'] == 500


def test_merge_file_creates_and_updates_on_disk(tmp_path):
    dest = tmp_path / 'results' / 'matches_2026-12-08_basketball_forebet.json'
    art1 = tmp_path / 'art1.json'
    art2 = tmp_path / 'art2.json'
    art1.write_text(json.dumps({'date': '2026-12-08', 'sport': 'basketball', 'matches': [
        {'homeTeam': 'Shinshu', 'awayTeam': 'Chiba', 'odds': {'home': 2.10, 'away': 1.85}},
    ]}), encoding='utf-8')
    art2.write_text(json.dumps({'date': '2026-12-08', 'sport': 'basketball', 'matches': [
        {'homeTeam': 'Lakers', 'awayTeam': 'Celtics', 'odds': {'home': 1.92, 'away': 1.95}},
    ]}), encoding='utf-8')

    mdm.merge_file(str(dest), str(art1))
    assert len(json.loads(dest.read_text(encoding='utf-8'))['matches']) == 1

    mdm.merge_file(str(dest), str(art2))
    out = json.loads(dest.read_text(encoding='utf-8'))
    assert [m['homeTeam'] for m in out['matches']] == ['Shinshu', 'Lakers']


def test_refuses_non_match_files_and_deduplicates_unnamed_rows(tmp_path):
    top_file = tmp_path / 'top_2026-11-07.json'
    orig = [{'match': 'A vs B', 'pick': 'A', 'grade': 'A'}]
    top_file.write_text(json.dumps(orig), encoding='utf-8')
    mdm.merge_file(str(top_file), str(top_file))
    assert json.loads(top_file.read_text(encoding='utf-8')) == orig

    # Even if merge_documents is called 6 times on unnamed rows, output stays 1x (idempotent).
    cur = list(orig)
    for _ in range(6):
        cur, _ = mdm.merge_documents(cur, orig)
    assert len(cur) == 1


def test_preserves_rich_pickly_engine_injuries_and_ai_decision():
    earlier = {
        'matches': [{
            'homeTeam': 'Alpha FC',
            'awayTeam': 'Beta FC',
            'odds': {'home': 1.95, 'draw': 3.40, 'away': 3.90},
            'picklyEngine': {'version': 'pickly_v2', 'sofascore_deep': {'available': True, 'injury_impact': 0.05}},
            'injuries': {'home': [], 'away': [{'name': 'Star X', 'importance': 'star'}]},
            'aiDecision': {'verdict': 'BACK', 'confidence': 78},
        }],
    }
    later_sparse = {
        'matches': [{
            'homeTeam': 'Alpha FC',
            'awayTeam': 'Beta FC',
            'odds': {'home': 1.90, 'draw': 3.45, 'away': 4.00},
            'picklyEngine': {'version': 'pickly_v2', 'sofascore_deep': None},
            'injuries': None,
            'aiDecision': None,
        }],
    }
    merged, _ = mdm.merge_documents(earlier, later_sparse)
    row = merged['matches'][0]
    assert row['odds']['home'] == 1.90
    assert row['picklyEngine']['sofascore_deep']['injury_impact'] == 0.05
    assert row['injuries']['away'][0]['name'] == 'Star X'
    assert row['aiDecision']['verdict'] == 'BACK'
