"""
PicklyPro X (Twitter) Autopilot Publisher (X API v2)
====================================================
Publishes 3 paywall-safe daily posts for @PicklyPro directly from GitHub Actions
using X API v2 (`POST /2/media/upload` + `POST /2/tweets`) with OAuth 1.0a User
Context (or optional OAuth 2.0 Bearer token with `media.write` + `tweet.write`).

Cost & reach discipline:
- Zero clickable URLs (`http://`, `https://`, or bare `.com` domains) in tweet
  text so X Pay-Per-Use bills the standard $0.015 post rate (never the $0.20
  URL surcharge) and avoids external-link reach throttling. The domain lives in
  the attached PNG share card and the account bio.
- Strictly uses `is_subscriber=False` everywhere and strips any pending Grade A
  selections defensively so zero paid picks can ever leak publicly.
- Gracefully runs in preview mode (exit 0) when X API keys are not set yet.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import mimetypes
import os
import re
import secrets
import sys
import time
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

MEDIA_UPLOAD_URL = 'https://api.x.com/2/media/upload'
TWEETS_URL = 'https://api.x.com/2/tweets'
SHARE_CARDS_DIR = ROOT / 'outputs' / 'share_cards'

_URL_RE = re.compile(r'https?://\S+|www\.\S+', re.IGNORECASE)
_DOMAIN_RE = re.compile(
    r'\b(?:[a-z0-9-]+\.)+(?:com|org|net|io|ai|co|gg|app|dev)(?:/[^\s]*)?',
    re.IGNORECASE,
)


def _oauth1_creds() -> Tuple[str, str, str, str]:
    return (
        (os.environ.get('X_API_KEY') or '').strip(),
        (os.environ.get('X_API_SECRET') or '').strip(),
        (os.environ.get('X_ACCESS_TOKEN') or '').strip(),
        (os.environ.get('X_ACCESS_TOKEN_SECRET') or '').strip(),
    )


def _oauth2_bearer() -> str:
    return (os.environ.get('X_OAUTH2_ACCESS_TOKEN') or '').strip()


def is_configured() -> bool:
    """Return True when either full OAuth 1.0a credentials or OAuth 2.0 Bearer token are set."""
    if all(_oauth1_creds()):
        return True
    return bool(_oauth2_bearer())


def _pct(value: str) -> str:
    """RFC 5849 percent-encoding."""
    return urllib.parse.quote(str(value), safe='-._~')


def build_oauth1_header(
    method: str,
    url: str,
    api_key: str,
    api_secret: str,
    access_token: str,
    access_secret: str,
    *,
    nonce: Optional[str] = None,
    timestamp: Optional[str] = None,
) -> str:
    """Build an RFC 5849 OAuth 1.0a HMAC-SHA1 Authorization header."""
    parsed = urllib.parse.urlsplit(url)
    base_url = f'{parsed.scheme}://{parsed.netloc}{parsed.path}'

    oauth_params: Dict[str, str] = {
        'oauth_consumer_key': api_key,
        'oauth_nonce': nonce or secrets.token_hex(16),
        'oauth_signature_method': 'HMAC-SHA1',
        'oauth_timestamp': timestamp or str(int(time.time())),
        'oauth_token': access_token,
        'oauth_version': '1.0',
    }

    sig_params: List[Tuple[str, str]] = list(oauth_params.items())
    for k, v in urllib.parse.parse_qsl(parsed.query, keep_blank_values=True):
        sig_params.append((k, v))

    encoded_pairs = sorted((_pct(k), _pct(v)) for k, v in sig_params)
    param_str = '&'.join(f'{k}={v}' for k, v in encoded_pairs)
    base_str = '&'.join([_pct(method.upper()), _pct(base_url), _pct(param_str)])
    signing_key = f'{_pct(api_secret)}&{_pct(access_secret)}'
    digest = hmac.new(signing_key.encode('utf-8'), base_str.encode('utf-8'), hashlib.sha1).digest()
    oauth_params['oauth_signature'] = base64.b64encode(digest).decode('ascii')

    header_parts = [f'{_pct(k)}="{_pct(v)}"' for k, v in sorted(oauth_params.items())]
    return 'OAuth ' + ', '.join(header_parts)


def _auth_header_for(method: str, url: str) -> str:
    api_key, api_secret, access_token, access_secret = _oauth1_creds()
    if all((api_key, api_secret, access_token, access_secret)):
        return build_oauth1_header(method, url, api_key, api_secret, access_token, access_secret)
    bearer = _oauth2_bearer()
    if bearer:
        return f'Bearer {bearer}'
    raise RuntimeError('X API credentials are not configured.')


def upload_media_v2(image_path: Path) -> Optional[str]:
    """Upload a PNG/JPEG/WebP image via X API v2 simple multipart upload.

    Returns the media_id string on success, or None on any failure so the caller
    can still publish the text post cleanly.
    """
    if not image_path or not image_path.is_file():
        return None
    size = image_path.stat().st_size
    if size <= 0 or size > 5 * 1024 * 1024:
        print(f'[WARN] Skipping media upload (invalid size {size} bytes): {image_path}')
        return None

    mime_type = mimetypes.guess_type(str(image_path))[0] or 'image/png'
    if mime_type not in ('image/png', 'image/jpeg', 'image/webp', 'image/gif'):
        mime_type = 'image/png'

    try:
        auth_hdr = _auth_header_for('POST', MEDIA_UPLOAD_URL)
        with image_path.open('rb') as fh:
            media_bytes = fh.read()
        resp = requests.post(
            MEDIA_UPLOAD_URL,
            files={'media': (image_path.name, media_bytes, mime_type)},
            data={'media_category': 'tweet_image'},
            headers={'Authorization': auth_hdr, 'User-Agent': 'PicklyPro-XBot/1.0'},
            timeout=45,
        )
        if resp.status_code not in (200, 201):
            print(f'[WARN] X media upload HTTP {resp.status_code}: {resp.text[:300]}')
            return None
        payload = resp.json() if resp.content else {}
        data = payload.get('data') if isinstance(payload, dict) and isinstance(payload.get('data'), dict) else payload
        media_id = (data or {}).get('id') or (data or {}).get('media_id_string')
        if not media_id:
            print(f'[WARN] X media upload returned no id: {str(payload)[:200]}')
            return None
        return str(media_id)
    except Exception as exc:
        print(f'[WARN] X media upload skipped: {exc}')
        return None


def post_tweet_v2(
    text: str,
    media_id: Optional[str] = None,
    reply_to_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Publish one tweet or reply via X API v2 (`POST /2/tweets`)."""
    clean_text = _sanitize_tweet_text(text)
    if not clean_text:
        raise ValueError('Tweet text is empty after sanitization.')

    body: Dict[str, Any] = {'text': clean_text}
    if media_id:
        body['media'] = {'media_ids': [str(media_id)]}
    if reply_to_id:
        body['reply'] = {'in_reply_to_tweet_id': str(reply_to_id)}

    auth_hdr = _auth_header_for('POST', TWEETS_URL)
    resp = requests.post(
        TWEETS_URL,
        json=body,
        headers={
            'Authorization': auth_hdr,
            'Content-Type': 'application/json',
            'User-Agent': 'PicklyPro-XBot/1.0',
        },
        timeout=30,
    )
    if resp.status_code not in (200, 201):
        raise RuntimeError(f'X post failed HTTP {resp.status_code}: {resp.text[:300]}')
    return resp.json() if resp.content else {}


def _sanitize_tweet_text(text: str, max_len: int = 280) -> str:
    """Normalize dashes, strip billable URLs/domains, and clamp cleanly to <= max_len."""
    out = str(text or '').replace('\u2014', '-').replace('\u2013', '-')
    out = _URL_RE.sub('', out)
    out = _DOMAIN_RE.sub('', out)

    cleaned_lines: List[str] = []
    for line in out.splitlines():
        line_clean = re.sub(r'[ \t]{2,}', ' ', line).strip()
        if line_clean:
            cleaned_lines.append(line_clean)
    joined = '\n'.join(cleaned_lines).strip()

    if len(joined) <= max_len:
        return joined

    limit = max(0, max_len - 3)
    cut = joined[:limit]
    # Avoid cutting mid-word
    last_space = max(cut.rfind(' '), cut.rfind('\n'))
    if last_space > limit // 2:
        cut = cut[:last_space]
    return cut.rstrip(' ,;:-') + '...'


def _safe_free_picks(snapshot: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Defensively strip any pending Grade A or locked selections."""
    safe: List[Dict[str, Any]] = []
    for fp in snapshot.get('freePicks') or []:
        if not isinstance(fp, dict):
            continue
        if fp.get('locked') or fp.get('vaultLocked'):
            continue
        if str(fp.get('grade') or '').strip().upper() == 'A':
            continue
        safe.append(fp)
    return safe


def _fmt_pct(val: Any, signed: bool = False) -> str:
    try:
        num = float(val)
    except (TypeError, ValueError):
        return 'N/A'
    sign = '+' if signed and num > 0 else ''
    return f'{sign}{num:.1f}%'


def _fmt_units(val: Any) -> str:
    try:
        num = float(val)
    except (TypeError, ValueError):
        return 'N/A'
    sign = '+' if num > 0 else ''
    return f'{sign}{num:.2f}u'


def _fmt_odds(val: Any) -> str:
    try:
        return f'{float(val):.2f}'
    except (TypeError, ValueError):
        return '-'


def build_morning_post(snapshot: Dict[str, Any], card_path: Optional[Path] = None) -> Tuple[str, Optional[Path]]:
    """Build morning verified-record + free B/C read post."""
    ga = snapshot.get('gradeA') or {}
    settled_n = int(ga.get('settled') or 0)
    roi_str = _fmt_pct(ga.get('roi'), signed=True)
    hit_str = _fmt_pct(ga.get('hitRate'))
    units_str = _fmt_units(ga.get('profitUnits'))
    locked_a = int(snapshot.get('lockedGradeAToday') or 0)

    free_picks = _safe_free_picks(snapshot)
    if free_picks:
        fp = free_picks[0]
        free_line = (
            f"Free Grade {fp.get('grade', 'B')} ({fp.get('sport', '')}): "
            f"{fp.get('match', '')} -> {fp.get('pick', '')} @ {_fmt_odds(fp.get('odds'))}"
        )
    else:
        free_line = f"{locked_a} Grade A picks queued today plus free B/C reads and 10-match O/U tables live."

    text = (
        f"PicklyPro Morning Slate ({snapshot.get('date', '')})\n"
        f"Grade A audited record: {hit_str} hit | {roi_str} ROI ({units_str} across {settled_n} settled picks)\n"
        f"{free_line}\n"
        "Full public archive & free tools in bio. 18+ analytics only."
    )
    return _sanitize_tweet_text(text), card_path


def build_midday_post(
    date_str: str,
    *,
    article: Optional[Dict[str, Any]] = None,
    article_cover: Optional[Path] = None,
    dropping_event: Optional[Dict[str, Any]] = None,
    fallback_card: Optional[Path] = None,
) -> Tuple[str, Optional[Path]]:
    """Build midday match-briefing teaser or Smart Money dropping-odds post."""
    if isinstance(article, dict) and article.get('home') and article.get('away'):
        league = str(article.get('league') or article.get('sport') or '').strip()
        home = str(article.get('home') or '').strip()
        away = str(article.get('away') or '').strip()
        angle = str(article.get('tacticalAngle') or '').strip()
        takeaways = article.get('keyTakeaways') or []
        bullet = str(takeaways[0]).strip() if takeaways else ''
        lines = [
            f"Match Preview | {league}" if league else 'Match Preview',
            f"{home} vs {away}",
        ]
        if angle:
            lines.append(f"Angle: {angle}")
        if bullet:
            lines.append(bullet[:110])
        lines.append('Full free match briefing in bio. 18+ analytics only.')
        return _sanitize_tweet_text('\n'.join(lines)), (article_cover or fallback_card)

    if isinstance(dropping_event, dict) and dropping_event.get('homeTeam') and dropping_event.get('awayTeam'):
        sport = str(dropping_event.get('sport') or '').replace('_', ' ').title()
        league = str(dropping_event.get('league') or '').strip()
        match = f"{dropping_event.get('homeTeam')} vs {dropping_event.get('awayTeam')}"
        open_o = _fmt_odds(dropping_event.get('openOdds'))
        cur_o = _fmt_odds(dropping_event.get('currentOdds'))
        drop_val = abs(float(dropping_event.get('dropPct') or 0))
        header = f"Smart Money Radar | {sport}" + (f" ({league})" if league else '')
        text = (
            f"{header}\n"
            f"{match}\n"
            f"Sharp odds move: {open_o} -> {cur_o} (-{drop_val:.1f}%)\n"
            "Live Smart Money radar in bio. 18+ analytics only."
        )
        return _sanitize_tweet_text(text), fallback_card

    text = (
        f"Midday Analytics Check ({date_str})\n"
        "Fresh lineups, Pinnacle line moves, and 10-match O/U hit tables updated across 9 sports.\n"
        "Live board and free calculators in bio. 18+ analytics only."
    )
    return _sanitize_tweet_text(text), fallback_card


def build_evening_post(snapshot: Dict[str, Any], card_path: Optional[Path] = None) -> Tuple[str, Optional[Path]]:
    """Build evening settled-results public proof recap."""
    ga = snapshot.get('gradeA') or {}
    settled_n = int(ga.get('settled') or 0)
    roi_str = _fmt_pct(ga.get('roi'), signed=True)
    hit_str = _fmt_pct(ga.get('hitRate'))
    units_str = _fmt_units(ga.get('profitUnits'))

    winners = [w for w in (snapshot.get('recentGradeAWinners') or []) if isinstance(w, dict)][:2]
    if winners:
        win_lines = []
        for w in winners:
            score = f" ({w['score']})" if w.get('score') else ''
            win_lines.append(f"- {w.get('match', '')}: {w.get('pick', '')} @ {_fmt_odds(w.get('odds'))}{score}")
        text = (
            "Public Proof Recap | Grade A\n"
            + '\n'.join(win_lines)
            + f"\nOverall: {hit_str} hit | {roi_str} ROI ({units_str}, {settled_n} settled)\n"
            "Every win and loss timestamped before kick-off. Archive in bio."
        )
    else:
        text = (
            "Transparent Track Record | PicklyPro\n"
            f"Grade A stands at {hit_str} hit rate and {roi_str} ROI ({units_str} across {settled_n} settled picks).\n"
            "Every selection is timestamped before kick-off and graded publicly. Archive in bio."
        )
    return _sanitize_tweet_text(text), card_path


def build_post_for_slot(slot: str, date_str: str) -> Tuple[str, Optional[Path]]:
    """Collect strictly public data and build (tweet_text, image_path) for *slot*."""
    from tools import daily_growth_broadcast as dgb

    snapshot = dgb.collect_public_growth_snapshot(date_str, remote=True)
    cards = dgb.generate_share_cards(snapshot, out_dir=SHARE_CARDS_DIR)
    x_card = next((p for p in cards if p.name == 'daily_x_card.png' and p.is_file()), None)

    if slot == 'morning':
        return build_morning_post(snapshot, card_path=x_card)

    if slot == 'evening':
        return build_evening_post(snapshot, card_path=x_card)

    if slot == 'midday':
        article: Optional[Dict[str, Any]] = None
        article_cover: Optional[Path] = None
        try:
            import articles_feed

            arts = (articles_feed.load_articles(is_subscriber=False, limit=6) or {}).get('articles') or []
            for a in arts:
                if not isinstance(a, dict) or not a.get('slug'):
                    continue
                if str(a.get('date') or '') == date_str:
                    article = a
                    article_cover = articles_feed.resolve_cover_file(str(a['slug']))
                    break
            if article is None and arts:
                article = arts[0]
                article_cover = articles_feed.resolve_cover_file(str(article['slug'])) if article.get('slug') else None
        except Exception as exc:
            print(f'[WARN] Could not load editorial article for midday X post: {exc}')

        dropping_ev: Optional[Dict[str, Any]] = None
        if article is None:
            try:
                import dropping_odds_feed

                df = dropping_odds_feed.load_dropping_odds(date=date_str) or {}
                candidates = [
                    ev for ev in (df.get('events') or [])
                    if isinstance(ev, dict) and abs(float(ev.get('dropPct') or 0)) >= 12.0
                ]
                if candidates:
                    dropping_ev = candidates[0]
            except Exception as exc:
                print(f'[WARN] Could not load dropping odds for midday X post: {exc}')

        return build_midday_post(
            date_str,
            article=article,
            article_cover=article_cover,
            dropping_event=dropping_ev,
            fallback_card=x_card,
        )

    raise ValueError(f'Unknown slot: {slot}')


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description='PicklyPro X (Twitter) Autopilot Publisher')
    parser.add_argument('--slot', choices=('morning', 'midday', 'evening'), default='morning')
    parser.add_argument('--date', default=datetime.now(timezone.utc).strftime('%Y-%m-%d'))
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args(argv)

    text, image_path = build_post_for_slot(args.slot, args.date)
    img_label = str(image_path) if image_path else 'none'

    if args.dry_run or not is_configured():
        if not args.dry_run and not is_configured():
            print('[INFO] X API credentials not configured yet; running preview only (exit 0).')
        print(f'=== X AUTOPILOT PREVIEW ({args.slot}, {len(text)}/280 chars, media={img_label}) ===')
        print(text)
        return 0

    media_id = upload_media_v2(image_path) if image_path else None
    result = post_tweet_v2(text, media_id=media_id)
    tweet_id = ((result.get('data') or {}).get('id')) if isinstance(result, dict) else None
    print(f'[OK] Published X {args.slot} post id={tweet_id} media_id={media_id} chars={len(text)}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
