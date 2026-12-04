"""
Articles Feed Loader for Pickly Editorial Newsroom (/api/articles)
==================================================================
Reads ``outputs/articles.json`` (and encrypted ``outputs/vault/articles.enc``
when ``PICKLY_DATA_KEY`` is active), with live GitHub raw freshness (2-min TTL)
so newly published articles and covers appear on /analysis immediately without
waiting for a Heroku redeploy.

Paywall rule:
- 100% of the journalistic article (headline, deck, body, stats, cover) stays
  free & SEO-indexable to bring organic readers to Pickly.
- Only the exact Grade A ``modelPick`` box is locked for non-subscribers.
"""
from __future__ import annotations

import copy
import json
import os
import re
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import team_logo_resolver as tlr
from tools import pro_vault

ROOT = Path(__file__).resolve().parent
ARTICLES_PATH = ROOT / 'outputs' / 'articles.json'
ARTICLES_VAULT_PATH = ROOT / 'outputs' / 'vault' / 'articles.enc'
COVERS_DIR = ROOT / 'outputs' / 'articles_covers'

RAW_OUTPUTS_BASE = 'https://raw.githubusercontent.com/JKM872/zapasowy1903138-2/main/outputs/'
_REMOTE_TTL_S = 120
_REMOTE_CACHE: Dict[str, Tuple[float, Any]] = {}
_COVER_CACHE_DIR = Path(tempfile.gettempdir()) / 'pickly_article_covers'
_SLUG_RE = re.compile(r'^[a-z0-9][a-z0-9-]{0,120}$')


def _use_remote(path: Path) -> bool:
    return (
        path.resolve() == ARTICLES_PATH.resolve()
        and os.environ.get('TOP_FEED_REMOTE', '1') != '0'
    )


def _load_raw_payload(path: Path = ARTICLES_PATH) -> Optional[Dict[str, Any]]:
    use_remote = _use_remote(path)
    vault_p = path.parent / 'vault' / (path.stem + '.enc')

    # 1. Encrypted Pro Vault first (contains unredacted Grade A modelPick boxes)
    if pro_vault.is_vault_active():
        dec = pro_vault.read_vault(
            vault_p,
            remote_url=(f'{RAW_OUTPUTS_BASE}vault/articles.enc' if use_remote else None),
        )
        if isinstance(dec, dict) and isinstance(dec.get('articles'), list):
            return dec

    # 2. Live remote public articles.json so /analysis refreshes within 2 min of publish
    if use_remote:
        url = f'{RAW_OUTPUTS_BASE}articles.json'
        now = time.monotonic()
        cached = _REMOTE_CACHE.get(url)
        if cached and now - cached[0] < _REMOTE_TTL_S:
            return cached[1]
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'pickly-articles/1'})
            with urllib.request.urlopen(req, timeout=3) as resp:
                data = json.loads(resp.read().decode('utf-8'))
            if isinstance(data, dict) and isinstance(data.get('articles'), list):
                _REMOTE_CACHE[url] = (now, data)
                return data
        except Exception:
            pass

    # 3. Local slug fallback
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except Exception:
        return None


def _prepare_article(art: Dict[str, Any], *, is_subscriber: bool) -> Dict[str, Any]:
    item = copy.deepcopy(art)
    tlr.attach_cached_media(
        item,
        sport=item.get('sport'),
        home_name=item.get('home'),
        away_name=item.get('away'),
    )
    slug = str(item.get('slug') or '')
    if item.get('coverPath') and slug:
        item['coverUrl'] = f'/api/articles/{slug}/cover'
    else:
        item['coverUrl'] = None

    # Paywall only the exact Grade A pick call in the Model Box; keep prose 100% free!
    mp = item.get('modelPick')
    if isinstance(mp, dict) and mp.get('grade') == 'A' and not is_subscriber:
        item['modelPick'] = {
            'grade': 'A',
            'market': mp.get('market'),
            'line': mp.get('line'),
            'bookmaker': mp.get('bookmaker'),
            'locked': True,
        }
    elif isinstance(mp, dict):
        mp['locked'] = bool(mp.get('vaultLocked'))
    return item


def load_articles(
    *,
    is_subscriber: bool = False,
    sport: Optional[str] = None,
    query: Optional[str] = None,
    limit: int = 24,
    path: Path = ARTICLES_PATH,
) -> Dict[str, Any]:
    raw = _load_raw_payload(path)
    if not raw:
        return {'updatedAt': None, 'isSubscriber': is_subscriber, 'count': 0, 'articles': []}

    sp_filter = (sport or '').strip().lower()
    q_filter = (query or '').strip().lower()
    out: List[Dict[str, Any]] = []
    for art in raw.get('articles') or []:
        if not isinstance(art, dict):
            continue
        if sp_filter and sp_filter != 'all' and str(art.get('sport') or '').lower() != sp_filter:
            continue
        if q_filter:
            hay = ' '.join(str(art.get(k) or '') for k in ('headline', 'home', 'away', 'league', 'deck')).lower()
            if q_filter not in hay:
                continue
        out.append(_prepare_article(art, is_subscriber=is_subscriber))
        if len(out) >= limit:
            break

    return {
        'updatedAt': raw.get('updatedAt'),
        'isSubscriber': is_subscriber,
        'count': len(out),
        'articles': out,
    }


def load_article_by_slug(
    slug: str,
    *,
    is_subscriber: bool = False,
    path: Path = ARTICLES_PATH,
) -> Optional[Dict[str, Any]]:
    if not slug:
        return None
    raw = _load_raw_payload(path)
    if not raw:
        return None
    for art in raw.get('articles') or []:
        if isinstance(art, dict) and art.get('slug') == slug:
            return _prepare_article(art, is_subscriber=is_subscriber)
    return None


def resolve_cover_file(slug: str, covers_dir: Path = COVERS_DIR) -> Optional[Path]:
    """Return safe path to cover JPEG for *slug* (local slug -> remote GitHub cache)."""
    if not slug or '/' in slug or '\\' in slug or '..' in slug:
        return None
    cand = (covers_dir / f'{slug}.jpg').resolve()
    try:
        cand.relative_to(covers_dir.resolve())
    except ValueError:
        return None
    if cand.is_file():
        return cand

    # Live fetch newly published covers committed since the last Heroku deploy
    if (
        covers_dir.resolve() == COVERS_DIR.resolve()
        and os.environ.get('TOP_FEED_REMOTE', '1') != '0'
        and _SLUG_RE.match(slug)
    ):
        cached_fp = _COVER_CACHE_DIR / f'{slug}.jpg'
        if cached_fp.is_file() and cached_fp.stat().st_size > 1000:
            return cached_fp
        try:
            url = f'{RAW_OUTPUTS_BASE}articles_covers/{slug}.jpg'
            req = urllib.request.Request(url, headers={'User-Agent': 'pickly-articles/1'})
            with urllib.request.urlopen(req, timeout=4) as resp:
                data = resp.read()
            if data and len(data) > 1000:
                _COVER_CACHE_DIR.mkdir(parents=True, exist_ok=True)
                tmp = cached_fp.with_suffix('.tmp')
                tmp.write_bytes(data)
                os.replace(tmp, cached_fp)
                return cached_fp
        except Exception:
            pass
    return None
