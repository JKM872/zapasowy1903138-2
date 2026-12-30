"""
BigOne API Server
=================
Flask API do serwowania danych meczów dla frontendu React.

Endpoints:
- GET /api/matches?date=2024-12-16&sport=football
- GET /api/sports - lista dostępnych sportów
- GET /api/dates - lista dostępnych dat

Run:
    python api_server.py
    
Server: http://localhost:5000
"""

import os
import gzip
import hashlib
import json
import glob
import math
import logging
from datetime import datetime, timedelta
from typing import Optional
from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS

# ---------------------------------------------------------------------------
# Structured logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    format='%(asctime)s %(levelname)-8s [%(name)s] %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S',
    level=logging.DEBUG if os.environ.get('FLASK_ENV') == 'development' else logging.INFO,
)
logger = logging.getLogger('api_server')

# Auth middleware, security shield & subscription store
from auth_middleware import require_auth, optional_auth, auth_is_configured, firebase_auth_configured
import api_security
import subscription_store
from tools import pro_vault

# ---------------------------------------------------------------------------
# Per-sport minimum odds thresholds (same as qualification_gate; hard floor 1.35)
# ---------------------------------------------------------------------------
GLOBAL_MIN_ODDS = 1.35
SPORT_MIN_ODDS = {
    'football': 1.50,
    'basketball': 1.35,
    'handball': 1.45,
    'volleyball': 1.35,
    'hockey': 1.50,
    'tennis': 1.35,
    'table_tennis': 1.35,
    'table-tennis': 1.35,
    'baseball': 1.40,
}
SPORT_MIN_ODDS_FALLBACK = GLOBAL_MIN_ODDS


def _passes_sport_odds_threshold(sport, home_odds, away_odds):
    """Return True when BOTH home AND away odds meet the sport's threshold (>= 1.35)."""
    threshold = max(SPORT_MIN_ODDS.get(sport, SPORT_MIN_ODDS_FALLBACK), GLOBAL_MIN_ODDS)
    ho_ok = False
    ao_ok = False
    try:
        if home_odds is not None:
            ho_ok = float(home_odds) >= threshold
    except (ValueError, TypeError):
        pass
    try:
        if away_odds is not None:
            ao_ok = float(away_odds) >= threshold
    except (ValueError, TypeError):
        pass
    return ho_ok and ao_ok


def safe_value(val, default=None):
    """
    Zamienia NaN na None, zwraca default dla brakujących wartości.
    Zapobiega wyświetlaniu 'nan' w interfejsie użytkownika.
    """
    if val is None:
        return default
    if isinstance(val, float) and math.isnan(val):
        return default
    return val

# Import Supabase manager for user bets
try:
    from supabase_manager import SupabaseManager
    supabase = SupabaseManager()
    SUPABASE_AVAILABLE = True
except Exception as e:
    logger.warning('Supabase not available: %s', e)
    supabase = None
    SUPABASE_AVAILABLE = False

# ---------------------------------------------------------------------------
# Stripe (weekly $5 subscription — unlocks Grade A predictions)
# All secrets come from environment; never hardcode keys.
# ---------------------------------------------------------------------------
STRIPE_SECRET_KEY = os.environ.get('STRIPE_SECRET_KEY', '')
STRIPE_PRICE_ID = os.environ.get('STRIPE_PRICE_ID', '')
STRIPE_PRICE_ID_WEEKLY = os.environ.get('STRIPE_PRICE_ID_WEEKLY', '') or STRIPE_PRICE_ID
STRIPE_PRICE_ID_MONTHLY = os.environ.get('STRIPE_PRICE_ID_MONTHLY', '') or STRIPE_PRICE_ID
STRIPE_PRICE_ID_QUARTERLY = os.environ.get('STRIPE_PRICE_ID_QUARTERLY', '') or STRIPE_PRICE_ID_MONTHLY or STRIPE_PRICE_ID
STRIPE_PRICE_ID_VIP = os.environ.get('STRIPE_PRICE_ID_VIP', '')
VIP_MONTHLY_AMOUNT_CENTS = 3999
VIP_PRICE_LOOKUP_KEY = 'picklypro_vip_monthly_3999'
DEFAULT_VIP_TAX_CODE = os.environ.get('STRIPE_VIP_TAX_CODE', 'txcd_10103100').strip() or 'txcd_10103100'
DEFAULT_VIP_TAX_BEHAVIOR = os.environ.get('STRIPE_VIP_TAX_BEHAVIOR', 'inclusive').strip() or 'inclusive'
_vip_price_cache: dict = {'id': None, 'checked_at': 0.0}
STRIPE_WEBHOOK_SECRET = os.environ.get('STRIPE_WEBHOOK_SECRET', '')
STRIPE_MANAGED_PAYMENTS = os.environ.get('STRIPE_MANAGED_PAYMENTS', '1').strip().lower() not in ('0', 'false', 'no', 'off')
FRONTEND_URL = (os.environ.get('FRONTEND_URL', '') or 'http://localhost:3000').rstrip('/')
try:
    import stripe as _stripe
    if STRIPE_SECRET_KEY:
        _stripe.api_key = STRIPE_SECRET_KEY
        STRIPE_AVAILABLE = True
    else:
        STRIPE_AVAILABLE = False
        logger.warning('Stripe not configured: STRIPE_SECRET_KEY is empty')
except Exception as e:  # pragma: no cover - import guard
    logger.warning('Stripe SDK not available: %s', e)
    _stripe = None
    STRIPE_AVAILABLE = False

# Holiday -50% promotion code (valid through end of holidays: Jan 1, 2027 UTC)
HOLIDAY_PROMO_CODE = 'HOLIDAY50'
HOLIDAY_COUPON_ID = 'PICKLY_HOLIDAY_50_2026'
HOLIDAY_PROMO_DISCOUNT_PCT = 50
HOLIDAY_PROMO_EXPIRES_ISO = '2027-01-01T23:59:59Z'
_holiday_promo_cache: dict = {'id': None, 'checked_at': 0.0}


def _holiday_promo_expires_dt():
    from datetime import timezone as _tz
    return datetime(2027, 1, 1, 23, 59, 59, tzinfo=_tz.utc)


def _is_vip_owner(email: str | None) -> bool:
    """Return True when email matches one of the configured owner/admin emails."""
    e = str(email or '').strip().lower()
    if not e or '@' not in e:
        return False
    owners: set[str] = set()
    for var in ('VIP_OWNER_EMAILS', 'MCP_OWNER_EMAILS', 'ADMIN_EMAILS', 'OWNER_EMAIL', 'EMAIL_RECIPIENT'):
        raw = os.environ.get(var, '')
        for part in raw.split(','):
            cleaned = part.strip().lower()
            if cleaned and '@' in cleaned:
                owners.add(cleaned)
    return e in owners


def _resolve_vip_tax_settings() -> tuple[str, str]:
    """Inherit tax_code and tax_behavior from an existing Pro price, falling back to Managed Payments defaults."""
    tax_code = DEFAULT_VIP_TAX_CODE
    tax_behavior = DEFAULT_VIP_TAX_BEHAVIOR
    if not STRIPE_AVAILABLE or _stripe is None or not hasattr(_stripe, 'Price') or not hasattr(_stripe.Price, 'retrieve'):
        return tax_code, tax_behavior
    for candidate in (STRIPE_PRICE_ID_MONTHLY, STRIPE_PRICE_ID_WEEKLY, STRIPE_PRICE_ID_QUARTERLY, STRIPE_PRICE_ID):
        pid = str(candidate or '').strip()
        if not pid:
            continue
        try:
            ref_price = _stripe.Price.retrieve(pid, expand=['product'])
            ref_beh = getattr(ref_price, 'tax_behavior', None) if not isinstance(ref_price, dict) else ref_price.get('tax_behavior')
            if ref_beh in ('inclusive', 'exclusive'):
                tax_behavior = str(ref_beh)
            ref_prod = getattr(ref_price, 'product', None) if not isinstance(ref_price, dict) else ref_price.get('product')
            if ref_prod is not None and not isinstance(ref_prod, str):
                ref_tc = getattr(ref_prod, 'tax_code', None) if not isinstance(ref_prod, dict) else ref_prod.get('tax_code')
                if ref_tc:
                    tax_code = str(ref_tc)
            if tax_code and tax_behavior in ('inclusive', 'exclusive'):
                return tax_code, tax_behavior
        except Exception:
            continue
    return tax_code, tax_behavior


def _ensure_vip_price_tax_ready(price_obj, target_tax_code: str, target_tax_behavior: str) -> str:
    """Ensure the VIP product has a Managed Payments tax_code and the price has inclusive/exclusive tax_behavior."""
    def _get(obj, key, default=None):
        if obj is None:
            return default
        if isinstance(obj, dict):
            return obj.get(key, default)
        return getattr(obj, key, default)

    price_id = str(_get(price_obj, 'id', '') or '').strip()
    if not price_id:
        return ''
    price_beh = _get(price_obj, 'tax_behavior')
    prod_obj = _get(price_obj, 'product')
    prod_id = ''
    prod_tc = None

    if isinstance(prod_obj, str):
        prod_id = prod_obj.strip()
        if prod_id and hasattr(_stripe, 'Product') and hasattr(_stripe.Product, 'retrieve'):
            try:
                loaded_prod = _stripe.Product.retrieve(prod_id)
                prod_tc = _get(loaded_prod, 'tax_code')
            except Exception as exc:
                logger.debug('Could not retrieve Stripe VIP product %s: %s', prod_id, exc)
    elif prod_obj is not None:
        prod_id = str(_get(prod_obj, 'id', '') or '').strip()
        prod_tc = _get(prod_obj, 'tax_code')

    if prod_id and not prod_tc and hasattr(_stripe, 'Product') and hasattr(_stripe.Product, 'modify'):
        try:
            _stripe.Product.modify(prod_id, tax_code=target_tax_code)
            logger.info('Updated Stripe VIP product %s with tax_code=%s', prod_id, target_tax_code)
        except Exception as exc:
            logger.warning('Could not set tax_code on Stripe VIP product %s: %s', prod_id, exc)

    if price_beh not in ('inclusive', 'exclusive'):
        updated = False
        if hasattr(_stripe, 'Price') and hasattr(_stripe.Price, 'modify'):
            try:
                _stripe.Price.modify(price_id, tax_behavior=target_tax_behavior)
                updated = True
                logger.info('Updated Stripe VIP price %s with tax_behavior=%s', price_id, target_tax_behavior)
            except Exception as exc:
                logger.warning('Could not update tax_behavior on Stripe VIP price %s (%s); creating replacement price', price_id, exc)
        if not updated and prod_id and hasattr(_stripe, 'Price') and hasattr(_stripe.Price, 'create'):
            try:
                replacement = _stripe.Price.create(
                    product=prod_id,
                    unit_amount=VIP_MONTHLY_AMOUNT_CENTS,
                    currency='usd',
                    recurring={'interval': 'month'},
                    tax_behavior=target_tax_behavior,
                    lookup_key=VIP_PRICE_LOOKUP_KEY,
                    transfer_lookup_key=True,
                    metadata={'plan': 'vip'},
                )
                new_pid = str(_get(replacement, 'id', '') or '').strip()
                if new_pid:
                    try:
                        if hasattr(_stripe.Price, 'modify'):
                            _stripe.Price.modify(price_id, active=False)
                    except Exception:
                        pass
                    price_id = new_pid
            except Exception as exc:
                logger.warning('Could not create replacement Stripe VIP price: %s', exc)
    return price_id


def _ensure_vip_price_id() -> str:
    """Idempotently resolve or create the Stripe recurring $39.99/mo VIP AI MCP Price."""
    import time as _time
    now_mono = _time.monotonic()
    env_price = (os.environ.get('STRIPE_PRICE_ID_VIP') or STRIPE_PRICE_ID_VIP or '').strip()
    if env_price:
        if _vip_price_cache['id'] == env_price and (now_mono - _vip_price_cache['checked_at']) < 3600.0:
            return env_price
        if STRIPE_AVAILABLE and _stripe is not None and hasattr(_stripe, 'Price') and hasattr(_stripe.Price, 'retrieve'):
            try:
                target_tax_code, target_tax_behavior = _resolve_vip_tax_settings()
                loaded = _stripe.Price.retrieve(env_price, expand=['product'])
                repaired = _ensure_vip_price_tax_ready(loaded, target_tax_code, target_tax_behavior)
                if repaired:
                    _vip_price_cache.update(id=repaired, checked_at=now_mono)
                    return repaired
            except Exception as exc:
                logger.debug('Skipping tax verification for env STRIPE_PRICE_ID_VIP %s: %s', env_price, exc)
        _vip_price_cache.update(id=env_price, checked_at=now_mono)
        return env_price
    if not STRIPE_AVAILABLE or _stripe is None:
        return ''
    if _vip_price_cache['id'] and (now_mono - _vip_price_cache['checked_at']) < 3600.0:
        return str(_vip_price_cache['id'])
    try:
        target_tax_code, target_tax_behavior = _resolve_vip_tax_settings()
        listed = _stripe.Price.list(lookup_keys=[VIP_PRICE_LOOKUP_KEY], active=True, expand=['data.product'], limit=1)
        items = getattr(listed, 'data', None) or (listed.get('data') if isinstance(listed, dict) else None) or []
        if items:
            pid = _ensure_vip_price_tax_ready(items[0], target_tax_code, target_tax_behavior)
            if pid:
                _vip_price_cache.update(id=str(pid), checked_at=now_mono)
                return str(pid)
        prod = _stripe.Product.create(
            name='PicklyPro VIP Monthly (Grade A + AI MCP)',
            description='Full Grade A picks, Smart Money alerts, and exclusive authenticated AI MCP access for Gemini, Claude, and ChatGPT.',
            tax_code=target_tax_code,
            metadata={'plan': 'vip'},
        )
        prod_id = prod.id if hasattr(prod, 'id') else prod.get('id')
        price = _stripe.Price.create(
            product=prod_id,
            unit_amount=VIP_MONTHLY_AMOUNT_CENTS,
            currency='usd',
            recurring={'interval': 'month'},
            tax_behavior=target_tax_behavior,
            lookup_key=VIP_PRICE_LOOKUP_KEY,
            metadata={'plan': 'vip'},
        )
        pid = price.id if hasattr(price, 'id') else price.get('id')
        if pid:
            _vip_price_cache.update(id=str(pid), checked_at=now_mono)
            return str(pid)
    except Exception as exc:
        logger.warning('Could not ensure Stripe VIP Monthly price: %s', exc)
    return ''


def _vip_price_ids() -> set[str]:
    out = set()
    for candidate in (os.environ.get('STRIPE_PRICE_ID_VIP'), STRIPE_PRICE_ID_VIP, _vip_price_cache.get('id')):
        if candidate and str(candidate).strip():
            out.add(str(candidate).strip())
    return out


def _is_holiday_promo_window(now=None) -> bool:
    from datetime import timezone as _tz
    cur = now or datetime.now(_tz.utc)
    return cur <= _holiday_promo_expires_dt()


def _ensure_holiday_promo_code():
    """Idempotently ensure Stripe Coupon + PromotionCode HOLIDAY50 (-50% once) exist and return its id."""
    import time as _time
    if not STRIPE_AVAILABLE or _stripe is None or not _is_holiday_promo_window():
        return None
    now_mono = _time.monotonic()
    if _holiday_promo_cache['id'] and (now_mono - _holiday_promo_cache['checked_at']) < 900.0:
        return _holiday_promo_cache['id']
    try:
        listed = _stripe.PromotionCode.list(code=HOLIDAY_PROMO_CODE, active=True, limit=1)
        items = getattr(listed, 'data', None) or (listed.get('data') if isinstance(listed, dict) else None) or []
        if items:
            pid = items[0].id if hasattr(items[0], 'id') else items[0].get('id')
            if pid:
                _holiday_promo_cache.update(id=pid, checked_at=now_mono)
                return pid

        expires_ts = int(_holiday_promo_expires_dt().timestamp())
        try:
            _stripe.Coupon.retrieve(HOLIDAY_COUPON_ID)
        except Exception:
            _stripe.Coupon.create(
                id=HOLIDAY_COUPON_ID,
                percent_off=HOLIDAY_PROMO_DISCOUNT_PCT,
                duration='once',
                name='Holiday 50% Off First Period',
                redeem_by=expires_ts,
            )

        try:
            pc = _stripe.PromotionCode.create(
                coupon=HOLIDAY_COUPON_ID,
                code=HOLIDAY_PROMO_CODE,
                expires_at=expires_ts,
                active=True,
            )
        except Exception:
            # Newer Stripe API versions accept promotion={type:'coupon', coupon:...}
            pc = _stripe.PromotionCode.create(
                promotion={'type': 'coupon', 'coupon': HOLIDAY_COUPON_ID},
                code=HOLIDAY_PROMO_CODE,
                expires_at=expires_ts,
                active=True,
            )
        pid = pc.id if hasattr(pc, 'id') else (pc.get('id') if isinstance(pc, dict) else None)
        if pid:
            _holiday_promo_cache.update(id=pid, checked_at=now_mono)
        return pid
    except Exception as exc:
        logger.warning('Could not ensure Stripe holiday promo code %s: %s', HOLIDAY_PROMO_CODE, exc)
        return None

# Import ESPN API client for live scores
try:
    from espn_api_client import ESPNAPIClient
    espn_client = ESPNAPIClient()
    ESPN_AVAILABLE = True
except Exception as e:
    logger.warning('ESPN API not available: %s', e)
    espn_client = None
    ESPN_AVAILABLE = False

# Live scores cache (30 second TTL)
_live_scores_cache: dict = {'data': [], 'timestamp': 0}

app = Flask(__name__)
import re as _re
_cors_origins: list = [
    'http://localhost:3000',
    'http://localhost:5000',
    'https://pickly-dashboard.vercel.app',
    _re.compile(r'^https://pickly-dashboard(-[a-z0-9-]+)?\.vercel\.app$'),
    'https://pickly-67e87ed00f70.herokuapp.com',
    'https://picklypro.com',
    'https://www.picklypro.com',
]
for _extra_origin in (os.environ.get('CORS_ALLOWED_ORIGINS') or '').split(','):
    _extra_origin = _extra_origin.strip().rstrip('/')
    if _extra_origin and _extra_origin != '*' and _extra_origin not in _cors_origins:
        _cors_origins.append(_extra_origin)

CORS(app, origins=_cors_origins)  # Strict CORS allowlist (never wildcard in production)
api_security.install_security(app)


# ---------------------------------------------------------------------------
# Global error handlers
# ---------------------------------------------------------------------------
@app.errorhandler(404)
def not_found(_e):
    return jsonify({'error': 'Not found'}), 404


@app.errorhandler(500)
def internal_error(e):
    logger.exception('Unhandled server error')
    return jsonify({'error': 'Internal server error'}), 500


@app.after_request
def log_request(response):
    if request.path.startswith('/api/'):
        logger.info('%s %s %s', request.method, request.path, response.status_code)
    return response


@app.after_request
def gzip_json_response(response):
    if (
        response.status_code != 200
        or response.direct_passthrough
        or 'Content-Encoding' in response.headers
        or response.mimetype != 'application/json'
        or 'gzip' not in (request.headers.get('Accept-Encoding') or '').lower()
    ):
        return response
    body = response.get_data()
    if len(body) < 1024:
        return response
    gz = gzip.compress(body, compresslevel=5)
    response.set_data(gz)
    response.headers['Content-Encoding'] = 'gzip'
    response.headers['Content-Length'] = str(len(gz))
    vary = response.headers.get('Vary') or ''
    if 'accept-encoding' not in vary.lower():
        response.headers['Vary'] = f'{vary}, Accept-Encoding' if vary else 'Accept-Encoding'
    return response

# Directory with scraper results
RESULTS_DIR = os.path.join(os.path.dirname(__file__), 'results')

# Sport mappings
SPORT_INFO = {
    'football': {'name': 'Football', 'icon': 'MdSportsSoccer'},
    'basketball': {'name': 'Basketball', 'icon': 'MdSportsBasketball'},
    'volleyball': {'name': 'Volleyball', 'icon': 'MdSportsVolleyball'},
    'handball': {'name': 'Handball', 'icon': 'MdSportsHandball'},
    'hockey': {'name': 'Hockey', 'icon': 'MdSportsHockey'},
    'tennis': {'name': 'Tennis', 'icon': 'MdSportsTennis'}
}


def _latest_local_date():
    """Newest YYYY-MM-DD found in a real match file in results/, or None.

    Ignores non-match files (fanvote_*, status_top_*, availability_*, top_*)
    so tomorrow's fanvote file never hides today's scraped matches.
    """
    import re
    pattern = re.compile(r'(\d{4}-\d{2}-\d{2})')
    dates = set()
    for f in glob.glob(os.path.join(RESULTS_DIR, '*.json')):
        if _sport_from_filename(f) is None:
            continue
        m = pattern.search(os.path.basename(f))
        if m:
            dates.add(m.group(1))
    return max(dates) if dates else None


def _sub_dict(match, key):
    # Nested fields (odds, h2h, sofascore...) are sometimes a number or string;
    # calling .get on them crashed /api/stats with a 500.
    val = match.get(key)
    return val if isinstance(val, dict) else {}


_MATCH_FILE_RE = __import__('re').compile(
    r'^matches_\d{4}-\d{2}-\d{2}_([a-z_]+?)(?:_forebet|_pickly|_aiscore_home|_aiscore_away|_aiscore)?\.json$')


def _sport_from_filename(path):
    """Sport key from a results file name, or None for non-match files."""
    m = _MATCH_FILE_RE.match(os.path.basename(path))
    return m.group(1) if m else None


def find_result_files(date_str=None, sport=None):
    """Find result JSON files matching criteria."""
    pattern = os.path.join(RESULTS_DIR, '*.json')
    files = glob.glob(pattern)
    
    results = []
    for f in files:
        basename = os.path.basename(f)
        # Expected format: matches_2024-12-16_football.json or similar
        if date_str and date_str not in basename:
            continue
        if sport and sport not in basename.lower():
            continue
        results.append(f)
    
    return results


def load_matches_from_file(filepath):
    """Load and parse matches from a JSON file."""
    try:
        # Use utf-8-sig to handle files with BOM (Byte Order Mark)
        with open(filepath, 'r', encoding='utf-8-sig') as f:
            data = json.load(f)
            
        # Handle different data structures
        if isinstance(data, list):
            return data
        elif isinstance(data, dict):
            if 'matches' in data:
                return data['matches']
            elif 'results' in data:
                return data['results']
            else:
                # Single match or nested structure
                return [data] if 'homeTeam' in data or 'home_team' in data else []
        return []
    except Exception as e:
        logger.error('Error loading %s: %s', filepath, e)
        return []


def normalize_supabase_match(row):
    """Normalize a Supabase predictions row to frontend format."""
    return {
        'id': row.get('id', 0),
        'homeTeam': row.get('home_team', ''),
        'awayTeam': row.get('away_team', ''),
        'time': row.get('match_time', ''),
        'date': row.get('match_date', ''),
        'league': row.get('league', ''),
        'country': '',
        'sport': row.get('sport', 'football'),
        'matchUrl': row.get('match_url', ''),
        'qualifies': row.get('qualifies', False),
        # H2H Data
        'h2h': {
            'home': row.get('livesport_h2h_home_wins') or 0,
            'draw': 0,
            'away': row.get('livesport_h2h_away_wins') or 0,
            'total': 5,
            'winRate': safe_value(row.get('livesport_win_rate'), 0),
        },
        # Form Data
        'homeForm': list(row.get('livesport_home_form') or '') if isinstance(row.get('livesport_home_form'), str) else (row.get('livesport_home_form') or []),
        'awayForm': list(row.get('livesport_away_form') or '') if isinstance(row.get('livesport_away_form'), str) else (row.get('livesport_away_form') or []),
        'homeFormHome': [],
        'awayFormAway': [],
        'formAdvantage': False,
        # Odds
        'odds': {
            'home': safe_value(row.get('forebet_home_odds')),
            'draw': safe_value(row.get('forebet_draw_odds')),
            'away': safe_value(row.get('forebet_away_odds')),
            'bookmaker': 'Forebet',
        } if row.get('forebet_home_odds') else None,
        # Forebet
        'forebet': {
            'prediction': row.get('forebet_prediction'),
            'probability': safe_value(row.get('forebet_probability')),
            'exactScore': None,
            'overUnder': None,
            'btts': None,
        } if row.get('forebet_prediction') else None,
        # SofaScore
        'sofascore': {
            'home': safe_value(row.get('sofascore_home_win_prob')),
            'draw': safe_value(row.get('sofascore_draw_prob')),
            'away': safe_value(row.get('sofascore_away_win_prob')),
            'votes': safe_value(row.get('sofascore_total_votes'), 0),
        } if row.get('sofascore_home_win_prob') else None,
        'sofascoreEventId': _sofa_event_id(row),
        # Gemini AI
        'gemini': {
            'prediction': row.get('gemini_prediction'),
            'confidence': safe_value(row.get('gemini_confidence')),
            'recommendation': row.get('gemini_recommendation'),
            'reasoning': row.get('gemini_reasoning'),
        } if row.get('gemini_prediction') else None,
        # Scoring engine output (numeric fields default to 0 to avoid null.toFixed in UI)
        'scoring': {
            'pick': row.get('scoring_pick', ''),
            'prob': safe_value(row.get('scoring_prob'), 0),
            'ev': safe_value(row.get('scoring_ev'), 0),
            'edge': safe_value(row.get('scoring_edge'), 0),
            'kelly': safe_value(row.get('scoring_kelly'), 0),
            'confidence': safe_value(row.get('scoring_confidence'), 0),
            'dataQuality': safe_value(row.get('scoring_data_quality'), 0),
        } if row.get('scoring_pick') else None,
        # Tennis metadata
        'tennis': {
            'surface': row.get('surface', ''),
            'rankingA': row.get('ranking_a'),
            'rankingB': row.get('ranking_b'),
            'probA': safe_value(row.get('scoring_prob_a')),
            'probB': safe_value(row.get('scoring_prob_b')),
        } if row.get('sport') == 'tennis' else None,
        # Top-level confidence: gemini > scoring > forebet
        'confidence': safe_value(row.get('gemini_confidence'))
                      or safe_value(row.get('scoring_confidence'))
                      or safe_value(row.get('forebet_probability'))
                      or 0,
        # Value bet: EV > 0 from scoring engine
        'value_bet': safe_value(row.get('scoring_ev'), 0) > 0,
        # Prediction grade A-F (basis for Grade A/B paywall)
        'predictionGrade': (str(row.get('prediction_grade')).strip().upper()
                            if row.get('prediction_grade') else None),
        # Focus team
        'focusTeam': 'home',
    }


def _resolve_ai_prediction(match):
    """Return AI prediction dict — use pre-computed or generate on the fly."""
    # Pre-computed in pipeline (preferred)
    ai = match.get('ai_prediction')
    if ai and isinstance(ai, dict) and ai.get('pick'):
        return ai
    # Generate on the fly for API-only requests
    try:
        from ai_prediction_engine import generate_ai_prediction
        return generate_ai_prediction(match).to_dict()
    except Exception:
        return None


def _sofa_event_id(match):
    """Extract the numeric SofaScore event id from a row's sofascore URL.

    Rows carry e.g. ``sofascore.url = https://www.sofascore.com/football/match/16439225``
    (or a flat ``sofascore_url``/``sofascore_event_id``). Returns int or None.
    """
    import re
    if not isinstance(match, dict):
        return None
    sub = _sub_dict(match, 'sofascore')
    for raw in (match.get('sofascore_event_id'), sub.get('eventId'), sub.get('event_id')):
        try:
            if raw is not None and not (isinstance(raw, float) and math.isnan(raw)):
                val = int(str(raw).strip())
                if val > 0:
                    return val
        except (TypeError, ValueError):
            pass
    for url in (sub.get('url'), match.get('sofascore_url')):
        if not isinstance(url, str) or 'sofascore' not in url.lower():
            continue
        # Prefer the "#id:123" fragment used by newer slug URLs, else trailing number
        m = re.search(r'#id:(\d+)', url) or re.search(r'/(\d+)/?(?:[?#]|$)', url)
        if m:
            return int(m.group(1))
    return None


def _h2h_struct(match, home, away):
    """h2h.meetings/last/edge/line from scraped h2h_last5 (no extra loads)."""
    import h2h_summary
    sub = _sub_dict(match, 'h2h')
    if sub.get('edge') is not None or sub.get('meetings'):
        s = {k: sub.get(k) for k in ('meetings', 'last', 'edge')}
        if not s['edge'] and s['meetings']:
            s = h2h_summary.summarize(s['meetings'], home, away)
    else:
        rows = match.get('h2h_last5')
        if isinstance(rows, str):
            try:
                import ast
                rows = ast.literal_eval(rows)
            except (ValueError, SyntaxError):
                rows = []
        s = h2h_summary.summarize(rows, home, away)
    s['meetings'] = s.get('meetings') or []
    s['line'] = h2h_summary.format_line(s, home, away)
    return s


def normalize_match(match):
    """Normalize match data to frontend format."""
    # Handle different key naming conventions
    
    # v4: Extract match time - prefer HH:MM format
    raw_time = match.get('time') or match.get('match_time', '')
    if raw_time and len(raw_time) > 5 and ':' in raw_time:
        # If it contains date+time like '19.02.2026 20:00', extract just the time
        parts = raw_time.strip().split()
        raw_time = parts[-1] if len(parts) > 1 else raw_time
    
    # v4: Build forebet with all 3 probabilities
    forebet_data = None
    if match.get('forebet_prediction') or match.get('forebet'):
        fb = _sub_dict(match, 'forebet')
        forebet_data = {
            'prediction': match.get('forebet_prediction') or fb.get('prediction'),
            'probability': safe_value(match.get('forebet_probability')) or safe_value(fb.get('probability')),
            'exactScore': match.get('forebet_exact_score') or match.get('forebet_score') or fb.get('exactScore'),
            'overUnder': match.get('forebet_over_under') or fb.get('overUnder'),
            'btts': match.get('forebet_btts') or fb.get('btts'),
            'homeProb': safe_value(match.get('forebet_home_prob')) or safe_value(fb.get('homeProb')),
            'drawProb': safe_value(match.get('forebet_draw_prob')) or safe_value(fb.get('drawProb')),
            'awayProb': safe_value(match.get('forebet_away_prob')) or safe_value(fb.get('awayProb')),
        }
    
    # v4: Build gemini from JSON files (was missing before!)
    gemini_data = None
    if match.get('gemini_prediction') or match.get('gemini'):
        gm = _sub_dict(match, 'gemini')
        gemini_data = {
            'prediction': match.get('gemini_prediction') or gm.get('prediction'),
            'confidence': safe_value(match.get('gemini_confidence')) or safe_value(gm.get('confidence')),
            'recommendation': match.get('gemini_recommendation') or gm.get('recommendation'),
            'reasoning': match.get('gemini_reasoning') or gm.get('reasoning'),
        }
    
    # Team logos – only the pre-resolved ones here. Network lookups happen in
    # `resolve_logos_for_page` AFTER pagination: this function runs for every
    # match in the day's files (1250 on 2026-08-02), so resolving here meant
    # ~2500 TheSportsDB requests before returning the first page. Measured cold:
    # 58 s for `per_page=3`, then 0.7 s once the cache was warm — which on Heroku
    # means the first request after a dyno restart exceeds the 30 s limit and
    # fails outright.
    home_team_val = match.get('home_team') or match.get('homeTeam', '')
    away_team_val = match.get('away_team') or match.get('awayTeam', '')
    home_logo = match.get('home_logo_url') or match.get('homeLogo') or ''
    away_logo = match.get('away_logo_url') or match.get('awayLogo') or ''
    sport_val = match.get('sport', 'football')
    league_val = match.get('league') or match.get('tournament', '')
    country_val = match.get('country', '')
    match_url_val = match.get('match_url') or match.get('url', '') or match.get('matchUrl', '')
    event_id_val = _event_id_from_match({
        **match,
        'matchUrl': match_url_val,
    })
    comp_type_val = match.get('competitionType') or match.get('competition_type')
    comp_cat_val = match.get('competitionCategory') or match.get('competition_category')
    if not comp_type_val or not comp_cat_val or comp_cat_val == 'unknown':
        comp_type_val, comp_cat_val = _resolve_competition_meta(sport_val, league_val, country_val, comp_type_val)

    return {
        'id': match.get('id') or hash(f"{home_team_val}_{away_team_val}"),
        'homeTeam': home_team_val,
        'awayTeam': away_team_val,
        'homeLogo': home_logo,
        'awayLogo': away_logo,
        # {url, source, license, author, attributionUrl}; set by resolve_logos_for_page
        'homeMedia': None,
        'awayMedia': None,
        'time': raw_time,
        'date': match.get('date') or match.get('match_date', ''),
        'league': league_val,
        'country': country_val,
        'sport': sport_val,
        'matchUrl': match_url_val,
        'eventId': event_id_val,
        'competitionType': comp_type_val,
        'competitionCategory': comp_cat_val,
        'standingsTableId': match.get('standingsTableId') or match.get('standings_table_id'),
        'homeLeagueTableId': match.get('homeLeagueTableId') or match.get('home_league_table_id'),
        'awayLeagueTableId': match.get('awayLeagueTableId') or match.get('away_league_table_id'),
        'qualifies': match.get('qualifies', False),
        # H2H Data
        'h2h': {
            'home': match.get('h2h_home_wins') or match.get('home_wins_in_h2h_last5') or _sub_dict(match, 'h2h').get('home', 0),
            'draw': match.get('h2h_draws') or _sub_dict(match, 'h2h').get('draw', 0),
            'away': match.get('h2h_away_wins') or match.get('away_wins_in_h2h_last5') or _sub_dict(match, 'h2h').get('away', 0),
            'total': match.get('h2h_total') or match.get('h2h_count') or _sub_dict(match, 'h2h').get('total', 0),
            'winRate': safe_value(match.get('h2h_win_rate')) or safe_value(match.get('win_rate')) or safe_value(_sub_dict(match, 'h2h').get('winRate', 0)),
            **_h2h_struct(match, home_team_val, away_team_val),
        },
        # Form Data
        'homeForm': match.get('home_form') or match.get('homeForm', []),
        'awayForm': match.get('away_form') or match.get('awayForm', []),
        'homeFormHome': match.get('home_form_home') or match.get('homeFormHome', []),
        'awayFormAway': match.get('away_form_away') or match.get('awayFormAway', []),
        'formAdvantage': match.get('form_advantage') or match.get('formAdvantage', False),
        # Odds - używamy _valid_odd() aby filtrować NaN oraz kursy <= 1.0
        'odds': {
            'home': _valid_odd(match.get('home_odds')) or _valid_odd(_sub_dict(match, 'odds').get('home')),
            'draw': _valid_odd(match.get('draw_odds')) or _valid_odd(_sub_dict(match, 'odds').get('draw')),
            'away': _valid_odd(match.get('away_odds')) or _valid_odd(_sub_dict(match, 'odds').get('away')),
            'bookmaker': match.get('odds_bookmaker') or _sub_dict(match, 'odds').get('bookmaker', 'Unknown'),
        },
        # Forebet - v4: includes all 3 probabilities
        'forebet': forebet_data,
        # SofaScore - używamy safe_value() aby filtrować NaN
        'sofascore': {
            'home': safe_value(match.get('sofascore_home_win_prob')) or safe_value(_sub_dict(match, 'sofascore').get('home')),
            'draw': safe_value(match.get('sofascore_draw_prob')) or safe_value(_sub_dict(match, 'sofascore').get('draw')),
            'away': safe_value(match.get('sofascore_away_win_prob')) or safe_value(_sub_dict(match, 'sofascore').get('away')),
            'votes': safe_value(match.get('sofascore_total_votes'), 0) or safe_value(_sub_dict(match, 'sofascore').get('votes'), 0),
        } if safe_value(match.get('sofascore_home_win_prob')) or match.get('sofascore') else None,
        # Official SofaScore widget embeds key off this id (null when unmatched)
        'sofascoreEventId': _sofa_event_id(match),
        # Gemini AI - v4: now included for JSON files too!
        'gemini': gemini_data,
        # Scoring engine output (passed through from JSON export)
        'scoring': match.get('scoring') or ({
            'pick': match.get('scoring_pick', ''),
            'prob': safe_value(match.get('scoring_prob'), 0),
            'ev': safe_value(match.get('scoring_ev'), 0),
            'edge': safe_value(match.get('scoring_edge'), 0),
            'kelly': safe_value(match.get('scoring_kelly'), 0),
            'confidence': safe_value(match.get('scoring_confidence'), 0),
            'dataQuality': safe_value(match.get('scoring_data_quality'), 0),
        } if match.get('scoring_pick') else None),
        # Tennis metadata (passed through from JSON export)
        'tennis': match.get('tennis') or ({
            'surface': match.get('surface', ''),
            'rankingA': match.get('ranking_a'),
            'rankingB': match.get('ranking_b'),
            'probA': safe_value(match.get('scoring_prob_a')),
            'probB': safe_value(match.get('scoring_prob_b')),
        } if match.get('sport') == 'tennis' else None),
        # Top-level confidence: gemini > scoring > forebet
        'confidence': (
            safe_value((gemini_data or {}).get('confidence'))
            or safe_value(_sub_dict(match, 'scoring').get('confidence'))
            or safe_value(match.get('scoring_confidence'))
            or safe_value((forebet_data or {}).get('probability'))
            or 0
        ),
        # Value bet: scoring EV > 0
        'value_bet': (
            safe_value(_sub_dict(match, 'scoring').get('ev'))
            or safe_value(match.get('scoring_ev'))
            or 0
        ) > 0,
        # Focus team
        'focusTeam': match.get('focus_team') or match.get('focusTeam', 'home'),
        # Prediction grade A-F (basis for Grade A/B paywall)
        'predictionGrade': (
            str(match.get('prediction_grade') or match.get('predictionGrade')).strip().upper()
            if (match.get('prediction_grade') or match.get('predictionGrade')) else None
        ),
        # AI Prediction (Ultra PRO analysis)
        'aiPrediction': _resolve_ai_prediction(match),
        # PicklyPro Quantitative Engine metadata (present when generated by pickly_v1)
        'picklyEngine': match.get('picklyEngine') or match.get('pickly_engine'),
    }


# ---------------------------------------------------------------------------
# Freemium paywall: Grade A predictions are premium (subscribers only),
# Grade B and below are free (lead-gen). Enforced server-side so the mask
# cannot be bypassed from the browser.
# ---------------------------------------------------------------------------
def resolve_logos_for_page(matches: list) -> list:
    """Fill team logos / player photos for the matches we are about to return.

    Applied to one page rather than the whole day. Reads outputs/media_cache.json
    (filled by media_cache.yml) and allows at most 3 live TheSportsDB lookups per
    request, so the API never blocks on image lookups. Adds homeMedia/awayMedia
    ({url, source, license, author, attributionUrl}) next to homeLogo/awayLogo;
    URLs outside the host allowlist (e.g. SofaScore) are dropped.
    """
    try:
        from team_logo_resolver import media_for_page
    except Exception:
        return matches
    try:
        unlocked = [m for m in matches if not m.get('locked')]
        if unlocked:
            media_for_page(unlocked)
    except Exception as e:
        logger.warning('media lookup failed: %s', e)
    return matches


def _resolve_user_entitlements(
    user_id: str | None,
    email: str | None,
    *,
    refresh: bool = False,
) -> dict:
    """Resolve active Pro + VIP Monthly + Owner entitlements for any user_id/email."""
    is_owner = _is_vip_owner(email)
    if is_owner:
        return {
            'active': True,
            'isVip': True,
            'isOwner': True,
            'mcpAccess': True,
            'plan': 'owner',
            'status': 'active',
            'current_period_end': None,
            'sub': None,
        }
    if not user_id or user_id == 'anonymous':
        return {
            'active': False,
            'isVip': False,
            'isOwner': False,
            'mcpAccess': False,
            'plan': 'free',
            'status': 'inactive',
            'current_period_end': None,
            'sub': None,
        }
    if not SUPABASE_AVAILABLE and not STRIPE_AVAILABLE:
        return {
            'active': False,
            'isVip': False,
            'isOwner': False,
            'mcpAccess': False,
            'plan': 'free',
            'status': 'inactive',
            'current_period_end': None,
            'sub': None,
        }
    try:
        sub = subscription_store.get_subscription(
            user_id,
            email=email,
            supabase=supabase if SUPABASE_AVAILABLE else None,
            stripe_mod=_stripe if STRIPE_AVAILABLE else None,
            refresh=refresh,
        )
        is_paid_sub = subscription_store.is_subscription_active(sub)
        is_paid_vip = subscription_store.is_vip_subscription(sub, vip_price_ids=_vip_price_ids())
        raw_plan = str((sub or {}).get('plan') or '').strip().lower()
        plan = 'vip' if is_paid_vip else (raw_plan if is_paid_sub and raw_plan else ('pro' if is_paid_sub else 'free'))
        return {
            'active': is_paid_sub,
            'isVip': is_paid_vip,
            'isOwner': False,
            'mcpAccess': is_paid_vip,
            'plan': plan,
            'status': (sub or {}).get('status', 'inactive'),
            'current_period_end': (sub or {}).get('current_period_end'),
            'sub': sub,
        }
    except Exception as e:
        logger.warning('Subscription check failed: %s', e)
        return {
            'active': False,
            'isVip': False,
            'isOwner': False,
            'mcpAccess': False,
            'plan': 'free',
            'status': 'inactive',
            'current_period_end': None,
            'sub': None,
        }


def _current_user_is_subscriber() -> bool:
    """Return True when the current request comes from an active subscriber or owner."""
    user_id = getattr(request, 'user_id', 'anonymous')
    email = getattr(request, 'user_email', None)
    ent = _resolve_user_entitlements(user_id, email)
    if ent['isOwner']:
        return True
    if not ent['active']:
        return False
    if user_id and api_security._security_enabled(app):
        if not api_security.enforce_pro_anti_sharing(user_id):
            return False
    return True


def apply_paywall(match: dict, is_subscriber: bool) -> dict:
    """
    Mask premium (Grade A) events and deep AI Decision reasoning for
    non-subscribers.

    - Grade A matches: fully veiled server-side (strips teams, logos, odds,
      form, H2H, URLs, and all picks/analysis), keeping only non-identifying
      teaser metadata (opaque id, date, time, league, country, sport, grade).
    - Grade B/C matches: keeps pick, odds, statistical predictions, and
      headline AI verdict, while previewing long AI reasoning (Pro unlocks full).
    """
    if is_subscriber:
        return match
    grade = (match.get('predictionGrade') or '').strip().upper()
    if grade != 'A':
        gm = match.get('gemini')
        if isinstance(gm, dict) and isinstance(gm.get('reasoning'), str) and len(gm['reasoning']) > 120:
            gm_copy = dict(gm)
            gm_copy['reasoning'] = gm['reasoning'][:120].rstrip() + '…'
            gm_copy['reasoningLocked'] = True
            match['gemini'] = gm_copy
        return match
    # Premium content — fully veil teams, logos, odds, and proprietary analysis.
    raw_id = (
        f"{match.get('id')}|{match.get('date')}|{match.get('sport')}|"
        f"{match.get('league')}|{match.get('time')}|{match.get('homeTeam')}|{match.get('awayTeam')}"
    )
    match['id'] = 'locked-a-' + hashlib.sha256(raw_id.encode('utf-8')).hexdigest()[:12]
    match['locked'] = True
    match['homeTeam'] = ''
    match['awayTeam'] = ''
    match['odds'] = {'home': None, 'draw': None, 'away': None, 'bookmaker': None}
    match['homeLogo'] = None
    match['awayLogo'] = None
    match['homeMedia'] = None
    match['awayMedia'] = None
    match['matchUrl'] = None
    match['forebetUrl'] = None
    match['sofascoreEventId'] = None
    match['homeForm'] = []
    match['awayForm'] = []
    match['homeFormHome'] = []
    match['awayFormAway'] = []
    match['formAdvantage'] = False
    match['h2h'] = None
    match['sofascore'] = None
    match['tennis'] = None
    match['focusTeam'] = None
    match['aiPrediction'] = None
    match['scoring'] = None
    match['gemini'] = None
    match['forebet'] = None
    match['oddsMove'] = None
    match['teamNews'] = None
    match['squadAnalysis'] = None
    match['picklyEngine'] = None
    match['fairOdds'] = None
    match['bookmakerVigPct'] = None
    match['availability'] = None
    match['availabilityInfo'] = None
    match['confidence'] = 0
    match['value_bet'] = False
    match['qualifies'] = False
    return match


# Sports clients pay for come first on the board; table tennis is volume, not value.
_SPORT_ORDER = {'football': 0, 'hockey': 1, 'basketball': 2, 'tennis': 3, 'volleyball': 4,
                'handball': 5, 'baseball': 6, 'rugby': 7, 'table_tennis': 90}


def _valid_odd(v):
    sv = safe_value(v)
    if sv is None or isinstance(sv, bool):
        return None
    try:
        fv = float(sv)
        return fv if (not math.isnan(fv) and fv > 1.0) else None
    except (TypeError, ValueError):
        return None


def _has_odds(m: dict) -> bool:
    """True when a match (raw or normalized) has at least one valid bookmaker odd (> 1.0)."""
    if not isinstance(m, dict):
        return False
    odds = m.get('odds')
    candidates = []
    if isinstance(odds, dict):
        candidates.extend((odds.get('home'), odds.get('away'), odds.get('draw')))
    candidates.extend((m.get('home_odds'), m.get('away_odds'), m.get('draw_odds')))
    for v in candidates:
        if v is None or isinstance(v, bool):
            continue
        try:
            fv = float(v)
            if not math.isnan(fv) and fv > 1.0:
                return True
        except (TypeError, ValueError):
            continue
    return False


def _richness(m):
    """How much analysis a match row carries, to pick the best duplicate."""
    o = m.get('odds') or {}
    return sum(1 for v in (o.get('home'), o.get('away'), m.get('forebet'), m.get('scoring'),
                           m.get('homeLogo'), m.get('homeForm')) if v)


def _apply_availability(matches: list, date_str) -> None:
    """Grade A/B after the availability agent: a pick whose stars are out is
    downgraded or dropped out of A/B, and the reason travels with the match."""
    if not date_str:
        return
    try:
        from tools.availability_agent import load, apply_grade, note
    except Exception:
        return
    avail = load(date_str)
    if not avail:
        return
    try:
        from tools.availability_agent import badge_pl, key_lines
    except Exception:
        badge_pl = key_lines = None
    for m in matches:
        rec = avail.get(f"{m.get('sport')}|{m.get('homeTeam')}|{m.get('awayTeam')}")
        if not rec:
            continue
        info = {}
        if badge_pl:
            try:   # information only: badge + key players, no grade change
                b = badge_pl(rec, rec.get('side'), str(m.get('sport') or ''), lang='en')
                info = {'badge': b['text'], 'status': b['kind'], 'keyPlayers': key_lines(rec, rec.get('side'))}
            except Exception:
                info = {}
        if info:
            m['availabilityInfo'] = info
        if rec.get('unknown'):
            continue
        before = m.get('predictionGrade')
        m['predictionGrade'] = apply_grade(before, rec.get('board'))
        m['availability'] = {
            'verdict': rec.get('board'), 'confirmedLineup': bool(rec.get('confirmed')),
            'note': note(rec), 'source': rec.get('source'),
            'gradeBefore': before if m['predictionGrade'] != before else None,
        }


def _apply_odds_and_news(matches: list, date_str) -> None:
    """oddsMove (dropping-odds archive / TOP live checks), teamNews and squadAnalysis per match."""
    if not date_str:
        return
    try:
        import odds_movement as om
    except Exception:
        return
    try:
        from tools import squad_analysis as sa
    except Exception:
        sa = None
    for m in matches:
        try:
            h, a = m.get('homeTeam') or '', m.get('awayTeam') or ''
            # Same pick the row shows (MatchRow.tsx): engine, Forebet, SofaScore vote.
            side = om.side_of_pick(om.displayed_pick(m), h, a)
            om.enrich(m, date_str, m.get('sport') or '', h, a, side or 'home', root=om.ROOT)
            mv = m.get('oddsMove')
            if mv and not side:
                # No pick on this match: report home/away moves, no verdict.
                mv['stance'] = None
                mv['noPick'] = True
                bits = [f"home {om.arrow(mv['pick'])}" if mv.get('pick') else '',
                        f"away {om.arrow(mv['opponent'])}" if mv.get('opponent') else '']
                mv['line'] = 'Odds move: ' + ', '.join(b for b in bits if b)
            if sa is not None:
                sq = sa.analyze_squads(m, date_str, m.get('sport') or '', h, a, pick_side=side, root=sa.ROOT)
                if sq.get('hasData'):
                    m['squadAnalysis'] = sq
        except Exception as e:
            logger.debug('odds/news enrich failed: %s', e)


def _attach_fair_odds(m: dict) -> None:
    """Attach de-vigged fair odds and bookmaker margin % for the picked side."""
    od = m.get('odds')
    if not isinstance(od, dict):
        return
    ho = _valid_odd(od.get('home'))
    do = _valid_odd(od.get('draw'))
    ao = _valid_odd(od.get('away'))
    vals = [v for v in (ho, do, ao) if v and v > 1.0]
    if len(vals) < 2:
        return
    inv_sum = sum(1.0 / v for v in vals)
    if inv_sum <= 0:
        return
    vig_pct = (inv_sum - 1.0) * 100.0
    m['bookmakerVigPct'] = round(vig_pct, 2)
    pick_raw = (
        (m.get('scoring') or {}).get('pick')
        or (m.get('forebet') or {}).get('prediction')
        or ''
    )
    try:
        import odds_movement as om
        side = om.side_of_pick(str(pick_raw), m.get('homeTeam') or '', m.get('awayTeam') or '')
    except Exception:
        side = None
    if side is None:
        ps = str(pick_raw).strip().upper()
        if ps in ('1', 'A', 'HOME'):
            side = 'home'
        elif ps in ('2', 'B', 'AWAY'):
            side = 'away'
        elif ps in ('X', 'DRAW'):
            side = 'draw'
    pick_o = ho if side == 'home' else (ao if side == 'away' else (do if side == 'draw' else None))
    if pick_o and pick_o > 1.0:
        fair_prob = (1.0 / pick_o) / inv_sum
        if fair_prob > 0:
            m['fairOdds'] = round(1.0 / fair_prob, 2)


def _available_local_dates(limit: int = 14) -> list[str]:
    """Return newest local match dates (YYYY-MM-DD), descending."""
    import re
    pattern = re.compile(r'(\d{4}-\d{2}-\d{2})')
    dates = set()
    for f in glob.glob(os.path.join(RESULTS_DIR, '*.json')):
        if _sport_from_filename(f) is None:
            continue
        mm = pattern.search(os.path.basename(f))
        if mm:
            dates.add(mm.group(1))
    return sorted(dates, reverse=True)[:limit]


def _load_and_dedup_local_matches(date_str: str, sport: str = 'all') -> list[dict]:
    """Load, normalize, and deduplicate local result matches for one date."""
    out: list[dict] = []
    files = find_result_files(date_str, sport if sport != 'all' else None)
    for f in files:
        file_sport = _sport_from_filename(f)
        if file_sport is None:
            continue
        for m in load_matches_from_file(f):
            if not isinstance(m, dict):
                continue
            if not m.get('sport'):
                m = {**m, 'sport': file_sport}
            normalized = normalize_match(m)
            if not (normalized.get('homeTeam') and normalized.get('awayTeam')):
                continue
            if sport != 'all' and normalized['sport'] != sport:
                continue
            out.append(normalized)
    seen = {}
    for m in out:
        key = (m.get('sport'), (m.get('homeTeam') or '').strip().lower(),
               (m.get('awayTeam') or '').strip().lower(), m.get('time') or '')
        prev = seen.get(key)
        if prev is None:
            seen[key] = m
            continue
        keep, other = (m, prev) if _richness(m) > _richness(prev) else (prev, m)
        if not keep.get('sofascoreEventId') and other.get('sofascoreEventId'):
            keep = {**keep, 'sofascoreEventId': other['sofascoreEventId']}
            o_url = (other.get('sofascore') or {}).get('url') if isinstance(other.get('sofascore'), dict) else None
            if o_url:
                ks = keep.get('sofascore') if isinstance(keep.get('sofascore'), dict) else {}
                if not ks.get('url'):
                    keep['sofascore'] = {**ks, 'url': o_url}
        seen[key] = keep
    return list(seen.values())


@app.route('/api/matches', methods=['GET'])
@optional_auth
def get_matches():
    """Get matches for a specific date and sport. Supabase first, file fallback."""
    user_date = request.args.get('date')          # explicitly requested by client
    date_str = user_date
    sport = request.args.get('sport', 'all')
    search = request.args.get('search', '').strip().lower()
    grade_arg = (request.args.get('grade') or '').strip().upper()
    only_qualifying = request.args.get('qualifying', 'false').lower() == 'true'
    include_no_odds = request.args.get('include_no_odds', 'false').lower() == 'true'
    page = request.args.get('page', 1, type=int)
    per_page = max(1, min(request.args.get('per_page', 100, type=int), 500))
    sort_mode = request.args.get('sort', '')
    is_subscriber = _current_user_is_subscriber()
    
    all_matches = []
    source = 'none'
    
    # ── Local JSON files first: they carry every sport the scrapers wrote ────────────────────────────────
    if True:
        # Auto-detect latest date with actual scraped matches when user didn't specify one
        if not user_date:
            latest_match_date = _latest_local_date()
            if latest_match_date:
                date_str = latest_match_date
            elif not date_str:
                date_str = datetime.now().strftime('%Y-%m-%d')
        
        files = find_result_files(date_str, sport if sport != 'all' else None)
        for f in files:
            file_sport = _sport_from_filename(f)
            if file_sport is None:
                continue  # top_/twierdza_/watchdog_ files are not match lists
            matches = load_matches_from_file(f)
            for m in matches:
                if not isinstance(m, dict):
                    continue
                if not m.get('sport'):
                    # Forebet rows carry no sport; without this they all
                    # defaulted to football (hockey, basketball... included).
                    m = {**m, 'sport': file_sport}
                normalized = normalize_match(m)
                if not (normalized.get('homeTeam') and normalized.get('awayTeam')):
                    continue
                if sport != 'all' and normalized['sport'] != sport:
                    continue
                if only_qualifying and not normalized['qualifies']:
                    continue
                if search:
                    if not is_subscriber and (normalized.get('predictionGrade') or '').strip().upper() == 'A':
                        text = f"{normalized.get('league','')} {normalized.get('sport','')}".lower()
                    else:
                        text = f"{normalized['homeTeam']} {normalized['awayTeam']} {normalized.get('league','')}".lower()
                    if search not in text:
                        continue
                all_matches.append(normalized)
        
        if all_matches:
            source = 'files'
    
    # ── Supabase only when the files had nothing for the day ──────────────────────────────────────────
    if SUPABASE_AVAILABLE and not all_matches:
        try:
            # If no date, take the newest one Supabase holds — but only when it is
            # not older than the files on disk. The scrapers write results/ every
            # day while the database can lag, and preferring it unconditionally
            # pinned the site to a months-old day.
            if not date_str:
                dates = supabase.get_available_dates()
                local_latest = _latest_local_date()
                if dates and (not local_latest or dates[0] >= local_latest):
                    date_str = dates[0]
            
            if date_str:
                rows = supabase.get_predictions(date=date_str, sport=sport if sport != 'all' else None)
            else:
                rows = []
            
            if rows:
                source = 'supabase'
                for row in rows:
                    normalized = normalize_supabase_match(row)
                    if sport != 'all' and normalized['sport'] != sport:
                        continue
                    if only_qualifying and not normalized['qualifies']:
                        continue
                    if search:
                        if not is_subscriber and (normalized.get('predictionGrade') or '').strip().upper() == 'A':
                            text = f"{normalized.get('league','')} {normalized.get('sport','')}".lower()
                        else:
                            text = f"{normalized['homeTeam']} {normalized['awayTeam']} {normalized.get('league','')}".lower()
                        if search not in text:
                            continue
                    all_matches.append(normalized)
        except Exception as e:
            logger.warning('Supabase fetch failed: %s', e)
    
    # The same fixture can arrive from several scrapers (home/away runs, Forebet
    # and Livesport); show it once, keeping the richest copy.
    seen = {}
    for m in all_matches:
        key = (m.get('sport'), (m.get('homeTeam') or '').strip().lower(),
               (m.get('awayTeam') or '').strip().lower(), m.get('time') or '')
        prev = seen.get(key)
        if prev is None:
            seen[key] = m
            continue
        keep, other = (m, prev) if _richness(m) > _richness(prev) else (prev, m)
        if not keep.get('sofascoreEventId') and other.get('sofascoreEventId'):
            keep = {**keep, 'sofascoreEventId': other['sofascoreEventId']}
            o_url = (other.get('sofascore') or {}).get('url') if isinstance(other.get('sofascore'), dict) else None
            if o_url:
                ks = keep.get('sofascore') if isinstance(keep.get('sofascore'), dict) else {}
                if not ks.get('url'):
                    keep['sofascore'] = {**ks, 'url': o_url}
        seen[key] = keep
    all_matches = list(seen.values())
    all_matches.sort(key=lambda m: (_SPORT_ORDER.get(m.get('sport'), 50), m.get('time') or ''))
    if sort_mode == 'board':
        all_matches.sort(key=lambda m: (
            0 if m.get('qualifies') else 1 if (m.get('odds') or {}).get('home') else 2,
            0 if (m.get('predictionGrade') or '').upper() == 'A' else 1,
            _SPORT_ORDER.get(m.get('sport'), 50),
            m.get('time') or '',
        ))
    _apply_availability(all_matches, date_str)
    _apply_odds_and_news(all_matches, date_str)

    if not include_no_odds:
        all_matches = [m for m in all_matches if _has_odds(m)]

    # ── Per-sport odds threshold filter (AND condition, floor 1.35) ──
    if only_qualifying:
        before = len(all_matches)
        all_matches = [
            m for m in all_matches
            if _passes_sport_odds_threshold(
                m.get('sport', 'football'),
                (m.get('odds') or {}).get('home'),
                (m.get('odds') or {}).get('away'),
            )
        ]
        logger.debug('Per-sport odds filter: %d -> %d matches', before, len(all_matches))

    # Calculate grade counts BEFORE applying optional grade filter
    grade_counts: dict[str, int] = {}
    for m in all_matches:
        g = (m.get('predictionGrade') or '').strip().upper()
        if g:
            grade_counts[g] = grade_counts.get(g, 0) + 1

    if grade_arg:
        allowed_grades = {g.strip() for g in grade_arg.split(',') if g.strip()}
        if allowed_grades:
            all_matches = [
                m for m in all_matches
                if (m.get('predictionGrade') or '').strip().upper() in allowed_grades
            ]

    # Calculate stats
    qualifying_count = sum(1 for m in all_matches if m['qualifies'])
    form_adv_count = sum(1 for m in all_matches if m.get('formAdvantage'))
    
    # Group by sport for counts
    sport_counts = {}
    for m in all_matches:
        s = m['sport']
        sport_counts[s] = sport_counts.get(s, 0) + 1
    
    # Pagination
    start = (page - 1) * per_page
    end = start + per_page

    page_matches = []
    for m in all_matches[start:end]:
        mc = dict(m)
        _attach_fair_odds(mc)
        page_matches.append(apply_paywall(mc, is_subscriber))
    resolve_logos_for_page(page_matches)

    return jsonify({
        'date': date_str,
        'sport': sport,
        'source': source,
        'isSubscriber': is_subscriber,
        'data': page_matches,
        'meta': {
            'total': len(all_matches),
            'page': page,
            'per_page': per_page,
            'pages': max(1, math.ceil(len(all_matches) / per_page)),
        },
        'stats': {
            'total': len(all_matches),
            'qualifying': qualifying_count,
            'formAdvantage': form_adv_count
        },
        'sportCounts': sport_counts,
        'gradeCounts': grade_counts,
    })


@app.route('/api/grade-a', methods=['GET'])
@optional_auth
def get_grade_a():
    """Exclusive Grade A picks enriched with odds movement checkpoints, cause analysis & fair odds."""
    user_date = (request.args.get('date') or '').strip()
    date_str = user_date or _latest_local_date() or datetime.now().strftime('%Y-%m-%d')
    sport = (request.args.get('sport') or 'all').strip().lower()
    is_subscriber = _current_user_is_subscriber()
    available_dates = _available_local_dates(limit=14)

    all_matches = _load_and_dedup_local_matches(date_str, 'all')
    _apply_availability(all_matches, date_str)
    all_matches = [
        m for m in all_matches
        if _has_odds(m)
        and (m.get('predictionGrade') or '').strip().upper() == 'A'
        and str(m.get('competitionType') or '').strip().lower() != 'friendly'
        and not m.get('nationalFriendly')
    ]
    _apply_odds_and_news(all_matches, date_str)

    sport_counts: dict[str, int] = {}
    for m in all_matches:
        sp = m.get('sport') or 'other'
        sport_counts[sp] = sport_counts.get(sp, 0) + 1

    if sport and sport != 'all':
        all_matches = [m for m in all_matches if (m.get('sport') or '').lower() == sport]

    all_matches.sort(key=lambda m: (
        _SPORT_ORDER.get(m.get('sport'), 50),
        0 if (m.get('oddsMove') or {}).get('pick') else 1,
        m.get('time') or '',
    ))

    with_odds_move = 0
    drops_for_pick = 0
    rises_against_pick = 0
    with_cause = 0
    with_squad_data = 0
    out_matches = []
    for m in all_matches:
        mv = m.get('oddsMove') if isinstance(m.get('oddsMove'), dict) else {}
        p_mv = mv.get('pick') if isinstance(mv.get('pick'), dict) else None
        if p_mv:
            try:
                if abs(float(p_mv.get('changePct') or 0.0)) >= 2.0:
                    with_odds_move += 1
            except (TypeError, ValueError):
                pass
        if mv.get('stance') == 'with':
            drops_for_pick += 1
        elif mv.get('stance') == 'against':
            rises_against_pick += 1
        cause = mv.get('cause') if isinstance(mv.get('cause'), dict) else None
        if cause and cause.get('category') not in (None, '', 'market_unknown'):
            with_cause += 1
        sq = m.get('squadAnalysis') if isinstance(m.get('squadAnalysis'), dict) else None
        if sq and sq.get('hasData'):
            with_squad_data += 1
        mc = dict(m)
        _attach_fair_odds(mc)
        out_matches.append(apply_paywall(mc, is_subscriber))

    resolve_logos_for_page(out_matches)

    return jsonify({
        'date': date_str,
        'sport': sport,
        'isSubscriber': is_subscriber,
        'availableDates': available_dates,
        'sportCounts': sport_counts,
        'summary': {
            'total': len(out_matches),
            'withOddsMove': with_odds_move,
            'dropsForPick': drops_for_pick,
            'risesAgainstPick': rises_against_pick,
            'withCause': with_cause,
            'withSquadData': with_squad_data,
        },
        'matches': out_matches,
    })


@app.route('/api/matches/lookup', methods=['GET'])
@optional_auth
def lookup_match():
    """Find a single match by event_id, id, or sport+home+away across result files."""
    match_id = (request.args.get('id') or '').strip()
    event_id = (request.args.get('event_id') or '').strip()
    date_arg = (request.args.get('date') or '').strip()
    sport_arg = (request.args.get('sport') or '').strip().lower()
    home_arg = (request.args.get('home') or '').strip()
    away_arg = (request.args.get('away') or '').strip()

    if not (match_id or event_id or (home_arg and away_arg)):
        return jsonify({'error': 'Provide id, event_id, or home and away'}), 400

    sport_filter = sport_arg if (sport_arg and sport_arg != 'all') else None
    home_norm = _normalize_team_name(home_arg) if home_arg else ''
    away_norm = _normalize_team_name(away_arg) if away_arg else ''

    # Candidate dates: requested date ±1 day, or latest local + today + yesterday
    candidate_dates = []
    if date_arg:
        try:
            dt = datetime.strptime(date_arg[:10], '%Y-%m-%d')
            for d_off in (0, -1, 1):
                candidate_dates.append((dt + timedelta(days=d_off)).strftime('%Y-%m-%d'))
        except ValueError:
            candidate_dates.append(date_arg[:10])
    else:
        latest = _latest_local_date()
        if latest:
            candidate_dates.append(latest)
        now_dt = datetime.now()
        for d_off in (0, -1):
            d_str = (now_dt + timedelta(days=d_off)).strftime('%Y-%m-%d')
            if d_str not in candidate_dates:
                candidate_dates.append(d_str)

    def _match_rank(raw_m: dict, norm_m: dict) -> int:
        if event_id:
            if str(norm_m.get('eventId') or '').strip() == event_id or str(_event_id_from_match(raw_m) or '').strip() == event_id:
                return 3
        if match_id and str(norm_m.get('id')) == match_id:
            return 2
        if home_norm and away_norm:
            nh = _normalize_team_name(norm_m.get('homeTeam') or '')
            na = _normalize_team_name(norm_m.get('awayTeam') or '')
            if nh == home_norm and na == away_norm:
                if not sport_filter or norm_m.get('sport') == sport_filter:
                    return 1
        return 0

    best_match = None
    best_rank = 0
    best_rich = -1
    best_date = None

    for d_str in candidate_dates:
        files = find_result_files(d_str, sport_filter)
        for f in files:
            file_sport = _sport_from_filename(f)
            if file_sport is None:
                continue
            for m in load_matches_from_file(f):
                if not isinstance(m, dict):
                    continue
                row = m if m.get('sport') else {**m, 'sport': file_sport}
                normalized = normalize_match(row)
                if not (normalized.get('homeTeam') and normalized.get('awayTeam')):
                    continue
                rank = _match_rank(row, normalized)
                if rank == 0:
                    continue
                rich = _richness(normalized)
                if rank > best_rank or (rank == best_rank and rich > best_rich):
                    best_match = normalized
                    best_rank = rank
                    best_rich = rich
                    best_date = d_str
        if best_rank >= 3:
            break

    if best_match is None and SUPABASE_AVAILABLE:
        for d_str in candidate_dates[:2]:
            try:
                rows = supabase.get_predictions(date=d_str, sport=sport_filter)
                for row in (rows or []):
                    normalized = normalize_supabase_match(row)
                    rank = _match_rank(row, normalized)
                    if rank == 0:
                        continue
                    rich = _richness(normalized)
                    if rank > best_rank or (rank == best_rank and rich > best_rich):
                        best_match = normalized
                        best_rank = rank
                        best_rich = rich
                        best_date = d_str
            except Exception as e:
                logger.warning('Supabase lookup failed: %s', e)
            if best_match is not None:
                break

    if best_match is None:
        return jsonify({'error': 'Match not found'}), 404

    if best_date:
        _apply_availability([best_match], best_date)
        _apply_odds_and_news([best_match], best_date)
    best_match = apply_paywall(dict(best_match), _current_user_is_subscriber())
    resolve_logos_for_page([best_match])
    return jsonify(best_match)


@app.route('/api/matches/<match_id>', methods=['GET'])
@optional_auth
def get_match(match_id):
    """Get a single match by ID."""
    path = _match_index().get(str(match_id))
    if path is None:
        return jsonify({'error': 'Match not found'}), 404
    for m in load_matches_from_file(path):
        if not isinstance(m, dict):
            continue
        normalized = normalize_match(m)
        if str(normalized['id']) == str(match_id):
            normalized = apply_paywall(normalized, _current_user_is_subscriber())
            resolve_logos_for_page([normalized])
            return jsonify(normalized)
    return jsonify({'error': 'Match not found'}), 404


MATCH_INDEX_DAYS = 14
# {'sig': frozenset((path, mtime)), 'ids': {id: path}}; rebuilt only when files change.
_match_index_cache: dict = {'sig': None, 'ids': {}}


def _match_index():
    import re
    cutoff = (datetime.now() - timedelta(days=MATCH_INDEX_DAYS)).strftime('%Y-%m-%d')
    sig = set()
    for f in find_result_files():
        m = re.search(r'(\d{4}-\d{2}-\d{2})', os.path.basename(f))
        if not m or m.group(1) < cutoff:
            continue
        try:
            sig.add((f, os.path.getmtime(f)))
        except OSError:
            continue
    sig = frozenset(sig)
    if sig != _match_index_cache['sig']:
        ids = {}
        for f, _mt in sorted(sig):
            for row in load_matches_from_file(f):
                if not isinstance(row, dict):
                    continue
                home = row.get('home_team') or row.get('homeTeam', '')
                away = row.get('away_team') or row.get('awayTeam', '')
                mid = row.get('id') or hash(f"{home}_{away}")
                ids.setdefault(str(mid), f)
        _match_index_cache.update(sig=sig, ids=ids)
    return _match_index_cache['ids']


STATS_DAYS_MAX = 90
# path -> (mtime, counts). Counts are a few ints, so a result file is parsed once
# per worker instead of on every /api/stats call (memory spikes caused R14).
_file_stats_cache = {}


def _file_stats(path):
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        return {'total': 0, 'with_predictions': 0, 'with_sofascore': 0, 'with_odds': 0, 'sports': {}}
    hit = _file_stats_cache.get(path)
    if hit and hit[0] == mtime:
        return hit[1]
    c = {'total': 0, 'with_predictions': 0, 'with_sofascore': 0, 'with_odds': 0, 'sports': {}}
    for m in load_matches_from_file(path):
        if not isinstance(m, dict):
            continue  # some result files hold non-match rows (e.g. strings)
        nm = normalize_match(m)
        if not _has_odds(nm):
            continue
        c['total'] += 1
        tot, preds = c['sports'].get(nm['sport'], (0, 0))
        has_pred = bool(nm.get('forebet'))
        c['sports'][nm['sport']] = (tot + 1, preds + has_pred)
        c['with_predictions'] += has_pred
        c['with_sofascore'] += bool(nm.get('sofascore'))
        c['with_odds'] += 1
    _file_stats_cache[path] = (mtime, c)
    return c


@app.route('/api/stats', methods=['GET'])
def get_stats():
    """Get aggregated statistics for the dashboard."""
    days = max(1, min(request.args.get('days', 30, type=int), STATS_DAYS_MAX))
    
    # Collect matches from recent days
    total_matches = 0
    matches_with_predictions = 0
    matches_with_sofascore = 0
    matches_with_odds = 0
    sport_map = {}  # sport -> { total, with_preds }
    
    all_files = find_result_files()
    for d in range(days):
        date_str = (datetime.now() - timedelta(days=d)).strftime('%Y-%m-%d')
        for f in (p for p in all_files if date_str in os.path.basename(p)):
            c = _file_stats(f)
            total_matches += c['total']
            matches_with_predictions += c['with_predictions']
            matches_with_sofascore += c['with_sofascore']
            matches_with_odds += c['with_odds']
            for sport, (tot, preds) in c['sports'].items():
                if sport not in sport_map:
                    sport_map[sport] = {'total': 0, 'with_predictions': 0}
                sport_map[sport]['total'] += tot
                sport_map[sport]['with_predictions'] += preds
    
    track = _top_track_record()
    track.setdefault('by_sport_accuracy', {})
    sport_breakdown = [
        {
            'sport': s,
            'total': info['total'],
            'with_predictions': info['with_predictions'],
            'accuracy': track['by_sport_accuracy'].get(s),
        }
        for s, info in sorted(sport_map.items(), key=lambda x: x[1]['total'], reverse=True)
    ]
    track.pop('by_sport_accuracy', None)

    totals_and_btts = {'over_under': None, 'btts': None, 'sets_ou': None, 'grade_a': None, 'all': None}
    try:
        import totals_feed
        t_rec = (totals_feed.load_totals(is_subscriber=False) or {}).get('record') or {}
        by_mkt = t_rec.get('byMarket') or {}
        by_grd = t_rec.get('byGrade') or {}
        totals_and_btts = {
            'over_under': by_mkt.get('over_under'),
            'btts': by_mkt.get('btts'),
            'sets_ou': by_mkt.get('sets_ou'),
            'grade_a': by_grd.get('A'),
            'all': t_rec.get('all'),
        }
    except Exception as e:
        logger.debug('Totals & BTTS stats section unavailable: %s', e)
    
    return jsonify({
        'total_matches': total_matches,
        'matches_with_predictions': matches_with_predictions,
        'matches_with_sofascore': matches_with_sofascore,
        'matches_with_odds': matches_with_odds,
        # Measured strictly on Match Winner TOP picks (excludes Over/Under & BTTS).
        **track,
        'totals_and_btts': totals_and_btts,
        'sport_breakdown': sport_breakdown
    })


def _top_track_record() -> dict:
    out = {'accuracy_7d': None, 'accuracy_30d': None, 'roi_7d': None,
           'roi_30d': None, 'top_settled': 0, 'match_winner': None}
    try:
        from top_feed import load_top
        data = load_top(is_subscriber=True)
    except Exception as e:
        logger.warning('TOP track record unavailable: %s', e)
        return out
    today = datetime.now().date()

    def window(days):
        picks = [p for d in data['days'] for p in d['picks']
                 if (today - datetime.strptime(d['date'], '%Y-%m-%d').date()).days <= days
                 and p['result']['status'] in ('won', 'lost', 'draw')]
        if not picks:
            return None, None
        won = [p for p in picks if p['result']['status'] == 'won']
        profit = sum(_top_price(p) or 0 for p in won) - len(picks)
        return round(len(won) / len(picks) * 100, 1), round(profit / len(picks) * 100, 1)

    out['accuracy_7d'], out['roi_7d'] = window(7)
    out['accuracy_30d'], out['roi_30d'] = window(30)
    out['top_settled'] = data['summary'].get('settled', 0)
    ga_sum = ((data.get('byGrade') or {}).get('A') or {}).get('summary') or {}
    all_sum = data.get('summary') or {}
    out['match_winner'] = {
        'grade_a': {
            'settled': ga_sum.get('settled', 0),
            'won': ga_sum.get('won', 0),
            'hitRate': ga_sum.get('hitRate'),
            'roi': ga_sum.get('roi'),
            'profitUnits': ga_sum.get('profitUnits'),
        },
        'all_top': {
            'settled': all_sum.get('settled', 0),
            'won': all_sum.get('won', 0),
            'hitRate': all_sum.get('hitRate'),
            'roi': all_sum.get('roi'),
            'profitUnits': all_sum.get('profitUnits'),
        },
        'monthly_grade_a': ((data.get('byGrade') or {}).get('A') or {}).get('byMonth') or [],
        'monthly_all': data.get('byMonth') or [],
        'accuracy_7d': out['accuracy_7d'],
        'roi_7d': out['roi_7d'],
        'accuracy_30d': out['accuracy_30d'],
        'roi_30d': out['roi_30d'],
    }
    out['by_sport_accuracy'] = {}
    for s, summ in (data.get('bySport') or {}).items():
        won = summ.get('won') or 0
        settled = (won + (summ.get('lost') or 0)) if 'lost' in summ else summ.get('settled')
        out['by_sport_accuracy'][s] = round(won / settled, 4) if settled else None
    return out


def _top_price(p):
    try:
        from top_feed import _price
        return _price(p)
    except Exception:
        return p.get('odds2') or p.get('odds')


@app.route('/api/sports', methods=['GET'])
def get_sports():
    """Get list of available sports with counts (priced events only)."""
    date_str = request.args.get('date') or _latest_local_date() or datetime.now().strftime('%Y-%m-%d')

    sport_counts = {}
    seen = set()

    for f in find_result_files(date_str):
        file_sport = _sport_from_filename(f)
        if file_sport is None:
            continue
        for m in load_matches_from_file(f):
            if not isinstance(m, dict) or not _has_odds(m):
                continue
            home = (m.get('home_team') or m.get('homeTeam') or '').strip()
            away = (m.get('away_team') or m.get('awayTeam') or '').strip()
            if not (home and away):
                continue
            sport = m.get('sport') or file_sport
            raw_time = m.get('time') or m.get('match_time') or ''
            if raw_time and len(raw_time) > 5 and ':' in raw_time:
                parts = raw_time.strip().split()
                raw_time = parts[-1] if len(parts) > 1 else raw_time
            key = (sport, home.lower(), away.lower(), raw_time)
            if key in seen:
                continue
            seen.add(key)
            sport_counts[sport] = sport_counts.get(sport, 0) + 1

    if not sport_counts and SUPABASE_AVAILABLE:
        try:
            for row in (supabase.get_predictions(date=date_str) or []):
                nm = normalize_supabase_match(row)
                if _has_odds(nm):
                    s = nm.get('sport', 'football')
                    sport_counts[s] = sport_counts.get(s, 0) + 1
        except Exception as e:
            logger.warning('Supabase sport counts failed: %s', e)
    
    sports = []
    for sport_id, info in SPORT_INFO.items():
        count = sport_counts.get(sport_id, 0)
        sports.append({
            'id': sport_id,
            'name': info['name'],
            'icon': info['icon'],
            'count': count
        })
    
    # Add "all" option
    total = sum(sport_counts.values())
    sports.insert(0, {'id': 'all', 'name': 'All Sports', 'icon': 'Activity', 'count': total})
    
    return jsonify(sports)


@app.route('/api/dates', methods=['GET'])
def get_available_dates():
    """Get list of dates with available data."""
    import re
    
    dates = set()
    
    # Try Supabase first
    if SUPABASE_AVAILABLE:
        try:
            sb_dates = supabase.get_available_dates()
            if sb_dates:
                dates.update(sb_dates)
        except Exception as e:
            logger.warning('Supabase dates failed: %s', e)
    
    # Also check local match files only (ignore fanvote_*, status_top_*, availability_*)
    files = glob.glob(os.path.join(RESULTS_DIR, '*.json'))
    date_pattern = re.compile(r'(\d{4}-\d{2}-\d{2})')
    for f in files:
        if _sport_from_filename(f) is None:
            continue
        match = date_pattern.search(os.path.basename(f))
        if match:
            dates.add(match.group(1))
    
    # Sort descending (newest first)
    sorted_dates = sorted(dates, reverse=True)
    
    return jsonify({
        'dates': sorted_dates,
        'count': len(sorted_dates)
    })


@app.route('/api/streaks', methods=['GET'])
def get_streaks():
    """Get hot/cold team streaks."""
    try:
        import sys
        sys.path.insert(0, os.path.dirname(__file__))
        from streak_analyzer import StreakAnalyzer
        
        days = int(request.args.get('days', 30))
        analyzer = StreakAnalyzer()
        matches = analyzer.load_matches_from_files(days)
        
        hot_teams = analyzer.find_hot_teams(matches, min_streak=3)
        cold_teams = analyzer.find_cold_teams(matches, min_streak=3)
        
        return jsonify({
            'hot': [t.to_dict() for t in hot_teams[:10]],
            'cold': [t.to_dict() for t in cold_teams[:10]],
            'period': days
        })
    except Exception as e:
        return jsonify({
            'hot': [],
            'cold': [],
            'error': str(e)
        })


@app.route('/api/health', methods=['GET'])
def health_check():
    """Health check endpoint."""
    return jsonify({
        'status': 'ok',
        'timestamp': datetime.now().isoformat(),
        'resultsDir': RESULTS_DIR,
        'resultsExist': os.path.exists(RESULTS_DIR),
        'supabaseAvailable': SUPABASE_AVAILABLE,
        'authConfigured': auth_is_configured(),
        'firebaseAuthConfigured': firebase_auth_configured(),
        'stripeConfigured': bool(STRIPE_AVAILABLE and STRIPE_PRICE_ID),
        'stripeWebhookConfigured': bool(STRIPE_WEBHOOK_SECRET),
        'stripeManagedPayments': bool(STRIPE_MANAGED_PAYMENTS),
        'vaultActive': pro_vault.is_vault_active(),
        'securityShieldActive': True,
    })


_heartbeat_cache: dict = {'ts': 0.0, 'data': None}
_proof_bar_cache: dict = {'ts': 0.0, 'data': None}
_top_feed_cache: dict = {}
_fan_feed_cache: dict = {}
_FEED_CACHE_TTL_S = 60.0


def _json_bytes_response(raw_bytes: bytes, gz_bytes: bytes):
    ae = (request.headers.get('Accept-Encoding') or '').lower()
    if 'gzip' in ae and gz_bytes is not None:
        resp = app.response_class(gz_bytes, status=200, mimetype='application/json')
        resp.headers['Content-Encoding'] = 'gzip'
        resp.headers['Content-Length'] = str(len(gz_bytes))
        resp.headers['Vary'] = 'Accept-Encoding'
        return resp
    resp = app.response_class(raw_bytes, status=200, mimetype='application/json')
    resp.headers['Content-Length'] = str(len(raw_bytes))
    resp.headers['Vary'] = 'Accept-Encoding'
    return resp


def _parse_iso_utc_safe(val):
    from datetime import timezone as _tz
    if not val or not isinstance(val, str):
        return None
    try:
        dt = datetime.fromisoformat(val.replace('Z', '+00:00'))
        return dt if dt.tzinfo else dt.replace(tzinfo=_tz.utc)
    except ValueError:
        return None


def _build_heartbeat() -> dict:
    """Fast 60s-cached live pipeline telemetry for the global Heartbeat bar."""
    import time as _time
    from datetime import timezone as _tz

    now_mono = _time.monotonic()
    if not app.config.get('TESTING') and _heartbeat_cache['data'] is not None and now_mono - _heartbeat_cache['ts'] < 60.0:
        return _heartbeat_cache['data']

    latest_date = _latest_local_date()
    timestamps = []
    seen_matches = set()
    sports_set = set()

    if latest_date:
        for f in find_result_files(latest_date, None):
            sp = _sport_from_filename(f)
            if sp is None:
                continue
            try:
                mt = os.path.getmtime(f)
                timestamps.append(datetime.fromtimestamp(mt, tz=_tz.utc))
            except OSError:
                pass
            for m in load_matches_from_file(f):
                if not isinstance(m, dict) or not _has_odds(m):
                    continue
                home = (m.get('home_team') or m.get('homeTeam') or '').strip()
                away = (m.get('away_team') or m.get('awayTeam') or '').strip()
                if not (home and away):
                    continue
                row_sp = m.get('sport') or sp
                sports_set.add(row_sp)
                seen_matches.add((row_sp, home.lower(), away.lower()))

    dropping_count = 0
    try:
        from dropping_odds_feed import load_dropping_odds
        drop_payload = load_dropping_odds(date=latest_date) if latest_date else load_dropping_odds()
        events = drop_payload.get('events') or []
        dropping_count = len(events)
        for ev in events:
            if ev.get('sport'):
                sports_set.add(ev['sport'])
            dt = _parse_iso_utc_safe(ev.get('scrapedAt'))
            if dt is not None:
                timestamps.append(dt)
    except Exception as e:
        logger.debug('heartbeat dropping scan skipped: %s', e)

    totals_path = os.path.join(os.path.dirname(__file__), 'outputs', 'totals_btts.json')
    if os.path.isfile(totals_path):
        try:
            with open(totals_path, 'r', encoding='utf-8') as fh:
                t_raw = json.load(fh)
            dt = _parse_iso_utc_safe(t_raw.get('updatedAt'))
            if dt is not None:
                timestamps.append(dt)
        except Exception:
            pass

    if latest_date:
        status_path = os.path.join(RESULTS_DIR, f'status_top_{latest_date}.json')
        if os.path.isfile(status_path):
            try:
                with open(status_path, 'r', encoding='utf-8') as fh:
                    s_raw = json.load(fh)
                dt = _parse_iso_utc_safe(s_raw.get('updatedAt'))
                if dt is not None:
                    timestamps.append(dt)
            except Exception:
                pass

    latest_ts = max(timestamps) if timestamps else datetime.now(_tz.utc)
    result = {
        'status': 'live',
        'updatedAt': latest_ts.astimezone(_tz.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'latestDate': latest_date,
        'matchCount': len(seen_matches),
        'sportCount': len(sports_set),
        'sports': sorted(sports_set),
        'droppingOddsCount': dropping_count,
    }
    _heartbeat_cache['ts'] = now_mono
    _heartbeat_cache['data'] = result
    return result


@app.route('/api/heartbeat', methods=['GET'])
def get_heartbeat():
    """Global live heartbeat metadata (match count, sports count, dropping odds count, updatedAt)."""
    resp = jsonify(_build_heartbeat())
    resp.headers['Cache-Control'] = 'public, max-age=30'
    return resp


@app.route('/api/proof-bar', methods=['GET'])
def get_proof_bar():
    """Automated 7-day Market Edge proof metrics and public unedited log."""
    import time as _time
    now_mono = _time.monotonic()
    if not app.config.get('TESTING') and _proof_bar_cache['data'] is not None and now_mono - _proof_bar_cache['ts'] < 60.0:
        return jsonify(_proof_bar_cache['data'])
    try:
        from proof_feed import load_proof_bar
        data = load_proof_bar()
    except Exception as e:
        logger.warning('proof_feed unavailable: %s', e)
        data = {
            'windowDays': 7,
            'avgClvBeatPct': None,
            'clvBasis': 'none',
            'biggestCatch': None,
            'totalSignalsLogged': 0,
            'log': [],
        }
    _proof_bar_cache['ts'] = now_mono
    _proof_bar_cache['data'] = data
    return jsonify(data)


# =============================================================================
# 🏆 WORLD CUP — broad analytical package (Pinnacle full markets)
# =============================================================================
def _worldcup_files():
    """Return World Cup result files sorted newest-first."""
    pattern = os.path.join(RESULTS_DIR, 'worldcup_*.json')
    return sorted(glob.glob(pattern), reverse=True)


def _load_worldcup_payload(date_str=None):
    """Load a World Cup payload dict for a date (or latest). Returns dict or None."""
    import re
    files = _worldcup_files()
    if not files:
        return None
    target = None
    if date_str:
        for f in files:
            if date_str in os.path.basename(f):
                target = f
                break
    else:
        target = files[0]
    if not target:
        return None
    try:
        with open(target, 'r', encoding='utf-8-sig') as fh:
            return json.load(fh)
    except Exception as e:  # noqa: BLE001
        logger.error('Error loading World Cup file %s: %s', target, e)
        return None


@app.route('/api/worldcup', methods=['GET'])
def get_worldcup():
    """
    Get the full World Cup analytical package for a date (or latest available).

    Query params:
      - date: YYYY-MM-DD (optional; defaults to latest generated day)
      - value: 'true' to return only matches with detected value bets
      - search: filter by team/league substring
    """
    date_str = request.args.get('date')
    only_value = request.args.get('value', 'false').lower() == 'true'
    search = request.args.get('search', '').strip().lower()

    payload = _load_worldcup_payload(date_str)
    if not payload:
        return jsonify({
            'tournament': 'FIFA World Cup 2026',
            'date': date_str,
            'count': 0,
            'matches': [],
            'message': 'No World Cup analysis available yet',
        })

    matches = payload.get('matches', [])

    if only_value:
        matches = [m for m in matches if (m.get('worldcup') or {}).get('value_bets')]
    if search:
        matches = [
            m for m in matches
            if search in f"{m.get('homeTeam', '')} {m.get('awayTeam', '')} "
                         f"{m.get('league', '')}".lower()
        ]

    # Lightweight aggregate stats for the dashboard
    all_matches = payload.get('matches', [])
    value_count = sum(1 for m in all_matches
                      if (m.get('worldcup') or {}).get('value_bets'))
    signal_count = sum(1 for m in all_matches
                       if (m.get('worldcup') or {}).get('signals'))
    kelly_count = sum(1 for m in all_matches
                      if ((m.get('worldcup') or {}).get('kelly') or {}).get('best_value'))
    extras_count = sum(1 for m in all_matches
                       if (m.get('worldcup') or {}).get('forebet_extras'))

    return jsonify({
        'tournament': payload.get('tournament', 'FIFA World Cup 2026'),
        'date': payload.get('date', date_str),
        'generatedAt': payload.get('generatedAt'),
        'bookmaker': payload.get('bookmaker', 'Pinnacle'),
        'count': len(matches),
        'matches': matches,
        'stats': {
            'total': len(all_matches),
            'withValueBets': value_count,
            'withMarketSignals': signal_count,
            'withKellyValue': kelly_count,
            'withForebetExtras': extras_count,
        },
    })


@app.route('/api/worldcup/dates', methods=['GET'])
def get_worldcup_dates():
    """List dates for which a World Cup analytical package exists."""
    import re
    date_pattern = re.compile(r'worldcup_(\d{4}-\d{2}-\d{2})\.json$')
    dates = []
    for f in _worldcup_files():
        m = date_pattern.search(os.path.basename(f))
        if m:
            dates.append(m.group(1))
    return jsonify({'dates': sorted(set(dates), reverse=True)})


# =============================================================================
# USER BETS ENDPOINTS
# =============================================================================

@app.route('/api/bets', methods=['GET'])
@require_auth
def get_bets():
    """Get user bets with optional filters."""
    if not SUPABASE_AVAILABLE:
        return jsonify({'error': 'Supabase not available'}), 503
    
    status = request.args.get('status')  # pending, won, lost, void
    days = request.args.get('days', type=int)
    limit = request.args.get('limit', 100, type=int)
    user_id = getattr(request, 'user_id', 'anonymous')
    
    bets = supabase.get_user_bets(status=status, days=days, limit=limit, user_id=user_id)
    try:
        from team_logo_resolver import resolve_media
        for b in bets:
            sp = b.get('sport')
            if b.get('home_team') and not b.get('homeMedia'):
                b['homeMedia'] = resolve_media(b['home_team'], sp, network='none')
            if b.get('away_team') and not b.get('awayMedia'):
                b['awayMedia'] = resolve_media(b['away_team'], sp, network='none')
    except Exception:
        pass
    
    return jsonify({
        'bets': bets,
        'count': len(bets),
        'filters': {
            'status': status,
            'days': days,
            'limit': limit
        }
    })


@app.route('/api/bets', methods=['POST'])
@require_auth
def create_bet():
    """Create a new user bet (requires auth)."""
    data = request.get_json()
    
    # Validate required fields
    required = ['home_team', 'away_team', 'match_date', 'bet_selection']
    missing = [f for f in required if not data.get(f)]
    if missing:
        return jsonify({'error': f'Missing required fields: {missing}'}), 400
    
    # Validate bet_selection (1/X/2, 1X/X2/12, BTTS YES/NO, OVER/UNDER <line>)
    from tools.settle_user_bets import is_valid_bet_selection, normalize_bet_selection
    normalized_sel = normalize_bet_selection(
        data['bet_selection'],
        home_team=str(data.get('home_team') or ''),
        away_team=str(data.get('away_team') or ''),
    )
    if not is_valid_bet_selection(normalized_sel):
        return jsonify({'error': 'bet_selection must be 1, X, 2, 1X, X2, 12, BTTS YES/NO, or OVER/UNDER <line>'}), 400

    try:
        parsed_odds = float(data.get('odds_at_bet') or 1.85)
    except (TypeError, ValueError):
        return jsonify({'error': 'Invalid odds_at_bet'}), 400
    if parsed_odds < 1.01:
        parsed_odds = 1.85

    try:
        parsed_stake = float(data.get('stake') or 10.00)
    except (TypeError, ValueError):
        parsed_stake = 10.00
    if parsed_stake <= 0:
        parsed_stake = 10.00
    
    # Save bet
    user_id = getattr(request, 'user_id', 'anonymous')
    bet_data = {
        'user_id': user_id,
        'prediction_id': data.get('prediction_id'),
        'match_date': data['match_date'],
        'match_time': data.get('match_time'),
        'home_team': data['home_team'],
        'away_team': data['away_team'],
        'sport': data.get('sport', 'football'),
        'league': data.get('league'),
        'bet_selection': normalized_sel,
        'odds_at_bet': parsed_odds,
        'stake': parsed_stake,
        'notes': data.get('notes'),
    }
    
    bet_id = None
    
    # Try Supabase first — do NOT fall back silently to ephemeral local JSON
    # when Supabase is configured, because GET /api/bets reads Supabase only.
    if SUPABASE_AVAILABLE:
        try:
            bet_id = supabase.save_user_bet(bet_data)
        except Exception as e:
            logger.error('Supabase save_user_bet failed: %s', e)
            return jsonify({'error': 'Could not save pick to database'}), 500
        if not bet_id:
            logger.error('Supabase save_user_bet returned None for user_id=%s', user_id)
            return jsonify({'error': 'Could not save pick to database'}), 500
    else:
        import time
        bets_file = os.path.join(RESULTS_DIR, 'user_bets.json')
        try:
            if os.path.exists(bets_file):
                with open(bets_file, 'r', encoding='utf-8-sig') as f:
                    bets = json.load(f)
            else:
                bets = []
            
            # Generate local bet ID
            bet_id = int(time.time() * 1000)
            bet_data['id'] = bet_id
            bet_data['status'] = 'pending'
            bet_data['created_at'] = datetime.now().isoformat()
            bets.append(bet_data)
            
            with open(bets_file, 'w', encoding='utf-8') as f:
                json.dump(bets, f, ensure_ascii=False, indent=2)
            
            logger.info('Saved bet locally: %s vs %s - %s @ %s', bet_data['home_team'], bet_data['away_team'], bet_data['bet_selection'], bet_data['odds_at_bet'])
        except Exception as e:
            logger.error('Failed to save bet locally: %s', e)
            return jsonify({'error': f'Failed to create bet: {str(e)}'}), 500
    
    if bet_id:
        return jsonify({
            'success': True,
            'bet_id': bet_id,
            'message': f'Bet created for {data["home_team"]} vs {data["away_team"]}'
        }), 201
    else:
        return jsonify({'error': 'Failed to create bet'}), 500


@app.route('/api/bets/<int:bet_id>', methods=['PUT'])
@require_auth
def update_bet(bet_id):
    """Update bet result (settle bet manually by score or status). Requires auth."""
    if not SUPABASE_AVAILABLE:
        return jsonify({'error': 'Supabase not available'}), 503
    
    data = request.get_json(silent=True) or {}
    status_override = data.get('status')
    if status_override is not None and status_override not in ('won', 'lost', 'void'):
        return jsonify({'error': 'status must be won, lost, or void'}), 400

    has_score = data.get('home_score') is not None and data.get('away_score') is not None
    if not status_override and not has_score:
        return jsonify({'error': 'Provide either status (won/lost/void) or home_score and away_score'}), 400

    home_score = int(data['home_score']) if data.get('home_score') is not None else None
    away_score = int(data['away_score']) if data.get('away_score') is not None else None
    actual_result = data.get('actual_result')
    if actual_result is None and home_score is not None and away_score is not None:
        actual_result = '1' if home_score > away_score else ('2' if away_score > home_score else 'X')

    success = supabase.update_bet_result(
        bet_id=bet_id,
        actual_result=actual_result,
        home_score=home_score,
        away_score=away_score,
        user_id=getattr(request, 'user_id', 'anonymous'),
        status_override=status_override,
    )
    
    if success:
        return jsonify({
            'success': True,
            'message': f'Bet {bet_id} settled'
        })
    else:
        return jsonify({'error': 'Bet not found'}), 404


@app.route('/api/bets/auto-settle', methods=['POST'])
@require_auth
def auto_settle_user_bets():
    """Auto-settle the current user's pending bets against finished scores."""
    if not SUPABASE_AVAILABLE:
        return jsonify({'error': 'Supabase not available'}), 503
    user_id = getattr(request, 'user_id', 'anonymous')
    if not user_id or user_id == 'anonymous':
        return jsonify({'error': 'Authentication required'}), 401
    from tools.settle_user_bets import auto_settle_bets
    res = auto_settle_bets(supabase, user_id=user_id)
    return jsonify(res)


@app.route('/api/bets/<int:bet_id>', methods=['DELETE'])
@require_auth
def delete_bet(bet_id):
    """Delete a user bet. Requires auth."""
    if not SUPABASE_AVAILABLE:
        return jsonify({'error': 'Supabase not available'}), 503
    
    success = supabase.delete_bet(bet_id, user_id=getattr(request, 'user_id', 'anonymous'))
    
    if success:
        return jsonify({
            'success': True,
            'message': f'Bet {bet_id} deleted'
        })
    else:
        return jsonify({'error': 'Bet not found'}), 404


@app.route('/api/bets/stats', methods=['GET'])
@require_auth
def get_betting_stats():
    """Get user betting statistics."""
    if not SUPABASE_AVAILABLE:
        return jsonify({'error': 'Supabase not available'}), 503
    
    stats = supabase.get_user_betting_stats(user_id=getattr(request, 'user_id', 'anonymous'))
    
    return jsonify(stats)


# =============================================================================
# STRIPE SUBSCRIPTION ENDPOINTS (weekly $5 → Grade A access)
# =============================================================================

def _get_or_create_stripe_customer(user_id: str, email: str | None) -> str:
    """Return an existing Stripe customer id for the user, or create one."""
    # Reuse the customer id from cache, Supabase, or Stripe metadata lookup.
    existing = subscription_store.get_subscription(
        user_id,
        email=email,
        supabase=supabase if SUPABASE_AVAILABLE else None,
        stripe_mod=_stripe if STRIPE_AVAILABLE else None,
    )
    if existing and existing.get('stripe_customer_id'):
        return existing['stripe_customer_id']
    customer = _stripe.Customer.create(
        email=email or None,
        metadata={'user_id': user_id},
    )
    return customer.id


@app.route('/api/promo/holiday', methods=['GET'])
def get_holiday_promo():
    """Return active status of the Holiday -50% promotion code and ensure it exists in Stripe."""
    active = _is_holiday_promo_window()
    promo_id = _ensure_holiday_promo_code() if active else None
    resp = jsonify({
        'active': active,
        'code': HOLIDAY_PROMO_CODE,
        'discountPct': HOLIDAY_PROMO_DISCOUNT_PCT,
        'expiresAt': HOLIDAY_PROMO_EXPIRES_ISO,
        'stripeReady': bool(promo_id),
    })
    resp.headers['Cache-Control'] = 'public, max-age=300'
    return resp


@app.route('/api/checkout', methods=['POST'])
@require_auth
def create_checkout_session():
    """Create a Stripe Checkout session for Pro Weekly ($6.99/wk), Pro Monthly ($19.99/mo), or 3-Month Season Pass ($44.99/3mo)."""
    if not STRIPE_AVAILABLE:
        return jsonify({'error': 'Payments not configured'}), 503

    body = request.get_json(silent=True) or {}
    plan = str(body.get('plan') or 'weekly').strip().lower()
    promo_code_req = str(body.get('promoCode') or '').strip().upper()[:32]
    if plan in ('vip', 'vip_monthly', 'ai_mcp', 'elite'):
        plan = 'vip'
        price_id = _ensure_vip_price_id()
    elif plan in ('quarterly', 'season', '3month', '3months'):
        plan = 'quarterly'
        price_id = STRIPE_PRICE_ID_QUARTERLY or STRIPE_PRICE_ID_MONTHLY or STRIPE_PRICE_ID
    elif plan == 'monthly':
        price_id = STRIPE_PRICE_ID_MONTHLY or STRIPE_PRICE_ID
    else:
        plan = 'weekly'
        price_id = STRIPE_PRICE_ID_WEEKLY or STRIPE_PRICE_ID

    if not price_id:
        return jsonify({'error': 'STRIPE_PRICE_ID not configured'}), 503

    user_id = getattr(request, 'user_id', 'anonymous')
    if not user_id or user_id == 'anonymous':
        return jsonify({'error': 'Authentication required'}), 401

    email = body.get('email') or getattr(request, 'user_email', None)

    try:
        customer_id = _get_or_create_stripe_customer(user_id, email)

        # Resolve optional pre-applied promo code (Stripe forbids passing both
        # `discounts` and `allow_promotion_codes` in the same Checkout Session).
        resolved_promo_id = None
        if promo_code_req:
            if promo_code_req == HOLIDAY_PROMO_CODE and _is_holiday_promo_window():
                resolved_promo_id = _ensure_holiday_promo_code()
            else:
                try:
                    listed = _stripe.PromotionCode.list(code=promo_code_req, active=True, limit=1)
                    items = getattr(listed, 'data', None) or (listed.get('data') if isinstance(listed, dict) else None) or []
                    if items:
                        resolved_promo_id = items[0].id if hasattr(items[0], 'id') else items[0].get('id')
                except Exception as p_exc:
                    logger.debug('Promo lookup failed for %s: %s', promo_code_req, p_exc)
        elif _is_holiday_promo_window():
            # Ensure HOLIDAY50 exists in Stripe so manual entry on Checkout also works
            _ensure_holiday_promo_code()

        session_params = {
            'mode': 'subscription',
            'customer': customer_id,
            'client_reference_id': user_id,
            'line_items': [{'price': price_id, 'quantity': 1}],
            # Ensure the user_id also rides on the subscription object so that
            # customer.subscription.* webhooks (which don't carry session
            # metadata) can be mapped back to the user.
            'subscription_data': {'metadata': {'user_id': user_id, 'plan': plan}},
            'metadata': {'user_id': user_id, 'plan': plan},
            'success_url': f'{FRONTEND_URL}/vip-mcp?success=1' if plan == 'vip' else f'{FRONTEND_URL}/pricing?success=1',
            'cancel_url': f'{FRONTEND_URL}/pricing?canceled=1',
        }
        if resolved_promo_id:
            session_params['discounts'] = [{'promotion_code': resolved_promo_id}]
        else:
            session_params['allow_promotion_codes'] = True
        if STRIPE_MANAGED_PAYMENTS:
            session_params['managed_payments'] = {'enabled': True}

        try:
            session = _stripe.checkout.Session.create(**session_params)
        except Exception as mp_exc:
            if STRIPE_MANAGED_PAYMENTS and 'managed_payments' in str(mp_exc).lower():
                logger.warning('Stripe Managed Payments not active yet (%s); falling back to standard Checkout', mp_exc)
                session_params.pop('managed_payments', None)
                session = _stripe.checkout.Session.create(**session_params)
            else:
                raise

        # Persist the customer id early so we can map webhooks even before
        # the first successful payment. Status stays inactive until webhook.
        subscription_store.upsert_subscription(
            user_id,
            supabase=supabase if SUPABASE_AVAILABLE else None,
            stripe_customer_id=customer_id,
        )

        return jsonify({'url': session.url, 'id': session.id})
    except Exception as e:
        logger.error('Stripe checkout failed: %s', e)
        return jsonify({'error': 'Failed to create checkout session'}), 502


@app.route('/api/billing-portal', methods=['POST'])
@require_auth
def create_billing_portal_session():
    """Stripe Customer Portal: lets a subscriber cancel or change their card
    without contacting us (required for a fair recurring weekly charge)."""
    if not STRIPE_AVAILABLE:
        return jsonify({'error': 'Payments not configured'}), 503
    user_id = getattr(request, 'user_id', 'anonymous')
    if not user_id or user_id == 'anonymous':
        return jsonify({'error': 'Authentication required'}), 401
    sub = subscription_store.get_subscription(
        user_id,
        email=getattr(request, 'user_email', None),
        supabase=supabase if SUPABASE_AVAILABLE else None,
        stripe_mod=_stripe if STRIPE_AVAILABLE else None,
    )
    customer_id = (sub or {}).get('stripe_customer_id')
    if not customer_id:
        return jsonify({'error': 'No subscription found'}), 404
    try:
        session = _stripe.billing_portal.Session.create(
            customer=customer_id, return_url=f'{FRONTEND_URL}/pricing')
        return jsonify({'url': session.url})
    except Exception as e:
        logger.error('Stripe billing portal failed: %s', e)
        return jsonify({'error': 'Failed to open billing portal'}), 502


@app.route('/api/subscription/status', methods=['GET'])
@require_auth
def subscription_status():
    """Return the current user's subscription status.

    Pass ``?refresh=1`` (e.g. after returning from Stripe Checkout) to bypass
    the short-lived cache and verify directly with Stripe.
    """
    user_id = getattr(request, 'user_id', 'anonymous')
    email = getattr(request, 'user_email', None)
    payments_configured = bool(STRIPE_AVAILABLE and (STRIPE_PRICE_ID_WEEKLY or STRIPE_PRICE_ID_MONTHLY or STRIPE_PRICE_ID or STRIPE_PRICE_ID_VIP))
    force_refresh = request.args.get('refresh', '').strip().lower() in ('1', 'true', 'yes')
    ent = _resolve_user_entitlements(user_id, email, refresh=force_refresh)
    return jsonify({
        'active': ent['active'],
        'status': ent['status'],
        'current_period_end': ent['current_period_end'],
        'plan': ent['plan'],
        'isVip': ent['isVip'],
        'isOwner': ent['isOwner'],
        'mcpAccess': ent['mcpAccess'],
        'paymentsConfigured': payments_configured,
    })


def _iso_from_epoch(ts):
    """Convert a Stripe epoch timestamp to an ISO-8601 string (UTC), or None."""
    return subscription_store.iso_from_epoch(ts)


def _user_id_from_subscription(sub_obj: dict) -> str | None:
    """Resolve our user_id from a Stripe subscription object.

    Prefers subscription metadata; falls back to cache, Supabase, or Stripe
    customer metadata.
    """
    meta = (sub_obj.get('metadata') or {})
    uid = meta.get('user_id')
    if uid:
        return str(uid)
    customer_id = sub_obj.get('customer')
    if customer_id:
        return subscription_store.get_user_id_by_customer(
            str(customer_id),
            supabase=supabase if SUPABASE_AVAILABLE else None,
            stripe_mod=_stripe if STRIPE_AVAILABLE else None,
        )
    return None


def _sync_subscription_from_stripe(sub_obj: dict) -> None:
    """Upsert subscription state from a Stripe subscription object."""
    user_id = _user_id_from_subscription(sub_obj)
    if not user_id:
        logger.warning('Stripe webhook: could not map subscription %s to a user', sub_obj.get('id'))
        return
    plan_s, price_id_s, _lk = subscription_store.extract_plan_and_price(sub_obj)
    subscription_store.upsert_subscription(
        user_id,
        supabase=supabase if SUPABASE_AVAILABLE else None,
        stripe_customer_id=sub_obj.get('customer'),
        stripe_subscription_id=sub_obj.get('id'),
        status=sub_obj.get('status'),
        current_period_end=_iso_from_epoch(_period_end(sub_obj)),
        plan=plan_s,
        stripe_price_id=price_id_s,
    )


def _period_end(sub_obj: dict):
    """Period end epoch. Newer Stripe API versions moved it from the
    subscription onto its items; read whichever is present."""
    return subscription_store.period_end_epoch(sub_obj)


# Simple in-memory idempotency guard against Stripe event retries.
_processed_stripe_events: dict = {}


@app.route('/api/stripe/webhook', methods=['POST'])
def stripe_webhook():
    """Receive Stripe webhook events and sync subscription state.

    Public endpoint — authenticated solely by the Stripe signature.
    """
    if not STRIPE_AVAILABLE:
        return jsonify({'error': 'Payments not configured'}), 503

    # IMPORTANT: read the raw body BEFORE any request.json access, otherwise
    # signature verification will fail.
    payload = request.get_data()
    sig_header = request.headers.get('Stripe-Signature', '')

    if not STRIPE_WEBHOOK_SECRET:
        logger.error('Stripe webhook received but STRIPE_WEBHOOK_SECRET is not set')
        return jsonify({'error': 'Webhook secret not configured'}), 503

    try:
        event = _stripe.Webhook.construct_event(payload, sig_header, STRIPE_WEBHOOK_SECRET)
        # stripe>=8 objects no longer support dict-style .get(); work on plain dicts.
        event = event.to_dict() if hasattr(event, 'to_dict') else dict(event)
    except ValueError:
        return jsonify({'error': 'Invalid payload'}), 400
    except _stripe.error.SignatureVerificationError:
        return jsonify({'error': 'Invalid signature'}), 400
    except Exception as e:
        logger.error('Stripe webhook parse error: %s', e)
        return jsonify({'error': 'Webhook error'}), 400

    event_id = event.get('id')
    # Idempotency: Stripe retries events; skip ones we've already handled.
    if event_id and event_id in _processed_stripe_events:
        return jsonify({'received': True, 'duplicate': True})

    event_type = event.get('type')
    data_object = (event.get('data') or {}).get('object') or {}

    try:
        if event_type == 'checkout.session.completed':
            # Fetch the full subscription to get status + period end.
            sub_id = data_object.get('subscription')
            session_meta = data_object.get('metadata') or {}
            user_id = data_object.get('client_reference_id') or session_meta.get('user_id')
            session_plan = session_meta.get('plan')
            customer_id = data_object.get('customer')
            if sub_id:
                sub_raw = _stripe.Subscription.retrieve(sub_id)
                sub_obj = sub_raw.to_dict() if hasattr(sub_raw, 'to_dict') else dict(sub_raw)
                # Ensure user_id and plan are present even if metadata was lost.
                if user_id and not (sub_obj.get('metadata') or {}).get('user_id'):
                    sub_obj.setdefault('metadata', {})['user_id'] = user_id
                if session_plan and not (sub_obj.get('metadata') or {}).get('plan'):
                    sub_obj.setdefault('metadata', {})['plan'] = session_plan
                _sync_subscription_from_stripe(sub_obj)
            elif user_id:
                subscription_store.upsert_subscription(
                    str(user_id),
                    supabase=supabase if SUPABASE_AVAILABLE else None,
                    stripe_customer_id=customer_id,
                    status='active',
                    plan=session_plan,
                )

        elif event_type in ('customer.subscription.updated', 'customer.subscription.created'):
            _sync_subscription_from_stripe(data_object)

        elif event_type == 'customer.subscription.deleted':
            user_id = _user_id_from_subscription(data_object)
            if user_id:
                subscription_store.upsert_subscription(
                    user_id,
                    supabase=supabase if SUPABASE_AVAILABLE else None,
                    stripe_customer_id=data_object.get('customer'),
                    stripe_subscription_id=data_object.get('id'),
                    status='canceled',
                    current_period_end=_iso_from_epoch(_period_end(data_object)),
                )

        elif event_type == 'invoice.payment_failed':
            customer_id = data_object.get('customer')
            if customer_id:
                user_id = subscription_store.get_user_id_by_customer(
                    str(customer_id),
                    supabase=supabase if SUPABASE_AVAILABLE else None,
                    stripe_mod=_stripe if STRIPE_AVAILABLE else None,
                )
                if user_id:
                    subscription_store.upsert_subscription(
                        user_id,
                        supabase=supabase if SUPABASE_AVAILABLE else None,
                        stripe_customer_id=customer_id,
                        stripe_subscription_id=data_object.get('subscription'),
                        status='past_due',
                    )
                    subscription_store.invalidate_user(user_id)
        # Other event types are acknowledged but ignored.

        if event_id:
            _processed_stripe_events[event_id] = True
    except Exception as e:
        logger.error('Stripe webhook handling error for %s: %s', event_type, e)
        # Return 500 so Stripe retries transient failures.
        return jsonify({'error': 'Handler error'}), 500

    return jsonify({'received': True})


# =============================================================================
# LIVE SCORES ENDPOINT
# =============================================================================

import threading as _live_threading

_LIVE_ALL_SPORTS = ('football', 'basketball', 'hockey', 'volleyball', 'handball', 'tennis', 'baseball', 'table_tennis', 'mma', 'boxing')
_LIVE_SCORES_TTL = 20
_LIVE_MATCH_DETAIL_TTL = 18
_LIVE_HOT_TTL = 35
_LIVESPORT_CB_COOLDOWN = 180.0
_livesport_cb_until: float = 0.0
_livesport_cb_lock = _live_threading.Lock()
_live_scores_cache_map: dict = {}
_live_match_detail_cache: dict = {}
_live_prob_history: dict = {}
_live_hot_cache: dict = {}


def _fetch_livesport_live_scores_cached(sport: str) -> tuple[list, bool]:
    """Fetch live & finished scores from Livesport + free official/ESPN feeds in parallel."""
    global _livesport_cb_until
    import time as _time
    from concurrent.futures import ThreadPoolExecutor

    key = (sport or 'football').strip().lower()
    now = _time.time()
    cached = _live_scores_cache_map.get(key)
    if cached and now - cached['ts'] < _LIVE_SCORES_TTL:
        return cached['data'], True

    with _livesport_cb_lock:
        skip_livesport = now < _livesport_cb_until

    def _run_livesport() -> tuple[list, str | None]:
        if skip_livesport:
            return [], 'circuit open (failover active)'
        rows: list = []
        ls_error: str | None = None
        try:
            from livesport_feed_client import LivesportFeedClient, LIVESPORT_SPORTS
            client = LivesportFeedClient(
                request_delay=0.02,
                timeout=3,
                max_retries=1,
                use_curl_fallback=False,
            )
            if key == 'all':
                with ThreadPoolExecutor(max_workers=min(8, len(_LIVE_ALL_SPORTS))) as pool:
                    futs = [pool.submit(client.fetch_live_scores, sp) for sp in _LIVE_ALL_SPORTS]
                    for fut in futs:
                        try:
                            rows.extend(fut.result())
                        except Exception as exc:
                            ls_error = str(exc)[:200]
            elif key in LIVESPORT_SPORTS:
                rows = client.fetch_live_scores(key)
            if not rows and getattr(client, 'stats', {}).get('errors', 0) > 0:
                ls_error = getattr(client, 'last_error', None) or 'upstream timeout (circuit open)'
        except Exception as e:
            logger.warning('Livesport live scores failed (%s): %s', key, e)
            rows = []
            ls_error = str(e)[:200]
        return rows, ls_error

    def _run_secondary() -> dict:
        try:
            from multi_source_hub import _fetch_secondary_scores_cached
            return _fetch_secondary_scores_cached(key)
        except Exception as e:
            logger.warning('Multi-source secondary scores failed (%s): %s', key, e)
            return {}

    with ThreadPoolExecutor(max_workers=2) as pool:
        f_ls = pool.submit(_run_livesport)
        f_sec = pool.submit(_run_secondary)
        ls_rows, ls_err = f_ls.result()
        _ = f_sec.result()

    if ls_rows:
        with _livesport_cb_lock:
            _livesport_cb_until = 0.0
    elif ls_err and not skip_livesport:
        with _livesport_cb_lock:
            _livesport_cb_until = _time.time() + _LIVESPORT_CB_COOLDOWN

    scores = ls_rows
    try:
        from multi_source_hub import enrich_live_scores_with_secondary_sources
        scores = enrich_live_scores_with_secondary_sources(ls_rows, key, livesport_error=ls_err)
    except Exception as e:
        logger.warning('Multi-source live enrichment skipped (%s): %s', key, e)

    _live_scores_cache_map[key] = {'data': scores, 'ts': _time.time()}
    return scores, False


_live_preds_cache: dict = {'sig': None, 'by_eid': {}, 'by_pair': {}, 'by_pair_any': {}}


def _norm_live_pick(raw) -> str:
    p = str(raw or '').strip().upper()
    if not p:
        return ''
    if p in ('A', 'HOME', 'H', 'WIN_HOME'):
        return '1'
    if p in ('B', 'AWAY', 'V', 'WIN_AWAY'):
        return '2'
    if p in ('DRAW', 'D', 'TIE'):
        return 'X'
    return p


def _compute_live_pick_status(pick_norm: str, home_score, away_score, status: str):
    if not pick_norm or home_score is None or away_score is None:
        return None
    try:
        hs = int(home_score)
        aws = int(away_score)
    except (TypeError, ValueError):
        return None
    if pick_norm == '1':
        hit = hs > aws
        draw_case = hs == aws
    elif pick_norm == '2':
        hit = aws > hs
        draw_case = hs == aws
    elif pick_norm == 'X':
        hit = hs == aws
        draw_case = False
    elif pick_norm == '1X':
        hit = hs >= aws
        draw_case = False
    elif pick_norm == 'X2':
        hit = aws >= hs
        draw_case = False
    elif pick_norm == '12':
        hit = hs != aws
        draw_case = False
    else:
        return None
    if str(status or '').lower() == 'finished':
        return 'won' if hit else 'lost'
    if hit:
        return 'winning'
    if draw_case:
        return 'drawing'
    return 'losing'


def _load_live_predictions_lookup() -> tuple[dict, dict, dict]:
    """Load normalized PicklyPro predictions for today/yesterday/latest (60s mtime cache)."""
    dates = []
    now_dt = datetime.now()
    for d_off in (0, -1):
        dates.append((now_dt + timedelta(days=d_off)).strftime('%Y-%m-%d'))
    latest = _latest_local_date()
    if latest and latest not in dates:
        dates.append(latest)

    files_with_meta = []
    for d_str in dates:
        for f in find_result_files(d_str):
            sp = _sport_from_filename(f)
            if sp is None:
                continue
            try:
                mt = os.path.getmtime(f)
            except OSError:
                continue
            files_with_meta.append((f, mt, sp))

    sig = (RESULTS_DIR, tuple(sorted((f, mt) for f, mt, _ in files_with_meta)))
    if _live_preds_cache.get('sig') == sig:
        return (
            _live_preds_cache['by_eid'],
            _live_preds_cache['by_pair'],
            _live_preds_cache['by_pair_any'],
        )

    by_eid: dict = {}
    by_pair: dict = {}
    by_pair_any: dict = {}

    for f, _mt, file_sport in files_with_meta:
        for raw_m in load_matches_from_file(f):
            if not isinstance(raw_m, dict):
                continue
            row = raw_m if raw_m.get('sport') else {**raw_m, 'sport': file_sport}
            norm = normalize_match(row)
            if not (norm.get('homeTeam') and norm.get('awayTeam')):
                continue
            # Keep only rows carrying an actual grade, pick, probability, or odds
            has_signal = bool(
                norm.get('predictionGrade')
                or (norm.get('scoring') or {}).get('pick')
                or (norm.get('forebet') or {}).get('prediction')
                or (norm.get('forebet') or {}).get('homeProb') is not None
            )
            if not has_signal:
                continue
            rich = _richness(norm)
            eid = str(norm.get('eventId') or _event_id_from_match(row) or '').strip()
            if eid:
                prev = by_eid.get(eid)
                if prev is None or rich > _richness(prev):
                    by_eid[eid] = norm
            nh = _normalize_team_name(norm.get('homeTeam') or '')
            na = _normalize_team_name(norm.get('awayTeam') or '')
            sp = str(norm.get('sport') or file_sport or '').lower()
            if nh and na:
                pkey = (sp, nh, na)
                prev_p = by_pair.get(pkey)
                if prev_p is None or rich > _richness(prev_p):
                    by_pair[pkey] = norm
                akey = (nh, na)
                prev_a = by_pair_any.get(akey)
                if prev_a is None or rich > _richness(prev_a):
                    by_pair_any[akey] = norm

    _live_preds_cache.update(
        sig=sig,
        by_eid=by_eid,
        by_pair=by_pair,
        by_pair_any=by_pair_any,
    )
    return by_eid, by_pair, by_pair_any


def _enrich_live_rows(rows: list, is_subscriber: bool) -> list:
    """Attach official logos + paywall-safe PicklyPro predictions onto shallow copies."""
    if not rows:
        return []
    out = [dict(r) for r in rows]
    resolve_logos_for_page(out)
    by_eid, by_pair, by_pair_any = _load_live_predictions_lookup()

    for r in out:
        eid = str(r.get('eventId') or r.get('id') or '').strip()
        sp = str(r.get('sport') or '').lower()
        nh = _normalize_team_name(r.get('homeTeam') or '')
        na = _normalize_team_name(r.get('awayTeam') or '')
        m = (
            by_eid.get(eid)
            or by_pair.get((sp, nh, na))
            or by_pair_any.get((nh, na))
        )
        if not m:
            continue

        grade = str(m.get('predictionGrade') or '').strip().upper() or None
        status = str(r.get('status') or '').lower()
        if grade == 'A' and not is_subscriber and status != 'finished':
            r['predictionGrade'] = 'A'
            r['predictionLocked'] = True
            continue

        sc = m.get('scoring') if isinstance(m.get('scoring'), dict) else {}
        fb = m.get('forebet') if isinstance(m.get('forebet'), dict) else {}
        gm = m.get('gemini') if isinstance(m.get('gemini'), dict) else {}
        od = m.get('odds') if isinstance(m.get('odds'), dict) else None

        pick_norm = _norm_live_pick(sc.get('pick') or fb.get('prediction'))
        if pick_norm == '1':
            pick_label = m.get('homeTeam') or r.get('homeTeam') or '1'
            pick_odds = od.get('home') if od else None
        elif pick_norm == '2':
            pick_label = m.get('awayTeam') or r.get('awayTeam') or '2'
            pick_odds = od.get('away') if od else None
        elif pick_norm == 'X':
            pick_label = 'Draw'
            pick_odds = od.get('draw') if od else None
        else:
            pick_label = pick_norm or None
            pick_odds = None

        conf_val = None
        for cand in (gm.get('confidence'), sc.get('confidence'), m.get('confidence'), fb.get('probability')):
            if isinstance(cand, (int, float)) and not isinstance(cand, bool) and math.isfinite(cand) and cand > 0:
                conf_val = round(float(cand), 1)
                break

        pre_probs = None
        if fb.get('homeProb') is not None or fb.get('awayProb') is not None:
            pre_probs = {
                'home': fb.get('homeProb'),
                'draw': fb.get('drawProb'),
                'away': fb.get('awayProb'),
            }

        if grade:
            r['predictionGrade'] = grade
        r['predictionLocked'] = False
        r['hasPrediction'] = True
        if pick_norm:
            r['pick'] = pick_norm
            r['pickLabel'] = pick_label
            r['pickOdds'] = pick_odds
            r['pickStatus'] = _compute_live_pick_status(
                pick_norm, r.get('homeScore'), r.get('awayScore'), status
            )
        if od:
            r['odds'] = od
        if conf_val is not None:
            r['confidence'] = conf_val
        if pre_probs is not None:
            r['preProbs'] = pre_probs
        if sc.get('ev') is not None:
            r['ev'] = sc.get('ev')
        if sc.get('edge') is not None:
            r['edge'] = sc.get('edge')
        if fb.get('exactScore'):
            r['exactScore'] = fb.get('exactScore')
        if fb.get('overUnder'):
            r['overUnder'] = fb.get('overUnder')
        if fb.get('btts'):
            r['btts'] = fb.get('btts')
        if gm.get('recommendation'):
            r['recommendation'] = gm.get('recommendation')
        if m.get('homeForm'):
            r['homeForm'] = list(m.get('homeForm') or [])[:5]
        if m.get('awayForm'):
            r['awayForm'] = list(m.get('awayForm') or [])[:5]
    return out


@app.route('/api/live-scores', methods=['GET'])
@optional_auth
def get_live_scores():
    """Get live & finished scores from Livesport feeds (all sports/leagues) with ESPN fallback."""
    import time as _time

    sport = (request.args.get('sport') or 'football').strip().lower()
    now = _time.time()
    is_subscriber = _current_user_is_subscriber()

    scores, was_cached = _fetch_livesport_live_scores_cached(sport)
    if scores:
        enriched = _enrich_live_rows(scores, is_subscriber)
        sources_used: list = []
        for row in enriched:
            for s in (row.get('dataSources') or []):
                if s and s not in sources_used:
                    sources_used.append(s)
        if not sources_used:
            sources_used = ['livesport']
        return jsonify({
            'scores': enriched,
            'cached': was_cached,
            'source': 'multi' if len(sources_used) >= 2 else sources_used[0],
            'sources': sources_used,
            'failoverActive': ('livesport' not in sources_used and len(enriched) > 0),
            'sport': sport,
            'isSubscriber': is_subscriber,
            'count': len(enriched),
            'timestamp': datetime.now().isoformat(),
        })

    # Fallback to ESPN when Livesport has no scores for this sport
    cache_key = f"espn:{sport}"
    if (_live_scores_cache.get('key') == cache_key and
            now - _live_scores_cache.get('timestamp', 0) < _LIVE_SCORES_TTL):
        enriched = _enrich_live_rows(_live_scores_cache['data'], is_subscriber)
        return jsonify({
            'scores': enriched,
            'cached': True,
            'source': 'espn',
            'sport': sport,
            'isSubscriber': is_subscriber,
            'count': len(enriched),
            'timestamp': datetime.now().isoformat(),
        })

    if not ESPN_AVAILABLE or sport == 'all':
        return jsonify({
            'scores': [],
            'cached': was_cached,
            'source': 'livesport',
            'sport': sport,
            'count': 0,
            'timestamp': datetime.now().isoformat(),
        })

    try:
        all_matches = []
        if sport == 'football':
            for league in ['premier_league', 'la_liga', 'bundesliga', 'serie_a',
                           'ligue_1', 'champions_league', 'europa_league']:
                try:
                    matches = espn_client.get_soccer_scores(league)
                    all_matches.extend(matches)
                except Exception:
                    continue
        else:
            all_matches = espn_client.get_live_scores(sport)

        espn_scores = [m.to_dict() for m in all_matches]
        _live_scores_cache['data'] = espn_scores
        _live_scores_cache['timestamp'] = now
        _live_scores_cache['key'] = cache_key
        enriched = _enrich_live_rows(espn_scores, is_subscriber)

        return jsonify({
            'scores': enriched,
            'cached': False,
            'source': 'espn',
            'sport': sport,
            'isSubscriber': is_subscriber,
            'count': len(enriched),
            'timestamp': datetime.now().isoformat(),
        })
    except Exception as e:
        return jsonify({'scores': [], 'error': str(e), 'source': 'espn', 'sport': sport})


def _fetch_live_match_detail_cached(event_id: str, sport: str = 'football') -> dict:
    import time as _time
    sp = (sport or 'football').strip().lower()
    cache_key = f'{sp}|{event_id}'
    now = _time.time()
    cached = _live_match_detail_cache.get(cache_key)
    if cached and now - cached['ts'] < _LIVE_MATCH_DETAIL_TTL:
        return cached['data']
    empty = {
        'eventId': event_id,
        'stats': [],
        'events': [],
        'substitutions': [],
        'timeline': [],
        'periodScores': [],
        'playByPlay': [],
        'lineups': {
            'homeFormation': '', 'awayFormation': '',
            'homeStarters': [], 'awayStarters': [],
            'homeBench': [], 'awayBench': [],
        },
        'commentary': [],
        'redCardsHome': 0,
        'redCardsAway': 0,
        'yellowCardsHome': 0,
        'yellowCardsAway': 0,
        'goalsHome': 0,
        'goalsAway': 0,
    }
    with _livesport_cb_lock:
        if now < _livesport_cb_until:
            return empty
    try:
        from livesport_feed_client import LivesportFeedClient
        client = LivesportFeedClient(
            request_delay=0.02,
            timeout=4,
            max_retries=1,
            use_curl_fallback=False,
        )
        detail = client.fetch_live_match_detail(event_id, sport=sp)
    except Exception as e:
        logger.warning('live match detail failed (%s/%s): %s', sp, event_id, e)
        detail = empty
    _live_match_detail_cache[cache_key] = {'data': detail, 'ts': now}
    return detail


def _record_live_prob_point(event_id: str, minute: str, home_score, away_score, live_probs: dict) -> list:
    from datetime import timezone as _tz
    pts = _live_prob_history.setdefault(event_id, [])
    point = {
        'ts': datetime.now(_tz.utc).strftime('%H:%M:%S'),
        'minute': str(minute or ''),
        'homeScore': home_score,
        'awayScore': away_score,
        'home': live_probs.get('home', 0.0),
        'draw': live_probs.get('draw', 0.0),
        'away': live_probs.get('away', 0.0),
    }
    if not pts or (
        pts[-1]['minute'] != point['minute']
        or pts[-1]['homeScore'] != point['homeScore']
        or pts[-1]['awayScore'] != point['awayScore']
        or pts[-1]['home'] != point['home']
    ):
        pts.append(point)
        del pts[:-40]
    while len(_live_prob_history) > 200:
        oldest_key = next(iter(_live_prob_history))
        if oldest_key == event_id:
            break
        _live_prob_history.pop(oldest_key, None)
    return list(pts)


def _load_today_pre_probs_lookup() -> tuple[dict, dict]:
    """Load numerical pre-match probabilities only (paywall-safe, zero pick labels)."""
    by_eid: dict = {}
    by_pair: dict = {}
    today = datetime.now().strftime('%Y-%m-%d')
    pat = _re.compile(rf'^matches_{_re.escape(today)}_([a-z_]+?)(?:_forebet|_pickly)\.json$')
    if not os.path.isdir(RESULTS_DIR):
        return by_eid, by_pair
    for fname in os.listdir(RESULTS_DIR):
        if not pat.match(fname):
            continue
        try:
            with open(os.path.join(RESULTS_DIR, fname), encoding='utf-8') as fh:
                payload = json.load(fh)
        except Exception:
            continue
        for m in (payload.get('matches') or []):
            if not isinstance(m, dict):
                continue
            fb = m.get('forebet') if isinstance(m.get('forebet'), dict) else {}
            ph = fb.get('homeProb')
            pd = fb.get('drawProb')
            pa = fb.get('awayProb')
            if ph is None or pa is None:
                continue
            probs = {'home': ph, 'draw': pd, 'away': pa}
            eid = _event_id_from_match(m)
            if eid:
                by_eid[eid] = probs
            ht = _normalize_team_name(m.get('homeTeam') or '')
            at = _normalize_team_name(m.get('awayTeam') or '')
            if ht and at:
                by_pair[(ht, at)] = probs
    return by_eid, by_pair


@app.route('/api/live-match', methods=['GET'])
def get_live_match():
    """Live cumulative stats, timeline, play-by-play, lineups, commentary, and dynamic win prob."""
    event_id = (request.args.get('event_id') or '').strip()
    if not event_id:
        return jsonify({'error': 'event_id parameter required'}), 400
    sport = (request.args.get('sport') or 'football').strip().lower()
    status = (request.args.get('status') or '').strip().lower() or None
    minute = (request.args.get('minute') or '').strip() or None

    def _opt_int(val):
        try:
            return int(val) if val not in (None, '') else None
        except (TypeError, ValueError):
            return None

    def _opt_float(val):
        try:
            return float(val) if val not in (None, '') else None
        except (TypeError, ValueError):
            return None

    home_score = _opt_int(request.args.get('home_score'))
    away_score = _opt_int(request.args.get('away_score'))
    home_arg = (request.args.get('home') or '').strip()
    away_arg = (request.args.get('away') or '').strip()
    date_arg = (request.args.get('date') or '').strip() or None

    hit = None
    is_secondary_id = event_id.startswith(('nhl:', 'mlb:', 'espn:'))
    if home_score is None or away_score is None or not status or is_secondary_id:
        live_rows, _ = _fetch_livesport_live_scores_cached(sport)
        hit = next((r for r in live_rows if r.get('eventId') == event_id or r.get('id') == event_id), None)
        if not hit and home_arg and away_arg:
            h_n = _normalize_team_name(home_arg)
            a_n = _normalize_team_name(away_arg)
            hit = next(
                (
                    r for r in live_rows
                    if _normalize_team_name(r.get('homeTeam') or '') == h_n
                    and _normalize_team_name(r.get('awayTeam') or '') == a_n
                ),
                None,
            )
        if hit:
            if home_score is None:
                home_score = hit.get('homeScore')
            if away_score is None:
                away_score = hit.get('awayScore')
            if not status:
                status = hit.get('status')
            if not minute:
                minute = hit.get('minute') or hit.get('time') or ''
            if not home_arg:
                home_arg = str(hit.get('homeTeam') or '').strip()
            if not away_arg:
                away_arg = str(hit.get('awayTeam') or '').strip()

    source_ids: dict = dict((hit.get('sourceIds') if isinstance(hit, dict) else None) or {})
    row_sources: list = list((hit.get('dataSources') if isinstance(hit, dict) else None) or [])
    if event_id.startswith('nhl:'):
        source_ids['nhl'] = event_id[4:]
    elif event_id.startswith('mlb:'):
        source_ids['mlb'] = event_id[4:]
    elif event_id.startswith('espn:'):
        source_ids['espn'] = event_id[5:]
    for qp, pkey in (('nhl_id', 'nhl'), ('espn_id', 'espn'), ('mlb_id', 'mlb')):
        qv = (request.args.get(qp) or '').strip()
        if qv:
            source_ids[pkey] = qv

    status = status or 'live'
    minute = minute or ''
    if is_secondary_id and 'livesport' not in source_ids:
        detail = {
            'eventId': event_id,
            'stats': [],
            'events': [],
            'substitutions': [],
            'timeline': [],
            'periodScores': [],
            'playByPlay': [],
            'lineups': {
                'homeFormation': '', 'awayFormation': '',
                'homeStarters': [], 'awayStarters': [],
                'homeBench': [], 'awayBench': [],
            },
            'commentary': [],
            'redCardsHome': 0,
            'redCardsAway': 0,
            'yellowCardsHome': 0,
            'yellowCardsAway': 0,
            'goalsHome': 0,
            'goalsAway': 0,
            'dataSources': [],
        }
    else:
        detail = _fetch_live_match_detail_cached(
            source_ids.get('livesport') or event_id,
            sport=sport,
        )

    raw_lineups = detail.get('lineups') if isinstance(detail.get('lineups'), dict) else {}
    lineups = dict(raw_lineups)
    has_starters = bool(lineups.get('homeStarters') or lineups.get('awayStarters'))
    if any(source_ids.get(p) for p in ('nhl', 'mlb', 'espn')):
        try:
            from multi_source_hub import fetch_and_fuse_secondary_details
            fused = fetch_and_fuse_secondary_details(
                {**detail, 'lineups': lineups},
                sport=sport,
                source_ids=source_ids,
                home=home_arg,
                away=away_arg,
            )
            detail = fused
            lineups = dict(fused.get('lineups') or {})
            has_starters = bool(lineups.get('homeStarters') or lineups.get('awayStarters'))
        except Exception as e:
            logger.debug('Multi-source detail fusion skipped (%s): %s', event_id, e)
    if not has_starters and home_arg and away_arg:
        try:
            from livesport_feed_client import fetch_espn_live_lineups
            espn_li = fetch_espn_live_lineups(sport, home_arg, away_arg, date_str=date_arg)
            if espn_li.get('homeStarters') or espn_li.get('awayStarters'):
                lineups = espn_li
                has_starters = True
        except Exception as e:
            logger.debug('ESPN lineup fallback skipped (%s): %s', event_id, e)
    if not has_starters and home_arg and away_arg:
        snap_path = os.path.join(os.path.dirname(__file__), 'outputs', 'lineups_latest.json')
        if os.path.exists(snap_path):
            try:
                with open(snap_path, 'r', encoding='utf-8') as fh:
                    snap = json.load(fh)
                from tools import availability_sources as avs
                def _snap_xi(target_name: str):
                    _k, rows = avs.lookup_team_rows(snap, sport, target_name)
                    return [
                        {
                            'name': str(p.get('name') or '').strip(),
                            'number': str(p.get('jersey') or p.get('number') or '').strip(),
                            'position': str(p.get('position') or '').strip(),
                        }
                        for p in rows
                        if isinstance(p, dict) and p.get('name') and str(p.get('status') or '').lower() in ('plays', 'starter', 'confirmed', 'expected', 'active', 'xi')
                    ]
                hs = _snap_xi(home_arg)
                aws = _snap_xi(away_arg)
                if hs or aws:
                    lineups = {
                        'homeFormation': '',
                        'awayFormation': '',
                        'homeStarters': hs,
                        'awayStarters': aws,
                        'homeBench': [],
                        'awayBench': [],
                        'source': 'snapshot',
                        'confirmed': False,
                    }
            except Exception:
                pass

    pre_h = _opt_float(request.args.get('pre_home'))
    pre_d = _opt_float(request.args.get('pre_draw'))
    pre_a = _opt_float(request.args.get('pre_away'))
    pre_probs = {'home': pre_h, 'draw': pre_d, 'away': pre_a} if (pre_h is not None and pre_a is not None) else None

    from live_match_analyzer import analyze_live_match
    analysis = analyze_live_match(
        sport=sport,
        status=status,
        home_score=home_score,
        away_score=away_score,
        minute=minute,
        stats=detail.get('stats') or [],
        events_info=detail,
        pre_probs=pre_probs,
    )
    prob_history = _record_live_prob_point(event_id, minute, home_score, away_score, analysis.get('liveProbs') or {})

    data_sources: list = []
    for s in (row_sources + list(detail.get('dataSources') or [])):
        if s and s not in data_sources:
            data_sources.append(s)
    if lineups.get('source') == 'espn' and 'espn' not in data_sources:
        data_sources.append('espn')
    if not data_sources:
        data_sources = ['livesport']

    return jsonify({
        'eventId': event_id,
        'sport': sport,
        'status': status,
        'minute': minute,
        'homeScore': home_score,
        'awayScore': away_score,
        'stats': detail.get('stats') or [],
        'events': detail.get('events') or [],
        'substitutions': detail.get('substitutions') or [],
        'timeline': detail.get('timeline') or detail.get('events') or [],
        'periodScores': detail.get('periodScores') or [],
        'playByPlay': detail.get('playByPlay') or [],
        'lineups': lineups,
        'commentary': detail.get('commentary') or [],
        'probHistory': prob_history,
        'redCardsHome': detail.get('redCardsHome', 0),
        'redCardsAway': detail.get('redCardsAway', 0),
        'yellowCardsHome': detail.get('yellowCardsHome', 0),
        'yellowCardsAway': detail.get('yellowCardsAway', 0),
        'analysis': analysis,
        'source': 'multi' if len(data_sources) >= 2 else data_sources[0],
        'dataSources': data_sources,
        'sourceIds': source_ids,
        'updatedAt': datetime.now().isoformat(),
    })


@app.route('/api/live-hot', methods=['GET'])
@optional_auth
def get_live_hot():
    """Live Momentum Scanner: surface the most compelling ongoing matches (paywall-safe)."""
    import time as _time
    from concurrent.futures import ThreadPoolExecutor

    sport = (request.args.get('sport') or 'all').strip().lower()
    now = _time.time()
    is_subscriber = _current_user_is_subscriber()
    cached = _live_hot_cache.get(sport)
    if cached and now - cached['ts'] < _LIVE_HOT_TTL:
        base = dict(cached['data'])
        base['matches'] = _enrich_live_rows(base.get('matches') or [], is_subscriber)
        base['isSubscriber'] = is_subscriber
        return jsonify(base)

    live_all, _ = _fetch_livesport_live_scores_cached(sport)
    ongoing = [r for r in live_all if r.get('status') in ('live', 'halftime')]
    if not ongoing:
        empty = {'sport': sport, 'count': 0, 'liveTotal': 0, 'matches': [], 'updatedAt': datetime.now().isoformat()}
        _live_hot_cache[sport] = {'data': empty, 'ts': now}
        return jsonify(empty)

    pre_by_eid, pre_by_pair = _load_today_pre_probs_lookup()

    def _pre_for(row: dict):
        eid = row.get('eventId') or row.get('id')
        if eid and eid in pre_by_eid:
            return pre_by_eid[eid]
        pair = (_normalize_team_name(row.get('homeTeam') or ''), _normalize_team_name(row.get('awayTeam') or ''))
        return pre_by_pair.get(pair)

    def _cand_rank(row: dict) -> tuple:
        has_pre = 0 if _pre_for(row) else 1
        diff = abs(int(row.get('homeScore') or 0) - int(row.get('awayScore') or 0))
        return (has_pre, diff)

    def _fetch_hot_detail(row: dict) -> dict:
        eid = str(row.get('eventId') or row.get('id') or '')
        sp = str(row.get('sport') or 'football')
        sids = dict(row.get('sourceIds') or {})
        is_sec = eid.startswith(('nhl:', 'mlb:', 'espn:'))
        base = {'eventId': eid, 'stats': [], 'events': [], 'timeline': [], 'periodScores': [], 'lineups': {}} if (is_sec and 'livesport' not in sids) else _fetch_live_match_detail_cached(sids.get('livesport') or eid, sp)
        if any(sids.get(p) for p in ('nhl', 'mlb', 'espn')):
            try:
                from multi_source_hub import fetch_and_fuse_secondary_details
                return fetch_and_fuse_secondary_details(base, sport=sp, source_ids=sids, home=row.get('homeTeam') or '', away=row.get('awayTeam') or '')
            except Exception:
                return base
        return base

    candidates = sorted(ongoing, key=_cand_rank)[:12]
    details_by_id: dict = {}
    with ThreadPoolExecutor(max_workers=min(6, len(candidates))) as pool:
        futs = {
            pool.submit(_fetch_hot_detail, c): c
            for c in candidates
            if (c.get('eventId') or c.get('id'))
        }
        for fut, c in futs.items():
            eid = c.get('eventId') or c.get('id')
            try:
                details_by_id[eid] = fut.result()
            except Exception:
                details_by_id[eid] = {}

    from live_match_analyzer import analyze_live_match
    scored: list = []
    for c in candidates:
        eid = c.get('eventId') or c.get('id')
        sp = (c.get('sport') or 'football').lower()
        hs = int(c.get('homeScore') or 0)
        aws = int(c.get('awayScore') or 0)
        diff = hs - aws
        det = details_by_id.get(eid) or {}
        pre = _pre_for(c)
        analysis = analyze_live_match(
            sport=sp,
            status=c.get('status') or 'live',
            home_score=hs,
            away_score=aws,
            minute=c.get('minute') or c.get('time') or '',
            stats=det.get('stats') or [],
            events_info=det,
            pre_probs=pre,
        )
        pressure = int(analysis.get('pressureIndex') or 0)
        signals = analysis.get('signals') or []
        rc_h = int(det.get('redCardsHome') or 0)
        rc_a = int(det.get('redCardsAway') or 0)
        hot = 0
        if rc_h != rc_a:
            hot += 35
        if pre:
            try:
                ph = float(pre.get('home') or 0)
                pa = float(pre.get('away') or 0)
                if (ph >= 52 and diff <= 0 and pressure >= 20) or (pa >= 52 and diff >= 0 and pressure <= -20):
                    hot += 30
            except (TypeError, ValueError):
                pass
        if signals:
            hot += 12 * min(3, len(signals))
        if abs(pressure) >= 25:
            hot += 15
        comeback = analysis.get('comebackAlert')
        if isinstance(comeback, dict):
            hot += 35 if comeback.get('rating') == 'HIGH' else 25
        close_cap = 8 if sp == 'basketball' else 1
        if abs(diff) <= close_cap:
            hot += 10
        hot = min(100, hot)

        scored.append({
            'eventId': eid,
            'sport': sp,
            'homeTeam': c.get('homeTeam') or '',
            'awayTeam': c.get('awayTeam') or '',
            'homeLogo': c.get('homeLogo'),
            'awayLogo': c.get('awayLogo'),
            'homeScore': hs,
            'awayScore': aws,
            'status': c.get('status') or 'live',
            'minute': c.get('minute') or c.get('time') or '',
            'league': c.get('league') or '',
            'country': c.get('country') or '',
            'hotScore': hot,
            'redCardsHome': rc_h,
            'redCardsAway': rc_a,
            'hasStats': bool(det.get('stats')),
            'comebackAlert': comeback,
            'dataSources': list(c.get('dataSources') or ['livesport']),
            'sourceIds': dict(c.get('sourceIds') or {}),
            'analysis': analysis,
        })

    scored.sort(key=lambda x: (-x['hotScore'], -abs(x['analysis'].get('pressureIndex') or 0)))
    hot_matches = [x for x in scored if x['hotScore'] >= 20]
    if not hot_matches:
        hot_matches = [x for x in scored if x['hasStats'] or x['analysis'].get('signals')][:6]
    for item in hot_matches:
        item.pop('hasStats', None)

    payload = {
        'sport': sport,
        'count': len(hot_matches),
        'liveTotal': len(ongoing),
        'matches': hot_matches[:8],
        'updatedAt': datetime.now().isoformat(),
    }
    _live_hot_cache[sport] = {'data': payload, 'ts': now}
    out_payload = dict(payload)
    out_payload['matches'] = _enrich_live_rows(payload['matches'], is_subscriber)
    out_payload['isSubscriber'] = is_subscriber
    return jsonify(out_payload)


@app.route('/api/data-hub/status', methods=['GET'])
def get_data_hub_status():
    """Public read-only Multi-Source Data Hub health & archive telemetry."""
    from multi_source_hub import get_hub_status
    return jsonify(get_hub_status(RESULTS_DIR))


# Serve sample data for development
@app.route('/api/sample', methods=['GET'])
def get_sample_data():
    """Return sample data for frontend development."""
    sample_matches = [
        {
            'id': 1,
            'homeTeam': 'Arsenal',
            'awayTeam': 'Chelsea', 
            'time': '19:00',
            'date': datetime.now().strftime('%Y-%m-%d'),
            'league': 'Premier League',
            'country': 'England',
            'sport': 'football',
            'qualifies': True,
            'h2h': {'home': 4, 'draw': 1, 'away': 0, 'total': 5, 'winRate': 80},
            'homeForm': ['W', 'W', 'W', 'L', 'W'],
            'awayForm': ['L', 'W', 'D', 'L', 'L'],
            'formAdvantage': True,
            'odds': {'home': 1.85, 'draw': 3.50, 'away': 4.20, 'bookmaker': 'Pinnacle'},
            'forebet': {'prediction': '1', 'probability': 72, 'exactScore': '2-0'},
            'sofascore': {'home': 68, 'draw': 18, 'away': 14, 'votes': 1250},
            'focusTeam': 'home'
        },
        {
            'id': 2,
            'homeTeam': 'Real Madrid',
            'awayTeam': 'Barcelona',
            'time': '20:00', 
            'date': datetime.now().strftime('%Y-%m-%d'),
            'league': 'La Liga',
            'country': 'Spain',
            'sport': 'football',
            'qualifies': True,
            'h2h': {'home': 3, 'draw': 2, 'away': 0, 'total': 5, 'winRate': 60},
            'homeForm': ['W', 'W', 'W', 'W', 'W'],
            'awayForm': ['W', 'W', 'D', 'W', 'L'],
            'formAdvantage': True,
            'odds': {'home': 2.40, 'draw': 3.30, 'away': 2.90, 'bookmaker': 'Pinnacle'},
            'forebet': {'prediction': '1', 'probability': 48},
            'sofascore': {'home': 45, 'draw': 22, 'away': 33, 'votes': 8750},
            'focusTeam': 'home'
        },
        {
            'id': 3,
            'homeTeam': 'Lakers',
            'awayTeam': 'Celtics',
            'time': '02:30',
            'date': datetime.now().strftime('%Y-%m-%d'),
            'league': 'NBA',
            'country': 'USA',
            'sport': 'basketball',
            'qualifies': True,
            'h2h': {'home': 3, 'draw': 0, 'away': 2, 'total': 5, 'winRate': 60},
            'homeForm': ['W', 'W', 'L', 'W', 'W'],
            'awayForm': ['W', 'L', 'W', 'W', 'W'],
            'formAdvantage': False,
            'odds': {'home': 1.95, 'away': 1.90, 'bookmaker': 'Pinnacle'},
            'forebet': {'prediction': '1', 'probability': 55},
            'sofascore': {'home': 52, 'away': 48, 'votes': 890},
            'focusTeam': 'home'
        }
    ]
    
    return jsonify({
        'date': datetime.now().strftime('%Y-%m-%d'),
        'sport': 'all',
        'matches': sample_matches,
        'stats': {
            'total': len(sample_matches),
            'qualifying': 3,
            'formAdvantage': 2
        },
        'sportCounts': {'football': 2, 'basketball': 1}
    })


# =============================================================================
# WEATHER ENDPOINT (Open-Meteo – free, no API key needed)
# =============================================================================

# Simple in-memory cache for weather data (city → data, keyed with date)
_weather_cache: dict = {}

# Mapping of popular football cities → lat/lon
_CITY_COORDS: dict = {
    'london': (51.50, -0.13), 'manchester': (53.48, -2.24), 'liverpool': (53.41, -2.98),
    'madrid': (40.42, -3.70), 'barcelona': (41.39, 2.17), 'seville': (37.39, -5.98),
    'munich': (48.14, 11.58), 'dortmund': (51.51, 7.47), 'berlin': (52.52, 13.40),
    'paris': (48.86, 2.35), 'lyon': (45.76, 4.84), 'marseille': (43.30, 5.37),
    'milan': (45.46, 9.19), 'rome': (41.90, 12.50), 'turin': (45.07, 7.69), 'naples': (40.85, 14.27),
    'amsterdam': (52.37, 4.90), 'lisbon': (38.72, -9.14), 'porto': (41.16, -8.63),
    'warsaw': (52.23, 21.01), 'krakow': (50.06, 19.94), 'lodz': (51.75, 19.47),
    'istanbul': (41.01, 28.98), 'athens': (37.98, 23.73), 'moscow': (55.76, 37.62),
    'buenos aires': (-34.60, -58.38), 'sao paulo': (-23.55, -46.63),
    'new york': (40.71, -74.01), 'los angeles': (34.05, -118.24),
}


def _guess_city_coords(team_or_city: str) -> tuple | None:
    """Try to match a team/city name to known coordinates."""
    lower = team_or_city.lower()
    for city, coords in _CITY_COORDS.items():
        if city in lower:
            return coords
    return None


@app.route('/api/weather', methods=['GET'])
def get_weather():
    """
    Get weather for a match location using Open-Meteo (free, no key).
    Params: ?city=London or ?lat=51.5&lon=-0.13  &date=2026-02-20
    Returns: { temp, feelsLike, windSpeed, humidity, precipitation, weatherCode, description }
    """
    import time as _time
    import urllib.request
    import urllib.error

    city = request.args.get('city', '')
    lat = request.args.get('lat', type=float)
    lon = request.args.get('lon', type=float)
    date = request.args.get('date', datetime.now().strftime('%Y-%m-%d'))

    # Resolve coordinates
    if lat is None or lon is None:
        coords = _guess_city_coords(city)
        if coords:
            lat, lon = coords
        else:
            return jsonify({'error': f'Unknown city: {city}. Provide lat/lon params.'}), 400

    # Cache key
    cache_key = f"{lat:.2f},{lon:.2f},{date}"
    now = _time.time()
    cached = _weather_cache.get(cache_key)
    if cached and now - cached['ts'] < 3600:  # 1 hour cache
        return jsonify(cached['data'])

    # Fetch from Open-Meteo
    url = (
        f"https://api.open-meteo.com/v1/forecast?"
        f"latitude={lat}&longitude={lon}"
        f"&daily=temperature_2m_max,temperature_2m_min,apparent_temperature_max,"
        f"precipitation_sum,windspeed_10m_max,weathercode"
        f"&timezone=auto&start_date={date}&end_date={date}"
    )

    # Weather code descriptions
    WMO_DESCRIPTIONS = {
        0: 'Clear sky', 1: 'Mainly clear', 2: 'Partly cloudy', 3: 'Overcast',
        45: 'Fog', 48: 'Depositing rime fog',
        51: 'Light drizzle', 53: 'Moderate drizzle', 55: 'Dense drizzle',
        61: 'Slight rain', 63: 'Moderate rain', 65: 'Heavy rain',
        66: 'Light freezing rain', 67: 'Heavy freezing rain',
        71: 'Slight snow', 73: 'Moderate snow', 75: 'Heavy snow',
        77: 'Snow grains', 80: 'Slight rain showers', 81: 'Moderate rain showers',
        82: 'Violent rain showers', 85: 'Slight snow showers', 86: 'Heavy snow showers',
        95: 'Thunderstorm', 96: 'Thunderstorm with slight hail', 99: 'Thunderstorm with heavy hail',
    }

    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'BigOneSportsApp/1.0'})
        with urllib.request.urlopen(req, timeout=5) as resp:
            raw = json.loads(resp.read().decode())

        daily = raw.get('daily', {})
        temp_max = daily.get('temperature_2m_max', [None])[0]
        temp_min = daily.get('temperature_2m_min', [None])[0]
        feels_like = daily.get('apparent_temperature_max', [None])[0]
        precip = daily.get('precipitation_sum', [None])[0]
        wind = daily.get('windspeed_10m_max', [None])[0]
        code = daily.get('weathercode', [None])[0]

        result = {
            'city': city or f'{lat},{lon}',
            'date': date,
            'tempMax': temp_max,
            'tempMin': temp_min,
            'feelsLike': feels_like,
            'precipitation': precip,
            'windSpeed': wind,
            'weatherCode': code,
            'description': WMO_DESCRIPTIONS.get(code, 'Unknown'),
            'unit': '°C',
        }

        _weather_cache[cache_key] = {'data': result, 'ts': now}
        # Prune old cache entries
        if len(_weather_cache) > 200:
            oldest = sorted(_weather_cache.items(), key=lambda x: x[1]['ts'])[:50]
            for k, _ in oldest:
                _weather_cache.pop(k, None)

        return jsonify(result)

    except (urllib.error.URLError, Exception) as e:
        return jsonify({'error': f'Weather fetch failed: {str(e)}'}), 502


# =============================================================================
# FOOTBALL-DATA.ORG ENDPOINTS (free tier: 10 req/min, token via env)
# =============================================================================

_fd_cache: dict = {}  # key → {data, ts}
_FD_TTL = 600  # 10-minute cache

_FD_COMPETITIONS = {
    'PL': 'Premier League',
    'PD': 'La Liga',
    'BL1': 'Bundesliga',
    'SA': 'Serie A',
    'FL1': 'Ligue 1',
    'CL': 'Champions League',
    'EL': 'Europa League',
    'PPL': 'Primeira Liga',
    'DED': 'Eredivisie',
}


def _fd_fetch(path: str) -> dict | None:
    """Fetch from football-data.org with caching and rate-limit awareness."""
    import time as _time
    import urllib.request, urllib.error

    api_key = os.environ.get('FOOTBALL_DATA_API_KEY', '')
    if not api_key:
        return None

    now = _time.time()
    cached = _fd_cache.get(path)
    if cached and now - cached['ts'] < _FD_TTL:
        return cached['data']

    url = f'https://api.football-data.org/v4{path}'
    req = urllib.request.Request(url, headers={
        'X-Auth-Token': api_key,
        'User-Agent': 'BigOneSportsApp/1.0',
    })

    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode())
        _fd_cache[path] = {'data': data, 'ts': now}
        return data
    except Exception as e:
        logger.warning('football-data.org %s: %s', path, e)
        return None


@app.route('/api/standings', methods=['GET'])
def get_standings():
    """Get league standings. ?league=PL (default: Premier League)."""
    league = request.args.get('league', 'PL').upper()
    if league not in _FD_COMPETITIONS:
        return jsonify({'error': f'Unknown league code. Available: {list(_FD_COMPETITIONS.keys())}'}), 400

    data = _fd_fetch(f'/competitions/{league}/standings')
    if not data:
        return jsonify({'error': 'Football-Data.org unavailable or API key missing. Set FOOTBALL_DATA_API_KEY env var.'}), 503

    standings = []
    for table in data.get('standings', []):
        if table.get('type') != 'TOTAL':
            continue
        for row in table.get('table', []):
            standings.append({
                'position': row.get('position'),
                'team': row.get('team', {}).get('name', ''),
                'teamCrest': row.get('team', {}).get('crest', ''),
                'played': row.get('playedGames', 0),
                'won': row.get('won', 0),
                'draw': row.get('draw', 0),
                'lost': row.get('lost', 0),
                'goalsFor': row.get('goalsFor', 0),
                'goalsAgainst': row.get('goalsAgainst', 0),
                'goalDifference': row.get('goalDifference', 0),
                'points': row.get('points', 0),
                'form': row.get('form', ''),
            })

    return jsonify({
        'league': _FD_COMPETITIONS.get(league, league),
        'leagueCode': league,
        'season': data.get('season', {}).get('startDate', ''),
        'standings': standings,
    })


@app.route('/api/standings/leagues', methods=['GET'])
def get_available_leagues():
    """Return available league codes for standings."""
    return jsonify({
        'leagues': [{'code': k, 'name': v} for k, v in _FD_COMPETITIONS.items()]
    })


# ---------------------------------------------------------------------------
# Separate League vs Cup Standings Tables (Livesport snapshots + live fallback)
# ---------------------------------------------------------------------------
_STANDINGS_INDIVIDUAL_SPORTS = frozenset((
    'tennis', 'table_tennis', 'badminton', 'darts', 'snooker', 'mma', 'boxing',
))
_STANDINGS_CUP_TYPES = frozenset((
    'international_cup', 'domestic_cup', 'local_cup', 'national_official',
))
_STANDINGS_DRAW_SPORTS = frozenset((
    'football', 'hockey', 'handball', 'rugby', 'water_polo', 'futsal', 'floorball',
))
_STANDINGS_SNAPSHOT_TTL = 120
_LIVE_STANDINGS_TTL = 1800
_standings_snapshot_cache: dict = {}
_live_standings_cache: dict = {}


def _slug_standing_part(val) -> str:
    return _re.sub(r'[^a-z0-9]+', '-', str(val or '').strip().lower()).strip('-')


def _make_standing_table_id(sport: str, stage_id: str | None, country: str | None, league: str | None) -> str:
    sp = _slug_standing_part(sport) or 'sport'
    st = _re.sub(r'[^A-Za-z0-9_-]+', '', str(stage_id or '').strip())
    if st:
        return f'{sp}:{st}'
    ctry = _slug_standing_part(country) or 'intl'
    lg = _slug_standing_part(league) or 'general'
    return f'{sp}:{ctry}:{lg}'


def _event_id_from_match(match: dict) -> str | None:
    eid = str(match.get('eventId') or match.get('event_id') or match.get('forebet_id') or '').strip()
    if eid:
        return eid
    url = str(match.get('matchUrl') or match.get('match_url') or match.get('url') or '')
    m = _re.search(r'/mecz/([A-Za-z0-9]+)', url)
    return m.group(1) if m else None


def _resolve_competition_meta(sport: str, league: str, country: str, comp_type: str | None = None) -> tuple[str | None, str]:
    ct = str(comp_type or '').strip().lower()
    if not ct:
        try:
            from competition_classifier import classify_competition
            ct = str(classify_competition(league or '', country or '', sport=(sport or 'football')) or '').strip().lower()
        except Exception:
            ct = ''
    if ct == 'league':
        return ct, 'league'
    if ct in _STANDINGS_CUP_TYPES:
        return ct, 'cup'
    if ct == 'friendly':
        return ct, 'friendly'
    return (ct or None), 'unknown'


def _normalize_team_name(name: str) -> str:
    import unicodedata
    s = str(name or '').replace('ł', 'l').replace('Ł', 'L')
    s = ''.join(ch for ch in unicodedata.normalize('NFKD', s) if not unicodedata.combining(ch))
    return _re.sub(r'[^a-z0-9]+', ' ', s.strip().lower()).strip()


def _team_overlap(a: str, b: str) -> float:
    ta = set(_normalize_team_name(a).split())
    tb = set(_normalize_team_name(b).split())
    if not ta or not tb:
        return 0.0
    inter = len(ta & tb)
    if inter == 0:
        return 0.0
    return inter / min(len(ta), len(tb))


def _find_team_standing_row(rows: list, team_name: str | None) -> dict | None:
    if not rows or not team_name:
        return None
    target = _normalize_team_name(team_name)
    if not target:
        return None
    for row in rows:
        if _normalize_team_name(row.get('team') or '') == target:
            return row
    best, best_score = None, 0.0
    for row in rows:
        sc = _team_overlap(target, row.get('team') or '')
        if sc > best_score:
            best, best_score = row, sc
    return best if best_score >= 0.6 else None


def _build_standing_comparison(home_row: dict | None, away_row: dict | None) -> dict | None:
    if not home_row or not away_row:
        return None
    hp, ap = home_row.get('position'), away_row.get('position')
    hpts, apts = home_row.get('points'), away_row.get('points')
    hppg, appg = home_row.get('ppg'), away_row.get('ppg')
    hgd, agd = home_row.get('goalDifference'), away_row.get('goalDifference')
    return {
        'rankDiff': (ap - hp) if (isinstance(hp, (int, float)) and isinstance(ap, (int, float))) else None,
        'pointsDiff': (hpts - apts) if (isinstance(hpts, (int, float)) and isinstance(apts, (int, float))) else None,
        'ppgDiff': round(hppg - appg, 3) if (isinstance(hppg, (int, float)) and isinstance(appg, (int, float))) else None,
        'gdDiff': (hgd - agd) if (isinstance(hgd, (int, float)) and isinstance(agd, (int, float))) else None,
    }


def _fetch_live_standings_cached(event_id: str, stage_id: str | None = None) -> list:
    import time as _time
    if not event_id:
        return []
    key = f"{stage_id or ''}|{event_id}"
    now = _time.time()
    cached = _live_standings_cache.get(key)
    if cached and now - cached['ts'] < _LIVE_STANDINGS_TTL:
        return cached['rows']
    try:
        from livesport_feed_client import LivesportFeedClient, standings_rows_sorted
        client = LivesportFeedClient(request_delay=0.05, timeout=10, max_retries=2)
        table = client.fetch_standings(event_id, stage_id=stage_id)
        rows = standings_rows_sorted(table) if table else []
    except Exception as e:
        logger.warning('live standings lookup failed (%s): %s', event_id, e)
        rows = []
    _live_standings_cache[key] = {'rows': rows, 'ts': now}
    return rows


_live_h2h_cache: dict = {}


def _fetch_live_h2h_cached(event_id: str, sport: str, home: str, away: str) -> dict:
    import time as _time
    if not event_id:
        return {}
    key = f"{sport}|{event_id}"
    now = _time.time()
    cached = _live_h2h_cache.get(key)
    if cached and now - cached['ts'] < _LIVE_STANDINGS_TTL:
        return cached['data']
    try:
        from livesport_feed_client import LivesportFeedClient
        client = LivesportFeedClient(request_delay=0.05, timeout=10, max_retries=2)
        h2h = client.fetch_h2h(event_id, home, away, sport, limit=15)
    except Exception as e:
        logger.warning('live h2h lookup failed (%s): %s', event_id, e)
        h2h = {}
    _live_h2h_cache[key] = {'data': h2h, 'ts': now}
    return h2h


def _load_standings_snapshots(date_str: str | None = None) -> dict:
    import time as _time
    now = _time.time()
    cache_key = (RESULTS_DIR, date_str or '__latest__')
    cached = _standings_snapshot_cache.get(cache_key)
    if cached and now - cached['ts'] < _STANDINGS_SNAPSHOT_TTL:
        return cached['data']

    snap_pat = _re.compile(r'^standings_(\d{4}-\d{2}-\d{2})_([a-z_]+)\.json$')
    match_pat = _re.compile(r'^matches_(\d{4}-\d{2}-\d{2})_([a-z_]+?)(?:_forebet|_pickly)\.json$')
    snap_by_date: dict[str, list[str]] = {}
    match_by_date: dict[str, list[tuple[str, str]]] = {}

    if os.path.isdir(RESULTS_DIR):
        for fname in os.listdir(RESULTS_DIR):
            sm = snap_pat.match(fname)
            if sm:
                snap_by_date.setdefault(sm.group(1), []).append(os.path.join(RESULTS_DIR, fname))
                continue
            mm = match_pat.match(fname)
            if mm:
                match_by_date.setdefault(mm.group(1), []).append((mm.group(2), os.path.join(RESULTS_DIR, fname)))

    if date_str and (date_str in snap_by_date or date_str in match_by_date):
        target_date = date_str
    elif snap_by_date:
        target_date = max(snap_by_date.keys())
    elif match_by_date:
        target_date = max(match_by_date.keys())
    else:
        target_date = date_str or ''

    def _parse_snapshot_entries(path: str, snap_date: str) -> list[dict]:
        out: list[dict] = []
        try:
            with open(path, encoding='utf-8') as fh:
                payload = json.load(fh)
        except Exception as e:
            logger.warning('standings snapshot read failed (%s): %s', path, e)
            return out
        raw_tables = payload.get('tables') if isinstance(payload, dict) else None
        if not isinstance(raw_tables, dict):
            return out
        for tid, raw in raw_tables.items():
            if not isinstance(raw, dict):
                continue
            sport = str(raw.get('sport') or payload.get('sport') or 'football').lower()
            if sport in _STANDINGS_INDIVIDUAL_SPORTS:
                continue
            league = str(raw.get('league') or '').strip()
            country = str(raw.get('country') or '').strip()
            comp_type, cat = _resolve_competition_meta(sport, league, country, raw.get('competitionType'))
            if raw.get('category') in ('league', 'cup'):
                cat = raw['category']
            if cat not in ('league', 'cup'):
                continue
            rows = raw.get('rows') if isinstance(raw.get('rows'), list) else []
            out.append({
                'tableId': str(raw.get('tableId') or tid),
                'sport': sport,
                'category': cat,
                'competitionType': comp_type or ('league' if cat == 'league' else 'domestic_cup'),
                'league': league,
                'country': country,
                'stageId': raw.get('stageId') or None,
                'sampleEventId': raw.get('sampleEventId') or None,
                'rowCount': int(raw.get('rowCount') or len(rows)),
                'hasSnapshot': len(rows) > 0,
                'rows': rows,
                'snapshotDate': snap_date,
                'updatedAt': raw.get('updatedAt') or payload.get('generatedAt') or '',
            })
        return out

    tables_by_id: dict[str, dict] = {}
    seen_comp_keys: set[tuple[str, str, str, str]] = set()

    for path in sorted(snap_by_date.get(target_date, [])):
        for entry in _parse_snapshot_entries(path, target_date):
            tables_by_id[entry['tableId']] = entry
            seen_comp_keys.add((entry['sport'], entry['category'], entry['country'].lower(), entry['league'].lower()))

    recent_dates = sorted(
        d for d in snap_by_date.keys() if (not target_date or d <= target_date)
    )[-14:]
    recent_by_id: dict[str, dict] = {}
    for d in recent_dates:
        for path in sorted(snap_by_date.get(d, [])):
            for entry in _parse_snapshot_entries(path, d):
                if entry['hasSnapshot']:
                    recent_by_id[entry['tableId']] = entry

    for sport_hint, path in sorted(match_by_date.get(target_date, [])):
        if sport_hint in _STANDINGS_INDIVIDUAL_SPORTS:
            continue
        try:
            with open(path, encoding='utf-8') as fh:
                payload = json.load(fh)
        except Exception:
            continue
        matches = payload.get('matches') if isinstance(payload, dict) else (payload if isinstance(payload, list) else [])
        for m in matches:
            if not isinstance(m, dict):
                continue
            sport = str(m.get('sport') or sport_hint or 'football').lower()
            if sport in _STANDINGS_INDIVIDUAL_SPORTS:
                continue
            league = str(m.get('league') or '').strip()
            country = str(m.get('country') or '').strip()
            if not league:
                continue
            comp_type, cat = _resolve_competition_meta(
                sport, league, country,
                m.get('competitionType') or m.get('competition_type'),
            )
            if cat not in ('league', 'cup'):
                continue
            comp_key = (sport, cat, country.lower(), league.lower())
            if comp_key in seen_comp_keys:
                continue
            tid = str(m.get('standingsTableId') or m.get('standings_table_id') or '').strip()
            if not tid:
                tid = _make_standing_table_id(sport, None, country, league)
            if tid in tables_by_id:
                continue
            seen_comp_keys.add(comp_key)
            tables_by_id[tid] = {
                'tableId': tid,
                'sport': sport,
                'category': cat,
                'competitionType': comp_type or ('league' if cat == 'league' else 'domestic_cup'),
                'league': league,
                'country': country,
                'stageId': None,
                'sampleEventId': _event_id_from_match(m),
                'rowCount': 0,
                'hasSnapshot': False,
                'rows': [],
                'updatedAt': '',
            }

    leagues = sorted(
        (t for t in tables_by_id.values() if t['category'] == 'league'),
        key=lambda t: (t['sport'], 0 if t['hasSnapshot'] else 1, t['country'].lower(), t['league'].lower()),
    )
    cups = sorted(
        (t for t in tables_by_id.values() if t['category'] == 'cup'),
        key=lambda t: (t['sport'], 0 if t['hasSnapshot'] else 1, t['country'].lower(), t['league'].lower()),
    )
    recent_leagues = sorted(
        (t for t in recent_by_id.values() if t['category'] == 'league'),
        key=lambda t: (t.get('snapshotDate') or '', t.get('updatedAt') or ''),
        reverse=True,
    )
    recent_cups = sorted(
        (t for t in recent_by_id.values() if t['category'] == 'cup'),
        key=lambda t: (t.get('snapshotDate') or '', t.get('updatedAt') or ''),
        reverse=True,
    )
    data = {
        'date': target_date,
        'tables': tables_by_id,
        'leagues': leagues,
        'cups': cups,
        'recentLeagues': recent_leagues,
        'recentCups': recent_cups,
    }
    _standings_snapshot_cache[cache_key] = {'data': data, 'ts': now}
    return data


def _resolve_standing_team_media(team: str, sport: str) -> dict | None:
    if not team:
        return None
    try:
        from team_logo_resolver import resolve_media
        return resolve_media(team, sport, kind='logo', network='none')
    except Exception:
        return None


def _resolve_standing_league_media(league: str, sport: str, country: str) -> dict | None:
    if not league:
        return None
    try:
        from team_logo_resolver import resolve_league_media
        return resolve_league_media(league, sport, country, network='none')
    except Exception:
        return None


def _catalog_item(entry: dict) -> dict:
    lg_media = _resolve_standing_league_media(
        entry.get('league') or '',
        entry.get('sport') or 'football',
        entry.get('country') or '',
    )
    return {
        'tableId': entry['tableId'],
        'sport': entry['sport'],
        'category': entry['category'],
        'competitionType': entry['competitionType'],
        'league': entry['league'],
        'country': entry['country'],
        'stageId': entry['stageId'],
        'sampleEventId': entry['sampleEventId'],
        'rowCount': entry['rowCount'],
        'hasSnapshot': entry['hasSnapshot'],
        'updatedAt': entry['updatedAt'],
        'leagueLogo': lg_media.get('url') if lg_media else None,
        'leagueMedia': lg_media,
    }


def _format_table_payload(
    entry: dict,
    rows: list,
    source: str,
    *,
    home: str | None = None,
    away: str | None = None,
) -> dict:
    sport = entry['sport']
    enriched_rows = []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        copy_row = dict(row)
        tm = _resolve_standing_team_media(str(copy_row.get('team') or ''), sport)
        copy_row['teamLogo'] = tm.get('url') if tm else None
        copy_row['teamMedia'] = tm
        enriched_rows.append(copy_row)
    home_row = _find_team_standing_row(enriched_rows, home)
    away_row = _find_team_standing_row(enriched_rows, away)
    lg_media = _resolve_standing_league_media(
        entry.get('league') or '',
        sport,
        entry.get('country') or '',
    )
    return {
        'tableId': entry['tableId'],
        'sport': sport,
        'category': entry['category'],
        'competitionType': entry['competitionType'],
        'league': entry['league'],
        'country': entry['country'],
        'stageId': entry['stageId'],
        'source': source,
        'rowCount': len(enriched_rows),
        'hasDraws': sport in _STANDINGS_DRAW_SPORTS,
        'rows': enriched_rows,
        'homeRow': home_row,
        'awayRow': away_row,
        'comparison': _build_standing_comparison(home_row, away_row),
        'updatedAt': entry.get('updatedAt') or '',
        'leagueLogo': lg_media.get('url') if lg_media else None,
        'leagueMedia': lg_media,
    }


@app.route('/api/standings/catalog', methods=['GET'])
def get_standings_catalog():
    """Return strictly separated catalogs of league tables and cup tables."""
    date_str = request.args.get('date', '').strip() or None
    sport = request.args.get('sport', '').strip().lower() or None
    category = request.args.get('category', '').strip().lower() or None

    data = _load_standings_snapshots(date_str)
    all_sports = sorted({t['sport'] for t in data['leagues']} | {t['sport'] for t in data['cups']})

    leagues = data['leagues']
    cups = data['cups']
    if sport and sport != 'all':
        leagues = [t for t in leagues if t['sport'] == sport]
        cups = [t for t in cups if t['sport'] == sport]
    if category == 'league':
        cups = []
    elif category == 'cup':
        leagues = []

    return jsonify({
        'date': data['date'],
        'leagues': [_catalog_item(t) for t in leagues],
        'cups': [_catalog_item(t) for t in cups],
        'counts': {'leagues': len(leagues), 'cups': len(cups)},
        'sports': all_sports,
    })


@app.route('/api/standings/table', methods=['GET'])
def get_competition_table():
    """Return a single league or cup table by table_id (snapshot first, cached live fallback)."""
    table_id = request.args.get('table_id', '').strip()
    if not table_id:
        return jsonify({'error': 'table_id parameter required'}), 400
    date_str = request.args.get('date', '').strip() or None
    home = request.args.get('home', '').strip() or None
    away = request.args.get('away', '').strip() or None

    data = _load_standings_snapshots(date_str)
    entry = data['tables'].get(table_id)
    if not entry:
        return jsonify({'error': f'Table not found: {table_id}'}), 404

    if entry.get('rows'):
        return jsonify(_format_table_payload(entry, entry['rows'], 'snapshot', home=home, away=away))

    live_rows = _fetch_live_standings_cached(entry.get('sampleEventId') or '', entry.get('stageId'))
    source = 'livesport_live' if live_rows else 'unavailable'
    return jsonify(_format_table_payload(entry, live_rows, source, home=home, away=away))


@app.route('/api/standings/match', methods=['GET'])
def get_match_standings():
    """Return strictly separated cup, shared league, and per-club domestic league tables."""
    sport = (request.args.get('sport') or 'football').strip().lower()
    if sport in _STANDINGS_INDIVIDUAL_SPORTS:
        return jsonify({
            'sport': sport,
            'isIndividual': True,
            'activeCategory': None,
            'competitionType': None,
            'leagueTable': None,
            'cupTable': None,
            'homeLeagueTable': None,
            'awayLeagueTable': None,
        })

    home = request.args.get('home', '').strip() or None
    away = request.args.get('away', '').strip() or None
    date_str = request.args.get('date', '').strip() or None
    event_id = request.args.get('event_id', '').strip() or None
    league = request.args.get('league', '').strip()
    country = request.args.get('country', '').strip()
    table_id = request.args.get('table_id', '').strip() or None
    comp_type_arg = request.args.get('competition_type', '').strip() or None
    home_lg_tid = request.args.get('home_league_table_id', '').strip() or None
    away_lg_tid = request.args.get('away_league_table_id', '').strip() or None

    comp_type, req_cat = _resolve_competition_meta(sport, league, country, comp_type_arg)
    data = _load_standings_snapshots(date_str)

    league_entry = None
    cup_entry = None
    home_league_entry = None
    away_league_entry = None

    def _assign(ent: dict | None) -> None:
        nonlocal league_entry, cup_entry
        if not ent or ent.get('sport') != sport:
            return
        if ent.get('category') == 'league' and league_entry is None:
            league_entry = ent
        elif ent.get('category') == 'cup' and cup_entry is None:
            cup_entry = ent

    def _lookup_league_by_id(tid: str | None) -> dict | None:
        if not tid:
            return None
        cand = data['tables'].get(tid)
        if cand and cand.get('sport') == sport and cand.get('category') == 'league':
            return cand
        for ent in data.get('recentLeagues', []):
            if ent.get('tableId') == tid and ent.get('sport') == sport and ent.get('category') == 'league':
                return ent
        return None

    if table_id and table_id in data['tables']:
        _assign(data['tables'][table_id])

    league_low = league.lower()
    country_low = country.lower()
    if league_low:
        for ent in data['leagues']:
            if ent['sport'] == sport and ent['league'].lower() == league_low and (not country_low or ent['country'].lower() == country_low):
                _assign(ent)
                break
        for ent in data['cups']:
            if ent['sport'] == sport and ent['league'].lower() == league_low and (not country_low or ent['country'].lower() == country_low):
                _assign(ent)
                break

    if req_cat == 'cup':
        if home_lg_tid:
            home_league_entry = _lookup_league_by_id(home_lg_tid)
        if away_lg_tid:
            away_league_entry = _lookup_league_by_id(away_lg_tid)

    # Cross-reference domestic league table (and cup table) by both team names without mixing categories
    if home and away:
        if league_entry is None:
            for pool in (data['leagues'], data.get('recentLeagues', [])):
                for ent in pool:
                    if ent['sport'] != sport or ent.get('category') != 'league' or not ent.get('rows'):
                        continue
                    if _find_team_standing_row(ent['rows'], home) and _find_team_standing_row(ent['rows'], away):
                        league_entry = ent
                        break
                if league_entry is not None:
                    break
        if cup_entry is None:
            for pool in (data['cups'], data.get('recentCups', [])):
                for ent in pool:
                    if ent['sport'] != sport or ent.get('category') != 'cup' or not ent.get('rows'):
                        continue
                    if _find_team_standing_row(ent['rows'], home) and _find_team_standing_row(ent['rows'], away):
                        cup_entry = ent
                        break
                if cup_entry is not None:
                    break

    # For cup matches where clubs belong to different domestic leagues (e.g. Champions League, ABA League 2),
    # locate each club's own domestic league table strictly separately.
    if req_cat == 'cup' and league_entry is None:
        if home and home_league_entry is None:
            for pool in (data['leagues'], data.get('recentLeagues', [])):
                for ent in pool:
                    if ent['sport'] != sport or ent.get('category') != 'league' or not ent.get('rows'):
                        continue
                    if _find_team_standing_row(ent['rows'], home):
                        home_league_entry = ent
                        break
                if home_league_entry is not None:
                    break
        if away and away_league_entry is None:
            for pool in (data['leagues'], data.get('recentLeagues', [])):
                for ent in pool:
                    if ent['sport'] != sport or ent.get('category') != 'league' or not ent.get('rows'):
                        continue
                    if _find_team_standing_row(ent['rows'], away):
                        away_league_entry = ent
                        break
                if away_league_entry is not None:
                    break

        if event_id and ((home and home_league_entry is None) or (away and away_league_entry is None)):
            try:
                from livesport_feed_client import find_latest_league_match
                h2h = _fetch_live_h2h_cached(event_id, sport, home or '', away or '')
                if home and home_league_entry is None:
                    h_lg = find_latest_league_match(h2h.get('home_overall') or [])
                    if h_lg:
                        h_rows = _fetch_live_standings_cached(h_lg['event_id'])
                        if h_rows and _find_team_standing_row(h_rows, home):
                            home_league_entry = {
                                'tableId': _make_standing_table_id(sport, None, h_lg.get('country'), h_lg.get('competition')),
                                'sport': sport,
                                'category': 'league',
                                'competitionType': 'league',
                                'league': str(h_lg.get('competition') or '').strip(),
                                'country': str(h_lg.get('country') or '').strip(),
                                'stageId': None,
                                'sampleEventId': h_lg['event_id'],
                                'rows': h_rows,
                                'updatedAt': '',
                                '_source': 'livesport_live',
                            }
                if away and away_league_entry is None:
                    a_lg = find_latest_league_match(h2h.get('away_overall') or [])
                    if a_lg:
                        a_rows = _fetch_live_standings_cached(a_lg['event_id'])
                        if a_rows and _find_team_standing_row(a_rows, away):
                            away_league_entry = {
                                'tableId': _make_standing_table_id(sport, None, a_lg.get('country'), a_lg.get('competition')),
                                'sport': sport,
                                'category': 'league',
                                'competitionType': 'league',
                                'league': str(a_lg.get('competition') or '').strip(),
                                'country': str(a_lg.get('country') or '').strip(),
                                'stageId': None,
                                'sampleEventId': a_lg['event_id'],
                                'rows': a_rows,
                                'updatedAt': '',
                                '_source': 'livesport_live',
                            }
            except Exception as e:
                logger.warning('domestic league live discovery failed (%s): %s', event_id, e)

        # Collapse rule: when both clubs turn out to play in the same domestic league, use one shared leagueTable.
        if home_league_entry and away_league_entry:
            same_id = home_league_entry.get('tableId') and home_league_entry.get('tableId') == away_league_entry.get('tableId')
            same_name = (
                (home_league_entry.get('league') or '').lower() != ''
                and (home_league_entry.get('country') or '').lower() == (away_league_entry.get('country') or '').lower()
                and (home_league_entry.get('league') or '').lower() == (away_league_entry.get('league') or '').lower()
            )
            if same_id or same_name:
                league_entry = home_league_entry
                home_league_entry = None
                away_league_entry = None

    if league_entry is not None:
        home_league_entry = None
        away_league_entry = None

    def _materialize(ent: dict | None, expected_cat: str, only_side: str | None = None) -> dict | None:
        if not ent or ent.get('category') != expected_cat:
            return None
        q_home = home if only_side != 'away' else None
        q_away = away if only_side != 'home' else None
        if ent.get('rows'):
            src = ent.get('_source') or 'snapshot'
            return _format_table_payload(ent, ent['rows'], src, home=q_home, away=q_away)
        ev = event_id if (req_cat == expected_cat and event_id) else ent.get('sampleEventId')
        if ev:
            live_rows = _fetch_live_standings_cached(ev, ent.get('stageId'))
            if live_rows:
                return _format_table_payload(ent, live_rows, 'livesport_live', home=q_home, away=q_away)
        return None

    league_table = _materialize(league_entry, 'league')
    cup_table = _materialize(cup_entry, 'cup')
    home_league_table = _materialize(home_league_entry, 'league', only_side='home')
    away_league_table = _materialize(away_league_entry, 'league', only_side='away')

    if req_cat == 'league' and league_table is None and event_id:
        live_rows = _fetch_live_standings_cached(event_id)
        if live_rows:
            fallback_ent = {
                'tableId': table_id or _make_standing_table_id(sport, None, country, league),
                'sport': sport,
                'category': 'league',
                'competitionType': comp_type or 'league',
                'league': league,
                'country': country,
                'stageId': None,
                'updatedAt': '',
            }
            league_table = _format_table_payload(fallback_ent, live_rows, 'livesport_live', home=home, away=away)
    elif req_cat == 'cup' and cup_table is None and event_id:
        live_rows = _fetch_live_standings_cached(event_id)
        if live_rows:
            fallback_ent = {
                'tableId': table_id or _make_standing_table_id(sport, None, country, league),
                'sport': sport,
                'category': 'cup',
                'competitionType': comp_type or 'domestic_cup',
                'league': league,
                'country': country,
                'stageId': None,
                'updatedAt': '',
            }
            cup_table = _format_table_payload(fallback_ent, live_rows, 'livesport_live', home=home, away=away)

    return jsonify({
        'date': data['date'],
        'sport': sport,
        'isIndividual': False,
        'activeCategory': req_cat if req_cat in ('league', 'cup') else None,
        'competitionType': comp_type,
        'leagueTable': league_table,
        'cupTable': cup_table,
        'homeLeagueTable': home_league_table,
        'awayLeagueTable': away_league_table,
    })


# =============================================================================
# THESPORTSDB ENDPOINTS (free key = "123", logos & metadata)
# =============================================================================

_tsdb_cache: dict = {}
_TSDB_TTL = 3600  # 1-hour cache for metadata


def _tsdb_fetch(path: str) -> dict | None:
    """Fetch from TheSportsDB free API with caching."""
    import time as _time
    import urllib.request, urllib.error

    api_key = os.environ.get('THESPORTSDB_API_KEY') or '123'  # current free key (1 and 3 are retired)
    now = _time.time()
    cached = _tsdb_cache.get(path)
    if cached and now - cached['ts'] < _TSDB_TTL:
        return cached['data']

    url = f'https://www.thesportsdb.com/api/v1/json/{api_key}{path}'
    req = urllib.request.Request(url, headers={'User-Agent': 'BigOneSportsApp/1.0'})

    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode())
        _tsdb_cache[path] = {'data': data, 'ts': now}
        return data
    except Exception as e:
        logger.warning('TheSportsDB %s: %s', path, e)
        return None


@app.route('/api/team-info', methods=['GET'])
def get_team_info():
    """Get team metadata (logo, stadium, description). ?team=Arsenal"""
    team = request.args.get('team', '').strip()
    if not team:
        return jsonify({'error': 'team parameter required'}), 400

    data = _tsdb_fetch(f'/searchteams.php?t={team.replace(" ", "%20")}')
    if not data or not data.get('teams'):
        return jsonify({'error': f'Team not found: {team}'}), 404

    t = data['teams'][0]
    return jsonify({
        'name': t.get('strTeam', ''),
        'nameShort': t.get('strTeamShort', ''),
        'badge': t.get('strBadge', ''),
        'logo': t.get('strLogo', ''),
        'jersey': t.get('strEquipment', ''),
        'stadium': t.get('strStadium', ''),
        'stadiumCapacity': t.get('intStadiumCapacity', ''),
        'stadiumThumb': t.get('strStadiumThumb', ''),
        'country': t.get('strCountry', ''),
        'league': t.get('strLeague', ''),
        'description': (t.get('strDescriptionEN') or '')[:500],
        'formedYear': t.get('intFormedYear', ''),
        'website': t.get('strWebsite', ''),
    })


@app.route('/api/league-info', methods=['GET'])
def get_league_info():
    """Get league metadata. ?league=English Premier League"""
    league = request.args.get('league', '').strip()
    if not league:
        return jsonify({'error': 'league parameter required'}), 400

    data = _tsdb_fetch(f'/search_all_leagues.php?s=Soccer&c={league.replace(" ", "%20")}')
    if not data or not data.get('countrys'):
        # Try direct league search
        data = _tsdb_fetch(f'/search_all_leagues.php?l={league.replace(" ", "%20")}')

    leagues = data.get('countrys') or data.get('leagues') or [] if data else []
    if not leagues:
        return jsonify({'error': f'League not found: {league}'}), 404

    lg = leagues[0]
    return jsonify({
        'name': lg.get('strLeague', ''),
        'badge': lg.get('strBadge', ''),
        'logo': lg.get('strLogo', ''),
        'country': lg.get('strCountry', ''),
        'description': (lg.get('strDescriptionEN') or '')[:500],
    })


# =============================================================================
# DROPPING ODDS
#
# The archive in outputs/ was never served: this file reads only results/, so
# 1 099 qualified price moves with form and head-to-head attached fed the e-mails
# and nothing else. Parsing lives in dropping_odds_feed so it stays testable.
# =============================================================================

def _load_odds_movers_for_day(day: str, sport: Optional[str] = None, direction: str = 'all') -> dict:
    """Load drops & rises + cause intelligence for a day (zero external search on API path)."""
    empty = {'date': day, 'summary': {'total': 0, 'drops': 0, 'rises': 0, 'withCause': 0, 'byCategory': {}}, 'movers': []}
    if not day:
        return empty
    try:
        import odds_movement as om
        from tools import odds_cause_analyzer as oca
    except Exception as e:
        logger.debug('odds_cause_analyzer unavailable: %s', e)
        return empty

    raw = None
    try:
        raw = om._load(f'results/odds_causes_{day}.json', om.ROOT, day=day)
    except Exception:
        raw = None

    if isinstance(raw, dict) and isinstance(raw.get('movers'), dict) and raw.get('movers'):
        all_movers = [v for v in raw['movers'].values() if isinstance(v, dict)]
    else:
        try:
            all_movers = list(oca.analyze_day(day, root=om.ROOT, use_search=False, write_file=False).get('movers', {}).values())
        except Exception as e:
            logger.debug('in-memory odds movement compute failed for %s: %s', day, e)
            return empty

    filtered = []
    for mv in all_movers:
        if sport and sport != 'all' and mv.get('sport') != sport:
            continue
        if direction in ('down', 'up') and mv.get('direction') != direction:
            continue
        filtered.append(mv)
    filtered.sort(key=lambda r: (-abs(float(r.get('changePct') or 0.0)), str(r.get('eventTime') or '')))
    return {
        'date': day,
        'summary': oca.summarize_movers(filtered),
        'movers': filtered,
    }


def _mask_mover_list(movers: list, is_live_date: bool, subscriber: bool, per_direction_free: int = 3) -> list:
    """Apply Glass Wall masking on live dates: top 3 drops + top 3 rises stay public."""
    if not is_live_date or subscriber:
        return [dict(m, locked=False) for m in movers]
    shown_by_dir = {'down': 0, 'up': 0}
    out = []
    for idx, mv in enumerate(movers):
        d_key = 'down' if mv.get('direction') == 'down' else 'up'
        if shown_by_dir[d_key] < per_direction_free:
            shown_by_dir[d_key] += 1
            out.append(dict(mv, locked=False))
        else:
            cause = mv.get('cause') if isinstance(mv.get('cause'), dict) else {}
            out.append({
                'matchId': f'mover-locked-{d_key}-{idx}',
                'locked': True,
                'sport': mv.get('sport'),
                'league': mv.get('league'),
                'eventDate': mv.get('eventDate'),
                'eventTime': mv.get('eventTime'),
                'kickoffUtc': mv.get('kickoffUtc'),
                'side': mv.get('side'),
                'direction': mv.get('direction'),
                'openOdds': mv.get('openOdds'),
                'currentOdds': mv.get('currentOdds'),
                'changePct': mv.get('changePct'),
                'velocity': mv.get('velocity'),
                'causeCategory': cause.get('category'),
                'causeLabel': cause.get('label'),
            })
    return out


@app.route('/api/odds-compare', methods=['GET'])
def get_odds_compare():
    """Compare Pinnacle sharp fair line against multiple bookmakers for one match."""
    event_id = (request.args.get('event_id') or '').strip()
    sport = (request.args.get('sport') or 'football').strip().lower()
    home = (request.args.get('home') or '').strip()
    away = (request.args.get('away') or '').strip()
    day = (request.args.get('date') or '').strip()[:10]
    if not event_id and not home:
        return jsonify({'error': 'event_id or home is required'}), 400
    try:
        from tools.odds_compare import compare_match_odds
        data = compare_match_odds(
            event_id=event_id,
            sport=sport,
            home=home,
            away=away,
            day=day,
            live_fetch=bool(event_id),
        )
        return jsonify(data)
    except Exception as e:
        logger.warning('odds-compare failed: %s', e)
        return jsonify({'error': 'odds comparison unavailable'}), 503


@app.route('/api/odds-movements', methods=['GET'])
@optional_auth
def get_odds_movements():
    """Unified drops + rises endpoint with checkpoints and causes."""
    from datetime import timezone as _tz
    day = request.args.get('date') or datetime.now(_tz.utc).date().isoformat()
    sport = request.args.get('sport') or 'all'
    direction = (request.args.get('direction') or 'all').lower()
    if direction not in ('all', 'down', 'up'):
        direction = 'all'
    subscriber = _current_user_is_subscriber()
    today_utc = datetime.now(_tz.utc).date().isoformat()
    is_live_date = str(day) >= today_utc

    res = _load_odds_movers_for_day(day, sport=sport, direction=direction)
    masked = _mask_mover_list(res['movers'], is_live_date, subscriber)
    try:
        from team_logo_resolver import attach_cached_media
        for mv in masked:
            if not mv.get('locked'):
                attach_cached_media(mv)
    except Exception as e:
        logger.debug('odds-movements media attach skipped: %s', e)
    return jsonify({
        'date': day,
        'isSubscriber': subscriber,
        'summary': res['summary'],
        'movers': masked,
    })


@app.route('/api/dropping-odds', methods=['GET'])
@optional_auth
def get_dropping_odds():
    """Qualified price moves for a date. ?date=YYYY-MM-DD&sport=football"""
    try:
        from dropping_odds_feed import load_dropping_odds, summarise
    except Exception as e:
        logger.warning('dropping_odds_feed unavailable: %s', e)
        return jsonify({'date': None, 'events': [], 'sportCounts': {},
                        'availableDates': [], 'summary': {'count': 0}})

    payload = load_dropping_odds(
        date=request.args.get('date'),
        sport=request.args.get('sport'),
    )
    subscriber = _current_user_is_subscriber()
    payload['isSubscriber'] = subscriber
    payload['summary'] = summarise(payload['events'])

    causes_ctx = None
    movers_bundle = {'summary': {'total': 0, 'drops': 0, 'rises': 0, 'withCause': 0, 'byCategory': {}}, 'movers': []}
    if payload.get('date'):
        try:
            import odds_movement as om
            causes_ctx = om.context(payload['date'])
        except Exception:
            causes_ctx = None
        movers_bundle = _load_odds_movers_for_day(payload['date'], sport=request.args.get('sport') or 'all', direction='all')

    try:
        import odds_movement as om
        if payload.get('date'):
            cmp_rows = om.compare_dropping(payload['events'], om.our_picks(payload['date']))
            counts = {'with': 0, 'against': 0, 'no_pick': 0}
            for ev, row in zip(payload['events'], cmp_rows):
                counts[row['relation']] += 1
                ev['ourRelation'] = row['relation']
                if subscriber or row['relation'] == 'no_pick':
                    ev['ourPick'] = row['ourPick']
                    ev['ourSource'] = row['ourSource']
                else:
                    ev['ourRelation'] = 'locked'  # side would reveal a paid pick
                    ev['ourPickLocked'] = True
            payload['comparison'] = counts
    except Exception as e:
        logger.warning('dropping comparison failed: %s', e)

    # Attach normalized kickoff_utc / detectedAt and apply server-side Glass Wall
    # on today/future dates: guests receive top 3 events unmasked, and rows #4..N
    # as strictly allowlisted teaser objects (NO teams, picks, URLs, or form/H2H).
    from datetime import timezone as _tz
    try:
        from tools import pricing as _pricing
    except Exception:
        _pricing = None

    import re as _re_date
    for ev in payload.get('events') or []:
        ev_d = str(ev.get('eventDate') or '')
        if not _re_date.fullmatch(r'\d{4}-\d{2}-\d{2}', ev_d) and payload.get('date'):
            ev_d = str(payload['date'])
        if not ev.get('kickoffUtc') and _pricing is not None:
            ko = _pricing.parse_kickoff(ev_d, ev.get('eventTime'), sport=ev.get('sport') or '')
            if ko:
                ev['kickoffUtc'] = ko
        ev['kickoff_utc'] = ev.get('kickoffUtc')
        ev['detectedAt'] = ev.get('scrapedAt')
        if causes_ctx:
            try:
                import odds_movement as om
                c_rec = om._find_cause(causes_ctx, ev.get('sport') or '', ev.get('homeTeam') or '', ev.get('awayTeam') or '')
                if isinstance(c_rec, dict):
                    if isinstance(c_rec.get('cause'), dict):
                        ev['cause'] = c_rec['cause']
                    for field in ('morningOdds', 'afternoonOdds', 'morningToAfternoonPct', 'velocity'):
                        if c_rec.get(field) is not None:
                            ev[field] = c_rec[field]
            except Exception:
                pass

    today_utc = datetime.now(_tz.utc).date().isoformat()
    is_live_date = bool(payload.get('date') and str(payload['date']) >= today_utc)
    free_preview_limit = 3
    locked_count = 0
    out_events = []
    for idx, ev in enumerate(payload.get('events') or []):
        drop_pct = abs(float(ev.get('dropPct') or 0))
        is_worth = isinstance(ev.get('verdict'), dict) and ev['verdict'].get('verdict') == 'warto'
        is_smart = drop_pct >= 10.0 or is_worth
        ev['smartMoney'] = is_smart
        if is_live_date and not subscriber and idx >= free_preview_limit:
            locked_count += 1
            raw_drop = ev.get('dropPct')
            cause_obj = ev.get('cause') if isinstance(ev.get('cause'), dict) else {}
            out_events.append({
                'matchId': f'locked-{idx}',
                'locked': True,
                'smartMoney': is_smart,
                'smartMoneyLocked': True,
                'sport': ev.get('sport'),
                'league': ev.get('league'),
                'dropPct': raw_drop,
                'drop_pct': -abs(float(raw_drop)) if raw_drop is not None else None,
                'openOdds': ev.get('openOdds'),
                'currentOdds': ev.get('currentOdds'),
                'eventDate': ev.get('eventDate'),
                'eventTime': ev.get('eventTime'),
                'kickoffUtc': ev.get('kickoffUtc'),
                'kickoff_utc': ev.get('kickoffUtc'),
                'scrapedAt': ev.get('scrapedAt'),
                'detectedAt': ev.get('detectedAt'),
                'causeCategory': cause_obj.get('category'),
                'causeLabel': cause_obj.get('label'),
            })
        else:
            ev['locked'] = False
            ev['smartMoneyLocked'] = False
            out_events.append(ev)

    payload['events'] = out_events
    payload['freePreviewCount'] = min(free_preview_limit, len(out_events)) if (is_live_date and not subscriber) else len(out_events)
    payload['lockedCount'] = locked_count
    payload['smartMoneyLockedCount'] = locked_count

    market_movers_out = _mask_mover_list(movers_bundle['movers'], is_live_date, subscriber)
    payload['marketMovers'] = market_movers_out
    payload['movementSummary'] = movers_bundle['summary']

    try:
        from team_logo_resolver import attach_cached_media
        for ev in payload.get('events') or []:
            if not ev.get('locked'):
                attach_cached_media(ev)
        for mv in payload.get('marketMovers') or []:
            if not mv.get('locked'):
                attach_cached_media(mv)
    except Exception as e:
        logger.debug('dropping media attach skipped: %s', e)
    return jsonify(payload)


# =============================================================================
# TOP PICKS — published record, settled; top 3 pending free, rest masked
# =============================================================================

@app.route('/api/top', methods=['GET'])
@optional_auth
def get_top():
    import time as _time
    is_sub = _current_user_is_subscriber()
    cache_key = (is_sub, 3)
    use_cache = not app.config.get('TESTING')
    if use_cache:
        hit = _top_feed_cache.get(cache_key)
        if hit and (_time.monotonic() - hit[0]) < _FEED_CACHE_TTL_S:
            return _json_bytes_response(hit[1], hit[2])
    try:
        from top_feed import load_top
    except Exception as e:
        logger.warning('top_feed unavailable: %s', e)
        return jsonify({'days': [], 'summary': {'picks': 0}, 'bySport': {},
                        'isSubscriber': False, 'freePreviewCount': 0, 'totalLockedCount': 0})
    data = load_top(is_subscriber=is_sub, free_preview=3)
    try:
        from team_logo_resolver import attach_cached_media
        for day in data.get('days') or []:
            for pick in day.get('picks') or []:
                attach_cached_media(pick)
    except Exception as e:
        logger.debug('top media attach skipped: %s', e)
    if use_cache:
        raw_bytes = json.dumps(data, separators=(',', ':'), ensure_ascii=False).encode('utf-8')
        gz_bytes = gzip.compress(raw_bytes, compresslevel=5)
        if len(_top_feed_cache) >= 32:
            _top_feed_cache.clear()
        _top_feed_cache[cache_key] = (_time.monotonic(), raw_bytes, gz_bytes)
        return _json_bytes_response(raw_bytes, gz_bytes)
    return jsonify(data)


# =============================================================================
# FAN FAVOURITES — 100% open Fan Vote board
# =============================================================================
_FAN_SPORTS = {'football', 'basketball', 'hockey', 'tennis', 'volleyball', 'handball',
               'baseball', 'rugby', 'table_tennis'}


@app.route('/api/fan-favourites', methods=['GET'])
@optional_auth
def get_fan_favourites():
    import re
    import time as _time
    sport = request.args.get('sport') or None
    day = request.args.get('date') or None
    if sport is not None and sport not in _FAN_SPORTS:
        return jsonify({'error': 'unknown sport'}), 400
    if day is not None and not re.fullmatch(r'\d{4}-\d{2}-\d{2}', day):
        return jsonify({'error': 'date must be YYYY-MM-DD'}), 400
    is_sub = _current_user_is_subscriber()
    cache_key = (is_sub, sport, day)
    use_cache = not app.config.get('TESTING')
    if use_cache:
        hit = _fan_feed_cache.get(cache_key)
        if hit and (_time.monotonic() - hit[0]) < _FEED_CACHE_TTL_S:
            return _json_bytes_response(hit[1], hit[2])
    try:
        from fan_feed import load_fan
    except Exception as e:
        logger.warning('fan_feed unavailable: %s', e)
        return jsonify({'days': [], 'record': {}, 'isSubscriber': False})
    data = load_fan(is_subscriber=is_sub, sport=sport, date=day, public_open=True)
    try:
        from team_logo_resolver import attach_cached_media
        for day_obj in data.get('days') or []:
            for sp_key, block in (day_obj.get('sports') or {}).items():
                for pick in (block or {}).get('picks') or []:
                    attach_cached_media(pick, sport=sp_key)
    except Exception as e:
        logger.debug('fan media attach skipped: %s', e)
    if use_cache:
        raw_bytes = json.dumps(data, separators=(',', ':'), ensure_ascii=False).encode('utf-8')
        gz_bytes = gzip.compress(raw_bytes, compresslevel=5)
        if len(_fan_feed_cache) >= 32:
            _fan_feed_cache.clear()
        _fan_feed_cache[cache_key] = (_time.monotonic(), raw_bytes, gz_bytes)
        return _json_bytes_response(raw_bytes, gz_bytes)
    return jsonify(data)


@app.route('/api/weekend-slip', methods=['GET'])
@optional_auth
def get_weekend_slip():
    import re
    friday = request.args.get('friday') or None
    if friday is not None and not re.fullmatch(r'\d{4}-\d{2}-\d{2}', friday):
        return jsonify({'error': 'friday must be YYYY-MM-DD'}), 400
    try:
        from weekend_feed import load_weekend
    except Exception as e:
        logger.warning('weekend_feed unavailable: %s', e)
        return jsonify({'weekends': [], 'record': {}, 'isSubscriber': False})
    data = load_weekend(is_subscriber=_current_user_is_subscriber(), friday=friday, free_preview=3)
    try:
        from team_logo_resolver import attach_cached_media
        for wk in data.get('weekends') or []:
            for slip in wk.get('slips') or []:
                for leg in slip.get('legs') or []:
                    if not leg.get('locked'):
                        attach_cached_media(leg)
    except Exception as e:
        logger.debug('weekend media attach skipped: %s', e)
    return jsonify(data)


# =============================================================================
# OVER/UNDER, BTTS & SETS O/U — Pinnacle + LiveSport + Forebet + H2H/Form
# =============================================================================

@app.route('/api/totals', methods=['GET'])
@optional_auth
def get_totals_btts():
    """Over/Under totals, Football BTTS, and Tennis/Volleyball Sets O/U picks
    anchored to Pinnacle / bookmaker lines, with top-3 free preview + Glass Wall."""
    import re
    sport = request.args.get('sport') or None
    market = request.args.get('market') or None
    day = request.args.get('date') or None
    if sport is not None and sport != 'all' and sport not in _FAN_SPORTS:
        return jsonify({'error': 'unknown sport'}), 400
    if market is not None and market not in ('all', 'over_under', 'btts', 'sets_ou'):
        return jsonify({'error': 'unknown market'}), 400
    if day is not None and not re.fullmatch(r'\d{4}-\d{2}-\d{2}', day):
        return jsonify({'error': 'date must be YYYY-MM-DD'}), 400
    try:
        from totals_feed import load_totals
    except Exception as e:
        logger.warning('totals_feed unavailable: %s', e)
        return jsonify({'days': [], 'record': {}, 'isSubscriber': False})
    data = load_totals(
        is_subscriber=_current_user_is_subscriber(),
        sport=sport,
        market=market,
        date=day,
        free_preview=3,
    )
    try:
        from team_logo_resolver import attach_cached_media
        for day_obj in data.get('days') or []:
            for pick in day_obj.get('picks') or []:
                if not pick.get('locked'):
                    attach_cached_media(pick)
    except Exception as e:
        logger.debug('totals media attach skipped: %s', e)
    return jsonify(data)


@app.route('/api/lineups', methods=['GET'])
def get_lineups_snapshot():
    """Public multi-source lineups & injuries snapshot (RotoWire, SportsGambler,
    ESPN, Transfermarkt, DailyFaceoff, CBS Sports)."""
    path = os.path.join(os.path.dirname(__file__), 'outputs', 'lineups_latest.json')
    if not os.path.exists(path):
        return jsonify({'date': None, 'sourcesCount': 0, 'teamsCount': 0, 'playersCount': 0, 'sources': {}, 'teams': {}})
    try:
        with open(path, 'r', encoding='utf-8') as fh:
            data = json.load(fh)
        team_q = (request.args.get('team') or '').strip().lower()
        sport_q = (request.args.get('sport') or '').strip().lower()
        league_q = (request.args.get('league') or '').strip()
        if team_q:
            from tools import availability_sources as avs
            if sport_q:
                key, players = avs.lookup_team_rows(data, sport_q, team_q, league=league_q)
            else:
                teams = data.get('teams') or {}
                key = avs.match_team(team_q, teams)
                players = teams.get(key, []) if key else []
            return jsonify({
                'date': data.get('date'),
                'updatedAt': data.get('updatedAt'),
                'sport': sport_q or None,
                'team': key,
                'players': players,
            })
        return jsonify({
            'date': data.get('date'),
            'updatedAt': data.get('updatedAt'),
            'sourcesCount': data.get('sourcesCount', 0),
            'teamsCount': data.get('teamsCount', 0),
            'playersCount': data.get('playersCount', 0),
            'sources': data.get('sources', {}),
        })
    except Exception as e:
        logger.warning('lineups snapshot read failed: %s', e)
        return jsonify({'error': 'lineups snapshot unavailable'}), 503

# =============================================================================
# TEAM HISTORY — stored results (result_store + Supabase) per team, public
# =============================================================================

@app.route('/api/teams/', defaults={'name': ''}, methods=['GET'])
@app.route('/api/teams/<path:name>', methods=['GET'])
def get_team_history(name):
    """Last results, form, home/away record and our TOP record for one team.
    Public and read-only (stored match results, no user data)."""
    try:
        from team_feed import get_team
    except Exception as e:
        logger.warning('team_feed unavailable: %s', e)
        return jsonify({'error': 'team history unavailable'}), 503
    status, body = get_team(name, request.args.get('sport'), request.args.get('limit'))
    if status == 200 and isinstance(body, dict):
        try:
            from team_logo_resolver import resolve_media
            sp = body.get('sport') or request.args.get('sport')
            body['media'] = resolve_media(body.get('team') or name, sp, network='none')
        except Exception as e:
            logger.debug('team media attach skipped: %s', e)
    resp = jsonify(body)
    resp.status_code = status
    if status == 200:
        resp.headers['Cache-Control'] = 'public, max-age=600'
    return resp


# =============================================================================
# MATCH COMMENTS (migration 004)
#
# Readers add context a model cannot see: a missing first-choice setter, a table
# moved indoors, a player flying in the same morning. Reading is open; posting
# needs an account, so a comment always has an author who can be held to it.
# =============================================================================

# Ceilings applied here rather than trusted from the client. The column has its
# own CHECK, but a clear 400 beats a database error.
COMMENT_MAX_LEN = 1000
COMMENT_RATE_LIMIT = 5          # comments per window, per author
COMMENT_RATE_WINDOW_S = 60


@app.route('/api/matches/<match_id>/comments', methods=['GET'])
@optional_auth
def get_match_comments(match_id):
    """Comments for one match, newest first."""
    if not SUPABASE_AVAILABLE:
        # An empty list, not an error: the board must still open without a
        # database, exactly as the rest of the app does.
        return jsonify({'comments': [], 'available': False})

    rows = supabase.get_match_comments(match_id)
    user_id = getattr(request, 'user_id', 'anonymous')
    return jsonify({
        'available': True,
        'comments': [{
            'id': r.get('id'),
            'body': r.get('body'),
            'author': r.get('author_label') or 'Użytkownik',
            'createdAt': r.get('created_at'),
            # Lets the UI offer deletion without exposing anyone's user id.
            'isMine': bool(user_id != 'anonymous' and r.get('user_id') == user_id),
        } for r in rows],
    })


@app.route('/api/matches/<match_id>/comments', methods=['POST'])
@require_auth
def add_match_comment(match_id):
    """Post a comment as the signed-in reader."""
    if not SUPABASE_AVAILABLE:
        return jsonify({'error': 'Comments are temporarily unavailable'}), 503

    user_id = getattr(request, 'user_id', 'anonymous')
    if user_id == 'anonymous':
        return jsonify({'error': 'Sign in to add a comment'}), 401

    payload = request.get_json(silent=True) or {}
    body = str(payload.get('body') or '').strip()
    if not body:
        return jsonify({'error': 'Comment cannot be empty'}), 400
    if len(body) > COMMENT_MAX_LEN:
        return jsonify({
            'error': f'Comment can be at most {COMMENT_MAX_LEN} characters',
        }), 400

    # Rate limit. A failed count returns -1, which is treated as "cannot verify"
    # and refused, so a broken check cannot become an open door.
    recent = supabase.count_recent_comments(user_id, COMMENT_RATE_WINDOW_S)
    if recent < 0:
        return jsonify({'error': 'Could not verify the rate limit, please try again'}), 503
    if recent >= COMMENT_RATE_LIMIT:
        return jsonify({
            'error': 'Too many comments in a short time. Please wait a moment.',
        }), 429

    row = supabase.add_match_comment(
        match_id, user_id, body,
        author_label=str(payload.get('author') or '').strip(),
    )
    if not row:
        return jsonify({'error': 'Could not save the comment'}), 500

    return jsonify({
        'id': row.get('id'),
        'body': row.get('body'),
        'author': row.get('author_label') or 'Użytkownik',
        'createdAt': row.get('created_at'),
        'isMine': True,
    }), 201


@app.route('/api/comments/<int:comment_id>', methods=['DELETE'])
@require_auth
def delete_match_comment(comment_id):
    """Delete one of your own comments."""
    if not SUPABASE_AVAILABLE:
        return jsonify({'error': 'Comments are temporarily unavailable'}), 503

    user_id = getattr(request, 'user_id', 'anonymous')
    if user_id == 'anonymous':
        return jsonify({'error': 'Sign in required'}), 401

    # The ownership check is in the query, so another reader's id cannot be
    # deleted by guessing it.
    if not supabase.delete_match_comment(comment_id, user_id):
        return jsonify({'error': 'Comment not found'}), 404
    return jsonify({'deleted': comment_id})


# =============================================================================
# SUPPORT & USER FEEDBACK
# =============================================================================
_FEEDBACK_CATEGORIES = {'bug', 'feature', 'billing', 'other'}
_FEEDBACK_RATE_BUCKET: dict[str, list[float]] = {}


@app.route('/api/feedback', methods=['POST'])
@optional_auth
def submit_user_feedback():
    """Store a user bug report, feature request, or billing question in Supabase."""
    import time as _time
    import uuid as _uuid

    payload = request.get_json(silent=True) or {}
    message = str(payload.get('message') or '').strip()
    if len(message) < 5:
        return jsonify({'error': 'Please describe the issue in at least 5 characters.'}), 400
    if len(message) > 2000:
        return jsonify({'error': 'Message must be 2000 characters or fewer.'}), 400

    category = str(payload.get('category') or 'bug').strip().lower()
    if category not in _FEEDBACK_CATEGORIES:
        category = 'other'

    raw_uid = getattr(request, 'user_id', None)
    safe_uid = None
    if raw_uid and raw_uid != 'anonymous':
        try:
            safe_uid = str(_uuid.UUID(str(raw_uid)))
        except ValueError:
            safe_uid = None

    email = str(payload.get('email') or getattr(request, 'user_email', None) or '').strip()[:254] or None
    page_path = str(payload.get('pagePath') or '').strip()[:200] or None
    ua = (request.headers.get('User-Agent') or '').strip()[:300] or None

    rate_key = safe_uid or (request.headers.get('X-Forwarded-For') or request.remote_addr or 'anon').split(',')[0].strip()
    now_ts = _time.monotonic()
    recent_ts = [t for t in _FEEDBACK_RATE_BUCKET.get(rate_key, []) if now_ts - t < 300]
    if len(recent_ts) >= 5:
        return jsonify({'error': 'Too many reports sent recently. Please wait a few minutes.'}), 429
    recent_ts.append(now_ts)
    if len(_FEEDBACK_RATE_BUCKET) > 512:
        _FEEDBACK_RATE_BUCKET.clear()
    _FEEDBACK_RATE_BUCKET[rate_key] = recent_ts

    logger.info('[FEEDBACK] cat=%s uid=%s email=%s page=%s msg=%s',
                category, safe_uid, email, page_path, message[:160])

    if not SUPABASE_AVAILABLE:
        return jsonify({'error': 'Support inbox is temporarily unavailable'}), 503

    try:
        res = supabase.client.table('user_feedback').insert({
            'user_id': safe_uid,
            'email': email,
            'category': category,
            'page_path': page_path,
            'message': message,
            'user_agent': ua,
            'status': 'new',
        }).execute()
        row = (res.data or [{}])[0]
        return jsonify({'success': True, 'id': row.get('id'), 'message': 'Feedback received'}), 201
    except Exception as exc:
        logger.error('Failed to store user feedback: %s', exc)
        return jsonify({'error': 'Could not save your feedback. Please try emailing pickly.support@gmail.com.'}), 500


# =============================================================================
# READER PREFERENCES (migration 004)
#
# Which sports and leagues someone follows, so the board can lead with those
# instead of presenting 670 events in time order.
# =============================================================================

@app.route('/api/preferences', methods=['GET'])
@require_auth
def get_preferences():
    """Followed sports and leagues for the signed-in reader."""
    user_id = getattr(request, 'user_id', 'anonymous')
    if not SUPABASE_AVAILABLE or user_id == 'anonymous':
        return jsonify({'sports': [], 'leagues': [], 'onboarded': False,
                        'available': SUPABASE_AVAILABLE})

    prefs = supabase.get_user_preferences(user_id)
    if not prefs:
        # No row yet means the questionnaire has not been answered.
        return jsonify({'sports': [], 'leagues': [], 'onboarded': False,
                        'available': True})
    return jsonify({
        'sports': prefs.get('sports') or [],
        'leagues': prefs.get('leagues') or [],
        'onboarded': bool(prefs.get('onboarded')),
        'available': True,
    })


@app.route('/api/preferences', methods=['PUT'])
@require_auth
def put_preferences():
    """Store the reader's answers to the questionnaire."""
    if not SUPABASE_AVAILABLE:
        return jsonify({'error': 'Preferences are temporarily unavailable'}), 503

    user_id = getattr(request, 'user_id', 'anonymous')
    if user_id == 'anonymous':
        return jsonify({'error': 'Sign in to save preferences'}), 401

    payload = request.get_json(silent=True) or {}
    sports = payload.get('sports')
    leagues = payload.get('leagues')
    if not isinstance(sports, list) or not isinstance(leagues, list):
        return jsonify({'error': 'Fields sports and leagues must be lists'}), 400

    ok = supabase.upsert_user_preferences(
        user_id,
        [str(s) for s in sports],
        [str(l) for l in leagues],
        onboarded=bool(payload.get('onboarded', True)),
    )
    if not ok:
        return jsonify({'error': 'Could not save preferences'}), 500
    return jsonify({'saved': True})


# ============================================================================
# Newsletter Lead Capture (/api/newsletter/*)
# ============================================================================
_NEWSLETTER_EMAIL_RE = _re.compile(r'^[a-z0-9._%+\-]+@[a-z0-9.\-]+\.[a-z]{2,}$')
_NEWSLETTER_SOURCES = {'article', 'compare', 'top', 'home', 'footer', 'web'}
_NEWSLETTER_SUCCESS_MSG = 'Subscribed! Your first Daily Free Pick arrives tomorrow morning.'


def _newsletter_local_path() -> str:
    return str(app.config.get('NEWSLETTER_STORE_PATH') or os.path.join(RESULTS_DIR, 'newsletter_subscribers.json'))


def _newsletter_local_load() -> list:
    path = _newsletter_local_path()
    if not os.path.isfile(path):
        return []
    try:
        with open(path, 'r', encoding='utf-8') as fh:
            data = json.load(fh)
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _newsletter_local_save(rows: list) -> None:
    path = _newsletter_local_path()
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(rows, fh, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def _newsletter_unsub_html(title: str, body: str) -> str:
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<title>{title} | PicklyPro</title>'
        '<style>body{margin:0;padding:32px 16px;background:#09090b;color:#f4f4f5;'
        'font-family:-apple-system,BlinkMacSystemFont,Segoe UI,Roboto,sans-serif;}'
        '.card{max-width:460px;margin:48px auto;padding:28px;border-radius:14px;'
        'border:1px solid #27272a;background:#18181b;}'
        'h1{margin:0 0 12px;font-size:20px;line-height:1.3;}'
        'p{margin:0 0 20px;font-size:14px;line-height:1.6;color:#a1a1aa;}'
        'a{display:inline-block;padding:10px 16px;border-radius:8px;background:#10b981;'
        'color:#022c22;font-weight:600;font-size:13px;text-decoration:none;}</style>'
        f'</head><body><div class="card"><h1>{title}</h1><p>{body}</p>'
        '<a href="https://picklypro.com/">Return to PicklyPro</a></div></body></html>'
    )


@app.route('/api/newsletter/subscribe', methods=['POST'])
@optional_auth
def api_newsletter_subscribe():
    """Subscribe an email address to the PicklyPro Daily Free Pick morning briefing."""
    import secrets as _secrets
    from datetime import timezone as _tz

    payload = request.get_json(silent=True) or {}
    if str(payload.get('website') or '').strip() or str(payload.get('company') or '').strip():
        return jsonify({'ok': True, 'message': _NEWSLETTER_SUCCESS_MSG}), 200

    email = str(payload.get('email') or '').strip().lower()
    if len(email) < 5 or len(email) > 254 or not _NEWSLETTER_EMAIL_RE.match(email):
        return jsonify({'error': 'Please enter a valid email address.'}), 400

    raw_source = str(payload.get('source') or 'web').strip().lower()
    source = raw_source if raw_source in _NEWSLETTER_SOURCES else 'web'
    token = _secrets.token_urlsafe(24)

    unsub_token = token
    if SUPABASE_AVAILABLE and supabase is not None:
        row = supabase.upsert_newsletter_subscriber(email, source, token)
        if not row:
            return jsonify({'error': 'Could not save your subscription right now. Please try again.'}), 500
        if isinstance(row, dict) and row.get('unsubscribe_token'):
            unsub_token = str(row['unsubscribe_token'])
    else:
        rows = _newsletter_local_load()
        now_iso = datetime.now(_tz.utc).isoformat()
        found = None
        for r in rows:
            if isinstance(r, dict) and str(r.get('email') or '').lower() == email:
                found = r
                break
        if found is not None:
            found['status'] = 'active'
            found['unsubscribed_at'] = None
            found['source'] = source
            if found.get('unsubscribe_token'):
                unsub_token = str(found['unsubscribe_token'])
            else:
                found['unsubscribe_token'] = token
        else:
            rows.append({
                'email': email,
                'source': source,
                'status': 'active',
                'unsubscribe_token': token,
                'created_at': now_iso,
                'unsubscribed_at': None,
            })
        _newsletter_local_save(rows)

    resp_msg = _NEWSLETTER_SUCCESS_MSG
    try:
        import resend_mailer
        if resend_mailer.is_configured():
            import threading as _threading
            import urllib.parse as _urlparse
            api_base = (os.environ.get('PUBLIC_API_BASE') or 'https://pickly-67e87ed00f70.herokuapp.com').rstrip('/')
            unsub_url = f"{api_base}/api/newsletter/unsubscribe?{_urlparse.urlencode({'token': unsub_token})}"
            subj, txt, html_body = resend_mailer.build_welcome_email(unsub_url)
            _threading.Thread(
                target=resend_mailer.send_email,
                args=(email, subj, html_body, txt),
                kwargs={'headers': {
                    'List-Unsubscribe': f'<{unsub_url}>',
                    'List-Unsubscribe-Post': 'List-Unsubscribe=One-Click',
                }},
                daemon=True,
            ).start()
            resp_msg = 'Subscribed! Check your inbox for your welcome email from PicklyPro.'
    except Exception as exc:
        logger.warning('Welcome email skipped: %s', exc)

    return jsonify({'ok': True, 'message': resp_msg}), 200


@app.route('/api/newsletter/unsubscribe', methods=['GET', 'POST'])
def api_newsletter_unsubscribe():
    """Unsubscribe a reader from the PicklyPro Daily Free Pick email in 1 click."""
    from datetime import timezone as _tz

    if request.method == 'POST':
        payload = request.get_json(silent=True) or {}
        token = str(payload.get('token') or request.args.get('token') or '').strip()
    else:
        token = str(request.args.get('token') or '').strip()

    if len(token) < 16:
        if request.method == 'POST':
            return jsonify({'ok': False, 'error': 'Invalid unsubscribe token.'}), 400
        html = _newsletter_unsub_html(
            'Invalid unsubscribe link',
            'This unsubscribe link is missing or expired. You can reply to any PicklyPro email to be removed manually.',
        )
        return app.response_class(html, status=400, mimetype='text/html; charset=utf-8')

    updated = False
    if SUPABASE_AVAILABLE and supabase is not None:
        updated = supabase.unsubscribe_newsletter_by_token(token)
    else:
        rows = _newsletter_local_load()
        now_iso = datetime.now(_tz.utc).isoformat()
        for r in rows:
            if isinstance(r, dict) and str(r.get('unsubscribe_token') or '') == token:
                r['status'] = 'unsubscribed'
                r['unsubscribed_at'] = now_iso
                updated = True
        if updated:
            _newsletter_local_save(rows)

    if request.method == 'POST':
        return jsonify({'ok': True, 'unsubscribed': bool(updated)}), 200

    html = _newsletter_unsub_html(
        'You are unsubscribed',
        'You have been removed from the PicklyPro Daily Free Pick morning email list. You can re-subscribe anytime on picklypro.com.',
    )
    return app.response_class(html, status=200, mimetype='text/html; charset=utf-8')


@app.route('/api/internal/newsletter/subscribers', methods=['GET'])
def api_internal_newsletter_subscribers():
    """Protected internal endpoint returning active newsletter subscribers for the daily broadcaster."""
    if not api_security.is_newsletter_internal_authorized():
        return jsonify({'error': 'Forbidden'}), 403

    if SUPABASE_AVAILABLE and supabase is not None:
        rows = supabase.list_active_newsletter_subscribers(limit=2000)
    else:
        rows = [
            {
                'email': r.get('email'),
                'unsubscribe_token': r.get('unsubscribe_token'),
                'source': r.get('source'),
                'created_at': r.get('created_at'),
            }
            for r in _newsletter_local_load()
            if isinstance(r, dict) and r.get('status') == 'active'
        ]

    return jsonify({'count': len(rows), 'subscribers': rows}), 200


# ============================================================================
# Conversion Funnel Analytics (/api/analytics/event)
# ============================================================================
_FUNNEL_EVENTS = {
    'pricing_view',
    'checkout_click',
    'billing_portal_click',
    'paywall_cta_click',
    'newsletter_submit',
    'calculator_used',
    'league_hub_click',
}


@app.route('/api/analytics/event', methods=['POST'])
@optional_auth
def api_analytics_event():
    """Lightweight privacy-safe conversion funnel event collector (always 204)."""
    from datetime import timezone as _tz

    payload = request.get_json(silent=True) or {}
    event_name = str(payload.get('event') or '').strip().lower()
    if event_name not in _FUNNEL_EVENTS:
        return '', 204

    page_path = str(payload.get('pagePath') or '').strip()[:200] or None
    source = str(payload.get('source') or '').strip()[:60] or None
    raw_meta = payload.get('meta')
    clean_meta = {}
    if isinstance(raw_meta, dict):
        for k, v in list(raw_meta.items())[:8]:
            key = str(k).strip()[:40]
            if not key:
                continue
            if isinstance(v, (bool, int, float)):
                clean_meta[key] = v
            elif isinstance(v, str):
                clean_meta[key] = v.strip()[:120]

    if SUPABASE_AVAILABLE and supabase is not None:
        try:
            supabase.record_funnel_event(
                event_name=event_name,
                page_path=page_path,
                source=source,
                meta=clean_meta,
            )
        except Exception:
            pass
    else:
        store_path = app.config.get('FUNNEL_STORE_PATH')
        if store_path:
            try:
                rows = []
                if os.path.isfile(store_path):
                    with open(store_path, 'r', encoding='utf-8') as fh:
                        loaded = json.load(fh)
                    if isinstance(loaded, list):
                        rows = loaded
                rows.append({
                    'event_name': event_name,
                    'page_path': page_path,
                    'source': source,
                    'meta': clean_meta,
                    'created_at': datetime.now(_tz.utc).isoformat(),
                })
                os.makedirs(os.path.dirname(os.path.abspath(store_path)), exist_ok=True)
                with open(store_path, 'w', encoding='utf-8') as fh:
                    json.dump(rows, fh, ensure_ascii=False, indent=2)
            except Exception:
                pass

    return '', 204


# ============================================================================
# Editorial Newsroom (/api/articles — Gemini 4 + Decision 1 + Nano Banana)
# ============================================================================

@app.route('/api/articles', methods=['GET'])
@optional_auth
def api_articles():
    """Return daily editorial match previews with cached team media & Decision Manager ratings."""
    import articles_feed
    is_sub = _current_user_is_subscriber()
    sport = request.args.get('sport', '').strip() or None
    q = request.args.get('q', '').strip() or None
    try:
        limit = max(1, min(48, int(request.args.get('limit', '24'))))
    except ValueError:
        limit = 24
    return jsonify(articles_feed.load_articles(
        is_subscriber=is_sub, sport=sport, query=q, limit=limit,
    ))


@app.route('/api/articles/<slug>', methods=['GET'])
@optional_auth
def api_article_detail(slug):
    """Return a single full editorial match preview by slug."""
    import articles_feed
    art = articles_feed.load_article_by_slug(slug, is_subscriber=_current_user_is_subscriber())
    if not art:
        return jsonify({'error': 'Article not found'}), 404
    return jsonify(art)


@app.route('/api/articles/<slug>/cover', methods=['GET'])
def api_article_cover(slug):
    """Serve the 16:9 editorial cover JPEG for an article."""
    import articles_feed
    fp = articles_feed.resolve_cover_file(slug)
    if not fp:
        return jsonify({'error': 'Cover image not found'}), 404
    resp = send_from_directory(str(fp.parent), fp.name, mimetype='image/jpeg')
    resp.headers['Cache-Control'] = 'public, max-age=86400'
    return resp


# ============================================================================
# VIP Authenticated Remote MCP Server + OAuth 2.1 (/mcp/vip, /oauth/*)
# ============================================================================
def _load_vip_matches_for_date(date_str: str) -> list:
    """Return deduplicated, enriched priced matches for *date_str* (unlocked for VIP MCP)."""
    all_matches = []
    for f in find_result_files(date_str):
        file_sport = _sport_from_filename(f)
        if file_sport is None:
            continue
        for raw in load_matches_from_file(f):
            if not isinstance(raw, dict):
                continue
            if not raw.get('sport'):
                raw = {**raw, 'sport': file_sport}
            nm = normalize_match(raw)
            if not (nm.get('homeTeam') and nm.get('awayTeam')):
                continue
            all_matches.append(nm)

    seen = {}
    for m in all_matches:
        key = (
            str(m.get('sport') or '').lower(),
            (m.get('homeTeam') or '').strip().lower(),
            (m.get('awayTeam') or '').strip().lower(),
            m.get('time') or '',
        )
        prev = seen.get(key)
        if prev is None or _richness(m) > _richness(prev):
            seen[key] = m

    out = list(seen.values())
    out.sort(key=lambda m: (_SPORT_ORDER.get(m.get('sport'), 50), m.get('time') or ''))
    _apply_availability(out, date_str)
    _apply_odds_and_news(out, date_str)
    return [m for m in out if _has_odds(m)]


try:
    import vip_mcp as _vip_mcp
    _vip_mcp.register_routes(
        app,
        require_auth=require_auth,
        get_supabase=lambda: supabase if SUPABASE_AVAILABLE else None,
        resolve_entitlements=_resolve_user_entitlements,
        load_matches_for_date=_load_vip_matches_for_date,
        get_latest_date=_latest_local_date,
    )
except Exception as _vip_exc:
    logger.warning('VIP MCP routes unavailable: %s', _vip_exc)


# ============================================================================
# Serve Next.js static export (frontend)
# ============================================================================
FRONTEND_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'sports-dashboard', 'out')


@app.route('/')
def serve_frontend():
    """Serve the main index page."""
    index_path = os.path.join(FRONTEND_DIR, 'index.html')
    if os.path.isfile(index_path):
        return send_from_directory(FRONTEND_DIR, 'index.html')
    return jsonify({'error': 'Frontend not built. Run: cd sports-dashboard && npm run build'}), 404


@app.route('/_next/<path:filename>')
def serve_next_static(filename):
    """Serve Next.js static assets (JS, CSS, fonts)."""
    return send_from_directory(os.path.join(FRONTEND_DIR, '_next'), filename)


@app.route('/<path:path>')
def serve_frontend_pages(path):
    """Catch-all: serve frontend pages, static files, or SPA fallback."""
    # Skip API routes (handled by dedicated endpoints above)
    if path.startswith('api/'):
        return jsonify({'error': 'Not found'}), 404

    # Try exact file (e.g. favicon.ico, robots.txt)
    exact = os.path.join(FRONTEND_DIR, path)
    if os.path.isfile(exact):
        return send_from_directory(FRONTEND_DIR, path)

    # Try with .html extension (e.g. /leaderboard → leaderboard.html)
    html_file = path + '.html'
    if os.path.isfile(os.path.join(FRONTEND_DIR, html_file)):
        return send_from_directory(FRONTEND_DIR, html_file)

    # Try as directory with index.html (e.g. /my-bets → my-bets/index.html)
    dir_index = os.path.join(FRONTEND_DIR, path, 'index.html')
    if os.path.isfile(dir_index):
        return send_from_directory(os.path.join(FRONTEND_DIR, path), 'index.html')

    # SPA fallback – let client-side router handle it
    index_path = os.path.join(FRONTEND_DIR, 'index.html')
    if os.path.isfile(index_path):
        return send_from_directory(FRONTEND_DIR, 'index.html')

    return jsonify({'error': 'Not found'}), 404


if os.environ.get('DYNO'):
    try:
        import top_feed as _top_feed_warm
        _top_feed_warm.warm_store_async()
    except Exception as _warm_exc:
        logger.debug('Background result_store warm skipped: %s', _warm_exc)


if __name__ == '__main__':
    # Create results directory if it doesn't exist
    os.makedirs(RESULTS_DIR, exist_ok=True)
    
    # Get port from environment variable (Heroku) or default to 5000
    port = int(os.environ.get('PORT', 5000))
    
    logger.info('BigOne API Server — results=%s, port=%d', RESULTS_DIR, port)
    
    # Use debug=False in production (when PORT is set by Heroku)
    app.run(host='0.0.0.0', port=port, debug=('PORT' not in os.environ))
