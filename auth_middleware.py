"""
Auth Middleware for Flask API
-----------------------------
Validates Firebase ID tokens and Supabase access tokens for protected endpoints.

Verification order:

1. **Firebase ID token (RS256)** when ``FIREBASE_PROJECT_ID`` is set.
   Verified locally against Google's official public X.509 certificates
   (cached according to ``Cache-Control: max-age``) — requires zero service
   account secrets on the server.
2. **Supabase local signature check** with ``SUPABASE_JWT_SECRET`` (HS256).
   Fast, no network — used when the secret is configured.
3. **Ask Supabase.** ``GET {SUPABASE_URL}/auth/v1/user`` with the caller's
   token returns the user when the token is genuine and unexpired, and 401
   otherwise. Needs only ``SUPABASE_URL`` + ``SUPABASE_KEY``.

Verified remote tokens are cached briefly so a page load does not mean a round
trip per request. When no verification method is available on a hosted run,
protected routes refuse rather than serve unauthenticated callers.

Usage:
    from auth_middleware import require_auth

    @app.route('/api/bets', methods=['POST'])
    @require_auth
    def create_bet():
        user_id = request.user_id   # set by middleware
"""

import functools
import hashlib
import json
import logging
import os
import re
import threading
import time
import urllib.error
import urllib.request

import jwt
from flask import jsonify, request

logger = logging.getLogger(__name__)

# Supabase Dashboard → Settings → API → JWT Secret. Optional; see above.
SUPABASE_JWT_SECRET = os.environ.get('SUPABASE_JWT_SECRET', '')

# Firebase Console → Project Settings → Project ID (public identifier, e.g. signalsniper-85bf0).
FIREBASE_PROJECT_ID = os.environ.get('FIREBASE_PROJECT_ID', '')
DEFAULT_HEROKU_FIREBASE_PROJECT_ID = 'signalsniper-85bf0'

_FIREBASE_CERTS_URL = (
    'https://www.googleapis.com/robot/v1/metadata/x509/'
    'securetoken@system.gserviceaccount.com'
)

_VERIFY_TIMEOUT_S = 5
_CACHE_TTL_S = 60
_CACHE_MAX = 5000
_cache: dict = {}
_cache_lock = threading.Lock()

_fb_certs: dict[str, str] = {}
_fb_certs_exp: float = 0.0
_fb_certs_lock = threading.Lock()
_MAX_AGE_RE = re.compile(r'max-age=(\d+)')


def _firebase_project_id() -> str:
    if 'FIREBASE_PROJECT_ID' in os.environ:
        return (os.environ.get('FIREBASE_PROJECT_ID') or '').strip()
    if FIREBASE_PROJECT_ID:
        return FIREBASE_PROJECT_ID.strip()
    if os.environ.get('DYNO'):
        return DEFAULT_HEROKU_FIREBASE_PROJECT_ID
    return ''


def firebase_auth_configured() -> bool:
    """True when Firebase RS256 ID token verification is active."""
    return bool(_firebase_project_id())


def _supabase_url() -> str:
    return (os.environ.get('SUPABASE_URL') or '').rstrip('/')


def _supabase_key() -> str:
    return (os.environ.get('SUPABASE_KEY')
            or os.environ.get('SUPABASE_ANON_KEY')
            or os.environ.get('SUPABASE_SERVICE_ROLE_KEY')
            or '')


def _remote_available() -> bool:
    return bool(_supabase_url() and _supabase_key())


def _is_deployed() -> bool:
    """True when this looks like a hosted run rather than a laptop.

    Heroku sets ``PORT``; the explicit escape hatch is for anyone who wants the
    permissive local behaviour anyway.
    """
    if os.environ.get('ALLOW_INSECURE_AUTH', '').strip().lower() in ('1', 'true', 'yes'):
        return False
    return bool(os.environ.get('PORT'))


def auth_is_configured() -> bool:
    """True when tokens can actually be verified, by Firebase or Supabase."""
    return bool(_firebase_project_id()) or bool(SUPABASE_JWT_SECRET) or _remote_available()


def _cache_get(token: str):
    key = hashlib.sha256(token.encode('utf-8')).hexdigest()
    with _cache_lock:
        hit = _cache.get(key)
        if hit and hit[1] > time.time():
            return hit[0]
        if hit:
            _cache.pop(key, None)
    return None


def _cache_put(token: str, payload: dict) -> None:
    key = hashlib.sha256(token.encode('utf-8')).hexdigest()
    with _cache_lock:
        if len(_cache) >= _CACHE_MAX:
            _cache.clear()
        _cache[key] = (payload, time.time() + _CACHE_TTL_S)


def _fetch_firebase_certs() -> tuple[dict[str, str], int]:
    """Download Google's public X.509 certificates for Firebase Auth ID tokens."""
    req = urllib.request.Request(_FIREBASE_CERTS_URL)
    with urllib.request.urlopen(req, timeout=_VERIFY_TIMEOUT_S) as resp:
        raw = resp.read().decode('utf-8')
        certs = json.loads(raw)
        cc = resp.headers.get('Cache-Control', '') if getattr(resp, 'headers', None) else ''
    match = _MAX_AGE_RE.search(cc or '')
    ttl = int(match.group(1)) if match else 3600
    ttl = max(60, min(ttl, 86400))
    if not isinstance(certs, dict):
        return {}, 60
    return {str(k): str(v) for k, v in certs.items()}, ttl


def _get_firebase_certs(force_refresh: bool = False) -> dict[str, str]:
    """Return cached Firebase public X.509 certificates, refreshing when stale."""
    global _fb_certs, _fb_certs_exp
    now = time.time()
    if not force_refresh:
        with _fb_certs_lock:
            if _fb_certs and _fb_certs_exp > now:
                return dict(_fb_certs)
    try:
        certs, ttl = _fetch_firebase_certs()
    except Exception as exc:
        logger.warning('Failed to fetch Firebase public certs: %s', exc)
        with _fb_certs_lock:
            return dict(_fb_certs)
    with _fb_certs_lock:
        _fb_certs = certs
        _fb_certs_exp = time.time() + ttl
        return dict(_fb_certs)


def _verify_firebase_token(token: str) -> dict | None:
    """Verify a Firebase ID token (RS256) locally using Google's public certs."""
    project_id = _firebase_project_id()
    if not project_id:
        return None
    try:
        header = jwt.get_unverified_header(token)
    except jwt.InvalidTokenError:
        return None
    if header.get('alg') != 'RS256':
        return None
    kid = header.get('kid')
    if not kid or not isinstance(kid, str):
        return None

    certs = _get_firebase_certs(force_refresh=False)
    cert_pem = certs.get(kid)
    if not cert_pem:
        # Handle key rotation once
        certs = _get_firebase_certs(force_refresh=True)
        cert_pem = certs.get(kid)
    if not cert_pem:
        return None

    try:
        from cryptography.x509 import load_pem_x509_certificate
        public_key = load_pem_x509_certificate(cert_pem.encode('utf-8')).public_key()
        payload = jwt.decode(
            token,
            public_key,
            algorithms=['RS256'],
            audience=project_id,
            issuer=f'https://securetoken.google.com/{project_id}',
            options={'require': ['exp', 'iat', 'sub']},
        )
    except Exception:
        return None

    sub = payload.get('sub')
    if not sub or not isinstance(sub, str):
        return None
    return {
        'sub': sub,
        'email': payload.get('email'),
        'email_verified': payload.get('email_verified'),
        'provider': 'firebase',
    }


def _verify_with_supabase(token: str) -> dict | None:
    """Ask the issuing Supabase project whether the token is valid."""
    req = urllib.request.Request(
        f'{_supabase_url()}/auth/v1/user',
        headers={'Authorization': f'Bearer {token}', 'apikey': _supabase_key()},
    )
    try:
        with urllib.request.urlopen(req, timeout=_VERIFY_TIMEOUT_S) as resp:
            user = json.loads(resp.read().decode('utf-8'))
    except urllib.error.HTTPError:
        # 401/403: Supabase rejected the token. That is a real "no".
        return None
    except Exception as exc:  # network, timeout, bad JSON
        logger.warning('Supabase token verification unavailable: %s', exc)
        return None
    user_id = user.get('id') if isinstance(user, dict) else None
    if not user_id:
        return None
    return {'sub': user_id, 'email': user.get('email'), 'role': user.get('role')}


def _decode_token(token: str) -> dict | None:
    """Verify a Firebase ID token or Supabase access token.

    Never returns a synthetic identity: an unverifiable token is None.
    """
    if not token:
        return None

    # 1. Firebase ID token (RS256)
    if _firebase_project_id():
        fb_payload = _verify_firebase_token(token)
        if fb_payload is not None:
            return fb_payload

    # 2. Supabase local HS256 secret
    if SUPABASE_JWT_SECRET:
        try:
            return jwt.decode(token, SUPABASE_JWT_SECRET,
                              algorithms=['HS256'], audience='authenticated')
        except jwt.InvalidTokenError:
            if not _remote_available():
                return None

    # 3. Supabase remote /auth/v1/user verification
    if not _remote_available():
        return None

    cached = _cache_get(token)
    if cached is not None:
        return cached
    payload = _verify_with_supabase(token)
    if payload is not None:
        _cache_put(token, payload)
    return payload


def require_auth(fn):
    """Decorator: reject requests without a valid Firebase or Supabase token."""

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        configured = auth_is_configured()

        # A hosted deployment that cannot verify anyone must not serve protected
        # routes to whoever asks.
        if not configured and _is_deployed():
            logger.error(
                'No way to verify tokens (set FIREBASE_PROJECT_ID, '
                'SUPABASE_URL+SUPABASE_KEY, or SUPABASE_JWT_SECRET) — '
                'refusing to serve %s.', fn.__name__)
            return jsonify({'error': 'Authentication is not configured on this server'}), 503

        auth_header = request.headers.get('Authorization', '')

        if not auth_header.startswith('Bearer '):
            if not configured:
                # Local development with nothing to verify against.
                logger.warning('Auth not configured — %s served as anonymous (local mode)',
                               fn.__name__)
                request.user_id = 'anonymous'  # type: ignore[attr-defined]
                request.user_email = None  # type: ignore[attr-defined]
                return fn(*args, **kwargs)
            return jsonify({'error': 'Missing Authorization header'}), 401

        if not configured:
            # A token arrived but cannot be checked. Never treat it as valid.
            logger.warning('Auth not configured — token on %s cannot be verified, '
                           'treating the caller as anonymous', fn.__name__)
            request.user_id = 'anonymous'  # type: ignore[attr-defined]
            request.user_email = None  # type: ignore[attr-defined]
            return fn(*args, **kwargs)

        payload = _decode_token(auth_header.split(' ', 1)[1])
        if payload is None:
            return jsonify({'error': 'Invalid or expired token'}), 401

        request.user_id = payload.get('sub', 'anonymous')  # type: ignore[attr-defined]
        request.user_email = payload.get('email')  # type: ignore[attr-defined]
        return fn(*args, **kwargs)

    return wrapper


def optional_auth(fn):
    """Decorator: identify the caller when possible, never reject."""

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        auth_header = request.headers.get('Authorization', '')
        if auth_header.startswith('Bearer '):
            payload = _decode_token(auth_header.split(' ', 1)[1])
            request.user_id = payload.get('sub', 'anonymous') if payload else 'anonymous'  # type: ignore[attr-defined]
            request.user_email = payload.get('email') if payload else None  # type: ignore[attr-defined]
        else:
            request.user_id = 'anonymous'  # type: ignore[attr-defined]
            request.user_email = None  # type: ignore[attr-defined]
        return fn(*args, **kwargs)

    return wrapper
