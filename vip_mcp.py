"""
PicklyPro VIP Authenticated Remote MCP Server + OAuth 2.1 (PKCE S256)
=====================================================================
Serves the VIP-only Streamable HTTP MCP endpoint at `/mcp/vip` alongside
standards-compliant OAuth 2.1 discovery (RFC 9728, RFC 8414, RFC 7591 DCR)
and revocable personal Bearer keys (`pp_vip_...`).

Security invariants:
1. Every `/mcp/vip` call requires a valid, non-revoked, non-expired token AND
   re-verifies LIVE VIP Monthly entitlement (or owner allowlist) against
   Stripe/Supabase. Expired, canceled, past_due, or non-VIP (Free / Weekly /
   Monthly / Quarterly) callers immediately receive HTTP 403 with zero data.
2. Tokens are stored strictly as SHA-256 hashes (Supabase `public.vip_mcp_tokens`
   with thread-safe in-memory fallback for local dev/tests).
3. Per-user sliding-window rate limits (60/hr & 300/day for VIP; 300/hr &
   2000/day for owner) prevent bulk scraping or credential sharing.
4. Tools expose ONLY current/upcoming slate (today & tomorrow) plus aggregated
   ROI summaries, never bulk historical raw match dumps.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import os
import secrets
import threading
import time
from collections import deque
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Deque, Dict, List, Optional, Tuple
from urllib.parse import urlencode, urlparse

from flask import Flask, jsonify, make_response, redirect, request

logger = logging.getLogger('vip_mcp')

SITE_ORIGIN = 'https://picklypro.com'
MCP_RESOURCE_URL = f'{SITE_ORIGIN}/mcp/vip'
MCP_PROTOCOL_VERSION = '2025-03-26'

ACCESS_TOKEN_TTL_S = 30 * 24 * 3600    # 30 days (live VIP checked on every call)
REFRESH_TOKEN_TTL_S = 90 * 24 * 3600   # 90 days (live VIP checked on refresh)
AUTH_CODE_TTL_S = 300                  # 5 minutes, single-use

VIP_HOUR_LIMIT = 60
VIP_DAY_LIMIT = 300
OWNER_HOUR_LIMIT = 300
OWNER_DAY_LIMIT = 2000

_PROCESS_FALLBACK_SECRET = secrets.token_hex(32)


def _signing_secret() -> bytes:
    for var in ('MCP_SIGNING_SECRET', 'PICKLY_DATA_KEY', 'STRIPE_SECRET_KEY'):
        val = (os.environ.get(var) or '').strip()
        if val:
            return hashlib.sha256(f'picklypro-vip-mcp:{val}'.encode('utf-8')).digest()
    return hashlib.sha256(f'picklypro-vip-mcp:{_PROCESS_FALLBACK_SECRET}'.encode('utf-8')).digest()


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode('utf-8')).hexdigest()


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode('ascii')


def _b64url_decode(text: str) -> bytes:
    pad = '=' * ((4 - len(text) % 4) % 4)
    return base64.urlsafe_b64decode((text + pad).encode('ascii'))


def _sign_payload(payload: Dict[str, Any]) -> str:
    raw = json.dumps(payload, separators=(',', ':'), sort_keys=True).encode('utf-8')
    b64 = _b64url_encode(raw)
    sig = hmac.new(_signing_secret(), b64.encode('ascii'), hashlib.sha256).digest()
    return f'{b64}.{_b64url_encode(sig)}'


def _verify_payload(token: str) -> Optional[Dict[str, Any]]:
    if not token or '.' not in token:
        return None
    b64, sig_b64 = token.split('.', 1)
    try:
        expected = hmac.new(_signing_secret(), b64.encode('ascii'), hashlib.sha256).digest()
        provided = _b64url_decode(sig_b64)
        if not hmac.compare_digest(expected, provided):
            return None
        data = json.loads(_b64url_decode(b64).decode('utf-8'))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def _is_valid_redirect_uri(uri: str) -> bool:
    try:
        parsed = urlparse(uri)
    except Exception:
        return False
    if parsed.scheme == 'https' and bool(parsed.netloc):
        return True
    if parsed.scheme == 'http' and parsed.hostname in ('localhost', '127.0.0.1'):
        return True
    return False


def _pkce_s256(code_verifier: str) -> str:
    digest = hashlib.sha256(code_verifier.encode('ascii')).digest()
    return _b64url_encode(digest)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _is_expired(expires_at: Optional[str]) -> bool:
    if not expires_at:
        return False
    try:
        dt = datetime.fromisoformat(str(expires_at).replace('Z', '+00:00'))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt <= datetime.now(timezone.utc)
    except Exception:
        return False


# ---------------------------------------------------------------------------
# In-memory fallback stores (used when Supabase unavailable or in unit tests)
# ---------------------------------------------------------------------------
_mem_lock = threading.Lock()
_mem_tokens: Dict[str, Dict[str, Any]] = {}          # token_hash -> row
_used_code_nonces: Dict[str, float] = {}            # nonce -> exp_ts
_rate_hits: Dict[str, Deque[float]] = {}            # user_id -> monotonic timestamps


def reset_memory_state() -> None:
    """Clear in-memory token, nonce, and rate-limit state (for unit tests)."""
    with _mem_lock:
        _mem_tokens.clear()
        _used_code_nonces.clear()
        _rate_hits.clear()


def _check_rate_limit(user_id: str, is_owner: bool) -> Tuple[bool, Dict[str, int]]:
    now = time.monotonic()
    hour_limit = OWNER_HOUR_LIMIT if is_owner else VIP_HOUR_LIMIT
    day_limit = OWNER_DAY_LIMIT if is_owner else VIP_DAY_LIMIT
    with _mem_lock:
        dq = _rate_hits.setdefault(user_id, deque())
        day_cutoff = now - 86400.0
        while dq and dq[0] < day_cutoff:
            dq.popleft()
        hour_cutoff = now - 3600.0
        hour_used = sum(1 for ts in dq if ts >= hour_cutoff)
        day_used = len(dq)
        if hour_used >= hour_limit or day_used >= day_limit:
            return False, {
                'hourUsed': hour_used,
                'hourLimit': hour_limit,
                'dayUsed': day_used,
                'dayLimit': day_limit,
            }
        dq.append(now)
        return True, {
            'hourUsed': hour_used + 1,
            'hourLimit': hour_limit,
            'dayUsed': day_used + 1,
            'dayLimit': day_limit,
        }


def _rate_usage(user_id: str, is_owner: bool) -> Dict[str, int]:
    now = time.monotonic()
    hour_limit = OWNER_HOUR_LIMIT if is_owner else VIP_HOUR_LIMIT
    day_limit = OWNER_DAY_LIMIT if is_owner else VIP_DAY_LIMIT
    with _mem_lock:
        dq = _rate_hits.get(user_id)
        if not dq:
            return {'hourUsed': 0, 'hourLimit': hour_limit, 'dayUsed': 0, 'dayLimit': day_limit}
        day_cutoff = now - 86400.0
        while dq and dq[0] < day_cutoff:
            dq.popleft()
        hour_cutoff = now - 3600.0
        hour_used = sum(1 for ts in dq if ts >= hour_cutoff)
        return {
            'hourUsed': hour_used,
            'hourLimit': hour_limit,
            'dayUsed': len(dq),
            'dayLimit': day_limit,
        }


# ---------------------------------------------------------------------------
# VIP MCP Tool Definitions (8 tools, current slate + aggregated ROI only)
# ---------------------------------------------------------------------------
VIP_MCP_TOOLS: List[Dict[str, Any]] = [
    {
        'name': 'get_vip_grade_a_slate',
        'title': 'Get VIP Unlocked Grade A TOP Slate',
        'description': (
            'Return today and tomorrow unlocked PicklyPro Grade A TOP picks with best odds, '
            'Pinnacle reference, floor odds, Quarter-Kelly stake %, CLV %, signal consensus, '
            'team form, H2H, Fan Vote, injury/availability status, and AI Analyst notes.'
        ),
        'inputSchema': {
            'type': 'object',
            'properties': {
                'date': {'type': 'string', 'description': 'Optional YYYY-MM-DD (today or tomorrow only).'},
                'sport': {'type': 'string', 'description': 'Optional sport filter (football, hockey, basketball, tennis, volleyball).'},
                'include_grade_b': {'type': 'boolean', 'description': 'Include Grade B TOP picks alongside Grade A (default: false).'},
            },
            'additionalProperties': False,
        },
        'annotations': {'readOnlyHint': True, 'destructiveHint': False, 'idempotentHint': True, 'openWorldHint': False},
    },
    {
        'name': 'search_today_matches',
        'title': 'Search Today Unlocked Match Winner Board',
        'description': (
            'Search today or tomorrow Match Winner board across 9 sports with unlocked Grade A/B/C/D '
            'selections, odds, Forebet prediction, SofaScore Fan Vote, H2H, recent form, '
            'availability status, odds movement, and team news.'
        ),
        'inputSchema': {
            'type': 'object',
            'properties': {
                'date': {'type': 'string', 'description': 'Optional YYYY-MM-DD (today or tomorrow only).'},
                'sport': {'type': 'string', 'description': 'Optional sport filter.'},
                'grade': {'type': 'string', 'enum': ['A', 'B', 'C', 'D', 'all'], 'description': 'Optional grade filter (default: A).'},
                'only_qualifying': {'type': 'boolean', 'description': 'Filter to qualifying matches only (default: false).'},
                'min_odds': {'type': 'number', 'description': 'Minimum picked-side odds.'},
                'max_odds': {'type': 'number', 'description': 'Maximum picked-side odds.'},
                'query': {'type': 'string', 'description': 'Optional team or league substring filter.'},
                'limit': {'type': 'integer', 'minimum': 1, 'maximum': 40, 'description': 'Max matches to return (default: 15, max: 40).'},
            },
            'additionalProperties': False,
        },
        'annotations': {'readOnlyHint': True, 'destructiveHint': False, 'idempotentHint': True, 'openWorldHint': False},
    },
    {
        'name': 'get_match_deep_dive',
        'title': 'Get 360-Degree Match Deep Dive',
        'description': (
            'Return a unified dossier for one upcoming match combining Match Winner board data, '
            'TOP Grade A metrics, Over/Under and BTTS lines, Dropping Odds alerts, Fan Favourites, '
            'AI Analyst verdicts, Fortress picks, Editorial Newsroom briefings, multi-source '
            'lineups and injuries, and team history.'
        ),
        'inputSchema': {
            'type': 'object',
            'properties': {
                'match_query': {'type': 'string', 'description': 'Team name or matchup string, e.g. "Arsenal" or "Oilers vs Flames".'},
                'date': {'type': 'string', 'description': 'Optional YYYY-MM-DD (today or tomorrow).'},
                'sport': {'type': 'string', 'description': 'Optional sport filter.'},
            },
            'required': ['match_query'],
            'additionalProperties': False,
        },
        'annotations': {'readOnlyHint': True, 'destructiveHint': False, 'idempotentHint': True, 'openWorldHint': False},
    },
    {
        'name': 'get_vip_totals_btts',
        'title': 'Get VIP Unlocked Over/Under, BTTS & Sets O/U Picks',
        'description': (
            'Return today and tomorrow unlocked Grade A (and optional B/C) Over/Under, BTTS YES, '
            'and Tennis Sets O/U picks with bookmaker line, edge %, model %, Forebet/H2H agreement, '
            'and full 10-match hit coverage.'
        ),
        'inputSchema': {
            'type': 'object',
            'properties': {
                'date': {'type': 'string', 'description': 'Optional YYYY-MM-DD (today or tomorrow).'},
                'sport': {'type': 'string', 'description': 'Optional sport filter (football, tennis, basketball, hockey, volleyball).'},
                'market': {'type': 'string', 'enum': ['all', 'over_under', 'btts', 'sets_ou'], 'description': 'Optional market filter.'},
                'grade': {'type': 'string', 'enum': ['A', 'B', 'C', 'all'], 'description': 'Optional grade filter (default: A).'},
            },
            'additionalProperties': False,
        },
        'annotations': {'readOnlyHint': True, 'destructiveHint': False, 'idempotentHint': True, 'openWorldHint': False},
    },
    {
        'name': 'get_vip_dropping_odds_and_consensus',
        'title': 'Get VIP Live Smart Money Drops & Fan Consensus',
        'description': (
            'Return unlocked live 3-hour Smart Money dropping odds (>=10% drops) with overlap '
            'against our picks, plus high-conviction Fan Favourites consensus picks and historical record.'
        ),
        'inputSchema': {
            'type': 'object',
            'properties': {
                'date': {'type': 'string', 'description': 'Optional YYYY-MM-DD (today or tomorrow).'},
                'sport': {'type': 'string', 'description': 'Optional sport filter.'},
                'min_drop_pct': {'type': 'number', 'description': 'Minimum drop percentage (default: 10).'},
            },
            'additionalProperties': False,
        },
        'annotations': {'readOnlyHint': True, 'destructiveHint': False, 'idempotentHint': True, 'openWorldHint': False},
    },
    {
        'name': 'get_daily_coupons_and_fortress',
        'title': 'Get Daily AKO Coupons, Fortress Picks & AI Analyst Verdicts',
        'description': (
            'Return today email digest bundles: AKO3 and AKO7 coupons (with combined odds and '
            'summary count of AKO_WSZYSTKIE), Twierdza (Fortress) strong-form picks, and '
            'AI Analyst verdict shortlist (GRAJ / OBSERWUJ / ODPUSC) with Decision Manager scores.'
        ),
        'inputSchema': {
            'type': 'object',
            'properties': {
                'date': {'type': 'string', 'description': 'Optional YYYY-MM-DD (today or tomorrow).'},
                'sport': {'type': 'string', 'description': 'Optional sport filter.'},
                'ai_verdict': {
                    'type': 'string',
                    'enum': ['GRAJ', 'OBSERWUJ', 'ODPUŚĆ', 'all'],
                    'description': 'Filter AI Analyst shortlist by verdict (default: GRAJ).',
                },
            },
            'additionalProperties': False,
        },
        'annotations': {'readOnlyHint': True, 'destructiveHint': False, 'idempotentHint': True, 'openWorldHint': False},
    },
    {
        'name': 'get_lineups_and_editorial_briefings',
        'title': 'Get Multi-Source Lineups, Injuries & Editorial Briefings',
        'description': (
            'Return multi-source lineups and injury absences (RotoWire, SportsGambler, ESPN, '
            'Transfermarkt, DailyFaceoff, CBS Sports), key-player availability alerts, and '
            'unlocked AI Editorial Newsroom briefings.'
        ),
        'inputSchema': {
            'type': 'object',
            'properties': {
                'team': {'type': 'string', 'description': 'Optional team name filter for lineups and briefings.'},
                'sport': {'type': 'string', 'description': 'Optional sport filter.'},
                'date': {'type': 'string', 'description': 'Optional YYYY-MM-DD (today or tomorrow).'},
                'limit': {'type': 'integer', 'minimum': 1, 'maximum': 15, 'description': 'Max briefings to return (default: 8, max: 15).'},
            },
            'additionalProperties': False,
        },
        'annotations': {'readOnlyHint': True, 'destructiveHint': False, 'idempotentHint': True, 'openWorldHint': False},
    },
    {
        'name': 'get_verified_roi_guide',
        'title': 'Get Verified Historical ROI & CLV Performance Guide',
        'description': (
            'Return aggregated PicklyPro historical ROI, hit rate, profit units, and Closing Line Value '
            'by sport, grade, and market (Match Winner TOP, Totals/BTTS, Fan Favourites, and '
            'Dropping Odds model summary) so you prioritize the highest-edge markets.'
        ),
        'inputSchema': {
            'type': 'object',
            'properties': {
                'sport': {'type': 'string', 'description': 'Optional sport filter.'},
            },
            'additionalProperties': False,
        },
        'annotations': {'readOnlyHint': True, 'destructiveHint': False, 'idempotentHint': True, 'openWorldHint': False},
    },
]

VIP_MCP_INSTRUCTIONS = (
    'You are connected to the authenticated PicklyPro VIP Quant Analytics server with 8 live data tools. '
    'Always inspect today unlocked Grade A picks (get_vip_grade_a_slate / get_vip_totals_btts) '
    'and verified ROI performance (get_verified_roi_guide) first. '
    'Use search_today_matches for the full 9-sport board, get_vip_dropping_odds_and_consensus for '
    'Smart Money steam and Fan Favourites, get_daily_coupons_and_fortress for AKO3/AKO7 coupons, '
    'Twierdza picks, and AI Analyst verdicts, get_lineups_and_editorial_briefings for confirmed '
    'injuries and newsroom briefings, and get_match_deep_dive for a full 360-degree dossier. '
    'When the user asks which matches to play, cross-verify each candidate with live web search '
    '(late injuries, starting goalies/lineups, rest/back-to-back travel, weather, sharp Pinnacle movement), '
    'respect floorOdds and adverse CLV warnings, and deliver a disciplined PLAY / PASS verdict with '
    'Quarter-Kelly stake sizing (1-2% bankroll). Never invent odds or claim guaranteed outcomes.'
)


def _cors_headers(extra: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    headers = {
        'Access-Control-Allow-Origin': '*',
        'Access-Control-Allow-Methods': 'GET, POST, DELETE, OPTIONS',
        'Access-Control-Allow-Headers': 'Authorization, Content-Type, Accept, Mcp-Session-Id',
        'Cache-Control': 'private, no-store, max-age=0',
    }
    if extra:
        headers.update(extra)
    return headers


def _allowed_slate_dates() -> set[str]:
    today = datetime.now(timezone.utc).date()
    return {
        (today - timedelta(days=1)).isoformat(),
        today.isoformat(),
        (today + timedelta(days=1)).isoformat(),
    }


def _normalize_requested_date(raw_date: Any) -> Optional[str]:
    if not raw_date:
        return None
    ds = str(raw_date).strip()[:10]
    if ds in _allowed_slate_dates():
        return ds
    return datetime.now(timezone.utc).date().isoformat()


def register_routes(
    app: Flask,
    *,
    require_auth: Callable,
    get_supabase: Callable[[], Any],
    resolve_entitlements: Callable[..., Dict[str, Any]],
    load_matches_for_date: Callable[[str], List[Dict[str, Any]]],
    get_latest_date: Callable[[], Optional[str]],
) -> None:
    """Register OAuth 2.1, VIP MCP key management, and `/mcp/vip` routes on *app*."""

    def _store_token(
        user_id: str,
        user_email: Optional[str],
        raw_token: str,
        token_kind: str,
        label: str = 'Default',
        ttl_seconds: Optional[int] = None,
    ) -> Dict[str, Any]:
        th = _hash_token(raw_token)
        prefix = raw_token[:14]
        created_at = _now_iso()
        expires_at = (
            (datetime.now(timezone.utc) + timedelta(seconds=ttl_seconds)).isoformat()
            if ttl_seconds
            else None
        )
        sb = get_supabase()
        if sb is not None:
            saved = sb.insert_vip_mcp_token(
                user_id=user_id,
                user_email=user_email,
                token_hash=th,
                token_kind=token_kind,
                token_prefix=prefix,
                label=label,
                expires_at=expires_at,
            )
            if saved is not None:
                return saved
        row = {
            'id': secrets.token_hex(12),
            'user_id': str(user_id),
            'user_email': (user_email or '').strip().lower() or None,
            'token_hash': th,
            'token_kind': token_kind,
            'token_prefix': prefix,
            'label': (label or 'Default')[:80],
            'expires_at': expires_at,
            'revoked_at': None,
            'last_used_at': None,
            'created_at': created_at,
        }
        with _mem_lock:
            _mem_tokens[th] = row
        return row

    def _lookup_token(raw_token: str) -> Optional[Dict[str, Any]]:
        if not raw_token:
            return None
        th = _hash_token(raw_token)
        sb = get_supabase()
        if sb is not None:
            row = sb.get_vip_mcp_token_by_hash(th)
            if row:
                if _is_expired(row.get('expires_at')):
                    return None
                return row
        with _mem_lock:
            row = _mem_tokens.get(th)
            if not row or row.get('revoked_at'):
                return None
            if _is_expired(row.get('expires_at')):
                return None
            return dict(row)

    def _touch_token(raw_token: str) -> None:
        th = _hash_token(raw_token)
        sb = get_supabase()
        if sb is not None:
            sb.touch_vip_mcp_token(th)
        with _mem_lock:
            if th in _mem_tokens:
                _mem_tokens[th]['last_used_at'] = _now_iso()

    def _list_user_tokens(user_id: str) -> List[Dict[str, Any]]:
        sb = get_supabase()
        if sb is not None:
            rows = sb.list_active_vip_mcp_tokens(user_id)
            if rows is not None:
                return rows
        with _mem_lock:
            out = []
            for r in _mem_tokens.values():
                if r.get('user_id') == str(user_id) and not r.get('revoked_at') and not _is_expired(r.get('expires_at')):
                    out.append({
                        'id': r.get('id'),
                        'token_kind': r.get('token_kind'),
                        'token_prefix': r.get('token_prefix'),
                        'label': r.get('label'),
                        'expires_at': r.get('expires_at'),
                        'last_used_at': r.get('last_used_at'),
                        'created_at': r.get('created_at'),
                    })
            return sorted(out, key=lambda x: str(x.get('created_at') or ''), reverse=True)

    def _revoke_user_tokens(user_id: str, token_kind: Optional[str] = None) -> None:
        sb = get_supabase()
        if sb is not None:
            sb.revoke_vip_mcp_tokens(user_id, token_kind=token_kind)
        now = _now_iso()
        with _mem_lock:
            for r in _mem_tokens.values():
                if r.get('user_id') == str(user_id) and not r.get('revoked_at'):
                    if token_kind is None or r.get('token_kind') == token_kind:
                        r['revoked_at'] = now

    def _revoke_token_hash(raw_token: str) -> None:
        th = _hash_token(raw_token)
        sb = get_supabase()
        if sb is not None:
            sb.revoke_vip_mcp_token_by_hash(th)
        with _mem_lock:
            if th in _mem_tokens:
                _mem_tokens[th]['revoked_at'] = _now_iso()

    def _authenticate_vip_bearer() -> Tuple[Optional[Dict[str, Any]], Optional[Any]]:
        """Validate Bearer token + LIVE VIP/Owner entitlement on every MCP request."""
        auth_header = (request.headers.get('Authorization') or '').strip()
        if not auth_header.lower().startswith('bearer '):
            resp = make_response(jsonify({
                'error': 'unauthorized',
                'message': 'Authentication required. Connect with your PicklyPro VIP account.',
            }), 401)
            for k, v in _cors_headers({
                'WWW-Authenticate': (
                    f'Bearer realm="PicklyPro VIP MCP", '
                    f'resource_metadata="{SITE_ORIGIN}/.well-known/oauth-protected-resource/mcp/vip"'
                )
            }).items():
                resp.headers[k] = v
            return None, resp

        raw_token = auth_header[7:].strip()
        tok = _lookup_token(raw_token)
        if not tok or tok.get('token_kind') == 'oauth_refresh':
            resp = make_response(jsonify({
                'error': 'invalid_token',
                'message': 'VIP MCP token is invalid, revoked, or expired. Re-authenticate at https://picklypro.com/vip-mcp.',
            }), 401)
            for k, v in _cors_headers({
                'WWW-Authenticate': (
                    f'Bearer realm="PicklyPro VIP MCP", error="invalid_token", '
                    f'resource_metadata="{SITE_ORIGIN}/.well-known/oauth-protected-resource/mcp/vip"'
                )
            }).items():
                resp.headers[k] = v
            return None, resp

        user_id = str(tok.get('user_id') or '')
        user_email = tok.get('user_email')
        ent = resolve_entitlements(user_id, user_email, refresh=False)
        if not ent.get('mcpAccess'):
            resp = make_response(jsonify({
                'error': 'VIP_SUBSCRIPTION_REQUIRED',
                'message': (
                    'Active PicklyPro VIP Monthly subscription required. '
                    'Your VIP access expired or your account is not on the VIP plan. '
                    'Renew or upgrade at https://picklypro.com/pricing.'
                ),
                'upgradeUrl': f'{SITE_ORIGIN}/pricing',
            }), 403)
            for k, v in _cors_headers().items():
                resp.headers[k] = v
            return None, resp

        ok_rate, usage = _check_rate_limit(user_id, bool(ent.get('isOwner')))
        if not ok_rate:
            resp = make_response(jsonify({
                'error': 'rate_limit_exceeded',
                'message': 'VIP MCP rate limit reached. Please wait before sending more queries.',
                'usage': usage,
            }), 429)
            for k, v in _cors_headers({'Retry-After': '300'}).items():
                resp.headers[k] = v
            return None, resp

        _touch_token(raw_token)
        return {'user_id': user_id, 'user_email': user_email, 'entitlements': ent, 'usage': usage}, None

    # -----------------------------------------------------------------------
    # Tool helpers (remote-first reads for fresh data between Heroku deploys)
    # -----------------------------------------------------------------------
    def _load_results_json(rel_path: str) -> Any:
        """Read ``results/<rel_path>`` via raw GitHub when remote mode is active, else local disk."""
        try:
            import top_feed
        except Exception:
            return None
        norm_rel = rel_path.replace('\\', '/').lstrip('/')
        local_path = os.path.join(top_feed.RESULTS_DIR, *norm_rel.split('/'))
        if top_feed._remote_auto(top_feed.RESULTS_DIR):
            got = top_feed._remote_json(norm_rel)
            if got is not top_feed._MISS and got is not None:
                return got
        return top_feed._read_json(local_path)

    def _compact_article(art: Dict[str, Any]) -> Dict[str, Any]:
        return {
            'slug': art.get('slug'),
            'date': art.get('date'),
            'sport': art.get('sport'),
            'league': art.get('league'),
            'home': art.get('home'),
            'away': art.get('away'),
            'headline': art.get('headline'),
            'deck': art.get('deck'),
            'tacticalAngle': art.get('tacticalAngle'),
            'keyTakeaways': art.get('keyTakeaways'),
            'verdictSummary': art.get('verdictSummary'),
            'modelPick': art.get('modelPick'),
            'decisionManager': art.get('decisionManager'),
            'availability': art.get('availability'),
        }

    def _load_lineups_snapshot() -> Dict[str, Any]:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'outputs', 'lineups_latest.json')
        try:
            with open(path, 'r', encoding='utf-8') as fh:
                data = json.load(fh)
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _flatten_fan_picks(ff_data: Dict[str, Any], dates_filter: set[str], sport_f: str, cap: int = 25) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        for d in (ff_data.get('days') or []):
            d_date = str(d.get('date') or '')
            if dates_filter and d_date not in dates_filter:
                continue
            sports_map = d.get('sports') or {}
            if not isinstance(sports_map, dict):
                continue
            for sp_key, block in sports_map.items():
                if sport_f and sport_f != 'all' and str(sp_key).lower() != sport_f:
                    continue
                for p in ((block or {}).get('picks') or []):
                    if not isinstance(p, dict):
                        continue
                    out.append({'date': d_date, 'sport': p.get('sport') or sp_key, **p})
                    if len(out) >= cap:
                        return out
        return out

    def _enrich_dropping_events(events: List[Dict[str, Any]], req_date: str) -> List[Dict[str, Any]]:
        if not events:
            return events
        try:
            import odds_movement as om
            cmp_rows = om.compare_dropping(events, om.our_picks(req_date))
            for ev, row in zip(events, cmp_rows):
                ev['ourRelation'] = row.get('relation')
                ev['ourPick'] = row.get('ourPick')
                ev['ourSource'] = row.get('ourSource')
        except Exception as exc:
            logger.debug('dropping comparison skipped in VIP MCP: %s', exc)
        return events

    def _load_filtered_dropping(req_date: Optional[str], sport_f: str, min_drop: float = 0.0, cap: int = 25) -> Tuple[Optional[str], List[Dict[str, Any]], Any]:
        try:
            import dropping_odds_feed
            df = dropping_odds_feed.load_dropping_odds(
                date=req_date,
                sport=(sport_f if sport_f and sport_f != 'all' else None),
            ) or {}
        except Exception as exc:
            logger.debug('dropping_odds_feed unavailable in VIP MCP: %s', exc)
            return req_date, [], None
        eff_date = str(df.get('date') or req_date or '') or None
        raw_events = [
            dict(ev) for ev in (df.get('events') or [])
            if isinstance(ev, dict) and abs(float(ev.get('dropPct') or 0)) >= min_drop
        ][:cap]
        if eff_date:
            _enrich_dropping_events(raw_events, eff_date)
        return eff_date, raw_events, df.get('model')

    def _extract_availability_alerts(avail_raw: Any, sport_f: str, team_q: str, cap: int = 25) -> List[Dict[str, Any]]:
        if not isinstance(avail_raw, dict):
            return []
        alerts: List[Dict[str, Any]] = []
        tq = team_q.strip().lower()
        for key, rec in avail_raw.items():
            if not isinstance(rec, dict):
                continue
            sp = str(rec.get('sport') or key.split('|')[0] or '').lower()
            if sport_f and sport_f != 'all' and sp != sport_f:
                continue
            if tq and tq not in str(key).lower():
                continue
            board = str(rec.get('board') or '').lower()
            has_risk = bool(rec.get('top_block') or rec.get('netStars') or rec.get('netKey') or board in ('skip', 'drop', 'warn', 'downgrade'))
            if not has_risk and not tq:
                continue
            alerts.append({
                'matchKey': key,
                'sport': sp,
                'status': rec.get('status'),
                'board': rec.get('board'),
                'confirmed': bool(rec.get('confirmed')),
                'topBlock': bool(rec.get('top_block')),
                'netStars': rec.get('netStars'),
                'netKey': rec.get('netKey'),
                'aiSummary': rec.get('aiSummary'),
                'checkedAt': rec.get('checkedAt'),
            })
            if len(alerts) >= cap:
                break
        return alerts

    # -----------------------------------------------------------------------
    # Tool execution (strictly current/tomorrow slate + aggregated ROI)
    # -----------------------------------------------------------------------
    def _run_vip_tool(name: str, args: Dict[str, Any]) -> Dict[str, Any]:
        allowed_dates = _allowed_slate_dates()
        today_str = datetime.now(timezone.utc).date().isoformat()
        latest_date = get_latest_date() or today_str

        if name == 'get_vip_grade_a_slate':
            from top_feed import load_top
            data = load_top(is_subscriber=True)
            req_date = _normalize_requested_date(args.get('date'))
            sport_f = str(args.get('sport') or '').strip().lower()
            include_b = bool(args.get('include_grade_b', False))
            allowed_grades = {'A', 'B'} if include_b else {'A'}
            days_out = []
            for d in (data.get('days') or []):
                d_date = str(d.get('date') or '')
                if req_date and d_date != req_date:
                    continue
                if not req_date and d_date not in allowed_dates:
                    continue
                picks = []
                for p in (d.get('picks') or []):
                    g = str(p.get('grade') or '').upper()
                    if g not in allowed_grades:
                        continue
                    if sport_f and sport_f != 'all' and str(p.get('sport') or '').lower() != sport_f:
                        continue
                    picks.append(p)
                if picks:
                    days_out.append({'date': d_date, 'count': len(picks), 'picks': picks[:25]})
            return {
                'tier': 'VIP_UNLOCKED',
                'source': f'{SITE_ORIGIN}/top',
                'requestedDate': req_date or 'today_and_tomorrow',
                'sportFilter': sport_f or 'all',
                'days': days_out,
                'gradeASummary': ((data.get('byGrade') or {}).get('A') or {}).get('summary'),
            }

        if name == 'search_today_matches':
            req_date = _normalize_requested_date(args.get('date')) or latest_date
            sport_f = str(args.get('sport') or '').strip().lower()
            grade_f = str(args.get('grade') or 'A').strip().upper()
            only_qual = bool(args.get('only_qualifying', False))
            q = str(args.get('query') or '').strip().lower()
            min_o = args.get('min_odds')
            max_o = args.get('max_odds')
            limit = max(1, min(40, int(args.get('limit') or 15)))
            rows = load_matches_for_date(req_date) or []
            out = []
            for m in rows:
                sp = str(m.get('sport') or '').lower()
                if sport_f and sport_f != 'all' and sp != sport_f:
                    continue
                if only_qual and not m.get('qualifies'):
                    continue
                g = str(m.get('predictionGrade') or '').upper()
                if grade_f != 'ALL' and g != grade_f:
                    continue
                home = str(m.get('homeTeam') or '')
                away = str(m.get('awayTeam') or '')
                league = str(m.get('league') or '')
                if q and q not in f'{home} {away} {league}'.lower():
                    continue
                pick_side = (m.get('scoring') or {}).get('pick')
                odds = m.get('odds') or {}
                po = odds.get('home') if pick_side == '1' else (odds.get('away') if pick_side == '2' else None)
                if min_o is not None and (po is None or float(po) < float(min_o)):
                    continue
                if max_o is not None and (po is None or float(po) > float(max_o)):
                    continue
                out.append({
                    'date': req_date,
                    'time': m.get('time'),
                    'sport': sp,
                    'league': league,
                    'country': m.get('country'),
                    'match': f'{home} vs {away}',
                    'qualifies': bool(m.get('qualifies')),
                    'predictionGrade': g,
                    'pickSide': pick_side,
                    'pickTeam': home if pick_side == '1' else (away if pick_side == '2' else None),
                    'pickedOdds': po,
                    'odds': odds,
                    'scoring': m.get('scoring'),
                    'forebet': m.get('forebet'),
                    'sofascore': m.get('sofascore'),
                    'form': m.get('form'),
                    'homeForm': m.get('homeForm'),
                    'awayForm': m.get('awayForm'),
                    'formAdvantage': m.get('formAdvantage'),
                    'h2h': m.get('h2h'),
                    'availability': m.get('availability'),
                    'availabilityInfo': m.get('availabilityInfo'),
                    'oddsMove': m.get('oddsMove'),
                    'teamNews': m.get('teamNews'),
                    'gemini': m.get('gemini'),
                })
                if len(out) >= limit:
                    break
            return {
                'tier': 'VIP_UNLOCKED',
                'date': req_date,
                'count': len(out),
                'matches': out,
            }

        if name == 'get_match_deep_dive':
            mq = str(args.get('match_query') or '').strip().lower()
            if not mq:
                raise ValueError('match_query is required')
            req_date = _normalize_requested_date(args.get('date')) or latest_date
            sport_f = str(args.get('sport') or '').strip().lower()
            tokens = [t for t in mq.replace(' vs ', ' ').split() if len(t) >= 2]

            def _matches_q(text: str) -> bool:
                low = text.lower()
                return mq in low or (bool(tokens) and all(t in low for t in tokens[:2]))

            board_hits = []
            for m in (load_matches_for_date(req_date) or []):
                if sport_f and sport_f != 'all' and str(m.get('sport') or '').lower() != sport_f:
                    continue
                label = f"{m.get('homeTeam') or ''} vs {m.get('awayTeam') or ''} {m.get('league') or ''}"
                if _matches_q(label):
                    board_hits.append(m)
                    if len(board_hits) >= 3:
                        break

            top_hits = []
            try:
                from top_feed import load_top
                for d in (load_top(is_subscriber=True).get('days') or []):
                    if str(d.get('date') or '') not in allowed_dates:
                        continue
                    for p in (d.get('picks') or []):
                        if sport_f and sport_f != 'all' and str(p.get('sport') or '').lower() != sport_f:
                            continue
                        if _matches_q(str(p.get('match') or '')):
                            top_hits.append({'date': d.get('date'), **p})
            except Exception:
                pass

            totals_hits = []
            try:
                import totals_feed
                for d in (totals_feed.load_totals(is_subscriber=True).get('days') or []):
                    if str(d.get('date') or '') not in allowed_dates:
                        continue
                    for p in (d.get('picks') or []):
                        if sport_f and sport_f != 'all' and str(p.get('sport') or '').lower() != sport_f:
                            continue
                        label = f"{p.get('home') or ''} vs {p.get('away') or ''}"
                        if _matches_q(label):
                            totals_hits.append({'date': d.get('date'), **p})
            except Exception:
                pass

            dropping_hits = []
            _, drop_all, _ = _load_filtered_dropping(req_date, sport_f, min_drop=0.0, cap=100)
            for ev in drop_all:
                label = f"{ev.get('homeTeam') or ''} vs {ev.get('awayTeam') or ''} {ev.get('league') or ''}"
                if _matches_q(label):
                    dropping_hits.append(ev)
                    if len(dropping_hits) >= 5:
                        break

            fan_hits = []
            try:
                import fan_feed
                ff = fan_feed.load_fan(
                    is_subscriber=True,
                    sport=(sport_f if sport_f and sport_f != 'all' else None),
                    public_open=True,
                ) or {}
                for p in _flatten_fan_picks(ff, allowed_dates, sport_f, cap=200):
                    label = f"{p.get('match') or ''} {p.get('home') or ''} {p.get('away') or ''}"
                    if _matches_q(label):
                        fan_hits.append(p)
                        if len(fan_hits) >= 5:
                            break
            except Exception:
                pass

            ai_raw = _load_results_json(f'ai_analyst_{req_date}.json')
            ai_hits = []
            if isinstance(ai_raw, list):
                for row in ai_raw:
                    if not isinstance(row, dict):
                        continue
                    if sport_f and sport_f != 'all' and str(row.get('sport') or '').lower() != sport_f:
                        continue
                    if _matches_q(f"{row.get('match') or ''} {row.get('pick') or ''}"):
                        ai_hits.append(row)
                        if len(ai_hits) >= 5:
                            break

            tw_raw = _load_results_json(f'twierdza_{req_date}.json')
            fortress_hits = []
            if isinstance(tw_raw, list):
                for row in tw_raw:
                    if not isinstance(row, dict):
                        continue
                    if sport_f and sport_f != 'all' and str(row.get('sport') or '').lower() != sport_f:
                        continue
                    if _matches_q(f"{row.get('match') or ''} {row.get('pick') or ''}"):
                        fortress_hits.append(row)
                        if len(fortress_hits) >= 5:
                            break

            editorial_hits = []
            try:
                import articles_feed
                arts = articles_feed.load_articles(
                    is_subscriber=True,
                    sport=(sport_f if sport_f and sport_f != 'all' else None),
                    query=str(args.get('match_query') or '').strip(),
                    limit=3,
                ) or {}
                editorial_hits = [_compact_article(a) for a in (arts.get('articles') or [])[:3]]
            except Exception:
                pass

            # Collect candidate team names + sport for lineups and team history lookups
            teams_to_check: List[Tuple[str, str]] = []
            if board_hits:
                bh = board_hits[0]
                sp_b = str(bh.get('sport') or sport_f or '')
                if bh.get('homeTeam'):
                    teams_to_check.append((str(bh['homeTeam']), sp_b))
                if bh.get('awayTeam'):
                    teams_to_check.append((str(bh['awayTeam']), sp_b))
            elif top_hits:
                th = top_hits[0]
                sp_t = str(th.get('sport') or sport_f or '')
                m_str = str(th.get('match') or '')
                if ' vs ' in m_str:
                    hp, ap = m_str.split(' vs ', 1)
                    teams_to_check.append((hp.strip(), sp_t))
                    teams_to_check.append((ap.strip(), sp_t))

            lineups_snap = _load_lineups_snapshot()
            lineup_entries: Dict[str, Any] = {}
            try:
                from tools import availability_sources as avs
                lookup_pairs = teams_to_check[:2] or [(str(args.get('match_query') or '').strip(), sport_f)]
                for tname, tsp in lookup_pairs:
                    if not tname:
                        continue
                    eff_sp = str(tsp or sport_f or '').strip().lower()
                    if eff_sp and eff_sp != 'all':
                        matched_key, players = avs.lookup_team_rows(lineups_snap, eff_sp, tname)
                    else:
                        teams_map = lineups_snap.get('teams') or {}
                        matched_key = avs.match_team(tname.lower(), teams_map) if teams_map else None
                        players = teams_map.get(matched_key, []) if matched_key else []
                    if matched_key:
                        lineup_entries[tname] = {
                            'matchedTeam': matched_key,
                            'sport': eff_sp or None,
                            'players': players,
                        }
            except Exception:
                pass

            kp_raw = _load_results_json(f'key_players_{req_date}.json')
            kp_matches: Dict[str, Any] = {}
            if isinstance(kp_raw, dict):
                for tname, _ in teams_to_check[:2]:
                    tl = tname.lower()
                    for k, v in kp_raw.items():
                        if tl and isinstance(v, dict) and tl in json.dumps(v, ensure_ascii=False).lower():
                            kp_matches[k] = v
                            if len(kp_matches) >= 4:
                                break

            team_history: Dict[str, Any] = {}
            if teams_to_check:
                try:
                    import team_feed
                    for tname, tsp in teams_to_check[:2]:
                        if tname and tsp:
                            status_code, body = team_feed.get_team(tname, tsp, limit=8)
                            if status_code == 200 and isinstance(body, dict):
                                team_history[tname] = {
                                    'form': body.get('form'),
                                    'home': body.get('home'),
                                    'away': body.get('away'),
                                    'last': body.get('last'),
                                    'ourPicks': body.get('ourPicks'),
                                }
                except Exception:
                    pass

            return {
                'tier': 'VIP_UNLOCKED',
                'query': args.get('match_query'),
                'date': req_date,
                'matchWinnerBoard': board_hits[:3],
                'topPicks': top_hits[:3],
                'totalsAndBtts': totals_hits[:5],
                'droppingOdds': dropping_hits[:5],
                'fanFavourites': fan_hits[:5],
                'aiAnalystVerdicts': ai_hits[:5],
                'fortressEntries': fortress_hits[:5],
                'editorialBriefings': editorial_hits,
                'lineupsAndInjuries': {
                    'lineups': lineup_entries,
                    'keyPlayers': kp_matches,
                },
                'teamHistory': team_history,
            }

        if name == 'get_vip_totals_btts':
            import totals_feed
            data = totals_feed.load_totals(is_subscriber=True) or {}
            req_date = _normalize_requested_date(args.get('date'))
            sport_f = str(args.get('sport') or '').strip().lower()
            mkt_f = str(args.get('market') or 'all').strip().lower()
            grade_f = str(args.get('grade') or 'A').strip().upper()
            days_out = []
            for d in (data.get('days') or []):
                d_date = str(d.get('date') or '')
                if req_date and d_date != req_date:
                    continue
                if not req_date and d_date not in allowed_dates:
                    continue
                picks = []
                for p in (d.get('picks') or []):
                    if sport_f and sport_f != 'all' and str(p.get('sport') or '').lower() != sport_f:
                        continue
                    if mkt_f != 'all' and str(p.get('market') or '').lower() != mkt_f:
                        continue
                    if grade_f != 'ALL' and str(p.get('grade') or '').upper() != grade_f:
                        continue
                    picks.append(p)
                if picks:
                    days_out.append({'date': d_date, 'count': len(picks), 'picks': picks[:20]})
            return {
                'tier': 'VIP_UNLOCKED',
                'source': f'{SITE_ORIGIN}/totals',
                'days': days_out,
                'record': data.get('record'),
            }

        if name == 'get_vip_dropping_odds_and_consensus':
            req_date = _normalize_requested_date(args.get('date'))
            sport_f = str(args.get('sport') or '').strip().lower()
            min_drop = float(args.get('min_drop_pct') if args.get('min_drop_pct') is not None else 10.0)
            drop_date, drops, drop_model = _load_filtered_dropping(req_date, sport_f, min_drop=min_drop, cap=25)
            fan_favs: List[Dict[str, Any]] = []
            fan_record: Any = None
            try:
                import fan_feed
                ff = fan_feed.load_fan(
                    is_subscriber=True,
                    sport=(sport_f if sport_f and sport_f != 'all' else None),
                    date=req_date,
                    public_open=True,
                ) or {}
                dates_filter = {req_date} if req_date else allowed_dates
                fan_favs = _flatten_fan_picks(ff, dates_filter, sport_f, cap=25)
                fan_record = ff.get('record')
            except Exception as exc:
                logger.debug('fan_feed unavailable in VIP MCP: %s', exc)
            return {
                'tier': 'VIP_UNLOCKED',
                'date': drop_date or req_date or 'latest',
                'smartMoneyDropsCount': len(drops),
                'smartMoneyDrops': drops,
                'droppingOddsModel': drop_model,
                'fanFavouritesCount': len(fan_favs),
                'fanFavouritesConsensus': fan_favs,
                'fanFavouritesRecord': fan_record,
            }

        if name == 'get_daily_coupons_and_fortress':
            req_date = _normalize_requested_date(args.get('date')) or latest_date
            sport_f = str(args.get('sport') or '').strip().lower()
            verdict_f = str(args.get('ai_verdict') or 'GRAJ').strip().upper()

            coupons_raw = _load_results_json(f'coupons/coupons_{req_date}.json')
            coupons_out: Dict[str, Any] = {'date': req_date, 'available': False}
            if isinstance(coupons_raw, dict):
                c_map = coupons_raw.get('coupons') or {}
                ako_all_obj = c_map.get('AKO_WSZYSTKIE')
                ako_all_count = len(ako_all_obj.get('legs') or []) if isinstance(ako_all_obj, dict) else (len(ako_all_obj) if isinstance(ako_all_obj, list) else 0)
                coupons_out = {
                    'date': coupons_raw.get('date') or req_date,
                    'generated': coupons_raw.get('generated'),
                    'formRule': coupons_raw.get('form_rule'),
                    'available': True,
                    'AKO3': c_map.get('AKO3'),
                    'AKO7': c_map.get('AKO7'),
                    'akoAllCount': ako_all_count,
                }

            tw_raw = _load_results_json(f'twierdza_{req_date}.json')
            fortress_picks: List[Dict[str, Any]] = []
            if isinstance(tw_raw, list):
                for row in tw_raw:
                    if not isinstance(row, dict):
                        continue
                    if sport_f and sport_f != 'all' and str(row.get('sport') or '').lower() != sport_f:
                        continue
                    fortress_picks.append(row)
                    if len(fortress_picks) >= 25:
                        break

            ai_raw = _load_results_json(f'ai_analyst_{req_date}.json')
            ai_rows: List[Dict[str, Any]] = []
            if isinstance(ai_raw, list):
                for row in ai_raw:
                    if not isinstance(row, dict):
                        continue
                    if sport_f and sport_f != 'all' and str(row.get('sport') or '').lower() != sport_f:
                        continue
                    rv = str(row.get('verdict') or '').strip().upper()
                    if verdict_f != 'ALL' and rv != verdict_f:
                        continue
                    ai_rows.append(row)
                ai_rows.sort(
                    key=lambda r: (
                        float((r.get('decisionManager') or {}).get('approveProb') or 0.0),
                        float(r.get('confidence') or 0.0),
                    ),
                    reverse=True,
                )
            return {
                'tier': 'VIP_UNLOCKED',
                'date': req_date,
                'sportFilter': sport_f or 'all',
                'aiVerdictFilter': verdict_f,
                'coupons': coupons_out,
                'fortressCount': len(fortress_picks),
                'fortressPicks': fortress_picks,
                'aiAnalystCount': len(ai_rows[:25]),
                'aiAnalystShortlist': ai_rows[:25],
            }

        if name == 'get_lineups_and_editorial_briefings':
            req_date = _normalize_requested_date(args.get('date')) or latest_date
            sport_f = str(args.get('sport') or '').strip().lower()
            team_q = str(args.get('team') or '').strip()
            limit = max(1, min(15, int(args.get('limit') or 8)))

            snap = _load_lineups_snapshot()
            lineups_out: Dict[str, Any] = {
                'date': snap.get('date'),
                'updatedAt': snap.get('updatedAt'),
                'sourcesCount': snap.get('sourcesCount', 0),
                'teamsCount': snap.get('teamsCount', 0),
                'playersCount': snap.get('playersCount', 0),
                'sources': snap.get('sources', {}),
            }
            if team_q:
                try:
                    from tools import availability_sources as avs
                    if sport_f and sport_f != 'all':
                        matched_key, players = avs.lookup_team_rows(snap, sport_f, team_q)
                    else:
                        teams_map = snap.get('teams') or {}
                        matched_key = avs.match_team(team_q.lower(), teams_map) if teams_map else None
                        players = teams_map.get(matched_key, []) if matched_key else []
                except Exception:
                    matched_key, players = None, []
                lineups_out['team'] = matched_key
                lineups_out['sport'] = sport_f if (sport_f and sport_f != 'all') else None
                lineups_out['players'] = players

            avail_raw = _load_results_json(f'availability_{req_date}.json')
            lineups_out['availabilityAlerts'] = _extract_availability_alerts(avail_raw, sport_f, team_q, cap=25)

            briefings: List[Dict[str, Any]] = []
            try:
                import articles_feed
                arts = articles_feed.load_articles(
                    is_subscriber=True,
                    sport=(sport_f if sport_f and sport_f != 'all' else None),
                    query=(team_q or None),
                    limit=limit,
                ) or {}
                briefings = [_compact_article(a) for a in (arts.get('articles') or [])[:limit]]
            except Exception as exc:
                logger.debug('articles_feed unavailable in VIP MCP: %s', exc)

            return {
                'tier': 'VIP_UNLOCKED',
                'date': req_date,
                'lineupsSnapshot': lineups_out,
                'editorialBriefingsCount': len(briefings),
                'editorialBriefings': briefings,
            }

        if name == 'get_verified_roi_guide':
            sport_f = str(args.get('sport') or '').strip().lower()
            from top_feed import load_top
            top_data = load_top(is_subscriber=True) or {}
            by_grade = top_data.get('byGrade') or {}
            ga_by_sport = (by_grade.get('A') or {}).get('bySport') or {}
            if sport_f and sport_f != 'all':
                ga_by_sport = {k: v for k, v in ga_by_sport.items() if k.lower() == sport_f}
            totals_record = {}
            try:
                import totals_feed
                totals_record = (totals_feed.load_totals(is_subscriber=True) or {}).get('record') or {}
            except Exception:
                pass
            fan_record = None
            try:
                import fan_feed
                fan_record = (fan_feed.load_fan(
                    is_subscriber=True,
                    sport=(sport_f if sport_f and sport_f != 'all' else None),
                    public_open=True,
                ) or {}).get('record')
            except Exception:
                pass
            drop_model = None
            try:
                import dropping_odds_feed
                drop_model = (dropping_odds_feed.load_dropping_odds(
                    sport=(sport_f if sport_f and sport_f != 'all' else None),
                ) or {}).get('model')
            except Exception:
                pass
            return {
                'tier': 'VIP_UNLOCKED',
                'matchWinnerTop': {
                    'all': top_data.get('summary'),
                    'gradeA': (by_grade.get('A') or {}).get('summary'),
                    'gradeABySport': ga_by_sport,
                    'gradeB': (by_grade.get('B') or {}).get('summary'),
                },
                'totalsAndBttsSeparateLedger': {
                    'byMarket': totals_record.get('byMarket'),
                    'byGrade': totals_record.get('byGrade'),
                },
                'fanFavouritesRecord': fan_record,
                'droppingOddsModel': drop_model,
                'guidance': (
                    'Prioritize proven positive-ROI Grade A segments (Hockey, Football 2.00-2.20, '
                    'Basketball, Volleyball >=1.35, Football O/U, BTTS YES, Tennis Sets O/U). '
                    'Avoid picks below floorOdds or with sharp adverse Pinnacle drift (CLV <= -6%).'
                ),
            }

        raise ValueError(f'Unknown VIP MCP tool: {name}')

    # -----------------------------------------------------------------------
    # OAuth 2.1 Discovery (RFC 9728 + RFC 8414) & DCR (RFC 7591)
    # -----------------------------------------------------------------------
    @app.route('/.well-known/oauth-protected-resource', methods=['GET', 'OPTIONS'])
    @app.route('/.well-known/oauth-protected-resource/mcp/vip', methods=['GET', 'OPTIONS'])
    def vip_oauth_protected_resource():
        if request.method == 'OPTIONS':
            return make_response('', 204, _cors_headers())
        return make_response(jsonify({
            'resource': MCP_RESOURCE_URL,
            'authorization_servers': [SITE_ORIGIN],
            'scopes_supported': ['vip:read'],
            'bearer_methods_supported': ['header'],
            'resource_documentation': f'{SITE_ORIGIN}/vip-mcp',
        }), 200, _cors_headers())

    @app.route('/.well-known/oauth-authorization-server', methods=['GET', 'OPTIONS'])
    def vip_oauth_authorization_server():
        if request.method == 'OPTIONS':
            return make_response('', 204, _cors_headers())
        return make_response(jsonify({
            'issuer': SITE_ORIGIN,
            'authorization_endpoint': f'{SITE_ORIGIN}/oauth/authorize',
            'token_endpoint': f'{SITE_ORIGIN}/oauth/token',
            'registration_endpoint': f'{SITE_ORIGIN}/oauth/register',
            'revocation_endpoint': f'{SITE_ORIGIN}/oauth/revoke',
            'response_types_supported': ['code'],
            'grant_types_supported': ['authorization_code', 'refresh_token'],
            'code_challenge_methods_supported': ['S256'],
            'token_endpoint_auth_methods_supported': ['none', 'client_secret_post'],
            'scopes_supported': ['vip:read'],
        }), 200, _cors_headers())

    @app.route('/oauth/register', methods=['POST', 'OPTIONS'])
    def vip_oauth_register():
        if request.method == 'OPTIONS':
            return make_response('', 204, _cors_headers())
        body = request.get_json(silent=True) or {}
        redirect_uris = body.get('redirect_uris') or []
        if not isinstance(redirect_uris, list) or not redirect_uris:
            return make_response(jsonify({'error': 'invalid_client_metadata', 'error_description': 'redirect_uris required'}), 400, _cors_headers())
        cleaned_uris = []
        for u in redirect_uris[:10]:
            s = str(u or '').strip()
            if not _is_valid_redirect_uri(s):
                return make_response(jsonify({'error': 'invalid_redirect_uri'}), 400, _cors_headers())
            cleaned_uris.append(s)
        client_name = str(body.get('client_name') or 'AI MCP Client').strip()[:80]
        client_id = 'pp_client_' + hashlib.sha256(
            f"{client_name}|{'|'.join(sorted(cleaned_uris))}".encode('utf-8')
        ).hexdigest()[:20]
        return make_response(jsonify({
            'client_id': client_id,
            'client_name': client_name,
            'redirect_uris': cleaned_uris,
            'grant_types': ['authorization_code', 'refresh_token'],
            'response_types': ['code'],
            'token_endpoint_auth_method': 'none',
            'client_id_issued_at': int(time.time()),
        }), 201, _cors_headers())

    @app.route('/oauth/authorize', methods=['GET'])
    def vip_oauth_authorize():
        response_type = (request.args.get('response_type') or '').strip()
        client_id = (request.args.get('client_id') or '').strip()
        redirect_uri = (request.args.get('redirect_uri') or '').strip()
        code_challenge = (request.args.get('code_challenge') or '').strip()
        code_challenge_method = (request.args.get('code_challenge_method') or 'S256').strip()
        state = (request.args.get('state') or '').strip()
        scope = (request.args.get('scope') or 'vip:read').strip()

        if response_type != 'code' or not client_id or not _is_valid_redirect_uri(redirect_uri):
            return jsonify({'error': 'invalid_request', 'error_description': 'Valid response_type=code, client_id, and HTTPS redirect_uri required'}), 400
        if not code_challenge or code_challenge_method != 'S256':
            return jsonify({'error': 'invalid_request', 'error_description': 'PKCE S256 code_challenge is required'}), 400

        qs = urlencode({
            'client_id': client_id,
            'redirect_uri': redirect_uri,
            'code_challenge': code_challenge,
            'code_challenge_method': code_challenge_method,
            'state': state,
            'scope': scope,
        })
        return redirect(f'{SITE_ORIGIN}/vip-mcp/authorize?{qs}', code=302)

    @app.route('/api/vip-mcp/oauth/approve', methods=['POST'])
    @require_auth
    def vip_oauth_approve():
        user_id = getattr(request, 'user_id', 'anonymous')
        user_email = getattr(request, 'user_email', None)
        ent = resolve_entitlements(user_id, user_email, refresh=False)
        if not ent.get('mcpAccess'):
            return jsonify({
                'error': 'VIP_SUBSCRIPTION_REQUIRED',
                'message': 'An active PicklyPro VIP Monthly subscription is required to connect AI MCP.',
            }), 403

        body = request.get_json(silent=True) or {}
        client_id = str(body.get('client_id') or '').strip()
        redirect_uri = str(body.get('redirect_uri') or '').strip()
        code_challenge = str(body.get('code_challenge') or '').strip()
        code_challenge_method = str(body.get('code_challenge_method') or 'S256').strip()
        state = str(body.get('state') or '').strip()
        scope = str(body.get('scope') or 'vip:read').strip()

        if not client_id or not _is_valid_redirect_uri(redirect_uri) or not code_challenge or code_challenge_method != 'S256':
            return jsonify({'error': 'invalid_request'}), 400

        code = _sign_payload({
            'typ': 'vip_oauth_code',
            'uid': str(user_id),
            'em': (user_email or '').strip().lower() or None,
            'cid': client_id,
            'ruri': redirect_uri,
            'cc': code_challenge,
            'sc': scope,
            'exp': int(time.time()) + AUTH_CODE_TTL_S,
            'nonce': secrets.token_hex(12),
        })
        sep = '&' if '?' in redirect_uri else '?'
        params = {'code': code}
        if state:
            params['state'] = state
        return jsonify({'redirectUrl': f'{redirect_uri}{sep}{urlencode(params)}'})

    @app.route('/oauth/token', methods=['POST', 'OPTIONS'])
    def vip_oauth_token():
        if request.method == 'OPTIONS':
            return make_response('', 204, _cors_headers())
        body = request.get_json(silent=True) or request.form.to_dict() or {}
        grant_type = str(body.get('grant_type') or '').strip()

        if grant_type == 'authorization_code':
            code = str(body.get('code') or '').strip()
            redirect_uri = str(body.get('redirect_uri') or '').strip()
            code_verifier = str(body.get('code_verifier') or '').strip()
            client_id = str(body.get('client_id') or '').strip()
            payload = _verify_payload(code)
            if not payload or payload.get('typ') != 'vip_oauth_code':
                return make_response(jsonify({'error': 'invalid_grant', 'error_description': 'Invalid authorization code'}), 400, _cors_headers())
            if int(payload.get('exp') or 0) < int(time.time()):
                return make_response(jsonify({'error': 'invalid_grant', 'error_description': 'Authorization code expired'}), 400, _cors_headers())
            if redirect_uri and payload.get('ruri') != redirect_uri:
                return make_response(jsonify({'error': 'invalid_grant', 'error_description': 'redirect_uri mismatch'}), 400, _cors_headers())
            if client_id and payload.get('cid') != client_id:
                return make_response(jsonify({'error': 'invalid_grant', 'error_description': 'client_id mismatch'}), 400, _cors_headers())
            if not code_verifier or not hmac.compare_digest(_pkce_s256(code_verifier), str(payload.get('cc') or '')):
                return make_response(jsonify({'error': 'invalid_grant', 'error_description': 'PKCE verification failed'}), 400, _cors_headers())

            nonce = str(payload.get('nonce') or '')
            now_ts = time.time()
            with _mem_lock:
                for k in [k for k, exp_t in _used_code_nonces.items() if exp_t < now_ts]:
                    _used_code_nonces.pop(k, None)
                if nonce in _used_code_nonces:
                    return make_response(jsonify({'error': 'invalid_grant', 'error_description': 'Authorization code already used'}), 400, _cors_headers())
                _used_code_nonces[nonce] = float(payload.get('exp') or (now_ts + AUTH_CODE_TTL_S))

            user_id = str(payload.get('uid') or '')
            user_email = payload.get('em')
            ent = resolve_entitlements(user_id, user_email, refresh=False)
            if not ent.get('mcpAccess'):
                return make_response(jsonify({'error': 'access_denied', 'error_description': 'VIP subscription inactive'}), 403, _cors_headers())

            access_token = f'pp_vip_oa_{secrets.token_hex(24)}'
            refresh_token = f'pp_vip_or_{secrets.token_hex(24)}'
            label = f"OAuth ({payload.get('cid', 'client')[:18]})"
            _store_token(user_id, user_email, access_token, 'oauth_access', label=label, ttl_seconds=ACCESS_TOKEN_TTL_S)
            _store_token(user_id, user_email, refresh_token, 'oauth_refresh', label=label, ttl_seconds=REFRESH_TOKEN_TTL_S)
            return make_response(jsonify({
                'access_token': access_token,
                'token_type': 'Bearer',
                'expires_in': ACCESS_TOKEN_TTL_S,
                'refresh_token': refresh_token,
                'scope': payload.get('sc') or 'vip:read',
            }), 200, _cors_headers())

        if grant_type == 'refresh_token':
            refresh_raw = str(body.get('refresh_token') or '').strip()
            tok = _lookup_token(refresh_raw)
            if not tok or tok.get('token_kind') != 'oauth_refresh':
                return make_response(jsonify({'error': 'invalid_grant', 'error_description': 'Invalid or revoked refresh_token'}), 400, _cors_headers())
            user_id = str(tok.get('user_id') or '')
            user_email = tok.get('user_email')
            ent = resolve_entitlements(user_id, user_email, refresh=False)
            if not ent.get('mcpAccess'):
                _revoke_token_hash(refresh_raw)
                return make_response(jsonify({'error': 'invalid_grant', 'error_description': 'VIP subscription expired'}), 403, _cors_headers())
            access_token = f'pp_vip_oa_{secrets.token_hex(24)}'
            _store_token(user_id, user_email, access_token, 'oauth_access', label=tok.get('label') or 'OAuth', ttl_seconds=ACCESS_TOKEN_TTL_S)
            return make_response(jsonify({
                'access_token': access_token,
                'token_type': 'Bearer',
                'expires_in': ACCESS_TOKEN_TTL_S,
                'refresh_token': refresh_raw,
                'scope': 'vip:read',
            }), 200, _cors_headers())

        return make_response(jsonify({'error': 'unsupported_grant_type'}), 400, _cors_headers())

    @app.route('/oauth/revoke', methods=['POST', 'OPTIONS'])
    def vip_oauth_revoke():
        if request.method == 'OPTIONS':
            return make_response('', 204, _cors_headers())
        body = request.get_json(silent=True) or request.form.to_dict() or {}
        raw_token = str(body.get('token') or '').strip()
        if raw_token:
            _revoke_token_hash(raw_token)
        return make_response('', 200, _cors_headers())

    # -----------------------------------------------------------------------
    # VIP Self-Service Key Management API (for /vip-mcp UI)
    # -----------------------------------------------------------------------
    @app.route('/api/vip-mcp/status', methods=['GET'])
    @require_auth
    def vip_mcp_status():
        user_id = getattr(request, 'user_id', 'anonymous')
        user_email = getattr(request, 'user_email', None)
        force_refresh = request.args.get('refresh', '').strip().lower() in ('1', 'true', 'yes')
        ent = resolve_entitlements(user_id, user_email, refresh=force_refresh)
        has_access = bool(ent.get('mcpAccess'))
        keys = _list_user_tokens(user_id) if has_access else []
        return jsonify({
            'mcpAccess': has_access,
            'isVip': bool(ent.get('isVip')),
            'isOwner': bool(ent.get('isOwner')),
            'plan': ent.get('plan'),
            'status': ent.get('status'),
            'currentPeriodEnd': ent.get('current_period_end'),
            'endpoint': MCP_RESOURCE_URL,
            'activeKeys': keys,
            'rateLimit': _rate_usage(user_id, bool(ent.get('isOwner'))),
        })

    @app.route('/api/vip-mcp/keys', methods=['POST'])
    @require_auth
    def vip_mcp_create_key():
        user_id = getattr(request, 'user_id', 'anonymous')
        user_email = getattr(request, 'user_email', None)
        ent = resolve_entitlements(user_id, user_email, refresh=False)
        if not ent.get('mcpAccess'):
            return jsonify({
                'error': 'VIP_SUBSCRIPTION_REQUIRED',
                'message': 'Upgrade to PicklyPro VIP Monthly ($39.99/mo) to generate an AI MCP key.',
            }), 403
        body = request.get_json(silent=True) or {}
        label = str(body.get('label') or 'Gemini / AI Client').strip()[:80]
        # 1 active personal API key per user to deter sharing
        _revoke_user_tokens(user_id, token_kind='api_key')
        raw_key = f'pp_vip_{secrets.token_hex(24)}'
        saved = _store_token(user_id, user_email, raw_key, 'api_key', label=label, ttl_seconds=None)
        return jsonify({
            'token': raw_key,
            'prefix': saved.get('token_prefix') or raw_key[:14],
            'label': label,
            'createdAt': saved.get('created_at') or _now_iso(),
            'endpoint': MCP_RESOURCE_URL,
        }), 201

    @app.route('/api/vip-mcp/keys', methods=['DELETE'])
    @require_auth
    def vip_mcp_revoke_keys():
        user_id = getattr(request, 'user_id', 'anonymous')
        _revoke_user_tokens(user_id, token_kind=None)
        return jsonify({'revoked': True})

    # -----------------------------------------------------------------------
    # Authenticated Streamable HTTP VIP MCP Endpoint (/mcp/vip)
    # -----------------------------------------------------------------------
    @app.route('/mcp/vip', methods=['GET', 'POST', 'OPTIONS'])
    @app.route('/mcp/vip/', methods=['GET', 'POST', 'OPTIONS'])
    def vip_mcp_endpoint():
        if request.method == 'OPTIONS':
            return make_response('', 204, _cors_headers())

        ctx, err_resp = _authenticate_vip_bearer()
        if err_resp is not None:
            return err_resp

        if request.method == 'GET':
            return make_response(jsonify({
                'name': 'picklypro-vip',
                'version': '1.0.0',
                'protocolVersion': MCP_PROTOCOL_VERSION,
                'transport': 'streamable-http',
                'endpoint': MCP_RESOURCE_URL,
                'tier': 'owner' if ctx['entitlements'].get('isOwner') else 'vip',
                'tools': [{'name': t['name'], 'title': t['title'], 'description': t['description']} for t in VIP_MCP_TOOLS],
            }), 200, _cors_headers())

        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return make_response(jsonify({
                'jsonrpc': '2.0', 'id': None, 'error': {'code': -32700, 'message': 'Parse error'},
            }), 400, _cors_headers())

        req_id = body.get('id')
        method = body.get('method')

        if method == 'notifications/initialized':
            return make_response('', 202, _cors_headers())

        if method == 'ping':
            return make_response(jsonify({'jsonrpc': '2.0', 'id': req_id, 'result': {}}), 200, _cors_headers())

        if method == 'initialize':
            return make_response(jsonify({
                'jsonrpc': '2.0',
                'id': req_id,
                'result': {
                    'protocolVersion': MCP_PROTOCOL_VERSION,
                    'capabilities': {'tools': {'listChanged': False}},
                    'serverInfo': {'name': 'picklypro-vip', 'version': '1.0.0'},
                    'instructions': VIP_MCP_INSTRUCTIONS,
                },
            }), 200, _cors_headers())

        if method == 'tools/list':
            return make_response(jsonify({
                'jsonrpc': '2.0',
                'id': req_id,
                'result': {'tools': VIP_MCP_TOOLS},
            }), 200, _cors_headers())

        if method == 'tools/call':
            params = body.get('params') or {}
            tool_name = params.get('name')
            tool_args = params.get('arguments') or {}
            try:
                payload = _run_vip_tool(str(tool_name or ''), tool_args if isinstance(tool_args, dict) else {})
                return make_response(jsonify({
                    'jsonrpc': '2.0',
                    'id': req_id,
                    'result': {
                        'content': [{'type': 'text', 'text': json.dumps(payload, ensure_ascii=False, indent=2)}],
                        'structuredContent': payload,
                        'isError': False,
                    },
                }), 200, _cors_headers())
            except Exception as exc:
                return make_response(jsonify({
                    'jsonrpc': '2.0',
                    'id': req_id,
                    'result': {
                        'content': [{'type': 'text', 'text': str(exc)}],
                        'isError': True,
                    },
                }), 200, _cors_headers())

        return make_response(jsonify({
            'jsonrpc': '2.0',
            'id': req_id,
            'error': {'code': -32601, 'message': f'Method not found: {method}'},
        }), 200, _cors_headers())
