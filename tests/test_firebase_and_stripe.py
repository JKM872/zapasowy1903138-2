"""
Unit tests for Firebase RS256 ID token verification and Stripe subscription flow.
Runs 100% offline using ephemeral RSA keypairs + self-signed X.509 certificates
and mocked Stripe SDK responses.
"""
from __future__ import annotations

import datetime
import importlib
import os
import sys
import time
from types import SimpleNamespace

import jwt as pyjwt
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from flask import Flask, jsonify, request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


def _generate_cert_and_key():
    """Return (private_key_pem, cert_pem_str) for signing test Firebase JWTs."""
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'firebase-test')])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(minutes=5))
        .not_valid_after(now + datetime.timedelta(days=1))
        .sign(key, hashes.SHA256())
    )
    priv_pem = key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    cert_pem = cert.public_bytes(serialization.Encoding.PEM).decode('utf-8')
    return priv_pem, cert_pem


def _sign_firebase_token(
    priv_pem: bytes,
    *,
    kid: str = 'key-1',
    project_id: str = 'signalsniper-85bf0',
    sub: str = 'fbUid_abc123XYZ789',
    email: str = 'pro@pickly.app',
    exp_offset: int = 3600,
    aud: str | None = None,
    iss: str | None = None,
) -> str:
    now = int(time.time())
    payload = {
        'sub': sub,
        'user_id': sub,
        'email': email,
        'email_verified': True,
        'aud': aud if aud is not None else project_id,
        'iss': iss if iss is not None else f'https://securetoken.google.com/{project_id}',
        'iat': now,
        'exp': now + exp_offset,
    }
    return pyjwt.encode(payload, priv_pem, algorithm='RS256', headers={'kid': kid})


@pytest.fixture(scope='module')
def rsa_keys():
    k1, c1 = _generate_cert_and_key()
    k2, c2 = _generate_cert_and_key()
    return {'k1': k1, 'c1': c1, 'k2': k2, 'c2': c2}


@pytest.fixture()
def fb_auth_mod(monkeypatch, rsa_keys):
    for var in ('SUPABASE_JWT_SECRET', 'SUPABASE_URL', 'SUPABASE_KEY',
                'SUPABASE_ANON_KEY', 'SUPABASE_SERVICE_ROLE_KEY', 'ALLOW_INSECURE_AUTH'):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv('FIREBASE_PROJECT_ID', 'signalsniper-85bf0')
    monkeypatch.setenv('PORT', '8000')

    import auth_middleware
    importlib.reload(auth_middleware)
    auth_middleware._cache.clear()
    auth_middleware._fb_certs.clear()
    auth_middleware._fb_certs_exp = 0.0

    monkeypatch.setattr(
        auth_middleware,
        '_fetch_firebase_certs',
        lambda: ({'key-1': rsa_keys['c1']}, 3600),
    )
    yield auth_middleware
    monkeypatch.delenv('FIREBASE_PROJECT_ID', raising=False)
    importlib.reload(auth_middleware)


class TestFirebaseAuthMiddleware:
    def test_auth_is_configured_with_firebase_only(self, fb_auth_mod):
        assert fb_auth_mod.auth_is_configured() is True

    def test_valid_firebase_token_sets_uid_and_email(self, fb_auth_mod, rsa_keys):
        app = Flask(__name__)

        @app.route('/me')
        @fb_auth_mod.require_auth
        def me():
            return jsonify({'user_id': request.user_id, 'email': request.user_email})

        token = _sign_firebase_token(rsa_keys['k1'])
        resp = app.test_client().get('/me', headers={'Authorization': f'Bearer {token}'})
        assert resp.status_code == 200
        data = resp.get_json()
        assert data['user_id'] == 'fbUid_abc123XYZ789'
        assert data['email'] == 'pro@pickly.app'

    def test_wrong_audience_rejected(self, fb_auth_mod, rsa_keys):
        token = _sign_firebase_token(rsa_keys['k1'], aud='wrong-project')
        assert fb_auth_mod._decode_token(token) is None

    def test_wrong_issuer_rejected(self, fb_auth_mod, rsa_keys):
        token = _sign_firebase_token(rsa_keys['k1'], iss='https://evil.example/signalsniper-85bf0')
        assert fb_auth_mod._decode_token(token) is None

    def test_expired_firebase_token_rejected(self, fb_auth_mod, rsa_keys):
        token = _sign_firebase_token(rsa_keys['k1'], exp_offset=-120)
        assert fb_auth_mod._decode_token(token) is None

    def test_forged_signature_rejected(self, fb_auth_mod, rsa_keys):
        # Signed with k2 while cert map only has c1 under key-1
        token = _sign_firebase_token(rsa_keys['k2'], kid='key-1')
        assert fb_auth_mod._decode_token(token) is None

    def test_key_rotation_triggers_single_refresh(self, fb_auth_mod, rsa_keys, monkeypatch):
        fetches = {'count': 0}

        def rotating_fetch():
            fetches['count'] += 1
            if fetches['count'] == 1:
                return {'key-1': rsa_keys['c1']}, 3600
            return {'key-1': rsa_keys['c1'], 'key-2': rsa_keys['c2']}, 3600

        monkeypatch.setattr(fb_auth_mod, '_fetch_firebase_certs', rotating_fetch)

        # Prime cache with key-1
        t1 = _sign_firebase_token(rsa_keys['k1'], kid='key-1')
        assert fb_auth_mod._decode_token(t1)['sub'] == 'fbUid_abc123XYZ789'
        assert fetches['count'] == 1

        # Token signed with rotated key-2 triggers refresh and succeeds
        t2 = _sign_firebase_token(rsa_keys['k2'], kid='key-2')
        assert fb_auth_mod._decode_token(t2)['sub'] == 'fbUid_abc123XYZ789'
        assert fetches['count'] == 2


class TestStripeWithFirebaseUid:
    def test_checkout_webhook_status_and_portal_without_supabase(self, monkeypatch, rsa_keys):
        for var in ('SUPABASE_URL', 'SUPABASE_KEY', 'SUPABASE_JWT_SECRET'):
            monkeypatch.delenv(var, raising=False)
        monkeypatch.setenv('FIREBASE_PROJECT_ID', 'signalsniper-85bf0')
        monkeypatch.setenv('STRIPE_SECRET_KEY', 'sk_test_fake')
        monkeypatch.setenv('STRIPE_PRICE_ID', 'price_test_weekly')
        monkeypatch.setenv('STRIPE_WEBHOOK_SECRET', 'whsec_test')
        monkeypatch.setenv('FRONTEND_URL', 'https://pickly-dashboard.vercel.app')

        import auth_middleware
        importlib.reload(auth_middleware)
        auth_middleware._fb_certs.clear()
        auth_middleware._fb_certs_exp = 0.0
        monkeypatch.setattr(
            auth_middleware,
            '_fetch_firebase_certs',
            lambda: ({'key-1': rsa_keys['c1']}, 3600),
        )

        import subscription_store
        subscription_store.clear_cache()

        import api_server
        importlib.reload(api_server)
        api_server.SUPABASE_AVAILABLE = False
        api_server.supabase = None
        api_server._processed_stripe_events.clear()

        future_ts = int(time.time()) + 7 * 86400
        fake_customers = {}
        fake_subs = {}

        class FakeSigError(Exception):
            pass

        class FakeStripe:
            error = SimpleNamespace(SignatureVerificationError=FakeSigError)

            class Customer:
                @staticmethod
                def search(query, limit=5):
                    matches = [
                        c for c in fake_customers.values()
                        if f"'{c['metadata']['user_id']}'" in query
                    ]
                    return SimpleNamespace(data=matches[:limit])

                @staticmethod
                def list(email=None, limit=5):
                    matches = [c for c in fake_customers.values() if c.get('email') == email]
                    return SimpleNamespace(data=matches[:limit])

                @staticmethod
                def create(email=None, metadata=None):
                    cid = f'cus_{len(fake_customers) + 1}'
                    rec = {'id': cid, 'email': email, 'metadata': metadata or {}}
                    fake_customers[cid] = rec
                    return SimpleNamespace(id=cid)

                @staticmethod
                def retrieve(cid):
                    return fake_customers[cid]

            class Subscription:
                @staticmethod
                def list(customer, status='all', limit=10):
                    matches = [s for s in fake_subs.values() if s['customer'] == customer]
                    return SimpleNamespace(data=matches[:limit])

                @staticmethod
                def retrieve(sid):
                    return fake_subs[sid]

            class checkout:
                class Session:
                    @staticmethod
                    def create(**kwargs):
                        assert kwargs['client_reference_id'] == 'fbUid_abc123XYZ789'
                        assert kwargs['line_items'][0]['price'] == 'price_test_weekly'
                        assert kwargs.get('managed_payments') == {'enabled': True}
                        return SimpleNamespace(
                            id='cs_test_123',
                            url='https://checkout.stripe.com/c/pay/cs_test_123',
                        )

            class billing_portal:
                class Session:
                    @staticmethod
                    def create(customer, return_url):
                        assert customer == 'cus_1'
                        return SimpleNamespace(url='https://billing.stripe.com/p/session/test')

            class Webhook:
                @staticmethod
                def construct_event(payload, sig_header, secret):
                    assert secret == 'whsec_test'
                    import json as _json
                    return _json.loads(payload.decode('utf-8'))

        api_server._stripe = FakeStripe
        api_server.STRIPE_AVAILABLE = True
        api_server.STRIPE_PRICE_ID = 'price_test_weekly'
        api_server.STRIPE_WEBHOOK_SECRET = 'whsec_test'

        client = api_server.app.test_client()
        token = _sign_firebase_token(rsa_keys['k1'])
        auth_headers = {'Authorization': f'Bearer {token}'}

        # 1. Health reports Firebase + Stripe readiness
        health = client.get('/api/health').get_json()
        assert health['authConfigured'] is True
        assert health['firebaseAuthConfigured'] is True
        assert health['stripeConfigured'] is True
        assert health['stripeWebhookConfigured'] is True
        assert health['stripeManagedPayments'] is True

        # 2. Checkout creates Stripe customer with Firebase UID metadata
        co = client.post('/api/checkout', headers=auth_headers, json={})
        assert co.status_code == 200
        assert co.get_json()['url'] == 'https://checkout.stripe.com/c/pay/cs_test_123'
        assert fake_customers['cus_1']['email'] == 'pro@pickly.app'
        assert fake_customers['cus_1']['metadata']['user_id'] == 'fbUid_abc123XYZ789'

        # 3. Before webhook, user is inactive
        st0 = client.get('/api/subscription/status', headers=auth_headers).get_json()
        assert st0['active'] is False
        assert st0['paymentsConfigured'] is True

        # 4. Stripe webhook activates subscription even without Supabase
        fake_subs['sub_1'] = {
            'id': 'sub_1',
            'customer': 'cus_1',
            'status': 'active',
            'current_period_end': future_ts,
            'created': int(time.time()),
            'metadata': {'user_id': 'fbUid_abc123XYZ789'},
        }
        wh_payload = {
            'id': 'evt_1',
            'type': 'checkout.session.completed',
            'data': {
                'object': {
                    'subscription': 'sub_1',
                    'customer': 'cus_1',
                    'client_reference_id': 'fbUid_abc123XYZ789',
                }
            },
        }
        wh = client.post(
            '/api/stripe/webhook',
            json=wh_payload,
            headers={'Stripe-Signature': 't=1,v1=sig'},
        )
        assert wh.status_code == 200
        assert wh.get_json()['received'] is True

        # 5. Status is now active
        st1 = client.get('/api/subscription/status', headers=auth_headers).get_json()
        assert st1['active'] is True
        assert st1['status'] == 'active'

        # 6. Simulate Heroku dyno restart (empty in-memory cache):
        #    ?refresh=1 and billing-portal still recover from Stripe API!
        subscription_store.clear_cache()
        st2 = client.get('/api/subscription/status?refresh=1', headers=auth_headers).get_json()
        assert st2['active'] is True
        assert st2['status'] == 'active'

        subscription_store.clear_cache()
        bp = client.post('/api/billing-portal', headers=auth_headers)
        assert bp.status_code == 200
        assert bp.get_json()['url'] == 'https://billing.stripe.com/p/session/test'

        # 7. Subscription deleted webhook revokes access
        wh_del = {
            'id': 'evt_2',
            'type': 'customer.subscription.deleted',
            'data': {
                'object': {
                    'id': 'sub_1',
                    'customer': 'cus_1',
                    'status': 'canceled',
                    'current_period_end': int(time.time()) - 60,
                }
            },
        }
        fake_subs['sub_1']['status'] = 'canceled'
        res_del = client.post(
            '/api/stripe/webhook',
            json=wh_del,
            headers={'Stripe-Signature': 't=2,v1=sig'},
        )
        assert res_del.status_code == 200
        st3 = client.get('/api/subscription/status', headers=auth_headers).get_json()
        assert st3['active'] is False
        assert st3['status'] == 'canceled'


def test_heroku_dyno_requires_explicit_firebase_project_id(monkeypatch, rsa_keys):
    import auth_middleware

    for var in ('FIREBASE_PROJECT_ID', 'SUPABASE_JWT_SECRET', 'SUPABASE_URL',
                'SUPABASE_KEY', 'SUPABASE_ANON_KEY', 'SUPABASE_SERVICE_ROLE_KEY',
                'ALLOW_INSECURE_AUTH', 'DYNO'):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv('PORT', '8000')
    monkeypatch.setenv('DYNO', 'web.1')
    importlib.reload(auth_middleware)

    # Even on a Heroku dyno, foreign Firebase tokens stay rejected unless FIREBASE_PROJECT_ID is explicitly set
    assert auth_middleware.firebase_auth_configured() is False
    assert auth_middleware._firebase_project_id() == ''

    # Explicit FIREBASE_PROJECT_ID still enables RS256 verification when configured
    monkeypatch.setenv('FIREBASE_PROJECT_ID', 'signalsniper-85bf0')
    assert auth_middleware.firebase_auth_configured() is True

    monkeypatch.setattr(
        auth_middleware,
        '_fetch_firebase_certs',
        lambda: ({'key-1': rsa_keys['c1']}, 3600),
    )
    app = Flask(__name__)

    @app.route('/checkout-check')
    @auth_middleware.require_auth
    def checkout_check():
        return jsonify({'uid': request.user_id})

    tok = _sign_firebase_token(rsa_keys['k1'], project_id='signalsniper-85bf0')
    resp = app.test_client().get('/checkout-check', headers={'Authorization': f'Bearer {tok}'})
    assert resp.status_code == 200
    assert resp.get_json()['uid'] == 'fbUid_abc123XYZ789'

    monkeypatch.delenv('FIREBASE_PROJECT_ID', raising=False)
    monkeypatch.delenv('DYNO', raising=False)
    importlib.reload(auth_middleware)


def test_checkout_falls_back_cleanly_if_managed_payments_not_enabled(monkeypatch, rsa_keys):
    for var in ('SUPABASE_URL', 'SUPABASE_KEY', 'SUPABASE_JWT_SECRET'):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv('FIREBASE_PROJECT_ID', 'signalsniper-85bf0')
    monkeypatch.setenv('STRIPE_SECRET_KEY', 'sk_test_fake')
    monkeypatch.setenv('STRIPE_PRICE_ID', 'price_test_weekly')
    monkeypatch.setenv('STRIPE_WEBHOOK_SECRET', 'whsec_test')
    monkeypatch.setenv('STRIPE_MANAGED_PAYMENTS', '1')

    import auth_middleware
    importlib.reload(auth_middleware)
    auth_middleware._fb_certs.clear()
    auth_middleware._fb_certs_exp = 0.0
    monkeypatch.setattr(auth_middleware, '_fetch_firebase_certs', lambda: ({'key-1': rsa_keys['c1']}, 3600))

    import subscription_store
    subscription_store.clear_cache()

    import api_server
    importlib.reload(api_server)
    api_server.SUPABASE_AVAILABLE = False
    api_server.supabase = None

    calls = []

    class FakeStripe:
        error = SimpleNamespace(SignatureVerificationError=Exception)

        class Customer:
            @staticmethod
            def search(query, limit=5):
                return SimpleNamespace(data=[])

            @staticmethod
            def list(email=None, limit=5):
                return SimpleNamespace(data=[])

            @staticmethod
            def create(email=None, metadata=None):
                return SimpleNamespace(id='cus_fb_1')

        class checkout:
            class Session:
                @staticmethod
                def create(**kwargs):
                    calls.append(dict(kwargs))
                    if 'managed_payments' in kwargs:
                        raise RuntimeError('You are not enabled for managed_payments yet')
                    return SimpleNamespace(id='cs_fallback', url='https://checkout.stripe.com/c/pay/cs_fallback')

    api_server._stripe = FakeStripe
    api_server.STRIPE_AVAILABLE = True
    api_server.STRIPE_PRICE_ID = 'price_test_weekly'

    tok = _sign_firebase_token(rsa_keys['k1'])
    resp = api_server.app.test_client().post('/api/checkout', headers={'Authorization': f'Bearer {tok}'}, json={'plan': 'weekly'})
    assert resp.status_code == 200
    assert resp.get_json()['url'] == 'https://checkout.stripe.com/c/pay/cs_fallback'
    assert len(calls) == 2
    assert calls[0]['managed_payments'] == {'enabled': True}
    assert 'managed_payments' not in calls[1]
