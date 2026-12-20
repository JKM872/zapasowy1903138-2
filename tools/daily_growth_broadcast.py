"""
PicklyPro Daily Growth Broadcaster
==================================
Automates three daily retention & acquisition channels using 100% paywall-safe
public data (``is_subscriber=False`` always, zero pending Grade A leaks):

1. Daily Free Pick Email Newsletter to active rows in ``public.newsletter_subscribers``
   (with RFC 8058 1-click ``List-Unsubscribe`` headers).
2. Public Telegram Broadcast to ``TELEGRAM_PUBLIC_CHANNEL_ID`` (falling back to
   ``TELEGRAM_CHAT_ID``).
3. Daily X / Reddit / Shorts Copy-Paste Pack emailed to ``EMAIL_RECIPIENT`` and
   saved to ``outputs/daily_social_pack.md`` (for GitHub Step Summary).
"""
from __future__ import annotations

import argparse
import html as _html
import json
import os
import smtplib
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from email.mime.image import MIMEImage
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

SITE_URL = 'https://picklypro.com'
DEFAULT_API_BASE = 'https://pickly-67e87ed00f70.herokuapp.com'
SOCIAL_PACK_PATH = ROOT / 'outputs' / 'daily_social_pack.md'
SHARE_CARDS_DIR = ROOT / 'outputs' / 'share_cards'


def _fmt_pct(val: Any, signed: bool = False) -> str:
    if val is None:
        return 'N/A'
    try:
        num = float(val)
    except (TypeError, ValueError):
        return 'N/A'
    sign = '+' if signed and num > 0 else ''
    return f'{sign}{num:.1f}%'


def _fmt_units(val: Any) -> str:
    if val is None:
        return 'N/A'
    try:
        num = float(val)
    except (TypeError, ValueError):
        return 'N/A'
    sign = '+' if num > 0 else ''
    return f'{sign}{num:.2f}u'


def _fmt_odds(val: Any) -> str:
    if val is None:
        return '-'
    try:
        return f'{float(val):.2f}'
    except (TypeError, ValueError):
        return '-'


def _is_safe_public_pending_pick(pick: Dict[str, Any]) -> bool:
    """Strictly verify a pending pick is unlocked and NOT Grade A."""
    if not isinstance(pick, dict):
        return False
    if pick.get('locked') or pick.get('vaultLocked'):
        return False
    grade = str(pick.get('grade') or '').strip().upper()
    if grade == 'A':
        return False
    res = pick.get('result')
    if isinstance(res, dict) and res.get('status'):
        return False
    return grade in ('B', 'C')


def collect_public_growth_snapshot(
    today_iso: str,
    *,
    remote: bool = True,
) -> Dict[str, Any]:
    """Load strictly paywall-safe public metrics, free B/C picks, and articles."""
    import articles_feed
    import top_feed
    import totals_feed

    top_data = top_feed.load_top(is_subscriber=False, remote=remote, free_preview=3)
    totals_data = totals_feed.load_totals(is_subscriber=False, free_preview=3)
    articles_data = articles_feed.load_articles(is_subscriber=False, limit=6)

    by_grade = top_data.get('byGrade') or {}
    grade_a_summary = ((by_grade.get('A') or {}).get('summary')) or {}
    grade_b_summary = ((by_grade.get('B') or {}).get('summary')) or {}

    recent_grade_a_winners: List[Dict[str, Any]] = []
    free_picks: List[Dict[str, Any]] = []
    locked_grade_a_today = 0

    for day in top_data.get('days') or []:
        day_date = str(day.get('date') or '')
        lbg = day.get('lockedByGrade') or {}
        if day_date >= today_iso:
            locked_grade_a_today += int(lbg.get('A') or 0)

        for p in day.get('picks') or []:
            if not isinstance(p, dict):
                continue
            res = p.get('result') or {}
            status = str(res.get('status') or '').lower()
            grade = str(p.get('grade') or '').strip().upper()

            if status == 'won' and grade == 'A' and len(recent_grade_a_winners) < 3:
                score_str = str(res.get('score') or '').strip()
                recent_grade_a_winners.append({
                    'date': day_date,
                    'sport': str(p.get('sport') or '').title(),
                    'match': str(p.get('match') or ''),
                    'pick': str(p.get('pick') or ''),
                    'odds': p.get('odds2') or p.get('odds'),
                    'score': score_str,
                })
                continue

            if len(free_picks) < 2 and _is_safe_public_pending_pick(p):
                match_name = str(p.get('match') or '').strip()
                pick_label = str(p.get('pick') or '').strip()
                if match_name and pick_label:
                    free_picks.append({
                        'date': day_date,
                        'sport': str(p.get('sport') or '').title(),
                        'league': str(p.get('league') or ''),
                        'match': match_name,
                        'pick': pick_label,
                        'odds': p.get('odds2') or p.get('odds'),
                        'grade': grade,
                        'source': 'Top Picks',
                        'url': f'{SITE_URL}/top',
                    })

    if len(free_picks) < 2:
        for day in totals_data.get('days') or []:
            day_date = str(day.get('date') or '')
            for p in day.get('picks') or []:
                if len(free_picks) >= 2:
                    break
                if not _is_safe_public_pending_pick(p):
                    continue
                home = str(p.get('home') or '').strip()
                away = str(p.get('away') or '').strip()
                market = str(p.get('market') or '').strip().lower()
                if market == 'btts':
                    continue
                side = str(p.get('side') or '').strip()
                line = p.get('line')
                if not (home and away and (side or market)):
                    continue
                if side and line is not None:
                    pick_label = f'{side.title()} {line}'.strip()
                elif side:
                    pick_label = side.title()
                else:
                    pretty_market = market.replace('_', ' ').title()
                    pick_label = f'{pretty_market} {line}'.strip() if line is not None else pretty_market
                free_picks.append({
                    'date': day_date,
                    'sport': str(p.get('sport') or '').title(),
                    'league': str(p.get('league') or ''),
                    'match': f'{home} vs {away}',
                    'pick': pick_label,
                    'odds': p.get('odds'),
                    'grade': str(p.get('grade') or '').strip().upper(),
                    'source': 'Lines & Totals',
                    'url': f'{SITE_URL}/totals',
                })

    if locked_grade_a_today == 0:
        for day in (top_data.get('days') or [])[:2]:
            locked_grade_a_today += int(((day.get('lockedByGrade') or {}).get('A')) or 0)

    articles: List[Dict[str, Any]] = []
    for art in (articles_data.get('articles') or [])[:2]:
        slug = str(art.get('slug') or '').strip()
        if not slug:
            continue
        articles.append({
            'slug': slug,
            'headline': str(art.get('headline') or f"{art.get('home', '')} vs {art.get('away', '')}").strip(),
            'league': str(art.get('league') or '').strip(),
            'home': str(art.get('home') or '').strip(),
            'away': str(art.get('away') or '').strip(),
            'url': f'{SITE_URL}/analysis/{slug}',
        })

    # Defensive assertion: never allow Grade A or locked items in free_picks
    safe_free_picks = [
        fp for fp in free_picks
        if str(fp.get('grade') or '').upper() != 'A' and not fp.get('locked')
    ]

    return {
        'date': today_iso,
        'gradeA': {
            'settled': int(grade_a_summary.get('settled') or 0),
            'hitRate': grade_a_summary.get('hitRate'),
            'roi': grade_a_summary.get('roi'),
            'profitUnits': grade_a_summary.get('profitUnits'),
            'avgOdds': grade_a_summary.get('avgOdds'),
        },
        'gradeB': {
            'settled': int(grade_b_summary.get('settled') or 0),
            'hitRate': grade_b_summary.get('hitRate'),
            'roi': grade_b_summary.get('roi'),
        },
        'recentGradeAWinners': recent_grade_a_winners,
        'freePicks': safe_free_picks[:2],
        'lockedGradeAToday': locked_grade_a_today,
        'articles': articles,
    }


def _sanitize_snapshot_for_public(snapshot: Dict[str, Any]) -> Dict[str, Any]:
    """Defensively strip any pending Grade A or locked picks before rendering."""
    clean = dict(snapshot)
    clean_free = []
    for fp in snapshot.get('freePicks') or []:
        if not isinstance(fp, dict):
            continue
        if fp.get('locked') or fp.get('vaultLocked'):
            continue
        if str(fp.get('grade') or '').strip().upper() == 'A':
            continue
        clean_free.append(fp)
    clean['freePicks'] = clean_free[:2]
    return clean


def build_newsletter_email(
    snapshot: Dict[str, Any],
    unsubscribe_url: str,
) -> Tuple[str, str, str]:
    """Return (subject, plain_text_body, html_body) for the Daily Free Pick email."""
    snap = _sanitize_snapshot_for_public(snapshot)
    date_str = str(snap.get('date') or '')
    ga = snap.get('gradeA') or {}
    free_picks = snap.get('freePicks') or []
    winners = snap.get('recentGradeAWinners') or []
    articles = snap.get('articles') or []
    locked_a = int(snap.get('lockedGradeAToday') or 0)

    roi_str = _fmt_pct(ga.get('roi'), signed=True)
    hit_str = _fmt_pct(ga.get('hitRate'))
    units_str = _fmt_units(ga.get('profitUnits'))
    settled_n = int(ga.get('settled') or 0)

    subject = (
        f'PicklyPro Morning Picks ({date_str}): '
        f'{len(free_picks)} Free Reads + Grade A {roi_str} ROI'
    )

    # Plain text version
    txt_lines = [
        f'PicklyPro Daily Free Pick Briefing ({date_str})',
        '',
        'AUDITED GRADE A PUBLIC RECORD',
        f'Hit Rate: {hit_str} | ROI: {roi_str} | Profit: {units_str} ({settled_n} settled picks)',
        f'Full public archive: {SITE_URL}/top',
        '',
    ]
    if winners:
        txt_lines.append('RECENT SETTLED GRADE A WINNERS')
        for w in winners:
            score_part = f" ({w['score']})" if w.get('score') else ''
            txt_lines.append(
                f"- [{w.get('date', '')}] {w.get('match', '')}: {w.get('pick', '')} @ {_fmt_odds(w.get('odds'))}{score_part}"
            )
        txt_lines.append('')

    txt_lines.append("TODAY'S UNLOCKED FREE PICKS (GRADE B/C)")
    if free_picks:
        for fp in free_picks:
            txt_lines.append(
                f"- [Grade {fp.get('grade', 'B')}] {fp.get('match', '')}: "
                f"{fp.get('pick', '')} @ {_fmt_odds(fp.get('odds'))} ({fp.get('sport', '')})"
            )
    else:
        txt_lines.append(f'- Fresh Grade B/C value reads are updating live on {SITE_URL}/top')
    txt_lines.append('')

    if articles:
        txt_lines.append("TODAY'S FREE MATCH PREVIEWS")
        for art in articles:
            txt_lines.append(f"- {art.get('headline', '')}: {art.get('url', '')}")
        txt_lines.append('')

    if locked_a > 0:
        txt_lines.append(
            f'GRADE A PRO BOARD: {locked_a} high-conviction Grade A selections are queued for PicklyPro Pass members today.'
        )
    else:
        txt_lines.append(
            'GRADE A PRO BOARD: Unlock pre-match Grade A selections, full 10-match Over/Under tables, and live Smart Money alerts.'
        )
    txt_lines.append(f'Unlock PicklyPro Pass ($6.99/wk): {SITE_URL}/pricing')
    txt_lines.append('')
    txt_lines.append('18+ statistical analytics only. PicklyPro is not a bookmaker.')
    txt_lines.append(f'Unsubscribe in 1 click: {unsubscribe_url}')
    text_body = '\n'.join(txt_lines)

    # HTML version
    esc = _html.escape
    winner_items_html = ''
    if winners:
        rows = []
        for w in winners:
            score_part = f" ({esc(str(w['score']))})" if w.get('score') else ''
            rows.append(
                f'<li style="margin:0 0 6px;color:#d4d4d8;font-size:13px;">'
                f'<strong>{esc(str(w.get("match", "")))}</strong>: '
                f'{esc(str(w.get("pick", "")))} @ {esc(_fmt_odds(w.get("odds")))}{score_part}</li>'
            )
        winner_items_html = (
            '<div style="margin:16px 0;padding:14px;border-radius:10px;background:#18181b;border:1px solid #27272a;">'
            '<p style="margin:0 0 8px;font-size:12px;font-weight:700;letter-spacing:0.04em;color:#34d399;text-transform:uppercase;">'
            'Recent Settled Grade A Winners</p>'
            f'<ul style="margin:0;padding-left:18px;">{"".join(rows)}</ul></div>'
        )

    if free_picks:
        fp_rows = []
        for fp in free_picks:
            fp_rows.append(
                f'<div style="margin:0 0 10px;padding:12px;border-radius:10px;background:#18181b;border:1px solid #27272a;">'
                f'<div style="font-size:11px;color:#34d399;font-weight:700;text-transform:uppercase;">'
                f'Grade {esc(str(fp.get("grade", "B")))} Free Read ({esc(str(fp.get("sport", "")))})</div>'
                f'<div style="margin-top:4px;font-size:15px;font-weight:700;color:#fafafa;">{esc(str(fp.get("match", "")))}</div>'
                f'<div style="margin-top:4px;font-size:13px;color:#d4d4d8;">Pick: <strong>{esc(str(fp.get("pick", "")))}</strong> @ <strong>{esc(_fmt_odds(fp.get("odds")))}</strong></div>'
                f'</div>'
            )
        free_picks_html = ''.join(fp_rows)
    else:
        free_picks_html = (
            f'<p style="margin:0 0 12px;font-size:13px;color:#a1a1aa;">Fresh Grade B/C reads are live now on '
            f'<a href="{SITE_URL}/top" style="color:#34d399;">PicklyPro Top Picks</a>.</p>'
        )

    articles_html = ''
    if articles:
        art_rows = []
        for art in articles:
            art_rows.append(
                f'<li style="margin:0 0 6px;font-size:13px;">'
                f'<a href="{esc(str(art.get("url", SITE_URL)))}" style="color:#34d399;text-decoration:none;font-weight:600;">'
                f'{esc(str(art.get("headline", "")))}</a></li>'
            )
        articles_html = (
            '<div style="margin:18px 0;">'
            '<h3 style="margin:0 0 8px;font-size:14px;color:#fafafa;">Today\'s Free Match Previews</h3>'
            f'<ul style="margin:0;padding-left:18px;">{"".join(art_rows)}</ul></div>'
        )

    teaser_text = (
        f'{locked_a} high-conviction Grade A selections are locked for PicklyPro Pass members today.'
        if locked_a > 0
        else 'Unlock pre-match Grade A selections, full 10-match Over/Under tables, and live Smart Money alerts.'
    )

    html_body = (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1"></head>'
        '<body style="margin:0;padding:24px 12px;background:#09090b;color:#f4f4f5;'
        'font-family:-apple-system,BlinkMacSystemFont,Segoe UI,Roboto,sans-serif;">'
        '<div style="max-width:560px;margin:0 auto;padding:24px;border-radius:14px;background:#111113;border:1px solid #27272a;">'
        '<p style="margin:0 0 6px;font-size:11px;font-weight:700;letter-spacing:0.06em;color:#34d399;text-transform:uppercase;">PicklyPro Daily Free Pick</p>'
        f'<h1 style="margin:0 0 14px;font-size:20px;line-height:1.3;color:#fafafa;">Morning Briefing for {esc(date_str)}</h1>'
        '<div style="padding:14px;border-radius:10px;background:#052e16;border:1px solid #065f46;margin-bottom:16px;">'
        '<div style="font-size:11px;font-weight:700;color:#6ee7b7;text-transform:uppercase;">Audited Grade A Public Record</div>'
        f'<div style="margin-top:6px;font-size:18px;font-weight:700;color:#ecfdf5;">{esc(hit_str)} Hit Rate, {esc(roi_str)} ROI, {esc(units_str)}</div>'
        f'<div style="margin-top:4px;font-size:12px;color:#a7f3d0;">{settled_n} settled picks verified publicly at '
        f'<a href="{SITE_URL}/top" style="color:#6ee7b7;">picklypro.com/top</a></div></div>'
        f'{winner_items_html}'
        '<h2 style="margin:18px 0 10px;font-size:15px;color:#fafafa;">Today\'s Unlocked Free Picks (Grade B/C)</h2>'
        f'{free_picks_html}'
        f'{articles_html}'
        '<div style="margin:20px 0;padding:16px;border-radius:10px;background:#18181b;border:1px solid #10b981;text-align:center;">'
        f'<p style="margin:0 0 12px;font-size:13px;color:#e4e4e7;">{esc(teaser_text)}</p>'
        f'<a href="{SITE_URL}/pricing" style="display:inline-block;padding:11px 20px;border-radius:8px;background:#10b981;color:#022c22;font-weight:700;font-size:13px;text-decoration:none;">'
        'Unlock Grade A Picks ($6.99/wk)</a></div>'
        '<p style="margin:18px 0 0;padding-top:14px;border-top:1px solid #27272a;font-size:11px;line-height:1.6;color:#71717a;">'
        'PicklyPro provides statistical sports analytics only and is not a bookmaker. 18+. '
        f'<a href="{esc(unsubscribe_url)}" style="color:#a1a1aa;">Unsubscribe in 1 click</a>.</p>'
        '</div></body></html>'
    )

    return subject, text_body, html_body


def build_telegram_broadcast(snapshot: Dict[str, Any]) -> str:
    """Return crisp HTML-formatted public Telegram broadcast message."""
    snap = _sanitize_snapshot_for_public(snapshot)
    esc = _html.escape
    date_str = esc(str(snap.get('date') or ''))
    ga = snap.get('gradeA') or {}
    free_picks = snap.get('freePicks') or []
    winners = snap.get('recentGradeAWinners') or []
    articles = snap.get('articles') or []
    locked_a = int(snap.get('lockedGradeAToday') or 0)

    lines = [
        f'<b>PicklyPro Morning Briefing ({date_str})</b>',
        '',
        '<b>Audited Grade A Record (Public Archive)</b>',
        f'Hit Rate: <b>{esc(_fmt_pct(ga.get("hitRate")))}</b> | '
        f'ROI: <b>{esc(_fmt_pct(ga.get("roi"), signed=True))}</b> | '
        f'Profit: <b>{esc(_fmt_units(ga.get("profitUnits")))}</b> ({int(ga.get("settled") or 0)} settled)',
    ]

    if winners:
        lines.append('')
        lines.append('<b>Recent Settled Grade A Winners</b>')
        for w in winners[:2]:
            score_part = f" ({esc(str(w['score']))})" if w.get('score') else ''
            lines.append(
                f'• {esc(str(w.get("match", "")))}: {esc(str(w.get("pick", "")))} '
                f'@ {esc(_fmt_odds(w.get("odds")))}{score_part}'
            )

    lines.append('')
    lines.append("<b>Today's Free Picks (Grade B/C)</b>")
    if free_picks:
        for fp in free_picks:
            lines.append(
                f'• [Grade {esc(str(fp.get("grade", "B")))}] {esc(str(fp.get("match", "")))}: '
                f'<b>{esc(str(fp.get("pick", "")))}</b> @ {esc(_fmt_odds(fp.get("odds")))}'
            )
    else:
        lines.append(f'• Live Grade B/C board: <a href="{SITE_URL}/top">picklypro.com/top</a>')

    if articles:
        lines.append('')
        lines.append('<b>Free Match Previews</b>')
        for art in articles[:2]:
            lines.append(
                f'• <a href="{esc(str(art.get("url", SITE_URL)))}">{esc(str(art.get("headline", "")))}</a>'
            )

    lines.append('')
    if locked_a > 0:
        lines.append(
            f'<b>Grade A Pro Board:</b> {locked_a} locked high-conviction selections queued today.'
        )
    lines.append(
        f'<a href="{SITE_URL}/top">Audit Public Record</a> | '
        f'<a href="{SITE_URL}/pricing">Unlock PicklyPro Pass ($6.99/wk)</a>'
    )
    lines.append('18+ statistical analytics only. Not a bookmaker.')
    return '\n'.join(lines)


def build_owner_social_pack(snapshot: Dict[str, Any]) -> Tuple[str, str]:
    """Return (subject, markdown_body) ready-to-copy X, Reddit, and Shorts pack."""
    snap = _sanitize_snapshot_for_public(snapshot)
    date_str = str(snap.get('date') or '')
    ga = snap.get('gradeA') or {}
    gb = snap.get('gradeB') or {}
    free_picks = snap.get('freePicks') or []
    winners = snap.get('recentGradeAWinners') or []
    articles = snap.get('articles') or []
    locked_a = int(snap.get('lockedGradeAToday') or 0)

    hit_str = _fmt_pct(ga.get('hitRate'))
    roi_str = _fmt_pct(ga.get('roi'), signed=True)
    units_str = _fmt_units(ga.get('profitUnits'))
    settled_n = int(ga.get('settled') or 0)
    gb_roi = _fmt_pct(gb.get('roi'), signed=True)

    lead_article = articles[0] if articles else None
    lead_free = free_picks[0] if free_picks else None
    lead_winner = winners[0] if winners else None

    subject = f'[PicklyPro Growth Pack] Ready-to-post X, Reddit & Shorts for {date_str}'

    x_post_1 = (
        f'Most sports tipsters delete losing picks. We timestamp every pick before kick-off and audit every result publicly.\n\n'
        f'PicklyPro Grade A record as of {date_str}:\n'
        f'- Hit rate: {hit_str}\n'
        f'- ROI: {roi_str} ({units_str} on {settled_n} settled picks)\n'
        f'- Grade B free tier comparison: {gb_roi} ROI\n\n'
        f'Verify every settled pick yourself: {SITE_URL}/top'
    )

    if lead_article:
        x_reply_2 = (
            f"Today's free full-data breakdown is live: {lead_article['headline']}\n"
            f"Read the pre-match stats and closing line context here: {lead_article['url']}\n"
            f"({locked_a} Grade A picks queued on the Pro board today.)"
        )
    else:
        x_reply_2 = (
            f"Browse today's free Grade B/C value reads and 10-match Over/Under tables: {SITE_URL}/totals\n"
            f"({locked_a} Grade A picks queued on the Pro board today.)"
        )

    reddit_lines = [
        f'Sharing a couple of free pre-match quantitative reads for {date_str} (timestamped against Pinnacle closing lines):',
        '',
    ]
    if free_picks:
        for fp in free_picks:
            reddit_lines.append(
                f"- **{fp['match']}** ({fp['sport']}): Grade {fp['grade']} lean on **{fp['pick']}** @ {_fmt_odds(fp['odds'])}"
            )
    else:
        reddit_lines.append(f'- Today\'s unlocked Grade B/C board is updating live at {SITE_URL}/top')
    if lead_article:
        reddit_lines.append('')
        reddit_lines.append(
            f"Full statistical preview for {lead_article['home']} vs {lead_article['away']}: {lead_article['url']}"
        )
    reddit_lines.append('')
    reddit_lines.append(
        f'For transparency, our higher-tier Grade A archive sits at {hit_str} hit rate and {roi_str} ROI across {settled_n} settled picks (public log at {SITE_URL}/top). Always shop lines and manage bankroll responsibly.'
    )
    reddit_post = '\n'.join(reddit_lines)

    winner_line = (
        f"Yesterday's settled Grade A archive included {lead_winner['match']} ({lead_winner['pick']} @ {_fmt_odds(lead_winner['odds'])})."
        if lead_winner
        else f'Our Grade A archive now tracks {settled_n} publicly settled picks.'
    )
    free_line = (
        f"Today's free Grade {lead_free['grade']} read is {lead_free['match']}, leaning {lead_free['pick']} around {_fmt_odds(lead_free['odds'])}."
        if lead_free
        else 'Today we published fresh free Grade B and C reads plus 10-match Over/Under tables.'
    )
    shorts_script = (
        f'[0-3s HOOK] Stop trusting sports picks with zero public proof.\n'
        f'[3-15s PROOF] PicklyPro timestamps every selection before kick-off and audits it publicly. Grade A is at {hit_str} hit rate and {roi_str} ROI across {settled_n} settled picks, up {units_str}. {winner_line}\n'
        f'[15-25s FREE READ] {free_line}\n'
        f'[25-30s CTA] Audit the full archive free at picklypro.com/top. 18+ analytics only.'
    )

    body = (
        f'# PicklyPro Daily Growth Copy-Paste Pack ({date_str})\n\n'
        '## 1. X / Twitter Thread (Post 1)\n\n'
        f'```text\n{x_post_1}\n```\n\n'
        '### X / Twitter Reply (Post 2)\n\n'
        f'```text\n{x_reply_2}\n```\n\n'
        '## 2. Reddit Comment (r/sportsbook / r/SoccerBetting)\n\n'
        f'```markdown\n{reddit_post}\n```\n\n'
        '## 3. 30-Second TikTok / YouTube Shorts / Reels Script\n\n'
        f'```text\n{shorts_script}\n```\n'
    )
    return subject, body


def fetch_active_subscribers(api_base: str = DEFAULT_API_BASE) -> List[Dict[str, Any]]:
    """Load active newsletter subscribers via Supabase service role or Heroku internal endpoint."""
    if (os.environ.get('SUPABASE_SERVICE_ROLE_KEY') or '').strip():
        try:
            from supabase_manager import SupabaseManager
            mgr = SupabaseManager()
            rows = mgr.list_active_newsletter_subscribers(limit=2000)
            if isinstance(rows, list):
                return rows
        except Exception as exc:
            print(f'[WARN] Direct Supabase subscriber fetch failed: {exc}')

    data_key = (os.environ.get('PICKLY_DATA_KEY') or '').strip()
    internal_key = (os.environ.get('PICKLY_INTERNAL_KEY') or '').strip()
    if not data_key and not internal_key:
        print('[INFO] No subscriber fetch key configured, skipping subscriber lookup.')
        return []

    url = f"{api_base.rstrip('/')}/api/internal/newsletter/subscribers"
    headers = {'User-Agent': 'PicklyPro-Growth/1.0'}
    if internal_key:
        headers['X-Pickly-Internal-Key'] = internal_key
    if data_key:
        headers['X-Pickly-Data-Key'] = data_key

    try:
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=10) as resp:
            payload = json.loads(resp.read().decode('utf-8'))
        subs = payload.get('subscribers') or []
        return subs if isinstance(subs, list) else []
    except Exception as exc:
        print(f'[WARN] Internal API subscriber fetch failed: {exc}')
        return []


def _smtp_host_for_sender(sender: str) -> str:
    domain = sender.split('@')[-1].lower() if '@' in sender else ''
    return {
        'outlook.com': 'smtp-mail.outlook.com',
        'hotmail.com': 'smtp-mail.outlook.com',
        'yahoo.com': 'smtp.mail.yahoo.com',
    }.get(domain, 'smtp.gmail.com')


def _get_email_sender() -> str:
    return (os.environ.get('EMAIL_SENDER') or os.environ.get('EMAIL_FROM') or '').strip()


def _get_email_recipient() -> str:
    return (os.environ.get('EMAIL_RECIPIENT') or os.environ.get('EMAIL_TO') or '').strip()


def send_newsletter_batch(
    snapshot: Dict[str, Any],
    subscribers: List[Dict[str, Any]],
    api_base: str = DEFAULT_API_BASE,
) -> int:
    """Send personalized Daily Free Pick email to each active subscriber."""
    try:
        import resend_mailer
    except Exception:
        resend_mailer = None
    if resend_mailer is not None and resend_mailer.is_configured() and subscribers:
        sent_r = 0
        for sub in subscribers:
            recipient = str(sub.get('email') or '').strip()
            token = str(sub.get('unsubscribe_token') or '').strip()
            if not recipient or '@' not in recipient:
                continue
            qs = urllib.parse.urlencode({'token': token})
            unsub_url = f"{api_base.rstrip('/')}/api/newsletter/unsubscribe?{qs}"
            subject, text_body, html_body = build_newsletter_email(snapshot, unsub_url)
            if resend_mailer.send_email(recipient, subject, html_body, text_body, headers={
                'List-Unsubscribe': f'<{unsub_url}>',
                'List-Unsubscribe-Post': 'List-Unsubscribe=One-Click',
            }):
                sent_r += 1
        return sent_r

    sender = (os.environ.get('NEWSLETTER_EMAIL_SENDER') or '').strip()
    password = (os.environ.get('NEWSLETTER_EMAIL_PASSWORD') or '').strip()
    if not sender or not password or not subscribers:
        if subscribers:
            print('[INFO] RESEND_API_KEY not configured; skipping public newsletter send (personal EMAIL_SENDER is never used for subscribers).')
        return 0

    host = _smtp_host_for_sender(sender)
    sent = 0
    with smtplib.SMTP(host, 587, timeout=20) as smtp:
        smtp.starttls()
        smtp.login(sender, password)
        for sub in subscribers:
            recipient = str(sub.get('email') or '').strip()
            token = str(sub.get('unsubscribe_token') or '').strip()
            if not recipient or '@' not in recipient:
                continue
            qs = urllib.parse.urlencode({'token': token})
            unsub_url = f"{api_base.rstrip('/')}/api/newsletter/unsubscribe?{qs}"
            subject, text_body, html_body = build_newsletter_email(snapshot, unsub_url)

            msg = MIMEMultipart('alternative')
            msg['Subject'] = subject
            msg['From'] = f'PicklyPro <{sender}>'
            msg['Reply-To'] = 'support@picklypro.com'
            msg['To'] = recipient
            msg['List-Unsubscribe'] = f'<{unsub_url}>'
            msg['List-Unsubscribe-Post'] = 'List-Unsubscribe=One-Click'
            msg.attach(MIMEText(text_body, 'plain', 'utf-8'))
            msg.attach(MIMEText(html_body, 'html', 'utf-8'))
            try:
                smtp.sendmail(sender, [recipient], msg.as_string())
                sent += 1
            except Exception as exc:
                print(f'[WARN] Failed sending newsletter to {recipient[:4]}***: {exc}')
    return sent


def _load_card_font(size: int, bold: bool = False):
    """Load a clean sans-serif TrueType font on Linux/Windows with safe fallback."""
    from PIL import ImageFont

    candidates = (
        [
            '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
            '/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf',
            'C:/Windows/Fonts/segoeui.ttf',
            'C:/Windows/Fonts/arialbd.ttf',
        ]
        if bold
        else [
            '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
            '/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf',
            'C:/Windows/Fonts/segoeui.ttf',
            'C:/Windows/Fonts/arial.ttf',
        ]
    )
    for fp in candidates:
        try:
            if os.path.isfile(fp):
                return ImageFont.truetype(fp, size)
        except OSError:
            continue
    return ImageFont.load_default()


def generate_share_cards(
    snapshot: Dict[str, Any],
    out_dir: Path = SHARE_CARDS_DIR,
) -> List[Path]:
    """Generate paywall-safe PNG share cards for X/Reddit (1200x675) and Shorts/Reels (1080x1920)."""
    try:
        from PIL import Image, ImageDraw
    except Exception as exc:
        print(f'[WARN] Pillow unavailable, skipping share card generation: {exc}')
        return []

    snap = _sanitize_snapshot_for_public(snapshot)
    ga = snap.get('gradeA') or {}
    free_picks = snap.get('freePicks') or []
    lead_free = free_picks[0] if free_picks else None
    date_str = str(snap.get('date') or '')

    roi_str = _fmt_pct(ga.get('roi'), signed=True)
    hit_str = _fmt_pct(ga.get('hitRate'))
    units_str = _fmt_units(ga.get('profitUnits'))
    settled_n = int(ga.get('settled') or 0)
    locked_a = int(snap.get('lockedGradeAToday') or 0)

    out_dir.mkdir(parents=True, exist_ok=True)
    created: List[Path] = []

    # 1. Landscape X / Reddit / Telegram card (1200x675)
    x_path = out_dir / 'daily_x_card.png'
    img = Image.new('RGB', (1200, 675), (9, 13, 18))
    draw = ImageDraw.Draw(img)
    draw.rectangle([(0, 0), (1200, 10)], fill=(16, 185, 129))
    draw.rounded_rectangle([(44, 42), (1156, 632)], radius=24, fill=(16, 22, 30), outline=(38, 52, 68), width=2)

    f_tag = _load_card_font(22, bold=True)
    f_title = _load_card_font(44, bold=True)
    f_metric = _load_card_font(56, bold=True)
    f_label = _load_card_font(20, bold=False)
    f_body = _load_card_font(26, bold=True)
    f_small = _load_card_font(20, bold=False)

    draw.text((84, 78), f'PICKLYPRO AUDITED RECORD  |  {date_str}', fill=(52, 211, 153), font=f_tag)
    draw.text((84, 120), 'Verified Grade A Public Track Record', fill=(248, 250, 252), font=f_title)

    # 3 metric tiles
    tiles = [
        ('GRADE A ROI', roi_str, (52, 211, 153)),
        ('HIT RATE', hit_str, (248, 250, 252)),
        ('FLAT PROFIT', f'{units_str} ({settled_n})', (52, 211, 153)),
    ]
    for idx, (lbl, val, col) in enumerate(tiles):
        x0 = 84 + idx * 352
        draw.rounded_rectangle([(x0, 204), (x0 + 332, 344)], radius=16, fill=(10, 18, 26), outline=(16, 185, 129), width=2)
        draw.text((x0 + 24, 224), lbl, fill=(148, 163, 184), font=f_label)
        draw.text((x0 + 24, 260), val, fill=col, font=f_metric if idx < 2 else _load_card_font(40, bold=True))

    # Free read strip
    draw.rounded_rectangle([(84, 378), (1116, 520)], radius=16, fill=(13, 30, 26), outline=(16, 185, 129), width=1)
    if lead_free:
        draw.text((112, 398), f"TODAY'S FREE GRADE {lead_free.get('grade', 'B')} READ ({lead_free.get('sport', '')})", fill=(110, 231, 183), font=f_label)
        match_line = f"{lead_free.get('match', '')}"[:54]
        pick_line = f"Pick: {lead_free.get('pick', '')} @ {_fmt_odds(lead_free.get('odds'))}"
        draw.text((112, 430), match_line, fill=(248, 250, 252), font=f_body)
        draw.text((112, 470), pick_line, fill=(52, 211, 153), font=f_body)
    else:
        draw.text((112, 404), 'PRE-MATCH TIMESTAMPED SPORTS ANALYTICS', fill=(110, 231, 183), font=f_label)
        draw.text((112, 444), f'{locked_a} Grade A selections queued today + free B/C board live now', fill=(248, 250, 252), font=f_body)

    draw.text((84, 558), 'Audit every settled pick free: picklypro.com/top', fill=(226, 232, 240), font=f_body)
    draw.text((84, 594), '18+ statistical analytics only. Not a bookmaker.', fill=(148, 163, 184), font=f_small)
    img.save(x_path, format='PNG', optimize=True)
    created.append(x_path)

    # 2. Vertical TikTok / Shorts / Reels card (1080x1920)
    story_path = out_dir / 'daily_story_card.png'
    simg = Image.new('RGB', (1080, 1920), (9, 13, 18))
    sdraw = ImageDraw.Draw(simg)
    sdraw.rectangle([(0, 0), (1080, 16)], fill=(16, 185, 129))
    sdraw.rounded_rectangle([(60, 120), (1020, 1800)], radius=36, fill=(16, 22, 30), outline=(38, 52, 68), width=3)

    fs_tag = _load_card_font(30, bold=True)
    fs_head = _load_card_font(62, bold=True)
    fs_big = _load_card_font(84, bold=True)
    fs_lbl = _load_card_font(28, bold=False)
    fs_body = _load_card_font(36, bold=True)

    sdraw.text((110, 185), f'PICKLYPRO  |  {date_str}', fill=(52, 211, 153), font=fs_tag)
    sdraw.text((110, 250), 'Audited Grade A\nPublic Record', fill=(248, 250, 252), font=fs_head)

    story_tiles = [
        ('VERIFIED ROI', roi_str, (52, 211, 153)),
        ('HIT RATE', hit_str, (248, 250, 252)),
        ('SETTLED PROFIT', f'{units_str} ({settled_n} picks)', (52, 211, 153)),
    ]
    for idx, (lbl, val, col) in enumerate(story_tiles):
        y0 = 460 + idx * 240
        sdraw.rounded_rectangle([(110, y0), (970, y0 + 205)], radius=24, fill=(10, 18, 26), outline=(16, 185, 129), width=2)
        sdraw.text((146, y0 + 28), lbl, fill=(148, 163, 184), font=fs_lbl)
        sdraw.text((146, y0 + 78), val, fill=col, font=fs_big if idx < 2 else _load_card_font(56, bold=True))

    sdraw.rounded_rectangle([(110, 1210), (970, 1500)], radius=24, fill=(13, 30, 26), outline=(16, 185, 129), width=2)
    if lead_free:
        sdraw.text((146, 1245), f"FREE GRADE {lead_free.get('grade', 'B')} READ TODAY", fill=(110, 231, 183), font=fs_lbl)
        sdraw.text((146, 1305), str(lead_free.get('match', ''))[:34], fill=(248, 250, 252), font=fs_body)
        sdraw.text((146, 1375), f"{lead_free.get('pick', '')} @ {_fmt_odds(lead_free.get('odds'))}", fill=(52, 211, 153), font=_load_card_font(44, bold=True))
    else:
        sdraw.text((146, 1265), 'LIVE PUBLIC ARCHIVE', fill=(110, 231, 183), font=fs_lbl)
        sdraw.text((146, 1335), f'{locked_a} Grade A picks queued today', fill=(248, 250, 252), font=fs_body)

    sdraw.text((110, 1590), 'Verify every pick free:', fill=(148, 163, 184), font=fs_lbl)
    sdraw.text((110, 1640), 'picklypro.com/top', fill=(52, 211, 153), font=_load_card_font(50, bold=True))
    sdraw.text((110, 1730), '18+ statistical analytics only. Not a bookmaker.', fill=(148, 163, 184), font=_load_card_font(24, bold=False))
    simg.save(story_path, format='PNG', optimize=True)
    created.append(story_path)

    return created


def send_owner_social_pack_email(
    snapshot: Dict[str, Any],
    card_paths: Optional[List[Path]] = None,
) -> bool:
    """Send daily X, Reddit, and Shorts copy-paste pack (with PNG share card) to EMAIL_RECIPIENT."""
    sender = _get_email_sender()
    password = (os.environ.get('EMAIL_PASSWORD') or '').strip()
    recipient = _get_email_recipient()
    if not sender or not password or not recipient:
        print('[INFO] Missing EMAIL_SENDER / EMAIL_PASSWORD / EMAIL_RECIPIENT, skipping social pack email.')
        return False

    recipients = [a.strip() for a in recipient.split(',') if a.strip()]
    if not recipients:
        print('[INFO] Missing valid recipient addresses in EMAIL_RECIPIENT, skipping social pack email.')
        return False

    subject, body = build_owner_social_pack(snapshot)
    host = _smtp_host_for_sender(sender)
    msg = MIMEMultipart('mixed')
    msg['Subject'] = subject
    msg['From'] = f'PicklyPro Growth <{sender}>'
    msg['To'] = ', '.join(recipients)
    msg.attach(MIMEText(body, 'plain', 'utf-8'))

    for cp in (card_paths or []):
        try:
            if cp.is_file() and cp.name == 'daily_x_card.png':
                img_part = MIMEImage(cp.read_bytes(), _subtype='png')
                img_part.add_header('Content-Disposition', 'attachment', filename=cp.name)
                msg.attach(img_part)
        except Exception as exc:
            print(f'[WARN] Could not attach share card {cp}: {exc}')

    with smtplib.SMTP(host, 587, timeout=20) as smtp:
        smtp.starttls()
        smtp.login(sender, password)
        smtp.sendmail(sender, recipients, msg.as_string())
    return True


def post_telegram_message(snapshot: Dict[str, Any]) -> bool:
    """Post daily public briefing to TELEGRAM_PUBLIC_CHANNEL_ID or TELEGRAM_CHAT_ID."""
    token = (os.environ.get('TELEGRAM_BOT_TOKEN') or '').strip()
    chat_id = (
        (os.environ.get('TELEGRAM_PUBLIC_CHANNEL_ID') or '').strip()
        or (os.environ.get('TELEGRAM_CHAT_ID') or '').strip()
    )
    if not token or not chat_id:
        print('[INFO] Missing TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID, skipping Telegram broadcast.')
        return False

    text = build_telegram_broadcast(snapshot)
    url = f'https://api.telegram.org/bot{token}/sendMessage'
    payload = json.dumps({
        'chat_id': chat_id,
        'text': text,
        'parse_mode': 'HTML',
        'disable_web_page_preview': True,
    }).encode('utf-8')
    req = urllib.request.Request(
        url,
        data=payload,
        headers={'Content-Type': 'application/json', 'User-Agent': 'PicklyPro-Growth/1.0'},
        method='POST',
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return 200 <= resp.status < 300


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description='PicklyPro Daily Growth Broadcaster')
    parser.add_argument('--send-newsletter', action='store_true')
    parser.add_argument('--post-telegram', action='store_true')
    parser.add_argument('--send-social-pack', action='store_true')
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--date', default=datetime.now(timezone.utc).strftime('%Y-%m-%d'))
    parser.add_argument('--api-base', default=os.environ.get('PICKLY_API_BASE', DEFAULT_API_BASE))
    args = parser.parse_args(argv)

    snapshot = collect_public_growth_snapshot(args.date, remote=True)
    _, pack_md = build_owner_social_pack(snapshot)
    SOCIAL_PACK_PATH.parent.mkdir(parents=True, exist_ok=True)
    SOCIAL_PACK_PATH.write_text(pack_md, encoding='utf-8')
    card_paths = generate_share_cards(snapshot)

    if args.dry_run:
        subj, txt, _ = build_newsletter_email(
            snapshot,
            f"{args.api_base.rstrip('/')}/api/newsletter/unsubscribe?token=dry-run-preview-token",
        )
        tg = build_telegram_broadcast(snapshot)
        print('=== DRY RUN: NEWSLETTER SUBJECT ===')
        print(subj)
        print('\n=== DRY RUN: NEWSLETTER TEXT ===')
        print(txt)
        print('\n=== DRY RUN: TELEGRAM ===')
        print(tg)
        print(f'\n=== DRY RUN: SOCIAL PACK WRITTEN TO {SOCIAL_PACK_PATH} ===')
        print(f'=== DRY RUN: SHARE CARDS GENERATED: {[str(p) for p in card_paths]} ===')
        return 0

    if args.send_newsletter:
        subs = fetch_active_subscribers(api_base=args.api_base)
        sent = send_newsletter_batch(snapshot, subs, api_base=args.api_base)
        print(f'[OK] Newsletter sent to {sent}/{len(subs)} active subscribers.')

    if args.post_telegram:
        ok_tg = post_telegram_message(snapshot)
        print(f'[OK] Telegram broadcast sent={ok_tg}')

    if args.send_social_pack:
        ok_sp = send_owner_social_pack_email(snapshot, card_paths=card_paths)
        print(f'[OK] Owner social pack email sent={ok_sp}')
        if not ok_sp:
            print('[ERROR] Owner social pack email failed to send.')
            return 1

    return 0


if __name__ == '__main__':
    raise SystemExit(main())
