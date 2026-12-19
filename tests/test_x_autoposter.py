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


def test_post_tweet_v2_supports_reply_to_id(monkeypatch):
    monkeypatch.setenv('X_API_KEY', 'ck')
    monkeypatch.setenv('X_API_SECRET', 'cs')
    monkeypatch.setenv('X_ACCESS_TOKEN', 'at')
    monkeypatch.setenv('X_ACCESS_TOKEN_SECRET', 'as')
    monkeypatch.delenv('X_OAUTH2_ACCESS_TOKEN', raising=False)

    captured = {}

    class _FakeResp:
        status_code = 201
        content = b'{}'
        text = '{}'

        def json(self):
            return {'data': {'id': '222'}}

    def _fake_post(url, **kwargs):
        captured['url'] = url
        captured['json'] = kwargs['json']
        return _FakeResp()

    monkeypatch.setattr(xp.requests, 'post', _fake_post)
    res = xp.post_tweet_v2('Short analytical reply', reply_to_id='111')
    assert res['data']['id'] == '222'
    assert captured['json'] == {
        'text': 'Short analytical reply',
        'reply': {'in_reply_to_tweet_id': '111'},
    }


def test_mention_responder_filters_drafting_and_state(tmp_path, monkeypatch, capsys):
    from tools import x_mention_responder as xmr

    state = {
        'user_id': '999',
        'last_mention_id': '100',
        'replied_tweet_ids': ['101'],
        'replied_conversations': ['conv_done'],
    }
    assert xmr.should_skip_mention({'id': '200', 'author_id': '999', 'text': '@PicklyPro hi'}, '999', state) == (True, 'self_mention')
    assert xmr.should_skip_mention({'id': '101', 'author_id': '1', 'text': '@PicklyPro hi'}, '999', state) == (True, 'already_replied_tweet')
    assert xmr.should_skip_mention({'id': '202', 'author_id': '1', 'conversation_id': 'conv_done', 'text': '@PicklyPro again'}, '999', state) == (True, 'already_replied_conversation')
    assert xmr.should_skip_mention({'id': '203', 'author_id': '1', 'text': 'RT @PicklyPro great pick'}, '999', state) == (True, 'retweet')
    assert xmr.should_skip_mention({'id': '204', 'author_id': '1', 'text': '@PicklyPro stop replying'}, '999', state)[0] is True
    assert xmr.should_skip_mention({'id': '205', 'author_id': '1', 'text': '@PicklyPro free crypto airdrop'}, '999', state)[0] is True
    assert xmr.should_skip_mention({'id': '206', 'author_id': '1', 'conversation_id': 'conv_new', 'text': '@PicklyPro what is your ROI?'}, '999', state) == (False, 'ok')

    # Deterministic fallback strips nothing essential and respects cost/brand rules
    ctx = {
        'date': '2026-12-20',
        'gradeARecord': {'hitRate': 68.7, 'roi': 10.3, 'profitUnits': 21.72, 'settled': 211},
        'matchingArticles': [],
        'matchingPublicPicks': [],
        'matchingDrops': [],
    }
    monkeypatch.setattr('tools.gemini_manager.all_gemini_keys', lambda: [])
    rep_en = xmr.draft_reply('@PicklyPro what is your Grade A ROI?', ctx)
    _assert_cost_and_brand_safe(rep_en)
    assert '+10.3%' in rep_en

    # Gemini output with injected URL + em-dash gets strictly sanitized
    monkeypatch.setattr('tools.gemini_manager.all_gemini_keys', lambda: ['k1'])
    monkeypatch.setattr(
        'tools.gemini_manager.generate_text',
        lambda *a, **k: ('Check https://picklypro.com/top \u2014 Grade A ROI is +10.3%!', 'gemini', []),
    )
    rep_ai = xmr.draft_reply('@PicklyPro stats?', ctx)
    _assert_cost_and_brand_safe(rep_ai)
    assert '+10.3%' in rep_ai

    # End-to-end mocked process_mentions updates state and enforces 1 reply per conversation
    state_file = tmp_path / 'x_mentions_state.json'
    state_file.write_text('{"user_id": "999", "last_mention_id": "100", "replied_tweet_ids": [], "replied_conversations": []}', encoding='utf-8')
    monkeypatch.setattr(
        xmr,
        'fetch_new_mentions',
        lambda uid, since_id=None, max_results=10: [
            {'id': '105', 'author_id': '2', 'conversation_id': 'c1', 'text': '@PicklyPro stats please'},
            {'id': '106', 'author_id': '2', 'conversation_id': 'c1', 'text': '@PicklyPro follow-up in same thread'},
        ],
    )
    monkeypatch.setattr(xmr, 'gather_public_context', lambda text, d: ctx)
    posted = []
    monkeypatch.setattr(
        xp,
        'post_tweet_v2',
        lambda text, media_id=None, reply_to_id=None: posted.append((text, reply_to_id)) or {'data': {'id': '900'}},
    )
    count = xmr.process_mentions(date_str='2026-12-20', state_path=state_file, dry_run=False)
    assert count == 1
    assert len(posted) == 1 and posted[0][1] == '105'
    saved = xmr.load_state(state_file)
    assert saved['last_mention_id'] == '106'
    assert '105' in saved['replied_tweet_ids']
    assert 'c1' in saved['replied_conversations']

    # Unconfigured main exits 0 without HTTP calls
    for var in ('X_API_KEY', 'X_API_SECRET', 'X_ACCESS_TOKEN', 'X_ACCESS_TOKEN_SECRET', 'X_OAUTH2_ACCESS_TOKEN'):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr(xmr.requests, 'get', lambda *a, **k: pytest.fail('Must not call X API when unconfigured'))
    assert xmr.main([]) == 0
    assert 'not configured' in capsys.readouterr().out.lower()
