"""Tests for EN/USD sprint: server-side Glass Wall gating, Live Heartbeat, and 7-Day Proof Bar."""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timedelta, timezone

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import api_security  # noqa: E402
import api_server  # noqa: E402
import fan_feed  # noqa: E402
import proof_feed  # noqa: E402
import top_feed  # noqa: E402
import totals_feed  # noqa: E402
import weekend_feed  # noqa: E402


class TestServerSideGlassWall:
    def test_top_feed_free_preview_3_masks_all_grade_a_and_excess_bc(self, tmp_path):
        res = tmp_path / 'results'
        res.mkdir()
        picks = [
            {'match': f'GradeAHome{i} vs GradeAAway{i}', 'pick': f'GradeAHome{i}', 'odds': 2.0 + i * 0.1,
             'sport': 'football', 'time': '18:00', 'grade': 'A', 'league': f'League A{i}'}
            for i in range(2)
        ] + [
            {'match': f'Home{i} vs Away{i}', 'pick': f'Home{i}', 'odds': 2.0 + i * 0.1,
             'sport': 'football', 'time': '18:00', 'grade': 'B', 'league': f'League {i}'}
            for i in range(5)
        ]
        (res / 'top_2026-12-05.json').write_text(json.dumps(picks), encoding='utf-8')
        sp = tmp_path / 'store.json'
        sp.write_text('{}', encoding='utf-8')
        top_feed._store_cache.update(mtime=None, index={}, path=None)

        guest = top_feed.load_top(str(res), str(sp), is_subscriber=False, remote=False, free_preview=3)
        day = guest['days'][0]
        assert len(day['picks']) == 3
        assert all(p['grade'] == 'B' for p in day['picks'])
        assert day['locked'] == 4
        assert guest['freePreviewCount'] == 3
        assert guest['totalLockedCount'] == 4
        previews = day['lockedPreviews']
        assert len(previews) == 4
        raw_preview_str = json.dumps(previews) + json.dumps(day['picks'])
        for i in range(2):
            assert f'GradeAHome{i}' not in raw_preview_str
            assert f'GradeAAway{i}' not in raw_preview_str
        for i in range(3, 5):
            assert f'Home{i}' not in raw_preview_str
            assert f'Away{i}' not in raw_preview_str
        for lp in previews:
            assert lp['locked'] is True
            assert lp['sport'] == 'football'
            assert 'match' not in lp and 'pick' not in lp
            assert lp.get('odds') is None
            assert lp.get('closingOdds') is None

    def test_totals_feed_free_preview_3_unlocks_top3_bc_and_masks_all_grade_a(self, tmp_path, monkeypatch):
        monkeypatch.delenv('PICKLY_DATA_KEY', raising=False)
        out = tmp_path / 'outputs'
        out.mkdir()
        picks = [
            {
                'id': f'tot-a-{i}', 'date': '2026-12-05', 'sport': 'football', 'league': f'PL A{i}',
                'time': '19:00', 'kickoff': '2026-12-05T18:00:00Z',
                'home': f'SecretAHome{i}', 'away': f'SecretAAway{i}',
                'market': 'over_under', 'line': 2.5, 'side': 'OVER',
                'pickLabel': 'Over 2.5', 'odds': 1.95, 'edgePct': 9.5, 'grade': 'A',
                'bookmaker': 'pinnacle', 'result': None,
            }
            for i in range(2)
        ] + [
            {
                'id': f'tot-{i}', 'date': '2026-12-05', 'sport': 'football', 'league': f'PL {i}',
                'time': '19:00', 'kickoff': '2026-12-05T18:00:00Z',
                'home': f'SecretHome{i}', 'away': f'SecretAway{i}',
                'market': 'over_under', 'line': 2.5, 'side': 'OVER',
                'pickLabel': 'Over 2.5', 'odds': 1.95, 'edgePct': 9.0 - i, 'grade': 'B',
                'bookmaker': 'pinnacle', 'result': None,
            }
            for i in range(5)
        ]
        p = out / 'totals_btts.json'
        p.write_text(json.dumps({
            'updatedAt': '2026-12-05T10:00:00Z',
            'record': {'all': {'n': 0, 'won': 0, 'void': 0, 'hitPct': None, 'roiPct': None, 'profitUnits': None, 'avgOdds': None}},
            'days': [{'date': '2026-12-05', 'picks': picks}],
        }), encoding='utf-8')

        guest = totals_feed.load_totals(is_subscriber=False, path=p, free_preview=3)
        res_picks = guest['days'][0]['picks']
        unlocked = [x for x in res_picks if not x['locked']]
        locked = [x for x in res_picks if x['locked']]
        assert len(unlocked) == 3
        assert all(x['grade'] == 'B' for x in unlocked)
        assert len(locked) == 4
        assert guest['freePreviewCount'] == 3
        assert guest['totalLockedCount'] == 4
        for masked in locked:
            assert masked['locked'] is True
            assert masked['kickoff_utc'] == '2026-12-05T18:00:00Z'
            for forbidden in ('home', 'away', 'match', 'pickLabel', 'side', 'odds', 'stats'):
                assert forbidden not in masked
        blob = json.dumps(locked) + json.dumps(unlocked)
        assert 'SecretAHome0' not in blob and 'SecretAHome1' not in blob
        assert 'SecretHome3' not in blob and 'SecretAway4' not in blob

    def test_weekend_feed_free_preview_3_unlocks_3_bc_legs_and_masks_all_grade_a(self, tmp_path):
        res = tmp_path / 'results'
        res.mkdir()
        now = datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc)
        slips = [{
            'id': 'S1', 'status': 'pending', 'combinedOdds': 6.0,
            'legs': [
                {
                    'id': f'LA{i}', 'sport': 'football', 'league': 'PL', 'date': '2026-12-06',
                    'kickoff': '2026-12-06T16:00:00Z', 'status': 'pending',
                    'match': f'WkGradeAHome{i} vs WkGradeAAway{i}',
                    'home': f'WkGradeAHome{i}', 'away': f'WkGradeAAway{i}', 'pick': f'WkGradeAHome{i}',
                    'price': 1.85, 'edgePct': 6.2, 'grade': 'A',
                }
                for i in range(2)
            ] + [
                {
                    'id': f'L{i}', 'sport': 'football', 'league': 'PL', 'date': '2026-12-06',
                    'kickoff': '2026-12-06T16:00:00Z', 'status': 'pending',
                    'match': f'WkHome{i} vs WkAway{i}',
                    'home': f'WkHome{i}', 'away': f'WkAway{i}', 'pick': f'WkHome{i}',
                    'price': 1.85, 'edgePct': 6.2, 'grade': 'B',
                }
                for i in range(5)
            ],
        }]
        (res / 'weekend_2026-12-04.json').write_text(json.dumps({
            'friday': '2026-12-04', 'slips': slips,
        }), encoding='utf-8')

        guest = weekend_feed.load_weekend(str(res), is_subscriber=False, remote=False, now=now, free_preview=3)
        legs = guest['weekends'][0]['slips'][0]['legs']
        unlocked = [l for l in legs if not l['locked']]
        locked = [l for l in legs if l['locked']]
        assert len(unlocked) == 3
        assert all(l['grade'] == 'B' for l in unlocked)
        assert len(locked) == 4
        assert guest['freePreviewCount'] == 3
        assert guest['totalLockedCount'] == 4
        for masked in locked:
            assert masked['locked'] is True
            assert masked['kickoff_utc'] == '2026-12-06T16:00:00Z'
            for forbidden in ('home', 'away', 'match', 'pick', 'price'):
                assert forbidden not in masked
        assert 'WkGradeAHome' not in json.dumps(legs)

    def test_apply_paywall_masks_grade_a_on_matches_board(self):
        sample = {
            'id': 'm1',
            'date': '2026-12-09',
            'time': '18:00',
            'sport': 'football',
            'league': 'WE League',
            'homeTeam': 'Hiroshima K',
            'awayTeam': 'Parceiro Nagano K',
            'homeLogo': 'https://example.com/h.png',
            'awayLogo': 'https://example.com/a.png',
            'homeForm': ['W', 'W'],
            'awayForm': ['L', 'D'],
            'h2h': {'home': 3, 'draw': 0, 'away': 1},
            'focusTeam': 'home',
            'odds': {'home': 1.85, 'draw': 3.4, 'away': 4.2, 'bookmaker': 'Pinnacle'},
            'predictionGrade': 'A',
            'scoring': {'pick': '1', 'ev': 0.207, 'edge': 14.8, 'confidence': 86},
            'forebet': {'prediction': '1', 'probability': 86},
            'gemini': {'verdict': '1', 'reasoning': 'Strong home form'},
            'oddsMove': {'verdict': 'warto'},
            'availabilityInfo': {'badge': 'Full strength'},
            'confidence': 86,
            'value_bet': True,
        }
        masked = api_server.apply_paywall(dict(sample), is_subscriber=False)
        assert masked['locked'] is True
        assert masked['id'].startswith('locked-a-')
        assert masked['homeTeam'] == ''
        assert masked['awayTeam'] == ''
        assert masked['odds'] == {'home': None, 'draw': None, 'away': None, 'bookmaker': None}
        assert masked['homeLogo'] is None
        assert masked['awayLogo'] is None
        assert masked['homeForm'] == []
        assert masked['awayForm'] == []
        assert masked['h2h'] is None
        assert masked['focusTeam'] is None
        assert masked['scoring'] is None
        assert masked['forebet'] is None
        assert masked['gemini'] is None
        assert masked['oddsMove'] is None
        assert masked['availabilityInfo'] is None
        assert masked['confidence'] == 0
        assert masked['value_bet'] is False
        assert 'Hiroshima' not in json.dumps(masked)
        assert '1.85' not in json.dumps(masked)

        pro = api_server.apply_paywall(dict(sample), is_subscriber=True)
        assert pro.get('locked') is not True
        assert pro['homeTeam'] == 'Hiroshima K'
        assert pro['awayTeam'] == 'Parceiro Nagano K'
        assert pro['odds']['home'] == 1.85
        assert pro['scoring']['pick'] == '1'
        assert pro['forebet']['prediction'] == '1'
        assert pro['value_bet'] is True

    def test_dropping_odds_api_top3_free_and_no_leak_and_past_open(self, monkeypatch):
        today = datetime.now(timezone.utc).date().isoformat()
        past = (datetime.now(timezone.utc).date() - timedelta(days=2)).isoformat()

        def fake_load(date=None, sport=None):
            d = date or today
            return {
                'date': d,
                'sportCounts': {'football': 5},
                'availableDates': [today, past],
                'events': [
                    {
                        'matchId': 100 + i, 'sport': 'football', 'league': 'Premier League',
                        'homeTeam': f'DropHome{i}', 'awayTeam': f'DropAway{i}',
                        'eventDate': d, 'eventTime': '20:00',
                        'matchUrl': f'https://example.com/{i}', 'livesportUrl': '',
                        'outcome': '1', 'focusTeam': 'home',
                        'openOdds': 2.5, 'currentOdds': 1.85, 'maxOdds': 2.5,
                        'dropPct': 26.0 - i, 'homeForm': ['W'], 'awayForm': ['L'],
                        'h2hCount': 3, 'h2hHomeWins': 2, 'h2hAwayWins': 1, 'h2hWinRate': 0.67,
                        'lastH2hDate': '', 'lastH2hScore': '', 'formAdvantage': True,
                        'favorite': 'home', 'advancedScore': 80,
                        'forebetPrediction': '1', 'forebetProbability': 65,
                        'enrichmentStatus': 'enriched', 'scrapedAt': f'{d}T09:00:00Z',
                    }
                    for i in range(5)
                ],
            }

        monkeypatch.setattr('dropping_odds_feed.load_dropping_odds', fake_load)
        monkeypatch.setattr('dropping_odds_feed.summarise', lambda evs: {'count': len(evs)})
        monkeypatch.setattr(api_server, '_current_user_is_subscriber', lambda: False)

        api_server.app.config['TESTING'] = True
        c = api_server.app.test_client()

        r = c.get(f'/api/dropping-odds?date={today}')
        assert r.status_code == 200
        body = r.get_json()
        evs = body['events']
        assert len(evs) == 5
        assert body['freePreviewCount'] == 3
        assert body['lockedCount'] == 2
        assert [e['locked'] for e in evs] == [False, False, False, True, True]
        assert evs[0]['homeTeam'] == 'DropHome0'
        for masked in evs[3:]:
            assert masked['locked'] is True
            assert masked['drop_pct'] < 0
            assert masked['kickoff_utc'] is not None
            for forbidden in ('homeTeam', 'awayTeam', 'outcome', 'matchUrl', 'ourPick', 'homeForm', 'h2hCount'):
                assert forbidden not in masked
        assert 'DropHome3' not in json.dumps(evs[3:])

        # Subscriber gets all 5 unlocked
        monkeypatch.setattr(api_server, '_current_user_is_subscriber', lambda: True)
        r_sub = c.get(f'/api/dropping-odds?date={today}')
        assert all(not e['locked'] for e in r_sub.get_json()['events'])

        # Past date stays 100% open for guests
        monkeypatch.setattr(api_server, '_current_user_is_subscriber', lambda: False)
        r_past = c.get(f'/api/dropping-odds?date={past}')
        assert all(not e['locked'] for e in r_past.get_json()['events'])

    def test_home_matches_and_fan_favourites_stay_100pct_open(self, tmp_path, monkeypatch):
        res = tmp_path / 'results'
        res.mkdir()
        (res / 'fanvote_2026-12-06.json').write_text(json.dumps({
            'generatedAt': '2026-12-05T10:00:00Z',
            'sports': {'football': {'picks': [{
                'id': 'f1', 'sport': 'football', 'league': 'PL', 'date': '2026-12-06',
                'kickoff': '2026-12-06T15:00:00Z', 'home': 'OpenH', 'away': 'OpenA',
                'team': 'OpenH', 'side': 'home', 'fanPct': 80, 'votes': 500,
                'band': '80-90', 'status': 'pick', 'odds': {'home': 1.7, 'draw': 3.5, 'away': 4.8},
                'bestPrice': {'price': 1.75},
            }]}},
        }), encoding='utf-8')
        d = fan_feed.load_fan(str(res), is_subscriber=False, remote=False,
                               now=datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc),
                               public_open=True)
        pk = d['days'][0]['sports']['football']['picks'][0]
        assert pk['locked'] is False and pk['home'] == 'OpenH'

        # Verify /api/matches hides Grade A for guests while keeping Grade B open and Grade A unlocked for Pro
        monkeypatch.setattr(api_server, '_current_user_is_subscriber', lambda: False)
        monkeypatch.setattr(api_server, '_latest_local_date', lambda: '2026-12-05')
        monkeypatch.setattr(api_server, 'find_result_files', lambda d, s=None: ['matches_2026-12-05_football.json'])
        monkeypatch.setattr(api_server, '_sport_from_filename', lambda p: 'football')
        monkeypatch.setattr(api_server, 'load_matches_from_file', lambda p: [
            {
                'homeTeam': 'OpenBoardH', 'awayTeam': 'OpenBoardA', 'sport': 'football',
                'date': '2026-12-05', 'time': '19:00', 'predictionGrade': 'A', 'qualifies': True,
                'odds': {'home': 1.85, 'away': 2.05},
                'scoring': {'pick': '1', 'prob': 66.0, 'ev': 8.0, 'edge': 6.0, 'kelly': 2.0, 'confidence': 80, 'dataQuality': 0.9},
            },
            {
                'homeTeam': 'GradeBH', 'awayTeam': 'GradeBA', 'sport': 'football',
                'date': '2026-12-05', 'time': '20:00', 'predictionGrade': 'B', 'qualifies': True,
                'odds': {'home': 1.85, 'away': 2.05},
                'scoring': {'pick': '2', 'prob': 60.0, 'ev': 4.0, 'edge': 3.5, 'kelly': 1.0, 'confidence': 65, 'dataQuality': 0.8},
            },
            {
                'homeTeam': 'NoOddsH', 'awayTeam': 'NoOddsA', 'sport': 'football',
                'date': '2026-12-05', 'time': '21:00', 'predictionGrade': 'C', 'qualifies': False,
            },
        ])
        monkeypatch.setattr(api_server, '_apply_availability', lambda *a, **k: None)
        monkeypatch.setattr(api_server, '_apply_odds_and_news', lambda *a, **k: None)
        monkeypatch.setattr(api_server, 'resolve_logos_for_page', lambda m: m)
        api_server.app.config['TESTING'] = True
        r = api_server.app.test_client().get('/api/matches')
        assert r.status_code == 200
        rows = r.get_json()['data']
        assert all(x['homeTeam'] != 'NoOddsH' for x in rows)
        row_a = next(x for x in rows if x.get('predictionGrade') == 'A')
        row_b = next(x for x in rows if x['homeTeam'] == 'GradeBH')
        assert row_a.get('locked') is True and row_a.get('scoring') is None
        assert row_a['homeTeam'] == '' and row_a['awayTeam'] == ''
        assert row_a['odds']['home'] is None and row_a['odds']['away'] is None
        assert 'OpenBoardH' not in json.dumps(rows) and 'OpenBoardA' not in json.dumps(rows)
        assert not row_b.get('locked') and row_b['scoring']['pick'] == '2' and row_b['odds']['home'] == 1.85

        # Guest team-name search must not act as an oracle for masked Grade A rows
        r_search_guest = api_server.app.test_client().get('/api/matches?search=OpenBoardH')
        assert r_search_guest.status_code == 200
        assert r_search_guest.get_json()['data'] == []

        monkeypatch.setattr(api_server, '_current_user_is_subscriber', lambda: True)
        r_pro = api_server.app.test_client().get('/api/matches')
        assert r_pro.status_code == 200
        row_a_pro = next(x for x in r_pro.get_json()['data'] if x['homeTeam'] == 'OpenBoardH')
        assert not row_a_pro.get('locked') and row_a_pro['scoring']['pick'] == '1' and row_a_pro['odds']['home'] == 1.85

        r_search_pro = api_server.app.test_client().get('/api/matches?search=OpenBoardH')
        assert r_search_pro.status_code == 200
        pro_search_rows = r_search_pro.get_json()['data']
        assert len(pro_search_rows) == 1 and pro_search_rows[0]['homeTeam'] == 'OpenBoardH'


class TestHeartbeatAndProofBar:
    def test_heartbeat_endpoint_and_exempt_under_security(self):
        api_security.limiter.reset()
        api_server.app.config['TESTING'] = True
        api_server.app.config['ENABLE_SECURITY_IN_TESTS'] = True
        try:
            r = api_server.app.test_client().get('/api/heartbeat', headers={'User-Agent': 'curl/8.4.0'})
            assert r.status_code == 200
            d = r.get_json()
            assert d['status'] == 'live'
            assert isinstance(d['matchCount'], int) and d['matchCount'] >= 0
            assert isinstance(d['sportCount'], int) and d['sportCount'] >= 0
            assert isinstance(d['droppingOddsCount'], int)
            assert d['updatedAt'].endswith('Z')
        finally:
            api_server.app.config['ENABLE_SECURITY_IN_TESTS'] = False
            api_security.limiter.reset()

    def test_proof_bar_computes_metrics_and_never_leaks_future_pending(self, tmp_path):
        now = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)
        res = tmp_path / 'results'
        res.mkdir()
        out = tmp_path / 'outputs'
        out.mkdir()
        sp = tmp_path / 'store.json'
        sp.write_text('{}', encoding='utf-8')
        top_feed._store_cache.update(mtime=None, index={}, path=None)

        # Past settled TOP pick + future pending TOP pick (MUST NEVER appear in log)
        (res / 'top_2026-12-03.json').write_text(json.dumps([{
            'match': 'SettledH vs SettledA', 'pick': 'SettledH', 'odds': 2.15,
            'sport': 'football', 'league': 'PL', 'time': '18:00',
            'publishedAt': '2026-12-03T09:00:00Z', 'kickoffUtc': '2026-12-03T18:00:00Z',
        }]), encoding='utf-8')
        (res / 'top_live_2026-12-03.json').write_text(json.dumps({
            'football|SettledH vs SettledA': {'closingOdds': 1.90, 'clvPct': 8.4},
        }), encoding='utf-8')
        (res / 'top_2026-12-05.json').write_text(json.dumps([{
            'match': 'SecretFutureH vs SecretFutureA', 'pick': 'SecretFutureH', 'odds': 2.20,
            'sport': 'football', 'league': 'SecretLeague', 'time': '22:00',
            'publishedAt': '2026-12-05T09:00:00Z', 'kickoffUtc': '2026-12-05T22:00:00Z',
        }]), encoding='utf-8')
        (res / 'forebet_settled.json').write_text(json.dumps({
            '2026-12-03|football|SettledH|SettledA': {'status': 'settled', 'winner': 'home', 'score': '2-0'},
        }), encoding='utf-8')

        # Future dropping-odds signal (22:00 kickoff) -> must NOT leak into log/biggestCatch
        # Past dropping-odds signal (2026-12-04) -> enters log & biggestCatch cleanly
        (out / 'oddssafari_dropping_2026-12-04_football.json').write_text(json.dumps({
            'meta': {'generated_at': '2026-12-04T09:00:00Z'},
            'qualified': [{
                'match_id': 'd1', 'sport': 'football', 'league': 'Serie A',
                'home_team': 'CatchHome', 'away_team': 'CatchAway',
                'event_date': '2026-12-04', 'event_time': '15:00',
                'dropped_outcome': '1', 'open_odds': 2.50, 'current_odds': 1.80, 'drop_pct': 28.0,
            }],
        }), encoding='utf-8')
        (out / 'oddssafari_dropping_2026-12-05_football.json').write_text(json.dumps({
            'meta': {'generated_at': '2026-12-05T09:00:00Z'},
            'qualified': [{
                'match_id': 'd2', 'sport': 'football', 'league': 'LaLiga',
                'home_team': 'SecretFutureDropH', 'away_team': 'SecretFutureDropA',
                'event_date': '2026-12-05', 'event_time': '22:00',
                'dropped_outcome': '1', 'open_odds': 3.00, 'current_odds': 1.50, 'drop_pct': 50.0,
            }],
        }), encoding='utf-8')

        (out / 'totals_btts.json').write_text(json.dumps({
            'days': [{
                'date': '2026-12-04',
                'picks': [
                    {'market': 'btts', 'result': {'status': 'lost'}},
                    {'market': 'over_under', 'result': {'status': 'lost'}},
                ],
            }],
        }), encoding='utf-8')

        proof = proof_feed.load_proof_bar(
            results_dir=str(res), outputs_dir=str(out), store_path=str(sp),
            totals_path=str(out / 'totals_btts.json'), window_days=7, now=now,
        )
        assert proof['avgClvBeatPct'] == 8.4
        assert proof['clvBasis'] == 'pinnacle_close'
        # Match Winner totals strictly exclude BTTS / Over-Under picks
        assert proof['totalSignalsLogged'] == 4
        assert proof['settledCount'] == 1 and proof['wonCount'] == 1 and proof['lostCount'] == 0
        assert proof['totalsSignalsCount'] == 2 and proof['totalsSettledCount'] == 2 and proof['totalsLostCount'] == 2
        assert proof['biggestCatch']['match'] == 'CatchHome vs CatchAway'
        assert proof['biggestCatch']['dropPct'] == 28.0
        blob = json.dumps(proof)
        assert 'SecretFutureH' not in blob
        assert 'SecretFutureDropH' not in blob
