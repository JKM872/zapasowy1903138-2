"""
PicklyPro X (Twitter) Mention & Comment AI Auto-Responder
=========================================================
Polls direct mentions/replies to @PicklyPro via X API v2 (opt-in only, per
X Automation Rules) and sends concise, data-grounded analytical replies using
strictly public PicklyPro data (`is_subscriber=False` always).

Safety, cost & policy invariants:
- Strictly opt-in: replies ONLY to tweets returned by `/2/users/{id}/mentions`.
- Strictly 1 automated reply per conversation (tracked in `outputs/x_mentions_state.json`).
- Zero pending Grade A leaks (`is_subscriber=False`, locked fields stripped).
- Zero URLs or bare domains in replies so X bills $0.010 per summoned reply
  (and avoids spam/reach throttling).
- Hard cap of 5 replies per run; gracefully exits 0 when X keys are unset.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import x_autoposter as xp  # noqa: E402

DEFAULT_STATE_PATH = ROOT / 'outputs' / 'x_mentions_state.json'
USERS_ME_URL = 'https://api.x.com/2/users/me'
MAX_REPLIES_PER_RUN = 5
MAX_STATE_IDS = 500

_HANDLE_RE = re.compile(r'@[A-Za-z0-9_]+')
_WORD_RE = re.compile(r"[A-Za-z0-9\u00C0-\u024F']{3,}")
_OPT_OUT_AND_SPAM_TERMS = (
    'stop',
    'unsubscribe',
    'opt out',
    'opt-out',
    'do not reply',
    'leave me alone',
    'crypto',
    'airdrop',
    'giveaway',
    'whatsapp',
    't.me/',
    'dm for promo',
    'guaranteed win',
)
_STOPWORDS = {
    'the', 'and', 'for', 'with', 'about', 'what', 'when', 'where', 'who', 'why',
    'how', 'can', 'you', 'your', 'our', 'are', 'was', 'were', 'has', 'have',
    'had', 'will', 'would', 'should', 'could', 'this', 'that', 'these', 'those',
    'from', 'into', 'tell', 'give', 'show', 'check', 'pick', 'picks', 'odds',
    'match', 'game', 'today', 'tomorrow', 'tonight', 'win', 'winner', 'score',
    'roi', 'stats', 'record', 'grade', 'best', 'free', 'tips', 'bet', 'bets',
    'czy', 'jest', 'jak', 'jaki', 'jaka', 'jakie', 'dla', 'oraz', 'nie', 'tak',
    'mecz', 'kurs', 'kursy', 'typ', 'typy', 'dziś', 'dzis', 'jutro', 'info',
    'pickly', 'picklypro', 'pro', 'vip', 'mcp',
}

_REPLY_SYSTEM_PROMPT = (
    'You are the official @PicklyPro sports analytics assistant replying to a user mention on X. '
    'Write 1 or 2 crisp, factual sentences (strictly under 235 characters). '
    'Reply in the same language as the user (English or Polish). '
    'Use ONLY the facts provided in the PUBLIC CONTEXT JSON. '
    'Never guarantee outcomes, never invent odds or scores, never reveal locked or pending Grade A picks, '
    'never include URLs or domains (say "link in bio" or "link w bio" instead), and never use em-dashes or en-dashes.'
)


def load_state(state_path: Path = DEFAULT_STATE_PATH) -> Dict[str, Any]:
    if not state_path.is_file():
        return {
            'user_id': None,
            'last_mention_id': None,
            'replied_tweet_ids': [],
            'replied_conversations': [],
            'updated_at': None,
        }
    try:
        data = json.loads(state_path.read_text(encoding='utf-8'))
        if not isinstance(data, dict):
            raise ValueError('invalid state')
        return {
            'user_id': data.get('user_id'),
            'last_mention_id': data.get('last_mention_id'),
            'replied_tweet_ids': list(data.get('replied_tweet_ids') or [])[-MAX_STATE_IDS:],
            'replied_conversations': list(data.get('replied_conversations') or [])[-MAX_STATE_IDS:],
            'updated_at': data.get('updated_at'),
        }
    except Exception:
        return {
            'user_id': None,
            'last_mention_id': None,
            'replied_tweet_ids': [],
            'replied_conversations': [],
            'updated_at': None,
        }


def save_state(state: Dict[str, Any], state_path: Path = DEFAULT_STATE_PATH) -> None:
    state_out = {
        'user_id': state.get('user_id'),
        'last_mention_id': state.get('last_mention_id'),
        'replied_tweet_ids': list(state.get('replied_tweet_ids') or [])[-MAX_STATE_IDS:],
        'replied_conversations': list(state.get('replied_conversations') or [])[-MAX_STATE_IDS:],
        'updated_at': datetime.now(timezone.utc).isoformat(),
    }
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(json.dumps(state_out, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')


def fetch_my_user_id(state: Dict[str, Any]) -> str:
    env_uid = (os.environ.get('X_USER_ID') or '').strip()
    if env_uid:
        return env_uid
    cached = str(state.get('user_id') or '').strip()
    if cached:
        return cached
    auth_hdr = xp._auth_header_for('GET', USERS_ME_URL)
    resp = requests.get(
        USERS_ME_URL,
        headers={'Authorization': auth_hdr, 'User-Agent': 'PicklyPro-XBot/1.0'},
        timeout=20,
    )
    if resp.status_code != 200:
        raise RuntimeError(f'X users/me HTTP {resp.status_code}: {resp.text[:250]}')
    uid = str(((resp.json() or {}).get('data') or {}).get('id') or '').strip()
    if not uid:
        raise RuntimeError('X users/me returned empty user id.')
    state['user_id'] = uid
    return uid


def fetch_new_mentions(user_id: str, since_id: Optional[str] = None, max_results: int = 10) -> List[Dict[str, Any]]:
    params: Dict[str, str] = {
        'max_results': str(max(5, min(20, int(max_results)))),
        'tweet.fields': 'author_id,conversation_id,created_at,in_reply_to_user_id',
        'expansions': 'author_id',
        'user.fields': 'username',
    }
    if since_id:
        params['since_id'] = str(since_id)
    url = f'https://api.x.com/2/users/{urllib.parse.quote(str(user_id), safe="")}/mentions?{urllib.parse.urlencode(params)}'
    auth_hdr = xp._auth_header_for('GET', url)
    resp = requests.get(
        url,
        headers={'Authorization': auth_hdr, 'User-Agent': 'PicklyPro-XBot/1.0'},
        timeout=20,
    )
    if resp.status_code != 200:
        raise RuntimeError(f'X mentions HTTP {resp.status_code}: {resp.text[:250]}')
    data = (resp.json() or {}).get('data') or []
    return [m for m in data if isinstance(m, dict) and m.get('id')]


def should_skip_mention(mention: Dict[str, Any], my_user_id: str, state: Dict[str, Any]) -> Tuple[bool, str]:
    tid = str(mention.get('id') or '').strip()
    if not tid:
        return True, 'missing_id'
    author_id = str(mention.get('author_id') or '').strip()
    if author_id and my_user_id and author_id == str(my_user_id):
        return True, 'self_mention'

    replied_ids = {str(x) for x in (state.get('replied_tweet_ids') or [])}
    if tid in replied_ids:
        return True, 'already_replied_tweet'

    conv_id = str(mention.get('conversation_id') or tid).strip()
    replied_convs = {str(x) for x in (state.get('replied_conversations') or [])}
    if conv_id in replied_convs:
        return True, 'already_replied_conversation'

    raw_text = str(mention.get('text') or '').strip()
    if raw_text.startswith('RT @'):
        return True, 'retweet'

    stripped = _HANDLE_RE.sub('', raw_text).strip()
    if len(stripped) < 2:
        return True, 'empty_after_handles'

    low = raw_text.lower()
    for term in _OPT_OUT_AND_SPAM_TERMS:
        if term in low:
            return True, f'blocked_term:{term}'

    return False, 'ok'


def _extract_query_tokens(text: str) -> List[str]:
    clean = _HANDLE_RE.sub(' ', str(text or ''))
    tokens: List[str] = []
    for raw in _WORD_RE.findall(clean):
        low = raw.lower()
        if low in _STOPWORDS:
            continue
        if low not in tokens:
            tokens.append(low)
    return tokens[:6]


def gather_public_context(mention_text: str, date_str: str) -> Dict[str, Any]:
    """Gather strictly public PicklyPro facts relevant to *mention_text*."""
    from tools import daily_growth_broadcast as dgb

    tokens = _extract_query_tokens(mention_text)
    snapshot = dgb.collect_public_growth_snapshot(date_str, remote=True)
    ctx: Dict[str, Any] = {
        'date': date_str,
        'queryTokens': tokens,
        'gradeARecord': snapshot.get('gradeA') or {},
        'freePicksToday': [
            fp for fp in (snapshot.get('freePicks') or [])
            if str(fp.get('grade') or '').upper() != 'A' and not fp.get('locked')
        ][:2],
        'matchingArticles': [],
        'matchingPublicPicks': [],
        'matchingDrops': [],
    }

    if not tokens:
        return ctx

    # 1. Public editorial previews (Grade A modelPick always stays locked/stripped)
    try:
        import articles_feed

        arts = (articles_feed.load_articles(is_subscriber=False, limit=12) or {}).get('articles') or []
        for a in arts:
            if not isinstance(a, dict):
                continue
            hay = f"{a.get('home') or ''} {a.get('away') or ''} {a.get('league') or ''} {a.get('headline') or ''}".lower()
            if any(t in hay for t in tokens):
                takeaways = a.get('keyTakeaways') or []
                ctx['matchingArticles'].append({
                    'match': f"{a.get('home') or ''} vs {a.get('away') or ''}",
                    'league': a.get('league'),
                    'tacticalAngle': a.get('tacticalAngle'),
                    'keyTakeaway': takeaways[0] if takeaways else None,
                })
                if len(ctx['matchingArticles']) >= 2:
                    break
    except Exception:
        pass

    # 2. Only settled picks or unlocked Grade B/C picks from public TOP view
    try:
        import top_feed

        td = top_feed.load_top(is_subscriber=False, remote=True, free_preview=3) or {}
        for day in (td.get('days') or [])[:4]:
            for p in day.get('picks') or []:
                if not isinstance(p, dict) or p.get('locked') or p.get('vaultLocked'):
                    continue
                res = p.get('result') or {}
                is_settled = bool(res.get('status'))
                grade = str(p.get('grade') or '').upper()
                if not is_settled and grade == 'A':
                    continue
                hay = f"{p.get('match') or ''} {p.get('league') or ''} {p.get('sport') or ''}".lower()
                if any(t in hay for t in tokens):
                    ctx['matchingPublicPicks'].append({
                        'date': day.get('date'),
                        'match': p.get('match'),
                        'league': p.get('league'),
                        'grade': grade,
                        'pick': p.get('pick'),
                        'odds': p.get('odds2') or p.get('odds'),
                        'result': res.get('status'),
                        'score': res.get('score'),
                    })
                    if len(ctx['matchingPublicPicks']) >= 2:
                        break
            if len(ctx['matchingPublicPicks']) >= 2:
                break
    except Exception:
        pass

    # 3. Free Smart Money dropping odds preview (top 3 unlocked only)
    try:
        import dropping_odds_feed

        df = dropping_odds_feed.load_dropping_odds(date=date_str) or {}
        for ev in (df.get('events') or [])[:3]:
            if not isinstance(ev, dict):
                continue
            hay = f"{ev.get('homeTeam') or ''} {ev.get('awayTeam') or ''} {ev.get('league') or ''}".lower()
            if any(t in hay for t in tokens):
                ctx['matchingDrops'].append({
                    'match': f"{ev.get('homeTeam') or ''} vs {ev.get('awayTeam') or ''}",
                    'openOdds': ev.get('openOdds'),
                    'currentOdds': ev.get('currentOdds'),
                    'dropPct': ev.get('dropPct'),
                })
    except Exception:
        pass

    return ctx


def _is_polish(text: str) -> bool:
    low = str(text or '').lower()
    if any(ch in low for ch in 'ąćęłńóśźż'):
        return True
    return any(w in low.split() for w in ('czy', 'jak', 'jaki', 'jaka', 'dzis', 'jutro', 'mecz', 'kursy', 'typy', 'wynik'))


def _deterministic_reply(mention_text: str, context: Dict[str, Any]) -> str:
    low = str(mention_text or '').lower()
    pl = _is_polish(mention_text)
    ga = context.get('gradeARecord') or {}
    hit = ga.get('hitRate')
    roi = ga.get('roi')
    settled = int(ga.get('settled') or 0)
    units = ga.get('profitUnits')

    arts = context.get('matchingArticles') or []
    if arts:
        a = arts[0]
        angle = f" {a['tacticalAngle']}." if a.get('tacticalAngle') else ''
        take = f" {a['keyTakeaway']}" if a.get('keyTakeaway') else ''
        if pl:
            return f"{a['match']} ({a.get('league') or ''}):{angle}{take} Pelna darmowa analiza w bio."
        return f"{a['match']} ({a.get('league') or ''}):{angle}{take} Full free breakdown in bio."

    picks = context.get('matchingPublicPicks') or []
    if picks:
        p = picks[0]
        if p.get('result'):
            if pl:
                return f"{p['match']} (Grade {p['grade']}): {p['pick']} @ {p['odds']} -> {p['result']} ({p.get('score') or ''}). Pelne archiwum w bio."
            return f"{p['match']} (Grade {p['grade']}): {p['pick']} @ {p['odds']} -> {p['result']} ({p.get('score') or ''}). Full archive in bio."
        if pl:
            return f"Publiczny typ Grade {p['grade']}: {p['match']} -> {p['pick']} @ {p['odds']}. Wiecej statystyk w bio."
        return f"Free Grade {p['grade']} read: {p['match']} -> {p['pick']} @ {p['odds']}. More stats in bio."

    drops = context.get('matchingDrops') or []
    if drops:
        d = drops[0]
        drop_pct = abs(float(d.get('dropPct') or 0))
        if pl:
            return f"Smart Money na {d['match']}: spadek kursu {d.get('openOdds')} -> {d.get('currentOdds')} (-{drop_pct:.1f}%). Radar na zywo w bio."
        return f"Smart Money move on {d['match']}: {d.get('openOdds')} -> {d.get('currentOdds')} (-{drop_pct:.1f}%). Live radar in bio."

    if any(k in low for k in ('mcp', 'gemini', 'claude', 'chatgpt', 'grok', 'ai')):
        if pl:
            return 'PicklyPro VIP MCP laczy 8 live feedow (TOP Grade A, Totals, Smart Money, sklady) prosto z Gemini, Claude, ChatGPT i Grok. Instrukcja w bio.'
        return 'PicklyPro VIP MCP connects 8 live data feeds (Grade A, Totals, Smart Money, lineups) straight into Gemini, Claude, ChatGPT & Grok. Setup guide in bio.'

    if any(k in low for k in ('roi', 'record', 'stats', 'profit', 'hit', 'wynik', 'statyst', 'skutecz')):
        roi_s = f'+{float(roi):.1f}%' if roi is not None and float(roi) > 0 else (f'{float(roi):.1f}%' if roi is not None else 'N/A')
        hit_s = f'{float(hit):.1f}%' if hit is not None else 'N/A'
        units_s = f'+{float(units):.2f}u' if units is not None and float(units) > 0 else (f'{float(units):.2f}u' if units is not None else 'N/A')
        if pl:
            return f'Grade A publiczny bilans: {hit_s} skutecznosci, {roi_s} ROI ({units_s} na {settled} rozliczonych typach). Pelne archiwum w bio.'
        return f'Audited Grade A record: {hit_s} hit rate, {roi_s} ROI ({units_s} across {settled} settled picks). Public archive in bio.'

    if pl:
        return 'PicklyPro publikuje analizy 9 sportow ze znacznikami czasu przed meczem, radarem Smart Money i darmowymi kalkulatorami. Link w bio (18+).'
    return 'PicklyPro tracks 9 sports with pre-match timestamped picks, Smart Money odds drops, and free calculators. Link in bio (18+).'


def draft_reply(mention_text: str, context: Dict[str, Any]) -> str:
    """Draft a safe, concise <=275-char reply via Gemini with deterministic fallback."""
    clean_mention = _HANDLE_RE.sub('', str(mention_text or '')).strip()
    try:
        from tools import gemini_manager as gm

        if gm.all_gemini_keys():
            prompt = (
                f"USER MENTION:\n{clean_mention[:300]}\n\n"
                f"PUBLIC CONTEXT JSON:\n{json.dumps(context, ensure_ascii=False, default=str)[:2200]}\n\n"
                'Write the reply text only.'
            )
            txt, _, _ = gm.generate_text(
                prompt,
                system_instruction=_REPLY_SYSTEM_PROMPT,
                use_google_search=False,
                json_mode=False,
                max_tokens=180,
                temperature=0.3,
                timeout=15,
                max_total_s=20.0,
            )
            if txt and txt.strip():
                sanitized = xp._sanitize_tweet_text(txt.strip().strip('"'), max_len=275)
                if sanitized:
                    return sanitized
    except Exception as exc:
        print(f'[WARN] Gemini reply fallback triggered: {exc}')

    return xp._sanitize_tweet_text(_deterministic_reply(clean_mention, context), max_len=275)


def _update_last_id(state: Dict[str, Any], tid: str) -> None:
    prev = state.get('last_mention_id')
    try:
        if prev is None or int(tid) > int(str(prev)):
            state['last_mention_id'] = str(tid)
    except ValueError:
        state['last_mention_id'] = str(tid)


def process_mentions(
    *,
    date_str: str,
    state_path: Path = DEFAULT_STATE_PATH,
    dry_run: bool = False,
) -> int:
    """Poll mentions, reply to up to MAX_REPLIES_PER_RUN new conversations, and persist state."""
    state = load_state(state_path)
    my_uid = fetch_my_user_id(state)
    mentions = fetch_new_mentions(my_uid, since_id=state.get('last_mention_id'), max_results=10)
    if not mentions:
        print('[OK] No new X mentions to answer.')
        if not dry_run:
            save_state(state, state_path)
        return 0

    # Process oldest first so last_mention_id advances chronologically
    def _sort_key(m: Dict[str, Any]):
        try:
            return int(str(m.get('id') or '0'))
        except ValueError:
            return 0

    replied = 0
    for mention in sorted(mentions, key=_sort_key):
        tid = str(mention.get('id') or '')
        conv_id = str(mention.get('conversation_id') or tid)
        _update_last_id(state, tid)

        skip, reason = should_skip_mention(mention, my_uid, state)
        if skip:
            print(f'[SKIP] mention={tid} reason={reason}')
            continue
        if replied >= MAX_REPLIES_PER_RUN:
            print(f'[INFO] Reached MAX_REPLIES_PER_RUN={MAX_REPLIES_PER_RUN}, deferring mention={tid}.')
            continue

        mention_text = str(mention.get('text') or '')
        ctx = gather_public_context(mention_text, date_str)
        reply_text = draft_reply(mention_text, ctx)

        if dry_run:
            print(f'[DRY-RUN] reply_to={tid} ({len(reply_text)}/275 chars): {reply_text}')
            replied += 1
            continue

        res = xp.post_tweet_v2(reply_text, reply_to_id=tid)
        out_id = ((res.get('data') or {}).get('id')) if isinstance(res, dict) else None
        state.setdefault('replied_tweet_ids', []).append(tid)
        state.setdefault('replied_conversations', []).append(conv_id)
        replied += 1
        print(f'[OK] Replied to mention={tid} conv={conv_id} reply_id={out_id} chars={len(reply_text)}')

    if not dry_run:
        save_state(state, state_path)
    return replied


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description='PicklyPro X Mention & Comment AI Auto-Responder')
    parser.add_argument('--date', default=datetime.now(timezone.utc).strftime('%Y-%m-%d'))
    parser.add_argument('--state-path', default=str(DEFAULT_STATE_PATH))
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--test-mention', default='', help='Preview a drafted reply for sample text without calling X API.')
    args = parser.parse_args(argv)

    if args.test_mention:
        ctx = gather_public_context(args.test_mention, args.date)
        reply_text = draft_reply(args.test_mention, ctx)
        print(f'=== X MENTION REPLY PREVIEW ({len(reply_text)}/275 chars) ===')
        print(reply_text)
        return 0

    if not xp.is_configured():
        print('[INFO] X API credentials not configured yet; skipping mention check (exit 0).')
        return 0

    process_mentions(date_str=args.date, state_path=Path(args.state_path), dry_run=args.dry_run)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
