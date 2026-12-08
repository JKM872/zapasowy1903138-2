"""End-to-end tests for the canonical partial/retired score guard across all pipelines."""
import json
from pathlib import Path

import pytest

import result_store as rs
import top_feed
from tools import build_team_index, settle_events, settle_user_bets, totals_btts


class TestResultStoreGuard:
    @pytest.mark.parametrize('sport,sh,sa,expected', [
        ('basketball', 22, 20, False),
        ('basketball', 16, 16, False),
        ('basketball', 84, 86, True),
        ('volleyball', 1, 0, False),
        ('volleyball', 2, 1, False),
        ('volleyball', 3, 1, True),
        ('tennis', 1, 0, False),
        ('tennis', 1, 1, False),
        ('tennis', 2, 0, True),
        ('handball', 6, 14, False),
        ('handball', 12, 40, True),
        ('football', 1, 0, True),
        ('football', 0, 0, True),
    ])
    def test_is_plausible_score(self, sport, sh, sa, expected):
        assert rs.is_plausible_score(sport, sh, sa) is expected

    def test_add_result_rejects_partial_and_self_heals_corrupted(self, tmp_path):
        store = rs.ResultStore(str(tmp_path / 'store.json'))
        url = 'https://www.livesport.com/pl/mecz/koszykowka/chiba/shinshu/?mid=OOoZYEiK'
        assert store.add_result(
            url, {'status': 'finished', 'score_home': 22, 'score_away': 20, 'winner': 'home'},
            sport='basketball', home_team='Shinshu', away_team='Chiba', date='2026-12-07',
        ) is False
        assert url not in store

        # Simulate pre-existing legacy corrupted row in store: valid final score must self-heal it.
        store._data[url] = {
            'status': 'finished', 'score_home': 22, 'score_away': 20, 'winner': 'home',
            'sport': 'basketball', 'home_team': 'Shinshu', 'away_team': 'Chiba', 'date': '2026-12-07',
        }
        assert store.add_result(
            url, {'status': 'finished', 'score_home': 84, 'score_away': 86, 'winner': 'away'},
            sport='basketball', home_team='Shinshu', away_team='Chiba', date='2026-12-07',
        ) is True
        assert store.get_result(url)['score_home'] == 84
        assert store.get_result(url)['winner'] == 'away'

        # Once valid finished score is stored, it must NOT be overwritten.
        assert store.add_result(
            url, {'status': 'finished', 'score_home': 90, 'score_away': 80, 'winner': 'home'},
            sport='basketball', home_team='Shinshu', away_team='Chiba', date='2026-12-07',
        ) is False


class TestProducersAndConsumersGuard:
    def test_settle_event_marks_retired_tennis_as_void(self):
        ev = {
            'id': 17703149,
            'status': {'type': 'finished', 'description': 'Retired'},
            'homeScore': {'current': 1},
            'awayScore': {'current': 0},
        }
        res = settle_events.settle_event(ev, 'tennis')
        assert res is not None and res['status'] == 'void'

    def test_top_feed_forebet_settled_skips_implausible_and_keeps_void(self, tmp_path):
        (tmp_path / 'forebet_settled.json').write_text(json.dumps({
            '2026-12-06|tennis|F. Peliwo|A. Habib': {
                'status': 'settled', 'score': '1-0', 'winner': 'home',
            },
            '2026-12-01|tennis|L. Maxted|C. Kingsley': {
                'status': 'void', 'score': '1-0', 'winner': None,
            },
            '2026-12-01|basketball|Olomouc|Pardubice 2': {
                'status': 'settled', 'score': '65-69', 'winner': 'away',
            },
        }), encoding='utf-8')
        top_feed._forebet_cache.clear()
        idx = top_feed._forebet_settled(str(tmp_path))
        assert ('2026-12-06', 'f peliwo', 'a habib') not in idx
        assert idx[('2026-12-01', 'l maxted', 'c kingsley')]['void'] is True
        assert idx[('2026-12-01', 'olomouc', 'pardubice 2')]['winner'] == 'away'

    def test_totals_and_user_bets_ignore_partial_store_scores(self, tmp_path):
        rstore = tmp_path / 'result_store.json'
        rstore.write_text(json.dumps({
            'https://x/hb': {
                'status': 'finished', 'sport': 'handball', 'date': '2026-12-07',
                'home_team': 'Turcja K', 'away_team': 'Hiszpania K',
                'score_home': 6, 'score_away': 14, 'winner': 'away',
            },
            'https://x/vb': {
                'status': 'finished', 'sport': 'volleyball', 'date': '2026-12-07',
                'home_team': 'Union Napoli', 'away_team': 'Porto Viro',
                'score_home': 1, 'score_away': 0, 'winner': 'home',
            },
        }), encoding='utf-8')
        t_store = {'days': [{'date': '2026-12-07', 'picks': [
            {'sport': 'handball', 'home': 'Turcja K', 'away': 'Hiszpania K',
             'market': 'over_under', 'side': 'OVER', 'line': 53.5, 'result': None},
            {'sport': 'volleyball', 'home': 'Union Napoli', 'away': 'Porto Viro',
             'market': 'sets_ou', 'side': 'UNDER', 'line': 4.0, 'result': None},
        ]}]}
        assert totals_btts.settle_store_days(t_store, result_store_path=Path(rstore)) == 0
        assert all(p['result'] is None for p in t_store['days'][0]['picks'])

        idx, _ = settle_user_bets._load_finished_index(
            result_store_path=Path(rstore), aliases_path=tmp_path / 'missing_aliases.json',
        )
        assert idx == {}

    def test_build_team_index_drops_partial_scores(self):
        assert build_team_index._row('2026-12-07', 'basketball', 'Shinshu', 'Chiba', 22, 20, 0, '2026-01-01') is None
        assert build_team_index._row('2026-12-07', 'handball', 'Turcja K', 'Hiszpania K', 6, 14, 0, '2026-01-01') is None
        assert build_team_index._row('2026-12-07', 'basketball', 'Shinshu', 'Chiba', 84, 86, 0, '2026-01-01') is not None

    def test_totals_feed_sanitizes_bad_vault_scores_using_public_repair(self, tmp_path, monkeypatch):
        import totals_feed
        pub_path = tmp_path / 'totals_btts.json'
        pub_path.write_text(json.dumps({
            'days': [{
                'date': '2026-12-07',
                'picks': [
                    {'id': 'vb1', 'sport': 'volleyball', 'home': 'Union Napoli', 'away': 'Porto Viro',
                     'market': 'sets_ou', 'line': 4.0, 'odds': 1.85, 'grade': 'B',
                     'result': {'status': 'void', 'score': '3-1'}},
                    {'id': 'hb1', 'sport': 'handball', 'home': 'Turcja K', 'away': 'Hiszpania K',
                     'market': 'over_under', 'line': 53.5, 'odds': 1.90, 'grade': 'B',
                     'result': {'status': 'lost', 'score': '12-40'}},
                ],
            }],
        }), encoding='utf-8')
        stale_vault = {
            'days': [{
                'date': '2026-12-07',
                'picks': [
                    {'id': 'vb1', 'sport': 'volleyball', 'home': 'Union Napoli', 'away': 'Porto Viro',
                     'market': 'sets_ou', 'line': 4.0, 'odds': 1.85, 'grade': 'B',
                     'result': {'status': 'won', 'score': '1-0'}},
                    {'id': 'hb1', 'sport': 'handball', 'home': 'Turcja K', 'away': 'Hiszpania K',
                     'market': 'over_under', 'line': 53.5, 'odds': 1.90, 'grade': 'B',
                     'result': {'status': 'lost', 'score': '6-14'}},
                    {'id': 'bb1', 'sport': 'basketball', 'home': 'Shinshu', 'away': 'Chiba',
                     'market': 'over_under', 'line': 160.5, 'odds': 1.90, 'grade': 'B',
                     'result': {'status': 'lost', 'score': '22-20'}},
                ],
            }],
            'record': {'all': {'n': 3, 'won': 1, 'void': 0}},
        }
        monkeypatch.setattr(totals_feed, '_load_raw_store', lambda p: stale_vault)
        out = totals_feed.load_totals(is_subscriber=True, path=pub_path)
        by_id = {p['id']: p['result'] for p in out['days'][0]['picks']}
        assert by_id['vb1'] == {'status': 'void', 'score': '3-1'}
        assert by_id['hb1'] == {'status': 'lost', 'score': '12-40'}
        assert by_id['bb1'] is None
        assert out['record']['all']['n'] == 1
        assert out['record']['all']['won'] == 0
        assert out['record']['all']['void'] == 1
