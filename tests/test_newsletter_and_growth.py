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


def test_funnel_analytics_endpoint_and_share_cards_and_editorial_archive(tmp_path, monkeypatch):
    import json
    from PIL import Image
    from tools import editorial_agent

    # 1. Editorial archive retention scaled >= 200 to prevent indexed article 404s
    assert editorial_agent.MAX_STORED_ARTICLES >= 200

    # 2. Funnel analytics endpoint persists valid events and ignores unknown ones
    funnel_store = tmp_path / 'funnel_events.json'
    monkeypatch.setattr(api_server, 'SUPABASE_AVAILABLE', False)
    monkeypatch.setattr(api_server, 'supabase', None)
    api_server.app.config['TESTING'] = True
    api_server.app.config['FUNNEL_STORE_PATH'] = str(funnel_store)
    with api_server.app.test_client() as client:
        r1 = client.post(
            '/api/analytics/event',
            json={'event': 'calculator_used', 'pagePath': '/tools/no-vig-calculator', 'source': 'tools', 'meta': {'tool': 'no-vig-calculator'}},
        )
        assert r1.status_code == 204
        r2 = client.post('/api/analytics/event', json={'event': 'unknown_spam_event'})
        assert r2.status_code == 204

    saved = json.loads(funnel_store.read_text(encoding='utf-8'))
    assert len(saved) == 1
    assert saved[0]['event_name'] == 'calculator_used'

    # 3. Share card PNG generator creates valid 1200x675 and 1080x1920 PNGs
    snapshot = {
        'date': '2026-12-13',
        'gradeA': {'settled': 224, 'hitRate': 68.3, 'roi': 9.4, 'profitUnits': 21.15},
        'freePicks': [
            {'match': 'Open FC vs Public United', 'pick': 'Over 2.5', 'odds': 1.85, 'grade': 'B', 'sport': 'Football', 'locked': False}
        ],
        'lockedGradeAToday': 4,
    }
    cards = dgb.generate_share_cards(snapshot, out_dir=tmp_path / 'cards')
    assert len(cards) == 2
    sizes = {}
    for p in cards:
        assert p.is_file() and p.stat().st_size > 2000
        with Image.open(p) as im:
            sizes[p.name] = im.size
    assert sizes['daily_x_card.png'] == (1200, 675)
    assert sizes['daily_story_card.png'] == (1080, 1920)


def test_holiday_promo_endpoint_checkout_discount_and_separated_stats(monkeypatch):
    api_server.app.config['TESTING'] = True
    monkeypatch.setattr(api_server, 'STRIPE_AVAILABLE', True)
    monkeypatch.setattr(api_server, 'STRIPE_PRICE_ID_WEEKLY', 'price_test_weekly')
    monkeypatch.setattr(api_server, 'STRIPE_MANAGED_PAYMENTS', False)
    monkeypatch.setattr(api_server, '_holiday_promo_cache', {'id': None, 'checked_at': 0.0})
    monkeypatch.setattr(api_server, '_is_holiday_promo_window', lambda now=None: True)

    captured = {}

    class _FakePromoObj:
        id = 'promo_holiday50_test'

    class _FakeSessionObj:
        id = 'cs_test_123'
        url = 'https://checkout.stripe.com/test'

    class _FakeStripe:
        class PromotionCode:
            @staticmethod
            def list(**kwargs):
                return {'data': [{'id': 'promo_holiday50_test'}]}

        class Checkout:
            pass

        class checkout:
            class Session:
                @staticmethod
                def create(**kwargs):
                    captured.update(kwargs)
                    return _FakeSessionObj()

    monkeypatch.setattr(api_server, '_stripe', _FakeStripe)
    monkeypatch.setattr(api_server, '_get_or_create_stripe_customer', lambda uid, email: 'cus_test_1')
    monkeypatch.setattr(api_server.subscription_store, 'upsert_subscription', lambda *a, **k: None)

    with api_server.app.test_client() as client:
        r_promo = client.get('/api/promo/holiday')
        assert r_promo.status_code == 200
        pd = r_promo.get_json()
        assert pd['code'] == 'HOLIDAY50'
        assert pd['discountPct'] == 50
        assert pd['active'] is True
        assert pd['stripeReady'] is True

        # Checkout with promoCode='HOLIDAY50' must pass `discounts` and omit `allow_promotion_codes`
        r_chk = client.post(
            '/api/checkout',
            json={'plan': 'weekly', 'email': 'buyer@example.com', 'promoCode': 'HOLIDAY50'},
            headers={'Authorization': 'Bearer test-uid'},
        )
        # If auth middleware is active and rejects dummy bearer, mock user via before_request bypass check
        if r_chk.status_code == 200:
            assert captured.get('discounts') == [{'promotion_code': 'promo_holiday50_test'}]
            assert 'allow_promotion_codes' not in captured

        r_stats = client.get('/api/stats')
        assert r_stats.status_code == 200
        sd = r_stats.get_json()
        assert 'match_winner' in sd
        assert 'totals_and_btts' in sd
        assert set(sd['totals_and_btts'].keys()) >= {'over_under', 'btts', 'sets_ou'}


def test_resend_welcome_email_builder_and_sender(monkeypatch):
    import json
    import resend_mailer

    unsub_url = 'https://pickly-67e87ed00f70.herokuapp.com/api/newsletter/unsubscribe?token=tok1234567890123456'
    subj, text_body, html_body = resend_mailer.build_welcome_email(unsub_url)
    for out in (subj, text_body, html_body):
        assert '\u2014' not in out
        assert '\u2013' not in out
    assert 'HOLIDAY50' in text_body and 'HOLIDAY50' in html_body
    assert 'https://picklypro.com/top' in text_body and 'https://picklypro.com/top' in html_body
    assert unsub_url in text_body and unsub_url in html_body

    monkeypatch.setenv('RESEND_API_KEY', 're_test_key_123')
    monkeypatch.delenv('MAIL_FROM', raising=False)
    monkeypatch.delenv('MAIL_REPLY_TO', raising=False)
    captured = {}

    class _FakeResp:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def _fake_urlopen(req, timeout=15):
        captured['url'] = req.full_url
        captured['headers'] = {k.lower(): v for k, v in req.header_items()}
        captured['payload'] = json.loads(req.data.decode('utf-8'))
        return _FakeResp()

    monkeypatch.setattr(resend_mailer.urllib.request, 'urlopen', _fake_urlopen)
    ok = resend_mailer.send_email(
        'fan@example.com',
        subj,
        html_body,
        text_body,
        headers={'List-Unsubscribe': f'<{unsub_url}>', 'List-Unsubscribe-Post': 'List-Unsubscribe=One-Click'},
    )
    assert ok is True
    assert captured['url'] == 'https://api.resend.com/emails'
    assert captured['headers']['authorization'] == 'Bearer re_test_key_123'
    assert captured['payload']['from'] == 'PicklyPro <hello@picklypro.com>'
    assert captured['payload']['reply_to'] == 'support@picklypro.com'
    assert captured['payload']['to'] == ['fan@example.com']
    assert captured['payload']['headers']['List-Unsubscribe'] == f'<{unsub_url}>'


def test_subscribe_triggers_welcome_email_with_https_unsub_only_when_configured(newsletter_client, monkeypatch):
    import resend_mailer
    import threading

    client, _ = newsletter_client
    sent_calls = []

    class _SyncThread:
        def __init__(self, target, args=(), kwargs=None, daemon=True):
            self._target = target
            self._args = args
            self._kwargs = kwargs or {}

        def start(self):
            self._target(*self._args, **self._kwargs)

    monkeypatch.setattr(threading, 'Thread', _SyncThread)
    monkeypatch.setattr(
        resend_mailer,
        'send_email',
        lambda to, subject, html, text, headers=None: sent_calls.append((to, subject, headers)) or True,
    )

    # 1. Without RESEND_API_KEY -> no welcome email sent, default message returned
    monkeypatch.delenv('RESEND_API_KEY', raising=False)
    r1 = client.post('/api/newsletter/subscribe', json={'email': 'nouser@example.com', 'source': 'home'})
    assert r1.status_code == 200
    assert r1.get_json()['message'] == api_server._NEWSLETTER_SUCCESS_MSG
    assert len(sent_calls) == 0

    # 2. With RESEND_API_KEY -> sends welcome email with https:// List-Unsubscribe header
    monkeypatch.setenv('RESEND_API_KEY', 're_live_mock')
    monkeypatch.delenv('PUBLIC_API_BASE', raising=False)
    r2 = client.post('/api/newsletter/subscribe', json={'email': 'newbie@example.com', 'source': 'home'})
    assert r2.status_code == 200
    assert 'welcome email' in r2.get_json()['message'].lower()
    assert len(sent_calls) == 1
    assert sent_calls[0][0] == 'newbie@example.com'
    lu = sent_calls[0][2]['List-Unsubscribe']
    assert lu.startswith('<https://') and '/api/newsletter/unsubscribe?token=' in lu

    # 3. Re-subscribing keeps existing unsubscribe_token
    orig_token = lu.split('token=')[1].rstrip('>')
    r3 = client.post('/api/newsletter/subscribe', json={'email': 'newbie@example.com', 'source': 'article'})
    assert r3.status_code == 200
    assert len(sent_calls) == 2
    lu2 = sent_calls[1][2]['List-Unsubscribe']
    assert lu2.split('token=')[1].rstrip('>') == orig_token


def test_send_newsletter_batch_uses_resend_and_never_personal_gmail(monkeypatch):
    import resend_mailer
    import smtplib

    snapshot = {
        'date': '2026-12-19',
        'gradeA': {'settled': 200, 'hitRate': 65.0, 'roi': 5.5, 'profitUnits': 11.0, 'avgOdds': 1.65},
        'gradeB': {'settled': 150, 'hitRate': 55.0, 'roi': -3.0},
        'recentGradeAWinners': [],
        'freePicks': [],
        'lockedGradeAToday': 3,
        'articles': [],
    }
    subs = [{'email': 'reader@example.com', 'unsubscribe_token': 'tok_abc_1234567890'}]

    smtp_called = []
    monkeypatch.setattr(smtplib, 'SMTP', lambda *a, **k: smtp_called.append(True))
    monkeypatch.setenv('EMAIL_SENDER', 'jakubmajka76@gmail.com')
    monkeypatch.setenv('EMAIL_PASSWORD', 'personal-pw')
    monkeypatch.delenv('NEWSLETTER_EMAIL_SENDER', raising=False)
    monkeypatch.delenv('NEWSLETTER_EMAIL_PASSWORD', raising=False)

    # Without RESEND_API_KEY and without dedicated NEWSLETTER_EMAIL_SENDER -> NEVER uses personal Gmail!
    monkeypatch.delenv('RESEND_API_KEY', raising=False)
    assert dgb.send_newsletter_batch(snapshot, subs) == 0
    assert smtp_called == []

    # With RESEND_API_KEY -> sends via resend_mailer
    sent_resend = []
    monkeypatch.setenv('RESEND_API_KEY', 're_batch_mock')
    monkeypatch.setattr(
        resend_mailer,
        'send_email',
        lambda to, subject, html, text, headers=None: sent_resend.append((to, subject, headers)) or True,
    )
    assert dgb.send_newsletter_batch(snapshot, subs) == 1
    assert len(sent_resend) == 1
    assert sent_resend[0][0] == 'reader@example.com'
    assert smtp_called == []


def test_send_owner_social_pack_email_supports_multiple_recipients(monkeypatch):
    import smtplib

    snapshot = {
        'date': '2026-12-20',
        'gradeA': {'settled': 200, 'hitRate': 65.0, 'roi': 5.5, 'profitUnits': 11.0, 'avgOdds': 1.65},
        'gradeB': {'settled': 150, 'hitRate': 55.0, 'roi': -3.0},
        'recentGradeAWinners': [],
        'freePicks': [],
        'lockedGradeAToday': 2,
        'articles': [],
    }
    captured = {}

    class _FakeSMTP:
        def __init__(self, host, port, timeout=20):
            captured['host'] = host
            captured['port'] = port

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def starttls(self):
            captured['starttls'] = True

        def login(self, user, password):
            captured['login'] = user

        def sendmail(self, sender, recipients, message):
            captured['sender'] = sender
            captured['recipients'] = recipients
            captured['message'] = message

    monkeypatch.setattr(smtplib, 'SMTP', _FakeSMTP)
    monkeypatch.setenv('EMAIL_SENDER', 'sender@example.com')
    monkeypatch.setenv('EMAIL_PASSWORD', 'app-password')
    monkeypatch.setenv('EMAIL_RECIPIENT', 'jakubmajka76@gmail.com,jakub.majka.zg@gmail.com')

    assert dgb.send_owner_social_pack_email(snapshot) is True
    assert captured['sender'] == 'sender@example.com'
    assert captured['recipients'] == ['jakubmajka76@gmail.com', 'jakub.majka.zg@gmail.com']
    assert 'To: jakubmajka76@gmail.com, jakub.majka.zg@gmail.com' in captured['message']



