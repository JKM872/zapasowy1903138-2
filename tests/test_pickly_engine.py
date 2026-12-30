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


