"""Unit tests for PicklyPro VIP Monthly ($39.99/mo) & Authenticated VIP MCP + OAuth 2.1."""
from __future__ import annotations

import base64
import hashlib
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import api_server
import api_security
import subscription_store
import vip_mcp


def _pkce_pair(verifier: str = 'test-verifier-0123456789abcdef0123456789abcdef') -> tuple[str, str]:
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode('ascii')).digest()).rstrip(b'=').decode('ascii')
    return verifier, challenge


@pytest.fixture(autouse=True)
def _clean_state(monkeypatch):
    subscription_store.clear_cache()
    vip_mcp.reset_memory_state()
    api_security.limiter.reset()
    api_server._vip_price_cache.update(id=None, checked_at=0.0)
    monkeypatch.setattr(api_server, 'SUPABASE_AVAILABLE', False)
    monkeypatch.setattr(api_server, 'supabase', None)
    monkeypatch.setattr(api_server, 'STRIPE_AVAILABLE', True)
    monkeypatch.setenv('VIP_OWNER_EMAILS', 'owner@picklypro.com')
    monkeypatch.setenv('STRIPE_PRICE_ID_VIP', 'price_vip_3999')
    yield
    subscription_store.clear_cache()
    vip_mcp.reset_memory_state()
    api_server._vip_price_cache.update(id=None, checked_at=0.0)


@pytest.fixture
def client():
    api_server.app.config['TESTING'] = True
    with api_server.app.test_client() as c:
        yield c


def _auth_as(monkeypatch, uid: str, email: str):
    """Monkeypatch auth_middleware to authenticate requests as (uid, email)."""
    import auth_middleware

    def _fake_decode(token: str):
        return {'sub': uid, 'email': email}

    monkeypatch.setattr(auth_middleware, 'auth_is_configured', lambda: True)
    monkeypatch.setattr(auth_middleware, '_decode_token', _fake_decode)


class TestVipEntitlements:
    def test_is_vip_subscription_distinguishes_vip_from_standard_pro(self):
        future = (datetime.now(timezone.utc) + timedelta(days=20)).isoformat()
        past = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()

        assert subscription_store.is_vip_subscription({'status': 'active', 'plan': 'vip', 'current_period_end': future}) is True
        assert subscription_store.is_vip_subscription({'status': 'active', 'plan': 'monthly', 'current_period_end': future}) is False
        assert subscription_store.is_vip_subscription({'status': 'active', 'plan': 'quarterly', 'current_period_end': future}) is False
        assert subscription_store.is_vip_subscription({'status': 'active', 'plan': 'weekly', 'current_period_end': future}) is False
        assert subscription_store.is_vip_subscription({'status': 'canceled', 'plan': 'vip', 'current_period_end': future}) is False
        assert subscription_store.is_vip_subscription({'status': 'past_due', 'plan': 'vip', 'current_period_end': future}) is False
        assert subscription_store.is_vip_subscription({'status': 'active', 'plan': 'vip', 'current_period_end': past}) is False
        assert subscription_store.is_vip_subscription(
            {'status': 'active', 'stripe_price_id': 'price_vip_3999', 'current_period_end': future},
            vip_price_ids={'price_vip_3999'},
        ) is True


class TestVipMcpSecurityAndTools:
    def test_unauthenticated_mcp_vip_returns_401_with_rfc9728_header(self, client):
        resp = client.post('/mcp/vip', json={'jsonrpc': '2.0', 'id': 1, 'method': 'initialize'})
        assert resp.status_code == 401
        www = resp.headers.get('WWW-Authenticate') or ''
        assert 'Bearer' in www
        assert 'oauth-protected-resource/mcp/vip' in www

    def test_standard_pro_and_expired_vip_blocked_with_403(self, client, monkeypatch):
        future = (datetime.now(timezone.utc) + timedelta(days=15)).isoformat()
        # User starts as active VIP -> creates API key
        subscription_store.upsert_subscription('u_vip', status='active', plan='vip', current_period_end=future)
        _auth_as(monkeypatch, 'u_vip', 'vip@example.com')
        k_resp = client.post('/api/vip-mcp/keys', headers={'Authorization': 'Bearer fb_tok'}, json={'label': 'Test'})
        assert k_resp.status_code == 201
        raw_key = k_resp.get_json()['token']
        assert raw_key.startswith('pp_vip_')

        # Active VIP works
        init = client.post(
            '/mcp/vip',
            headers={'Authorization': f'Bearer {raw_key}', 'User-Agent': 'Google-Gemini/1.0'},
            json={'jsonrpc': '2.0', 'id': 1, 'method': 'initialize'},
        )
        assert init.status_code == 200
        assert init.get_json()['result']['serverInfo']['name'] == 'picklypro-vip'

        # Now user downgrades to Pro Monthly -> immediately blocked with 403
        subscription_store.upsert_subscription('u_vip', status='active', plan='monthly', current_period_end=future)
        blocked_pro = client.post(
            '/mcp/vip',
            headers={'Authorization': f'Bearer {raw_key}'},
            json={'jsonrpc': '2.0', 'id': 2, 'method': 'tools/list'},
        )
        assert blocked_pro.status_code == 403
        assert blocked_pro.get_json()['error'] == 'VIP_SUBSCRIPTION_REQUIRED'

        # Now user subscription is canceled/past_due -> still blocked with 403
        subscription_store.upsert_subscription('u_vip', status='canceled', plan='vip', current_period_end=future)
        blocked_cancel = client.post(
            '/mcp/vip',
            headers={'Authorization': f'Bearer {raw_key}'},
            json={'jsonrpc': '2.0', 'id': 3, 'method': 'tools/call', 'params': {'name': 'get_vip_grade_a_slate', 'arguments': {}}},
        )
        assert blocked_cancel.status_code == 403

    def test_owner_access_tools_list_and_revoke_all(self, client, monkeypatch):
        _auth_as(monkeypatch, 'owner_uid', 'owner@picklypro.com')
        st = client.get('/api/subscription/status', headers={'Authorization': 'Bearer fb_owner'})
        assert st.status_code == 200
        body = st.get_json()
        assert body['isOwner'] is True and body['isVip'] is True and body['mcpAccess'] is True

        k_resp = client.post('/api/vip-mcp/keys', headers={'Authorization': 'Bearer fb_owner'}, json={})
        assert k_resp.status_code == 201
        raw_key = k_resp.get_json()['token']

        # tools/list returns all 8 VIP tools even with non-browser UA (httpx)
        tlist = client.post(
            '/mcp/vip',
            headers={'Authorization': f'Bearer {raw_key}', 'User-Agent': 'httpx/0.27.0'},
            json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/list'},
        )
        assert tlist.status_code == 200
        tools = tlist.get_json()['result']['tools']
        names = {t['name'] for t in tools}
        assert len(tools) == 8
        assert {
            'get_vip_grade_a_slate',
            'search_today_matches',
            'get_match_deep_dive',
            'get_vip_totals_btts',
            'get_vip_dropping_odds_and_consensus',
            'get_daily_coupons_and_fortress',
            'get_lineups_and_editorial_briefings',
            'get_verified_roi_guide',
        } == names

        # Calling get_verified_roi_guide returns structured VIP summary
        roi_call = client.post(
            '/mcp/vip',
            headers={'Authorization': f'Bearer {raw_key}'},
            json={'jsonrpc': '2.0', 'id': 2, 'method': 'tools/call', 'params': {'name': 'get_verified_roi_guide', 'arguments': {}}},
        )
        assert roi_call.status_code == 200
        res = roi_call.get_json()['result']
        assert res['isError'] is False
        assert res['structuredContent']['tier'] == 'VIP_UNLOCKED'

        # Revoke all tokens -> immediate 401
        rev = client.delete('/api/vip-mcp/keys', headers={'Authorization': 'Bearer fb_owner'})
        assert rev.status_code == 200
        after_rev = client.post(
            '/mcp/vip',
            headers={'Authorization': f'Bearer {raw_key}'},
            json={'jsonrpc': '2.0', 'id': 3, 'method': 'ping'},
        )
        assert after_rev.status_code == 401

    def test_oauth_21_pkce_full_flow_and_expiration_on_refresh(self, client, monkeypatch):
        # 1. Discovery endpoints
        pr = client.get('/.well-known/oauth-protected-resource/mcp/vip')
        assert pr.status_code == 200
        assert pr.get_json()['resource'] == 'https://picklypro.com/mcp/vip'

        as_meta = client.get('/.well-known/oauth-authorization-server')
        assert as_meta.status_code == 200
        assert as_meta.get_json()['token_endpoint'] == 'https://picklypro.com/oauth/token'

        # 2. Dynamic Client Registration
        reg = client.post('/oauth/register', json={
            'client_name': 'Gemini Web',
            'redirect_uris': ['https://gemini.google.com/oauth/callback'],
        })
        assert reg.status_code == 201
        client_id = reg.get_json()['client_id']

        # 3. User approves consent as active VIP
        future = (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
        subscription_store.upsert_subscription('u_oauth', status='active', plan='vip', current_period_end=future)
        _auth_as(monkeypatch, 'u_oauth', 'oauth_vip@example.com')
        verifier, challenge = _pkce_pair()

        appr = client.post(
            '/api/vip-mcp/oauth/approve',
            headers={'Authorization': 'Bearer fb_oauth'},
            json={
                'client_id': client_id,
                'redirect_uri': 'https://gemini.google.com/oauth/callback',
                'code_challenge': challenge,
                'code_challenge_method': 'S256',
                'state': 'xyz123',
            },
        )
        assert appr.status_code == 200
        qs = parse_qs(urlparse(appr.get_json()['redirectUrl']).query)
        code = qs['code'][0]
        assert qs['state'][0] == 'xyz123'

        # 4. Bad PKCE verifier rejected
        bad = client.post('/oauth/token', json={
            'grant_type': 'authorization_code',
            'code': code,
            'redirect_uri': 'https://gemini.google.com/oauth/callback',
            'client_id': client_id,
            'code_verifier': 'wrong-verifier',
        })
        assert bad.status_code == 400

        # 5. Valid PKCE verifier returns access + refresh token
        tok_resp = client.post('/oauth/token', json={
            'grant_type': 'authorization_code',
            'code': code,
            'redirect_uri': 'https://gemini.google.com/oauth/callback',
            'client_id': client_id,
            'code_verifier': verifier,
        })
        assert tok_resp.status_code == 200
        toks = tok_resp.get_json()
        access_tok = toks['access_token']
        refresh_tok = toks['refresh_token']

        # 6. Access token works on /mcp/vip
        ping = client.post('/mcp/vip', headers={'Authorization': f'Bearer {access_tok}'}, json={'jsonrpc': '2.0', 'id': 1, 'method': 'ping'})
        assert ping.status_code == 200

        # 7. VIP expires -> refresh fails with 403 and access fails with 403
        subscription_store.upsert_subscription('u_oauth', status='past_due', plan='vip', current_period_end=future)
        ref_fail = client.post('/oauth/token', json={'grant_type': 'refresh_token', 'refresh_token': refresh_tok})
        assert ref_fail.status_code == 403
        ping_fail = client.post('/mcp/vip', headers={'Authorization': f'Bearer {access_tok}'}, json={'jsonrpc': '2.0', 'id': 2, 'method': 'ping'})
        assert ping_fail.status_code == 403

    def test_rate_limit_blocks_excessive_vip_calls(self, client, monkeypatch):
        future = (datetime.now(timezone.utc) + timedelta(days=10)).isoformat()
        subscription_store.upsert_subscription('u_rl', status='active', plan='vip', current_period_end=future)
        _auth_as(monkeypatch, 'u_rl', 'rl@example.com')
        monkeypatch.setattr(vip_mcp, 'VIP_HOUR_LIMIT', 2)
        raw_key = client.post('/api/vip-mcp/keys', headers={'Authorization': 'Bearer fb_rl'}, json={}).get_json()['token']

        assert client.post('/mcp/vip', headers={'Authorization': f'Bearer {raw_key}'}, json={'jsonrpc': '2.0', 'id': 1, 'method': 'ping'}).status_code == 200
        assert client.post('/mcp/vip', headers={'Authorization': f'Bearer {raw_key}'}, json={'jsonrpc': '2.0', 'id': 2, 'method': 'ping'}).status_code == 200
        r3 = client.post('/mcp/vip', headers={'Authorization': f'Bearer {raw_key}'}, json={'jsonrpc': '2.0', 'id': 3, 'method': 'ping'})
        assert r3.status_code == 429

    def test_checkout_supports_vip_plan_with_holiday50(self, client, monkeypatch):
        _auth_as(monkeypatch, 'u_chk', 'buyer@example.com')
        captured = {}

        class _FakeStripe:
            class Customer:
                @staticmethod
                def create(**kw):
                    return type('C', (), {'id': 'cus_vip_1'})()
                @staticmethod
                def list(**kw):
                    return {'data': []}
            class Subscription:
                @staticmethod
                def list(**kw):
                    return {'data': []}
            class PromotionCode:
                @staticmethod
                def list(**kw):
                    return {'data': [{'id': 'promo_holiday50'}]}
            class checkout:
                class Session:
                    @staticmethod
                    def create(**kw):
                        captured.update(kw)
                        return type('S', (), {'id': 'cs_vip_1', 'url': 'https://checkout.stripe.com/vip'})()

        monkeypatch.setattr(api_server, '_stripe', _FakeStripe)
        monkeypatch.setattr(api_server, 'STRIPE_AVAILABLE', True)
        monkeypatch.setattr(api_server, '_ensure_holiday_promo_code', lambda: 'promo_holiday50')
        resp = client.post(
            '/api/checkout',
            headers={'Authorization': 'Bearer fb_chk'},
            json={'plan': 'vip', 'promoCode': 'HOLIDAY50'},
        )
        assert resp.status_code == 200
        assert resp.get_json()['url'] == 'https://checkout.stripe.com/vip'
        assert captured['line_items'][0]['price'] == 'price_vip_3999'
        assert captured['subscription_data']['metadata']['plan'] == 'vip'
        assert captured['discounts'] == [{'promotion_code': 'promo_holiday50'}]
        assert 'allow_promotion_codes' not in captured

    def test_all_new_and_fixed_vip_tools_execute_without_errors(self, client, monkeypatch, tmp_path):
        import dropping_odds_feed
        import fan_feed
        import top_feed
        import articles_feed

        _auth_as(monkeypatch, 'owner_uid', 'owner@picklypro.com')
        raw_key = client.post('/api/vip-mcp/keys', headers={'Authorization': 'Bearer fb_owner'}, json={}).get_json()['token']
        today = datetime.now(timezone.utc).date().isoformat()

        # Prepare local temp results files to avoid remote GitHub dependency during unit test
        coupons_dir = tmp_path / 'coupons'
        coupons_dir.mkdir()
        (coupons_dir / f'coupons_{today}.json').write_text(json.dumps({
            'date': today,
            'generated': f'{today}T10:00:00+00:00',
            'form_rule': '>=4/5 vs <=1/5',
            'coupons': {
                'AKO3': {'legs': [{'sport': 'football', 'home': 'Arsenal', 'away': 'Chelsea', 'pick': '1'}], 'total_odds': 4.2, 'size': 3},
                'AKO7': {'legs': [], 'total_odds': 12.0, 'size': 7},
                'AKO_WSZYSTKIE': {'legs': [{'x': 1}] * 50, 'total_odds': 999.0, 'size': 50},
            },
        }), encoding='utf-8')
        (tmp_path / f'twierdza_{today}.json').write_text(json.dumps([
            {'sport': 'football', 'match': 'Arsenal vs Chelsea', 'pick': 'Arsenal', 'odds': 1.75, 'grade': 'A'},
        ]), encoding='utf-8')
        (tmp_path / f'ai_analyst_{today}.json').write_text(json.dumps([
            {'sport': 'football', 'match': 'Arsenal vs Chelsea', 'pick': 'Arsenal', 'verdict': 'GRAJ', 'confidence': 5, 'decisionManager': {'approveProb': 0.88}},
            {'sport': 'football', 'match': 'Bad vs Team', 'pick': 'Bad', 'verdict': 'OBSERWUJ', 'confidence': 2, 'decisionManager': {'approveProb': 0.2}},
        ]), encoding='utf-8')
        (tmp_path / f'availability_{today}.json').write_text(json.dumps({
            'football|Arsenal|Chelsea': {'sport': 'football', 'board': 'warn', 'confirmed': True, 'netStars': -1, 'aiSummary': 'Striker questionable'},
        }), encoding='utf-8')
        (tmp_path / f'key_players_{today}.json').write_text(json.dumps({
            'football|1': {'team': 'Arsenal', 'players': ['Saka']},
        }), encoding='utf-8')
        monkeypatch.setattr(top_feed, 'RESULTS_DIR', str(tmp_path))
        monkeypatch.setattr(top_feed, '_remote_auto', lambda _d: False)

        # Match loader regression (previously crashed with TypeError: normalize_match() takes 1 positional arg)
        match_file = tmp_path / f'matches_{today}_football.json'
        match_file.write_text(json.dumps({
            'matches': [{
                'homeTeam': 'Arsenal',
                'awayTeam': 'Chelsea',
                'time': '19:30',
                'league': 'Premier League',
                'odds': {'home': 1.75, 'draw': 3.6, 'away': 4.4},
                'predictionGrade': 'A',
                'qualifies': True,
                'scoring': {'pick': '1', 'prob': 62.0},
            }]
        }), encoding='utf-8')
        monkeypatch.setattr(api_server, 'RESULTS_DIR', str(tmp_path))
        loaded = api_server._load_vip_matches_for_date(today)
        assert len(loaded) == 1
        assert loaded[0]['homeTeam'] == 'Arsenal'
        assert loaded[0]['sport'] == 'football'

        # Mock dropping_odds_feed (verify exact signature without is_subscriber kwarg!) & fan_feed
        def _fake_dropping(date=None, sport=None):
            return {
                'date': date or today,
                'events': [{
                    'sport': sport or 'football',
                    'homeTeam': 'Arsenal',
                    'awayTeam': 'Chelsea',
                    'league': 'Premier League',
                    'dropPct': -14.2,
                    'outcome': '1',
                }],
                'model': {'settled': 120},
            }

        def _fake_fan(is_subscriber=False, sport=None, date=None, public_open=False):
            assert is_subscriber is True
            return {
                'days': [{'date': today, 'sports': {'football': {'picks': [{'match': 'Arsenal vs Chelsea', 'fanPct': 78, 'votes': 210}]}}}],
                'record': {'all': {'n': 100, 'roiPct': 1.2}},
            }

        def _fake_articles(*, is_subscriber=False, sport=None, query=None, limit=24):
            assert is_subscriber is True
            return {'articles': [{'slug': 'arsenal-vs-chelsea', 'home': 'Arsenal', 'away': 'Chelsea', 'headline': 'Arsenal Preview', 'deck': 'Deck'}]}

        monkeypatch.setattr(dropping_odds_feed, 'load_dropping_odds', _fake_dropping)
        monkeypatch.setattr(fan_feed, 'load_fan', _fake_fan)
        monkeypatch.setattr(articles_feed, 'load_articles', _fake_articles)

        def _call(tool_name: str, arguments: dict):
            r = client.post(
                '/mcp/vip',
                headers={'Authorization': f'Bearer {raw_key}'},
                json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': tool_name, 'arguments': arguments}},
            )
            assert r.status_code == 200
            res = r.get_json()['result']
            assert res['isError'] is False, res
            return res['structuredContent']

        # search_today_matches (grade D/all + only_qualifying)
        sm = _call('search_today_matches', {'date': today, 'grade': 'all', 'only_qualifying': True, 'limit': 10})
        assert sm['count'] == 1
        assert sm['matches'][0]['match'] == 'Arsenal vs Chelsea'
        assert sm['matches'][0]['qualifies'] is True

        # get_vip_dropping_odds_and_consensus (real dropping_odds_feed + fan_feed signatures)
        dc = _call('get_vip_dropping_odds_and_consensus', {'date': today, 'min_drop_pct': 10})
        assert dc['smartMoneyDropsCount'] == 1
        assert dc['fanFavouritesCount'] == 1
        assert dc['fanFavouritesRecord'] == {'all': {'n': 100, 'roiPct': 1.2}}

        # get_daily_coupons_and_fortress (AKO3/AKO7 summary + Twierdza + AI Analyst GRAJ filter)
        cf = _call('get_daily_coupons_and_fortress', {'date': today, 'ai_verdict': 'GRAJ'})
        assert cf['coupons']['available'] is True
        assert cf['coupons']['akoAllCount'] == 50
        assert cf['fortressCount'] == 1
        assert cf['aiAnalystCount'] == 1
        assert cf['aiAnalystShortlist'][0]['verdict'] == 'GRAJ'

        # get_lineups_and_editorial_briefings
        lb = _call('get_lineups_and_editorial_briefings', {'date': today, 'team': 'Arsenal', 'limit': 5})
        assert len(lb['lineupsSnapshot']['availabilityAlerts']) == 1
        assert lb['editorialBriefingsCount'] == 1

        # get_match_deep_dive combines all feeds
        dd = _call('get_match_deep_dive', {'match_query': 'Arsenal vs Chelsea', 'date': today})
        assert len(dd['matchWinnerBoard']) == 1
        assert len(dd['droppingOdds']) == 1
        assert len(dd['fanFavourites']) == 1
        assert len(dd['aiAnalystVerdicts']) == 1
        assert len(dd['fortressEntries']) == 1
        assert len(dd['editorialBriefings']) == 1
        assert 'keyPlayers' in dd['lineupsAndInjuries']

        # get_verified_roi_guide includes fanFavouritesRecord and droppingOddsModel
        rg = _call('get_verified_roi_guide', {})
        assert rg['fanFavouritesRecord'] == {'all': {'n': 100, 'roiPct': 1.2}}
        assert rg['droppingOddsModel'] == {'settled': 120}


class TestVipStripeProvisioning:
    def test_ensure_vip_price_creates_with_tax_code_and_inclusive_behavior(self, monkeypatch):
        monkeypatch.delenv('STRIPE_PRICE_ID_VIP', raising=False)
        monkeypatch.setattr(api_server, 'STRIPE_PRICE_ID_VIP', '')
        api_server._vip_price_cache.update(id=None, checked_at=0.0)

        created_product = {}
        created_price = {}

        class _FakeStripe:
            class Product:
                @staticmethod
                def create(**kw):
                    created_product.update(kw)
                    return type('P', (), {'id': 'prod_vip_new'})()

            class Price:
                @staticmethod
                def list(**kw):
                    return {'data': []}

                @staticmethod
                def create(**kw):
                    created_price.update(kw)
                    return type('Pr', (), {'id': 'price_vip_new'})()

        monkeypatch.setattr(api_server, '_stripe', _FakeStripe)
        monkeypatch.setattr(api_server, 'STRIPE_AVAILABLE', True)

        pid = api_server._ensure_vip_price_id()
        assert pid == 'price_vip_new'
        assert created_product['tax_code'] == 'txcd_10103100'
        assert created_price['tax_behavior'] == 'inclusive'
        assert created_price['lookup_key'] == api_server.VIP_PRICE_LOOKUP_KEY

    def test_ensure_vip_price_repairs_existing_missing_tax_code_and_unspecified_behavior(self, monkeypatch):
        monkeypatch.delenv('STRIPE_PRICE_ID_VIP', raising=False)
        monkeypatch.setattr(api_server, 'STRIPE_PRICE_ID_VIP', '')
        api_server._vip_price_cache.update(id=None, checked_at=0.0)

        product_modifies = []
        price_modifies = []
        created_prices = []

        class _FakeStripe:
            class Product:
                @staticmethod
                def modify(prod_id, **kw):
                    product_modifies.append((prod_id, kw))
                    return {'id': prod_id, **kw}

            class Price:
                @staticmethod
                def list(**kw):
                    return {
                        'data': [{
                            'id': 'price_old_unspec',
                            'tax_behavior': 'unspecified',
                            'product': {'id': 'prod_vip_old', 'tax_code': None},
                        }]
                    }

                @staticmethod
                def modify(price_id, **kw):
                    price_modifies.append((price_id, kw))
                    if 'tax_behavior' in kw:
                        raise ValueError('tax_behavior cannot be updated on existing price')
                    return {'id': price_id, **kw}

                @staticmethod
                def create(**kw):
                    created_prices.append(kw)
                    return {'id': 'price_vip_inclusive'}

        monkeypatch.setattr(api_server, '_stripe', _FakeStripe)
        monkeypatch.setattr(api_server, 'STRIPE_AVAILABLE', True)

        pid = api_server._ensure_vip_price_id()
        assert pid == 'price_vip_inclusive'
        assert product_modifies == [('prod_vip_old', {'tax_code': 'txcd_10103100'})]
        assert len(created_prices) == 1
        assert created_prices[0]['tax_behavior'] == 'inclusive'
        assert created_prices[0]['transfer_lookup_key'] is True
        assert ('price_old_unspec', {'active': False}) in price_modifies
