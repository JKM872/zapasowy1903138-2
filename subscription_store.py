"""
Subscription Store for Pickly API
---------------------------------
Resolves and caches Stripe subscription state per user without coupling
Grade A access exclusively to a single database schema.

Resolution order:
1. Short-lived in-memory TTL cache (60s, invalidated on Stripe webhooks or
   ``refresh=True`` when returning from Stripe Checkout).
2. Supabase ``subscriptions`` table (best-effort; tolerated if absent or if
   a Firebase UID doesn't match a legacy UUID column).
3. Stripe API authoritative lookup by ``metadata['user_id']`` (or email),
   so Stripe subscriptions work reliably across Heroku dyno restarts even
   with Firebase Auth UIDs and zero extra database migrations.
"""

from __future__ import annotations

import logging
import re
import threading
import time
from datetime import datetime, timezone
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

_ACTIVE_SUB_STATUSES = {'active', 'trialing'}
VIP_LOOKUP_KEY = 'picklypro_vip_monthly_3999'
_CACHE_TTL_S = 60
_CACHE_MAX = 5000

_lock = threading.Lock()
_by_user: Dict[str, tuple[Optional[Dict[str, Any]], float]] = {}
_customer_to_user: Dict[str, str] = {}

# Restrict characters allowed inside Stripe Search query strings
_SAFE_META_RE = re.compile(r'^[A-Za-z0-9._:@+-]{1,128}$')


def clear_cache() -> None:
    """Clear in-memory caches (useful in unit tests)."""
    with _lock:
        _by_user.clear()
        _customer_to_user.clear()


def invalidate_user(user_id: str) -> None:
    """Drop a single user's cached subscription entry."""
    if not user_id:
        return
    with _lock:
        _by_user.pop(user_id, None)


def iso_from_epoch(ts: Any) -> Optional[str]:
    """Convert a Stripe epoch timestamp to an ISO-8601 UTC string, or None."""
    if not ts:
        return None
    try:
        return datetime.fromtimestamp(int(ts), tz=timezone.utc).isoformat()
    except (ValueError, TypeError, OSError):
        return None


def period_end_epoch(sub_obj: Dict[str, Any]) -> Any:
    """Extract period end epoch from a Stripe subscription dict (v1/v2 API)."""
    if sub_obj.get('current_period_end'):
        return sub_obj['current_period_end']
    items = ((sub_obj.get('items') or {}).get('data')) or []
    ends = [i.get('current_period_end') for i in items if isinstance(i, dict) and i.get('current_period_end')]
    return max(ends) if ends else None


def is_subscription_active(sub: Optional[Dict[str, Any]]) -> bool:
    """Return True when a subscription dict grants Grade A access right now."""
    if not sub:
        return False
    status = str(sub.get('status') or '').strip().lower()
    if status not in _ACTIVE_SUB_STATUSES:
        return False
    period_end = sub.get('current_period_end')
    if not period_end:
        return True
    try:
        if isinstance(period_end, (int, float)):
            end_dt = datetime.fromtimestamp(float(period_end), tz=timezone.utc)
        else:
            end_dt = datetime.fromisoformat(str(period_end).replace('Z', '+00:00'))
        now = datetime.now(tz=end_dt.tzinfo) if end_dt.tzinfo else datetime.now()
        return end_dt > now
    except (ValueError, TypeError):
        return True


def extract_plan_and_price(sub_obj: Dict[str, Any]) -> tuple[Optional[str], Optional[str], Optional[str]]:
    """Extract (plan, stripe_price_id, stripe_price_lookup_key) from a Stripe subscription dict."""
    meta = sub_obj.get('metadata') if isinstance(sub_obj.get('metadata'), dict) else {}
    meta_plan = str(meta.get('plan') or '').strip().lower() or None
    price_id: Optional[str] = None
    lookup_key: Optional[str] = None
    items = ((sub_obj.get('items') or {}).get('data')) or []
    for item in items:
        if not isinstance(item, dict):
            continue
        price = item.get('price') if isinstance(item.get('price'), dict) else {}
        if price.get('id'):
            price_id = str(price['id'])
        if price.get('lookup_key'):
            lookup_key = str(price['lookup_key'])
        if price_id or lookup_key:
            break
    if lookup_key == VIP_LOOKUP_KEY or meta_plan == 'vip':
        plan = 'vip'
    else:
        plan = meta_plan
    return plan, price_id, lookup_key


def is_vip_subscription(
    sub: Optional[Dict[str, Any]],
    vip_price_ids: Optional[set[str]] = None,
) -> bool:
    """Return True iff the subscription is active right now AND on the VIP Monthly tier."""
    if not is_subscription_active(sub):
        return False
    assert sub is not None
    if str(sub.get('plan') or '').strip().lower() == 'vip':
        return True
    if str(sub.get('stripe_price_lookup_key') or '').strip() == VIP_LOOKUP_KEY:
        return True
    price_id = str(sub.get('stripe_price_id') or '').strip()
    if price_id and vip_price_ids and price_id in vip_price_ids:
        return True
    return False


def _cache_get(user_id: str) -> tuple[bool, Optional[Dict[str, Any]]]:
    """Return (hit, value) from the in-memory cache."""
    now = time.time()
    with _lock:
        entry = _by_user.get(user_id)
        if entry and entry[1] > now:
            return True, entry[0]
        if entry:
            _by_user.pop(user_id, None)
    return False, None


def _cache_put(user_id: str, sub: Optional[Dict[str, Any]]) -> None:
    now = time.time()
    with _lock:
        if len(_by_user) >= _CACHE_MAX:
            _by_user.clear()
        _by_user[user_id] = (sub, now + _CACHE_TTL_S)
        cid = (sub or {}).get('stripe_customer_id')
        if cid:
            _customer_to_user[str(cid)] = user_id


def _to_dict(obj: Any) -> Dict[str, Any]:
    if isinstance(obj, dict):
        return obj
    if hasattr(obj, 'to_dict'):
        return obj.to_dict()
    return {}


def _find_stripe_customer_id(
    stripe_mod: Any,
    user_id: str,
    email: Optional[str] = None,
) -> Optional[str]:
    """Locate an existing Stripe customer for user_id without creating one."""
    if not stripe_mod or not user_id:
        return None

    # 1. Stripe Customer Search by metadata['user_id']
    if _SAFE_META_RE.match(user_id) and hasattr(stripe_mod.Customer, 'search'):
        try:
            res = stripe_mod.Customer.search(
                query=f"metadata['user_id']:'{user_id}'",
                limit=5,
            )
            data = getattr(res, 'data', None) or _to_dict(res).get('data') or []
            if data:
                first = _to_dict(data[0])
                if first.get('id'):
                    return str(first['id'])
        except Exception as exc:
            logger.debug('Stripe Customer.search unavailable: %s', exc)

    # 2. Fallback: Customer.list by email — priority: exact user_id > unowned > active/trialing sub
    if email:
        try:
            res = stripe_mod.Customer.list(email=email, limit=10)
            data = getattr(res, 'data', None) or _to_dict(res).get('data') or []
            fallback_cid = None
            other_cids: list[str] = []
            for raw in data:
                c = _to_dict(raw)
                cid = c.get('id')
                if not cid:
                    continue
                cid_str = str(cid)
                meta_uid = (c.get('metadata') or {}).get('user_id')
                if meta_uid == user_id:
                    return cid_str
                if not meta_uid:
                    if fallback_cid is None:
                        fallback_cid = cid_str
                else:
                    other_cids.append(cid_str)
            if fallback_cid:
                return fallback_cid
            # Priority 3: cross-provider login using the same verified email with an active subscription
            for cid_str in other_cids:
                for sub_status in ('active', 'trialing'):
                    try:
                        s_res = stripe_mod.Subscription.list(customer=cid_str, status=sub_status, limit=1)
                        s_data = getattr(s_res, 'data', None) or _to_dict(s_res).get('data') or []
                        if s_data:
                            return cid_str
                    except Exception:
                        continue
        except Exception as exc:
            logger.debug('Stripe Customer.list by email failed: %s', exc)

    return None


def _lookup_from_stripe(
    stripe_mod: Any,
    user_id: str,
    *,
    email: Optional[str] = None,
    known_customer_id: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Query Stripe directly for the user's customer and best subscription."""
    if not stripe_mod or not user_id:
        return None

    customer_id = known_customer_id or _find_stripe_customer_id(stripe_mod, user_id, email=email)
    if not customer_id:
        return None

    try:
        subs_res = stripe_mod.Subscription.list(customer=customer_id, status='all', limit=10)
        raw_subs = getattr(subs_res, 'data', None) or _to_dict(subs_res).get('data') or []
    except Exception as exc:
        logger.warning('Stripe Subscription.list failed for %s: %s', customer_id, exc)
        return {
            'user_id': user_id,
            'stripe_customer_id': customer_id,
            'stripe_subscription_id': None,
            'status': 'inactive',
            'current_period_end': None,
        }

    subs = [_to_dict(s) for s in raw_subs]
    if not subs:
        return {
            'user_id': user_id,
            'stripe_customer_id': customer_id,
            'stripe_subscription_id': None,
            'status': 'inactive',
            'current_period_end': None,
        }

    # Prefer active VIP > active Pro > past_due > newest created
    def _rank(s: Dict[str, Any]) -> tuple[int, int]:
        st = str(s.get('status') or '').lower()
        plan_s, _, lk_s = extract_plan_and_price(s)
        is_vip = (plan_s == 'vip' or lk_s == VIP_LOOKUP_KEY)
        if st in _ACTIVE_SUB_STATUSES and is_vip:
            priority = 3
        elif st in _ACTIVE_SUB_STATUSES:
            priority = 2
        elif st == 'past_due':
            priority = 1
        else:
            priority = 0
        return (priority, int(s.get('created') or 0))

    best = max(subs, key=_rank)
    plan_best, price_id_best, lookup_key_best = extract_plan_and_price(best)
    return {
        'user_id': user_id,
        'stripe_customer_id': customer_id,
        'stripe_subscription_id': best.get('id'),
        'status': best.get('status') or 'inactive',
        'current_period_end': iso_from_epoch(period_end_epoch(best)),
        'plan': plan_best,
        'stripe_price_id': price_id_best,
        'stripe_price_lookup_key': lookup_key_best,
    }


def upsert_subscription(
    user_id: str,
    *,
    supabase: Any = None,
    stripe_customer_id: Optional[str] = None,
    stripe_subscription_id: Optional[str] = None,
    status: Optional[str] = None,
    current_period_end: Optional[str] = None,
    plan: Optional[str] = None,
    stripe_price_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Update subscription state in memory and (best-effort) in Supabase."""
    with _lock:
        existing_entry = _by_user.get(user_id)
        existing = dict(existing_entry[0]) if existing_entry and existing_entry[0] else {'user_id': user_id}

    if stripe_customer_id is not None:
        existing['stripe_customer_id'] = stripe_customer_id
    if stripe_subscription_id is not None:
        existing['stripe_subscription_id'] = stripe_subscription_id
    if status is not None:
        existing['status'] = status
    if current_period_end is not None:
        existing['current_period_end'] = current_period_end
    if plan is not None:
        existing['plan'] = plan
    if stripe_price_id is not None:
        existing['stripe_price_id'] = stripe_price_id

    existing.setdefault('status', 'inactive')
    existing.setdefault('current_period_end', None)

    _cache_put(user_id, existing)

    if supabase is not None:
        try:
            kwargs: Dict[str, Any] = {
                'stripe_customer_id': stripe_customer_id,
                'stripe_subscription_id': stripe_subscription_id,
                'status': status,
                'current_period_end': current_period_end,
            }
            if plan is not None:
                kwargs['plan'] = plan
            if stripe_price_id is not None:
                kwargs['stripe_price_id'] = stripe_price_id
            supabase.upsert_subscription(user_id, **kwargs)
        except Exception as exc:
            logger.debug('Supabase upsert_subscription skipped for %s: %s', user_id, exc)

    return existing


def get_user_id_by_customer(
    stripe_customer_id: str,
    *,
    supabase: Any = None,
    stripe_mod: Any = None,
) -> Optional[str]:
    """Resolve user_id from a Stripe customer id via cache, Supabase, or Stripe."""
    if not stripe_customer_id:
        return None

    with _lock:
        cached_uid = _customer_to_user.get(stripe_customer_id)
    if cached_uid:
        return cached_uid

    if supabase is not None:
        try:
            row = supabase.get_subscription_by_customer(stripe_customer_id)
            if row and row.get('user_id'):
                uid = str(row['user_id'])
                with _lock:
                    _customer_to_user[stripe_customer_id] = uid
                return uid
        except Exception as exc:
            logger.debug('Supabase customer lookup failed: %s', exc)

    if stripe_mod is not None:
        try:
            cust = _to_dict(stripe_mod.Customer.retrieve(stripe_customer_id))
            uid = (cust.get('metadata') or {}).get('user_id')
            if uid:
                uid_str = str(uid)
                with _lock:
                    _customer_to_user[stripe_customer_id] = uid_str
                return uid_str
        except Exception as exc:
            logger.debug('Stripe Customer.retrieve failed for %s: %s', stripe_customer_id, exc)

    return None


def get_subscription(
    user_id: str,
    *,
    email: Optional[str] = None,
    supabase: Any = None,
    stripe_mod: Any = None,
    refresh: bool = False,
) -> Optional[Dict[str, Any]]:
    """Return the user's subscription dict (or None), consulting cache → DB → Stripe."""
    if not user_id or user_id == 'anonymous':
        return None

    known_customer_id: Optional[str] = None

    if not refresh:
        hit, cached = _cache_get(user_id)
        if hit:
            return cached
    else:
        with _lock:
            prev = _by_user.get(user_id)
            if prev and prev[0] and prev[0].get('stripe_customer_id'):
                known_customer_id = str(prev[0]['stripe_customer_id'])
            _by_user.pop(user_id, None)

    db_row: Optional[Dict[str, Any]] = None
    if supabase is not None:
        try:
            db_row = supabase.get_subscription(user_id)
        except Exception as exc:
            logger.debug('Supabase get_subscription failed for %s: %s', user_id, exc)
            db_row = None

    if db_row and db_row.get('stripe_customer_id'):
        known_customer_id = known_customer_id or str(db_row['stripe_customer_id'])

    # If DB already has an active subscription and refresh wasn't forced, trust it
    if db_row and not refresh and is_subscription_active(db_row):
        _cache_put(user_id, db_row)
        return db_row

    # Authoritative Stripe check (handles Firebase UIDs, missing DB table, or ?refresh=1)
    if stripe_mod is not None:
        stripe_row = _lookup_from_stripe(
            stripe_mod,
            user_id,
            email=email,
            known_customer_id=known_customer_id,
        )
        if stripe_row is not None:
            _cache_put(user_id, stripe_row)
            if supabase is not None and stripe_row.get('stripe_subscription_id'):
                try:
                    supabase.upsert_subscription(
                        user_id,
                        stripe_customer_id=stripe_row.get('stripe_customer_id'),
                        stripe_subscription_id=stripe_row.get('stripe_subscription_id'),
                        status=stripe_row.get('status'),
                        current_period_end=stripe_row.get('current_period_end'),
                        plan=stripe_row.get('plan'),
                        stripe_price_id=stripe_row.get('stripe_price_id'),
                    )
                except Exception:
                    pass
            return stripe_row

    _cache_put(user_id, db_row)
    return db_row
