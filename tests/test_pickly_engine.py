"""Comprehensive unit & integration tests for PicklyPro Engine (Forebet-free)."""
from __future__ import annotations

import json
import os
import sys
import types
from datetime import date, datetime, timezone

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import competition_classifier as cc
import livesport_feed_client as lfc
import pickly_engine_pipeline as pep
import pickly_prediction_engine as ppe


# ---------------------------------------------------------------------------
# Competition classifier
# ---------------------------------------------------------------------------

@pytest.mark.parametrize('name,country,sport,expected', [
    ('Premier League', 'England', 'football', 'league'),
    ('Ekstraklasa', 'Poland', 'football', 'league'),
    ('Serie A', 'Italy', 'football', 'league'),
    ('Champions League', 'Europe', 'football', 'international_cup'),
    ('CAF Confederation Cup', 'Africa', 'football', 'international_cup'),
    ('Copa Libertadores', 'South America', 'football', 'international_cup'),
    ('EuroLeague', 'Europe', 'basketball', 'international_cup'),
    ('CEV Champions League', 'Europe', 'volleyball', 'international_cup'),
    ('EHF Champions League', 'Europe', 'handball', 'international_cup'),
    ('FA Cup', 'England', 'football', 'domestic_cup'),
    ('DFB Pokal', 'Germany', 'football', 'domestic_cup'),
    ('Copa del Rey', 'Spain', 'football', 'domestic_cup'),
    ('Coppa Italia', 'Italy', 'football', 'domestic_cup'),
    ('Puchar Polski', 'Poland', 'football', 'domestic_cup'),
    ('Superpuchar Polski', 'Poland', 'football', 'domestic_cup'),
    ('EFL Trophy', 'England', 'football', 'local_cup'),
    ('Landespokal Bayern', 'Germany', 'football', 'local_cup'),
    ('Puchar Regionalny', 'Poland', 'football', 'local_cup'),
    ('Campeonato Paulista', 'Brazil', 'football', 'local_cup'),
    ('Copa Verde', 'Brazil', 'football', 'local_cup'),
    ('County Senior Cup', 'England', 'football', 'local_cup'),
    ('Club Friendly', 'World', 'football', 'friendly'),
    ('Towarzyskie klubowe', 'Poland', 'football', 'friendly'),
    ('Sparing', 'Poland', 'football', 'friendly'),
    ('World Cup - Qualification', 'Europe', 'football', 'national_official'),
    ('UEFA Nations League', 'Europe', 'football', 'national_official'),
    ('Davis Cup', 'World', 'tennis', 'national_official'),
    ('ATP Miami', 'USA', 'tennis', 'league'),
])
def test_classify_competition(name, country, sport, expected):
    assert cc.classify_competition(name, country=country, sport=sport) == expected


def test_competition_weight_hierarchy_and_same_comp_bonus():
    assert cc.competition_weight('league', 'league') > cc.competition_weight('league', 'international_cup')
    assert cc.competition_weight('league', 'international_cup') > cc.competition_weight('league', 'domestic_cup')
    assert cc.competition_weight('league', 'domestic_cup') > cc.competition_weight('league', 'local_cup')
    assert cc.competition_weight('league', 'local_cup') > cc.competition_weight('league', 'friendly')
    assert cc.competition_weight('local_cup', 'local_cup') == 1.0
    assert cc.competition_weight('league', 'league', same_comp=True) == pytest.approx(1.15)
    assert cc.competition_weight('league', 'friendly', same_comp=True) == pytest.approx(0.10)


def test_cup_uncertainty_factor():
    assert cc.cup_uncertainty_factor('league') == 1.0
    assert cc.cup_uncertainty_factor('international_cup') == 1.0
    assert cc.cup_uncertainty_factor('domestic_cup') < 1.0
    assert cc.cup_uncertainty_factor('local_cup') < cc.cup_uncertainty_factor('domestic_cup')
    assert cc.cup_uncertainty_factor('friendly') < cc.cup_uncertainty_factor('local_cup')


def test_summarize_last_10_excludes_friendlies_and_computes_fatigue():
    now_ts = int(datetime(2026, 12, 22, 18, 0, tzinfo=timezone.utc).timestamp())
    matches = [
        {'result': 'W', 'gf': 3, 'ga': 0, 'comp_type': 'friendly', 'competition': 'Club Friendly', 'timestamp': now_ts - 86400},
        {'result': 'W', 'gf': 2, 'ga': 0, 'comp_type': 'league', 'competition': 'Premier League', 'timestamp': now_ts - 3 * 86400},
        {'result': 'D', 'gf': 1, 'ga': 1, 'comp_type': 'domestic_cup', 'competition': 'FA Cup', 'timestamp': now_ts - 6 * 86400},
        {'result': 'L', 'gf': 0, 'ga': 2, 'comp_type': 'local_cup', 'competition': 'EFL Trophy', 'timestamp': now_ts - 10 * 86400},
    ]
    s = cc.summarize_last_n(matches, n=10, target_type='league', target_comp='Premier League', sport='football', ref_ts=now_ts)
    assert s['count'] == 4
    assert s['comp_count'] == 3
    assert s['friendlies_excluded'] == 1
    assert s['wins'] == 1 and s['draws'] == 1 and s['losses'] == 1
    assert s['by_comp_type']['friendly']['n'] == 1
    assert s['by_comp_type']['local_cup']['n'] == 1
    assert s['days_since_last'] == pytest.approx(1.0, abs=0.1)
    assert s['matches_7d'] == 3
    assert s['fatigue_penalty'] > 0.05


# ---------------------------------------------------------------------------
# Livesport HTTP feed parsers
# ---------------------------------------------------------------------------

def test_parse_day_feed_and_bulk_odds():
    ts = int(datetime(2026, 12, 22, 19, 30, tzinfo=timezone.utc).timestamp())
    raw = (
        'SA÷1¬~'
        'ZA÷ENGLAND: FA Cup¬ZEE÷abc¬ZY÷England¬ZE÷stage99¬ZL÷/football/england/fa-cup/¬~'
        f'AA÷m123¬AD÷{ts}¬AB÷1¬AE÷Arsenal¬AF÷Chelsea¬PX÷h1¬PY÷a1¬WU÷arsenal¬WV÷chelsea¬~'
        f'AA÷m124¬AD÷{ts}¬AB÷2¬AE÷Started A¬AF÷Started B¬~'
    )
    rows = lfc.parse_day_feed(raw, 'football')
    assert len(rows) == 2
    assert rows[0]['event_id'] == 'm123'
    assert rows[0]['competition_type'] == 'domestic_cup'
    assert rows[0]['stage_id'] == 'stage99'
    assert rows[0]['started'] is False
    assert rows[1]['started'] is True

    odds_raw = 'AA÷m123¬ODA÷3¬XA÷1.85¬XB÷3.60¬XC÷4.20¬YA÷1.95¬YB÷3.50¬YC÷3.90¬~'
    parsed = lfc.parse_bulk_odds_feed(odds_raw)
    assert parsed['m123']['home_odds'] == 1.85
    assert parsed['m123']['opening_home'] == 1.95


def test_parse_h2h_feed_orientation_and_ot_and_tennis_surface():
    ts1 = int(datetime(2026, 12, 15, 18, 0, tzinfo=timezone.utc).timestamp())
    ts2 = int(datetime(2026, 12, 10, 18, 0, tzinfo=timezone.utc).timestamp())
    # Tracked team Graz99ers plays AWAY and WINS in OT (* on away team, KS=away, WIS=wo)
    hockey_feed = (
        'SA÷4¬~KA÷Overall¬~KB÷Last matches: Graz99ers¬~'
        f'KC÷{ts1}¬KF÷ICE Hockey League¬KH÷Austria¬KI÷IHL¬KJ÷Milano¬KK÷*Graz99ers¬KL÷1:2¬KU÷1¬KT÷2¬WIS÷wo¬KS÷away¬~'
        'KB÷Last matches: Val Pusteria¬~'
        f'KC÷{ts2}¬KF÷ICE Hockey League¬KH÷Austria¬KI÷IHL¬KJ÷*Val Pusteria¬KK÷Salzburg¬KL÷5:0¬KU÷5¬KT÷0¬WIS÷w¬KS÷home¬~'
        'KB÷Head-to-head matches¬~'
        f'KC÷{ts2}¬KF÷ICE Hockey League¬KH÷Austria¬KI÷IHL¬KJ÷Graz99ers¬KK÷*Val Pusteria¬KL÷1:4¬KU÷1¬KT÷4¬~'
        'KA÷Graz99ers - Home¬~KB÷Last matches: Graz99ers¬~'
        f'KC÷{ts2}¬KF÷ICE Hockey League¬KH÷Austria¬KI÷IHL¬KJ÷Graz99ers¬KK÷*Salzburg¬KL÷2:3¬KU÷2¬KT÷3¬WIS÷lo¬KS÷home¬~'
    )
    hb = lfc.parse_h2h_feed(hockey_feed, 'Graz99ers', 'Val Pusteria', 'hockey')
    h0 = hb['home_overall'][0]
    assert h0['at_home'] is False
    assert h0['gf'] == 2 and h0['ga'] == 1
    assert h0['result'] == 'W' and h0['ot'] is True
    assert hb['home_venue'][0]['result'] == 'L' and hb['home_venue'][0]['ot'] is True
    assert hb['h2h_overall'][0]['winner'] == 'away'

    # Tennis surface + retirement detection (0:0 with '*' winner)
    tennis_feed = (
        'SA÷2¬~KA÷All surfaces¬~KB÷Last matches: Alpha A.¬~'
        f'KC÷{ts1}¬KF÷M15 Antalya¬KH÷Turkey¬KJ÷*Alpha A.¬KK÷Beta B.¬KL÷2:0¬KU÷2¬KT÷0¬WIS÷w¬KS÷home¬~'
        'KB÷Last matches: Gamma G.¬~'
        f'KC÷{ts1}¬KF÷M15 Antalya¬KH÷Turkey¬KJ÷*Delta D.¬KK÷Gamma G.¬KL÷0:0¬KU÷0¬KT÷0¬WIS÷l¬KS÷away¬~'
        'KA÷Clay¬~KB÷Last matches: Alpha A.¬~'
        f'KC÷{ts2}¬KF÷M15 Antalya¬KH÷Turkey¬KJ÷*Alpha A.¬KK÷Zeta Z.¬KL÷2:1¬KU÷2¬KT÷1¬WIS÷w¬KS÷home¬~'
        'KB÷Last matches: Gamma G.¬~'
        f'KC÷{ts2}¬KF÷M15 Antalya¬KH÷Turkey¬KJ÷Gamma G.¬KK÷*Eta E.¬KL÷0:2¬KU÷0¬KT÷2¬WIS÷l¬KS÷home¬~'
    )
    tb = lfc.parse_h2h_feed(tennis_feed, 'Alpha A.', 'Gamma G.', 'tennis', current_surface='clay')
    assert tb['surface_found'] == 'Clay'
    assert tb['away_overall'][0]['retirement'] is True
    assert len(tb['home_surface']) == 1 and tb['home_surface'][0]['result'] == 'W'
    assert len(tb['away_surface']) == 1 and tb['away_surface'][0]['result'] == 'L'


def test_parse_standings_feed():
    raw = (
        'TR÷1¬TN÷Team Top¬TI÷t1¬TM÷10¬TW÷8¬TWR÷8¬TWO÷0¬TDR÷1¬TL÷1¬TLR÷1¬TLO÷0¬TG÷22:6¬TP÷25¬TPK÷2.50¬~'
        'TR÷2¬TN÷Team Mid¬TI÷t2¬TM÷10¬TW÷5¬TWR÷5¬TWO÷0¬TDR÷2¬TL÷3¬TLR÷3¬TLO÷0¬TG÷14:12¬TP÷17¬TPK÷1.70¬~'
        'TR÷3¬TN÷Team Low¬TI÷t3¬TM÷10¬TW÷1¬TWR÷1¬TWO÷0¬TDR÷2¬TL÷7¬TLR÷7¬TLO÷0¬TG÷6:24¬TP÷5¬TPK÷0.50¬~'
    )
    tbl = lfc.parse_standings_feed(raw)
    top = lfc.lookup_standing(tbl, 'Team Top', 't1')
    low = lfc.lookup_standing(tbl, 'Team Low', 't3')
    assert top['rank'] == 1 and top['rank_pct'] == 1.0 and top['gf_pg'] == 2.2
    assert low['rank'] == 3 and low['rank_pct'] == 0.0 and low['ga_pg'] == 2.4


# ---------------------------------------------------------------------------
# Prediction engine across all sport families
# ---------------------------------------------------------------------------

def _mk_rows(n, result, gf, ga, comp_type='league', comp='Premier League', ref_ts=1797950000):
    return [
        {
            'date': date.fromtimestamp(ref_ts - (i + 1) * 4 * 86400).strftime('%d.%m.%Y'),
            'timestamp': ref_ts - (i + 1) * 4 * 86400,
            'result': result,
            'ot': False,
            'retirement': False,
            'at_home': (i % 2 == 0),
            'opponent': f'Opp{i}',
            'score': f'{gf}-{ga}',
            'gf': gf,
            'ga': ga,
            'competition': comp,
            'event': comp,
            'comp_type': comp_type,
        }
        for i in range(n)
    ]


def test_engine_multisport_models_and_probability_sums():
    ref = date(2026, 12, 22)
    cases = [
        ('football', False, _mk_rows(10, 'W', 3, 0), _mk_rows(10, 'L', 0, 2), {'home_odds': 1.55, 'draw_odds': 4.10, 'away_odds': 5.80}),
        ('hockey', False, _mk_rows(10, 'W', 4, 2), _mk_rows(10, 'L', 1, 4), {'home_odds': 1.75, 'draw_odds': 4.30, 'away_odds': 3.60}),
        ('basketball', True, _mk_rows(10, 'W', 96, 78), _mk_rows(10, 'L', 74, 92), {'home_odds': 1.45, 'away_odds': 2.75}),
        ('handball', False, _mk_rows(10, 'W', 33, 25), _mk_rows(10, 'L', 23, 31), {'home_odds': 1.50, 'draw_odds': 8.50, 'away_odds': 3.20}),
        ('tennis', True, _mk_rows(10, 'W', 2, 0), _mk_rows(10, 'L', 0, 2), {'home_odds': 1.40, 'away_odds': 2.90}),
        ('volleyball', True, _mk_rows(10, 'W', 3, 0), _mk_rows(10, 'L', 0, 3), {'home_odds': 1.38, 'away_odds': 3.00}),
        ('baseball', True, _mk_rows(10, 'W', 7, 2), _mk_rows(10, 'L', 2, 6), {'home_odds': 1.62, 'away_odds': 2.35}),
    ]
    for sport, two_way, h_rows, a_rows, odds in cases:
        match = {'sport': sport, 'home_team': 'Alpha', 'away_team': 'Beta', 'league': 'Top League', 'competition_type': 'league', 'kickoff_ts': 1797950000}
        bundle = {'home_overall': h_rows, 'away_overall': a_rows, 'home_venue': h_rows[:5], 'away_venue': a_rows[:5], 'home_surface': h_rows[:5], 'away_surface': a_rows[:5], 'h2h_overall': []}
        res = ppe.predict_match(match, bundle, odds=odds, today_date=ref)
        assert res['home_prob'] > res['away_prob'], sport
        if two_way:
            assert res['draw_prob'] is None
            assert res['home_prob'] + res['away_prob'] == 100
        else:
            assert res['draw_prob'] is not None
            assert res['home_prob'] + res['draw_prob'] + res['away_prob'] == 100
        assert res['pickly_engine']['version'] == 'pickly_v1'
        assert res['exact_score'] is not None


def test_engine_local_cup_inflation_protection():
    ref = date(2026, 12, 22)
    match = {'sport': 'football', 'home_team': 'Alpha', 'away_team': 'Beta', 'league': 'Premier League', 'competition_type': 'league', 'kickoff_ts': 1797950000}
    local_wins = _mk_rows(10, 'W', 5, 0, comp_type='local_cup', comp='EFL Trophy')
    league_wins = _mk_rows(10, 'W', 5, 0, comp_type='league', comp='Premier League')
    avg_opp = _mk_rows(10, 'D', 1, 1, comp_type='league', comp='Premier League')

    r_local = ppe.predict_match(match, {'home_overall': local_wins, 'away_overall': avg_opp}, today_date=ref)
    r_league = ppe.predict_match(match, {'home_overall': league_wins, 'away_overall': avg_opp}, today_date=ref)
    assert r_local['pickly_engine']['home_10']['by_comp_type']['local_cup']['n'] == 10
    # Same raw 5-0 wins against local cup should be damped relative to league wins
    match_cup = dict(match, competition_type='local_cup', league='EFL Trophy')
    r_cup_target = ppe.predict_match(match_cup, {'home_overall': league_wins, 'away_overall': avg_opp}, today_date=ref)
    assert r_cup_target['pickly_engine']['uncertainty_factor'] < r_league['pickly_engine']['uncertainty_factor']
    assert r_cup_target['home_prob'] <= r_league['home_prob']


def test_engine_graceful_empty_data():
    res = ppe.predict_match(
        {'sport': 'football', 'home_team': 'Unknown A', 'away_team': 'Unknown B'},
        {},
        today_date=date(2026, 12, 22),
    )
    assert res['home_prob'] + res['draw_prob'] + res['away_prob'] == 100
    assert res['prediction'] in ('1', 'X', '2')


# ---------------------------------------------------------------------------
# End-to-end mocked pipeline -> api_server + top_picks compatibility
# ---------------------------------------------------------------------------

def test_pipeline_end_to_end_schema_compat(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(pep, '_pinnacle_index', lambda sport: [])
    monkeypatch.setattr(pep, 'superbet_odds', lambda *a, **k: None)
    monkeypatch.setattr(pep.ppe.EloLookup, 'for_sport', classmethod(lambda cls, s, root=None: ppe.EloLookup(s)))
    monkeypatch.setitem(
        sys.modules,
        'livesport_odds_api',
        types.SimpleNamespace(
            LivesportOddsAPI=lambda: types.SimpleNamespace(
                get_odds_from_multiple_bookmakers=lambda *a, **k: {'success': False}
            )
        ),
    )

    ts = int(datetime(2026, 12, 22, 19, 0, tzinfo=timezone.utc).timestamp())

    class _FakeClient:
        stats = {'requests': 3, 'errors': 0, 'retries': 0, 'standings_hits': 0}

        def fetch_day_matches(self, sport, date_str, include_started=False):
            return [{
                'event_id': 'ev1',
                'sport': sport,
                'home_team': 'Alpha FC',
                'away_team': 'Beta FC',
                'home_id': 'h1',
                'away_id': 'a1',
                'kickoff_ts': ts,
                'kickoff_utc': '2026-12-22T19:00:00Z',
                'match_date': date_str,
                'match_time': '19:00',
                'started': False,
                'league': 'Premier League',
                'raw_league': 'ENGLAND: Premier League',
                'country': 'England',
                'stage_id': 'st1',
                'match_url': 'https://www.livesport.com/pl/mecz/ev1/',
                'surface': None,
                'competition_type': 'league',
            }]

        def fetch_day_bulk_odds(self, sport, date_str):
            return {'ev1': {'home_odds': 2.05, 'draw_odds': 3.50, 'away_odds': 3.70, 'opening_home': 2.20, 'opening_draw': 3.40, 'opening_away': 3.40, 'bookmaker_id': '3'}}

        def fetch_h2h(self, event_id, home_team, away_team, sport, current_surface=None, limit=15):
            h = _mk_rows(10, 'W', 2, 0, ref_ts=ts)
            a = _mk_rows(10, 'L', 0, 2, ref_ts=ts)
            return {
                'home_overall': h, 'away_overall': a,
                'home_venue': h[:5], 'away_venue': a[:5],
                'h2h_overall': [
                    {'date': '15.09.2026', 'home': 'Alpha FC', 'away': 'Beta FC', 'score': '2-0', 'ku': 2, 'kt': 0, 'winner': 'home', 'competition': 'Premier League', 'country': 'England', 'comp_type': 'league'},
                    {'date': '12.02.2026', 'home': 'Beta FC', 'away': 'Alpha FC', 'score': '0-1', 'ku': 0, 'kt': 1, 'winner': 'away', 'competition': 'Premier League', 'country': 'England', 'comp_type': 'league'},
                ],
                'h2h_venue': [], 'home_surface': [], 'away_surface': [], 'h2h_surface': [], 'surface_found': None,
            }

        def fetch_standings(self, event_id, stage_id=None):
            return lfc.parse_standings_feed(
                'TR÷1¬TN÷Alpha FC¬TI÷h1¬TM÷15¬TW÷12¬TDR÷2¬TL÷1¬TG÷32:10¬TP÷38¬TPK÷2.53¬~'
                'TR÷18¬TN÷Beta FC¬TI÷a1¬TM÷15¬TW÷2¬TDR÷3¬TL÷10¬TG÷10:28¬TP÷9¬TPK÷0.60¬~'
            )

    summary = pep.run_sport(
        sport='football',
        date_str='2026-12-22',
        use_sofascore=False,
        use_ai=False,
        send_email=False,
        client=_FakeClient(),
    )
    assert summary['processed'] == 1
    assert summary['qualified'] == 1
    out_path = tmp_path / 'results' / 'matches_2026-12-22_football_forebet.json'
    assert out_path.exists()
    doc = json.loads(out_path.read_text(encoding='utf-8'))
    m = doc['matches'][0]
    assert m['source'] == 'pickly_engine'
    assert m['forebet']['engine'] == 'pickly_v1'
    assert m['picklyEngine']['steam_pct'] is not None
    assert m['form']['home'] == ['W'] * 10
    assert m['form']['homeClean'] == ['W'] * 10

    # Verify downstream compatibility with api_server & tools/top_picks
    import api_server
    import tools.top_picks as tp
    norm = api_server.normalize_match(m)
    assert norm['picklyEngine']['model'] == 'poisson_dixon_coles'
    assert norm['forebet']['overUnder'] is not None
    assert norm['forebet']['btts'] is not None
    # Verify top_picks can evaluate it cleanly (no crash)
    tp.evaluate(m, 'football', '2026-12-22')
