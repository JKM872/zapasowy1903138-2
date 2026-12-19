"""Unit tests for PicklyPro X (Twitter) Autopilot Publisher (X API v2)."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import x_autoposter as xp  # noqa: E402


def _sample_snapshot():
    return {
        'date': '2026-12-20',
        'gradeA': {
            'settled': 240,
            'hitRate': 66.2,
            'roi': 7.4,
            'profitUnits': 17.8,
            'avgOdds': 1.65,
        },
        'gradeB': {'settled': 180, 'hitRate': 54.0, 'roi': -3.2},
        'recentGradeAWinners': [
            {
                'date': '2026-12-19',
                'sport': 'Hockey',
                'match': 'Winnipeg Jets vs Dallas Stars',
                'pick': 'Winnipeg Jets',
                'odds': 1.88,
                'score': '4-2',
            },
            {
                'date': '2026-12-19',
                'sport': 'Basketball',
                'match': 'Denver Nuggets vs Los Angeles Lakers',
                'pick': 'Denver Nuggets',
                'odds': 1.72,
                'score': '118-109',
            },
        ],
        'freePicks': [
            # Defensively inject a pending Grade A pick to verify stripping
            {
                'date': '2026-12-20',
                'sport': 'Football',
                'match': 'Secret Grade A FC vs Hidden United',
                'pick': 'Secret Grade A FC',
                'odds': 2.15,
                'grade': 'A',
                'locked': False,
            },
            {
                'date': '2026-12-20',
                'sport': 'Football',
                'match': 'Open FC vs Public United',
                'pick': 'Open FC',
                'odds': 1.82,
                'grade': 'B',
                'locked': False,
            },
        ],
        'lockedGradeAToday': 4,
    }


def _assert_cost_and_brand_safe(text: str):
    assert 0 < len(text) <= 280
    assert '\u2014' not in text
    assert '\u2013' not in text
    assert 'http://' not in text.lower()
    assert 'https://' not in text.lower()
    assert '.com' not in text.lower()


def test_oauth1_header_is_deterministic_and_rfc5849_formatted():
    hdr = xp.build_oauth1_header(
        'POST',
        'https://api.x.com/2/tweets',
        'ck_test',
        'cs_test',
        'at_test',
        'as_test',
        nonce='fixednonce123',
        timestamp='1760000000',
    )
    assert hdr.startswith('OAuth ')
    for key in (
        'oauth_consumer_key="ck_test"',
        'oauth_nonce="fixednonce123"',
        'oauth_signature_method="HMAC-SHA1"',
        'oauth_timestamp="1760000000"',
        'oauth_token="at_test"',
        'oauth_version="1.0"',
        'oauth_signature="',
    ):
        assert key in hdr
    hdr2 = xp.build_oauth1_header(
        'POST',
        'https://api.x.com/2/tweets',
        'ck_test',
        'cs_test',
        'at_test',
        'as_test',
        nonce='fixednonce123',
        timestamp='1760000000',
    )
    assert hdr == hdr2


def test_all_three_slots_respect_paywall_dashes_length_and_zero_urls():
    snap = _sample_snapshot()

    m_text, _ = xp.build_morning_post(snap)
    _assert_cost_and_brand_safe(m_text)
    assert 'Secret Grade A FC' not in m_text
    assert 'Hidden United' not in m_text
    assert 'Open FC' in m_text
    assert '+7.4%' in m_text

    mid_art_text, _ = xp.build_midday_post(
        '2026-12-20',
        article={
            'league': 'Premier League',
            'home': 'Arsenal',
            'away': 'Chelsea',
            'tacticalAngle': 'High-pressing goal trend \u2014 read picklypro.com/analysis',
            'keyTakeaways': ['Check https://picklypro.com/top for live Pinnacle movement'],
        },
    )
    _assert_cost_and_brand_safe(mid_art_text)
    assert 'Arsenal vs Chelsea' in mid_art_text

    mid_drop_text, _ = xp.build_midday_post(
        '2026-12-20',
        dropping_event={
            'sport': 'hockey',
            'league': 'NHL',
            'homeTeam': 'Oilers',
            'awayTeam': 'Flames',
            'openOdds': 2.15,
            'currentOdds': 1.82,
            'dropPct': -15.3,
        },
    )
    _assert_cost_and_brand_safe(mid_drop_text)
    assert 'Oilers vs Flames' in mid_drop_text
    assert '15.3%' in mid_drop_text

    e_text, _ = xp.build_evening_post(snap)
    _assert_cost_and_brand_safe(e_text)
    assert 'Winnipeg Jets vs Dallas Stars' in e_text
    assert '+7.4%' in e_text


def test_upload_media_v2_and_post_tweet_v2_payloads(tmp_path, monkeypatch):
    monkeypatch.setenv('X_API_KEY', 'ck')
    monkeypatch.setenv('X_API_SECRET', 'cs')
    monkeypatch.setenv('X_ACCESS_TOKEN', 'at')
    monkeypatch.setenv('X_ACCESS_TOKEN_SECRET', 'as')
    monkeypatch.delenv('X_OAUTH2_ACCESS_TOKEN', raising=False)

    img = tmp_path / 'card.png'
    img.write_bytes(b'\x89PNG\r\n\x1a\n' + b'0' * 128)

    calls = []

    class _FakeResp:
        def __init__(self, status, body):
            self.status_code = status
            self._body = body
            self.content = b'{}'
            self.text = str(body)

        def json(self):
            return self._body

    def _fake_post(url, **kwargs):
        calls.append((url, kwargs))
        if url == xp.MEDIA_UPLOAD_URL:
            return _FakeResp(200, {'data': {'id': '99887766'}})
        return _FakeResp(201, {'data': {'id': '1234567890'}})

    monkeypatch.setattr(xp.requests, 'post', _fake_post)

    media_id = xp.upload_media_v2(img)
    assert media_id == '99887766'
    assert calls[0][0] == 'https://api.x.com/2/media/upload'
    assert calls[0][1]['data'] == {'media_category': 'tweet_image'}
    assert calls[0][1]['headers']['Authorization'].startswith('OAuth ')

    res = xp.post_tweet_v2('Test post https://picklypro.com', media_id=media_id)
    assert res['data']['id'] == '1234567890'
    assert calls[1][0] == 'https://api.x.com/2/tweets'
    assert calls[1][1]['json'] == {'text': 'Test post', 'media': {'media_ids': ['99887766']}}
    assert calls[1][1]['headers']['Authorization'].startswith('OAuth ')


def test_main_exits_zero_without_http_when_unconfigured(monkeypatch, capsys):
    for var in ('X_API_KEY', 'X_API_SECRET', 'X_ACCESS_TOKEN', 'X_ACCESS_TOKEN_SECRET', 'X_OAUTH2_ACCESS_TOKEN'):
        monkeypatch.delenv(var, raising=False)

    monkeypatch.setattr(xp, 'build_post_for_slot', lambda slot, date_str: ('Dry preview text', None))
    monkeypatch.setattr(xp.requests, 'post', lambda *a, **k: pytest.fail('Must not call X API when unconfigured'))

    code = xp.main(['--slot', 'morning'])
    assert code == 0
    out = capsys.readouterr().out
    assert 'not configured' in out.lower()
    assert 'Dry preview text' in out
