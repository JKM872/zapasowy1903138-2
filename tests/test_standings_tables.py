"""Tests for separate League vs Cup standings snapshots, API routes, and comparison deltas."""
from __future__ import annotations

import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import api_server
import livesport_feed_client as lfc
import pickly_engine_pipeline as pep


SAMPLE_LEAGUE_FEED = (
    '~TR÷1¬TI÷t1¬TN÷Arsenal¬TM÷10¬TW÷8¬TDR÷1¬TL÷1¬TG÷22:7¬TP÷25¬TPK÷2.50'
    '~TR÷2¬TI÷t2¬TN÷Chelsea¬TM÷10¬TW÷6¬TDR÷2¬TL÷2¬TG÷18:10¬TP÷20¬TPK÷2.00'
)

SAMPLE_CUP_FEED = (
    '~TR÷1¬TI÷t2¬TN÷Chelsea¬TM÷4¬TW÷3¬TDR÷1¬TL÷0¬TG÷9:3¬TP÷10¬TPK÷2.50'
    '~TR÷2¬TI÷t1¬TN÷Arsenal¬TM÷4¬TW÷2¬TDR÷1¬TL÷1¬TG÷6:4¬TP÷7¬TPK÷1.75'
)


def test_standings_rows_sorted_deduplicates_and_computes_gd():
    parsed = lfc.parse_standings_feed(SAMPLE_LEAGUE_FEED)
    assert 'id:t1' in parsed and 'name:arsenal' in parsed
    rows = lfc.standings_rows_sorted(parsed)
    assert len(rows) == 2
    assert [r['team'] for r in rows] == ['Arsenal', 'Chelsea']
    assert rows[0]['position'] == 1
    assert rows[0]['goalDifference'] == 15
    assert rows[0]['points'] == 25
    assert rows[0]['ppg'] == 2.5
    assert rows[1]['goalDifference'] == 8


def test_fetch_match_bundle_separates_league_cup_and_skips_friendly_and_individual():
    class FakeClient:
        def __init__(self):
            self.standings_calls = 0

        def fetch_h2h(self, eid, home, away, sport, current_surface=None, limit=50):
            return {'h2h_overall': [], 'home_overall': [], 'away_overall': []}

        def fetch_standings(self, eid, stage_id=None):
            self.standings_calls += 1
            if eid == 'e_league':
                return lfc.parse_standings_feed(SAMPLE_LEAGUE_FEED)
            if eid == 'e_cup':
                return lfc.parse_standings_feed(SAMPLE_CUP_FEED)
            return lfc.parse_standings_feed(SAMPLE_LEAGUE_FEED)

    client = FakeClient()
    tables = {}

    m_league = {
        'event_id': 'e_league', 'home_team': 'Arsenal', 'away_team': 'Chelsea',
        'league': 'Premier League', 'country': 'England', 'stage_id': 'pl1',
        'competition_type': 'league',
    }
    res = pep._fetch_match_bundle(client, m_league, 'football', tables_out=tables)
    assert isinstance(res, tuple) and len(res) == 4
    assert res[2]['rank'] == 1 and res[3]['rank'] == 2

    m_cup = {
        'event_id': 'e_cup', 'home_team': 'Arsenal', 'away_team': 'Chelsea',
        'league': 'Champions League', 'country': 'Europe', 'stage_id': 'cl1',
        'competition_type': 'international_cup',
    }
    pep._fetch_match_bundle(client, m_cup, 'football', tables_out=tables)

    m_friendly = {
        'event_id': 'e_fr', 'home_team': 'Arsenal', 'away_team': 'Chelsea',
        'league': 'Club Friendly', 'country': 'World', 'stage_id': 'fr1',
        'competition_type': 'friendly',
    }
    pep._fetch_match_bundle(client, m_friendly, 'football', tables_out=tables)

    assert len(tables) == 2
    assert tables['football:pl1']['category'] == 'league'
    assert tables['football:cl1']['category'] == 'cup'
    assert 'football:fr1' not in tables

    calls_before = client.standings_calls
    m_tennis = {
        'event_id': 'e_ten', 'home_team': 'Player A', 'away_team': 'Player B',
        'league': 'ATP Finals', 'country': 'World', 'stage_id': 'atp1',
        'competition_type': 'international_cup',
    }
    res_t = pep._fetch_match_bundle(client, m_tennis, 'tennis', tables_out=tables)
    assert res_t[2] is None and res_t[3] is None
    assert client.standings_calls == calls_before


def test_merge_standings_files_keeps_richest_table(tmp_path):
    dst = tmp_path / 'standings_2026-12-25_football.json'
    src = tmp_path / 'src.json'
    dst.write_text(json.dumps({
        'date': '2026-12-25', 'sport': 'football',
        'tables': {
            'football:pl1': {'tableId': 'football:pl1', 'category': 'league', 'rowCount': 1, 'rows': [{'team': 'Arsenal', 'position': 1}], 'updatedAt': '2026-12-25T08:00:00+00:00'},
        },
    }), encoding='utf-8')
    src.write_text(json.dumps({
        'date': '2026-12-25', 'sport': 'football',
        'tables': {
            'football:pl1': {'tableId': 'football:pl1', 'category': 'league', 'rowCount': 2, 'rows': [{'team': 'Arsenal', 'position': 1}, {'team': 'Chelsea', 'position': 2}], 'updatedAt': '2026-12-25T09:00:00+00:00'},
            'football:cl1': {'tableId': 'football:cl1', 'category': 'cup', 'rowCount': 2, 'rows': [{'team': 'Chelsea', 'position': 1}, {'team': 'Arsenal', 'position': 2}], 'updatedAt': '2026-12-25T09:00:00+00:00'},
        },
    }), encoding='utf-8')
    pep.merge_standings_files(str(dst), str(src))
    merged = json.loads(dst.read_text(encoding='utf-8'))
    assert merged['tables']['football:pl1']['rowCount'] == 2
    assert merged['tables']['football:cl1']['category'] == 'cup'


@pytest.fixture()
def standings_client(tmp_path, monkeypatch):
    monkeypatch.setattr(api_server, 'RESULTS_DIR', str(tmp_path))
    api_server._standings_snapshot_cache.clear()
    api_server._live_standings_cache.clear()

    snap = {
        'date': '2026-12-25',
        'sport': 'football',
        'generatedAt': '2026-12-25T10:00:00+00:00',
        'tables': {
            'football:pl1': {
                'tableId': 'football:pl1',
                'sport': 'football',
                'category': 'league',
                'competitionType': 'league',
                'league': 'Premier League',
                'country': 'England',
                'stageId': 'pl1',
                'sampleEventId': 'e_league',
                'rowCount': 2,
                'rows': lfc.standings_rows_sorted(lfc.parse_standings_feed(SAMPLE_LEAGUE_FEED)),
            },
            'football:cl1': {
                'tableId': 'football:cl1',
                'sport': 'football',
                'category': 'cup',
                'competitionType': 'international_cup',
                'league': 'Champions League',
                'country': 'Europe',
                'stageId': 'cl1',
                'sampleEventId': 'e_cup',
                'rowCount': 2,
                'rows': lfc.standings_rows_sorted(lfc.parse_standings_feed(SAMPLE_CUP_FEED)),
            },
        },
    }
    (tmp_path / 'standings_2026-12-25_football.json').write_text(json.dumps(snap), encoding='utf-8')

    # Supplement match file with one cup lacking snapshot + one friendly (must be excluded)
    matches = {
        'date': '2026-12-25',
        'sport': 'football',
        'matches': [
            {
                'homeTeam': 'Liverpool', 'awayTeam': 'Everton',
                'league': 'FA Cup', 'country': 'England',
                'matchUrl': 'https://www.livesport.com/pl/mecz/evFA123/',
                'competitionType': 'domestic_cup',
            },
            {
                'homeTeam': 'Team X', 'awayTeam': 'Team Y',
                'league': 'Club Friendly', 'country': 'World',
                'matchUrl': 'https://www.livesport.com/pl/mecz/evFR999/',
                'competitionType': 'friendly',
            },
        ],
    }
    (tmp_path / 'matches_2026-12-25_football_forebet.json').write_text(json.dumps(matches), encoding='utf-8')

    return api_server.app.test_client()


def test_catalog_strict_separation(standings_client):
    resp = standings_client.get('/api/standings/catalog?date=2026-12-25')
    assert resp.status_code == 200
    data = resp.get_json()
    assert data['counts'] == {'leagues': 1, 'cups': 2}
    assert all(x['category'] == 'league' for x in data['leagues'])
    assert all(x['category'] == 'cup' for x in data['cups'])
    names_all = {x['league'] for x in data['leagues'] + data['cups']}
    assert 'Club Friendly' not in names_all
    assert 'FA Cup' in {x['league'] for x in data['cups']}

    only_cups = standings_client.get('/api/standings/catalog?date=2026-12-25&category=cup').get_json()
    assert only_cups['leagues'] == []
    assert len(only_cups['cups']) == 2


def test_table_endpoint_snapshot_live_fallback_and_404(standings_client, monkeypatch):
    r_snap = standings_client.get('/api/standings/table?table_id=football:pl1&home=Arsenal&away=Chelsea')
    assert r_snap.status_code == 200
    d_snap = r_snap.get_json()
    assert d_snap['source'] == 'snapshot'
    assert d_snap['category'] == 'league'
    assert d_snap['comparison'] == {'rankDiff': 1, 'pointsDiff': 5, 'ppgDiff': 0.5, 'gdDiff': 7}

    # FA Cup has no snapshot rows -> triggers cached live fallback
    monkeypatch.setattr(
        api_server,
        '_fetch_live_standings_cached',
        lambda eid, stage_id=None: lfc.standings_rows_sorted(lfc.parse_standings_feed(SAMPLE_CUP_FEED)) if eid == 'evFA123' else [],
    )
    r_live = standings_client.get('/api/standings/table?table_id=football:england:fa-cup')
    assert r_live.status_code == 200
    d_live = r_live.get_json()
    assert d_live['source'] == 'livesport_live'
    assert d_live['category'] == 'cup'
    assert len(d_live['rows']) == 2

    r_404 = standings_client.get('/api/standings/table?table_id=football:does-not-exist')
    assert r_404.status_code == 404


def test_match_endpoint_separate_league_and_cup_tables(standings_client):
    resp = standings_client.get(
        '/api/standings/match?sport=football&date=2026-12-25&home=Arsenal&away=Chelsea&table_id=football:cl1&competition_type=international_cup'
    )
    assert resp.status_code == 200
    data = resp.get_json()
    assert data['activeCategory'] == 'cup'
    assert data['leagueTable']['category'] == 'league'
    assert data['cupTable']['category'] == 'cup'
    # In league table Arsenal (rank 1, 25 pts) leads Chelsea (rank 2, 20 pts)
    assert data['leagueTable']['comparison']['rankDiff'] == 1
    assert data['leagueTable']['comparison']['pointsDiff'] == 5
    # In cup table Chelsea (rank 1, 10 pts) leads Arsenal (rank 2, 7 pts)
    assert data['cupTable']['comparison']['rankDiff'] == -1
    assert data['cupTable']['comparison']['pointsDiff'] == -3

    # Individual sport returns no tables
    r_ten = standings_client.get('/api/standings/match?sport=tennis&home=Sinner&away=Alcaraz')
    assert r_ten.status_code == 200
    assert r_ten.get_json()['isIndividual'] is True
    assert r_ten.get_json()['leagueTable'] is None
    assert r_ten.get_json()['cupTable'] is None


def test_standings_media_keys_are_country_scoped_and_attached(standings_client, monkeypatch):
    import team_logo_resolver as tlr

    eng_key = tlr.league_cache_key('Premier League', 'football', 'England')
    eth_key = tlr.league_cache_key('Premier League', 'football', 'Ethiopia')
    assert eng_key == 'football|league|england|premier league'
    assert eth_key == 'football|league|ethiopia|premier league'
    assert eng_key != eth_key

    # Serve strictly from mocked in-memory cache (zero network)
    fake_team = {
        'url': 'https://r2.thesportsdb.com/images/media/team/badge/arsenal.png',
        'source': 'thesportsdb', 'license': None, 'author': None, 'attributionUrl': None,
    }
    fake_league = {
        'url': 'https://r2.thesportsdb.com/images/media/league/badge/epl.png',
        'source': 'thesportsdb', 'license': None, 'author': None, 'attributionUrl': None,
    }
    fake_cup = {
        'url': 'https://r2.thesportsdb.com/images/media/league/badge/ucl.png',
        'source': 'thesportsdb', 'license': None, 'author': None, 'attributionUrl': None,
    }

    monkeypatch.setattr(
        tlr, 'resolve_media',
        lambda name, sport=None, kind=None, network='none', **kw: (
            fake_team if name == 'Arsenal' and network == 'none' else None
        ),
    )
    monkeypatch.setattr(
        tlr, 'resolve_league_media',
        lambda league, sport=None, country=None, network='none', **kw: (
            fake_league if league == 'Premier League' and country == 'England' and network == 'none'
            else fake_cup if league == 'Champions League' and network == 'none'
            else None
        ),
    )

    cat = standings_client.get('/api/standings/catalog?date=2026-12-25').get_json()
    pl_cat = next(x for x in cat['leagues'] if x['league'] == 'Premier League')
    assert pl_cat['leagueLogo'] == fake_league['url']
    assert pl_cat['leagueMedia']['source'] == 'thesportsdb'
    cl_cat = next(x for x in cat['cups'] if x['league'] == 'Champions League')
    assert cl_cat['leagueLogo'] == fake_cup['url']

    tbl = standings_client.get('/api/standings/table?table_id=football:pl1&home=Arsenal&away=Chelsea').get_json()
    assert tbl['leagueLogo'] == fake_league['url']
    assert tbl['homeRow']['teamLogo'] == fake_team['url']
    assert tbl['awayRow']['teamLogo'] is None
    assert tbl['rows'][0]['teamLogo'] == fake_team['url']

    ms = standings_client.get(
        '/api/standings/match?sport=football&date=2026-12-25&home=Arsenal&away=Chelsea&table_id=football:cl1&competition_type=international_cup'
    ).get_json()
    assert ms['leagueTable']['leagueLogo'] == fake_league['url']
    assert ms['cupTable']['leagueLogo'] == fake_cup['url']
    assert ms['leagueTable']['homeRow']['teamLogo'] == fake_team['url']



def test_match_endpoint_knockout_cup_never_mixes_into_league_slot(standings_client, monkeypatch):
    monkeypatch.setattr(api_server, '_fetch_live_standings_cached', lambda eid, stage_id=None: [])
    monkeypatch.setattr(api_server, '_fetch_live_h2h_cached', lambda eid, sport, home, away: {})
    resp = standings_client.get(
        '/api/standings/match?sport=football&date=2026-12-25&home=Team%20One&away=Team%20Two&league=FA%20Cup&country=England&competition_type=domestic_cup&event_id=evKO'
    )
    assert resp.status_code == 200
    data = resp.get_json()
    assert data['activeCategory'] == 'cup'
    assert data['leagueTable'] is None
    assert data['cupTable'] is None
    assert data['homeLeagueTable'] is None
    assert data['awayLeagueTable'] is None


def test_diacritic_team_matching_polish_and_turkish():
    rows = [
        {'position': 1, 'team': 'ŁKS Łódź', 'points': 30, 'ppg': 2.0, 'goalDifference': 12},
        {'position': 2, 'team': 'Beşiktaş', 'points': 28, 'ppg': 1.87, 'goalDifference': 9},
    ]
    assert api_server._find_team_standing_row(rows, 'LKS Lodz')['position'] == 1
    assert api_server._find_team_standing_row(rows, 'Besiktas')['position'] == 2


def test_multiday_recent_league_lookup_for_cup_tie(tmp_path, monkeypatch):
    monkeypatch.setattr(api_server, 'RESULTS_DIR', str(tmp_path))
    api_server._standings_snapshot_cache.clear()
    api_server._live_standings_cache.clear()
    monkeypatch.setattr(api_server, '_fetch_live_standings_cached', lambda eid, stage_id=None: [])

    # League snapshot from 3 days earlier
    prev_snap = {
        'date': '2026-12-22',
        'sport': 'football',
        'generatedAt': '2026-12-22T10:00:00+00:00',
        'tables': {
            'football:ek1': {
                'tableId': 'football:ek1',
                'sport': 'football',
                'category': 'league',
                'competitionType': 'league',
                'league': 'Ekstraklasa',
                'country': 'Poland',
                'stageId': 'ek1',
                'sampleEventId': 'e_ek',
                'rowCount': 2,
                'rows': [
                    {'position': 2, 'team': 'ŁKS Łódź', 'played': 18, 'won': 11, 'draw': 4, 'lost': 3, 'goalsFor': 30, 'goalsAgainst': 18, 'goalDifference': 12, 'points': 37, 'ppg': 2.06},
                    {'position': 5, 'team': 'Legia Warszawa', 'played': 18, 'won': 9, 'draw': 5, 'lost': 4, 'goalsFor': 28, 'goalsAgainst': 20, 'goalDifference': 8, 'points': 32, 'ppg': 1.78},
                ],
            },
        },
    }
    (tmp_path / 'standings_2026-12-22_football.json').write_text(json.dumps(prev_snap), encoding='utf-8')

    # Dec 25 match file only has a domestic cup knockout tie (no Dec 25 league snapshot)
    matches = {
        'date': '2026-12-25',
        'sport': 'football',
        'matches': [
            {
                'homeTeam': 'LKS Lodz', 'awayTeam': 'Legia Warszawa',
                'league': 'Polish Cup', 'country': 'Poland',
                'matchUrl': 'https://www.livesport.com/pl/mecz/evPC123/',
                'competitionType': 'domestic_cup',
            },
        ],
    }
    (tmp_path / 'matches_2026-12-25_football_forebet.json').write_text(json.dumps(matches), encoding='utf-8')

    client = api_server.app.test_client()
    # Catalog for 2026-12-25 must NOT leak 2026-12-22 league count into catalog
    cat = client.get('/api/standings/catalog?date=2026-12-25').get_json()
    assert cat['counts'] == {'leagues': 0, 'cups': 1}

    # Match endpoint finds the domestic league table from 2026-12-22 strictly in leagueTable
    res = client.get(
        '/api/standings/match?sport=football&date=2026-12-25&home=LKS%20Lodz&away=Legia%20Warszawa&league=Polish%20Cup&country=Poland&competition_type=domestic_cup&event_id=evPC123'
    ).get_json()
    assert res['activeCategory'] == 'cup'
    assert res['cupTable'] is None
    assert res['leagueTable'] is not None
    assert res['leagueTable']['category'] == 'league'
    assert res['leagueTable']['league'] == 'Ekstraklasa'
    assert res['leagueTable']['homeRow']['position'] == 2
    assert res['leagueTable']['awayRow']['position'] == 5
    assert res['leagueTable']['comparison']['pointsDiff'] == 5


# ---------------------------------------------------------------------------
# Email HTML standings tables tests
# ---------------------------------------------------------------------------

def _make_big_league_rows(n: int = 12):
    rows = []
    for i in range(1, n + 1):
        name = 'ŁKS Łódź' if i == 6 else ('Beşiktaş' if i == 10 else f'Club {i}')
        rows.append({
            'position': i, 'team': name, 'played': 15,
            'won': max(0, 15 - i), 'draw': 1, 'lost': min(14, i - 1),
            'goalsFor': 30 - i, 'goalsAgainst': 10 + i,
            'goalDifference': 20 - 2 * i, 'points': 45 - 3 * i, 'ppg': round((45 - 3 * i) / 15, 2),
        })
    return rows


def test_email_focused_league_table_highlighting_and_no_form_emojis():
    import email_notifier as en

    extra = {
        'football:big1': {
            'tableId': 'football:big1', 'sport': 'football', 'category': 'league',
            'competitionType': 'league', 'league': 'Super League', 'country': 'Europe',
            'rows': _make_big_league_rows(12),
        },
    }
    idx = en._load_email_standings_index('2026-12-25', extra_tables=extra, results_dir='__nonexistent__')
    match = {
        'sport': 'football', 'home_team': 'LKS Lodz', 'away_team': 'Besiktas',
        'league': 'Super League', 'country': 'Europe',
        'competition_type': 'league', 'competition_category': 'league',
        'standings_table_id': 'football:big1',
    }
    html = en._render_match_standings_html(match, idx)
    assert 'Tabela ligowa' in html
    assert 'Club 1' in html          # leader kept
    assert 'Club 5' in html and 'Club 7' in html   # +/-1 around #6
    assert 'Club 9' in html and 'Club 11' in html  # +/-1 around #10
    assert 'Club 3' not in html       # skipped middle row
    assert '···' in html              # divider shown
    assert 'DOM' in html and 'GOŚĆ' in html
    assert 'ŁKS Łódź' in html and 'Beşiktaş' in html
    assert 'https://picklypro.com/standings?' in html
    assert 'category=league' in html
    assert '🟢' not in html and '🔴' not in html and '🟡' not in html


def test_email_cup_and_league_stay_strictly_separate():
    import email_notifier as en

    extra = {
        'football:pl1': {
            'tableId': 'football:pl1', 'sport': 'football', 'category': 'league',
            'competitionType': 'league', 'league': 'Premier League', 'country': 'England',
            'rows': lfc.standings_rows_sorted(lfc.parse_standings_feed(SAMPLE_LEAGUE_FEED)),
        },
        'football:cl1': {
            'tableId': 'football:cl1', 'sport': 'football', 'category': 'cup',
            'competitionType': 'international_cup', 'league': 'Champions League', 'country': 'Europe',
            'rows': lfc.standings_rows_sorted(lfc.parse_standings_feed(SAMPLE_CUP_FEED)),
        },
    }
    match = {
        'sport': 'football', 'home_team': 'Arsenal', 'away_team': 'Chelsea',
        'league': 'Champions League', 'country': 'Europe',
        'competition_type': 'international_cup', 'competition_category': 'cup',
        'standings_table_id': 'football:cl1',
        'match_date': '2026-12-25', 'match_time': '21:00',
        'home_odds': 2.0, 'away_odds': 3.5, 'qualifies': True,
    }
    html = en.create_html_email([match], '2026-12-25', cards_only=True, standings_tables=extra)
    assert 'Tabela pucharowa (puchar międzynarodowy)' in html
    assert 'Tabela ligowa' in html
    assert html.index('Tabela pucharowa') < html.index('Tabela ligowa')
    assert 'category=cup' in html and 'category=league' in html


def test_email_knockout_cup_notice_and_recent_league_fallback(tmp_path):
    import email_notifier as en

    (tmp_path / 'standings_2026-12-22_football.json').write_text(json.dumps({
        'date': '2026-12-22', 'sport': 'football',
        'tables': {
            'football:pl1': {
                'tableId': 'football:pl1', 'sport': 'football', 'category': 'league',
                'competitionType': 'league', 'league': 'Premier League', 'country': 'England',
                'rows': lfc.standings_rows_sorted(lfc.parse_standings_feed(SAMPLE_LEAGUE_FEED)),
            },
        },
    }), encoding='utf-8')
    idx = en._load_email_standings_index('2026-12-25', results_dir=str(tmp_path))
    match = {
        'sport': 'football', 'home_team': 'Arsenal', 'away_team': 'Chelsea',
        'league': 'FA Cup', 'country': 'England',
        'competition_type': 'domestic_cup', 'competition_category': 'cup',
    }
    html = en._render_match_standings_html(match, idx)
    assert 'faza pucharowa bez tabeli grupowej' in html
    assert 'Tabela ligowa' in html
    assert 'DOM' in html and 'GOŚĆ' in html


def test_email_partial_fallback_from_pickly_engine_json_string():
    import email_notifier as en

    idx = en._load_email_standings_index('2026-12-25', results_dir='__nonexistent__')
    match = {
        'sport': 'basketball', 'home_team': 'KCC Egis', 'away_team': 'Wonju DB',
        'league': 'KBL', 'country': 'South Korea',
        'competition_type': 'league', 'competition_category': 'league',
        'pickly_engine': json.dumps({
            'standings': {
                'home': {'rank': 8, 'name': 'KCC Egis', 'played': 24, 'wins': 10, 'losses': 14, 'gf': 2073, 'ga': 2136, 'points': None, 'ppg': 1.42},
                'away': {'rank': 6, 'name': 'Wonju DB', 'played': 22, 'wins': 11, 'losses': 11, 'gf': 1895, 'ga': 1882, 'points': None, 'ppg': 1.50},
            },
        }),
    }
    html = en._render_match_standings_html(match, idx)
    assert 'Tabela ligowa' in html
    assert '(wyciąg)' in html
    assert 'KCC Egis' in html and 'Wonju DB' in html
    assert 'DOM' in html and 'GOŚĆ' in html
    assert '>R<' not in html   # basketball has no draws column


def test_email_skips_individual_sports_and_friendlies():
    import email_notifier as en

    extra = {
        'football:pl1': {
            'tableId': 'football:pl1', 'sport': 'football', 'category': 'league',
            'competitionType': 'league', 'league': 'Premier League', 'country': 'England',
            'rows': lfc.standings_rows_sorted(lfc.parse_standings_feed(SAMPLE_LEAGUE_FEED)),
        },
    }
    idx = en._load_email_standings_index('2026-12-25', extra_tables=extra, results_dir='__nonexistent__')
    assert en._render_match_standings_html({'sport': 'tennis', 'home_team': 'Sinner', 'away_team': 'Alcaraz'}, idx) == ''
    assert en._render_match_standings_html({
        'sport': 'football', 'home_team': 'Arsenal', 'away_team': 'Chelsea',
        'league': 'Club Friendly', 'competition_type': 'friendly', 'competition_category': 'friendly',
    }, idx) == ''


# ---------------------------------------------------------------------------
# 3-table separation tests (cross-country / cross-division cup matches)
# ---------------------------------------------------------------------------

LA_LIGA_FEED = (
    '~TR÷1¬TI÷rm1¬TN÷Real Madrid¬TM÷16¬TW÷12¬TDR÷2¬TL÷2¬TG÷36:14¬TP÷38¬TPK÷2.38'
    '~TR÷2¬TI÷bar1¬TN÷Barcelona¬TM÷16¬TW÷11¬TDR÷2¬TL÷3¬TG÷40:18¬TP÷35¬TPK÷2.19'
)

PL_FEED_CL = (
    '~TR÷1¬TI÷liv1¬TN÷Liverpool¬TM÷16¬TW÷12¬TDR÷3¬TL÷1¬TG÷35:15¬TP÷39¬TPK÷2.44'
    '~TR÷3¬TI÷ars1¬TN÷Arsenal¬TM÷16¬TW÷9¬TDR÷5¬TL÷2¬TG÷29:15¬TP÷32¬TPK÷2.00'
)

UCL_GROUP_FEED = (
    '~TR÷1¬TI÷ars1¬TN÷Arsenal¬TM÷6¬TW÷4¬TDR÷1¬TL÷1¬TG÷11:3¬TP÷13¬TPK÷2.17'
    '~TR÷2¬TI÷rm1¬TN÷Real Madrid¬TM÷6¬TW÷3¬TDR÷0¬TL÷3¬TG÷12:11¬TP÷9¬TPK÷1.50'
)


def test_find_latest_league_match_skips_cups_and_friendlies():
    rows = [
        {'event_id': 'e_cup', 'comp_type': 'international_cup', 'competition': 'Champions League'},
        {'event_id': 'e_fr', 'comp_type': 'friendly', 'competition': 'Club Friendly'},
        {'event_id': '', 'comp_type': 'league', 'competition': 'La Liga'},
        {'event_id': 'e_ll', 'comp_type': 'league', 'competition': 'La Liga', 'country': 'Spain'},
    ]
    picked = lfc.find_latest_league_match(rows)
    assert picked is not None and picked['event_id'] == 'e_ll'


def test_fetch_match_bundle_captures_three_separate_tables_for_ucl_cup():
    class FakeUCLClient:
        def fetch_h2h(self, eid, home, away, sport, current_surface=None, limit=50):
            return {
                'h2h_overall': [],
                'home_overall': [
                    {'event_id': 'e_fr', 'comp_type': 'friendly', 'competition': 'Club Friendly', 'country': 'World'},
                    {'event_id': 'e_rm_ll', 'comp_type': 'league', 'competition': 'La Liga', 'country': 'Spain'},
                ],
                'away_overall': [
                    {'event_id': 'e_ars_pl', 'comp_type': 'league', 'competition': 'Premier League', 'country': 'England'},
                ],
            }

        def fetch_standings(self, eid, stage_id=None):
            if eid == 'e_ucl':
                return lfc.parse_standings_feed(UCL_GROUP_FEED)
            if eid == 'e_rm_ll':
                return lfc.parse_standings_feed(LA_LIGA_FEED)
            if eid == 'e_ars_pl':
                return lfc.parse_standings_feed(PL_FEED_CL)
            return {}

    tables = {}
    m_ucl = {
        'event_id': 'e_ucl', 'home_team': 'Real Madrid', 'away_team': 'Arsenal',
        'league': 'Champions League', 'country': 'Europe', 'stage_id': 'cl1',
        'competition_type': 'international_cup',
    }
    res = pep._fetch_match_bundle(FakeUCLClient(), m_ucl, 'football', tables_out=tables)
    assert len(res) == 4
    assert set(tables.keys()) == {'football:cl1', 'football:spain:la-liga', 'football:england:premier-league'}
    assert tables['football:cl1']['category'] == 'cup'
    assert tables['football:spain:la-liga']['category'] == 'league'
    assert tables['football:england:premier-league']['category'] == 'league'
    assert m_ucl['home_league_table_id'] == 'football:spain:la-liga'
    assert m_ucl['away_league_table_id'] == 'football:england:premier-league'


def test_api_match_returns_three_separate_tables_from_snapshots(tmp_path, monkeypatch):
    monkeypatch.setattr(api_server, 'RESULTS_DIR', str(tmp_path))
    api_server._standings_snapshot_cache.clear()
    api_server._live_standings_cache.clear()
    api_server._live_h2h_cache.clear()

    snap = {
        'date': '2026-12-25', 'sport': 'football',
        'tables': {
            'football:cl1': {
                'tableId': 'football:cl1', 'sport': 'football', 'category': 'cup',
                'competitionType': 'international_cup', 'league': 'Champions League', 'country': 'Europe',
                'stageId': 'cl1', 'sampleEventId': 'e_ucl', 'rowCount': 2,
                'rows': lfc.standings_rows_sorted(lfc.parse_standings_feed(UCL_GROUP_FEED)),
            },
            'football:spain:la-liga': {
                'tableId': 'football:spain:la-liga', 'sport': 'football', 'category': 'league',
                'competitionType': 'league', 'league': 'La Liga', 'country': 'Spain',
                'stageId': None, 'sampleEventId': 'e_rm_ll', 'rowCount': 2,
                'rows': lfc.standings_rows_sorted(lfc.parse_standings_feed(LA_LIGA_FEED)),
            },
            'football:england:premier-league': {
                'tableId': 'football:england:premier-league', 'sport': 'football', 'category': 'league',
                'competitionType': 'league', 'league': 'Premier League', 'country': 'England',
                'stageId': None, 'sampleEventId': 'e_ars_pl', 'rowCount': 2,
                'rows': lfc.standings_rows_sorted(lfc.parse_standings_feed(PL_FEED_CL)),
            },
        },
    }
    (tmp_path / 'standings_2026-12-25_football.json').write_text(json.dumps(snap), encoding='utf-8')
    client = api_server.app.test_client()
    data = client.get(
        '/api/standings/match?sport=football&date=2026-12-25&home=Real%20Madrid&away=Arsenal'
        '&league=Champions%20League&country=Europe&table_id=football:cl1&competition_type=international_cup'
        '&home_league_table_id=football:spain:la-liga&away_league_table_id=football:england:premier-league'
    ).get_json()
    assert data['activeCategory'] == 'cup'
    assert data['cupTable']['category'] == 'cup' and data['cupTable']['league'] == 'Champions League'
    assert data['leagueTable'] is None
    assert data['homeLeagueTable']['category'] == 'league' and data['homeLeagueTable']['league'] == 'La Liga'
    assert data['homeLeagueTable']['homeRow']['team'] == 'Real Madrid'
    assert data['homeLeagueTable']['awayRow'] is None
    assert data['awayLeagueTable']['category'] == 'league' and data['awayLeagueTable']['league'] == 'Premier League'
    assert data['awayLeagueTable']['awayRow']['team'] == 'Arsenal'
    assert data['awayLeagueTable']['homeRow'] is None


def test_api_match_three_tables_live_h2h_fallback_and_same_league_collapse(tmp_path, monkeypatch):
    monkeypatch.setattr(api_server, 'RESULTS_DIR', str(tmp_path))
    api_server._standings_snapshot_cache.clear()
    api_server._live_standings_cache.clear()
    api_server._live_h2h_cache.clear()

    def fake_h2h(eid, sport, home, away):
        if eid == 'e_ucl_live':
            return {
                'home_overall': [{'event_id': 'e_rm_ll', 'comp_type': 'league', 'competition': 'La Liga', 'country': 'Spain'}],
                'away_overall': [{'event_id': 'e_ars_pl', 'comp_type': 'league', 'competition': 'Premier League', 'country': 'England'}],
            }
        if eid == 'e_fa_same':
            return {
                'home_overall': [{'event_id': 'e_pl', 'comp_type': 'league', 'competition': 'Premier League', 'country': 'England'}],
                'away_overall': [{'event_id': 'e_pl', 'comp_type': 'league', 'competition': 'Premier League', 'country': 'England'}],
            }
        return {}

    def fake_standings(eid, stage_id=None):
        mapping = {
            'e_ucl_live': UCL_GROUP_FEED,
            'e_rm_ll': LA_LIGA_FEED,
            'e_ars_pl': PL_FEED_CL,
            'e_fa_same': SAMPLE_CUP_FEED,
            'e_pl': SAMPLE_LEAGUE_FEED,
        }
        raw = mapping.get(eid, '')
        return lfc.standings_rows_sorted(lfc.parse_standings_feed(raw)) if raw else []

    monkeypatch.setattr(api_server, '_fetch_live_h2h_cached', fake_h2h)
    monkeypatch.setattr(api_server, '_fetch_live_standings_cached', fake_standings)
    client = api_server.app.test_client()

    # Cross-country cup via live H2H discovery -> 3 separate tables
    d_ucl = client.get(
        '/api/standings/match?sport=football&date=2026-12-25&home=Real%20Madrid&away=Arsenal'
        '&league=Champions%20League&country=Europe&competition_type=international_cup&event_id=e_ucl_live'
    ).get_json()
    assert d_ucl['cupTable']['league'] == 'Champions League'
    assert d_ucl['leagueTable'] is None
    assert d_ucl['homeLeagueTable']['league'] == 'La Liga'
    assert d_ucl['awayLeagueTable']['league'] == 'Premier League'

    # Same domestic league cup -> collapses cleanly into shared leagueTable + cupTable
    d_same = client.get(
        '/api/standings/match?sport=football&date=2026-12-25&home=Arsenal&away=Chelsea'
        '&league=FA%20Cup&country=England&competition_type=domestic_cup&event_id=e_fa_same'
    ).get_json()
    assert d_same['cupTable']['category'] == 'cup'
    assert d_same['leagueTable']['league'] == 'Premier League'
    assert d_same['homeLeagueTable'] is None
    assert d_same['awayLeagueTable'] is None


def test_email_renders_all_three_separate_tables_for_ucl_cup():
    import email_notifier as en

    extra = {
        'football:cl1': {
            'tableId': 'football:cl1', 'sport': 'football', 'category': 'cup',
            'competitionType': 'international_cup', 'league': 'Champions League', 'country': 'Europe',
            'rows': lfc.standings_rows_sorted(lfc.parse_standings_feed(UCL_GROUP_FEED)),
        },
        'football:spain:la-liga': {
            'tableId': 'football:spain:la-liga', 'sport': 'football', 'category': 'league',
            'competitionType': 'league', 'league': 'La Liga', 'country': 'Spain',
            'rows': lfc.standings_rows_sorted(lfc.parse_standings_feed(LA_LIGA_FEED)),
        },
        'football:england:premier-league': {
            'tableId': 'football:england:premier-league', 'sport': 'football', 'category': 'league',
            'competitionType': 'league', 'league': 'Premier League', 'country': 'England',
            'rows': lfc.standings_rows_sorted(lfc.parse_standings_feed(PL_FEED_CL)),
        },
    }
    idx = en._load_email_standings_index('2026-12-25', extra_tables=extra, results_dir='__nonexistent__')
    match = {
        'sport': 'football', 'home_team': 'Real Madrid', 'away_team': 'Arsenal',
        'league': 'Champions League', 'country': 'Europe',
        'competition_type': 'international_cup', 'competition_category': 'cup',
        'standings_table_id': 'football:cl1',
        'home_league_table_id': 'football:spain:la-liga',
        'away_league_table_id': 'football:england:premier-league',
    }
    html = en._render_match_standings_html(match, idx)
    i_cup = html.index('Tabela pucharowa')
    i_home = html.index('Liga gospodarza (Real Madrid)')
    i_away = html.index('Liga gościa (Arsenal)')
    assert i_cup < i_home < i_away
    assert 'La Liga' in html and 'Premier League' in html and 'Champions League' in html
    assert 'DOM' in html and 'GOŚĆ' in html
    assert '🟢' not in html and '🔴' not in html and '🟡' not in html
