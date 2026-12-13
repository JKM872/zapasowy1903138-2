"""Tests for PicklyPro newsletter lead capture API and daily growth broadcaster."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import api_server  # noqa: E402
from tools import daily_growth_broadcast as dgb  # noqa: E402


@pytest.fixture()
def newsletter_client(tmp_path, monkeypatch):
    store_path = tmp_path / 'newsletter_subscribers.json'
    monkeypatch.setattr(api_server, 'SUPABASE_AVAILABLE', False)
    monkeypatch.setattr(api_server, 'supabase', None)
    monkeypatch.setenv('PICKLY_DATA_KEY', 'test-data-key-1234567890')
    monkeypatch.delenv('PICKLY_INTERNAL_KEY', raising=False)
    api_server.app.config['TESTING'] = True
    api_server.app.config['NEWSLETTER_STORE_PATH'] = str(store_path)
    with api_server.app.test_client() as client:
        yield client, store_path


def test_newsletter_subscribe_unsubscribe_and_internal_list(newsletter_client):
    client, _ = newsletter_client

    # Invalid email -> 400
    r_bad = client.post('/api/newsletter/subscribe', json={'email': 'not-an-email', 'source': 'article'})
    assert r_bad.status_code == 400

    # Honeypot filled -> 200 silently without saving
    r_bot = client.post(
        '/api/newsletter/subscribe',
        json={'email': 'bot@spam.example', 'source': 'article', 'website': 'https://spam.example'},
    )
    assert r_bot.status_code == 200
    assert r_bot.get_json()['ok'] is True

    # Valid email -> 200 (never returns raw unsubscribe_token)
    r_ok = client.post('/api/newsletter/subscribe', json={'email': 'Reader@Example.COM', 'source': 'article'})
    assert r_ok.status_code == 200
    body = r_ok.get_json()
    assert body['ok'] is True
    assert 'unsubscribe_token' not in body

    # Duplicate subscribe is idempotent
    r_dup = client.post('/api/newsletter/subscribe', json={'email': 'reader@example.com', 'source': 'compare'})
    assert r_dup.status_code == 200

    # Internal subscribers endpoint rejects unauthorized requests
    assert client.get('/api/internal/newsletter/subscribers').status_code == 403
    assert client.get(
        '/api/internal/newsletter/subscribers',
        headers={'X-Pickly-Data-Key': 'wrong-key'},
    ).status_code == 403

    # Authorized request returns only the real subscriber (not the honeypot bot)
    r_list = client.get(
        '/api/internal/newsletter/subscribers',
        headers={'X-Pickly-Data-Key': 'test-data-key-1234567890'},
    )
    assert r_list.status_code == 200
    subs = r_list.get_json()['subscribers']
    assert len(subs) == 1
    assert subs[0]['email'] == 'reader@example.com'
    assert subs[0]['source'] == 'compare'
    token = subs[0]['unsubscribe_token']
    assert len(token) >= 20

    # Invalid token POST -> 400
    assert client.post('/api/newsletter/unsubscribe', json={'token': 'short'}).status_code == 400

    # Valid GET unsubscribe -> 200 HTML and removes from active list
    r_unsub = client.get(f'/api/newsletter/unsubscribe?token={token}')
    assert r_unsub.status_code == 200
    assert 'text/html' in r_unsub.content_type
    assert b'unsubscribed' in r_unsub.data.lower()

    r_list_after = client.get(
        '/api/internal/newsletter/subscribers',
        headers={'X-Pickly-Data-Key': 'test-data-key-1234567890'},
    )
    assert r_list_after.status_code == 200
    assert r_list_after.get_json()['count'] == 0


def test_growth_builders_never_leak_pending_grade_a_and_avoid_banned_dashes():
    snapshot = {
        'date': '2026-12-13',
        'gradeA': {
            'settled': 224,
            'hitRate': 68.3,
            'roi': 9.4,
            'profitUnits': 21.15,
            'avgOdds': 1.62,
        },
        'gradeB': {
            'settled': 190,
            'hitRate': 53.2,
            'roi': -8.9,
        },
        'recentGradeAWinners': [
            {
                'date': '2026-12-12',
                'sport': 'Football',
                'match': 'Arsenal vs Everton',
                'pick': 'Arsenal',
                'odds': 1.65,
                'score': '2-0',
            }
        ],
        'freePicks': [
            # Defensively inject a pending Grade A pick to verify builder strips it!
            {
                'date': '2026-12-13',
                'sport': 'Football',
                'match': 'Secret Grade A FC vs Hidden United',
                'pick': 'Secret Grade A FC',
                'odds': 2.15,
                'grade': 'A',
                'locked': False,
            },
            {
                'date': '2026-12-13',
                'sport': 'Basketball',
                'match': 'Open FC vs Public United',
                'pick': 'Open FC',
                'odds': 1.80,
                'grade': 'B',
                'locked': False,
            },
        ],
        'lockedGradeAToday': 4,
        'articles': [
            {
                'slug': '2026-12-13-football-open-fc-vs-public-united',
                'headline': 'Open FC vs Public United Prediction, Odds & Picks',
                'league': 'Premier League',
                'home': 'Open FC',
                'away': 'Public United',
                'url': 'https://picklypro.com/analysis/2026-12-13-football-open-fc-vs-public-united',
            }
        ],
    }

    unsub_url = 'https://pickly-67e87ed00f70.herokuapp.com/api/newsletter/unsubscribe?token=abc123456789012345'
    subject, text_body, html_body = dgb.build_newsletter_email(snapshot, unsub_url)
    tg_msg = dgb.build_telegram_broadcast(snapshot)
    pack_subject, pack_body = dgb.build_owner_social_pack(snapshot)

    for output in (subject, text_body, html_body, tg_msg, pack_subject, pack_body):
        assert 'Secret Grade A FC' not in output
        assert 'Hidden United' not in output
        assert '2.15' not in output
        assert '\u2014' not in output
        assert '\u2013' not in output

    assert 'Open FC' in text_body
    assert 'Open FC' in html_body
    assert 'Open FC' in tg_msg
    assert 'Open FC' in pack_body
    assert '+9.4%' in text_body
    assert 'https://picklypro.com/pricing' in html_body
    assert 'https://picklypro.com/analysis/2026-12-13-football-open-fc-vs-public-united' in html_body
    assert unsub_url in text_body
    assert unsub_url in html_body
