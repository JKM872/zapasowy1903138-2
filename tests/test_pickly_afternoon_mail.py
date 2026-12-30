"""Tests for the final 16:45 Warsaw PicklyPro Engine digest mailer."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import email_notifier as en  # noqa: E402
import odds_movement as om  # noqa: E402
from tools import pickly_afternoon_mail as pam  # noqa: E402
from tools import squad_analysis as sa  # noqa: E402


def _mk_match(
    home: str,
    away: str,
    sport: str = 'football',
    grade: str = 'B',
    comp_type: str = 'league',
    ho: float = 1.95,
    do: float = 3.40,
    ao: float = 3.90,
    pick: str = '1',
    time_str: str = '18:00',
    qualifies: bool = True,
) -> Dict[str, Any]:
    return {
        'homeTeam': home,
        'awayTeam': away,
        'time': time_str,
        'league': 'Test League',
        'country': 'Poland',
        'competitionType': comp_type,
        'competitionCategory': 'league' if comp_type == 'league' else 'friendly',
        'source': 'pickly_engine',
        'matchUrl': f'https://example.com/{home}-{away}',
        'qualifies': qualifies,
        'emailQualifies': qualifies,
        'predictionGrade': grade,
        'forebet': {
            'prediction': pick,
            'probability': 56,
            'homeProb': 56 if pick == '1' else 24,
            'drawProb': 20 if sport == 'football' else None,
            'awayProb': 24 if pick == '1' else 56,
            'favorite': 'home' if pick == '1' else 'away',
            'engine': 'pickly_v2',
        },
        'scoring': {'pick': pick, 'prob': 56.0, 'ev': 0.09, 'edge': 4.5, 'sources': 4},
        'odds': {'home': ho, 'draw': do if sport == 'football' else None, 'away': ao, 'source': 'pinnacle', 'bookmaker': 'Pinnacle'},
        'form': {
            'home': ['W', 'W', 'D', 'W', 'L'],
            'away': ['L', 'L', 'D', 'W', 'L'],
            'homeAtHome': ['W', 'W', 'W'],
            'awayAtAway': ['L', 'L', 'D'],
            'homeDated': [
                {'date': '2026-12-20', 'result': 'W', 'score': '2-0', 'opponent': 'Opp1', 'at_home': True},
            ],
            'awayDated': [],
        },
        'h2h': {'total': 3, 'homeWins': 2, 'awayWins': 1, 'lastDate': '2026-09-10', 'lastScore': '2-1'},
        'sofascore': {'found': True, 'votes': 1200, 'homeProb': 65, 'awayProb': 35},
        'ai': {'prediction': 'Home edge', 'confidence': 70, 'recommendation': 'HIGH', 'reasoning': 'Solid form', 'provider': 'gemini'},
        'picklyEngine': {
            'version': 'pickly_v2',
            'competition_type': comp_type,
            'model': 'poisson_dixon_coles' if sport == 'football' else 'cricket_format',
            'sos': {
                'home': {'n': 6, 'perf_elo': 1565.0, 'avg_opp_elo': 1530.0},
                'away': {'n': 6, 'perf_elo': 1490.0, 'avg_opp_elo': 1480.0},
            },
            'sport_factors': (
                {'football_deep': {'sos_adj_home': 1.03, 'sos_adj_away': 0.98, 'home_clean_sheet_rate': 0.4, 'away_clean_sheet_rate': 0.1}}
                if sport == 'football'
                else {'cricket_deep': {'format': 'T20', 'home_avg_runs': 176.0, 'away_avg_runs': 152.0, 'home_dominance': 0.48, 'away_dominance': -0.22}}
            ),
        },
    }


def test_json_match_to_email_row_maps_nested_fields():
    m = _mk_match('Alpha FC', 'Beta FC', grade='A')
    row = pam.json_match_to_email_row(m, 'football', '2026-12-29')
    assert row['home_team'] == 'Alpha FC'
    assert row['home_odds'] == 1.95
    assert row['draw_odds'] == 3.40
    assert row['scoring_pick'] == '1'
    assert row['prediction_grade'] == 'A'
    assert row['home_form_overall'] == ['W', 'W', 'D', 'W', 'L']
    assert row['home_recent_matches'][0]['outcome'] == 'W'
    assert row['sofascore_total_votes'] == 1200


def test_build_afternoon_emails_master_and_safe_chunks_no_manifest(monkeypatch, tmp_path):
    day = '2026-12-29'
    res_dir = tmp_path / 'results'
    out_dir = tmp_path / 'outputs'
    res_dir.mkdir()
    out_dir.mkdir()

    fb_matches: List[Dict[str, Any]] = [
        _mk_match('Dropper FC', 'Visitor FC', grade='A', ho=1.80, ao=4.20, pick='1', time_str='17:30'),
        _mk_match('Drifter FC', 'Guest FC', grade='B', ho=2.30, ao=3.10, pick='1', time_str='18:00'),
        _mk_match('Friendly FC', 'Warmup FC', grade='A', comp_type='friendly', time_str='19:00'),
    ]
    for i in range(37):
        fb_matches.append(_mk_match(f'Home{i} FC', f'Away{i} FC', grade='C', time_str=f'{17 + (i % 5):02d}:{i % 60:02d}'))

    (res_dir / f'matches_{day}_football_forebet.json').write_text(
        json.dumps({'date': day, 'sport': 'football', 'source': 'pickly_engine', 'matches': fb_matches}),
        encoding='utf-8',
    )
    (res_dir / f'matches_{day}_basketball_forebet.json').write_text(
        json.dumps({'date': day, 'sport': 'basketball', 'source': 'pickly_engine', 'matches': [
            _mk_match('Hoop A', 'Hoop B', sport='basketball', grade='B', ho=1.65, ao=2.20, pick='1'),
        ]}),
        encoding='utf-8',
    )
    (res_dir / f'matches_{day}_cricket_pickly.json').write_text(
        json.dumps({'date': day, 'sport': 'cricket', 'source': 'pickly_engine', 'matches': [
            _mk_match('Cricket A', 'Cricket B', sport='cricket', grade='B', ho=1.70, ao=2.10, pick='1'),
        ]}),
        encoding='utf-8',
    )

    # Morning/afternoon odds snapshots creating 1 drop and 1 rise (real production schema)
    snap = {
        'football|Dropper FC vs Visitor FC': [
            {'ts': f'{day}T07:05:00Z', 'home': 2.10, 'draw': 3.30, 'away': 3.60},
            {'ts': f'{day}T14:10:00Z', 'home': 1.80, 'draw': 3.50, 'away': 4.20},
        ],
        'football|Drifter FC vs Guest FC': [
            {'ts': f'{day}T07:05:00Z', 'home': 1.95, 'draw': 3.40, 'away': 3.90},
            {'ts': f'{day}T14:10:00Z', 'home': 2.30, 'draw': 3.30, 'away': 3.10},
        ],
    }
    (res_dir / f'odds_snapshots_{day}_engine.json').write_text(json.dumps(snap), encoding='utf-8')
    causes = {
        'date': day,
        'movers': {
            'football|Dropper FC vs Visitor FC': {
                'sport': 'football',
                'match': 'Dropper FC vs Visitor FC',
                'homeTeam': 'Dropper FC',
                'awayTeam': 'Visitor FC',
                'side': 'home',
                'morningOdds': 2.10,
                'afternoonOdds': 1.80,
                'cause': {'category': 'confirmed_xi', 'summary': 'Key striker confirmed in starting XI.'},
            },
            'football|Drifter FC vs Guest FC': {
                'sport': 'football',
                'match': 'Drifter FC vs Guest FC',
                'homeTeam': 'Drifter FC',
                'awayTeam': 'Guest FC',
                'side': 'home',
                'morningOdds': 1.95,
                'afternoonOdds': 2.30,
                'cause': {'category': 'lineup_injury', 'summary': 'Starting goalkeeper ruled out late.'},
            },
        },
    }
    (res_dir / f'odds_causes_{day}.json').write_text(json.dumps(causes), encoding='utf-8')
    avail = {
        'football|Dropper FC|Visitor FC': {
            'home': {'status': 'lineups_ok', 'starters': ['Striker A', 'Midfielder B']},
            'away': {'status': 'star_out', 'missing': [{'name': 'Keeper X', 'reason': 'knee injury', 'key': True}]},
        }
    }
    (res_dir / f'availability_{day}.json').write_text(json.dumps(avail), encoding='utf-8')

    monkeypatch.setattr(om, 'ROOT', str(tmp_path))
    monkeypatch.setattr(sa, 'ROOT', str(tmp_path))
    om._CTX.clear()
    en._AVAIL_CACHE.clear()

    rows, standings = pam.collect_afternoon_data(day, root=str(tmp_path))
    # Friendly FC excluded; 39 football + 1 basketball + 1 cricket = 41
    assert len(rows) == 41
    assert all(r['home_team'] != 'Friendly FC' for r in rows)

    emails = pam.build_afternoon_emails(day, rows, standings)
    assert len(emails) >= 4
    master = emails[0]
    assert '16:45 Finał' in master['subject']
    assert 'Dropper FC' in master['html'] and 'Drifter FC' in master['html']
    assert '▼' in master['html'] and '▲' in master['html']
    assert 'Potwierdzony skład' in master['html']
    assert 'Skład / Kontuzje' in master['html']
    assert 'Fair' in master['html']
    assert master['bytes'] < 95_000
    # Verify ALL per-sport emails stay strictly under Gmail's 102 KB clipping threshold
    for item in emails:
        assert item['bytes'] < 96_000, f"Email too large ({item['bytes']} bytes): {item['subject']}"
    # Verify per-sport detailed card email carries movement, causes, Fair odds & squad analysis
    fb_cards = [e for e in emails if 'Piłka nożna' in e['subject'] or 'Football' in e['subject']]
    assert fb_cards
    fb_html = '\n'.join(e['html'] for e in fb_cards)
    assert '▼' in fb_html and '▲' in fb_html
    assert 'Potwierdzony skład' in fb_html
    assert 'Skład / Kontuzje' in fb_html
    assert 'Fair bez marży' in fb_html
    assert 'Profesjonalna analiza składów' in fb_html
    assert '🔬' in fb_html
    assert 'SOS: 1565 vs 1490 Elo' in fb_html
    assert 'Czyste konta: 40% vs 10%' in fb_html
    for vendor in ('Livesport', 'Flashscore', 'SofaScore', 'Forebet'):
        assert vendor.lower() not in fb_html.lower() or vendor == 'SofaScore'

    # Main email_notifier card also renders SOS & sport factors cleanly without extra 🗳
    main_html = en.create_html_email([rows[0]], day)
    assert 'Czynniki sportu i SOS' in main_html
    assert 'Siła rywali (SOS): 1565 vs 1490 Elo' in main_html
    assert '\U0001F5F3' not in main_html.replace('🗳️ SofaScore Fan Vote', '')
    for vendor in ('livesport', 'flashscore', 'forebet'):
        assert vendor not in main_html.split('Czynniki sportu i SOS')[1].split('</div>')[0].lower()
    # Verify extended sport grouped into Pozostałe sporty
    assert any('Pozostałe sporty' in e['subject'] for e in emails)
    # Verify NO mailed_manifest created (no double-counting in check_results)
    assert not list(out_dir.glob('mailed_manifest_*.json'))


def test_real_dec29_dry_run_sizes_under_102kb():
    day = '2026-12-29'
    fb_file = ROOT / 'results' / f'matches_{day}_football_forebet.json'
    if not fb_file.exists():
        return
    rows, standings = pam.collect_afternoon_data(day, root=str(ROOT))
    if not rows:
        return
    emails = pam.build_afternoon_emails(day, rows, standings)
    assert emails
    assert emails[0]['count'] == len(rows)
    assert len(emails) <= 18, f"Too many emails ({len(emails)}) — risk of inbox flooding!"
    for item in emails:
        assert item['bytes'] < 96_000, f"Oversized email ({item['bytes']} B): {item['subject']}"


def test_scheduled_digest_single_email_all_slots(monkeypatch, tmp_path):
    day = '2026-12-30'
    prev_day = '2026-12-29'
    res_dir = tmp_path / 'results'
    out_dir = tmp_path / 'outputs'
    res_dir.mkdir()
    out_dir.mkdir()

    matches = [
        _mk_match('Alpha FC', 'Beta FC', grade='A', ho=1.80, ao=4.20, pick='1', time_str='17:30'),
        _mk_match('Gamma FC', 'Delta FC', grade='B', ho=2.00, ao=3.50, pick='1', time_str='19:00'),
    ]
    (res_dir / f'matches_{day}_football_forebet.json').write_text(
        json.dumps({'date': day, 'sport': 'football', 'source': 'pickly_engine', 'matches': matches}),
        encoding='utf-8',
    )
    (res_dir / f'odds_snapshots_{day}_engine.json').write_text(
        json.dumps({
            'football|Alpha FC vs Beta FC': [
                {'ts': f'{day}T07:05:00Z', 'home': 2.05, 'draw': 3.30, 'away': 3.70},
                {'ts': f'{day}T14:10:00Z', 'home': 1.80, 'draw': 3.45, 'away': 4.20},
            ],
        }),
        encoding='utf-8',
    )
    (res_dir / f'odds_causes_{day}.json').write_text(
        json.dumps({
            'date': day,
            'movers': {
                'football|Alpha FC vs Beta FC': {
                    'sport': 'football',
                    'homeTeam': 'Alpha FC',
                    'awayTeam': 'Beta FC',
                    'side': 'home',
                    'morningOdds': 2.05,
                    'afternoonOdds': 1.80,
                    'cause': {'category': 'confirmed_xi', 'summary': 'Star forward confirmed.'},
                }
            },
        }),
        encoding='utf-8',
    )
    (out_dir / f'results_summary_{prev_day}.json').write_text(
        json.dumps({'stats': {'won': 14, 'lost': 6, 'accuracy': 70.0, 'roi': 12.4}}),
        encoding='utf-8',
    )
    (res_dir / f'top_{day}.json').write_text(
        json.dumps([{'sport': 'football', 'match': 'Alpha FC vs Beta FC', 'pick': 'Alpha FC', 'odds': 1.80, 'grade': 'A'}]),
        encoding='utf-8',
    )

    monkeypatch.setattr(om, 'ROOT', str(tmp_path))
    monkeypatch.setattr(sa, 'ROOT', str(tmp_path))
    om._CTX.clear()
    en._AVAIL_CACHE.clear()

    rows, standings = pam.collect_afternoon_data(day, root=str(tmp_path))
    for slot, expected_label in (('06', '06:00 Poranny'), ('13', '13:00 Weekendowy'), ('16', '16:00 Popołudniowy')):
        emails = pam.build_scheduled_digest_emails(day, rows, standings, slot=slot, root=str(tmp_path))
        assert len(emails) == 1
        item = emails[0]
        assert expected_label in item['subject']
        assert item['bytes'] < 94_000
        assert 'https://picklypro.com/grade-a' in item['html']
        assert 'Alpha FC' in item['html']
        assert '▼' in item['html']
        assert 'Potwierdzony skład' in item['html']
        assert 'TOP Picks dnia' in item['html']
        if slot == '06':
            assert 'Wyniki wczoraj' in item['html']
            assert '14W / 6L' in item['html']
        else:
            assert 'Wyniki wczoraj' not in item['html']
        low = item['html'].lower()
        for vendor in ('livesport', 'flashscore', 'forebet', 'oddssafari', 'espn'):
            assert vendor not in low, f'Vendor leak {vendor!r} in digest slot {slot}'
    assert not list(out_dir.glob('mailed_manifest_*.json'))


def test_smtp_suppressed_still_writes_mailed_manifest(monkeypatch, tmp_path):
    import pandas as pd
    import smtplib

    csv_path = tmp_path / 'sample.csv'
    pd.DataFrame([{
        'sport': 'football',
        'home_team': 'Alpha FC',
        'away_team': 'Beta FC',
        'match_date': '2026-12-30',
        'match_time': '18:00',
        'home_odds': 1.90,
        'draw_odds': 3.40,
        'away_odds': 3.90,
        'qualifies': True,
        'email_qualifies': True,
        'prediction_grade': 'A',
        'scoring_pick': '1',
        'scoring_prob': 56.0,
        'scoring_ev': 0.06,
    }]).to_csv(csv_path, index=False)

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv('PICKLY_SUPPRESS_SMTP', '1')

    def _boom(*_a, **_kw):
        raise AssertionError('SMTP must NOT be called when PICKLY_SUPPRESS_SMTP=1')

    monkeypatch.setattr(smtplib, 'SMTP', _boom)

    sent_keys: List[str] = []
    ok = en.send_email_notification(
        csv_file=str(csv_path),
        to_email='owner@example.com',
        from_email='sender@example.com',
        password='secret',
        date='2026-12-30',
        manifest_tag='pickly_football_AB',
        sent_keys_out=sent_keys,
    )
    assert ok is True
    assert sent_keys == ['alpha fc|beta fc']
    assert (tmp_path / 'outputs' / 'mailed_manifest_2026-12-30_pickly_football_AB.json').is_file()

    ret = en.send_split_emails_by_sport(
        csv_file=str(csv_path),
        to_email='owner@example.com',
        from_email='sender@example.com',
        password='secret',
        date='2026-12-30',
        grade_filter={'A', 'B'},
    )
    assert ret == 0
    assert (tmp_path / 'outputs' / 'mailed_manifest_2026-12-30_football_faworyt.json').is_file()
