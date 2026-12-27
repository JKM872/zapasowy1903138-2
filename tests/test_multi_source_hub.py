"""Tests for Multi-Source Live Sports Hub, failover, comeback alerts, and archive."""
from __future__ import annotations

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import api_server
import live_match_analyzer as lma
import multi_source_hub as msh
import sports_data_archive as sda
import team_logo_resolver as tlr


NHL_SCORE_NOW = {
    'games': [
        {
            'id': 2026020601,
            'gameState': 'LIVE',
            'period': 2,
            'periodDescriptor': {'number': 2, 'periodType': 'REG'},
            'clock': {'timeRemaining': '14:22', 'inIntermission': False},
            'homeTeam': {
                'abbrev': 'FLA',
                'score': 2,
                'sog': 18,
                'logo': 'https://assets.nhle.com/logos/nhl/svg/FLA_light.svg',
            },
            'awayTeam': {
                'abbrev': 'TBL',
                'score': 0,
                'sog': 7,
                'logo': 'https://assets.nhle.com/logos/nhl/svg/TBL_light.svg',
            },
            'goals': [
                {'period': 1, 'teamAbbrev': 'FLA'},
                {'period': 2, 'teamAbbrev': 'FLA'},
            ],
        },
        {
            'id': 2026020602,
            'gameState': 'FINAL',
            'period': 3,
            'periodDescriptor': {'number': 3, 'periodType': 'REG'},
            'clock': {'timeRemaining': '00:00', 'inIntermission': False},
            'homeTeam': {
                'abbrev': 'BOS',
                'score': 4,
                'logo': 'https://assets.nhle.com/logos/nhl/svg/BOS_light.svg',
            },
            'awayTeam': {
                'abbrev': 'NYR',
                'score': 2,
                'logo': 'https://assets.nhle.com/logos/nhl/svg/NYR_light.svg',
            },
            'goals': [
                {'period': 1, 'teamAbbrev': 'BOS'},
                {'period': 2, 'teamAbbrev': 'NYR'},
                {'period': 3, 'teamAbbrev': 'BOS'},
            ],
        },
    ],
}

NHL_LANDING = {
    'homeTeam': {'abbrev': 'FLA', 'sog': 18},
    'awayTeam': {'abbrev': 'TBL', 'sog': 7},
    'summary': {
        'scoring': [
            {
                'periodDescriptor': {'number': 1, 'periodType': 'REG'},
                'goals': [{
                    'timeInPeriod': '18:18',
                    'teamAbbrev': {'default': 'FLA'},
                    'name': {'default': 'S. Reinhart'},
                    'homeScore': 1,
                    'awayScore': 0,
                }],
            },
        ],
        'penalties': [
            {
                'periodDescriptor': {'number': 1, 'periodType': 'REG'},
                'penalties': [{
                    'timeInPeriod': '05:10',
                    'duration': 2,
                    'descKey': 'tripping',
                    'teamAbbrev': {'default': 'TBL'},
                    'committedByPlayer': {'firstName': {'default': 'Victor'}, 'lastName': {'default': 'Hedman'}},
                }],
            },
        ],
    },
}

NHL_BOXSCORE = {
    'homeTeam': {'abbrev': 'FLA', 'sog': 18},
    'awayTeam': {'abbrev': 'TBL', 'sog': 7},
    'playerByGameStats': {
        'homeTeam': {
            'forwards': [
                {'sweaterNumber': 13, 'name': {'default': 'S. Reinhart'}, 'position': 'R', 'sog': 5, 'hits': 2, 'blockedShots': 1, 'pim': 0, 'toi': '14:10', 'powerPlayGoals': 1, 'giveaways': 1, 'takeaways': 2},
                {'sweaterNumber': 16, 'name': {'default': 'A. Barkov'}, 'position': 'C', 'sog': 4, 'hits': 1, 'blockedShots': 0, 'pim': 0, 'toi': '15:00', 'powerPlayGoals': 0, 'giveaways': 0, 'takeaways': 1},
            ],
            'defense': [
                {'sweaterNumber': 5, 'name': {'default': 'A. Ekblad'}, 'position': 'D', 'sog': 2, 'hits': 3, 'blockedShots': 2, 'pim': 2, 'toi': '16:20', 'powerPlayGoals': 0, 'giveaways': 0, 'takeaways': 0},
            ],
            'goalies': [
                {'sweaterNumber': 72, 'name': {'default': 'S. Bobrovsky'}, 'position': 'G', 'toi': '40:00'},
            ],
        },
        'awayTeam': {
            'forwards': [
                {'sweaterNumber': 86, 'name': {'default': 'N. Kucherov'}, 'position': 'R', 'sog': 3, 'hits': 0, 'blockedShots': 0, 'pim': 0, 'toi': '15:30', 'powerPlayGoals': 0, 'giveaways': 2, 'takeaways': 0},
            ],
            'defense': [
                {'sweaterNumber': 77, 'name': {'default': 'V. Hedman'}, 'position': 'D', 'sog': 2, 'hits': 1, 'blockedShots': 3, 'pim': 2, 'toi': '17:00', 'powerPlayGoals': 0, 'giveaways': 0, 'takeaways': 1},
            ],
            'goalies': [
                {'sweaterNumber': 88, 'name': {'default': 'A. Vasilevskiy'}, 'position': 'G', 'toi': '40:00'},
            ],
        },
    },
}

ESPN_SOCCER_SB = {
    'events': [{
        'id': '740821',
        'date': '2026-12-26T15:00Z',
        'competitions': [{
            'status': {'displayClock': "64'", 'type': {'state': 'in', 'name': 'STATUS_SECOND_HALF'}},
            'competitors': [
                {'homeAway': 'home', 'score': '1', 'team': {'id': '359', 'displayName': 'Arsenal', 'logo': 'https://a.espncdn.com/i/teamlogos/soccer/500/359.png'}, 'linescores': [{'value': 1}]},
                {'homeAway': 'away', 'score': '0', 'team': {'id': '363', 'displayName': 'Chelsea', 'logo': 'https://a.espncdn.com/i/teamlogos/soccer/500/363.png'}, 'linescores': [{'value': 0}]},
            ],
        }],
    }],
}

ESPN_SOCCER_SUMMARY = {
    'header': {'competitions': [{'competitors': [
        {'homeAway': 'home', 'team': {'id': '359', 'displayName': 'Arsenal'}, 'linescores': [{'value': 1}]},
        {'homeAway': 'away', 'team': {'id': '363', 'displayName': 'Chelsea'}, 'linescores': [{'value': 0}]},
    ]}]},
    'boxscore': {'teams': [
        {'homeAway': 'home', 'team': {'displayName': 'Arsenal'}, 'statistics': [
            {'name': 'possessionPct', 'label': 'Possession', 'displayValue': '62%'},
            {'name': 'totalShots', 'label': 'Total Shots', 'displayValue': '14'},
            {'name': 'shotsOnTarget', 'label': 'Shots on Target', 'displayValue': '6'},
        ]},
        {'homeAway': 'away', 'team': {'displayName': 'Chelsea'}, 'statistics': [
            {'name': 'possessionPct', 'label': 'Possession', 'displayValue': '38%'},
            {'name': 'totalShots', 'label': 'Total Shots', 'displayValue': '5'},
            {'name': 'shotsOnTarget', 'label': 'Shots on Target', 'displayValue': '2'},
        ]},
    ]},
    'keyEvents': [
        {
            'type': {'text': 'Goal'},
            'clock': {'displayValue': "22'"},
            'team': {'id': '359', 'displayName': 'Arsenal'},
            'participants': [{'athlete': {'displayName': 'Bukayo Saka'}}],
            'scoringPlay': True,
        },
        {
            'type': {'text': 'Yellow Card'},
            'clock': {'displayValue': "41'"},
            'team': {'id': '363', 'displayName': 'Chelsea'},
            'participants': [{'athlete': {'displayName': 'Moises Caicedo'}}],
        },
    ],
    'rosters': [
        {'homeAway': 'home', 'formation': '4-3-3', 'team': {'displayName': 'Arsenal'}, 'roster': [
            {'starter': True, 'jersey': '22', 'athlete': {'displayName': 'David Raya'}, 'position': {'abbreviation': 'GK'}},
        ]},
        {'homeAway': 'away', 'formation': '4-2-3-1', 'team': {'displayName': 'Chelsea'}, 'roster': [
            {'starter': True, 'jersey': '1', 'athlete': {'displayName': 'Robert Sanchez'}, 'position': {'abbreviation': 'GK'}},
        ]},
    ],
}

MLB_SCHEDULE = {
    'dates': [{
        'games': [{
            'gamePk': 777123,
            'gameDate': '2026-07-04T20:05:00Z',
            'status': {'abstractGameState': 'Final'},
            'teams': {
                'home': {'team': {'name': 'New York Yankees'}, 'score': 5},
                'away': {'team': {'name': 'Boston Red Sox'}, 'score': 3},
            },
            'linescore': {'innings': [{'num': 1, 'home': {'runs': 2}, 'away': {'runs': 1}}]},
        }],
    }],
}

MLB_LIVE_FEED = {
    'liveData': {
        'linescore': {
            'teams': {'home': {'runs': 5, 'hits': 9, 'errors': 0}, 'away': {'runs': 3, 'hits': 6, 'errors': 1}},
            'innings': [{'num': 1, 'home': {'runs': 2}, 'away': {'runs': 1}}],
        },
        'boxscore': {
            'teams': {
                'home': {
                    'teamStats': {'batting': {'runs': 5, 'hits': 9, 'leftOnBase': 6, 'homeRuns': 2, 'strikeOuts': 7, 'baseOnBalls': 4}},
                    'battingOrder': [101],
                    'players': {'ID101': {'person': {'fullName': 'Aaron Judge'}, 'jerseyNumber': '99', 'position': {'abbreviation': 'RF'}}},
                },
                'away': {
                    'teamStats': {'batting': {'runs': 3, 'hits': 6, 'leftOnBase': 5, 'homeRuns': 1, 'strikeOuts': 9, 'baseOnBalls': 2}},
                    'battingOrder': [202],
                    'players': {'ID202': {'person': {'fullName': 'Rafael Devers'}, 'jerseyNumber': '11', 'position': {'abbreviation': '3B'}}},
                },
            },
        },
        'plays': {
            'scoringPlays': [0],
            'allPlays': [{
                'about': {'isScoringPlay': True, 'halfInning': 'bottom', 'inning': 1},
                'result': {'description': 'Aaron Judge homers', 'homeScore': 2, 'awayScore': 1},
            }],
        },
    },
}


def _clear_caches():
    msh._secondary_scores_cache.clear()
    msh._secondary_detail_cache.clear()
    api_server._livesport_cb_until = 0.0
    api_server._live_scores_cache_map.clear()
    api_server._live_match_detail_cache.clear()
    api_server._live_hot_cache.clear()
    api_server._live_prob_history.clear()


def test_canonical_team_matching_and_disambiguation():
    assert msh.teams_match('Aston Villa', 'Aston Villa FC', 'football')
    assert msh.teams_match('Brighton', 'Brighton & Hove Albion', 'football')
    assert msh.teams_match('FLA', 'Florida Panthers', 'hockey')
    assert msh.teams_match('Panthers', 'Florida Panthers', 'hockey')
    assert msh.teams_match('Man Utd', 'Manchester United FC', 'football')
    assert msh.teams_match('LA Lakers', 'Los Angeles Lakers', 'basketball')

    # Strict negatives
    assert not msh.teams_match('Manchester City', 'Manchester United', 'football')
    assert not msh.teams_match('Los Angeles Lakers', 'Los Angeles Clippers', 'basketball')
    assert not msh.teams_match('Real Madrid', 'Atletico Madrid', 'football')
    assert not msh.teams_match('AC Milan', 'Inter Milan', 'football')
    assert not msh.teams_match('Arsenal', 'Arsenal W', 'football')
    assert not msh.teams_match('Barcelona', 'Barcelona II', 'football')


def test_nhl_logo_allowlist_and_adapters(monkeypatch):
    url = 'https://assets.nhle.com/logos/nhl/svg/FLA_light.svg'
    assert tlr.allowed_media_url(url)
    rec = tlr.media_from_url(url)
    assert rec and rec['source'] == 'nhl' and rec['attributionUrl'] == 'https://www.nhl.com'

    monkeypatch.delenv('MEDIA_ALLOW_ESPN', raising=False)

    def fake_get(u, timeout=6.0):
        if 'api-web.nhle.com/v1/score/' in u:
            return NHL_SCORE_NOW
        if '/landing' in u:
            return NHL_LANDING
        if '/boxscore' in u:
            return NHL_BOXSCORE
        if 'site.api.espn.com' in u and 'eng.1/scoreboard' in u:
            return ESPN_SOCCER_SB
        if 'site.api.espn.com' in u and 'summary?event=740821' in u:
            return ESPN_SOCCER_SUMMARY
        if 'statsapi.mlb.com/api/v1/schedule' in u:
            return MLB_SCHEDULE
        if 'statsapi.mlb.com/api/v1.1/game/777123/feed/live' in u:
            return MLB_LIVE_FEED
        return {}

    monkeypatch.setattr(msh, '_http_get_json', fake_get)

    nhl_rows = msh.fetch_nhl_live_scores()
    assert len(nhl_rows) == 2
    assert nhl_rows[0]['homeTeam'] == 'Florida Panthers'
    assert nhl_rows[0]['homeLogo'] == url
    assert nhl_rows[0]['minute'] == 'P2 14:22'
    assert nhl_rows[0]['periodScores'] == [[1, 0], [1, 0]]

    nhl_det = msh.fetch_nhl_match_detail('2026020601')
    assert any(s['name'] == 'Shots on goal' and s['homeNum'] == 11.0 for s in nhl_det['stats'])
    assert nhl_det['lineups']['source'] == 'nhl'
    assert nhl_det['lineups']['homeStarters'][0]['name'] == 'S. Bobrovsky'
    assert len(nhl_det['events']) == 2

    # ESPN logos must NOT leak while MEDIA_ALLOW_ESPN is unset
    espn_rows = msh.fetch_espn_live_scores('football')
    assert len(espn_rows) == 1
    assert espn_rows[0]['status'] == 'live'
    assert 'homeLogo' not in espn_rows[0]

    espn_det = msh.fetch_espn_match_detail('soccer/eng.1:740821', 'football', 'Arsenal', 'Chelsea')
    assert len(espn_det['stats']) == 3
    assert len(espn_det['events']) == 2
    assert espn_det['lineups']['homeFormation'] == '4-3-3'

    mlb_rows = msh.fetch_mlb_live_scores()
    assert len(mlb_rows) == 1 and mlb_rows[0]['homeTeam'] == 'New York Yankees'
    mlb_det = msh.fetch_mlb_match_detail('777123')
    assert any(s['name'] == 'Home runs' and s['homeNum'] == 2.0 for s in mlb_det['stats'])
    assert mlb_det['lineups']['homeStarters'][0]['name'] == 'Aaron Judge'


def test_fusion_failover_and_data_hub_status(monkeypatch, tmp_path):
    _clear_caches()
    monkeypatch.setattr(api_server, 'RESULTS_DIR', str(tmp_path))

    # 1. Pure fusion deduplicates Livesport + ESPN into 1 canonical match
    ls_rows = [{
        'id': 'ls1', 'eventId': 'ls1', 'sport': 'football',
        'homeTeam': 'Arsenal FC', 'awayTeam': 'Chelsea',
        'homeScore': 1, 'awayScore': 0, 'status': 'live', 'minute': '64', 'time': '64', 'league': 'Premier League',
    }]
    espn_rows = [{
        'id': 'espn:soccer/eng.1:740821', 'eventId': 'espn:soccer/eng.1:740821', 'sport': 'football',
        'homeTeam': 'Arsenal', 'awayTeam': 'Chelsea',
        'homeScore': 1, 'awayScore': 0, 'status': 'live', 'minute': "64'", 'time': "64'", 'league': 'Premier League',
        'periodScores': [[1, 0]], 'sourceIds': {'espn': 'soccer/eng.1:740821'}, 'dataSources': ['espn'],
    }]
    merged = msh.merge_live_score_sources(ls_rows, {'espn': espn_rows})
    assert len(merged) == 1
    assert merged[0]['dataSources'] == ['livesport', 'espn']
    assert merged[0]['sourceIds'] == {'livesport': 'ls1', 'espn': 'soccer/eng.1:740821'}
    assert merged[0]['periodScores'] == [[1, 0]]

    # 2. Livesport down -> NHL failover serves live match + full boxscore/timeline/lineups
    def fake_get(u, timeout=6.0):
        if 'api-web.nhle.com/v1/score/' in u:
            return NHL_SCORE_NOW
        if '/landing' in u:
            return NHL_LANDING
        if '/boxscore' in u:
            return NHL_BOXSCORE
        return {}

    monkeypatch.setattr(msh, '_http_get_json', fake_get)
    fused_scores = msh.enrich_live_scores_with_secondary_sources([], 'hockey')
    assert len(fused_scores) == 2

    monkeypatch.setattr(api_server, '_fetch_livesport_live_scores_cached', lambda sp: (fused_scores, False))
    client = api_server.app.test_client()
    r_sc = client.get('/api/live-scores?sport=hockey').get_json()
    assert r_sc['source'] == 'nhl'
    assert r_sc['failoverActive'] is True
    assert r_sc['count'] == 2

    r_det = client.get('/api/live-match?event_id=nhl:2026020601&sport=hockey').get_json()
    assert r_det['homeScore'] == 2 and r_det['awayScore'] == 0
    assert r_det['source'] == 'nhl'
    assert 'nhl' in r_det['dataSources']
    assert len(r_det['stats']) >= 4
    assert r_det['lineups']['source'] == 'nhl'

    r_hub = client.get('/api/data-hub/status')
    assert r_hub.status_code == 200
    hub = r_hub.get_json()
    assert hub['failoverReady'] is True
    assert 'archive' in hub and len(hub['adapters']) == 4


def test_comeback_alert_detection():
    stats_dom = [
        {'name': 'Shots on target', 'home': '7', 'away': '1', 'homeNum': 7.0, 'awayNum': 1.0},
        {'name': 'Total shots', 'home': '16', 'away': '3', 'homeNum': 16.0, 'awayNum': 3.0},
        {'name': 'Expected goals (xG)', 'home': '1.85', 'away': '0.35', 'homeNum': 1.85, 'awayNum': 0.35},
    ]
    res_high = lma.analyze_live_match(
        'football', 'live', 0, 1, minute='58',
        stats=stats_dom, pre_probs={'home': 64.0, 'draw': 22.0, 'away': 14.0},
    )
    alert = res_high['comebackAlert']
    assert alert is not None
    assert alert['side'] == 'home' and alert['rating'] == 'HIGH'
    assert alert['fairOdds'] > 1.0

    res_lead = lma.analyze_live_match(
        'football', 'live', 2, 0, minute='58',
        stats=stats_dom, pre_probs={'home': 64.0, 'draw': 22.0, 'away': 14.0},
    )
    assert res_lead['comebackAlert'] is None

    res_done = lma.analyze_live_match(
        'football', 'finished', 0, 1, minute='FT',
        stats=stats_dom, pre_probs={'home': 64.0, 'draw': 22.0, 'away': 14.0},
    )
    assert res_done['comebackAlert'] is None


def test_sports_data_archive_write_and_idempotent_merge(monkeypatch, tmp_path):
    _clear_caches()

    def fake_get(u, timeout=6.0):
        if 'api-web.nhle.com/v1/score/' in u:
            return NHL_SCORE_NOW
        if '/landing' in u:
            return NHL_LANDING
        if '/boxscore' in u:
            return NHL_BOXSCORE
        return {}

    monkeypatch.setattr(msh, '_http_get_json', fake_get)
    res_dir = tmp_path / 'results'
    out_dir = tmp_path / 'outputs'

    s1 = sda.archive_date('2026-12-26', ['hockey'], results_dir=str(res_dir), outputs_dir=str(out_dir), max_details=5)
    assert s1['matches'] == 1  # only FINAL game archived
    assert s1['withStats'] == 1
    assert s1['withLineups'] == 1
    assert s1['canonicalEntities'] == 2

    # Idempotent re-run must keep count == 1 (no duplicates)
    s2 = sda.archive_date('2026-12-26', ['hockey'], results_dir=str(res_dir), outputs_dir=str(out_dir), max_details=5)
    assert s2['matches'] == 1
    arch = json.loads((res_dir / 'sports_archive_2026-12-26.json').read_text(encoding='utf-8'))
    assert len(arch['matches']) == 1
    assert arch['matches'][0]['homeTeam'] == 'Boston Bruins'
    assert arch['matches'][0]['dataSources'] == ['nhl']


def test_livesport_circuit_breaker_fast_failover(monkeypatch, tmp_path):
    import time
    import livesport_feed_client as lfc

    _clear_caches()
    monkeypatch.setattr(api_server, 'RESULTS_DIR', str(tmp_path))

    calls = {'ls': 0}

    class FailingClient:
        def __init__(self, **kwargs):
            assert kwargs.get('use_curl_fallback') is False
            assert kwargs.get('max_retries') == 1
            assert kwargs.get('timeout', 99) <= 4
            self.stats = {'errors': 0}
            self.last_error = None

        def fetch_live_scores(self, sport):
            calls['ls'] += 1
            self.stats['errors'] = 1
            self.last_error = 'connect timeout'
            return []

    def fake_get(u, timeout=6.0):
        if 'api-web.nhle.com/v1/score/' in u:
            return NHL_SCORE_NOW
        return {}

    monkeypatch.setattr(lfc, 'LivesportFeedClient', FailingClient)
    monkeypatch.setattr(msh, '_http_get_json', fake_get)

    rows1, cached1 = api_server._fetch_livesport_live_scores_cached('hockey')
    assert cached1 is False
    assert calls['ls'] == 1
    assert len(rows1) == 2
    assert api_server._livesport_cb_until > time.time()

    hub = api_server.app.test_client().get('/api/data-hub/status').get_json()
    ls_adapter = next(a for a in hub['adapters'] if a['name'] == 'livesport')
    assert ls_adapter['status'] == 'degraded'
    assert 'timeout' in (ls_adapter['lastError'] or '').lower()

    # Clear per-sport score cache so call 2 exercises circuit breaker skip
    api_server._live_scores_cache_map.clear()
    rows2, _ = api_server._fetch_livesport_live_scores_cached('hockey')
    assert calls['ls'] == 1  # skipped while circuit open
    assert len(rows2) == 2

