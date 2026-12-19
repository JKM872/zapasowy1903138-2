"""PicklyPro transactional mailer via Resend (sends as hello@picklypro.com).

Configured with env vars:
- RESEND_API_KEY   (required to send)
- MAIL_FROM        (default: "PicklyPro <hello@picklypro.com>")
- MAIL_REPLY_TO    (default: "support@picklypro.com")
"""
from __future__ import annotations

import json
import logging
import os
import urllib.error
import urllib.request
from typing import Dict, Optional

logger = logging.getLogger(__name__)

RESEND_URL = 'https://api.resend.com/emails'
DEFAULT_FROM = 'PicklyPro <hello@picklypro.com>'
DEFAULT_REPLY_TO = 'support@picklypro.com'
SITE_URL = 'https://picklypro.com'


def is_configured() -> bool:
    return bool((os.environ.get('RESEND_API_KEY') or '').strip())


def send_email(
    to: str,
    subject: str,
    html: str,
    text: str,
    headers: Optional[Dict[str, str]] = None,
) -> bool:
    """Send one email through Resend. Returns True on HTTP 2xx."""
    api_key = (os.environ.get('RESEND_API_KEY') or '').strip()
    if not api_key or not to:
        return False
    payload = {
        'from': (os.environ.get('MAIL_FROM') or DEFAULT_FROM).strip(),
        'to': [to],
        'reply_to': (os.environ.get('MAIL_REPLY_TO') or DEFAULT_REPLY_TO).strip(),
        'subject': subject,
        'html': html,
        'text': text,
    }
    if headers:
        payload['headers'] = headers
    req = urllib.request.Request(
        RESEND_URL,
        data=json.dumps(payload).encode('utf-8'),
        headers={
            'Authorization': f'Bearer {api_key}',
            'Content-Type': 'application/json',
            'User-Agent': 'PicklyPro-Mailer/1.0',
        },
        method='POST',
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return 200 <= resp.status < 300
    except urllib.error.HTTPError as exc:
        logger.warning('Resend send failed HTTP %s: %s', exc.code, exc.read()[:300])
    except Exception as exc:
        logger.warning('Resend send failed: %s', exc)
    return False


def build_welcome_email(unsubscribe_url: str) -> tuple[str, str, str]:
    """Return (subject, text, html) for the instant newsletter welcome email."""
    subject = 'Welcome to PicklyPro: your Daily Free Pick starts tomorrow'
    text = (
        'Welcome to PicklyPro!\n\n'
        'Every morning you will get one free statistical read (Grade B/C), our audited Grade A '
        'record, and the newest match analysis.\n\n'
        f'Today: browse the free board at {SITE_URL}/top and the public results archive.\n'
        f'Holiday offer: code HOLIDAY50 gives 50% off your first PicklyPro Pass period: {SITE_URL}/pricing\n\n'
        'PicklyPro provides statistical analysis, not guarantees. 18+. Bet only what you can afford to lose.\n'
        f'Unsubscribe in one click: {unsubscribe_url}\n'
    )
    html = (
        '<!doctype html><html><body style="margin:0;background:#09090b;font-family:-apple-system,Segoe UI,Roboto,sans-serif;">'
        '<div style="max-width:560px;margin:0 auto;padding:28px 18px;color:#e4e4e7;">'
        '<p style="margin:0 0 6px;color:#34d399;font-weight:700;letter-spacing:.04em;font-size:12px;">PICKLYPRO</p>'
        '<h1 style="margin:0 0 14px;font-size:22px;color:#fafafa;">Welcome aboard</h1>'
        '<p style="font-size:15px;line-height:1.6;margin:0 0 14px;">Every morning you will get one free statistical read '
        '(Grade B/C), our audited Grade A record, and the newest match analysis.</p>'
        f'<p style="margin:22px 0;"><a href="{SITE_URL}/top" style="background:#10b981;color:#022c22;padding:12px 18px;'
        'border-radius:8px;font-weight:700;text-decoration:none;">Open today\'s free board</a></p>'
        '<div style="border:1px solid #f59e0b55;background:#f59e0b14;border-radius:10px;padding:14px;margin:0 0 18px;">'
        '<p style="margin:0;font-size:14px;">Holiday offer: code <b style="color:#fbbf24;">HOLIDAY50</b> gives 50% off '
        f'your first PicklyPro Pass period. <a href="{SITE_URL}/pricing" style="color:#fbbf24;">See plans</a></p></div>'
        '<p style="font-size:12px;color:#71717a;line-height:1.5;">PicklyPro provides statistical analysis, not guarantees. '
        'Past results do not predict future results. 18+. Bet only what you can afford to lose.<br>'
        f'<a href="{unsubscribe_url}" style="color:#71717a;">Unsubscribe</a></p>'
        '</div></body></html>'
    )
    return subject, text, html
