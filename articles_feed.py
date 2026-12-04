"""
Articles Feed Loader for Pickly Editorial Newsroom (/api/articles)
==================================================================
Reads ``outputs/articles.json`` produced by ``tools/editorial_agent.py``,
attaches cached team logos / player photos via ``team_logo_resolver``, and
applies subscriber paywall masking ONLY to the Grade A ``modelPick`` box
(the journalistic article itself stays 100% free & SEO-indexable to bring
organic readers to Pickly!).
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

import team_logo_resolver as tlr

ROOT = Path(__file__).resolve().parent
ARTICLES_PATH = ROOT / 'outputs' / 'articles.json'
COVERS_DIR = ROOT / 'outputs' / 'articles_covers'


def _prepare_article(art: Dict[str, Any], *, is_subscriber: bool) -> Dict[str, Any]:
    item = copy.deepcopy(art)
    # Attach team/player media cleanly from cache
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
        mp['locked'] = False
    return item


def load_articles(
    *,
    is_subscriber: bool = False,
    sport: Optional[str] = None,
    query: Optional[str] = None,
    limit: int = 24,
    path: Path = ARTICLES_PATH,
) -> Dict[str, Any]:
    if not path.exists():
        return {'updatedAt': None, 'isSubscriber': is_subscriber, 'count': 0, 'articles': []}
    try:
        raw = json.loads(path.read_text(encoding='utf-8'))
    except Exception:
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
    if not slug or not path.exists():
        return None
    try:
        raw = json.loads(path.read_text(encoding='utf-8'))
    except Exception:
        return None
    for art in raw.get('articles') or []:
        if isinstance(art, dict) and art.get('slug') == slug:
            return _prepare_article(art, is_subscriber=is_subscriber)
    return None


def resolve_cover_file(slug: str, covers_dir: Path = COVERS_DIR) -> Optional[Path]:
    """Return safe path to cover JPEG for *slug*, preventing directory traversal."""
    if not slug or '/' in slug or '\\' in slug or '..' in slug:
        return None
    cand = (covers_dir / f'{slug}.jpg').resolve()
    try:
        cand.relative_to(covers_dir.resolve())
    except ValueError:
        return None
    return cand if cand.is_file() else None
