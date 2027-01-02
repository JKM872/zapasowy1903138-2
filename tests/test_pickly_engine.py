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
        assert res['pickly_engine']['version'] == 'pickly_v2'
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
    assert m['forebet']['engine'] == 'pickly_v2'
    assert m['picklyEngine']['steam_pct'] is not None
    assert m['picklyEngine']['home_season']['comp_count'] >= 1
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


# ---------------------------------------------------------------------------
# Phase 2 Tests: Full-Season, H2H-Full, SofaScore Deep, AI Multi-Key, v2
# ---------------------------------------------------------------------------

def test_summarize_season_and_h2h_full():
    from datetime import date as _d
    matches = []
    for i in range(18):
        day_str = f'2026-{12 - (i // 10):02d}-{25 - (i % 10) * 2:02d}'
        matches.append({
            'date': f'{day_str[8:]}.{day_str[5:7]}.{day_str[:4]}',
            'date_iso': day_str,
            'result': 'W' if i < 12 else ('D' if i < 15 else 'L'),
            'gf': 2 if i < 12 else 1,
            'ga': 0 if i < 10 else 1,
            'at_home': (i % 2 == 0),
            'competition': 'Premier League',
            'comp_type': 'league',
        })
    # Add a friendly that should be excluded
    matches.insert(0, {
        'date': '26.12.2026', 'date_iso': '2026-12-26',
        'result': 'L', 'gf': 0, 'ga': 5, 'at_home': True,
        'competition': 'Club Friendly', 'comp_type': 'friendly',
    })
    se = cc.summarize_season(matches, target_type='league', sport='football', today_date=_d(2026, 12, 27))
    assert se['friendlies_excluded'] == 1
    assert se['comp_count'] == 18
    assert se['wins'] == 12 and se['draws'] == 3 and se['losses'] == 3
    assert se['scoring_std'] is not None and se['scoring_std'] >= 0
    assert se['home_split']['n'] + se['away_split']['n'] == 18
    assert se['trend_5_vs_season'] > 0

    h2h_ov = [
        {'home': 'Alpha FC', 'away': 'Beta FC', 'winner': 'home', 'ku': 3, 'kt': 1, 'date': '01.11.2026', 'score': '3-1'},
        {'home': 'Beta FC', 'away': 'Alpha FC', 'winner': 'away', 'ku': 0, 'kt': 2, 'date': '01.08.2026', 'score': '0-2'},
        {'home': 'Alpha FC', 'away': 'Beta FC', 'winner': 'draw', 'ku': 1, 'kt': 1, 'date': '01.02.2026', 'score': '1-1'},
    ]
    full = cc.summarize_h2h_full(h2h_ov, [h2h_ov[0]], [], 'Alpha FC', 'Beta FC')
    assert full['total'] == 3 and full['home_wins'] == 2 and full['draws'] == 1
    assert full['home_streak'] == 2 and full['venue_home_wins'] == 1


def test_sofascore_deep_enrichment_and_reversed_orientation():
    import sofascore_enrichment as se_mod
    se_mod.clear_cache()

    class _FakeSS:
        @staticmethod
        def is_sofascore_unreachable():
            return False

        @staticmethod
        def _api_get_json(url, timeout=10):
            if url.endswith('/pregame-form'):
                return {
                    'homeTeam': {'position': 2, 'value': '40', 'avgRating': '7.12', 'form': ['W', 'W', 'D']},
                    'awayTeam': {'position': 15, 'value': '14', 'avgRating': '6.55', 'form': ['L', 'L', 'W']},
                }
            if url.endswith('/h2h'):
                return {'teamDuel': {'homeWins': 5, 'awayWins': 2, 'draws': 1}}
            return None

        @staticmethod
        def get_missing_players(eid):
            return {
                'available': True,
                'home': [{'name': 'Star A', 'key': True, 'type': 'missing'}],
                'away': [
                    {'name': 'Star B', 'key': True, 'type': 'missing'},
                    {'name': 'Star C', 'key': True, 'type': 'missing'},
                ],
            }

    ev_obj = {
        'homeTeam': {'id': 1, 'ranking': 8},
        'awayTeam': {'id': 2, 'ranking': 45},
        'groundType': 'Red clay',
        'tournament': {'name': 'Serie A'},
        'season': {'id': 99},
    }
    direct = se_mod.fetch_deep_enrichment(12345, 'direct', 'football', event_obj=ev_obj, need_h2h=True, ss_module=_FakeSS)
    assert direct['available'] is True
    assert direct['home_position'] == 2 and direct['away_position'] == 15
    assert direct['home_avg_rating'] == pytest.approx(7.12)
    assert direct['ground_type'] == 'clay'
    assert direct['injury_impact'] > 0
    assert direct['ss_h2h']['home_wins'] == 5

    rev = se_mod.fetch_deep_enrichment(12345, 'reversed', 'football', event_obj=ev_obj, need_h2h=True, ss_module=_FakeSS)
    assert rev['home_position'] == 15 and rev['away_position'] == 2
    assert rev['home_ranking'] == 45 and rev['away_ranking'] == 8
    assert rev['injury_impact'] == pytest.approx(-direct['injury_impact'])
    assert rev['ss_h2h']['home_wins'] == 2


def test_verify_sofascore_event_handles_polish_women_and_club_prefixes(monkeypatch):
    pep._SS_EVENT_CACHE[9991] = {
        'homeTeam': {'name': 'Chemik Police Women'},
        'awayTeam': {'name': 'Developres Rzeszow Women'},
        'startTimestamp': 1797930000,
    }
    orient = pep._verify_sofascore_event(9991, 'Chemik Police K', 'KS Developres Rzeszów K', date_str='2026-12-22')
    assert orient == 'direct'
    # Women vs Men must NEVER cross-match
    pep._SS_EVENT_CACHE[9992] = {
        'homeTeam': {'name': 'Chemik Police'},
        'awayTeam': {'name': 'Developres Rzeszow'},
        'startTimestamp': 1797930000,
    }
    assert pep._verify_sofascore_event(9992, 'Chemik Police K', 'Developres Rzeszow K', date_str='2026-12-22') is None


def test_predict_match_v2_uses_learned_params_and_injury_impact():
    match = {'sport': 'football', 'home_team': 'Alpha FC', 'away_team': 'Beta FC', 'league': 'Premier League', 'competition_type': 'league'}
    h2h = {'home_overall': [], 'away_overall': [], 'home_venue': [], 'away_venue': [], 'h2h_overall': []}
    ss = {'sofascore_found': True, 'sofascore_home_win_prob': 95, 'sofascore_draw_prob': 3, 'sofascore_away_win_prob': 2}
    lp = {'sports': {'football': {'temperature': 1.2, 'sofascore_temp': 3.0, 'weights': {'market': 0.5, 'sofascore': 0.5}, 'version': 'test-v2'}}}
    base = ppe.predict_match(match, h2h, odds={'home_odds': 2.0, 'draw_odds': 3.4, 'away_odds': 3.6}, sofascore=ss, learned_params=lp)
    assert base['pickly_engine']['version'] == 'pickly_v2'
    assert base['pickly_engine']['learned_version'] == 'test-v2'
    # Temperature-calibrated Fan Vote should be much softer than 95%
    assert base['pickly_engine']['sub_models']['sofascore']['home'] < 75.0
    inj = ppe.predict_match(
        match, h2h,
        odds={'home_odds': 2.0, 'draw_odds': 3.4, 'away_odds': 3.6},
        sofascore=ss,
        sofascore_deep={'available': True, 'injury_impact': -0.08},
        learned_params=lp,
    )
    assert inj['home_prob'] < base['home_prob']


def test_lookup_or_predict_pickly_reads_cache(tmp_path):
    res_dir = tmp_path / 'results'
    res_dir.mkdir()
    p = res_dir / 'matches_2026-12-22_football_forebet.json'
    p.write_text(json.dumps({
        'date': '2026-12-22', 'sport': 'football', 'source': 'pickly_engine',
        'matches': [{
            'homeTeam': 'Arsenal', 'awayTeam': 'Chelsea',
            'forebet': {'prediction': '1', 'probability': 62, 'homeProb': 62, 'drawProb': 21, 'awayProb': 17, 'exactScore': '2-1', 'avgGoals': 2.7, 'overUnder': 'Over 2.5', 'btts': 'Yes'},
        }],
    }), encoding='utf-8')
    ppe._PICKLY_FILE_CACHE.clear()
    hit = ppe.lookup_or_predict_pickly('Arsenal FC', 'Chelsea FC', 'football', '2026-12-22', results_dir=str(res_dir), use_live_feed=False)
    assert hit['success'] is True and hit['source'] == 'pickly_engine_cache'
    assert hit['prediction'] == '1' and hit['home_prob'] == 62
    rev = ppe.lookup_or_predict_pickly('Chelsea', 'Arsenal', 'football', '2026-12-22', results_dir=str(res_dir), use_live_feed=False)
    assert rev['prediction'] == '2' and rev['home_prob'] == 17 and rev['away_prob'] == 62


def test_gemini_analyzer_multi_key_rest_rotation(monkeypatch):
    from unittest.mock import MagicMock
    import gemini_analyzer as ga
    import groq_client as gc

    ga.reset_gemini_cooldowns()
    monkeypatch.setattr(ga, 'GEMINI_AVAILABLE', True)
    monkeypatch.setattr(ga, 'GEMINI_API_KEY', 'k1')
    monkeypatch.setattr(gc, 'gemini_keys', lambda: ['k1', 'k2'])
    monkeypatch.setattr(ga, 'GEMINI_MODEL_CHAIN', ['gemini-4-hydrogen', 'gemma-4-31b-it'])

    calls = []

    def fake_post(url, headers=None, json=None, timeout=None):
        calls.append((headers['x-goog-api-key'], url.split('/models/')[1].split(':')[0]))
        resp = MagicMock()
        if headers['x-goog-api-key'] == 'k1':
            resp.status_code = 429
            resp.text = 'quota'
            return resp
        resp.status_code = 200
        resp.json.return_value = {'candidates': [{'content': {'parts': [{'text': 'PICK: 1\nPREDICTION: OK\nCONFIDENCE: 74\nREASONING: Solid\nRECOMMENDATION: HIGH\n'}]}}]}
        return resp

    monkeypatch.setattr(ga._requests, 'post', fake_post)
    out = ga.analyze_match('Team A', 'Team B', sport='football')
    assert out['error'] is None
    assert out['pick'] == '1'
    assert out['ai_provider'] == 'gemini:gemini-4-hydrogen'
    assert out['ai_key_index'] == 2
    assert len(calls) >= 3


def test_odds_gate_enforces_sport_thresholds_and_135_floor():
    import api_server
    import pickly_engine_pipeline as pep
    import qualification_gate as qg

    expected = {
        'football': 1.50,
        'hockey': 1.50,
        'handball': 1.45,
        'baseball': 1.40,
        'basketball': 1.35,
        'volleyball': 1.35,
        'tennis': 1.35,
        'rugby': 1.35,
    }
    for sp, thr in expected.items():
        assert qg.min_odds_for_sport(sp) == thr
        assert pep.effective_min_odds(sp, 0.0) == thr
        assert pep.effective_min_odds(sp, 1.10) == thr
        assert pep._odds_gate(sp, thr, thr, min_odds=0.0) == (True, None)
        assert pep._odds_gate(sp, round(thr - 0.05, 2), thr, min_odds=0.0) == (False, 'kurs_ponizej_progu')
        assert api_server._passes_sport_odds_threshold(sp, thr, thr) is True
        assert api_server._passes_sport_odds_threshold(sp, round(thr - 0.05, 2), 3.0) is False

    # AND condition rejects mismatched sides
    assert pep._odds_gate('football', 1.20, 5.50) == (False, 'kurs_ponizej_progu')
    assert pep._odds_gate('football', 1.45, 3.00) == (False, 'kurs_ponizej_progu')
    assert pep._odds_gate('football', None, 3.00) == (False, 'brak_kursow')
    assert pep._odds_gate('football', float('nan'), 3.00) == (False, 'brak_kursow')
    assert pep._odds_gate('football', 2.80, 3.00, max_odds=2.50) == (False, 'kurs_powyzej_maksimum')
    assert pep._odds_gate('football', 2.10, 3.00, max_odds=2.50) == (True, None)
    assert api_server._passes_sport_odds_threshold('football', 1.20, 5.50) is False
    assert api_server._passes_sport_odds_threshold('basketball', 1.30, 1.30) is False
    assert api_server._passes_sport_odds_threshold('basketball', 1.35, 1.35) is True


def test_away_pick_resolves_side_and_grades_a_without_focus_team():
    import prediction_data_contract as pdc

    row = {
        'sport': 'basketball',
        'favorite': 'away',
        'scoring_pick': '2',
        'scoring_prob': 74.0,
        'scoring_edge': 9.5,
        'forebet_prediction': '2',
        'home_odds': 2.80,
        'away_odds': 1.62,
        'sofascore_home_win_prob': 18.0,
        'sofascore_away_win_prob': 82.0,
        'home_form': list('LLWLL'),
        'away_form': list('WWWWW'),
        'h2h_count': 6,
    }
    assert pdc._predicted_side(row) == 'away'
    pdc.enrich_match_with_contract(row)
    assert row['data_quality']['consensus_strength'] == 'moderate'
    assert row['data_quality']['market_model_gap'] == pytest.approx(74.0 - (100.0 / 1.62), abs=0.1)
    assert row['prediction_grade'] == 'A'


def test_score_row_sets_focus_team_for_home_and_away_favorites():
    base = {
        'sport': 'hockey',
        'forebet_fav_prob': 68.0,
        'home_odds': 2.40,
        'away_odds': 1.65,
        'home_form': list('LLWLL'),
        'away_form': list('WWWWL'),
    }
    away_row = pep.score_row({**base, 'favorite': 'away'})
    assert away_row['scoring_pick'] == '2'
    assert away_row['focus_team'] == 'away'

    home_row = pep.score_row({**base, 'favorite': 'home', 'home_odds': 1.65, 'away_odds': 2.40})
    assert home_row['scoring_pick'] == '1'
    assert home_row['focus_team'] == 'home'


def test_poisson_average_teams_no_triple_home_advantage():
    empty = {'weighted_scored': None, 'weighted_conceded': None, 'comp_count': 0}
    cfg = {'base_home': 1.729, 'base_away': 1.421, 'rho_dc': -0.04, 'm0': 7.0}
    res = ppe._poisson_dixon_coles_model(
        'football', empty, empty, empty, empty, None, None, [], 'Home', 'Away', core_cfg=cfg
    )
    assert res['lambda_home'] == pytest.approx(1.729, abs=0.02)
    assert res['lambda_away'] == pytest.approx(1.421, abs=0.02)


def test_three_way_sport_missing_draw_odds_projects_draw_prob():
    match = {
        'sport': 'handball',
        'home_team': 'Hamburg',
        'away_team': 'Hannover-Burgdorf',
        'league': 'Bundesliga',
        'competition_type': 'league',
    }
    res = ppe.predict_match(
        match,
        {},
        odds={'home_odds': 2.59, 'draw_odds': None, 'away_odds': 1.49},
        today_date=date(2026, 12, 29),
    )
    mkt = res['pickly_engine']['sub_models']['market']
    assert mkt['draw'] is not None and mkt['draw'] > 0.0
    assert mkt['home'] + mkt['draw'] + mkt['away'] == pytest.approx(100.0, abs=0.3)


def test_predict_match_guards_oversharpening_and_crowd_cap():
    match = {
        'sport': 'basketball',
        'home_team': 'Alpha',
        'away_team': 'Beta',
        'league': 'EuroLeague',
        'competition_type': 'league',
    }
    ss = {'sofascore_found': True, 'sofascore_home_win_prob': 95, 'sofascore_away_win_prob': 5}
    lp = {
        'sports': {
            'basketball': {
                'temperature': 0.75,
                'sofascore_temp': 3.0,
                'weights': {'market': 0.5, 'sofascore': 0.5},
                'version': 'test-guard',
            }
        }
    }
    res = ppe.predict_match(
        match,
        {},
        odds={'home_odds': 2.10, 'away_odds': 1.80},
        sofascore=ss,
        learned_params=lp,
        today_date=date(2026, 12, 29),
    )
    assert res['pickly_engine']['temperature'] >= ppe.MIN_FINAL_TEMP
    # Capped crowd vote (<=0.10) vs market (0.50) keeps home prob close to market (~45%), not crowd
    assert res['home_prob'] < 55


def test_score_row_no_three_way_inflation_and_friendly_rejected():
    row = {
        'sport': 'football',
        'competition_type': 'friendly',
        'favorite': 'home',
        'forebet_prediction': '1',
        'forebet_fav_prob': 41.0,
        'forebet_draw_prob': 27.0,
        'home_odds': 2.35,
        'draw_odds': 3.30,
        'away_odds': 3.00,
        'home_form': list('WWWWW'),
        'away_form': list('LLLLL'),
        'h2h_count': 2,
        'home_wins_in_h2h_last5': 2,
        'sofascore_home_win_prob': 90.0,
        'sofascore_away_win_prob': 5.0,
        'sofascore_draw_prob': 5.0,
    }
    pep.score_row(row)
    assert row['scoring_prob'] <= 52.0
    pep.apply_qualification(row, min_score=0.0, min_sources=2)
    assert row['qualifies'] is False
    assert 'towarzyski' in row['skip_reasons']


def test_tennis_goat_vs_weak_opponent_and_game_level_scores():
    # 1. Verify df_su_1_ period summary parsing (games + duration)
    su = lfc.parse_period_summary_feed('AC÷3¬BA÷6¬BB÷2¬RC÷0:28¬~BC÷7¬BD÷6¬RD÷0:40¬~RB÷1:08¬~PSPH÷6¬A1÷¬~')
    assert su['sets'] == [(6, 2), (7, 6)]
    assert su['duration_min'] == 68

    # 2. Fake Elo pool: WeakOpp = 1380, GOAT = 1900
    from collections import defaultdict
    import elo_ratings as er
    elo_model = er.EloModel(sport='tennis', k=24.0, home_advantage=0.0, draw_share=0.0)
    elo_model.ratings = {'weak opp': 1380.0, 'goat rival': 1900.0}
    elo_model.played = defaultdict(int, {'weak opp': 10, 'goat rival': 20})
    lookup = ppe.EloLookup('tennis', model=elo_model)

    ref_ts = int(datetime(2026, 12, 30, 12, 0, tzinfo=timezone.utc).timestamp())
    # Player A beats Weak Opp 6-0, 6-1 (looks flashy in raw W-L / sets!)
    a_rows = [
        {
            'date': '28.12.2026', 'timestamp': ref_ts - 2 * 86400,
            'result': 'W', 'ot': False, 'retirement': False, 'at_home': True,
            'opponent': 'Weak Opp', 'score': '2-0', 'gf': 2, 'ga': 0,
            'games_for': 12, 'games_against': 1, 'sets_detail': [(6, 0), (6, 1)],
            'tiebreaks_won': 0, 'tiebreaks_lost': 0, 'dominant_sets': 2, 'blown_sets': 0,
            'duration_min': 55, 'match_surface': 'hard',
            'competition': 'M15 Monastir', 'comp_type': 'league',
        }
        for _ in range(4)
    ]
    # Player B loses closely 6-7, 6-7 to GOAT Rival (0-4 raw W-L, yet ~46% games vs 1900 Elo!)
    b_rows = [
        {
            'date': '28.12.2026', 'timestamp': ref_ts - 2 * 86400,
            'result': 'L', 'ot': False, 'retirement': False, 'at_home': False,
            'opponent': 'GOAT Rival', 'score': '0-2', 'gf': 0, 'ga': 2,
            'games_for': 12, 'games_against': 14, 'sets_detail': [(6, 7), (6, 7)],
            'tiebreaks_won': 0, 'tiebreaks_lost': 2, 'dominant_sets': 0, 'blown_sets': 0,
            'duration_min': 95, 'match_surface': 'hard',
            'competition': 'Australian Open', 'comp_type': 'league',
        }
        for _ in range(4)
    ]

    match = {'sport': 'tennis', 'home_team': 'Player A', 'away_team': 'Player B',
             'league': 'ATP 250 Brisbane', 'surface': 'hard', 'kickoff_ts': ref_ts}
    res = ppe.predict_match(
        match,
        {'home_overall': a_rows, 'away_overall': b_rows},
        elo_lookup=lookup,
        today_date=date(2026, 12, 30),
    )
    pe = res['pickly_engine']
    assert pe['sos']['away']['perf_elo'] > pe['sos']['home']['perf_elo']
    assert pe['sport_factors']['tennis_deep']['home_games_pct'] == pytest.approx(12 / 13, abs=0.01)
    assert pe['sport_factors']['tennis_deep']['away_games_pct'] == pytest.approx(12 / 26, abs=0.01)
    assert pe['sport_factors']['tennis_deep']['expected_games'] > 0
    assert res['away_prob'] >= 40


def test_hockey_regulation_score_kx_ky_and_ot_luck():
    ts1 = int(datetime(2026, 12, 28, 18, 0, tzinfo=timezone.utc).timestamp())
    raw = (
        'SA÷4¬~KA÷Overall¬~KB÷Last matches: HomeHC¬~'
        f'KC÷{ts1}¬KF÷NHL¬KH÷USA¬KI÷NHL¬KJ÷HomeHC¬KK÷OppA¬KL÷4:3¬KU÷4¬KT÷3¬KX÷3¬KY÷3¬WIS÷wo¬KS÷home¬~'
        f'KC÷{ts1 - 2 * 86400}¬KF÷NHL¬KH÷USA¬KI÷NHL¬KJ÷*HomeHC¬KK÷OppB¬KL÷5:2¬KU÷5¬KT÷2¬WIS÷w¬KS÷home¬~'
        f'KC÷{ts1 - 4 * 86400}¬KF÷NHL¬KH÷USA¬KI÷NHL¬KJ÷HomeHC¬KK÷OppC¬KL÷2:1¬KU÷2¬KT÷1¬KX÷1¬KY÷1¬WIS÷wo¬KS÷home¬~'
        'KB÷Last matches: AwayHC¬~'
        f'KC÷{ts1}¬KF÷NHL¬KH÷USA¬KI÷NHL¬KJ÷AwayHC¬KK÷OppD¬KL÷1:4¬KU÷1¬KT÷4¬WIS÷l¬KS÷home¬~'
        f'KC÷{ts1 - 2 * 86400}¬KF÷NHL¬KH÷USA¬KI÷NHL¬KJ÷AwayHC¬KK÷OppE¬KL÷2:3¬KU÷2¬KT÷3¬KX÷2¬KY÷2¬WIS÷lo¬KS÷home¬~'
        f'KC÷{ts1 - 4 * 86400}¬KF÷NHL¬KH÷USA¬KI÷NHL¬KJ÷AwayHC¬KK÷OppF¬KL÷1:3¬KU÷1¬KT÷3¬WIS÷l¬KS÷home¬~'
    )
    hb = lfc.parse_h2h_feed(raw, 'HomeHC', 'AwayHC', 'hockey')
    assert hb['home_overall'][0]['reg_gf'] == 3 and hb['home_overall'][0]['reg_ga'] == 3
    assert hb['home_overall'][1]['reg_gf'] == 5 and hb['home_overall'][1]['reg_ga'] == 2
    assert hb['away_overall'][1]['reg_gf'] == 2 and hb['away_overall'][1]['reg_ga'] == 2

    res = ppe.predict_match(
        {'sport': 'hockey', 'home_team': 'HomeHC', 'away_team': 'AwayHC', 'league': 'NHL', 'kickoff_ts': ts1 + 86400},
        hb,
        today_date=date(2026, 12, 29),
    )
    hd = res['pickly_engine']['sport_factors']['hockey_deep']
    assert hd['reg_scores_used'] is True
    assert hd['b2b_home'] is True
    assert hd['ot_luck_diff'] > 0


def test_basketball_b2b_fatigue_and_volleyball_rally_points():
    ref_ts = int(datetime(2026, 12, 30, 19, 0, tzinfo=timezone.utc).timestamp())
    # Basketball: identical teams, except Home is on Back-to-Back (1.0d rest) vs Away (4.0d rest)
    h_b = _mk_rows(6, 'W', 90, 82, ref_ts=ref_ts)
    h_b[0]['timestamp'] = ref_ts - int(1.0 * 86400)
    a_b = _mk_rows(6, 'W', 90, 82, ref_ts=ref_ts)
    a_b[0]['timestamp'] = ref_ts - int(4.0 * 86400)
    res_bb = ppe.predict_match(
        {'sport': 'basketball', 'home_team': 'H', 'away_team': 'A', 'league': 'NBA', 'kickoff_ts': ref_ts},
        {'home_overall': h_b, 'away_overall': a_b},
        today_date=date(2026, 12, 30),
    )
    bd = res_bb['pickly_engine']['sport_factors']['basketball_deep']
    assert bd['b2b_home'] is True and bd['b2b_away'] is False
    assert bd['rest_margin_shift'] < 0

    # Volleyball: rally-point dominance (25-14 vs 25-23) + 5-set fatigue
    h_v = _mk_rows(5, 'W', 3, 0, ref_ts=ref_ts)
    for r in h_v:
        r.update({'games_for': 75, 'games_against': 42, 'sets_detail': [(25, 14), (25, 14), (25, 14)], 'dominant_sets': 3, 'five_setter': False})
    a_v = _mk_rows(5, 'W', 3, 2, ref_ts=ref_ts)
    for r in a_v:
        r.update({'games_for': 108, 'games_against': 106, 'sets_detail': [(25, 23), (22, 25), (25, 23), (21, 25), (15, 10)], 'dominant_sets': 0, 'five_setter': True})
    a_v[0]['timestamp'] = ref_ts - int(1.5 * 86400)
    res_vb = ppe.predict_match(
        {'sport': 'volleyball', 'home_team': 'VH', 'away_team': 'VA', 'league': 'PlusLiga', 'kickoff_ts': ref_ts},
        {'home_overall': h_v, 'away_overall': a_v},
        today_date=date(2026, 12, 30),
    )
    vd = res_vb['pickly_engine']['sport_factors']['volleyball_deep']
    assert vd['away_five_set_recent'] is True
    assert vd['home_rally_pts_pct'] > vd['away_rally_pts_pct']
    assert res_vb['home_prob'] > 60


def test_combat_mma_boxing_empty_ka_finish_method_and_model():
    ts1 = int(datetime(2026, 11, 20, 21, 0, tzinfo=timezone.utc).timestamp())
    ts_old = int(datetime(2024, 10, 1, 21, 0, tzinfo=timezone.utc).timestamp())
    raw_mma = (
        'SA÷28¬~KA÷¬IS÷¬~KB÷Last matches: Finisher A.¬~'
        f'KC÷{ts1}¬KF÷UFC¬KH÷World¬KI÷UFC¬KJ÷*Finisher A.¬KK÷Opp1¬KL÷Technical KO - Round 2¬KU÷Technical KO - Round 2¬KT÷Technical KO - Round 2¬WIS÷w¬KS÷home¬~'
        f'KC÷{ts1 - 90 * 86400}¬KF÷UFC¬KH÷World¬KI÷UFC¬KJ÷*Finisher A.¬KK÷Opp2¬KL÷Submission - Round 1¬WIS÷w¬KS÷home¬~'
        f'KC÷{ts1 - 180 * 86400}¬KF÷Oktagon¬KH÷Europe¬KI÷OKT¬KJ÷*Finisher A.¬KK÷Opp3¬KL÷KO - Round 1¬WIS÷w¬KS÷home¬~'
        'KB÷Last matches: Rusty B.¬~'
        f'KC÷{ts_old}¬KF÷Regional MMA¬KH÷Europe¬KI÷REG¬KJ÷*Opp4¬KK÷Rusty B.¬KL÷Technical KO - Round 1¬WIS÷l¬KS÷away¬~'
        f'KC÷{ts_old - 150 * 86400}¬KF÷Regional MMA¬KH÷Europe¬KI÷REG¬KJ÷*Rusty B.¬KK÷Opp5¬KL÷Points - Round 3¬WIS÷w¬KS÷home¬~'
        'KB÷Head-to-head matches¬~'
    )
    hb = lfc.parse_h2h_feed(raw_mma, 'Finisher A.', 'Rusty B.', 'mma')
    assert len(hb['home_overall']) == 3
    assert len(hb['away_overall']) == 2
    assert hb['home_overall'][0]['finish_method'] == 'ko_tko'
    assert hb['home_overall'][0]['finish_round'] == 2
    assert hb['home_overall'][1]['finish_method'] == 'submission'
    assert hb['away_overall'][0]['finish_method'] == 'ko_tko' and hb['away_overall'][0]['result'] == 'L'

    res_mma = ppe.predict_match(
        {'sport': 'mma', 'home_team': 'Finisher A.', 'away_team': 'Rusty B.', 'league': 'UFC', 'kickoff_ts': ts1 + 40 * 86400},
        hb,
        today_date=date(2026, 12, 30),
    )
    assert res_mma['pickly_engine']['model'] == 'combat_mma_boxing'
    assert res_mma['home_prob'] > res_mma['away_prob']
    assert res_mma['exact_score'] in ('KO/TKO', 'Submission', 'Decision')
    assert '2.5 Rds' in (res_mma['over_under'] or '')
    cd = res_mma['pickly_engine']['sport_factors']['combat_deep']
    assert cd['away']['chin_pen'] > 0 and cd['away']['layoff_pen'] > 0

    # Boxing check: 8.5 Rds line + LivesportOddsAPI HOME_AWAY mapping
    res_box = ppe.predict_match(
        {'sport': 'boxing', 'home_team': 'Finisher A.', 'away_team': 'Rusty B.', 'league': 'WBC Title', 'kickoff_ts': ts1 + 40 * 86400},
        hb,
        today_date=date(2026, 12, 30),
    )
    assert '8.5 Rds' in (res_box['over_under'] or '')

    from livesport_odds_api import SPORT_BET_TYPES
    assert SPORT_BET_TYPES['mma']['betType'] == 'HOME_AWAY'
    assert SPORT_BET_TYPES['boxing']['betType'] == 'HOME_AWAY'
    assert SPORT_BET_TYPES['baseball']['betType'] == 'HOME_AWAY'
    assert SPORT_BET_TYPES['darts']['betType'] == 'HOME_AWAY'


def test_cricket_format_model_t20_vs_first_class_and_wickets_dominance():
    ts1 = int(datetime(2026, 12, 27, 6, 0, tzinfo=timezone.utc).timestamp())
    raw_cricket = (
        'SA÷13¬~KA÷Overall¬~KB÷Last matches: Canterbury Kings¬~'
        f'KC÷{ts1}¬KP÷c1¬KF÷Super Smash¬KH÷New Zealand¬KI÷SS¬KJ÷Otago Volts¬KK÷*Canterbury Kings¬KL÷176:177¬KU÷176¬KT÷177¬AQ÷Canterbury Kings won by 7 wickets.¬WIS÷w¬KS÷away¬~'
        f'KC÷{ts1 - 12 * 86400}¬KP÷c2¬KF÷Plunket Shield¬KH÷New Zealand¬KI÷PLS¬KJ÷*Canterbury Kings¬KK÷Wellington Firebirds¬KL÷375:374¬KU÷375¬KT÷374¬AQ÷Canterbury Kings won by 9 wickets.¬WIS÷w¬KS÷home¬~'
        f'KC÷{ts1 - 20 * 86400}¬KP÷c3¬KF÷Super Smash¬KH÷New Zealand¬KI÷SS¬KJ÷*Canterbury Kings¬KK÷Central Stags¬KL÷188:146¬KU÷188¬KT÷146¬AQ÷Canterbury Kings won by 42 runs.¬WIS÷w¬KS÷home¬~'
        'KB÷Last matches: Auckland Aces¬~'
        f'KC÷{ts1 - 2 * 86400}¬KP÷c4¬KF÷Super Smash¬KH÷New Zealand¬KI÷SS¬KJ÷*Northern Brave¬KK÷Auckland Aces¬KL÷180:140¬KU÷180¬KT÷140¬AQ÷Northern Brave won by 40 runs.¬WIS÷l¬KS÷away¬~'
        f'KC÷{ts1 - 6 * 86400}¬KP÷c5¬KF÷Super Smash¬KH÷New Zealand¬KI÷SS¬KJ÷Auckland Aces¬KK÷*Otago Volts¬KL÷155:156¬KU÷155¬KT÷156¬AQ÷Otago Volts won by 6 wickets.¬WIS÷l¬KS÷home¬~'
        'KB÷Head-to-head matches¬~'
    )
    hb = lfc.parse_h2h_feed(raw_cricket, 'Canterbury Kings', 'Auckland Aces', 'cricket')
    assert hb['home_overall'][0]['margin_type'] == 'wickets'
    assert hb['home_overall'][0]['margin_val'] == 7
    assert hb['home_overall'][2]['margin_type'] == 'runs'
    assert hb['home_overall'][2]['margin_val'] == 42

    res = ppe.predict_match(
        {'sport': 'cricket', 'home_team': 'Canterbury Kings', 'away_team': 'Auckland Aces', 'league': 'Super Smash', 'kickoff_ts': ts1 + 3 * 86400},
        hb,
        today_date=date(2026, 12, 30),
    )
    assert res['pickly_engine']['model'] == 'cricket_format'
    cd = res['pickly_engine']['sport_factors']['cricket_deep']
    assert cd['format'] == 'T20'
    # First-class 375-run match must NOT inflate T20 average runs
    assert 140.0 <= cd['home_avg_runs'] <= 210.0
    assert cd['home_dominance'] > cd['away_dominance']
    assert res['home_prob'] > res['away_prob']
    assert '325.5' in (res['over_under'] or '')


def test_2way_exact_score_never_ties_basketball_and_baseball():
    ref_ts = int(datetime(2026, 12, 30, 18, 0, tzinfo=timezone.utc).timestamp())
    bb_rows = [{'result': 'W' if i % 2 == 0 else 'L', 'gf': 72, 'ga': 72, 'comp_type': 'league', 'timestamp': ref_ts - (i + 2) * 86400} for i in range(6)]
    res_bb = ppe.predict_match(
        {'sport': 'basketball', 'home_team': 'Even Home', 'away_team': 'Even Away', 'league': 'NCAA', 'kickoff_ts': ref_ts},
        {'home_overall': bb_rows, 'away_overall': bb_rows},
        today_date=date(2026, 12, 30),
    )
    hs, as_ = [int(x) for x in res_bb['exact_score'].split('-')]
    assert hs != as_

    bs_rows = [{'result': 'W' if i % 2 == 0 else 'L', 'gf': 4, 'ga': 4, 'comp_type': 'league', 'timestamp': ref_ts - (i + 2) * 86400} for i in range(6)]
    res_bs = ppe.predict_match(
        {'sport': 'baseball', 'home_team': 'Even Bat H', 'away_team': 'Even Bat A', 'league': 'MLB', 'kickoff_ts': ref_ts},
        {'home_overall': bs_rows, 'away_overall': bs_rows},
        today_date=date(2026, 12, 30),
    )
    bh, ba = [int(x) for x in res_bs['exact_score'].split('-')]
    assert bh != ba


def test_all_24_sports_use_dedicated_models_no_winrate_fallback():
    ref_ts = int(datetime(2026, 12, 30, 18, 0, tzinfo=timezone.utc).timestamp())
    assert len(lfc.LIVESPORT_SPORTS) == 24
    sample = [{'result': 'W', 'gf': 2, 'ga': 1, 'comp_type': 'league', 'timestamp': ref_ts - 3 * 86400}]
    for sp in lfc.LIVESPORT_SPORTS:
        res = ppe.predict_match(
            {'sport': sp, 'home_team': 'Team A', 'away_team': 'Team B', 'league': 'Top League', 'kickoff_ts': ref_ts},
            {'home_overall': sample, 'away_overall': sample},
            today_date=date(2026, 12, 30),
        )
        assert res['pickly_engine']['model'] != 'winrate_form', f'{sp} still uses generic winrate_form'


def test_paywall_strips_pickly_engine_on_locked_grade_a():
    import api_server
    base = {
        'id': 'm1', 'date': '2026-12-30', 'sport': 'football', 'league': 'PL', 'time': '18:00',
        'homeTeam': 'Arsenal', 'awayTeam': 'Chelsea', 'predictionGrade': 'A',
        'picklyEngine': {'model': 'poisson_dixon_coles', 'sos': {'home': {'perf_elo': 1600}}},
        'squadAnalysis': {'hasData': True, 'summaryPl': 'Secret info'},
    }
    locked = api_server.apply_paywall(dict(base), is_subscriber=False)
    assert locked['locked'] is True
    assert locked['picklyEngine'] is None
    assert locked['squadAnalysis'] is None

    sub = api_server.apply_paywall(dict(base), is_subscriber=True)
    assert sub['picklyEngine'] is not None
    assert sub['squadAnalysis'] is not None

    grade_b = dict(base, predictionGrade='B')
    free_b = api_server.apply_paywall(grade_b, is_subscriber=False)
    assert free_b['picklyEngine'] is not None
    assert free_b['squadAnalysis'] is not None


def test_local_lineup_injury_signal_shifts_prediction_probability(tmp_path):
    out_dir = tmp_path / 'outputs'
    out_dir.mkdir()
    res_dir = tmp_path / 'results'
    res_dir.mkdir()
    # Real production schema: bySport[sport][team] is a list of player dicts
    (out_dir / 'lineups_latest.json').write_text(json.dumps({
        'bySport': {
            'basketball': {
                'boston celtics': [],
                'miami heat': [
                    {'name': 'Jimmy Butler', 'status': 'out', 'reason': 'knee', 'position': 'SF', 'leagueScope': 'nba'},
                    {'name': 'Bam Adebayo', 'status': 'out', 'reason': 'ankle', 'position': 'C', 'leagueScope': 'nba'},
                ],
            }
        }
    }), encoding='utf-8')
    # Plus star-level absence in availability_{day}.json
    (res_dir / 'availability_2027-01-02.json').write_text(json.dumps({
        'basketball|Boston Celtics|Miami Heat': {
            'home': [],
            'away': [{'name': 'Tyler Herro', 'status': 'out', 'importance': 'star', 'reason': 'hamstring'}],
        }
    }), encoding='utf-8')

    merged = pep._merge_local_lineup_injury_signal(
        'basketball', 'Boston Celtics', 'Miami Heat', '2027-01-02', {}, root=str(tmp_path), league='NBA',
    )
    assert merged['available'] is True
    assert merged['injury_impact'] >= 0.06  # 1 star (0.035) + 2 key (0.030) = 0.065
    assert merged['key_missing_away'] >= 3
    assert len(merged['injuries']['away']) == 3

    # League scope isolation: WNBA/Euroleague match must NOT pull NBA rows
    wrong_league = pep._merge_local_lineup_injury_signal(
        'basketball', 'Boston Celtics', 'Miami Heat', '2027-01-02', {}, root=str(tmp_path), league='Euroleague',
    )
    assert len(wrong_league.get('injuries', {}).get('away', [])) == 1  # only availability_{day}, not NBA lineups

    ref_ts = int(datetime(2027, 1, 2, 20, 0, tzinfo=timezone.utc).timestamp())
    even = [{'result': 'W' if i % 2 == 0 else 'L', 'gf': 108, 'ga': 108, 'comp_type': 'league', 'timestamp': ref_ts - (i + 2) * 86400} for i in range(6)]
    base = ppe.predict_match(
        {'sport': 'basketball', 'home_team': 'Boston Celtics', 'away_team': 'Miami Heat', 'league': 'NBA', 'kickoff_ts': ref_ts},
        {'home_overall': even, 'away_overall': even},
        today_date=date(2027, 1, 2),
        sofascore_deep={},
    )
    with_inj = ppe.predict_match(
        {'sport': 'basketball', 'home_team': 'Boston Celtics', 'away_team': 'Miami Heat', 'league': 'NBA', 'kickoff_ts': ref_ts},
        {'home_overall': even, 'away_overall': even},
        today_date=date(2027, 1, 2),
        sofascore_deep=merged,
    )
    assert with_inj['home_prob'] > base['home_prob']
    assert with_inj['pickly_engine']['injury_impact'] > 0


def test_two_pass_ai_prioritizes_top_ev_over_early_kickoff(monkeypatch, tmp_path):
    day = '2027-01-02'
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(pep, 'AI_ANALYSIS_MAX_PER_SPORT', 1)
    monkeypatch.setattr(pep, 'DECISION_MAX_PER_SPORT', 0)
    monkeypatch.setattr(pep, '_pinnacle_index', lambda sp: None)
    monkeypatch.setattr(pep, 'pinnacle_odds', lambda *a, **k: None)
    monkeypatch.setattr(pep, 'superbet_odds', lambda *a, **k: None)

    ref_ts = int(datetime(2027, 1, 2, 12, 0, tzinfo=timezone.utc).timestamp())

    class FakeClient:
        stats = {'requests': 0, 'standings_hits': 0, 'errors': 0}

        def fetch_day_matches(self, sport, date_str, include_started=False):
            return [
                {'event_id': 'e_early', 'sport': 'basketball', 'home_team': 'Early Low', 'away_team': 'Opp A',
                 'league': 'NBA', 'country': 'USA', 'match_date': day, 'match_time': '12:00', 'kickoff_ts': ref_ts, 'competition_type': 'league'},
                {'event_id': 'e_late', 'sport': 'basketball', 'home_team': 'Late Top', 'away_team': 'Opp B',
                 'league': 'NBA', 'country': 'USA', 'match_date': day, 'match_time': '22:00', 'kickoff_ts': ref_ts + 36000, 'competition_type': 'league'},
            ]

        def fetch_day_bulk_odds(self, sport, date_str):
            return {
                'e_early': {'home_odds': 1.85, 'away_odds': 1.95, 'odds_source': 'livesport_bulk', 'bookmaker': 'Livesport'},
                'e_late': {'home_odds': 1.85, 'away_odds': 1.95, 'odds_source': 'livesport_bulk', 'bookmaker': 'Livesport'},
            }

        def fetch_h2h(self, eid, h, a, sp, current_surface=None, limit=50):
            if eid == 'e_late':
                w = [{'result': 'W', 'gf': 125, 'ga': 92, 'comp_type': 'league', 'timestamp': ref_ts - (i + 2) * 86400} for i in range(8)]
                l = [{'result': 'L', 'gf': 90, 'ga': 122, 'comp_type': 'league', 'timestamp': ref_ts - (i + 2) * 86400} for i in range(8)]
                return {'home_overall': w, 'away_overall': l, 'h2h_overall': []}
            even = [{'result': 'W' if i % 2 == 0 else 'L', 'gf': 105, 'ga': 104, 'comp_type': 'league', 'timestamp': ref_ts - (i + 2) * 86400} for i in range(8)]
            return {'home_overall': even, 'away_overall': even, 'h2h_overall': []}

        def fetch_standings(self, *a, **k):
            return []

    called_for = []

    def fake_ai(row):
        called_for.append(row['home_team'])
        return {'gemini_prediction': 'Late Top', 'gemini_confidence': 80, 'gemini_recommendation': 'HIGH', 'gemini_reasoning': 'ok', 'ai_provider': 'mock'}

    monkeypatch.setattr(pep, 'run_ai_analysis', fake_ai)
    pep.run_sport(
        'basketball', day, use_sofascore=False, use_ai=True, send_email=False,
        min_odds=1.35, min_score=0, min_sources=1, workers=1, client=FakeClient(),
    )
    assert called_for == ['Late Top']




