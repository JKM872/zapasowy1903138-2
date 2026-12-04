"""Tests for AES-256-GCM Pro Vault, public redaction, anti-scraping & rate limiting."""
from __future__ import annotations

import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import api_security  # noqa: E402
import api_server  # noqa: E402
import top_feed  # noqa: E402
import totals_feed  # noqa: E402
from tools import pro_vault  # noqa: E402


class TestProVaultCrypto:
    def test_roundtrip_aes256_gcm(self):
        payload = {'picks': [{'match': 'Arsenal vs Chelsea', 'grade': 'A', 'odds': 1.95}]}
        blob = pro_vault.encrypt_json(payload, key='super-secret-pickly-key')
        assert 'Arsenal' not in blob
        assert '"AES-256-GCM"' in blob
        decoded = pro_vault.decrypt_json(blob, key='super-secret-pickly-key')
        assert decoded == payload

    def test_wrong_key_and_tamper_rejected(self):
        blob = pro_vault.encrypt_json({'secret': 42}, key='correct-key')
        assert pro_vault.decrypt_json(blob, key='wrong-key') is None
        env = json.loads(blob)
        env['ct'] = env['ct'][:-4] + 'AAAA'
        assert pro_vault.decrypt_json(json.dumps(env), key='correct-key') is None

    def test_graceful_fallback_without_key(self, tmp_path, monkeypatch):
        monkeypatch.delenv('PICKLY_DATA_KEY', raising=False)
        assert not pro_vault.is_vault_active()
        assert not pro_vault.write_vault(tmp_path / 'x.enc', {'a': 1})
        assert pro_vault.read_vault(tmp_path / 'x.enc') is None


class TestRedactionAndFeedIntegration:
    def test_top_redaction_hides_pending_keeps_settled(self):
        picks = [
            {'sport': 'football', 'league': 'PL', 'match': 'A vs B', 'pick': 'A', 'odds': 2.1, 'grade': 'A', 'time': '18:00'},
            {'sport': 'hockey', 'league': 'NHL', 'match': 'C vs D', 'pick': 'C', 'odds': 1.9, 'grade': 'A', 'time': '20:00',
             'result': {'status': 'won', 'score': '3-1'}},
        ]
        pub = pro_vault.redact_top_picks_for_public(picks)
        assert pub[0].get('vaultLocked') is True
        assert 'pick' not in pub[0] and 'match' not in pub[0]
        assert pub[1]['match'] == 'C vs D' and pub[1]['pick'] == 'C'

    def test_top_feed_reads_encrypted_vault(self, tmp_path, monkeypatch):
        monkeypatch.setenv('PICKLY_DATA_KEY', 'test-vault-key-2026')
        res = tmp_path / 'results'
        res.mkdir()
        full = [{'match': 'Real vs Barca', 'pick': 'Real', 'odds': 2.05, 'sport': 'football', 'time': '20:00', 'grade': 'A', 'league': 'LaLiga'}]
        pro_vault.write_vault(res / 'vault' / 'top_2026-12-04.enc', full)
        (res / 'top_2026-12-04.json').write_text(json.dumps(pro_vault.redact_top_picks_for_public(full)), encoding='utf-8')
        sp = tmp_path / 'store.json'
        sp.write_text('{}', encoding='utf-8')
        top_feed._store_cache.update(mtime=None, index={}, path=None)

        pro_view = top_feed.load_top(str(res), str(sp), is_subscriber=True, remote=False)
        assert pro_view['days'][0]['picks'][0]['pick'] == 'Real'
        free_view = top_feed.load_top(str(res), str(sp), is_subscriber=False, remote=False)
        assert free_view['days'][0]['picks'] == [] and free_view['days'][0]['locked'] == 1

    def test_totals_vault_and_free_3row_preview(self, tmp_path, monkeypatch):
        monkeypatch.setenv('PICKLY_DATA_KEY', 'test-vault-key-2026')
        out_dir = tmp_path / 'outputs'
        out_dir.mkdir()
        store = {
            'updatedAt': '2026-12-04T09:00:00Z',
            'record': {'all': {'n': 0, 'won': 0, 'void': 0, 'hitPct': None, 'roiPct': None, 'profitUnits': None, 'avgOdds': None},
                       'bySport': {}, 'byMarket': {}, 'byGrade': {}},
            'days': [{
                'date': '2026-12-04',
                'picks': [
                    {'id': 'a1', 'date': '2026-12-04', 'sport': 'football', 'league': 'PL', 'home': 'Secret1', 'away': 'Secret2',
                     'market': 'over_under', 'line': 2.5, 'side': 'OVER', 'pickLabel': 'OVER 2.5', 'odds': 1.95, 'edgePct': 9.2, 'grade': 'A', 'result': None},
                    {'id': 'b1', 'date': '2026-12-04', 'sport': 'football', 'league': 'PL', 'home': 'TeamH', 'away': 'TeamA',
                     'market': 'over_under', 'line': 2.5, 'side': 'OVER', 'pickLabel': 'OVER 2.5', 'odds': 1.85, 'edgePct': 4.5, 'grade': 'B', 'result': None,
                     'stats': {
                         'homeRecent': [{'i': i} for i in range(10)],
                         'awayRecent': [{'i': i} for i in range(8)],
                         'h2hRecent': [{'i': i} for i in range(5)],
                         'coverage': {'homeHits': 8, 'homeN': 10, 'awayHits': 6, 'awayN': 8, 'h2hHits': 4, 'h2hN': 5, 'combinedHits': 14, 'combinedN': 18},
                     }},
                ],
            }],
        }
        pro_vault.write_vault(out_dir / 'vault' / 'totals_btts.enc', store)
        pub_path = out_dir / 'totals_btts.json'
        pub_path.write_text(json.dumps(pro_vault.redact_totals_store_for_public(store)), encoding='utf-8')
        assert 'Secret1' not in pub_path.read_text(encoding='utf-8')

        free = totals_feed.load_totals(is_subscriber=False, path=pub_path)
        picks_free = free['days'][0]['picks']
        assert picks_free[0]['locked'] is True and 'home' not in picks_free[0]
        assert picks_free[1]['locked'] is False
        assert len(picks_free[1]['stats']['homeRecent']) == 3
        assert picks_free[1]['stats']['coverage']['truncatedForFree'] is True
        assert picks_free[1]['stats']['coverage']['hiddenRowsCount'] == 14

        pro = totals_feed.load_totals(is_subscriber=True, path=pub_path)
        picks_pro = pro['days'][0]['picks']
        assert picks_pro[0]['locked'] is False and picks_pro[0]['home'] == 'Secret1'
        assert len(picks_pro[1]['stats']['homeRecent']) == 10


class TestApiSecurityShield:
    @pytest.fixture
    def sec_client(self, monkeypatch):
        api_security.limiter.reset()
        api_server.app.config['TESTING'] = True
        api_server.app.config['ENABLE_SECURITY_IN_TESTS'] = True
        monkeypatch.setenv('PICKLY_INTERNAL_KEY', 'internal-test-token')
        yield api_server.app.test_client()
        api_server.app.config['ENABLE_SECURITY_IN_TESTS'] = False
        api_security.limiter.reset()

    def test_scraper_user_agent_blocked_on_data_routes(self, sec_client):
        r = sec_client.get('/api/top', headers={'User-Agent': 'python-requests/2.31.0'})
        assert r.status_code == 403
        assert r.get_json()['code'] == 'SCRAPER_BLOCKED'

    def test_browser_user_agent_allowed_with_security_headers(self, sec_client):
        ua = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36'
        r = sec_client.get('/api/totals', headers={'User-Agent': ua})
        assert r.status_code == 200
        assert r.headers['X-Content-Type-Options'] == 'nosniff'
        assert r.headers['X-Frame-Options'] == 'DENY'
        assert 'no-store' in r.headers.get('Cache-Control', '')
        assert 'noindex' in r.headers.get('X-Robots-Tag', '')

    def test_seo_articles_exempt_from_scraper_block(self, sec_client):
        r = sec_client.get('/api/articles', headers={'User-Agent': 'curl/8.4.0'})
        assert r.status_code == 200
        assert 'noindex' not in r.headers.get('X-Robots-Tag', '')

    def test_internal_key_bypasses_scraper_block(self, sec_client):
        r = sec_client.get('/api/totals', headers={'User-Agent': 'curl/8.4.0', 'X-Pickly-Internal-Key': 'internal-test-token'})
        assert r.status_code == 200

    def test_rate_limiter_returns_429(self):
        lim = api_security.SlidingWindowLimiter()
        for _ in range(3):
            ok, _, _ = lim.check_and_record('k', limit=3, window_s=60.0)
            assert ok is True
        ok, rem, retry = lim.check_and_record('k', limit=3, window_s=60.0)
        assert ok is False and rem == 0 and retry >= 1

    def test_pro_account_sharing_blocks_over_5_ips(self):
        lim = api_security.SlidingWindowLimiter()
        for i in range(5):
            assert lim.check_pro_account_sharing('uid-pro-1', f'1.2.3.{i}') is True
        assert lim.check_pro_account_sharing('uid-pro-1', '1.2.3.99') is False
