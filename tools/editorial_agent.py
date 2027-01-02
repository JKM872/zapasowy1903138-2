"""
Pickly AI Editorial Agent (Gemini 4 + Decision 1 Manager + Nano Banana 2.1)
===========================================================================
Autonomous sports newsroom pipeline designed for GitHub Actions:
  1. Gathers every signal Pickly tracks: Lines & Totals coverage tables, TOP
     value picks, Dropping Odds, RotoWire/Transfermarkt/CBS lineups & injuries,
     H2H/recent form, and statistical predictions.
  2. Uses **Gemini Decision 1** (``gemini-decision-1``) as Managing Editor to
     select the highest-conviction, highest-interest stories of the day and
     rate each pick's approval probability & trap risk.
  3. Writes sharp, grounded journalistic previews using **Gemini 4 Neon /
     Hydrogen** with live **Google Search Grounding** (press conferences, late
     team news, table context).
  4. Enforces a strict **zero-em-dash / zero-en-dash** & anti-AI-cliché
     sanitizer on every single output field, then runs a **Gemini Decision 1**
     factual & tone QA gate before publishing.
  5. Generates 100% copyright-safe 16:9 editorial cover artwork via
     **Gemini Nano Banana 2.1** (``gemini-nano-banana-2.1``), with a crisp
     Pillow 1200x630 Pickly Matchday Card fallback.
  6. Persists ``outputs/articles.json`` + ``outputs/articles_covers/<slug>.jpg``
     and optionally posts concise teasers to Telegram linking strictly back to
     ``https://picklypro.com/analysis?article=<slug>``.

Usage:
    python tools/editorial_agent.py --limit 6
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import io
import json
import os
import re
import sys
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import gemini_manager as gm  # noqa: E402
from tools import pro_vault  # noqa: E402
from tools.team_names import fold  # noqa: E402
import team_logo_resolver as tlr  # noqa: E402

ARTICLES_PATH = ROOT / 'outputs' / 'articles.json'
ARTICLES_VAULT_PATH = ROOT / 'outputs' / 'vault' / 'articles.enc'
COVERS_DIR = ROOT / 'outputs' / 'articles_covers'
TOTALS_PATH = ROOT / 'outputs' / 'totals_btts.json'
TOTALS_VAULT_PATH = ROOT / 'outputs' / 'vault' / 'totals_btts.enc'
DROPPING_PATH = ROOT / 'outputs' / 'dropping_odds.json'
LINEUPS_PATH = ROOT / 'outputs' / 'lineups_latest.json'
RESULTS_DIR = ROOT / 'results'
SITE_URL = (os.getenv('FRONTEND_URL', '') or 'https://picklypro.com').rstrip('/')
MAX_STORED_ARTICLES = 750

_CLUB_AFFIXES = frozenset({
    'fc', 'cf', 'sc', 'ac', 'afc', 'fk', 'sk', 'nk', 'bk', 'cd', 'sd', 'ud',
    'sv', 'tsv', 'vfb', 'vfl', 'rc', 'rcd', 'ssc', 'ca', 'cs', 'as', 'us',
})


def _dedup_team_key(name: Any, sport: str) -> str:
    folded = fold(name, sport)
    if not folded or sport in ('tennis', 'table_tennis'):
        return folded
    tokens = folded.split()
    cleaned = [t for t in tokens if t not in _CLUB_AFFIXES]
    return ' '.join(cleaned) if cleaned else folded


def _match_dedup_key(item: Dict[str, Any]) -> Tuple[str, str, str, str]:
    sport = str(item.get('sport') or '').lower()
    return (
        str(item.get('date') or '')[:10],
        sport,
        _dedup_team_key(item.get('home') or '', sport),
        _dedup_team_key(item.get('away') or '', sport),
    )

# Free, 0-AI-token public sports RSS feeds for real breaking news & injury headlines
_SPORTS_RSS_FEEDS: Dict[str, List[Tuple[str, str]]] = {
    'football': [
        ('BBC Sport', 'https://feeds.bbci.co.uk/sport/football/rss.xml'),
        ('ESPN Soccer', 'https://www.espn.com/espn/rss/soccer/news'),
        ('Sky Sports', 'https://www.skysports.com/rss/12040'),
    ],
    'basketball': [
        ('ESPN NBA', 'https://www.espn.com/espn/rss/nba/news'),
    ],
    'hockey': [
        ('ESPN NHL', 'https://www.espn.com/espn/rss/nhl/news'),
    ],
    'tennis': [
        ('BBC Tennis', 'https://feeds.bbci.co.uk/sport/tennis/rss.xml'),
        ('ESPN Tennis', 'https://www.espn.com/espn/rss/tennis/news'),
    ],
    'baseball': [
        ('ESPN MLB', 'https://www.espn.com/espn/rss/mlb/news'),
    ],
}

_SPORT_PALETTE: Dict[str, Tuple[Tuple[int, int, int], Tuple[int, int, int], Tuple[int, int, int]]] = {
    'football':   ((12, 32, 26), (16, 185, 129), (236, 253, 245)),
    'basketball': ((38, 22, 16), (249, 115, 22), (255, 247, 237)),
    'hockey':     ((14, 27, 46), (56, 189, 248), (240, 249, 255)),
    'tennis':     ((30, 34, 14), (163, 230, 53), (247, 254, 231)),
    'volleyball': ((26, 20, 46), (168, 85, 247), (250, 245, 255)),
    'handball':   ((38, 18, 28), (244, 63, 94),  (255, 241, 242)),
    'baseball':   ((18, 28, 42), (96, 165, 250), (239, 246, 255)),
}

_SPORT_ARENA_PROMPT: Dict[str, str] = {
    'football': 'packed European football stadium under dramatic evening floodlights, wet emerald pitch, atmospheric mist, shallow depth of field',
    'basketball': 'modern indoor basketball arena with gleaming hardwood court, dramatic overhead spotlight beams, dark crowd bokeh',
    'hockey': 'professional ice hockey arena with crisp reflections on freshly resurfaced ice, dramatic blue and white stadium lighting',
    'tennis': 'championship tennis stadium court at golden hour sunset, crisp court lines, dramatic long shadows, cinematic lens flare',
    'volleyball': 'elite indoor volleyball arena, dramatic spotlight over the net and polished court, energetic dark arena atmosphere',
    'handball': 'European indoor handball arena with vivid blue court floor, intense overhead sports lighting, dramatic bokeh',
    'baseball': 'modern baseball ballpark at twilight under bright stadium towers, lush infield grass and warm sunset sky',
}

# ---------------------------------------------------------------------------
# Strict Zero-Em-Dash & Anti-AI-Slop Sanitizer
# ---------------------------------------------------------------------------

_CLICHE_PATTERNS = [
    re.compile(r'\bin today\'?s (?:exciting |thrilling )?(?:clash|matchup|encounter|article),?\s*', re.IGNORECASE),
    re.compile(r'\bit(?:\'s| is) worth noting that\s*', re.IGNORECASE),
    re.compile(r'\bin conclusion,?\s*', re.IGNORECASE),
    re.compile(r'\bdelve(?:s|d)? into\b', re.IGNORECASE),
    re.compile(r'\btapestry of\b', re.IGNORECASE),
]


def sanitize_editorial_text(text: Any) -> str:
    """Enforce zero em-dashes, zero en-dashes, and clean journalistic punctuation."""
    if not isinstance(text, str):
        return ''
    s = text.strip()
    if not s:
        return ''
    # 1. Numeric/score ranges with en/em dash -> ASCII hyphen (e.g. 2–1 -> 2-1)
    s = re.sub(r'(\d)\s*[\u2013\u2014\u2015]\s*(\d)', r'\1-\2', s)
    # 2. Spaced em-dash / en-dash / double-hyphen used as clause break -> comma
    s = re.sub(r'\s+[\u2013\u2014\u2015]\s+', ', ', s)
    s = re.sub(r'\s+--\s+', ', ', s)
    # 3. Unspaced em-dash / en-dash between words -> ", " or "-"
    s = re.sub(r'[\u2014\u2015]', ', ', s)
    s = re.sub(r'[\u2013]', '-', s)
    # 4. Clean double punctuation artifacts
    s = re.sub(r',\s*,+', ',', s)
    s = re.sub(r'\s+([,.;:!?])', r'\1', s)
    s = re.sub(r'[ \t]{2,}', ' ', s)
    for pat in _CLICHE_PATTERNS:
        s = pat.sub('', s)
    # Re-capitalize sentence start if a leading cliché was stripped
    if s and s[0].islower() and text.strip()[:1].isupper():
        s = s[0].upper() + s[1:]
    return s.strip()


def sanitize_article_obj(obj: Any) -> Any:
    """Recursively sanitize every string field inside an article dictionary."""
    if isinstance(obj, str):
        return sanitize_editorial_text(obj)
    if isinstance(obj, list):
        return [sanitize_article_obj(x) for x in obj]
    if isinstance(obj, dict):
        return {k: (v if k in ('slug', 'coverUrl', 'coverPath', 'date', 'publishedAt', 'id') else sanitize_article_obj(v))
                for k, v in obj.items()}
    return obj


def slugify(text: str) -> str:
    norm = unicodedata.normalize('NFKD', text or '').encode('ascii', 'ignore').decode('ascii')
    s = re.sub(r'[^a-zA-Z0-9]+', '-', norm.lower()).strip('-')
    return re.sub(r'-{2,}', '-', s)[:84] or 'match-preview'


# ---------------------------------------------------------------------------
# Multi-source Match Dossier Collector
# ---------------------------------------------------------------------------

def _load_json(path: Path) -> Any:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding='utf-8-sig'))
    except Exception:
        return None


def _load_lineups_map() -> Dict[Tuple[str, str], List[Dict[str, Any]]]:
    """Index RotoWire/Transfermarkt/CBS/SportsGambler records strictly by (sport, folded_team)."""
    raw = _load_json(LINEUPS_PATH) or {}
    out: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
    by_sport = raw.get('bySport')
    if isinstance(by_sport, dict) and by_sport:
        for sp_raw, teams in by_sport.items():
            sp = str(sp_raw or '').lower()
            if not sp or not isinstance(teams, dict):
                continue
            for tname, rows in teams.items():
                if not isinstance(rows, list):
                    continue
                fk = fold(tname, sp)
                if fk:
                    out.setdefault((sp, fk), []).extend(rows[:8])
        return out
    for _src, bucket in (raw.get('sources') or {}).items():
        if not isinstance(bucket, dict):
            continue
        sp = str(bucket.get('sport') or '').lower()
        teams = bucket.get('teams') or {}
        if sp and isinstance(teams, dict):
            for tname, rows in teams.items():
                if not isinstance(rows, list):
                    continue
                fk = fold(tname, sp)
                if fk:
                    out.setdefault((sp, fk), []).extend(rows[:8])
    return out


def _load_dropping_map(target_date: Optional[str] = None) -> Dict[Tuple[str, str, str], Dict[str, Any]]:
    """Load real OddsSafari dropping odds via dropping_odds_feed (plus legacy fallback)."""
    out: Dict[Tuple[str, str, str], Dict[str, Any]] = {}
    try:
        import dropping_odds_feed as dof
        feed = dof.load_dropping_odds(date=target_date)
        for ev in feed.get('events') or []:
            if not isinstance(ev, dict):
                continue
            sp = str(ev.get('sport') or 'football').lower()
            h = fold(ev.get('homeTeam') or '', sp)
            a = fold(ev.get('awayTeam') or '', sp)
            if h and a:
                prev = out.get((sp, h, a))
                if not prev or abs(float(ev.get('dropPct') or 0)) > abs(float(prev.get('dropPct') or 0)):
                    out[(sp, h, a)] = ev
    except Exception:
        pass
    if not out:
        raw = _load_json(DROPPING_PATH) or {}
        for ev in raw.get('events') or raw.get('matches') or []:
            if not isinstance(ev, dict):
                continue
            sp = str(ev.get('sport') or 'football').lower()
            h = fold(ev.get('homeTeam') or ev.get('home') or '', sp)
            a = fold(ev.get('awayTeam') or ev.get('away') or '', sp)
            if h and a:
                out[(sp, h, a)] = ev
    return out


def _load_availability_map(day_str: str) -> Dict[Tuple[str, str, str], Dict[str, Any]]:
    """Load confirmed lineups & star-absence flags from results/availability_<day>.json."""
    out: Dict[Tuple[str, str, str], Dict[str, Any]] = {}
    raw = _load_json(RESULTS_DIR / f'availability_{day_str}.json')
    if not isinstance(raw, dict):
        return out
    for k, rec in raw.items():
        if not isinstance(rec, dict):
            continue
        parts = str(k).split('|')
        if len(parts) == 3:
            sp = parts[0].lower()
            out[(sp, fold(parts[1], sp), fold(parts[2], sp))] = rec
    return out


def _fetch_free_rss_news(sports_needed: List[str]) -> Dict[str, List[Dict[str, str]]]:
    """Fetch fresh breaking-news headlines from public RSS feeds (0 AI tokens, ~2s total)."""
    import xml.etree.ElementTree as ET
    import requests as _req

    out: Dict[str, List[Dict[str, str]]] = {}
    for sp in sorted(set(sports_needed)):
        feeds = _SPORTS_RSS_FEEDS.get(sp) or []
        items: List[Dict[str, str]] = []
        for src_name, url in feeds:
            try:
                r = _req.get(url, timeout=4, headers={'User-Agent': 'PicklyNewsDesk/1.0'})
                if r.status_code != 200 or not r.text:
                    continue
                root = ET.fromstring(r.content)
                for el in root.findall('.//item')[:20]:
                    title = (el.findtext('title') or '').strip()
                    desc = re.sub(r'<[^>]+>', ' ', (el.findtext('description') or '')).strip()
                    if title:
                        items.append({
                            'source': src_name,
                            'title': title[:160],
                            'snippet': re.sub(r'\s+', ' ', desc)[:220],
                        })
            except Exception:
                continue
        if items:
            out[sp] = items
    return out


def _match_rss_snippets(sport: str, home: str, away: str, rss_by_sport: Dict[str, List[Dict[str, str]]]) -> List[Dict[str, str]]:
    """Return up to 3 RSS headlines mentioning either team in *home* vs *away*."""
    pool = rss_by_sport.get(sport) or []
    if not pool:
        return []
    tokens = []
    for team in (home, away):
        clean = re.sub(r'\b(fc|cf|sc|ac|as|bk|hc|hk|sk|fk|utd|united|city|real|club|de|la|el|the)\b', '', team.lower())
        parts = [p for p in re.findall(r'[a-z0-9]{4,}', clean)]
        if parts:
            # Prefer full distinctive team word (e.g. "arsenal", "lakers", "nuggets")
            tokens.append(max(parts, key=len))
    if not tokens:
        return []
    hits: List[Dict[str, str]] = []
    for item in pool:
        hay = (item['title'] + ' ' + item['snippet']).lower()
        if any(re.search(r'\b' + re.escape(tok) + r'\b', hay) for tok in tokens):
            hits.append(item)
            if len(hits) >= 3:
                break
    return hits


def _latest_top_picks(target_date: Optional[str] = None) -> List[Dict[str, Any]]:
    """Load TOP picks — decrypts Pro Vault first so Grade A stories are always visible to the editor."""
    days_seen = sorted(
        {
            Path(fp).stem[4:]
            for fp in glob.glob(str(RESULTS_DIR / 'top_*.json'))
            if len(Path(fp).stem) == 14
        }
        | {
            Path(fp).stem[4:]
            for fp in glob.glob(str(RESULTS_DIR / 'vault' / 'top_*.enc'))
            if len(Path(fp).stem) == 14
        },
        reverse=True,
    )
    for d_str in days_seen[:3]:
        if target_date and d_str < target_date:
            continue
        dec = pro_vault.read_vault(RESULTS_DIR / 'vault' / f'top_{d_str}.enc')
        if isinstance(dec, list) and dec:
            return [dict(r, date=r.get('date') or d_str) for r in dec if isinstance(r, dict)]
        raw = _load_json(RESULTS_DIR / f'top_{d_str}.json')
        if isinstance(raw, list) and raw:
            usable = [dict(r, date=r.get('date') or d_str) for r in raw if isinstance(r, dict) and not r.get('vaultLocked')]
            if usable:
                return usable
    return []


def _load_daily_scraped_matches(min_date: str) -> List[Dict[str, Any]]:
    """Load rich daily scraped matches (Forebet + LiveSport + Fan Vote + H2H + Form) for upcoming dates."""
    out: List[Dict[str, Any]] = []
    files = sorted(glob.glob(str(RESULTS_DIR / 'matches_*.json')), reverse=True)
    seen_files = 0
    for fp in files:
        bn = Path(fp).name
        m = re.match(r'matches_(\d{4}-\d{2}-\d{2})_([a-z_]+?)(?:_forebet|_away)?\.json$', bn)
        if not m:
            continue
        d_str, sp = m.group(1), m.group(2)
        if d_str < min_date:
            continue
        seen_files += 1
        if seen_files > 18:
            break
        raw = _load_json(Path(fp))
        rows = raw.get('matches') if isinstance(raw, dict) else (raw if isinstance(raw, list) else [])
        for row in rows or []:
            if not isinstance(row, dict):
                continue
            home = str(row.get('home_team') or row.get('homeTeam') or '').strip()
            away = str(row.get('away_team') or row.get('awayTeam') or '').strip()
            if not home or not away:
                continue
            # Keep only matches with meaningful analytical signals (odds + form/forebet/fanvote)
            odds = row.get('odds') if isinstance(row.get('odds'), dict) else {}
            h_odd = row.get('home_odds') or odds.get('home')
            a_odd = row.get('away_odds') or odds.get('away')
            if not h_odd and not a_odd:
                continue
            out.append({
                'date': d_str,
                'sport': sp,
                'time': str(row.get('match_time') or row.get('time') or ''),
                'league': str(row.get('league') or sp.title()),
                'home': home,
                'away': away,
                'homeOdds': h_odd,
                'drawOdds': row.get('draw_odds') or odds.get('draw'),
                'awayOdds': a_odd,
                'grade': str(row.get('prediction_grade') or row.get('predictionGrade') or 'C').upper() or 'C',
                'forebet': {
                    'prediction': row.get('forebet_prediction'),
                    'probability': row.get('forebet_probability'),
                    'exactScore': row.get('forebet_exact_score'),
                    'avgGoals': row.get('forebet_avg_goals'),
                } if row.get('forebet_prediction') else None,
                'fanVote': {
                    'home': row.get('sofascore_home_win_prob'),
                    'draw': row.get('sofascore_draw_prob'),
                    'away': row.get('sofascore_away_win_prob'),
                    'votes': row.get('sofascore_total_votes'),
                } if row.get('sofascore_home_win_prob') else None,
                'homeForm': row.get('home_form') or row.get('homeForm') or [],
                'awayForm': row.get('away_form') or row.get('awayForm') or [],
                'h2hSummary': row.get('h2h_summary') or row.get('h2h') or None,
                'qualifies': bool(row.get('qualifies')),
            })
    return out


def collect_story_candidates(
    target_date: Optional[str] = None,
    *,
    include_past: bool = False,
    fetch_rss: bool = True,
) -> List[Dict[str, Any]]:
    """Fuse all 6 Pickly sources (Totals, TOP, Daily Matches, Dropping Odds, Lineups/Availability, Free RSS)."""
    today_utc = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    min_date = target_date or ('' if include_past else today_utc)

    lineups_map = _load_lineups_map()
    dropping_map = _load_dropping_map(target_date=target_date)
    avail_map = _load_availability_map(target_date or today_utc)
    dossiers: Dict[Tuple[str, str, str], Dict[str, Any]] = {}

    # 1. Lines & Totals (reads decrypted Pro Vault first when PICKLY_DATA_KEY is active)
    totals_raw = pro_vault.read_vault(TOTALS_VAULT_PATH) or _load_json(TOTALS_PATH) or {}
    for day_block in (totals_raw.get('days') or [])[:3]:
        day_str = str(day_block.get('date') or '')[:10]
        if min_date and day_str and day_str < min_date:
            continue
        for p in day_block.get('picks') or []:
            if p.get('result') is not None or p.get('vaultLocked'):
                continue  # focus editorial previews on upcoming unredacted fixtures
            sp = str(p.get('sport') or 'football').lower()
            home = str(p.get('home') or '').strip()
            away = str(p.get('away') or '').strip()
            if not home or not away:
                continue
            key = (sp, fold(home, sp), fold(away, sp))
            st = p.get('stats') or {}
            cov = st.get('coverage') or {}
            entry = {
                'date': day_str or today_utc,
                'time': p.get('time') or '',
                'sport': sp,
                'league': p.get('league') or sp.title(),
                'home': home,
                'away': away,
                'grade': p.get('grade') or 'B',
                'market': p.get('market') or 'over_under',
                'pickLabel': p.get('pickLabel') or f"{p.get('side', '')} {p.get('line', '')}".strip(),
                'line': p.get('line'),
                'side': p.get('side'),
                'odds': p.get('odds'),
                'bookmaker': p.get('bookmaker') or 'pinnacle',
                'edgePct': p.get('edgePct'),
                'evPct': p.get('evPct'),
                'modelProbPct': p.get('modelProbPct'),
                'impliedPct': p.get('impliedPct'),
                'expectedTotal': p.get('expectedTotal'),
                'coverage': cov,
                'homeRecent': (st.get('homeRecent') or [])[:5],
                'awayRecent': (st.get('awayRecent') or [])[:5],
                'h2hRecent': (st.get('h2hRecent') or [])[:5],
                'forebet': p.get('forebet'),
                'forebetAgrees': p.get('forebetAgrees'),
                'h2hAgrees': p.get('h2hAgrees'),
                'reasons': p.get('reasons') or [],
                'sourceFeed': 'totals',
            }
            prev = dossiers.get(key)
            if not prev or (
                (0 if entry['grade'] == 'A' else (1 if entry['grade'] == 'B' else 2), -(float(entry.get('edgePct') or 0)))
                < (0 if prev['grade'] == 'A' else (1 if prev['grade'] == 'B' else 2), -(float(prev.get('edgePct') or 0)))
            ):
                dossiers[key] = entry

    # 2. Enrich or add from TOP picks (vault-aware)
    for tp in _latest_top_picks(target_date=min_date or None):
        if not isinstance(tp, dict):
            continue
        sp = str(tp.get('sport') or 'football').lower()
        match_lbl = str(tp.get('match') or '')
        home = str(tp.get('homeTeam') or tp.get('home') or '').strip()
        away = str(tp.get('awayTeam') or tp.get('away') or '').strip()
        if (not home or not away) and ' vs ' in match_lbl:
            home, _, away = match_lbl.partition(' vs ')
            home, away = home.strip(), away.strip()
        if not home or not away:
            continue
        key = (sp, fold(home, sp), fold(away, sp))
        if key in dossiers:
            dossiers[key]['topPick'] = {
                'pick': tp.get('pick'),
                'odds': tp.get('odds'),
                'grade': tp.get('grade'),
                'signals': tp.get('signals'),
            }
        else:
            dossiers[key] = {
                'date': str(tp.get('date') or today_utc)[:10],
                'time': tp.get('time') or '',
                'sport': sp,
                'league': tp.get('league') or sp.title(),
                'home': home,
                'away': away,
                'grade': tp.get('grade') or 'B',
                'market': 'match_winner',
                'pickLabel': str(tp.get('pick') or home),
                'line': None,
                'side': str(tp.get('pick') or ''),
                'odds': tp.get('odds'),
                'bookmaker': tp.get('bookmaker') or 'market',
                'edgePct': tp.get('edgePct') or tp.get('edge') or 4.5,
                'evPct': tp.get('evPct'),
                'modelProbPct': tp.get('modelProbPct'),
                'impliedPct': tp.get('impliedPct'),
                'expectedTotal': None,
                'coverage': {},
                'homeRecent': [],
                'awayRecent': [],
                'h2hRecent': [],
                'forebet': tp.get('forebet'),
                'reasons': [str(tp.get('signals'))] if tp.get('signals') else [],
                'sourceFeed': 'top',
            }

    # 3. Enrich existing dossiers AND add marquee daily scraped fixtures (guarantees newsroom never runs dry!)
    for m in _load_daily_scraped_matches(min_date or today_utc):
        sp = m['sport']
        key = (sp, fold(m['home'], sp), fold(m['away'], sp))
        if key in dossiers:
            if m.get('fanVote') and not dossiers[key].get('fanVote'):
                dossiers[key]['fanVote'] = m['fanVote']
            if m.get('forebet') and not dossiers[key].get('forebet'):
                dossiers[key]['forebet'] = m['forebet']
            if m.get('homeForm') and not dossiers[key].get('homeForm'):
                dossiers[key]['homeForm'] = m['homeForm']
                dossiers[key]['awayForm'] = m['awayForm']
        elif m.get('qualifies') or m.get('grade') in ('A', 'B') or any(
            k in m['league'].lower() for k in (
                'premier league', 'champions', 'europa', 'la liga', 'laliga', 'bundesliga',
                'serie a', 'ligue 1', 'nba', 'nhl', 'euroleague', 'ekstraklasa', 'atp', 'wta',
            )
        ):
            fb = m.get('forebet') or {}
            fb_pred = str(fb.get('prediction') or '')
            pick_lbl = m['home'] if fb_pred == '1' else (m['away'] if fb_pred == '2' else 'Match Preview')
            pick_odd = m['homeOdds'] if fb_pred == '1' else (m['awayOdds'] if fb_pred == '2' else m['homeOdds'])
            dossiers[key] = {
                'date': m['date'],
                'time': m['time'],
                'sport': sp,
                'league': m['league'],
                'home': m['home'],
                'away': m['away'],
                'grade': m['grade'] if m['grade'] in ('A', 'B', 'C') else 'C',
                'market': 'match_winner',
                'pickLabel': pick_lbl,
                'line': None,
                'side': fb_pred,
                'odds': pick_odd,
                'bookmaker': 'market',
                'edgePct': 3.5 if m.get('qualifies') else 1.5,
                'evPct': None,
                'modelProbPct': fb.get('probability'),
                'impliedPct': None,
                'expectedTotal': fb.get('avgGoals'),
                'coverage': {},
                'homeRecent': [],
                'awayRecent': [],
                'h2hRecent': [],
                'homeForm': m.get('homeForm') or [],
                'awayForm': m.get('awayForm') or [],
                'fanVote': m.get('fanVote'),
                'forebet': m.get('forebet'),
                'reasons': [],
                'sourceFeed': 'matches',
            }

    # Fetch free public sports RSS news once per run (0 AI tokens)
    rss_by_sport = _fetch_free_rss_news([d['sport'] for d in dossiers.values()]) if (fetch_rss and dossiers) else {}

    # 4. Attach REAL absences (never label healthy 'plays' starters as injury alerts!) + dropping odds + free RSS
    _ABSENCE_STATUSES = ('out', 'inj', 'doubt', 'quest', 'susp', 'miss', 'bench', 'backup', 'day-to-day', 'il', 'ir')

    def _split_lineup_rows(rows: List[Dict[str, Any]]) -> Tuple[List[Dict[str, str]], List[str]]:
        absences: List[Dict[str, str]] = []
        starters: List[str] = []
        seen_abs, seen_st = set(), set()
        for x in rows:
            if not isinstance(x, dict):
                continue
            player = str(x.get('player') or x.get('name') or '').strip()
            st_raw = str(x.get('status') or x.get('reason') or '').strip()
            st_low = st_raw.lower()
            if not player:
                continue
            if st_low == 'plays' or st_low.startswith('expected') or st_low == 'starter':
                if player.lower() not in seen_st:
                    seen_st.add(player.lower())
                    starters.append(player)
            elif any(tok in st_low for tok in _ABSENCE_STATUSES):
                if player.lower() not in seen_abs:
                    seen_abs.add(player.lower())
                    absences.append({'player': player, 'status': st_raw or 'out'})
        return absences[:5], starters[:6]

    out: List[Dict[str, Any]] = []
    for (sp, fh, fa), d in dossiers.items():
        h_rows = lineups_map.get((sp, fh), [])
        a_rows = lineups_map.get((sp, fa), [])
        h_abs, h_exp = _split_lineup_rows(h_rows)
        a_abs, a_exp = _split_lineup_rows(a_rows)
        av_rec = avail_map.get((sp, fh, fa))
        if isinstance(av_rec, dict):
            for side_k, target in (('home', h_abs), ('away', a_abs)):
                existing_names = {p['player'].lower() for p in target}
                for p in (av_rec.get(side_k) or []):
                    if isinstance(p, dict) and p.get('name'):
                        nm = str(p['name']).strip()
                        if nm.lower() not in existing_names:
                            target.append({'player': nm, 'status': str(p.get('reason') or p.get('status') or 'out')})
                            existing_names.add(nm.lower())
        if h_abs or a_abs or h_exp or a_exp or av_rec:
            d['availability'] = {
                'home': h_abs[:5],
                'away': a_abs[:5],
                'homeAbsences': h_abs[:5],
                'awayAbsences': a_abs[:5],
                'expectedHome': h_exp[:6],
                'expectedAway': a_exp[:6],
                **({'agentNote': str(av_rec.get('note') or av_rec.get('summary'))[:200]} if isinstance(av_rec, dict) and (av_rec.get('note') or av_rec.get('summary')) else {}),
            }
        drop = dropping_map.get((sp, fh, fa))
        if drop:
            d['droppingOdds'] = {
                'dropPct': drop.get('dropPct') or drop.get('maxDropPct'),
                'side': drop.get('outcome') or drop.get('dropSide') or drop.get('side'),
                'openOdds': drop.get('openOdds'),
                'currentOdds': drop.get('currentOdds'),
            }
        rss_hits = _match_rss_snippets(sp, d['home'], d['away'], rss_by_sport)
        if rss_hits:
            d['newsSnippets'] = rss_hits
        # Pre-score for editorial priority (diversity + major leagues + grade + data richness)
        league_l = str(d.get('league') or '').lower()
        major_bonus = 22 if any(k in league_l for k in (
            'premier league', 'champions', 'europa', 'la liga', 'laliga', 'bundesliga',
            'serie a', 'ligue 1', 'nba', 'nhl', 'euroleague', 'mlb', 'ekstraklasa', 'atp', 'wta',
        )) else 0
        tier1_search_bonus = 10 if any(k in league_l for k in (
            'nba', 'nhl', 'premier league', 'champions league', 'la liga', 'laliga',
            'serie a', 'bundesliga', 'atp', 'wta',
        )) else 0
        grade_bonus = 18 if d['grade'] == 'A' else (10 if d['grade'] == 'B' else 3)
        data_bonus = (
            (8 if (d.get('coverage') or {}).get('h2hN', 0) >= 2 else 0)
            + (8 if d.get('availability') else 0)
            + (10 if d.get('droppingOdds') else 0)
            + (7 if rss_hits else 0)
            + (5 if d.get('fanVote') else 0)
            + min(15.0, float(d.get('edgePct') or 0.0))
        )
        d['_preScore'] = round(major_bonus + tier1_search_bonus + grade_bonus + data_bonus, 2)
        out.append(d)

    out.sort(key=lambda x: -x['_preScore'])
    return out


def select_stories_with_manager(candidates: List[Dict[str, Any]], limit: int = 6) -> List[Dict[str, Any]]:
    """Use Gemini Decision 1 Manager to evaluate the top shortlist and pick balanced daily stories."""
    shortlist = candidates[: max(limit + 4, 10)]
    evaluated: List[Dict[str, Any]] = []
    decisions_available = True
    for c in shortlist:
        compact = {k: v for k, v in c.items() if not k.startswith('_')}
        if decisions_available:
            dm = gm.evaluate_pick(compact)
            if dm.get('source') == 'heuristic':
                decisions_available = False
        else:
            dm = gm._heuristic_pick_decision(compact)
        c['decisionManager'] = dm
        # Combine editorialScore + approveProb + preScore for executive ranking
        c['_finalScore'] = (
            float(dm.get('editorialScore', 0.5)) * 50.0
            + float(dm.get('approveProb', 0.5)) * 30.0
            + float(c.get('_preScore', 0.0)) * 0.4
            - (15.0 if dm.get('action') == 'SKIP_TRAP' else 0.0)
        )
        evaluated.append(c)

    evaluated.sort(key=lambda x: -x['_finalScore'])

    # Ensure multi-sport variety (cap single sport at max(3, limit - 2) when others exist)
    selected: List[Dict[str, Any]] = []
    sport_counts: Dict[str, int] = {}
    cap_per_sport = max(3, limit - 2)
    for c in evaluated:
        sp = c['sport']
        if sport_counts.get(sp, 0) >= cap_per_sport and len(evaluated) > limit:
            continue
        selected.append(c)
        sport_counts[sp] = sport_counts.get(sp, 0) + 1
        if len(selected) >= limit:
            break
    # Top up if cap left room
    if len(selected) < limit:
        seen_ids = {id(x) for x in selected}
        for c in evaluated:
            if id(c) not in seen_ids:
                selected.append(c)
                if len(selected) >= limit:
                    break
    return selected


# ---------------------------------------------------------------------------
# Editorial Writer (Gemini 4 Neon/Hydrogen + Search Grounding + Fallback)
# ---------------------------------------------------------------------------

EDITOR_SYSTEM_PROMPT = (
    "You are the lead sports journalist and data editor at PicklyPro. You write crystal-clear, "
    "engaging, human pre-match briefings that a fan actually enjoys reading in 30 seconds (like "
    "SofaScore Insights / The Athletic), in BOTH English and natural Polish.\n"
    "STRICT STYLE RULES:\n"
    "1. NEVER use em-dashes or en-dashes anywhere. Use commas, periods, colons, or parentheses. "
    "Use plain ASCII hyphen '-' for scores like 2-1.\n"
    "2. ZERO robotic jargon! NEVER say 'the target side has landed', 'hit the mark', 'calibrated "
    "Decision Manager rates this setup at X% approval with medium trap risk', 'in today's exciting clash', "
    "or 'delve into'. Always name the actual market plainly (e.g. 'Under 3.25 goals' / 'Poniżej 3.25 gola', "
    "'Both Teams to Score' / 'Obie drużyny strzelą', 'Arsenal to win' / 'Wygrana Arsenalu').\n"
    "3. NEVER repeat the same paragraph in verdictSummary and sections. Each section must add new info.\n"
    "4. Ground every number strictly in the provided JSON dossier. ONLY mention players listed as real "
    "absences/injuries as missing; NEVER call healthy starters ('plays') injuries or alerts.\n"
    "5. Do NOT mention competitor websites or external tipster sites.\n"
    "6. If grade == 'A' (PicklyPro Pass exclusive), analyze form, H2H, tempo, injuries, and the market "
    "line transparently, while directing readers to unlock the exact Grade A pick in the model box.\n"
    "7. Return ONLY valid JSON matching the exact bilingual (English + Polish 'pl') schema requested."
)


def _extract_json_dict(raw: Optional[str]) -> Optional[Dict[str, Any]]:
    if not raw:
        return None
    s = re.sub(r'```(?:json)?', '', raw).strip()
    start = s.find('{')
    end = s.rfind('}')
    if start == -1 or end <= start:
        return None
    try:
        parsed = json.loads(s[start : end + 1])
        return parsed if isinstance(parsed, dict) else None
    except Exception:
        return None


def _human_market_phrases(d: Dict[str, Any]) -> Tuple[str, str, str, str]:
    """Return plain-language (en_pick, pl_pick, en_market, pl_market) with zero jargon."""
    sport = str(d.get('sport') or 'football').lower()
    market = str(d.get('market') or 'over_under').lower()
    pick_raw = str(d.get('pickLabel') or '').strip()
    pick_up = pick_raw.upper()
    line = d.get('line')
    home = str(d.get('home') or '')
    away = str(d.get('away') or '')

    unit_en = 'goals' if sport in ('football', 'hockey', 'handball') else ('sets' if sport in ('tennis', 'volleyball') else 'points')
    unit_pl = 'gola' if sport in ('football', 'hockey', 'handball') else ('seta' if sport in ('tennis', 'volleyball') else 'punktów')

    if market == 'btts' or 'BTTS' in pick_up:
        is_no = 'NO' in pick_up or 'NIE' in pick_up
        return (
            'Both teams NOT to score' if is_no else 'Both teams to score (BTTS Yes)',
            'Brak bramek obu drużyn (BTTS Nie)' if is_no else 'Obie drużyny strzelą (BTTS Tak)',
            'Both Teams to Score market',
            'rynek BTTS (obie strzelą)',
        )
    if 'OVER' in pick_up or (market in ('over_under', 'sets_ou') and str(d.get('side') or '').upper() == 'OVER'):
        lv = line if line is not None else pick_up.replace('OVER', '').replace('SETS', '').strip()
        return (
            f"Over {lv} {unit_en}",
            f"Powyżej {lv} {unit_pl}",
            f"Over/Under {lv} {unit_en} line",
            f"linia {lv} {unit_pl}",
        )
    if 'UNDER' in pick_up or (market in ('over_under', 'sets_ou') and str(d.get('side') or '').upper() == 'UNDER'):
        lv = line if line is not None else pick_up.replace('UNDER', '').replace('SETS', '').strip()
        return (
            f"Under {lv} {unit_en}",
            f"Poniżej {lv} {unit_pl}",
            f"Over/Under {lv} {unit_en} line",
            f"linia {lv} {unit_pl}",
        )
    if line is not None:
        return (
            f"{pick_raw or f'Total {line}'}",
            f"{pick_raw or f'Suma {line}'}",
            f"Total {line} {unit_en} line",
            f"linia {line} {unit_pl}",
        )
    if pick_raw in ('1', home) or str(d.get('side') or '') == '1':
        return (f"{home} to win", f"Wygrana {home}", 'match winner market', 'rynek zwycięzcy meczu')
    if pick_raw in ('2', away) or str(d.get('side') or '') == '2':
        return (f"{away} to win", f"Wygrana {away}", 'match winner market', 'rynek zwycięzcy meczu')
    return (
        pick_raw or f"{home} vs {away}",
        pick_raw or f"{home} vs {away}",
        'match result market',
        'rynek wyniku meczu',
    )


def _build_data_driven_article(d: Dict[str, Any]) -> Dict[str, Any]:
    """Readable, human, bilingual (EN + PL) pre-match analysis built strictly from verified dossier metrics."""
    home, away = d['home'], d['away']
    league = str(d.get('league') or d.get('sport', '').title())
    cov = d.get('coverage') or {}
    line = d.get('line')
    odds = d.get('odds')
    odds_txt = f"{float(odds):.2f}" if odds not in (None, '') else ''
    is_grade_a = str(d.get('grade') or '').upper() == 'A'
    edge = d.get('edgePct')
    edge_txt = f"+{float(edge):.1f}%" if edge not in (None, '') and float(edge) > 0 else ''
    exp_tot = d.get('expectedTotal')

    en_pick, pl_pick, en_mkt, pl_mkt = _human_market_phrases(d)

    comb_pct = cov.get('combinedPct')
    comb_hits = cov.get('combinedHits')
    comb_n = cov.get('combinedN')
    h_pct = cov.get('homePct')
    a_pct = cov.get('awayPct')
    h2h_pct = cov.get('h2hPct')
    h2h_n = cov.get('h2hN') or 0

    try:
        short_date_en = datetime.strptime(str(d.get('date') or '')[:10], '%Y-%m-%d').strftime('%b %d').replace(' 0', ' ')
        short_date_pl = datetime.strptime(str(d.get('date') or '')[:10], '%Y-%m-%d').strftime('%d.%m')
    except Exception:
        short_date_en, short_date_pl = '', ''

    if is_grade_a:
        headline_en = f"{home} vs {away} Preview & Odds ({short_date_en})" if short_date_en else f"{home} vs {away} Preview & Odds"
        headline_pl = f"{home} - {away}: zapowiedź, statystyki i kursy ({short_date_pl})" if short_date_pl else f"{home} - {away}: zapowiedź i statystyki"
        angle_en = f"{comb_pct:.0f}% trend · Grade A Pick" if comb_pct else "Grade A High-Conviction Setup"
        angle_pl = f"Trend {comb_pct:.0f}% · Typ Grade A" if comb_pct else "Typ Grade A wysokiej pewności"
    else:
        headline_en = (
            f"{home} vs {away}: Why {en_pick} Stands Out ({short_date_en})"
            if short_date_en else f"{home} vs {away}: Why {en_pick} Stands Out"
        )
        headline_pl = (
            f"{home} - {away}: analiza i typ {pl_pick} ({short_date_pl})"
            if short_date_pl else f"{home} - {away}: analiza i typ {pl_pick}"
        )
        angle_en = f"{comb_pct:.0f}% sample hit rate" if comb_pct else f"{en_pick}"
        angle_pl = f"Skuteczność trendu {comb_pct:.0f}%" if comb_pct else f"{pl_pick}"

    if is_grade_a:
        qv_en = (
            f"Strong statistical mismatch on the {en_mkt} ({comb_hits}/{comb_n} games, {comb_pct:.0f}%). "
            f"Unlock the exact Grade A call and fair odds inside the PicklyPro Model Box below."
            if comb_n and comb_pct is not None
            else f"High-conviction Grade A setup in {league}. Unlock the exact selection in the PicklyPro Model Box below."
        )
        qv_pl = (
            f"Wyraźna przewaga statystyczna na rynku ({pl_mkt}: {comb_hits}/{comb_n} meczów, {comb_pct:.0f}%). "
            f"Dokładny typ Grade A i kurs odblokujesz w panelu modelu poniżej."
            if comb_n and comb_pct is not None
            else f"Mecz zakwalifikowany do strefy Grade A w {league}. Dokładny typ dostępny w panelu modelu poniżej."
        )
    else:
        qv_en = (
            f"Model leans {en_pick}" + (f" at {odds_txt}" if odds_txt else "")
            + (f": recent games hit this line {comb_hits}/{comb_n} times ({comb_pct:.0f}%)" if comb_n and comb_pct is not None else "")
            + (f" and our projection sits at {exp_tot} vs the {line} line." if exp_tot is not None and line is not None else ".")
        )
        qv_pl = (
            f"Model wskazuje: {pl_pick}" + (f" po kursie {odds_txt}" if odds_txt else "")
            + (f". Ten scenariusz sprawdził się w {comb_hits} z {comb_n} ostatnich meczów ({comb_pct:.0f}%)" if comb_n and comb_pct is not None else "")
            + (f", a nasza prognoza to {exp_tot} przy linii {line}." if exp_tot is not None and line is not None else ".")
        )

    deck_en = (
        f"{home} meet {away} in {league} on {d['date']}"
        + (f" ({d['time']} UTC)" if d.get('time') else "")
        + f". Here is what the recent scoring numbers, head-to-head results, and squad updates actually tell us about the {en_mkt}."
    )
    deck_pl = (
        f"{home} zagra z {away} w rozgrywkach {league} ({d['date']}"
        + (f", {d['time']} UTC" if d.get('time') else "")
        + f"). Sprawdzamy konkrety: formę strzelecką, mecze bezpośrednie, absencje i realną wartość na rynku ({pl_mkt})."
    )

    av = d.get('availability') or {}
    h_abs = [x for x in (av.get('homeAbsences') or av.get('home') or []) if isinstance(x, dict) and x.get('player') and str(x.get('status') or '').lower() != 'plays']
    a_abs = [x for x in (av.get('awayAbsences') or av.get('away') or []) if isinstance(x, dict) and x.get('player') and str(x.get('status') or '').lower() != 'plays']

    tk_en: List[str] = []
    tk_pl: List[str] = []
    if comb_n and comb_pct is not None:
        tk_en.append(f"Trend: {en_pick if not is_grade_a else en_mkt} hit in {comb_hits} of {comb_n} recent games ({comb_pct:.0f}%).")
        tk_pl.append(f"Trend: {pl_pick if not is_grade_a else pl_mkt} sprawdziło się w {comb_hits} z {comb_n} ostatnich meczów ({comb_pct:.0f}%).")
    if exp_tot is not None and line is not None:
        tk_en.append(f"Model projection: {exp_tot} vs bookmaker line {line}" + (f" (edge {edge_txt})." if edge_txt else "."))
        tk_pl.append(f"Prognoza modelu: {exp_tot} wobec linii bukmachera {line}" + (f" (przewaga {edge_txt})." if edge_txt else "."))
    if h_pct is not None and cov.get('homeN') and a_pct is not None and cov.get('awayN'):
        tk_en.append(f"Team split: {home} {cov.get('homeHits', 0)}/{cov['homeN']} ({h_pct:.0f}%) and {away} {cov.get('awayHits', 0)}/{cov['awayN']} ({a_pct:.0f}%).")
        tk_pl.append(f"Podział na drużyny: {home} {cov.get('homeHits', 0)}/{cov['homeN']} ({h_pct:.0f}%), {away} {cov.get('awayHits', 0)}/{cov['awayN']} ({a_pct:.0f}%).")
    if d.get('droppingOdds') and d['droppingOdds'].get('dropPct'):
        dp = abs(float(d['droppingOdds']['dropPct']))
        tk_en.append(f"Odds movement: market price dropped {dp:.0f}% ahead of kickoff.")
        tk_pl.append(f"Ruch kursów: wyraźny spadek kursu o {dp:.0f}% przed rozpoczęciem meczu.")
    if h_abs or a_abs:
        tk_en.append(f"Confirmed absences: {len(h_abs)} for {home}, {len(a_abs)} for {away}.")
        tk_pl.append(f"Zgłoszone absencje: {len(h_abs)} po stronie {home} i {len(a_abs)} po stronie {away}.")
    if not tk_en:
        tk_en.append(f"Key price: {en_pick if not is_grade_a else en_mkt}" + (f" @ {odds_txt}" if odds_txt else "") + ".")
        tk_pl.append(f"Kluczowy kurs: {pl_pick if not is_grade_a else pl_mkt}" + (f" @ {odds_txt}" if odds_txt else "") + ".")

    s1_en = (
        f"The main angle in {home} vs {away} centers on the {en_mkt}"
        + (f" priced around {odds_txt}" if odds_txt else "")
        + ". "
        + (
            f"Across the last {comb_n} combined matches (both clubs' recent games plus head-to-head), "
            f"this outcome landed {comb_hits} times ({comb_pct:.0f}%). "
            if comb_n and comb_pct is not None else ""
        )
        + (
            f"Our statistical model estimates an average total of {exp_tot}, leaving clear daylight against the {line} line."
            if exp_tot is not None and line is not None
            else (f"At current prices, the model sees a {edge_txt} probability edge over the bookmaker's implied odds." if edge_txt else "Recent pace and scoring efficiency point to a clear tactical edge.")
        )
    )
    s1_pl = (
        f"Najciekawszy punkt tego meczu to {pl_mkt}"
        + (f" po kursie około {odds_txt}" if odds_txt else "")
        + ". "
        + (
            f"W ostatnich {comb_n} analizowanych spotkaniach (forma obu zespołów i mecze H2H) ten warunek "
            f"wszedł {comb_hits} razy ({comb_pct:.0f}%). "
            if comb_n and comb_pct is not None else ""
        )
        + (
            f"Nasz model wylicza średnią na poziomie {exp_tot}, co daje wyraźną różnicę względem linii bukmachera {line}."
            if exp_tot is not None and line is not None
            else (f"Przy obecnym kursie model widzi realną przewagę {edge_txt} nad wyceną bukmachera." if edge_txt else "Statystyki tempa i skuteczności obu zespołów jasno wskazują kierunek meczu.")
        )
    )

    h_scores = ', '.join(str(g.get('score') or '') for g in (d.get('homeRecent') or [])[:4] if isinstance(g, dict) and g.get('score'))
    a_scores = ', '.join(str(g.get('score') or '') for g in (d.get('awayRecent') or [])[:4] if isinstance(g, dict) and g.get('score'))
    h2h_scores = ', '.join(str(g.get('score') or '') for g in (d.get('h2hRecent') or [])[:4] if isinstance(g, dict) and g.get('score'))

    form_parts_en: List[str] = []
    form_parts_pl: List[str] = []
    if h_pct is not None and cov.get('homeN'):
        form_parts_en.append(
            f"{home} covered the trend in {cov.get('homeHits', 0)} of their last {cov['homeN']} matches ({h_pct:.0f}%)"
            + (f" (recent scores: {h_scores})" if h_scores else "")
        )
        form_parts_pl.append(
            f"{home} pokrył ten trend w {cov.get('homeHits', 0)} z ostatnich {cov['homeN']} spotkań ({h_pct:.0f}%)"
            + (f" (ostatnie wyniki: {h_scores})" if h_scores else "")
        )
    if a_pct is not None and cov.get('awayN'):
        form_parts_en.append(
            f"{away} matched it in {cov.get('awayHits', 0)} of {cov['awayN']} games ({a_pct:.0f}%)"
            + (f" (recent scores: {a_scores})" if a_scores else "")
        )
        form_parts_pl.append(
            f"{away} zaliczył taki wynik w {cov.get('awayHits', 0)} z {cov['awayN']} meczów ({a_pct:.0f}%)"
            + (f" (ostatnie wyniki: {a_scores})" if a_scores else "")
        )
    if h2h_n >= 1 and h2h_pct is not None:
        form_parts_en.append(
            f"In direct head-to-head meetings, the record is {cov.get('h2hHits', 0)}/{h2h_n} ({h2h_pct:.0f}%)"
            + (f" with scores {h2h_scores}" if h2h_scores else "")
        )
        form_parts_pl.append(
            f"W bezpośrednich starciach (H2H) bilans to {cov.get('h2hHits', 0)}/{h2h_n} ({h2h_pct:.0f}%)"
            + (f" (wyniki: {h2h_scores})" if h2h_scores else "")
        )

    s2_en = ('. '.join(form_parts_en) + '.') if form_parts_en else f"Both {home} and {away} bring steady recent league form into this matchup."
    s2_pl = ('. '.join(form_parts_pl) + '.') if form_parts_pl else f"Zarówno {home}, jak i {away} wchodzą w ten mecz z ustabilizowaną formą ligową."

    h_abs_txt = ', '.join(f"{x['player']} ({x['status']})" for x in h_abs[:4])
    a_abs_txt = ', '.join(f"{x['player']} ({x['status']})" for x in a_abs[:4])
    if h_abs_txt or a_abs_txt:
        s3_en = (
            "Reported absences to watch before kickoff: "
            + (f"{home} could be without {h_abs_txt}. " if h_abs_txt else f"{home} have no major absences listed. ")
            + (f"{away} list {a_abs_txt}. " if a_abs_txt else f"{away} report a clean bill of health. ")
            + "Check confirmed starting lineups 45-60 minutes before start."
        )
        s3_pl = (
            "Zgłoszone braki kadrowe przed meczem: "
            + (f"u {home} pod znakiem zapytania lub poza kadrą są {h_abs_txt}. " if h_abs_txt else f"{home} bez zgłoszonych kluczowych kontuzji. ")
            + (f"Po stronie {away}: {a_abs_txt}. " if a_abs_txt else f"{away} przystępuje w pełnym składzie. ")
            + "Warto zerknąć na oficjalne składy ok. godzinę przed pierwszym gwizdkiem."
        )
    else:
        s3_en = (
            f"No major injuries or suspensions are currently flagged for either {home} or {away}. "
            f"With both squads close to full strength, game tempo and finishing efficiency will decide the outcome."
        )
        s3_pl = (
            f"Żadna z drużyn ({home} ani {away}) nie ma obecnie zgłoszonych poważnych kontuzji czy zawieszeń. "
            f"Przy pełnych składach kluczowe będą tempo gry i skuteczność pod bramką."
        )

    dm = d.get('decisionManager') or {}
    trap = str(dm.get('trapRisk') or 'low').lower()
    if h2h_n <= 1:
        risk_en = "Main risk: limited head-to-head history between these sides, so stick to disciplined flat staking."
        risk_pl = "Na co uważać: mało bezpośrednich meczów H2H między tymi drużynami, więc graj spokojną, płaską stawką."
    elif trap == 'high':
        risk_en = "Main risk: elevated volatility flagged by the risk check, confirm final lineups and line movement before acting."
        risk_pl = "Na co uważać: podwyższone ryzyko zmienności w tym meczu, przed decyzją sprawdź ostateczne składy i ruch kursu."
    else:
        risk_en = "Main risk: an early red card, sudden lineup rotation, or sharp pre-match line move against the pick."
        risk_pl = "Na co uważać: ewentualna niespodziewana rotacja w wyjściowym składzie lub nagły ruch kursu przeciwko typowi tuż przed meczem."

    verdict_en = (
        f"Bottom line: Grade A signal locked for PicklyPro Pass members. Check the model box below to reveal the exact side and odds."
        if is_grade_a
        else f"Bottom line: {en_pick}" + (f" (@ {odds_txt})" if odds_txt else "") + " offers the cleanest value angle here based on current form and line pricing."
    )
    verdict_pl = (
        f"Podsumowanie: typ klasy Grade A zarezerwowany dla PicklyPro Pass. Otwórz panel modelu poniżej, aby zobaczyć dokładny kierunek i kurs."
        if is_grade_a
        else f"Podsumowanie: {pl_pick}" + (f" (kurs {odds_txt})" if odds_txt else "") + " to najbardziej sensowny kierunek na ten mecz na bazie obecnej formy i wyceny linii."
    )

    return {
        'headline': headline_en,
        'deck': deck_en,
        'tacticalAngle': angle_en,
        'quickVerdict': qv_en,
        'riskNote': risk_en,
        'keyTakeaways': tk_en[:4],
        'sections': [
            {'heading': 'What the Numbers Say', 'paragraphs': [s1_en]},
            {'heading': 'Recent Form and Head-to-Head', 'paragraphs': [s2_en]},
            {'heading': 'Team News and Risk Check', 'paragraphs': [s3_en, risk_en]},
        ],
        'verdictSummary': verdict_en,
        'pl': {
            'headline': headline_pl,
            'deck': deck_pl,
            'tacticalAngle': angle_pl,
            'quickVerdict': qv_pl,
            'riskNote': risk_pl,
            'keyTakeaways': tk_pl[:4],
            'sections': [
                {'heading': 'O co chodzi w tym meczu', 'paragraphs': [s1_pl]},
                {'heading': 'Forma i mecze bezpośrednie (H2H)', 'paragraphs': [s2_pl]},
                {'heading': 'Składy, absencje i ryzyko', 'paragraphs': [s3_pl, risk_pl]},
            ],
            'verdictSummary': verdict_pl,
        },
        'writerModel': 'pickly-data-desk',
        'groundingSources': [],
    }


def _build_compact_prompt_brief(d: Dict[str, Any]) -> Dict[str, Any]:
    """Compress dossier into a lean ~2,800-char high-signal brief (-60% input tokens!)."""
    cov = d.get('coverage') or {}
    brief: Dict[str, Any] = {
        'fixture': f"{d['home']} vs {d['away']}",
        'sport': d['sport'],
        'league': d['league'],
        'date': d['date'],
        'timeUtc': d.get('time') or '',
        'grade': d.get('grade'),
        'market': d.get('market'),
        'line': d.get('line'),
        'bookmaker': d.get('bookmaker'),
        'odds': d.get('odds'),
        'expectedTotal': d.get('expectedTotal'),
        'edgePct': d.get('edgePct'),
        'evPct': d.get('evPct'),
        'modelProbPct': d.get('modelProbPct'),
    }
    if d.get('grade') == 'A':
        brief['paywallNote'] = (
            'Grade A Pro pick: analyze form, H2H, line, injuries, and sharp market context thoroughly, '
            'and direct readers to the PicklyPro Model Box below to unlock the exact Grade A call.'
        )
    else:
        brief['pickLabel'] = d.get('pickLabel')
    if cov:
        brief['coverage'] = {
            k: cov[k] for k in ('homeHits', 'homeN', 'homePct', 'awayHits', 'awayN', 'awayPct',
                                'h2hHits', 'h2hN', 'h2hPct', 'combinedHits', 'combinedN', 'combinedPct')
            if k in cov and cov[k] is not None
        }
    for rk in ('homeRecent', 'awayRecent', 'h2hRecent'):
        rows = d.get(rk) or []
        if rows:
            brief[rk] = [
                f"{r.get('date', '')} vs {r.get('opponent', '')} {r.get('score', '')} ({r.get('status', '')})".strip()
                for r in rows[:4] if isinstance(r, dict)
            ]
    if d.get('homeForm'):
        brief['homeForm'] = ''.join(str(x) for x in d['homeForm'][:5])
        brief['awayForm'] = ''.join(str(x) for x in (d.get('awayForm') or [])[:5])
    if d.get('fanVote'):
        brief['fanVote'] = d['fanVote']
    if d.get('forebet'):
        brief['statisticalPred'] = d['forebet']
    if d.get('droppingOdds'):
        brief['droppingOdds'] = d['droppingOdds']
    if d.get('availability'):
        brief['availability'] = d['availability']
    if d.get('newsSnippets'):
        brief['breakingNewsRss'] = d['newsSnippets']
    if d.get('decisionManager'):
        dm = d['decisionManager']
        brief['decisionManager'] = {
            'approveProb': dm.get('approveProb'),
            'action': dm.get('action'),
            'trapRisk': dm.get('trapRisk'),
        }
    return {k: v for k, v in brief.items() if v is not None and v != '' and v != []}


def write_article(d: Dict[str, Any], *, use_google_search: bool = True) -> Dict[str, Any]:
    """Generate a bilingual (EN + PL), human-readable editorial preview (clean fallback if offline)."""
    compact_dossier = _build_compact_prompt_brief(d)
    fallback = _build_data_driven_article(d)

    prompt = (
        "Write a crisp, genuinely readable pre-match sports briefing in BOTH English and natural Polish "
        "(around 280-380 words per language, scannable in 30 seconds) based strictly on the verified PicklyPro dossier below"
        + (" plus any verified breaking news from Google Search." if use_google_search else ".")
        + "\nRules: ZERO em-dashes or en-dashes. ZERO robotic jargon ('target side', 'hit the mark', 'medium trap risk'). "
        "Explain clearly in plain language WHAT the play is, WHY the numbers back it, REAL injuries only (ignore healthy starters), and the main RISK.\n\n"
        "Return ONLY valid JSON with these exact keys:\n"
        "{\n"
        '  "headline": "clear English SEO headline (55-72 chars) with both teams",\n'
        '  "deck": "1-2 sentence sharp English intro",\n'
        '  "tacticalAngle": "3-6 word English angle badge (do NOT repeat league name)",\n'
        '  "quickVerdict": "1-sentence plain English TL;DR of the angle",\n'
        '  "riskNote": "1-sentence honest English risk factor",\n'
        '  "keyTakeaways": ["3 crisp English bullets"],\n'
        '  "sections": [\n'
        '    {"heading": "What the Numbers Say", "paragraphs": ["para"]},\n'
        '    {"heading": "Recent Form and Head-to-Head", "paragraphs": ["para"]},\n'
        '    {"heading": "Team News and Risk Check", "paragraphs": ["para"]}\n'
        "  ],\n"
        '  "verdictSummary": "1-2 sentence English bottom line (distinct from sections)",\n'
        '  "pl": {\n'
        '    "headline": "naturalny, ciekawy polski nagłówek z nazwami obu drużyn",\n'
        '    "deck": "1-2 konkretne zdania wprowadzenia po polsku",\n'
        '    "tacticalAngle": "krótki polski badge 3-6 słów (bez powtarzania nazwy ligi)",\n'
        '    "quickVerdict": "1 zdanie po polsku: o co tu chodzi i jaki kierunek wskazuje model",\n'
        '    "riskNote": "1 zdanie po polsku: na co trzeba uważać",\n'
        '    "keyTakeaways": ["3 krótkie konkrety po polsku"],\n'
        '    "sections": [\n'
        '      {"heading": "O co chodzi w tym meczu", "paragraphs": ["akapit po polsku"]},\n'
        '      {"heading": "Forma i mecze bezpośrednie (H2H)", "paragraphs": ["akapit po polsku"]},\n'
        '      {"heading": "Składy, absencje i ryzyko", "paragraphs": ["akapit po polsku"]}\n'
        "    ],\n"
        '    "verdictSummary": "1-2 zdania podsumowania po polsku (inne niż akapity wyżej)"\n'
        "  }\n"
        "}\n\n"
        f"VERIFIED DOSSIER JSON:\n{json.dumps(compact_dossier, ensure_ascii=False, default=str)[:4200]}"
    )

    txt, model_used, sources = gm.generate_text(
        prompt,
        system_instruction=EDITOR_SYSTEM_PROMPT,
        use_google_search=use_google_search,
        json_mode=not use_google_search,
        max_tokens=3200,
        temperature=0.35,
        timeout=25,
        max_total_s=60.0,
    )
    parsed = _extract_json_dict(txt)
    if parsed and parsed.get('headline') and isinstance(parsed.get('sections'), list) and parsed['sections']:
        parsed['writerModel'] = model_used or 'gemini-2.5-flash'
        parsed['groundingSources'] = sources
        if not parsed.get('quickVerdict'):
            parsed['quickVerdict'] = fallback.get('quickVerdict')
        if not parsed.get('riskNote'):
            parsed['riskNote'] = fallback.get('riskNote')
        if not isinstance(parsed.get('pl'), dict) or not parsed['pl'].get('headline'):
            parsed['pl'] = fallback['pl']
        return parsed

    return fallback


# ---------------------------------------------------------------------------
# 100% Legal 16:9 Editorial Cover Generator (Nano Banana 2.1 + Pillow Fallback)
# ---------------------------------------------------------------------------

def _cover_prompt_for_match(d: Dict[str, Any]) -> str:
    arena = _SPORT_ARENA_PROMPT.get(d['sport'], 'modern professional sports stadium under dramatic evening floodlights')
    return (
        f"Ultra-crisp editorial sports photography hero image for a {d['sport']} preview in {d['league']}: "
        f"{arena}. Rich cinematic contrast, dramatic volumetric light beams, deep moody shadows along "
        f"the edges for a sleek magazine feel, vibrant accent lighting, 35mm telephoto sports lens look. "
        f"STRICTLY NO text, NO words, NO letters, NO numbers, NO watermarks, NO copyrighted club badges, "
        f"and NO recognizable real-world athlete faces."
    )


def _render_pillow_cover(d: Dict[str, Any], out_path: Path) -> bool:
    """Render a sleek, copyright-safe 1280x720 (16:9) PicklyPro Matchday editorial card via Pillow."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        return False

    W, H = 1280, 720
    bg_rgb, accent_rgb, light_rgb = _SPORT_PALETTE.get(
        d['sport'], ((15, 23, 42), (16, 185, 129), (241, 245, 249))
    )

    img = Image.new('RGB', (W, H), bg_rgb)
    draw = ImageDraw.Draw(img)

    # Diagonal gradient glow
    for y in range(H):
        t = y / H
        r = int(bg_rgb[0] * (1 - 0.35 * t) + accent_rgb[0] * (0.14 * (1 - t)))
        g = int(bg_rgb[1] * (1 - 0.35 * t) + accent_rgb[1] * (0.14 * (1 - t)))
        b = int(bg_rgb[2] * (1 - 0.35 * t) + accent_rgb[2] * (0.14 * (1 - t)))
        draw.line([(0, y), (W, y)], fill=(max(0, min(255, r)), max(0, min(255, g)), max(0, min(255, b))))

    # Subtle geometric pitch/court rings (positioned above bottom safe zone)
    ring_col = (
        min(255, bg_rgb[0] + 24),
        min(255, bg_rgb[1] + 28),
        min(255, bg_rgb[2] + 32),
    )
    draw.ellipse([W // 2 - 185, 91, W // 2 + 185, 461], outline=ring_col, width=3)
    draw.line([(W // 2, 124), (W // 2, 456)], fill=ring_col, width=2)
    draw.rounded_rectangle([32, 32, W - 32, H - 32], radius=16, outline=ring_col, width=2)

    # Top accent bar
    draw.rectangle([0, 0, W, 8], fill=accent_rgb)

    def _font(size: int, bold: bool = False):
        candidates = (
            [
                '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
                'C:/Windows/Fonts/segoeuib.ttf',
                'C:/Windows/Fonts/arialbd.ttf',
            ]
            if bold
            else [
                '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
                'C:/Windows/Fonts/segoeui.ttf',
                'C:/Windows/Fonts/arial.ttf',
            ]
        )
        for fp in candidates:
            if os.path.exists(fp):
                try:
                    return ImageFont.truetype(fp, size)
                except Exception:
                    continue
        return ImageFont.load_default()

    def _text_size(text: str, font) -> Tuple[int, int, int, int]:
        bb = draw.textbbox((0, 0), text, font=font)
        return bb[2] - bb[0], bb[3] - bb[1], bb[0], bb[1]

    def _fit_text(text: str, font, max_w: int) -> str:
        s = str(text or '').strip()
        if not s or max_w <= 0:
            return ''
        if _text_size(s, font)[0] <= max_w:
            return s
        ellipsis = '...'
        while s and _text_size(s + ellipsis, font)[0] > max_w:
            s = s[:-1].rstrip()
        return (s + ellipsis) if s else ellipsis

    def _draw_centered_fit(
        text: str,
        cx: int,
        cy: int,
        max_w: int,
        sizes: Tuple[int, ...],
        fill,
        bold: bool = True,
    ) -> None:
        raw = str(text or '').strip()
        chosen_font = _font(sizes[-1], bold=bold)
        chosen_text = raw
        matched = False
        for sz in sizes:
            cand_font = _font(sz, bold=bold)
            if _text_size(raw, cand_font)[0] <= max_w:
                chosen_font = cand_font
                matched = True
                break
        if not matched:
            chosen_text = _fit_text(raw, chosen_font, max_w)
        tw, _, tx0, _ = _text_size(chosen_text, chosen_font)
        _, rh, _, ry0 = _text_size('Hg', chosen_font)
        draw.text((cx - tw // 2 - tx0, cy - rh // 2 - ry0), chosen_text, fill=fill, font=chosen_font)

    f_brand = _font(24, bold=True)
    f_league = _font(22, bold=False)
    f_initials = _font(46, bold=True)
    f_vs = _font(32, bold=True)

    # Header: dynamically sized PICKLYPRO ANALYSIS pill + non-colliding league label
    brand_txt = 'PICKLYPRO ANALYSIS'
    bw, bh, bx0, by0 = _text_size(brand_txt, f_brand)
    pill_left, pill_top, pill_bottom = 72, 64, 110
    pill_right = pill_left + bw + 48
    draw.rounded_rectangle([pill_left, pill_top, pill_right, pill_bottom], radius=23, fill=accent_rgb)
    draw.text(
        (pill_left + 24 - bx0, pill_top + (pill_bottom - pill_top - bh) // 2 - by0),
        brand_txt,
        fill=(10, 15, 20),
        font=f_brand,
    )

    league_x = pill_right + 24
    league_max_w = (W - 72) - league_x
    raw_league = f"{d['sport'].replace('_', ' ').upper()}  |  {str(d.get('league') or '').upper()}"
    league_txt = _fit_text(raw_league, f_league, league_max_w)
    if league_txt:
        _, lh, lx0, ly0 = _text_size(league_txt, f_league)
        draw.text((league_x - lx0, 87 - lh // 2 - ly0), league_txt, fill=(203, 213, 225), font=f_league)

    # Try fetching team logos from media_cache (best-effort, fast 4s timeout)
    def _paste_badge(team_name: str, cx: int, cy: int):
        radius = 70
        draw.ellipse([cx - radius - 4, cy - radius - 4, cx + radius + 4, cy + radius + 4], fill=(248, 250, 252))
        rec = tlr.resolve_media(team_name, d['sport'], network='none')
        pasted = False
        if rec and rec.get('url'):
            try:
                import requests as _req
                resp = _req.get(rec['url'], timeout=4, headers={'User-Agent': 'PicklyMedia/1.0'})
                if resp.status_code == 200 and len(resp.content) > 200:
                    logo = Image.open(io.BytesIO(resp.content)).convert('RGBA')
                    logo.thumbnail((104, 104))
                    lx = cx - logo.width // 2
                    ly = cy - logo.height // 2
                    img.paste(logo, (lx, ly), logo)
                    pasted = True
            except Exception:
                pass
        if not pasted:
            draw.ellipse([cx - radius, cy - radius, cx + radius, cy + radius], fill=accent_rgb)
            initials = ''.join(w[0] for w in str(team_name or '').split()[:2]).upper() or 'PK'
            tw, th, tx0, ty0 = _text_size(initials, f_initials)
            draw.text((cx - tw // 2 - tx0, cy - th // 2 - ty0), initials, fill=(10, 15, 20), font=f_initials)

    left_cx, right_cx, badge_cy = 296, W - 296, 266
    _paste_badge(d['home'], left_cx, badge_cy)
    _paste_badge(d['away'], right_cx, badge_cy)

    # Center VS pill (pixel-centered)
    draw.rounded_rectangle([W // 2 - 48, 236, W // 2 + 48, 296], radius=18, fill=(30, 41, 59), outline=accent_rgb, width=2)
    vw, vh, vx0, vy0 = _text_size('VS', f_vs)
    draw.text((W // 2 - vw // 2 - vx0, 266 - vh // 2 - vy0), 'VS', fill=light_rgb, font=f_vs)

    # Team names centered below badges (auto font-step before ellipsis)
    _draw_centered_fit(d['home'], left_cx, 392, 440, (36, 32, 28, 24), light_rgb, bold=True)
    _draw_centered_fit(d['away'], right_cx, 392, 440, (36, 32, 28, 24), light_rgb, bold=True)

    # Bottom stat bar with generous 164px (22.8%) bottom safe zone for frontend card badges
    bar_left, bar_top, bar_right, bar_bottom = 72, 468, W - 72, 556
    draw.rounded_rectangle(
        [bar_left, bar_top, bar_right, bar_bottom],
        radius=18,
        fill=(15, 23, 42),
        outline=(51, 65, 85),
        width=2,
    )
    cov = d.get('coverage') or {}
    pills: List[str] = [f"DATE: {d['date']}"]
    if d.get('line') is not None:
        pills.append(f"LINE: {d['line']} ({str(d.get('bookmaker', 'PINNACLE')).upper()})")
    elif d.get('market') == 'btts':
        pills.append('MARKET: BTTS')
    if cov.get('combinedPct') is not None:
        pills.append(f"H2H + FORM COVER: {cov['combinedPct']:.0f}%")
    dm = d.get('decisionManager') or {}
    if dm.get('approveProb'):
        pills.append(f"AI MANAGER: {round(float(dm['approveProb']) * 100)}% APPROVAL")

    inner_max_w = (bar_right - bar_left) - 64
    bar_text = ''
    bar_font = _font(17, bold=True)
    found_fit = False
    for k in range(min(4, len(pills)), 0, -1):
        cand_text = '   |   '.join(pills[:k])
        for sz in (24, 21, 19, 17):
            cand_font = _font(sz, bold=True)
            if _text_size(cand_text, cand_font)[0] <= inner_max_w:
                bar_text = cand_text
                bar_font = cand_font
                found_fit = True
                break
        if found_fit:
            break
    if not found_fit:
        bar_font = _font(17, bold=True)
        bar_text = _fit_text(pills[0], bar_font, inner_max_w)

    btw, bth, btx0, bty0 = _text_size(bar_text, bar_font)
    bar_cy = (bar_top + bar_bottom) // 2
    draw.text((W // 2 - btw // 2 - btx0, bar_cy - bth // 2 - bty0), bar_text, fill=accent_rgb, font=bar_font)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, format='JPEG', quality=88, optimize=True)
    return True


def create_article_cover(d: Dict[str, Any], slug: str, *, allow_ai_image: bool = True) -> Tuple[str, str]:
    """Generate a 16:9 cover image (Nano Banana 2.1 primary -> Pillow Matchday Card fallback)."""
    COVERS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = COVERS_DIR / f'{slug}.jpg'

    if allow_ai_image and gm.all_gemini_keys():
        ok, img_model = gm.generate_cover_image(_cover_prompt_for_match(d), out_path, aspect_ratio='16:9', image_size='1K')
        if ok and out_path.exists():
            return f'outputs/articles_covers/{slug}.jpg', (img_model or 'gemini-nano-banana-2.1')

    if _render_pillow_cover(d, out_path):
        return f'outputs/articles_covers/{slug}.jpg', 'pickly-matchday-card'
    return '', 'none'


# ---------------------------------------------------------------------------
# Telegram Funnel Broadcaster (Optional — points traffic strictly to Pickly)
# ---------------------------------------------------------------------------

def post_telegram_teasers(new_articles: List[Dict[str, Any]]) -> int:
    """Post crisp teasers with cover image and direct Pickly article URL to Telegram."""
    token = os.getenv('TELEGRAM_BOT_TOKEN', '').strip()
    chat_id = os.getenv('TELEGRAM_CHAT_ID', '').strip()
    if not token or not chat_id or not new_articles:
        return 0

    import requests as _req
    sent = 0
    for art in new_articles[:3]:
        link = f"{SITE_URL}/analysis/{art['slug']}"
        dm = art.get('decisionManager') or {}
        caption = (
            f"📰 <b>{art['headline']}</b>\n\n"
            f"{art['deck']}\n\n"
            f"🏆 {art['league']} | AI Manager: {round(float(dm.get('approveProb', 0.65)) * 100)}% conviction\n"
            f"👉 Full stats, H2H tables & model verdict: {link}"
        )
        cover_file = ROOT / art['coverPath'] if art.get('coverPath') else None
        try:
            if cover_file and cover_file.exists():
                with open(cover_file, 'rb') as fh:
                    r = _req.post(
                        f'https://api.telegram.org/bot{token}/sendPhoto',
                        data={'chat_id': chat_id, 'caption': caption[:1020], 'parse_mode': 'HTML'},
                        files={'photo': fh},
                        timeout=20,
                    )
            else:
                r = _req.post(
                    f'https://api.telegram.org/bot{token}/sendMessage',
                    json={'chat_id': chat_id, 'text': caption[:4000], 'parse_mode': 'HTML'},
                    timeout=15,
                )
            if r.status_code == 200:
                sent += 1
        except Exception:
            continue
    return sent


# ---------------------------------------------------------------------------
# Main Pipeline
# ---------------------------------------------------------------------------

def _redact_articles_for_public(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Keep 100% of SEO prose plaintext on public GitHub, while stripping Grade A pick sides from modelPick."""
    import copy
    pub = copy.deepcopy(payload)
    for art in pub.get('articles') or []:
        if not isinstance(art, dict):
            continue
        mp = art.get('modelPick')
        if isinstance(mp, dict) and str(mp.get('grade') or '').upper() == 'A':
            art['modelPick'] = {
                'grade': 'A',
                'market': mp.get('market'),
                'line': mp.get('line'),
                'bookmaker': mp.get('bookmaker'),
                'locked': True,
                'vaultLocked': True,
            }
    return pub


def run_editorial_pipeline(
    *,
    limit: int = 6,
    target_date: Optional[str] = None,
    include_past: bool = False,
    allow_ai_image: bool = True,
    fetch_rss: bool = True,
    max_tokens_budget: int = 45000,
    max_runtime_sec: int = 480,
    post_telegram: bool = False,
) -> Dict[str, Any]:
    started_mono = time.monotonic()
    deadline_mono = (started_mono + max_runtime_sec) if max_runtime_sec > 0 else None
    gm.reset_usage_stats()
    existing_raw = pro_vault.read_vault(ARTICLES_VAULT_PATH) or _load_json(ARTICLES_PATH) or {}
    existing_list: List[Dict[str, Any]] = existing_raw.get('articles') or []
    existing_by_slug = {a['slug']: a for a in existing_list if isinstance(a, dict) and a.get('slug')}
    existing_by_match: Dict[Tuple[str, str, str, str], Dict[str, Any]] = {}
    for a in existing_list:
        if isinstance(a, dict) and a.get('home') and a.get('away'):
            mk = _match_dedup_key(a)
            prev_mk = existing_by_match.get(mk)
            if not prev_mk or (prev_mk.get('writerModel') in (None, '', 'pickly-data-desk') and a.get('writerModel') not in (None, '', 'pickly-data-desk')):
                existing_by_match[mk] = a

    candidates = collect_story_candidates(
        target_date=target_date,
        include_past=include_past,
        fetch_rss=fetch_rss,
    )
    if not candidates:
        return {'generated': 0, 'total': len(existing_list), 'telegram_sent': 0, 'tokenStats': gm.get_usage_stats()}

    # Pre-filter fixtures already written by a real Gemini model BEFORE calling Decision 1 (saves tokens!)
    fresh_candidates = []
    seen_fresh_keys = set()
    for c in candidates:
        c_slug = slugify(f"{c['date']}-{c['sport']}-{c['home']}-vs-{c['away']}")
        c_key = _match_dedup_key(c)
        prev = existing_by_slug.get(c_slug) or existing_by_match.get(c_key)
        if prev and prev.get('writerModel') not in (None, '', 'pickly-data-desk'):
            continue
        if c_key in seen_fresh_keys:
            continue
        seen_fresh_keys.add(c_key)
        fresh_candidates.append(c)

    if not fresh_candidates:
        return {'generated': 0, 'total': len(existing_list), 'telegram_sent': 0, 'tokenStats': gm.get_usage_stats()}

    chosen = select_stories_with_manager(fresh_candidates, limit=limit)
    now_iso = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    new_articles: List[Dict[str, Any]] = []

    for idx, d in enumerate(chosen):
        slug = slugify(f"{d['date']}-{d['sport']}-{d['home']}-vs-{d['away']}")
        m_key = _match_dedup_key(d)
        prev = existing_by_slug.get(slug) or existing_by_match.get(m_key)
        if prev and prev.get('writerModel') not in (None, '', 'pickly-data-desk'):
            continue
        if prev and prev.get('slug') and prev['slug'] != slug:
            slug = prev['slug']

        # Enforce hard per-run token budget and wall-clock deadline so newsroom never stalls CI
        used_so_far = gm.get_usage_stats()['totalTokens']
        within_budget = (max_tokens_budget <= 0) or (used_so_far < max_tokens_budget)
        within_deadline = deadline_mono is None or time.monotonic() < deadline_mono
        within_ai_budget = within_budget and within_deadline
        # Selective Google Search Grounding: top 3 headline stories or any fixture without free RSS news
        want_search = (idx < 3) or not bool(d.get('newsSnippets'))
        print(
            f"[editorial] ({idx + 1}/{len(chosen)}) {d['home']} vs {d['away']} "
            f"(ai={within_ai_budget}, tokens={used_so_far}, elapsed={time.monotonic() - started_mono:.1f}s)",
            flush=True,
        )

        draft = (
            write_article(d, use_google_search=want_search)
            if within_ai_budget
            else _build_data_driven_article(d)
        )
        cover_rel, cover_source = create_article_cover(
            d, slug, allow_ai_image=(allow_ai_image and within_ai_budget and (deadline_mono is None or time.monotonic() < deadline_mono)),
        )

        # Build clean article object and enforce strict zero-em-dash sanitization
        flat_text = draft.get('headline', '') + '\n' + draft.get('deck', '') + '\n' + '\n'.join(
            p for sec in (draft.get('sections') or []) for p in (sec.get('paragraphs') or [])
        )
        if deadline_mono is None or time.monotonic() < deadline_mono:
            qa = gm.review_article(flat_text, json.dumps({
                'home': d['home'], 'away': d['away'], 'league': d['league'],
                'line': d.get('line'), 'odds': d.get('odds'), 'coverage': d.get('coverage'),
            }, ensure_ascii=False))
        else:
            qa = {'source': 'deadline-fallback', 'publishReady': True}

        words = len(flat_text.split())
        read_min = max(2, round(words / 210))

        # Attach key stats grid for frontend display
        cov = d.get('coverage') or {}
        key_metrics: List[Dict[str, str]] = []
        if d.get('line') is not None:
            key_metrics.append({'label': 'Bookmaker Line', 'value': f"{d['line']} ({str(d.get('bookmaker', 'Pinnacle')).title()})"})
        elif d.get('market') == 'btts':
            key_metrics.append({'label': 'Market', 'value': 'BTTS'})
        if d.get('expectedTotal') is not None:
            key_metrics.append({'label': 'Model Projection', 'value': str(d['expectedTotal'])})
        if cov.get('combinedPct') is not None:
            key_metrics.append({'label': 'H2H + Recent Cover', 'value': f"{cov.get('combinedHits', 0)}/{cov.get('combinedN', 0)} ({cov['combinedPct']:.0f}%)"})
        if cov.get('h2hN'):
            key_metrics.append({'label': 'H2H Cover', 'value': f"{cov.get('h2hHits', 0)}/{cov['h2hN']} ({cov.get('h2hPct', 0):.0f}%)"})
        if d.get('droppingOdds') and d['droppingOdds'].get('dropPct') is not None:
            key_metrics.append({'label': 'Market Move', 'value': f"-{abs(float(d['droppingOdds']['dropPct'])):.0f}% drop"})
        if d.get('availability'):
            av_home = [x for x in (d['availability'].get('homeAbsences') or d['availability'].get('home') or []) if isinstance(x, dict) and str(x.get('status') or '').lower() != 'plays']
            av_away = [x for x in (d['availability'].get('awayAbsences') or d['availability'].get('away') or []) if isinstance(x, dict) and str(x.get('status') or '').lower() != 'plays']
            cnt = len(av_home) + len(av_away)
            if cnt:
                key_metrics.append({'label': 'Injury Alerts', 'value': f"{cnt} out/doubtful"})

        article = sanitize_article_obj({
            'id': hashlib.sha1(slug.encode('utf-8')).hexdigest()[:12],
            'slug': slug,
            'date': d['date'],
            'time': d.get('time') or '',
            'publishedAt': now_iso,
            'sport': d['sport'],
            'league': d['league'],
            'home': d['home'],
            'away': d['away'],
            'headline': draft.get('headline') or f"{d['home']} vs {d['away']} Match Preview",
            'deck': draft.get('deck') or '',
            'tacticalAngle': draft.get('tacticalAngle') or '',
            'quickVerdict': draft.get('quickVerdict') or '',
            'riskNote': draft.get('riskNote') or '',
            'keyTakeaways': (draft.get('keyTakeaways') or [])[:5],
            'sections': draft.get('sections') or [],
            'verdictSummary': draft.get('verdictSummary') or '',
            'pl': draft.get('pl') if isinstance(draft.get('pl'), dict) else None,
            'keyMetrics': key_metrics[:5],
            'availability': d.get('availability'),
            'droppingOdds': d.get('droppingOdds'),
            'coverPath': cover_rel,
            'coverSource': cover_source,
            'readingTimeMin': read_min,
            'writerModel': draft.get('writerModel') or 'pickly-data-desk',
            'decisionManager': d.get('decisionManager'),
            'editorialQa': qa,
            'modelPick': {
                'grade': d.get('grade') or 'B',
                'market': d.get('market') or 'over_under',
                'pickLabel': d.get('pickLabel') or '',
                'line': d.get('line'),
                'odds': d.get('odds'),
                'bookmaker': d.get('bookmaker'),
                'edgePct': d.get('edgePct'),
                'evPct': d.get('evPct'),
                'modelProbPct': d.get('modelProbPct'),
            },
        })
        existing_by_slug[slug] = article
        existing_by_match[m_key] = article
        new_articles.append(article)

    # Sort newest first and cap archive size
    merged = sorted(
        existing_by_slug.values(),
        key=lambda a: (str(a.get('date') or ''), str(a.get('publishedAt') or '')),
        reverse=True,
    )[:MAX_STORED_ARTICLES]

    token_stats = gm.get_usage_stats()
    ARTICLES_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        'updatedAt': now_iso,
        'count': len(merged),
        'lastRunTokenStats': token_stats,
        'articles': merged,
    }
    if pro_vault.is_vault_active():
        pro_vault.write_vault(ARTICLES_VAULT_PATH, payload)
        public_payload = _redact_articles_for_public(payload)
    else:
        public_payload = payload

    tmp = ARTICLES_PATH.with_suffix('.tmp')
    tmp.write_text(json.dumps(public_payload, ensure_ascii=False, indent=2), encoding='utf-8')
    os.replace(tmp, ARTICLES_PATH)

    tg_sent = post_telegram_teasers(new_articles) if post_telegram else 0
    return {
        'generated': len(new_articles),
        'total': len(merged),
        'telegram_sent': tg_sent,
        'tokenStats': token_stats,
    }


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description='Pickly AI Editorial Agent (Gemini 4 + Decision 1 + Nano Banana 2.1)')
    ap.add_argument('--limit', type=int, default=10, help='Number of daily articles to publish')
    ap.add_argument('--date', default='', help='Optional minimum date YYYY-MM-DD')
    ap.add_argument('--include-past', action='store_true', help='Allow past dates when no upcoming fixtures exist')
    ap.add_argument('--no-ai-image', action='store_true', help='Use local Pillow Matchday covers only')
    ap.add_argument('--no-rss', action='store_true', help='Skip live public sports RSS news fetch')
    ap.add_argument('--max-tokens-budget', type=int, default=75000, help='Hard per-run token budget ceiling')
    ap.add_argument('--max-runtime-sec', type=int, default=480, help='Hard wall-clock deadline before deterministic fallback')
    ap.add_argument('--telegram', action='store_true', help='Post teasers linking to Pickly on Telegram')
    args = ap.parse_args(argv)

    st = run_editorial_pipeline(
        limit=max(1, min(16, args.limit)),
        target_date=args.date.strip() or None,
        include_past=args.include_past,
        allow_ai_image=not args.no_ai_image,
        fetch_rss=not args.no_rss,
        max_tokens_budget=max(0, args.max_tokens_budget),
        max_runtime_sec=max(0, args.max_runtime_sec),
        post_telegram=args.telegram,
    )
    ts = st.get('tokenStats') or {}
    print(
        f"editorial_agent: generated={st['generated']}, total={st['total']}, "
        f"telegram_sent={st['telegram_sent']}, "
        f"tokens={ts.get('totalTokens', 0)} (in={ts.get('inputTokens', 0)}, out={ts.get('outputTokens', 0)}), "
        f"calls=text:{ts.get('textCalls', 0)}/dec:{ts.get('decisionCalls', 0)}/img:{ts.get('imageCalls', 0)}, "
        f"models={ts.get('modelsUsed', {})}"
    )
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
