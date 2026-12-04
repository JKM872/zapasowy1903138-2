"""
Pickly Encrypted Pro Vault (AES-256-GCM)
========================================
Protects paid / pending Pro data on a public GitHub repository at zero extra
infrastructure cost.

How it works
------------
- A single shared secret ``PICKLY_DATA_KEY`` lives in GitHub Actions Secrets
  and Heroku Config Vars (never in git).
- When pipelines generate pending paid data (TOP picks, Lines & Totals Grade A
  + full 10-match coverage tables, Weekend Slip):
    1. The full unredacted payload is encrypted with AES-256-GCM (random 96-bit
       nonce + authenticated tag) and written to ``*/vault/<name>.enc``.
    2. The plaintext JSON committed alongside it has all unsettled Pro
       selections redacted so nobody reading the public repository can extract
       paid picks before kick-off.
    3. Settled historical records remain 100% plaintext for full public
       transparency and verifiable track-record auditing.
    4. Email notifications run inside the GitHub runner using the in-memory
       unredacted data, so private emails still include every match and Excel
       attachment.
- On Heroku (``api_server.py`` / ``top_feed.py`` / ``totals_feed.py``):
    - Readers transparently decrypt the ``.enc`` vault in memory using
      ``PICKLY_DATA_KEY`` and apply server-side Firebase + Stripe paywall rules
      before returning JSON to the browser.
- When ``PICKLY_DATA_KEY`` is not configured yet, every helper degrades
  gracefully to plaintext so pipelines and local dev never break.
"""
from __future__ import annotations

import base64
import copy
import hashlib
import json
import logging
import os
import time
import urllib.request
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

_AAD = b'pickly-vault-v1'
_REMOTE_CACHE: Dict[str, Tuple[float, Any]] = {}
_REMOTE_TTL_S = 120
_REMOTE_TIMEOUT_S = 4

try:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    _CRYPTO_AVAILABLE = True
except Exception:  # pragma: no cover - PyJWT[crypto] installs cryptography
    AESGCM = None  # type: ignore[assignment]
    _CRYPTO_AVAILABLE = False


def get_vault_key(explicit_key: Optional[str] = None) -> Optional[str]:
    """Return the configured vault secret string, or None when inactive."""
    raw = explicit_key if explicit_key is not None else os.environ.get('PICKLY_DATA_KEY', '')
    raw = (raw or '').strip()
    return raw if raw else None


def is_vault_active(explicit_key: Optional[str] = None) -> bool:
    """True when AES-256-GCM encryption is available and PICKLY_DATA_KEY is set."""
    return bool(_CRYPTO_AVAILABLE and get_vault_key(explicit_key))


def _derive_aes256_key(secret: str) -> bytes:
    """Derive a 32-byte (256-bit) AES key from any non-empty secret string."""
    return hashlib.sha256(secret.encode('utf-8')).digest()


def encrypt_json(data: Any, key: Optional[str] = None) -> str:
    """Encrypt any JSON-serializable object into a versioned AES-256-GCM envelope."""
    secret = get_vault_key(key)
    if not secret:
        raise RuntimeError('PICKLY_DATA_KEY is not set')
    if not _CRYPTO_AVAILABLE or AESGCM is None:
        raise RuntimeError('cryptography package is required for AES-256-GCM vault')

    aes = AESGCM(_derive_aes256_key(secret))
    nonce = os.urandom(12)
    plaintext = json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    ciphertext = aes.encrypt(nonce, plaintext, _AAD)
    envelope = {
        'v': 1,
        'alg': 'AES-256-GCM',
        'nonce': base64.b64encode(nonce).decode('ascii'),
        'ct': base64.b64encode(ciphertext).decode('ascii'),
    }
    return json.dumps(envelope, separators=(',', ':'))


def decrypt_json(envelope_text: str, key: Optional[str] = None) -> Any:
    """Decrypt a versioned AES-256-GCM envelope back to Python data, or return None."""
    secret = get_vault_key(key)
    if not secret or not _CRYPTO_AVAILABLE or AESGCM is None:
        return None
    try:
        env = json.loads(envelope_text)
        if not isinstance(env, dict) or env.get('v') != 1 or env.get('alg') != 'AES-256-GCM':
            return None
        nonce = base64.b64decode(env['nonce'])
        ct = base64.b64decode(env['ct'])
        aes = AESGCM(_derive_aes256_key(secret))
        pt = aes.decrypt(nonce, ct, _AAD)
        return json.loads(pt.decode('utf-8'))
    except Exception as exc:
        logger.warning('Vault decrypt failed (%s)', type(exc).__name__)
        return None


def write_vault(vault_path: str | Path, data: Any, *, key: Optional[str] = None) -> bool:
    """Atomically write AES-256-GCM encrypted vault file. Returns True if written."""
    if not is_vault_active(key):
        return False
    p = Path(vault_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    blob = encrypt_json(data, key=key)
    tmp = p.with_suffix(p.suffix + '.tmp')
    tmp.write_text(blob, encoding='utf-8')
    os.replace(tmp, p)
    _sync_supabase_storage_best_effort(p.name, blob)
    return True


def read_vault(
    vault_path: str | Path,
    *,
    remote_url: Optional[str] = None,
    key: Optional[str] = None,
) -> Any:
    """Read and decrypt a vault file (remote URL with TTL cache -> local disk)."""
    if not is_vault_active(key):
        return None

    if remote_url:
        now = time.monotonic()
        cached = _REMOTE_CACHE.get(remote_url)
        if cached and now - cached[0] < _REMOTE_TTL_S:
            return cached[1]
        try:
            req = urllib.request.Request(remote_url, headers={'User-Agent': 'pickly-vault/1'})
            with urllib.request.urlopen(req, timeout=_REMOTE_TIMEOUT_S) as resp:
                text = resp.read().decode('utf-8')
            decoded = decrypt_json(text, key=key)
            if decoded is not None:
                _REMOTE_CACHE[remote_url] = (now, decoded)
                return decoded
        except Exception:
            pass

    p = Path(vault_path)
    if not p.exists():
        return None
    try:
        return decrypt_json(p.read_text(encoding='utf-8'), key=key)
    except OSError:
        return None


def _sync_supabase_storage_best_effort(object_name: str, blob_text: str) -> None:
    """Optional mirror into private Supabase Storage bucket ``pro-vault``.

    Silently ignored when Supabase credentials or the bucket are absent so
    pipelines never fail on optional mirroring.
    """
    sb_url = (os.environ.get('SUPABASE_URL') or '').rstrip('/')
    sb_key = (os.environ.get('SUPABASE_SERVICE_ROLE_KEY') or '').strip()
    if not sb_url or not sb_key:
        return
    try:
        url = f'{sb_url}/storage/v1/object/pro-vault/{object_name}'
        req = urllib.request.Request(
            url,
            data=blob_text.encode('utf-8'),
            method='POST',
            headers={
                'Authorization': f'Bearer {sb_key}',
                'apikey': sb_key,
                'Content-Type': 'application/json',
                'x-upsert': 'true',
            },
        )
        with urllib.request.urlopen(req, timeout=4):
            pass
    except Exception:
        # Bucket may not be provisioned yet; local/git .enc vault is primary.
        pass


# ---------------------------------------------------------------------------
# Public redaction helpers — strip unsettled Pro picks before git commit
# ---------------------------------------------------------------------------

def redact_top_picks_for_public(
    picks: List[Dict[str, Any]],
    *,
    is_settled_fn: Optional[Callable[[Dict[str, Any]], bool]] = None,
) -> List[Dict[str, Any]]:
    """Return a copy of TOP picks safe for a public GitHub repository.

    - Settled picks remain 100% plaintext (verifiable public track record).
    - Unsettled picks have team names, selection, odds, stakes, and reasoning
      removed, keeping only non-sensitive metadata (sport, league, grade, time).
    """
    out: List[Dict[str, Any]] = []
    for p in picks or []:
        if not isinstance(p, dict):
            continue
        settled = bool(is_settled_fn(p)) if is_settled_fn else False
        if not settled:
            res_st = (p.get('result') or {}).get('status') if isinstance(p.get('result'), dict) else None
            settled = res_st in ('won', 'lost', 'draw', 'void')
        if settled:
            out.append(copy.deepcopy(p))
        else:
            out.append({
                'sport': p.get('sport'),
                'time': p.get('time'),
                'league': p.get('league'),
                'grade': p.get('grade'),
                'publishedAt': p.get('publishedAt'),
                'kickoffUtc': p.get('kickoffUtc'),
                'withdrawn': bool(p.get('withdrawn')),
                'withdrawReason': p.get('withdrawReason') if p.get('withdrawn') else None,
                'vaultLocked': True,
            })
    return out


def redact_totals_store_for_public(
    store: Dict[str, Any],
    *,
    free_preview_rows: int = 3,
) -> Dict[str, Any]:
    """Return a copy of outputs/totals_btts.json safe for public git commit.

    - Settled picks and overall verified record stay 100% plaintext.
    - Pending Grade A picks are redacted down to a non-revealing placeholder.
    - Pending Grade B/C picks keep summary hit rates + first ``free_preview_rows``
      coverage rows while full 10-match tables live inside ``outputs/vault/totals_btts.enc``.
    """
    pub = copy.deepcopy(store)
    for day_obj in pub.get('days') or []:
        safe_picks: List[Dict[str, Any]] = []
        for p in day_obj.get('picks') or []:
            if not isinstance(p, dict):
                continue
            is_settled = bool((p.get('result') or {}).get('status'))
            if is_settled:
                safe_picks.append(p)
                continue
            if str(p.get('grade') or '').upper() == 'A':
                edge = p.get('edgePct') or 0
                safe_picks.append({
                    'id': p.get('id'),
                    'date': p.get('date'),
                    'sport': p.get('sport'),
                    'league': p.get('league'),
                    'time': p.get('time'),
                    'kickoff': p.get('kickoff'),
                    'market': p.get('market'),
                    'line': p.get('line'),
                    'grade': 'A',
                    'bookmaker': p.get('bookmaker'),
                    'edgeBand': '8%+' if edge >= 8 else '6–8%',
                    'locked': True,
                    'vaultLocked': True,
                })
            else:
                stats = p.get('stats')
                if isinstance(stats, dict):
                    hidden = 0
                    for list_key in ('homeRecent', 'awayRecent', 'h2hRecent'):
                        rows = stats.get(list_key)
                        if isinstance(rows, list) and len(rows) > free_preview_rows:
                            hidden += len(rows) - free_preview_rows
                            stats[list_key] = rows[:free_preview_rows]
                    if isinstance(stats.get('coverage'), dict):
                        cov = stats['coverage']
                        for list_key in ('homeGames', 'awayGames', 'h2hGames'):
                            rows = cov.get(list_key)
                            if isinstance(rows, list) and len(rows) > free_preview_rows:
                                hidden += len(rows) - free_preview_rows
                                cov[list_key] = rows[:free_preview_rows]
                        if hidden > 0:
                            cov['truncatedForFree'] = True
                            cov['previewLimit'] = free_preview_rows
                            cov['hiddenRowsCount'] = hidden
                    elif hidden > 0:
                        stats['truncatedForFree'] = True
                        stats['hiddenRowsCount'] = hidden
                safe_picks.append(p)
        day_obj['picks'] = safe_picks
    return pub


def redact_weekend_for_public(slip: Dict[str, Any]) -> Dict[str, Any]:
    """Redact unsettled legs of a weekend slip for public git commit."""
    pub = copy.deepcopy(slip)
    settled_all = all(
        (leg.get('result') or {}).get('status') in ('won', 'lost', 'draw', 'void')
        for leg in (pub.get('legs') or [])
    ) if pub.get('legs') else True
    if settled_all:
        return pub
    pub['vaultLocked'] = True
    pub['legs'] = [
        {
            'sport': leg.get('sport'),
            'date': leg.get('date'),
            'time': leg.get('time'),
            'league': leg.get('league'),
            'grade': leg.get('grade'),
            'locked': True,
            'vaultLocked': True,
        }
        for leg in (pub.get('legs') or [])
    ]
    return pub
