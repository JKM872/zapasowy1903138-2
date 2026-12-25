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
    '~III÷g1¬IA÷1¬IB÷14\'¬IK÷Goal¬IF÷Saka B.¬INX÷1¬IOX÷0¬'
    '~III÷s1¬IA÷1¬IB÷60\'¬IK÷Substitution - Out¬IF÷Odegaard M.¬'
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
    monkeypatch.setattr(api_server, '_fetch_live_match_detail_cached', lambda eid: {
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
