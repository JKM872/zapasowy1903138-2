"""
Pickly API Security, Rate Limiting & Anti-Scraping Shield
=========================================================
Zero-dependency, thread-safe Flask security layer designed for Heroku (512 MB
dyno) to stop automated scrapers, API abuse, and Pro account credential sharing
while keeping SEO articles and legitimate web/mobile browsers blazing fast.

Layers:
1. Automated scraper User-Agent shield on proprietary data routes
   (exempts /api/articles* for SEO crawlers, /api/health, /api/stripe/webhook,
   and internal jobs presenting ``X-Pickly-Internal-Key``).
2. Sliding-window per-IP rate limiter with tiered budgets:
   - Proprietary data routes: 60 req/min & 450 req/hour per IP.
   - Write / auth routes: 25 req/min per IP.
   - Health / articles / static: exempt.
3. Anti-account-sharing guard for Pro subscribers:
   - Tracks distinct IPs per Firebase UID over a rolling 30-min window
     (blocks token redistribution across >5 distinct IPs / >220 req/15 min).
4. Hardened HTTP security headers on every response + ``Cache-Control: private,
   no-store`` on authenticated & paywalled endpoints so CDNs/proxies never cache
   a Pro subscriber's unlocked payload.
"""
from __future__ import annotations

import logging
import os
import re
import threading
import time
from collections import deque
from typing import Deque, Dict, Optional, Set, Tuple

from flask import Flask, jsonify, request

logger = logging.getLogger('api_security')

# Endpoints where raw data has commercial value (protected against bots & bulk dumps)
_DATA_PREFIXES = (
    '/api/matches',
    '/api/grade-a',
    '/api/top',
    '/api/totals',
    '/api/dropping-odds',
    '/api/fan-favourites',
    '/api/weekend-slip',
    '/api/teams',
    '/api/lineups',
    '/api/streaks',
    '/api/stats',
)

# Endpoints that must NEVER be cached by shared proxies/CDNs
_NO_STORE_PREFIXES = (
    '/api/top',
    '/api/totals',
    '/api/dropping-odds',
    '/api/fan-favourites',
    '/api/weekend-slip',
    '/api/matches',
    '/api/grade-a',
    '/api/live-scores',
    '/api/live-hot',
    '/api/bets',
    '/api/subscription',
    '/api/checkout',
    '/api/billing-portal',
    '/api/preferences',
    '/api/newsletter',
    '/api/internal/',
    '/api/analytics',
    '/api/vip-mcp',
    '/mcp/vip',
    '/oauth/',
)

# Always open for SEO bots (Googlebot/Bingbot), Stripe webhooks, and uptime checks
_EXEMPT_PREFIXES = (
    '/api/health',
    '/api/heartbeat',
    '/api/articles',
    '/api/stripe/webhook',
    '/api/dates',
    '/api/sports',
    '/api/data-hub',
    '/api/promo',
    '/mcp/vip',
    '/.well-known/oauth-',
    '/oauth/',
)

_SCRAPER_UA_RE = re.compile(
    r'(?:python-requests|python-urllib|urllib3|httpx|aiohttp|scrapy|curl/|wget/'
    r'|go-http-client|libwww-perl|lwp-trivial|java/|okhttp|apache-httpclient'
    r'|node-fetch|undici|axios/|postmanruntime|insomnia/|httpie/'
    r'|headlesschrome|phantomjs|slimerjs|playwright|puppeteer|selenium|webdriver)',
    re.IGNORECASE,
)


def get_client_ip() -> str:
    """Extract real client IP cleanly behind Heroku / Cloudflare reverse proxies."""
    cf_ip = (request.headers.get('CF-Connecting-IP') or '').strip()
    if cf_ip:
        return cf_ip[:64]
    xff = (request.headers.get('X-Forwarded-For') or '').strip()
    if xff:
        # Heroku appends the real client IP as the rightmost entry before its router;
        # taking the first non-empty token works reliably when single proxy sits in front.
        parts = [p.strip() for p in xff.split(',') if p.strip()]
        if parts:
            return parts[0][:64]
    return (request.remote_addr or 'unknown')[:64]


def _is_internal_authorized() -> bool:
    expected = (os.environ.get('PICKLY_INTERNAL_KEY') or '').strip()
    if not expected:
        return False
    provided = (request.headers.get('X-Pickly-Internal-Key') or '').strip()
    if not provided or len(provided) != len(expected):
        return False
    # Constant-time comparison
    import hmac
    return hmac.compare_digest(provided, expected)


def is_newsletter_internal_authorized() -> bool:
    """Authorize internal newsletter subscriber reads via X-Pickly-Internal-Key or X-Pickly-Data-Key."""
    if _is_internal_authorized():
        return True
    expected = (os.environ.get('PICKLY_DATA_KEY') or '').strip()
    if not expected:
        return False
    provided = (request.headers.get('X-Pickly-Data-Key') or '').strip()
    if not provided or len(provided) != len(expected):
        return False
    import hmac
    return hmac.compare_digest(provided, expected)


class SlidingWindowLimiter:
    """Memory-bounded thread-safe sliding-window rate limiter."""

    def __init__(self, max_buckets: int = 4096) -> None:
        self._lock = threading.Lock()
        self._hits: Dict[str, Deque[float]] = {}
        self._uid_ips: Dict[str, Dict[str, float]] = {}
        self._max_buckets = max_buckets
        self._last_gc = time.monotonic()

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()
            self._uid_ips.clear()

    def _maybe_gc(self, now: float) -> None:
        if now - self._last_gc < 120.0 and len(self._hits) < self._max_buckets:
            return
        self._last_gc = now
        cutoff = now - 3600.0
        stale_keys = [k for k, dq in self._hits.items() if not dq or dq[-1] < cutoff]
        for k in stale_keys:
            self._hits.pop(k, None)
        if len(self._hits) > self._max_buckets:
            # Drop oldest buckets if under DDoS flood
            for k in list(self._hits.keys())[: len(self._hits) // 3]:
                self._hits.pop(k, None)
        uid_cutoff = now - 1800.0
        for uid in list(self._uid_ips.keys()):
            ip_map = {ip: ts for ip, ts in self._uid_ips[uid].items() if ts >= uid_cutoff}
            if ip_map:
                self._uid_ips[uid] = ip_map
            else:
                self._uid_ips.pop(uid, None)

    def check_and_record(self, key: str, limit: int, window_s: float) -> Tuple[bool, int, int]:
        """Return (allowed, remaining, retry_after_seconds)."""
        now = time.monotonic()
        with self._lock:
            self._maybe_gc(now)
            dq = self._hits.get(key)
            if dq is None:
                dq = deque()
                self._hits[key] = dq
            cutoff = now - window_s
            while dq and dq[0] < cutoff:
                dq.popleft()
            if len(dq) >= limit:
                retry_after = max(1, int(dq[0] + window_s - now) + 1)
                return False, 0, retry_after
            dq.append(now)
            return True, max(0, limit - len(dq)), 0

    def check_pro_account_sharing(self, uid: str, ip: str, max_ips: int = 5, window_s: float = 1800.0) -> bool:
        """Return True if UID is within normal IP diversity; False if mass-shared."""
        now = time.monotonic()
        with self._lock:
            self._maybe_gc(now)
            ip_map = self._uid_ips.setdefault(uid, {})
            cutoff = now - window_s
            ip_map = {k: ts for k, ts in ip_map.items() if ts >= cutoff}
            ip_map[ip] = now
            self._uid_ips[uid] = ip_map
            return len(ip_map) <= max_ips


limiter = SlidingWindowLimiter()


def is_data_endpoint(path: str) -> bool:
    return any(path.startswith(p) for p in _DATA_PREFIXES)


def is_exempt_endpoint(path: str) -> bool:
    if not path.startswith('/api/'):
        return True
    return any(path.startswith(p) for p in _EXEMPT_PREFIXES)


def _security_enabled(app: Flask) -> bool:
    if app.config.get('ENABLE_SECURITY_IN_TESTS'):
        return True
    if app.config.get('TESTING'):
        return False
    if os.environ.get('PICKLY_DISABLE_SECURITY') == '1':
        return False
    return True


def install_security(app: Flask) -> None:
    """Attach anti-scraping, rate-limiting, and security headers to ``app``."""

    @app.before_request
    def _pickly_security_guard():
        if request.method == 'OPTIONS':
            return None
        if not _security_enabled(app):
            return None
        path = request.path or ''
        if is_exempt_endpoint(path):
            return None
        if _is_internal_authorized():
            return None
        if path.startswith('/api/internal/newsletter') and is_newsletter_internal_authorized():
            return None

        ip = get_client_ip()
        ua = (request.headers.get('User-Agent') or '').strip()

        # 1. Anti-scraper User-Agent check on proprietary data endpoints
        if is_data_endpoint(path):
            if not ua or len(ua) < 8 or _SCRAPER_UA_RE.search(ua):
                logger.warning('Blocked scraper UA ip=%s path=%s ua=%r', ip, path, ua[:80])
                return jsonify({
                    'error': 'Automated data scraping is not permitted.',
                    'code': 'SCRAPER_BLOCKED',
                }), 403

        # 2. Tiered sliding-window rate limits per IP
        if request.method in ('POST', 'PUT', 'DELETE'):
            ok, rem, retry = limiter.check_and_record(f'write:1m:{ip}', limit=25, window_s=60.0)
            limit_hdr = 25
        elif is_data_endpoint(path):
            ok, rem, retry = limiter.check_and_record(f'data:1m:{ip}', limit=60, window_s=60.0)
            limit_hdr = 60
            if ok:
                ok_hr, _, retry_hr = limiter.check_and_record(f'data:1h:{ip}', limit=450, window_s=3600.0)
                if not ok_hr:
                    ok, rem, retry, limit_hdr = False, 0, retry_hr, 450
        else:
            ok, rem, retry = limiter.check_and_record(f'api:1m:{ip}', limit=90, window_s=60.0)
            limit_hdr = 90

        if not ok:
            logger.warning('Rate limit exceeded ip=%s path=%s retry=%ss', ip, path, retry)
            resp = jsonify({
                'error': 'Too many requests. Please slow down and retry shortly.',
                'code': 'RATE_LIMITED',
                'retryAfter': retry,
            })
            resp.status_code = 429
            resp.headers['Retry-After'] = str(retry)
            resp.headers['X-RateLimit-Limit'] = str(limit_hdr)
            resp.headers['X-RateLimit-Remaining'] = '0'
            return resp

        # Store rate limit metadata to attach in after_request
        request._rl_meta = (limit_hdr, rem)  # type: ignore[attr-defined]
        return None

    @app.after_request
    def _pickly_security_headers(response):
        path = request.path or ''
        # Standard defense-in-depth headers
        response.headers.setdefault('X-Content-Type-Options', 'nosniff')
        response.headers.setdefault('X-Frame-Options', 'DENY')
        response.headers.setdefault('Referrer-Policy', 'strict-origin-when-cross-origin')
        response.headers.setdefault(
            'Permissions-Policy', 'geolocation=(), microphone=(), camera=(), payment=(self)'
        )
        # Prevent raw JSON endpoints from being indexed by search engines
        # (editorial articles at /api/articles* remain crawlable for SEO).
        if path.startswith('/api/') and not path.startswith('/api/articles'):
            response.headers.setdefault('X-Robots-Tag', 'noindex, nofollow, noarchive')

        # Never allow proxies/CDNs to cache authenticated or paywalled data
        if request.headers.get('Authorization') or any(path.startswith(p) for p in _NO_STORE_PREFIXES):
            response.headers['Cache-Control'] = 'private, no-store, max-age=0'
            response.headers['Pragma'] = 'no-cache'

        # Rate-limit headers
        rl = getattr(request, '_rl_meta', None)
        if rl:
            response.headers['X-RateLimit-Limit'] = str(rl[0])
            response.headers['X-RateLimit-Remaining'] = str(rl[1])

        # Minimize server fingerprinting
        response.headers.pop('Server', None)
        return response


def enforce_pro_anti_sharing(uid: Optional[str]) -> bool:
    """Return True if an authenticated Pro user is within anti-sharing bounds."""
    if not uid or uid == 'anonymous':
        return True
    ip = get_client_ip()
    if not limiter.check_pro_account_sharing(uid, ip, max_ips=5, window_s=1800.0):
        logger.warning('Pro account sharing anomaly uid=%s ip=%s', uid[:12], ip)
        return False
    ok, _, _ = limiter.check_and_record(f'pro:15m:{uid}', limit=240, window_s=900.0)
    if not ok:
        logger.warning('Pro burst scraping anomaly uid=%s ip=%s', uid[:12], ip)
        return False
    return True
