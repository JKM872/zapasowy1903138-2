"""Tests for Livesport live scores/stats/events, live win probability, and lookahead odds snapshots."""
from __future__ import annotations

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import api_server
import live_match_analyzer as lma
import livesport_feed_client as lfc
import odds_movement as om


SAMPLE_DAY_FEED = (
    '~ZA÷ENGLAND: Premier League¬ZY÷England¬ZE÷pl1¬'
    '~AA÷evLive1¬AD÷1798201800¬AE÷Arsenal¬AF÷Chelsea¬AB÷2¬AC÷13¬AG÷2¬AH÷1¬AO÷1798202500¬BA÷1¬BB÷1¬BC÷1¬BD÷0¬'
    '~AA÷evFin1¬AD÷1798190000¬AE÷Liverpool¬AF÷Everton¬AB÷3¬AC÷3¬AG÷3¬AH÷0¬'
    '~AA÷evSch1¬AD÷1798250000¬AE÷Leeds¬AF÷Wolves¬AB÷1¬'
)

SAMPLE_STATS_FEED = (
    'SE÷Match¬~SF÷Top stats¬'
    '~SD÷12¬SG÷Ball possession¬SH÷64%¬SI÷36%¬'
    '~SD÷34¬SG÷Total shots¬SH÷18¬SI÷4¬'
    '~SD÷13¬SG÷Shots on target¬SH÷7¬SI÷1¬'
    '~SD÷16¬SG÷Corner kicks¬SH÷10¬SI÷2¬'
    '~SD÷12¬SG÷Ball possession¬SH÷64%¬SI÷36%¬'  # duplicate must be ignored
    '~SE÷1st Half¬~SD÷34¬SG÷Total shots¬SH÷9¬SI÷2¬'  # sub-section must be ignored
)

SAMPLE_EVENTS_FEED = (
    '~AC÷1st Half¬IG÷1¬IH÷0¬'
    '~III÷g1¬IA÷1¬IB÷14\'¬IK÷Goal¬IF÷Saka B.¬INX÷1¬IOX÷0¬'
    '~III÷s1¬IA÷1¬IB÷60\'¬IE÷6¬IF÷Odegaard M.¬IE÷7¬IF÷Nwaneri E.¬IK÷Substitution - Out¬'
    '~III÷y1¬IA÷2¬IB÷62\'¬IK÷Yellow Card¬IF÷Caicedo M.¬'
    '~III÷r1¬IA÷2¬IB÷71\'¬IK÷Red Card¬IF÷Jackson N.¬'
    '~III÷g2¬IA÷2¬IB÷79\'¬IK÷Penalty¬IF÷Palmer C.¬INX÷1¬IOX÷1¬'
)


def test_parse_day_feed_live_and_period_scores():
    rows = lfc.parse_day_feed(SAMPLE_DAY_FEED, 'football')
    assert len(rows) == 3
    by_id = {r['event_id']: r for r in rows}
    live = by_id['evLive1']
    assert live['live_status'] == 'live'
    assert live['home_score'] == 2 and live['away_score'] == 1
    assert live['period_scores'] == [[1, 1], [1, 0]]
    assert live['started'] is True and live['finished'] is False

    fin = by_id['evFin1']
    assert fin['live_status'] == 'finished' and fin['minute'] == 'FT' and fin['finished'] is True

    sch = by_id['evSch1']
    assert sch['live_status'] == 'scheduled' and sch['started'] is False


def test_parse_live_stats_feed_dedupes_and_ignores_half_section():
    stats = lfc.parse_live_stats_feed(SAMPLE_STATS_FEED)
    assert len(stats) == 4
    by_name = {s['name']: s for s in stats}
    assert by_name['Ball possession']['homeNum'] == 64.0
    assert by_name['Ball possession']['awayNum'] == 36.0
    assert by_name['Total shots']['homeNum'] == 18.0  # NOT overwritten by 1st Half (9)


def test_parse_live_events_feed_extracts_goals_and_cards_skips_subs():
    ev = lfc.parse_live_events_feed(SAMPLE_EVENTS_FEED)
    assert ev['goalsHome'] == 1 and ev['goalsAway'] == 1
    assert ev['redCardsHome'] == 0 and ev['redCardsAway'] == 1
    assert ev['yellowCardsHome'] == 0 and ev['yellowCardsAway'] == 1
    assert len(ev['events']) == 4
    assert all(e['type'] != 'substitution' for e in ev['events'])
    assert ev['events'][0]['score'] == '1-0'
    assert ev['events'][-1]['type'] == 'penalty'


def test_live_match_analyzer_football_poisson_red_card_and_signals():
    stats = lfc.parse_live_stats_feed(SAMPLE_STATS_FEED)
    ev = lfc.parse_live_events_feed(SAMPLE_EVENTS_FEED)
    pre = {'home': 50.0, 'draw': 25.0, 'away': 25.0}

    early = lma.analyze_live_match('football', 'live', 2, 1, minute='20', stats=stats, events_info=ev, pre_probs=pre)
    late = lma.analyze_live_match('football', 'live', 2, 1, minute='82', stats=stats, events_info=ev, pre_probs=pre)
    assert late['liveProbs']['home'] > early['liveProbs']['home'] > pre['home']
    assert abs(sum(late['liveProbs'].values()) - 100.0) <= 0.2
    assert late['pressureIndex'] > 40
    assert any('Shots on target' in s for s in late['signals'])
    assert any('Red card' in s for s in late['signals'])

    # Finished match returns exact 100/0/0
    done = lma.analyze_live_match('football', 'finished', 3, 1, minute='FT', pre_probs=pre)
    assert done['liveProbs'] == {'home': 100.0, 'draw': 0.0, 'away': 0.0}


def test_live_match_analyzer_basketball_and_volleyball():
    b_lead = lma.analyze_live_match('basketball', 'live', 84, 70, minute='Q4', pre_probs={'home': 50.0, 'away': 50.0})
    assert b_lead['liveProbs']['home'] > 85.0
    assert b_lead['liveProbs']['draw'] == 0.0

    v_lead = lma.analyze_live_match('volleyball', 'live', 2, 0, minute='S3', pre_probs={'home': 50.0, 'away': 50.0})
    assert v_lead['liveProbs']['home'] > 80.0


def test_odds_movement_lookahead_and_engine_merge(tmp_path):
    assert 'lookahead' in om.SNAP_SOURCES and 'engine' in om.SNAP_SOURCES
    res_dir = tmp_path / 'results'
    res_dir.mkdir()
    dst = res_dir / 'odds_snapshots_2026-12-27_lookahead.json'
    src = tmp_path / 'incoming.json'

    om.record_snapshots('2026-12-27', 'lookahead', [
        {'sport': 'football', 'home': 'Arsenal', 'away': 'Chelsea', 'odds': {'home': 2.10, 'draw': 3.40, 'away': 3.50}, 'source': 'pinnacle'},
    ], root=str(tmp_path), ts='2026-12-25T19:00:00Z')

    src.write_text(json.dumps({
        om.snap_key('football', 'Arsenal', 'Chelsea'): [
            {'ts': '2026-12-25T19:00:00Z', 'home': 2.10, 'draw': 3.40, 'away': 3.50, 'source': 'pinnacle'},  # duplicate
            {'ts': '2026-12-26T10:00:00Z', 'home': 1.92, 'draw': 3.45, 'away': 4.00, 'source': 'pinnacle'},
        ],
    }), encoding='utf-8')

    om.merge_snapshot_files(str(dst), str(src))
    merged = json.loads(dst.read_text(encoding='utf-8'))
    pts = merged[om.snap_key('football', 'Arsenal', 'Chelsea')]
    assert len(pts) == 2
    assert pts[0]['home'] == 2.10 and pts[1]['home'] == 1.92

    idx = om.build_index('2026-12-27', root=str(tmp_path))
    assert om.snap_key('football', 'Arsenal', 'Chelsea') in idx['snaps']


def test_api_live_scores_and_live_match_endpoints(monkeypatch):
    api_server._live_scores_cache_map.clear()
    api_server._live_match_detail_cache.clear()

    def fake_scores(sport):
        if sport == 'football':
            return ([{
                'id': 'evLive1', 'eventId': 'evLive1',
                'homeTeam': 'Arsenal', 'awayTeam': 'Chelsea',
                'homeScore': 2, 'awayScore': 1, 'status': 'live',
                'time': '74', 'minute': '74', 'league': 'Premier League',
                'country': 'England', 'sport': 'football', 'periodScores': [[1, 1], [1, 0]],
            }], False)
        return ([], False)

    monkeypatch.setattr(api_server, '_fetch_livesport_live_scores_cached', fake_scores)
    monkeypatch.setattr(api_server, '_fetch_live_match_detail_cached', lambda eid, sport='football': {
        'eventId': eid,
        'stats': lfc.parse_live_stats_feed(SAMPLE_STATS_FEED),
        **lfc.parse_live_events_feed(SAMPLE_EVENTS_FEED),
    })

    client = api_server.app.test_client()
    r1 = client.get('/api/live-scores?sport=football').get_json()
    assert r1['source'] == 'livesport' and r1['count'] == 1
    assert r1['scores'][0]['eventId'] == 'evLive1'

    r_bad = client.get('/api/live-match')
    assert r_bad.status_code == 400

    r2 = client.get('/api/live-match?event_id=evLive1&sport=football&pre_home=50&pre_draw=25&pre_away=25').get_json()
    assert r2['status'] == 'live' and r2['homeScore'] == 2 and r2['awayScore'] == 1
    assert r2['minute'] == '74'
    assert r2['redCardsAway'] == 1
    assert len(r2['stats']) == 4
    assert r2['analysis']['liveProbs']['home'] > 50.0
    assert r2['analysis']['pressureIndex'] > 30


def test_parse_timeline_subs_period_scores_pbp_lineups_commentary():
    ev = lfc.parse_live_events_feed(SAMPLE_EVENTS_FEED)
    assert ev['periodScores'] == [{'period': '1st Half', 'home': 1, 'away': 0}]
    assert len(ev['substitutions']) == 1
    assert ev['substitutions'][0]['playerOut'] == 'Odegaard M.'
    assert ev['substitutions'][0]['playerIn'] == 'Nwaneri E.'
    assert len(ev['timeline']) == 5

    pbp_raw = (
        '~HA÷1st Quarter¬HB÷Point by point¬'
        '~HC÷0¬HE÷2¬HJ÷2¬HK÷2¬'
        '~HC÷3¬HE÷2¬HJ÷1¬HK÷1¬'
    )
    pbp = lfc.parse_play_by_play_feed(pbp_raw)
    assert len(pbp) == 2
    assert pbp[0] == {'period': '1st Quarter', 'homeScore': 0, 'awayScore': 2, 'scoredBy': 'away'}
    assert pbp[1] == {'period': '1st Quarter', 'homeScore': 3, 'awayScore': 2, 'scoredBy': 'home'}

    li_raw = '~LC÷Starting Lineups¬~LF÷1¬LT÷4-3-3¬~LF÷1¬LI÷Raya D.¬LJ÷22¬~LF÷2¬LI÷Sanchez R.¬LJ÷1¬'
    li = lfc.parse_live_lineups_feed(li_raw)
    assert li['homeFormation'] == '4-3-3'
    assert li['homeStarters'][0]['name'] == 'Raya D.'
    assert li['awayStarters'][0]['name'] == 'Sanchez R.'
    assert lfc.parse_live_lineups_feed('')['homeStarters'] == []

    lc_raw = "~MA÷74'¬MB÷Big save by the keeper!¬"
    lc = lfc.parse_live_commentary_feed(lc_raw)
    assert lc == [{'minute': "74'", 'text': 'Big save by the keeper!'}]
    assert lfc.parse_live_commentary_feed('0') == []


def test_api_live_match_prob_history_and_hot_scanner(monkeypatch, tmp_path):
    monkeypatch.setattr(api_server, 'RESULTS_DIR', str(tmp_path))
    api_server._live_scores_cache_map.clear()
    api_server._live_match_detail_cache.clear()
    api_server._live_prob_history.clear()
    api_server._live_hot_cache.clear()

    def fake_scores(sport):
        return ([
            {
                'id': 'evHot1', 'eventId': 'evHot1',
                'homeTeam': 'Alpha', 'awayTeam': 'Beta',
                'homeScore': 0, 'awayScore': 0, 'status': 'live',
                'time': '65', 'minute': '65', 'league': 'Premier League',
                'country': 'England', 'sport': 'football', 'periodScores': [],
            },
            {
                'id': 'evQuiet2', 'eventId': 'evQuiet2',
                'homeTeam': 'Gamma', 'awayTeam': 'Delta',
                'homeScore': 3, 'awayScore': 0, 'status': 'live',
                'time': '85', 'minute': '85', 'league': 'Friendly',
                'country': 'World', 'sport': 'football', 'periodScores': [],
            },
        ], False)

    def fake_detail(eid, sport='football'):
        if eid == 'evHot1':
            return {
                'eventId': eid,
                'stats': lfc.parse_live_stats_feed(SAMPLE_STATS_FEED),
                'playByPlay': [],
                'lineups': {},
                'commentary': [],
                **lfc.parse_live_events_feed(SAMPLE_EVENTS_FEED),
            }
        return {
            'eventId': eid, 'stats': [], 'events': [], 'substitutions': [], 'timeline': [],
            'periodScores': [], 'playByPlay': [], 'lineups': {}, 'commentary': [],
            'redCardsHome': 0, 'redCardsAway': 0, 'yellowCardsHome': 0, 'yellowCardsAway': 0,
            'goalsHome': 0, 'goalsAway': 0,
        }

    monkeypatch.setattr(api_server, '_fetch_livesport_live_scores_cached', fake_scores)
    monkeypatch.setattr(api_server, '_fetch_live_match_detail_cached', fake_detail)

    client = api_server.app.test_client()
    r1 = client.get('/api/live-match?event_id=evHot1&sport=football&home_score=0&away_score=0&minute=65&status=live').get_json()
    r2 = client.get('/api/live-match?event_id=evHot1&sport=football&home_score=1&away_score=0&minute=72&status=live').get_json()
    assert len(r1['probHistory']) == 1
    assert len(r2['probHistory']) == 2
    assert r2['probHistory'][1]['home'] > r2['probHistory'][0]['home']
    assert len(r2['timeline']) == 5

    hot = client.get('/api/live-hot?sport=football').get_json()
    assert hot['liveTotal'] == 2
    assert hot['count'] >= 1
    assert hot['matches'][0]['eventId'] == 'evHot1'
    assert hot['matches'][0]['hotScore'] >= 50
    assert 'pick' not in hot['matches'][0]  # paywall-safe


def test_parse_live_commentary_real_flashscore_and_espn_lineups():
    real_lc = (
        "MA÷¬~MB÷90+5'¬MK÷90:00 +4:08¬MC÷whistle¬MD÷That's all for today as the game is over.¬MF÷1¬"
        "~MB÷90+1'¬MK÷90:00 +0:44¬MC÷¬MD÷Georginio Rutter (Brighton) is flagged for offside.¬"
    )
    rows = lfc.parse_live_commentary_feed(real_lc)
    assert len(rows) == 2
    assert rows[0] == {
        'minute': "90+5'",
        'text': "That's all for today as the game is over.",
        'icon': 'whistle',
    }
    assert rows[1]['minute'] == "90+1'"
    assert 'Rutter' in rows[1]['text']

    soccer_summary = {
        'rosters': [
            {
                'homeAway': 'home',
                'formation': '4-2-3-1',
                'team': {'displayName': 'Brighton & Hove Albion'},
                'roster': [
                    {'starter': True, 'jersey': '1', 'athlete': {'displayName': 'Bart Verbruggen'}, 'position': {'abbreviation': 'G'}},
                    {'starter': False, 'jersey': '23', 'athlete': {'displayName': 'Jason Steele'}, 'position': {'abbreviation': 'G'}},
                ],
            },
            {
                'homeAway': 'away',
                'formation': '3-4-2-1',
                'team': {'displayName': 'Ipswich Town'},
                'roster': [
                    {'starter': True, 'jersey': '28', 'athlete': {'displayName': 'Christian Walton'}, 'position': {'abbreviation': 'G'}},
                ],
            },
        ],
    }
    s_li = lfc.parse_espn_summary_lineups(soccer_summary, 'Brighton', 'Ipswich')
    assert s_li['homeFormation'] == '4-2-3-1'
    assert s_li['awayFormation'] == '3-4-2-1'
    assert s_li['homeStarters'] == [{'name': 'Bart Verbruggen', 'number': '1', 'position': 'G'}]
    assert s_li['homeBench'] == [{'name': 'Jason Steele', 'number': '23', 'position': 'G'}]
    assert s_li['awayStarters'] == [{'name': 'Christian Walton', 'number': '28', 'position': 'G'}]

    nba_summary = {
        'header': {'competitions': [{'competitors': [
            {'homeAway': 'home', 'team': {'displayName': 'Atlanta Hawks'}},
            {'homeAway': 'away', 'team': {'displayName': 'Detroit Pistons'}},
        ]}]},
        'boxscore': {'players': [
            {
                'team': {'displayName': 'Detroit Pistons'},
                'statistics': [{'athletes': [
                    {'starter': True, 'athlete': {'displayName': 'John Collins', 'jersey': '20', 'position': {'abbreviation': 'PF'}}},
                ]}],
            },
            {
                'team': {'displayName': 'Atlanta Hawks'},
                'statistics': [{'athletes': [
                    {'starter': True, 'athlete': {'displayName': 'Onyeka Okongwu', 'jersey': '17', 'position': {'abbreviation': 'C'}}},
                    {'starter': False, 'athlete': {'displayName': 'Kobe Bufkin', 'jersey': '4', 'position': {'abbreviation': 'PG'}}},
                ]}],
            },
        ]},
    }
    b_li = lfc.parse_espn_summary_lineups(nba_summary, 'Atlanta Hawks', 'Detroit Pistons')
    assert b_li['homeStarters'][0]['name'] == 'Onyeka Okongwu'
    assert b_li['homeBench'][0]['name'] == 'Kobe Bufkin'
    assert b_li['awayStarters'][0]['name'] == 'John Collins'


def test_api_matches_lookup_and_live_match_espn_fallback(monkeypatch, tmp_path):
    monkeypatch.setattr(api_server, 'RESULTS_DIR', str(tmp_path))
    match_file = tmp_path / 'matches_2026-12-26_football_forebet.json'
    match_file.write_text(json.dumps({
        'matches': [
            {
                'id': 'm-free-1',
                'eventId': 'evFree1',
                'sport': 'football',
                'homeTeam': 'Arsenal',
                'awayTeam': 'Chelsea',
                'time': '15:00',
                'date': '2026-12-26',
                'league': 'Premier League',
                'odds': {'home': 1.85, 'draw': 3.50, 'away': 4.10},
                'predictionGrade': 'B',
                'scoring': {'pick': '1', 'prob': 58.0, 'ev': 0.07},
            },
            {
                'id': 'm-lock-1',
                'eventId': 'evLock1',
                'sport': 'football',
                'homeTeam': 'Liverpool',
                'awayTeam': 'Everton',
                'time': '17:30',
                'date': '2026-12-26',
                'league': 'Premier League',
                'odds': {'home': 1.55, 'draw': 4.10, 'away': 6.00},
                'predictionGrade': 'A',
                'scoring': {'pick': '1', 'prob': 72.0, 'ev': 0.12},
            },
        ],
    }), encoding='utf-8')
    monkeypatch.setattr(api_server, 'find_result_files', lambda d=None, s=None: [str(match_file)] if d in (None, '2026-12-26') else [])
    monkeypatch.setattr(api_server, 'resolve_logos_for_page', lambda rows: None)
    monkeypatch.setattr(api_server, '_apply_availability', lambda rows, d: None)
    monkeypatch.setattr(api_server, '_apply_odds_and_news', lambda rows, d: None)
    monkeypatch.setattr(api_server, '_current_user_is_subscriber', lambda: False)

    client = api_server.app.test_client()
    r_bad = client.get('/api/matches/lookup')
    assert r_bad.status_code == 400

    r_eid = client.get('/api/matches/lookup?event_id=evFree1&date=2026-12-26&sport=football')
    assert r_eid.status_code == 200
    assert r_eid.get_json()['homeTeam'] == 'Arsenal'

    r_pair = client.get('/api/matches/lookup?home=Arsenal&away=Chelsea&date=2026-12-26&sport=football')
    assert r_pair.status_code == 200
    assert r_pair.get_json()['eventId'] == 'evFree1'

    # Paywall hides Grade A for anonymous users
    r_lock = client.get('/api/matches/lookup?event_id=evLock1&date=2026-12-26&sport=football').get_json()
    assert r_lock['locked'] is True
    assert not r_lock.get('homeTeam')

    # Unlocks for subscribers
    monkeypatch.setattr(api_server, '_current_user_is_subscriber', lambda: True)
    r_unlock = client.get('/api/matches/lookup?event_id=evLock1&date=2026-12-26&sport=football').get_json()
    assert not r_unlock.get('locked')
    assert r_unlock['homeTeam'] == 'Liverpool'

    r_404 = client.get('/api/matches/lookup?event_id=nonexistent&date=2026-12-26&sport=football')
    assert r_404.status_code == 404

    # /api/live-match ESPN lineups fallback
    monkeypatch.setattr(api_server, '_fetch_live_match_detail_cached', lambda eid, sport='football': {
        'eventId': eid, 'stats': [], 'events': [], 'substitutions': [], 'timeline': [],
        'periodScores': [], 'playByPlay': [], 'lineups': {}, 'commentary': [],
        'redCardsHome': 0, 'redCardsAway': 0, 'yellowCardsHome': 0, 'yellowCardsAway': 0,
        'goalsHome': 0, 'goalsAway': 0,
    })
    monkeypatch.setattr(lfc, 'fetch_espn_live_lineups', lambda sport, h, a, date_str=None: {
        'homeFormation': '4-3-3', 'awayFormation': '4-4-2',
        'homeStarters': [{'name': 'Raya D.', 'number': '22', 'position': 'GK'}],
        'awayStarters': [{'name': 'Sanchez R.', 'number': '1', 'position': 'GK'}],
        'homeBench': [], 'awayBench': [], 'source': 'espn', 'confirmed': True,
    })
    r_live = client.get('/api/live-match?event_id=evFree1&sport=football&home=Arsenal&away=Chelsea&date=2026-12-26&status=live&home_score=1&away_score=0&minute=30').get_json()
    assert r_live['lineups']['source'] == 'espn'
    assert r_live['lineups']['homeFormation'] == '4-3-3'
    assert r_live['lineups']['homeStarters'][0]['name'] == 'Raya D.'


def test_live_logos_and_paywall_safe_predictions_enrichment(monkeypatch, tmp_path):
    feed = (
        '~ZA÷ENGLAND: Premier League¬ZY÷England¬ZE÷pl1¬'
        '~AA÷evLogo1¬AD÷1798201800¬AE÷Arsenal¬AF÷Chelsea¬AB÷2¬AC÷13¬AG÷2¬AH÷1¬AO÷1798202500'
        '¬OA÷arsenal123.png¬OB÷chelsea456.png¬'
    )
    parsed = lfc.parse_day_feed(feed, 'football')
    assert parsed[0]['home_logo'] == 'https://static.flashscore.com/res/image/data/arsenal123.png'
    assert parsed[0]['away_logo'] == 'https://static.flashscore.com/res/image/data/chelsea456.png'

    monkeypatch.setattr(api_server, 'RESULTS_DIR', str(tmp_path))
    api_server._live_preds_cache.update(sig=None, by_eid={}, by_pair={}, by_pair_any={})
    api_server._live_scores_cache_map.clear()
    api_server._live_hot_cache.clear()

    today_str = api_server.datetime.now().strftime('%Y-%m-%d')
    pred_file = tmp_path / f'matches_{today_str}_football_forebet.json'
    pred_file.write_text(json.dumps({
        'matches': [
            {
                'id': 'p-b',
                'eventId': 'evB1',
                'sport': 'football',
                'homeTeam': 'Arsenal',
                'awayTeam': 'Chelsea',
                'time': '15:00',
                'date': today_str,
                'league': 'Premier League',
                'odds': {'home': 1.85, 'draw': 3.50, 'away': 4.10},
                'predictionGrade': 'B',
                'scoring': {'pick': '1', 'prob': 60.0, 'ev': 0.11, 'edge': 6.0},
                'forebet': {'prediction': '1', 'probability': 60, 'homeProb': 60, 'drawProb': 22, 'awayProb': 18, 'exactScore': '2-1', 'overUnder': 'Over 2.5', 'btts': 'Yes'},
            },
            {
                'id': 'p-a',
                'eventId': 'evA1',
                'sport': 'football',
                'homeTeam': 'Liverpool',
                'awayTeam': 'Everton',
                'time': '17:30',
                'date': today_str,
                'league': 'Premier League',
                'odds': {'home': 1.55, 'draw': 4.10, 'away': 6.00},
                'predictionGrade': 'A',
                'scoring': {'pick': '1', 'prob': 74.0, 'ev': 0.15, 'edge': 9.5},
                'forebet': {'prediction': '1', 'probability': 74, 'homeProb': 74, 'drawProb': 16, 'awayProb': 10},
            },
        ],
    }), encoding='utf-8')

    monkeypatch.setattr(api_server, 'find_result_files', lambda d=None, s=None: [str(pred_file)] if d == today_str else [])
    monkeypatch.setattr(api_server, '_fetch_livesport_live_scores_cached', lambda sport: ([
        {
            'id': 'evB1', 'eventId': 'evB1',
            'homeTeam': 'Arsenal', 'awayTeam': 'Chelsea',
            'homeScore': 2, 'awayScore': 1, 'status': 'live',
            'time': '67', 'minute': '67', 'league': 'Premier League',
            'country': 'England', 'sport': 'football', 'periodScores': [[1, 1], [1, 0]],
            'homeLogo': 'https://static.flashscore.com/res/image/data/arsenal123.png',
            'awayLogo': 'https://static.flashscore.com/res/image/data/chelsea456.png',
        },
        {
            'id': 'evA1', 'eventId': 'evA1',
            'homeTeam': 'Liverpool', 'awayTeam': 'Everton',
            'homeScore': 1, 'awayScore': 1, 'status': 'live',
            'time': '54', 'minute': '54', 'league': 'Premier League',
            'country': 'England', 'sport': 'football', 'periodScores': [[1, 1]],
            'homeLogo': 'https://static.flashscore.com/res/image/data/liv.png',
            'awayLogo': 'https://static.flashscore.com/res/image/data/eve.png',
        },
        {
            'id': 'evNone1', 'eventId': 'evNone1',
            'homeTeam': 'Team X', 'awayTeam': 'Team Y',
            'homeScore': 0, 'awayScore': 0, 'status': 'live',
            'time': '22', 'minute': '22', 'league': 'Cup',
            'country': 'World', 'sport': 'football', 'periodScores': [],
        },
    ], False))
    monkeypatch.setattr(api_server, '_fetch_live_match_detail_cached', lambda eid, sport='football': {
        'eventId': eid, 'stats': lfc.parse_live_stats_feed(SAMPLE_STATS_FEED),
        **lfc.parse_live_events_feed(SAMPLE_EVENTS_FEED),
    })

    # Anonymous user: Grade B visible + winning + logos, Grade A LOCKED, unpredicted untouched
    monkeypatch.setattr(api_server, '_current_user_is_subscriber', lambda: False)
    client = api_server.app.test_client()
    resp = client.get('/api/live-scores?sport=football')
    assert 'no-store' in (resp.headers.get('Cache-Control') or '').lower()
    rows = {r['eventId']: r for r in resp.get_json()['scores']}

    b_row = rows['evB1']
    assert b_row['homeLogo'] == 'https://static.flashscore.com/res/image/data/arsenal123.png'
    assert b_row['predictionGrade'] == 'B'
    assert b_row['predictionLocked'] is False
    assert b_row['pick'] == '1' and b_row['pickLabel'] == 'Arsenal'
    assert b_row['pickOdds'] == 1.85 and b_row['pickStatus'] == 'winning'
    assert b_row['exactScore'] == '2-1' and b_row['overUnder'] == 'Over 2.5'

    a_row = rows['evA1']
    assert a_row['predictionGrade'] == 'A'
    assert a_row['predictionLocked'] is True
    assert 'pick' not in a_row and 'pickOdds' not in a_row and 'preProbs' not in a_row

    n_row = rows['evNone1']
    assert 'pick' not in n_row and 'predictionGrade' not in n_row

    # Hot scanner also masks Grade A for anon
    hot_anon = client.get('/api/live-hot?sport=football').get_json()
    hot_by_id = {m['eventId']: m for m in hot_anon['matches']}
    if 'evA1' in hot_by_id:
        assert hot_by_id['evA1']['predictionLocked'] is True
        assert 'pick' not in hot_by_id['evA1']
    if 'evB1' in hot_by_id:
        assert hot_by_id['evB1']['pick'] == '1'

    # Subscriber: Grade A unlocked!
    monkeypatch.setattr(api_server, '_current_user_is_subscriber', lambda: True)
    sub_rows = {r['eventId']: r for r in client.get('/api/live-scores?sport=football').get_json()['scores']}
    assert sub_rows['evA1']['predictionLocked'] is False
    assert sub_rows['evA1']['pick'] == '1'
    assert sub_rows['evA1']['pickStatus'] == 'drawing'
    assert sub_rows['evA1']['pickOdds'] == 1.55
