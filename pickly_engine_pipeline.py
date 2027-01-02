#!/usr/bin/env python3
"""PicklyPro Engine Pipeline — 100% Forebet-free, Livesport-first.

Discovers every upcoming match of the day across any active head-to-head sport
on Livesport via pure-HTTP structured feeds (no Selenium, no Puppeteer, no
Forebet, no Cloudflare bypass), fetches full last-10+ overall/venue/surface/H2H
history and league standings for every match, runs the sport-specific
PicklyPro Quantitative Prediction Engine, enriches with Pinnacle / Livesport /
Superbet / SofaScore odds + SofaScore Fan Vote + optional AI analysis, and
writes 100% backward-compatible JSON/CSV outputs for PicklyPro.

Output file convention (no double-loading):
  - Core 8 sports (football, basketball, volleyball, handball, hockey, tennis,
    baseball, rugby): results/matches_<date>_<sport>_forebet.json
                      outputs/forebet_<sport>_<date>.csv
  - table_tennis + extended sports:
                      results/matches_<date>_<sport>_pickly.json
                      outputs/pickly_<sport>_<date>.csv
  - Summary always:   outputs/pickly_summary_<sport>_<date>.json
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import h2h_summary as _h2hs
import livesport_feed_client as lfc
import pickly_prediction_engine as ppe
import recency
import russia_filter

SOURCE = 'pickly_engine'
ENGINE_VERSION = 'pickly_v2'
PRIMARY_BOOKMAKER = 'pinnacle'
LIVESPORT_FALLBACK_BOOKMAKERS = [
    b.strip() for b in os.getenv('PICKLY_LS_BOOKMAKERS', 'nordic_bet,bet365,william_hill,unibet,1xbet').split(',') if b.strip()
]
EMAIL_ENABLED_SPORTS = lfc.CORE_FOREBET_COMPAT_SPORTS | frozenset({'mma', 'boxing'})

# Scoring weights (sum = 1.0; normalized over available components).
# pickly_v2 ('forebet' slot) is the primary calibrated model; secondary signals
# act as light confirmation without double-counting or inflating 3-way probabilities.
WEIGHTS: Dict[str, float] = {
    'forebet': 0.62,
    'odds': 0.14,
    'form': 0.10,
    'h2h': 0.08,
    'sofascore': 0.06,
}
TENNIS_WEIGHTS: Dict[str, float] = {
    'forebet': 0.48,
    'form': 0.16,
    'surface': 0.14,
    'opponent': 0.08,
    'odds': 0.07,
    'h2h': 0.04,
    'sofascore': 0.03,
}
H2H_MIN_MATCHES = 2

DEFAULT_MIN_SCORE = float(os.getenv('PICKLY_MIN_SCORE', os.getenv('FOREBET_MIN_SCORE', '50')))
MIN_SCORE_BY_SPORT: Dict[str, float] = {
    'tennis': float(os.getenv('PICKLY_MIN_SCORE_TENNIS', '51')),
    'football': float(os.getenv('PICKLY_MIN_SCORE_FOOTBALL', '0')),
}
for _sp in lfc.LIVESPORT_SPORTS:
    MIN_SCORE_BY_SPORT.setdefault(
        _sp, float(os.getenv(f'PICKLY_MIN_SCORE_{_sp.upper()}', '0'))
    )

TENNIS_FORM_GATE = os.getenv('PICKLY_TENNIS_FORM_GATE', os.getenv('FOREBET_TENNIS_FORM_GATE', '0')) == '1'
FORM_GATE_SPORTS = {s.strip() for s in os.getenv('PICKLY_FORM_GATE_SPORTS', '').split(',') if s.strip()}
FAV_ODDS_GATE = os.getenv('PICKLY_FAV_ODDS_GATE', '1').strip().lower() not in ('0', 'false', 'no')
AI_ANALYSIS_MAX_PER_SPORT = int(os.getenv('PICKLY_AI_MAX_PER_SPORT', '60'))
SOFASCORE_MAX_PER_SPORT = int(os.getenv('PICKLY_SOFASCORE_MAX', '400'))
SOFASCORE_DEEP_MAX_PER_SPORT = int(os.getenv('PICKLY_SS_DEEP_MAX', '200'))
DECISION_MAX_PER_SPORT = int(os.getenv('PICKLY_DECISION_MAX', '40'))
JOB_LIMIT_SECONDS = int(os.getenv('FOREBET_JOB_LIMIT_SECONDS', str(int(3.2 * 3600))))
OUTPUT_RESERVE_SECONDS = int(os.getenv('FOREBET_OUTPUT_RESERVE_SECONDS', str(12 * 60)))
ENRICH_TIME_BUDGET_SECONDS = int(os.getenv('PICKLY_ENRICH_BUDGET_SECONDS', str(int(3.0 * 3600))))
DISPLAY_TZ = os.getenv('FOREBET_DISPLAY_TZ', 'Europe/Warsaw')

_PINNACLE_API = 'https://guest.api.arcadia.pinnacle.com/0.1'
_PINNACLE_KEY = os.getenv('PINNACLE_GUEST_KEY', 'CmX2KcMrXuFmNg6YFbmTxE0y9CIrOi0R')
_PINNACLE_CACHE: Dict[str, List[Dict[str, Any]]] = {}
_PIN_LOOKUP_CACHE: Dict[Tuple[str, str, str, Optional[str]], Optional[Dict[str, Any]]] = {}
_SUPERBET_CACHE: Dict[str, Any] = {}
_SS_EVENT_CACHE: Dict[int, Optional[Dict[str, Any]]] = {}


def enrich_deadline(now: Optional[float] = None) -> Tuple[float, str]:
    now = now if now is not None else time.time()
    raw = os.getenv('JOB_START_TS', '').strip()
    if not raw.isdigit():
        return now + ENRICH_TIME_BUDGET_SECONDS, 'staly budzet'
    by_job = int(raw) + JOB_LIMIT_SECONDS - OUTPUT_RESERVE_SECONDS
    if 'PICKLY_ENRICH_BUDGET_SECONDS' in os.environ:
        by_budget = now + ENRICH_TIME_BUDGET_SECONDS
        if by_budget < by_job:
            return by_budget, 'staly budzet (env)'
    return by_job, 'deadline joba'


def _american_to_decimal(p: Any) -> Optional[float]:
    try:
        v = float(p)
    except (TypeError, ValueError):
        return None
    return round(1.0 + (v / 100.0 if v > 0 else 100.0 / -v), 3) if v else None


_GENERIC_TOKENS = frozenset({
    'fc', 'sc', 'ac', 'as', 'if', 'ff', 'sk', 'bk', 'cf', 'cd', 'ca', 'club',
    'team', 'city', 'united', 'women', 'men', 'youth', 'reserve', 'academy',
    'fk', 'nk', 'ks', 'mks', 'rc', 'ud', 'rcd', 'ssc', 'bsc', 'bv', 'the', 'and',
})


def _name_tokens(name: str) -> set:
    import unicodedata
    s = unicodedata.normalize('NFKD', str(name or '')).encode('ascii', 'ignore').decode('ascii').lower()
    s = re.sub(r'[^a-z0-9\s-]', ' ', s)
    parts = [p for p in re.split(r'[\s-]+', s) if p]
    toks = {p for p in parts if len(p) >= 4 and p not in _GENERIC_TOKENS}
    if not toks:
        toks = {p for p in parts if len(p) >= 2 and p not in _GENERIC_TOKENS}
    return toks


def _token_overlap(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    hits = sum(
        1 for x in a
        if any(x == y or (len(x) >= 5 and y.startswith(x)) or (len(y) >= 5 and x.startswith(y)) for y in b)
    )
    return hits / min(len(a), len(b))


def _pinnacle_index(sport: str) -> List[Dict[str, Any]]:
    if sport in _PINNACLE_CACHE:
        return _PINNACLE_CACHE[sport]
    sid = (lfc.LIVESPORT_SPORTS.get(sport) or {}).get('pinnacle')
    rows: List[Dict[str, Any]] = []
    if sid:
        try:
            from curl_cffi import requests as cr
            hdr = {'X-API-Key': _PINNACLE_KEY, 'Referer': 'https://www.pinnacle.com/'}
            mus = cr.get(f'{_PINNACLE_API}/sports/{sid}/matchups?withSpecials=false',
                         headers=hdr, impersonate='chrome124', timeout=40).json()
            mks = cr.get(f'{_PINNACLE_API}/sports/{sid}/markets/straight?primaryOnly=true',
                         headers=hdr, impersonate='chrome124', timeout=40).json()
            prices: Dict[int, Dict[str, float]] = {}
            for mk in mks if isinstance(mks, list) else []:
                if mk.get('type') != 'moneyline' or mk.get('period') != 0 or mk.get('isAlternate'):
                    continue
                pr = {
                    p['designation']: _american_to_decimal(p.get('price'))
                    for p in mk.get('prices', []) if p.get('designation')
                }
                if pr.get('home') and pr.get('away'):
                    prices[mk['matchupId']] = pr
            for mu in mus if isinstance(mus, list) else []:
                pr = prices.get(mu.get('id'))
                parts = {p.get('alignment'): p.get('name') for p in mu.get('participants') or []}
                h, a = parts.get('home'), parts.get('away')
                if not pr or not h or not a or '(' in h:
                    continue
                rows.append({
                    'home': h,
                    'away': a,
                    'th': _name_tokens(h),
                    'ta': _name_tokens(a),
                    'start': str(mu.get('startTime'))[:10],
                    'start_full': mu.get('startTime'),
                    'prices': pr,
                })
            print(f"   📌 Pinnacle {sport}: {len(rows)} meczów z kursami")
        except Exception as e:
            print(f"   ⚠️ Pinnacle {sport} niedostępny: {type(e).__name__}")
    _PINNACLE_CACHE[sport] = rows
    return rows


def pinnacle_odds(home: str, away: str, sport: str, date_str: Optional[str]) -> Optional[Dict[str, Any]]:
    key = (home, away, sport, date_str)
    if key not in _PIN_LOOKUP_CACHE:
        _PIN_LOOKUP_CACHE[key] = _pinnacle_odds_uncached(home, away, sport, date_str)
    v = _PIN_LOOKUP_CACHE[key]
    return dict(v) if v else None


def _pinnacle_odds_uncached(home: str, away: str, sport: str, date_str: Optional[str]) -> Optional[Dict[str, Any]]:
    th, ta = _name_tokens(home), _name_tokens(away)
    best, best_s, flip = None, 0.0, False
    for ev in _pinnacle_index(sport):
        if date_str and ev['start']:
            try:
                if abs((datetime.strptime(ev['start'], '%Y-%m-%d') - datetime.strptime(date_str, '%Y-%m-%d')).days) > 1:
                    continue
            except ValueError:
                pass
        d = min(_token_overlap(th, ev['th']), _token_overlap(ta, ev['ta']))
        r = min(_token_overlap(th, ev['ta']), _token_overlap(ta, ev['th']))
        s, f = (d, False) if d >= r else (r, True)
        if s > best_s:
            best, best_s, flip = ev, s, f
    if not best or best_s < 0.5:
        return None
    p = best['prices']
    h, a = (p['away'], p['home']) if flip else (p['home'], p['away'])
    return {
        'home_odds': h,
        'draw_odds': p.get('draw'),
        'away_odds': a,
        'bookmaker': 'Pinnacle',
        'odds_source': PRIMARY_BOOKMAKER,
        'reason': None,
        'kickoff_utc': best.get('start_full'),
    }


def _load_superbet_index_clean(date_str: str, sport: str) -> List[Dict[str, Any]]:
    """Fetch Superbet prematch index for one sport without importing forebet_pipeline."""
    cache_key = (date_str, sport)
    if cache_key in _SUPERBET_CACHE:
        return _SUPERBET_CACHE[cache_key]
    rows: List[Dict[str, Any]] = []
    try:
        from curl_cffi import requests as cr
        from tools import coupon_builder as cb
        sid = cb.SUPERBET_SPORT_ID.get(sport)
        if sid is None:
            _SUPERBET_CACHE[cache_key] = rows
            return rows
        url = (
            f'{cb.SUPERBET_OFFER}?currentStatus=active&offerState=prematch'
            f'&startDate={date_str}+00:00:00&endDate={date_str}+23:59:59&sportId={sid}'
        )
        data = None
        for imp in ('chrome124', 'chrome120', 'safari17_0'):
            try:
                data = cr.get(url, impersonate=imp, timeout=20).json().get('data') or []
                break
            except Exception:
                pass
        for ev in data or []:
            parts = re.split(r'[·\u00b7]', str(ev.get('matchName') or ''))
            if len(parts) != 2:
                continue
            prices: Dict[str, Any] = {}
            for od in ev.get('odds') or []:
                if od.get('code') in ('1', 'X', '2') and od.get('status') == 'active' \
                        and re.search(r'mecz|zwyci', str(od.get('marketName')), re.I):
                    prices.setdefault(od['code'], od.get('price'))
            if prices.get('1') and prices.get('2'):
                rows.append({
                    'home': parts[0].strip(),
                    'away': parts[1].strip(),
                    'th': _name_tokens(parts[0]),
                    'ta': _name_tokens(parts[1]),
                    'prices': prices,
                })
    except Exception:
        pass
    _SUPERBET_CACHE[cache_key] = rows
    return rows


def superbet_odds(home: str, away: str, sport: str, date_str: Optional[str]) -> Optional[Dict[str, Any]]:
    if not date_str:
        return None
    th, ta = _name_tokens(home), _name_tokens(away)
    best, best_s, flip = None, 0.0, False
    for ev in _load_superbet_index_clean(date_str, sport):
        d = min(_token_overlap(th, ev['th']), _token_overlap(ta, ev['ta']))
        r = min(_token_overlap(th, ev['ta']), _token_overlap(ta, ev['th']))
        s, f = (d, False) if d >= r else (r, True)
        if s > best_s:
            best, best_s, flip = ev, s, f
    if not best or best_s < 0.5:
        return None
    p = best['prices']
    h, a = (p.get('2'), p.get('1')) if flip else (p.get('1'), p.get('2'))
    if not h or not a:
        return None
    return {
        'home_odds': h,
        'draw_odds': p.get('X'),
        'away_odds': a,
        'bookmaker': 'Superbet',
        'odds_source': 'superbet',
        'reason': None,
    }


def _name_overlap_pair(a: str, b: str) -> float:
    return recency.name_overlap(a or '', b or '')


_GENDER_WOMEN_TOKENS = frozenset({
    'k', 'w', 'f', 'women', 'woman', 'ladies', 'fem', 'femenino', 'damen', 'kobiety', 'frauen', 'dames',
})
_CLUB_NOISE_TOKENS = frozenset({
    'fc', 'sc', 'ac', 'as', 'ks', 'mks', 'gks', 'vc', 'bc', 'hc', 'hbc', 'sk',
    'fk', 'nk', 'bk', 'if', 'cf', 'cd', 'ca', 'ud', 'rcd', 'ssc', 'bsc', 'ec',
    'kv', 'ok', 'vk', 'kk', 'rk', 'club', 'team', 'volleyball', 'handball',
    'basketball', 'hockey', 'united', 'city', 'sport', 'sports',
})


def _clean_team_for_match(name: str) -> Tuple[str, bool]:
    """Return (cleaned_ascii_name, is_women_team) for robust cross-source matching."""
    import unicodedata
    s = unicodedata.normalize('NFKD', str(name or '')).encode('ascii', 'ignore').decode('ascii').lower()
    s = re.sub(r'[^a-z0-9\s]', ' ', s)
    parts = [p for p in s.split() if p]
    is_women = any(p in _GENDER_WOMEN_TOKENS for p in parts)
    cleaned = [p for p in parts if p not in _GENDER_WOMEN_TOKENS and p not in _CLUB_NOISE_TOKENS]
    if not cleaned:
        cleaned = [p for p in parts if p not in _GENDER_WOMEN_TOKENS]
    return ' '.join(cleaned), is_women


def _verify_team_sim(raw_a: str, raw_b: str) -> float:
    from difflib import SequenceMatcher
    clean_a, fem_a = _clean_team_for_match(raw_a)
    clean_b, fem_b = _clean_team_for_match(raw_b)
    if fem_a != fem_b:
        return 0.0
    ov_raw = _name_overlap_pair(raw_a, raw_b)
    ta, tb = _name_tokens(clean_a), _name_tokens(clean_b)
    ov_tok = _token_overlap(ta, tb)
    seq = SequenceMatcher(None, clean_a, clean_b).ratio() if (len(clean_a) >= 4 and len(clean_b) >= 4) else 0.0
    return max(ov_raw, ov_tok, seq)


def _verify_sofascore_event(event_id: int, home_team: str, away_team: str,
                            date_str: Optional[str] = None, max_days_off: int = 2) -> Optional[str]:
    if event_id not in _SS_EVENT_CACHE:
        try:
            from sofascore_scraper import _api_get_json
            data = _api_get_json(f'https://api.sofascore.com/api/v1/event/{event_id}')
            _SS_EVENT_CACHE[event_id] = (data or {}).get('event') if isinstance(data, dict) else None
        except Exception:
            return None
    ev = _SS_EVENT_CACHE.get(event_id)
    if not ev:
        return None
    ss_home = str((ev.get('homeTeam') or {}).get('name') or '')
    ss_away = str((ev.get('awayTeam') or {}).get('name') or '')
    if not ss_home or not ss_away:
        return None
    direct = min(_verify_team_sim(home_team, ss_home), _verify_team_sim(away_team, ss_away))
    rev = min(_verify_team_sim(home_team, ss_away), _verify_team_sim(away_team, ss_home))
    best = max(direct, rev)

    date_ok_tight = False
    ts = ev.get('startTimestamp')
    if date_str and ts:
        try:
            ss_date = datetime.fromtimestamp(int(ts), timezone.utc).date()
            want = datetime.strptime(date_str, '%Y-%m-%d').date()
            diff_days = abs((ss_date - want).days)
            if diff_days > max_days_off:
                return None
            date_ok_tight = diff_days <= 1
        except (TypeError, ValueError):
            pass

    if best < 0.45:
        if best >= 0.35 and date_ok_tight:
            try:
                from sofascore_scraper import teams_match
                d_ok = teams_match(home_team, ss_home) and teams_match(away_team, ss_away)
                r_ok = teams_match(home_team, ss_away) and teams_match(away_team, ss_home)
                if not (d_ok or r_ok):
                    return None
                orient = 'direct' if d_ok else 'reversed'
                return orient
            except Exception:
                return None
        return None
    return 'direct' if direct >= rev else 'reversed'


def _orient_fan_vote(vote: Dict[str, Any], home_team: str, away_team: str,
                     date_str: Optional[str] = None) -> None:
    if not vote.get('sofascore_found'):
        return
    hp = vote.get('sofascore_home_win_prob')
    ap = vote.get('sofascore_away_win_prob')
    if hp is None or ap is None:
        return
    url = vote.get('sofascore_url') or ''
    m = re.search(r'/match/(\d+)', str(url))
    if not m:
        vote['sofascore_orientation'] = 'unknown'
        return
    verdict = _verify_sofascore_event(int(m.group(1)), home_team, away_team, date_str=date_str)
    if verdict is None:
        for k in ('sofascore_home_win_prob', 'sofascore_away_win_prob',
                  'sofascore_draw_prob', 'sofascore_total_votes'):
            vote[k] = None
        vote['sofascore_found'] = False
        vote['sofascore_skip_reason'] = 'zly_mecz'
        vote['sofascore_orientation'] = 'mismatch'
        return
    vote['sofascore_orientation'] = verdict
    if verdict == 'reversed':
        vote['sofascore_home_win_prob'] = ap
        vote['sofascore_away_win_prob'] = hp


def resolve_odds_sofascore(home_team: str, away_team: str, sport: str,
                           date_str: Optional[str] = None) -> Dict[str, Any]:
    out: Dict[str, Any] = {
        'home_odds': None, 'draw_odds': None, 'away_odds': None,
        'bookmaker': None, 'odds_source': None, 'reason': None,
    }
    try:
        from sofascore_scraper import search_event_via_api, get_odds_via_api, is_sofascore_unreachable
        if is_sofascore_unreachable():
            out['reason'] = 'sofascore_unreachable'
            return out
        event_id = search_event_via_api(home_team, away_team, sport=sport, date_str=date_str)
        if not event_id:
            out['reason'] = 'sofascore_brak_eventu'
            return out
        verdict = _verify_sofascore_event(event_id, home_team, away_team, date_str=date_str)
        if verdict is None:
            out['reason'] = 'sofascore_zle_dopasowanie'
            return out
        res = get_odds_via_api(event_id) or {}
        if not res.get('odds_found'):
            out['reason'] = 'sofascore_bez_kursow'
            return out
        h, a = res.get('home_odds'), res.get('away_odds')
        if verdict == 'reversed':
            h, a = a, h
        out.update({
            'home_odds': h,
            'draw_odds': res.get('draw_odds'),
            'away_odds': a,
            'bookmaker': res.get('bookmaker') or 'SofaScore',
            'odds_source': 'sofascore',
        })
    except Exception as e:
        out['reason'] = f'sofascore_blad: {type(e).__name__}'
    return out


def resolve_odds(
    event_id: str,
    sport: str,
    home_team: str,
    away_team: str,
    date_str: str,
    bulk_entry: Optional[Dict[str, Any]] = None,
    use_sofascore: bool = True,
) -> Dict[str, Any]:
    """Resolve odds: Pinnacle API -> Livesport GraphQL -> Superbet -> Livesport Bulk -> SofaScore."""
    out: Dict[str, Any] = {
        'home_odds': None, 'draw_odds': None, 'away_odds': None,
        'opening_home': (bulk_entry or {}).get('opening_home'),
        'opening_draw': (bulk_entry or {}).get('opening_draw'),
        'opening_away': (bulk_entry or {}).get('opening_away'),
        'bookmaker': None, 'odds_source': None, 'reason': None,
        'kickoff_utc': None,
    }

    # 1. Pinnacle direct API (sharpest benchmark)
    pin = pinnacle_odds(home_team, away_team, sport, date_str)
    if pin and pin.get('home_odds') and pin.get('away_odds'):
        out.update(pin)
        return out

    # 2. Livesport GraphQL (Pinnacle first, then sharp fallbacks)
    try:
        from livesport_odds_api import LivesportOddsAPI
        ls_api = LivesportOddsAPI()
        for label, books in (
            (PRIMARY_BOOKMAKER, [PRIMARY_BOOKMAKER]),
            ('livesport', LIVESPORT_FALLBACK_BOOKMAKERS),
        ):
            res = ls_api.get_odds_from_multiple_bookmakers(event_id, sport=sport, bookmakers=books) or {}
            if res.get('success') and res.get('home_odds') and res.get('away_odds'):
                out['home_odds'] = res.get('home_odds')
                out['draw_odds'] = res.get('draw_odds')
                out['away_odds'] = res.get('away_odds')
                out['bookmaker'] = res.get('bookmaker')
                out['odds_source'] = label
                return out
    except Exception:
        pass

    # 3. Superbet public index
    sb = superbet_odds(home_team, away_team, sport, date_str)
    if sb and sb.get('home_odds') and sb.get('away_odds'):
        out.update(sb)
        return out

    # 4. Livesport Bulk feed (fo_{sid}_{day}_2_pl_1_0)
    if bulk_entry and bulk_entry.get('home_odds') and bulk_entry.get('away_odds'):
        out['home_odds'] = bulk_entry['home_odds']
        out['draw_odds'] = bulk_entry.get('draw_odds')
        out['away_odds'] = bulk_entry['away_odds']
        out['bookmaker'] = f"Livesport (bukm. {bulk_entry.get('bookmaker_id') or '?'})"
        out['odds_source'] = 'livesport_bulk'
        return out

    # 5. SofaScore odds fallback
    if use_sofascore:
        ss = resolve_odds_sofascore(home_team, away_team, sport, date_str)
        if ss.get('home_odds') and ss.get('away_odds'):
            out.update(ss)
            return out
        out['reason'] = f"brak_kursow|{ss.get('reason') or 'sofascore_brak'}"
        return out

    out['reason'] = 'brak_kursow'
    return out


def _implied_prob(odds: Any) -> Optional[float]:
    try:
        v = float(odds)
    except (TypeError, ValueError):
        return None
    return (100.0 / v) if v > 1.0 else None


def _form_points(form: Any) -> Optional[float]:
    if not form:
        return None
    seq = [str(x).upper()[:1] for x in form if str(x).strip()]
    seq = [c for c in seq if c in ('W', 'D', 'L')]
    if not seq:
        return None
    return sum(3 if c == 'W' else (1 if c == 'D' else 0) for c in seq) / (3.0 * len(seq))


GLOBAL_MIN_ODDS: float = 1.35
try:
    from qualification_gate import (
        SPORT_MIN_ODDS as _QG_SPORT_MIN_ODDS,
        SPORT_MIN_ODDS_FALLBACK as _QG_FALLBACK,
    )
    SPORT_MIN_ODDS: Dict[str, float] = {k: max(float(v), GLOBAL_MIN_ODDS) for k, v in _QG_SPORT_MIN_ODDS.items()}
    SPORT_MIN_ODDS_FALLBACK: float = max(float(_QG_FALLBACK), GLOBAL_MIN_ODDS)
except Exception:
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


def effective_min_odds(sport: str, min_odds: float = 0.0) -> float:
    """Return effective minimum odds for *sport*, never below GLOBAL_MIN_ODDS (1.35)."""
    base = max(SPORT_MIN_ODDS.get(sport, SPORT_MIN_ODDS_FALLBACK), GLOBAL_MIN_ODDS)
    try:
        extra = float(min_odds or 0.0)
    except (TypeError, ValueError):
        extra = 0.0
    return max(base, extra)


def _odds_gate(sport: str, home_odds: Any, away_odds: Any,
               min_odds: float = GLOBAL_MIN_ODDS, max_odds: float = 0.0) -> Tuple[bool, Optional[str]]:
    import math as _math
    if home_odds is None or away_odds is None:
        return False, 'brak_kursow'
    try:
        ho, ao = float(home_odds), float(away_odds)
    except (TypeError, ValueError):
        return False, 'brak_kursow'
    if _math.isnan(ho) or _math.isnan(ao) or ho <= 1.0 or ao <= 1.0:
        return False, 'brak_kursow'
    threshold = effective_min_odds(sport, min_odds)
    if ho < threshold or ao < threshold:
        return False, 'kurs_ponizej_progu'
    if max_odds and max_odds > 0:
        if ho > max_odds and ao > max_odds:
            return False, 'kurs_powyzej_maksimum'
    return True, None


def _h2h_struct(row: Dict[str, Any]) -> Dict[str, Any]:
    home, away = row.get('home_team') or '', row.get('away_team') or ''
    s = _h2hs.summarize(row.get('h2h_last5'), home, away)
    return {**s, 'line': _h2hs.format_line(s, home, away)}


def _build_dated_form(rows: List[Dict[str, Any]], max_n: int = 10) -> Tuple[List[str], List[Dict[str, Any]]]:
    """Build matched (letters, dated_rows) so recency.apply_season never warns about mismatch."""
    dated: List[Dict[str, Any]] = []
    letters: List[str] = []
    for r in (rows or [])[:max_n]:
        res = str(r.get('result') or '').upper()[:1]
        if res not in ('W', 'D', 'L'):
            continue
        letters.append(res)
        dated.append({
            'date': r.get('date') or '',
            'result': res,
            'score': r.get('score') or '',
            'event': r.get('competition') or r.get('event') or '',
            'opponent': r.get('opponent') or '',
            'at_home': bool(r.get('at_home')),
            'comp_type': r.get('comp_type') or 'league',
        })
    return letters, dated


def _compute_h2h_stats(h2h_rows: List[Dict[str, Any]], home_team: str, away_team: str,
                       max_n: int = 10) -> Dict[str, Any]:
    sliced = [r for r in (h2h_rows or [])[:max_n] if isinstance(r, dict)]
    hw = aw = 0
    for r in sliced:
        w = r.get('winner')
        if w in ('home', 'away'):
            wname = r.get('home') if w == 'home' else r.get('away')
            oh = _name_overlap_pair(wname or '', home_team)
            oa = _name_overlap_pair(wname or '', away_team)
            if oh >= 0.4 and oh >= oa:
                hw += 1
            elif oa >= 0.4 and oa > oh:
                aw += 1
    last_date = sliced[0].get('date') if sliced else None
    last_score = sliced[0].get('score') if sliced else None
    return {
        'h2h_last5': sliced,
        'h2h_count': len(sliced),
        'home_wins_in_h2h_last5': hw,
        'away_wins_in_h2h_last5': aw,
        'last_h2h_date': last_date,
        'last_h2h_score': last_score,
    }


def apply_recency(row: Dict[str, Any], today: Optional[date] = None) -> Dict[str, Any]:
    today = today or date.today()
    eff = recency.effective_h2h(row, today)
    if eff is not None:
        row['h2h_effective_count'] = round(eff['count'], 3)
        row['h2h_effective_fav_wins'] = eff['fav_wins']
        row['h2h_effective_home_wins'] = eff['home_wins']
        row['h2h_effective_away_wins'] = eff['away_wins']
        row['h2h_stale_ignored'] = eff['ignored']
        row['h2h_all_stale'] = eff['all_stale']
        row['h2h_fresh_count'] = eff['fresh']
    cnt = row['h2h_fresh_count'] if 'h2h_fresh_count' in row else (row.get('h2h_count') or 0)
    row['h2h_neutral'] = cnt < H2H_MIN_MATCHES
    recency.apply_season(row, today)
    gap = recency.market_gap_pp(row)
    row['market_gap_pp'] = round(gap, 1) if gap is not None else None
    row['stale_model'] = gap is not None and gap > recency.STALE_MODEL_PP
    return row


def score_row(row: Dict[str, Any]) -> Dict[str, Any]:
    fav_home = row.get('favorite') == 'home'
    tennis = row.get('sport') == 'tennis'
    weights = TENNIS_WEIGHTS if tennis else WEIGHTS
    parts: Dict[str, float] = {}
    side_key = 'home' if fav_home else 'away'
    pe_sub = ((row.get('pickly_engine') or {}).get('sub_models')) or {}

    draw_raw = row.get('forebet_draw_prob')
    try:
        draw_pct = float(draw_raw) if draw_raw is not None else 0.0
    except (TypeError, ValueError):
        draw_pct = 0.0
    non_draw_scale = max(0.45, min(1.0, 1.0 - draw_pct / 100.0)) if draw_pct > 0.0 else 1.0

    fav_prob = row.get('forebet_fav_prob')
    if fav_prob is not None:
        parts['forebet'] = min(1.0, float(fav_prob) / 100.0)

    if 'h2h_effective_count' in row:
        eff = float(row.get('h2h_effective_count') or 0)
        fresh = row.get('h2h_fresh_count')
        n_ok = (fresh if fresh is not None else eff) >= H2H_MIN_MATCHES
        if eff > 0 and n_ok:
            fav_wins = float(row.get('h2h_effective_fav_wins') or 0)
            parts['h2h'] = ((fav_wins + 1.0) / (eff + 2.0)) * non_draw_scale
    else:
        h2h_total = float(row.get('h2h_count') or 0)
        if h2h_total >= H2H_MIN_MATCHES:
            fav_wins = float((row.get('home_wins_in_h2h_last5') if fav_home else row.get('away_wins_in_h2h_last5')) or 0)
            parts['h2h'] = ((fav_wins + 1.0) / (h2h_total + 2.0)) * non_draw_scale

    fav_form = (row.get('home_form') if fav_home else row.get('away_form')) or []
    dog_form = (row.get('away_form') if fav_home else row.get('home_form')) or []
    if fav_form and dog_form:
        fp, dp = _form_points(fav_form), _form_points(dog_form)
        if fp is not None and dp is not None:
            if tennis:
                parts['form'] = fp
                parts['opponent'] = 1.0 - dp
            else:
                parts['form'] = max(0.0, min(1.0, (0.5 + (fp - dp) / 2.0) * non_draw_scale))

    if tennis and not row.get('surface_form_is_proxy'):
        sf = (row.get('home_surface_form') if fav_home else row.get('away_surface_form')) or []
        sp = _form_points(sf)
        if sp is not None:
            parts['surface'] = sp

    ss_sub = pe_sub.get('sofascore') if isinstance(pe_sub.get('sofascore'), dict) else None
    if ss_sub and ss_sub.get(side_key) is not None:
        try:
            parts['sofascore'] = max(0.0, min(1.0, float(ss_sub[side_key]) / 100.0))
        except (TypeError, ValueError):
            pass
    else:
        ss_h, ss_a = row.get('sofascore_home_win_prob'), row.get('sofascore_away_win_prob')
        ss_d = row.get('sofascore_draw_prob')
        if ss_h is not None and ss_a is not None:
            try:
                two_way = (draw_pct <= 0.0) and (ss_d is None or float(ss_d or 0) <= 0.0)
                raw_ss = ppe._norm_probs(float(ss_h) / 100.0, float(ss_d or 0.0) / 100.0, float(ss_a) / 100.0, two_way=two_way)
                cal_ss = ppe._apply_temperature(raw_ss, 2.6, two_way=two_way)
                parts['sofascore'] = max(0.0, min(1.0, cal_ss[0] if fav_home else cal_ss[2]))
            except (TypeError, ValueError):
                pass

    fav_odds = row.get('home_odds') if fav_home else row.get('away_odds')
    imp = _implied_prob(fav_odds)
    mkt_sub = pe_sub.get('market') if isinstance(pe_sub.get('market'), dict) else None
    if mkt_sub and mkt_sub.get(side_key) is not None:
        try:
            parts['odds'] = max(0.0, min(1.0, float(mkt_sub[side_key]) / 100.0))
        except (TypeError, ValueError):
            if imp is not None:
                parts['odds'] = max(0.0, min(1.0, imp / 100.0))
    elif imp is not None:
        parts['odds'] = max(0.0, min(1.0, imp / 100.0))

    w_tot = sum(weights.get(k, 0.0) for k in parts)
    score = (sum(weights.get(k, 0.0) * v for k, v in parts.items()) / w_tot) if w_tot else 0.0

    row['scoring_components'] = {k: round(v, 3) for k, v in parts.items()}
    row['scoring_sources'] = len(parts)
    row['scoring_pick'] = '1' if fav_home else '2'
    row['focus_team'] = 'home' if fav_home else 'away'
    row['scoring_prob'] = round(score * 100.0, 1)
    row['advanced_score'] = round(score * 100.0, 1)

    if fav_odds:
        try:
            fo = float(fav_odds)
            row['scoring_ev'] = round(score * fo - 1.0, 3)
            row['scoring_edge'] = round(score * 100.0 - (imp or 0.0), 1)
        except (TypeError, ValueError):
            row['scoring_ev'] = None
            row['scoring_edge'] = None
    else:
        row['scoring_ev'] = None
        row['scoring_edge'] = None
    return row


def apply_qualification(row: Dict[str, Any], min_score: float, min_sources: int) -> Dict[str, Any]:
    reasons: List[str] = []
    if str(row.get('competition_type') or '').lower() == 'friendly':
        reasons.append('towarzyski')
    if row.get('forebet_prediction') == 'X':
        reasons.append('remis')
    if row.get('skip_reason'):
        reasons.append(row['skip_reason'])

    score = row.get('scoring_prob') or 0.0
    eff_min = MIN_SCORE_BY_SPORT.get(row.get('sport') or '', min_score)
    if score < eff_min:
        reasons.append(f'score_{score}<{eff_min}')

    sources = row.get('scoring_sources') or 0
    if row.get('h2h_neutral') and 'h2h' not in (row.get('scoring_components') or {}):
        sources += 1
    if sources < min_sources:
        reasons.append(f"zrodla_{row.get('scoring_sources')}<{min_sources}")

    fav_home = row.get('favorite') == 'home'
    fav_pts = _form_points(row.get('home_form') if fav_home else row.get('away_form'))
    dog_pts = _form_points(row.get('away_form') if fav_home else row.get('home_form'))
    verdict = None if (fav_pts is None or dog_pts is None) else (fav_pts > dog_pts)
    row['form_advantage'] = verdict
    sp = row.get('sport') or ''
    hard = TENNIS_FORM_GATE if sp == 'tennis' else sp in FORM_GATE_SPORTS
    if verdict is False and hard:
        reasons.append('forma_gorsza_od_przeciwnika')
    elif verdict is False:
        row['form_worse_soft'] = True
    elif verdict is None:
        row['form_unknown'] = True

    if FAV_ODDS_GATE:
        fav = row.get('favorite')
        try:
            ho, ao = float(row.get('home_odds')), float(row.get('away_odds'))
        except (TypeError, ValueError):
            ho = ao = None
        if fav in ('home', 'away') and ho and ao:
            fo, oo = (ho, ao) if fav == 'home' else (ao, ho)
            if fo > oo:
                reasons.append(f'kurs_faworyta_{fo:.2f}>{oo:.2f}')

    row['skip_reasons'] = reasons
    row['qualifies'] = not reasons
    row['email_qualifies'] = row['qualifies']
    row['channel_qualifies'] = row['qualifies'] and bool(row.get('sofascore_found'))
    return row


def run_ai_analysis(row: Dict[str, Any]) -> Dict[str, Any]:
    out = {
        'gemini_prediction': None, 'gemini_confidence': None,
        'gemini_reasoning': None, 'gemini_recommendation': None,
        'ai_provider': None,
    }
    try:
        from gemini_analyzer import analyze_match
    except Exception:
        return out

    def _fmt(seq: List[str]) -> str:
        return '-'.join(seq[:10]) if seq else 'N/A'

    pe = row.get('pickly_engine') or {}
    h_se = pe.get('home_season') or {}
    a_se = pe.get('away_season') or {}
    elo = pe.get('elo') or {}
    ss_deep = pe.get('sofascore_deep') or {}
    sos_d = pe.get('sos') or {}
    sf_d = pe.get('sport_factors') or {}
    sp_extra = ''
    if isinstance(sos_d.get('home'), dict) and isinstance(sos_d.get('away'), dict):
        sp_extra += (
            f" Opponent-adj Perf Elo: H={sos_d['home'].get('perf_elo')}(opp {sos_d['home'].get('avg_opp_elo')}) "
            f"A={sos_d['away'].get('perf_elo')}(opp {sos_d['away'].get('avg_opp_elo')})."
        )
    if isinstance(sf_d.get('tennis_deep'), dict):
        td = sf_d['tennis_deep']
        sp_extra += (
            f" Tennis: games% H={td.get('home_games_pct')} A={td.get('away_games_pct')}, "
            f"TB H={td.get('home_tiebreak_rate')} A={td.get('away_tiebreak_rate')}, "
            f"courtMin4d H={td.get('home_court_min_4d')} A={td.get('away_court_min_4d')}."
        )
    elif isinstance(sf_d.get('combat_deep'), dict):
        cd = sf_d['combat_deep']
        ch_d, ca_d = cd.get('home') or {}, cd.get('away') or {}
        sp_extra += (
            f" Combat: expMethod={cd.get('expected_method')}, "
            f"KO/Sub H={ch_d.get('ko_rate')}/{ch_d.get('sub_rate')} A={ca_d.get('ko_rate')}/{ca_d.get('sub_rate')}, "
            f"layoffDays H={ch_d.get('layoff_days')} A={ca_d.get('layoff_days')}."
        )
    elif isinstance(sf_d.get('hockey_deep'), dict):
        hd = sf_d['hockey_deep']
        sp_extra += f" Hockey: regScores={hd.get('reg_scores_used')}, b2b H={hd.get('b2b_home')} A={hd.get('b2b_away')}."
    elif isinstance(sf_d.get('basketball_deep'), dict):
        bd = sf_d['basketball_deep']
        sp_extra += f" Basketball: b2b H={bd.get('b2b_home')} A={bd.get('b2b_away')}, restShift={bd.get('rest_margin_shift')}."
    fav = 'home' if row.get('favorite') == 'home' else 'away'
    h2h_data = {
        'home_wins': row.get('home_wins_in_h2h_last5', 0),
        'away_wins': row.get('away_wins_in_h2h_last5', 0),
        'draws': max(0, (row.get('h2h_count') or 0) - (row.get('home_wins_in_h2h_last5') or 0) - (row.get('away_wins_in_h2h_last5') or 0)),
        'total': row.get('h2h_count', 0),
    }
    extra = (
        f"Source: PicklyPro Engine {ENGINE_VERSION} ({pe.get('model')}, comp={pe.get('competition_type')}). "
        f"Model: {row.get('forebet_fav_prob')}% {fav} (gap {row.get('forebet_gap')}pp), "
        f"fairOdds={pe.get('fair_odds')}, O/U={row.get('forebet_over_under')}, BTTS={row.get('forebet_btts')}, "
        f"League: {row.get('league') or 'n/a'}. "
        f"Season: H={h_se.get('wins', 0)}-{h_se.get('draws', 0)}-{h_se.get('losses', 0)} "
        f"A={a_se.get('wins', 0)}-{a_se.get('draws', 0)}-{a_se.get('losses', 0)}. "
        f"Elo: H={elo.get('home')} A={elo.get('away')}. "
        f"SofaScore avgRating: H={ss_deep.get('home_avg_rating')} A={ss_deep.get('away_avg_rating')}, "
        f"missing H={ss_deep.get('missing_home', 0)}(key={ss_deep.get('key_missing_home', 0)}) "
        f"A={ss_deep.get('missing_away', 0)}(key={ss_deep.get('key_missing_away', 0)}). "
        f"Fan Vote: {row.get('sofascore_home_win_prob')}%/{row.get('sofascore_away_win_prob')}% "
        f"({row.get('sofascore_total_votes') or 0} votes).{sp_extra}"
    )
    try:
        res = analyze_match(
            home_team=row['home_team'],
            away_team=row['away_team'],
            sport=row.get('sport', 'football'),
            h2h_data=h2h_data,
            home_form=_fmt(row.get('home_form') or []),
            away_form=_fmt(row.get('away_form') or []),
            home_form_away=_fmt(row.get('home_form_home') or []),
            away_form_away=_fmt(row.get('away_form_away') or []),
            forebet_prediction=f"{row.get('forebet_fav_prob')}% {fav} win",
            home_odds=row.get('home_odds'),
            away_odds=row.get('away_odds'),
            draw_odds=row.get('draw_odds'),
            additional_info=extra,
        ) or {}
        out['gemini_prediction'] = res.get('prediction')
        out['gemini_confidence'] = res.get('confidence')
        out['gemini_reasoning'] = res.get('reasoning')
        out['gemini_recommendation'] = res.get('recommendation')
        out['ai_provider'] = res.get('ai_provider')
    except Exception as e:
        print(f"      ⚠️ AI błąd: {type(e).__name__}: {e}")
    return out


def localize_time(row: Dict[str, Any]) -> Dict[str, Any]:
    if row.get('match_time_utc') is not None:
        return row
    t, d = row.get('match_time'), row.get('match_date')
    row['match_time_utc'] = t or ''
    row['match_date_utc'] = d or ''
    if not t or not d:
        return row
    try:
        h, mi = (int(x) for x in str(t).split(':')[:2])
        src = datetime.strptime(str(d)[:10], '%Y-%m-%d').replace(hour=h, minute=mi, tzinfo=ZoneInfo('UTC'))
        loc = src.astimezone(ZoneInfo(DISPLAY_TZ))
        row['match_date'] = loc.strftime('%Y-%m-%d')
        row['match_time'] = loc.strftime('%H:%M')
    except Exception:
        pass
    return row


def _output_paths(sport: str, date_str: str) -> Tuple[str, str]:
    if sport in lfc.CORE_FOREBET_COMPAT_SPORTS:
        return (
            os.path.join('outputs', f'forebet_{sport}_{date_str}.csv'),
            os.path.join('results', f'matches_{date_str}_{sport}_forebet.json'),
        )
    return (
        os.path.join('outputs', f'pickly_{sport}_{date_str}.csv'),
        os.path.join('results', f'matches_{date_str}_{sport}_pickly.json'),
    )


def write_outputs(rows: List[Dict[str, Any]], sport: str, date_str: str) -> Dict[str, str]:
    os.makedirs('outputs', exist_ok=True)
    os.makedirs('results', exist_ok=True)
    csv_path, json_path = _output_paths(sport, date_str)

    if rows:
        keys = sorted({k for r in rows for k in r.keys()})
        with open(csv_path, 'w', newline='', encoding='utf-8-sig') as fh:
            w = csv.DictWriter(fh, fieldnames=keys)
            w.writeheader()
            for r in rows:
                w.writerow({
                    k: (json.dumps(r.get(k), ensure_ascii=False, default=str) if isinstance(r.get(k), (list, dict)) else r.get(k))
                    for k in keys
                })
    else:
        with open(csv_path, 'w', newline='', encoding='utf-8-sig') as fh:
            fh.write('')

    frontend = {
        'date': date_str,
        'sport': sport,
        'source': SOURCE,
        'engine': ENGINE_VERSION,
        'generatedAt': datetime.now(timezone.utc).isoformat(),
        'matches': [
            {
                'homeTeam': r.get('home_team'),
                'awayTeam': r.get('away_team'),
                'time': r.get('match_time'),
                'kickoffUtc': r.get('kickoff_utc'),
                'kickoffSource': 'pinnacle' if r.get('odds_source') == PRIMARY_BOOKMAKER and r.get('kickoff_utc') else ('livesport' if r.get('kickoff_utc') else None),
                'league': r.get('league'),
                'country': r.get('country'),
                'eventId': r.get('event_id') or r.get('forebet_id'),
                'competitionType': r.get('competition_type'),
                'competitionCategory': r.get('competition_category'),
                'standingsTableId': r.get('standings_table_id'),
                'homeLeagueTableId': r.get('home_league_table_id'),
                'awayLeagueTableId': r.get('away_league_table_id'),
                'source': SOURCE,
                'matchUrl': r.get('match_url'),
                'forebetUrl': None,
                'qualifies': bool(r.get('qualifies')),
                'channelQualifies': bool(r.get('channel_qualifies')),
                'emailQualifies': bool(r.get('email_qualifies')),
                'skipReasons': r.get('skip_reasons') or [],
                'forebet': {
                    'prediction': r.get('forebet_prediction'),
                    'probability': r.get('forebet_probability'),
                    'homeProb': r.get('forebet_home_prob'),
                    'drawProb': r.get('forebet_draw_prob'),
                    'awayProb': r.get('forebet_away_prob'),
                    'exactScore': r.get('forebet_exact_score'),
                    'avgGoals': r.get('forebet_avg_goals'),
                    'overUnder': r.get('forebet_over_under'),
                    'btts': r.get('forebet_btts'),
                    'favorite': r.get('favorite'),
                    'gap': r.get('forebet_gap'),
                    'engine': ENGINE_VERSION,
                },
                'picklyEngine': r.get('pickly_engine'),
                'h2h': {
                    'total': r.get('h2h_count'),
                    'homeWins': r.get('home_wins_in_h2h_last5'),
                    'awayWins': r.get('away_wins_in_h2h_last5'),
                    'lastDate': r.get('last_h2h_date'),
                    'lastScore': r.get('last_h2h_score'),
                    'effectiveTotal': r.get('h2h_effective_count'),
                    'homeWinsEff': r.get('h2h_effective_home_wins'),
                    'awayWinsEff': r.get('h2h_effective_away_wins'),
                    'allStale': r.get('h2h_all_stale'),
                    **_h2h_struct(r),
                },
                'form': {
                    'home': r.get('home_form'),
                    'away': r.get('away_form'),
                    'homeAtHome': r.get('home_form_home'),
                    'awayAtAway': r.get('away_form_away'),
                    'homeDated': r.get('home_form_dated') or [],
                    'awayDated': r.get('away_form_dated') or [],
                    'surface': r.get('surface'),
                    'homeSurface': r.get('home_surface_form'),
                    'awaySurface': r.get('away_surface_form'),
                    'surfaceIsProxy': r.get('surface_form_is_proxy'),
                    'source': r.get('form_source'),
                    'homeSeason': r.get('home_season_form'),
                    'awaySeason': r.get('away_season_form'),
                    'homeAtHomeSeason': r.get('season_home_form'),
                    'awayAtAwaySeason': r.get('season_away_form'),
                    'homeSeasonMatches': r.get('home_season_match_count'),
                    'awaySeasonMatches': r.get('away_season_match_count'),
                    'homeSeasonStart': r.get('home_season_start'),
                    'awaySeasonStart': r.get('away_season_start'),
                    'homeClean': r.get('home_form_nf'),
                    'awayClean': r.get('away_form_nf'),
                    'homeAtHomeClean': r.get('home_form_home_nf'),
                    'awayAtAwayClean': r.get('away_form_away_nf'),
                    'homeCup': r.get('home_cup_form'),
                    'awayCup': r.get('away_cup_form'),
                    'homeCupCompetitions': r.get('home_cup_competitions'),
                    'awayCupCompetitions': r.get('away_cup_competitions'),
                    'homeCompetitions': r.get('home_form_competitions'),
                    'awayCompetitions': r.get('away_form_competitions'),
                    'friendliesExcluded': r.get('friendlies_excluded'),
                },
                'category': r.get('category'),
                'nationalFriendly': r.get('national_friendly'),
                'seasonMatchCount': r.get('season_match_count'),
                'earlySeason': r.get('early_season'),
                'seasonFormConflict': r.get('season_form_conflict'),
                'staleModel': r.get('stale_model'),
                'marketGapPp': r.get('market_gap_pp'),
                'predictionGradeRaw': r.get('prediction_grade_raw'),
                'sofascore': {
                    'found': r.get('sofascore_found'),
                    'votes': r.get('sofascore_total_votes'),
                    'homeProb': r.get('sofascore_home_win_prob'),
                    'awayProb': r.get('sofascore_away_win_prob'),
                    'url': r.get('sofascore_url'),
                    'orientation': r.get('sofascore_orientation'),
                    'unavailable': r.get('sofascore_unavailable'),
                    'skipReason': r.get('sofascore_skip_reason'),
                },
                'odds': {
                    'home': r.get('home_odds'),
                    'draw': r.get('draw_odds'),
                    'away': r.get('away_odds'),
                    'source': r.get('odds_source'),
                    'bookmaker': r.get('bookmaker'),
                    'note': r.get('odds_note'),
                    'forebet': {'home': None, 'draw': None, 'away': None},
                },
                'ai': {
                    'prediction': r.get('gemini_prediction'),
                    'confidence': r.get('gemini_confidence'),
                    'recommendation': r.get('gemini_recommendation'),
                    'reasoning': r.get('gemini_reasoning'),
                    'provider': r.get('ai_provider'),
                },
                'aiDecision': r.get('ai_decision'),
                'injuries': r.get('injuries'),
                'injuryCounts': r.get('injury_counts'),
                'scoring': {
                    'pick': r.get('scoring_pick'),
                    'prob': r.get('scoring_prob'),
                    'ev': r.get('scoring_ev'),
                    'edge': r.get('scoring_edge'),
                    'sources': r.get('scoring_sources'),
                    'components': r.get('scoring_components'),
                },
                'predictionGrade': r.get('prediction_grade'),
                'dataQuality': r.get('data_quality'),
                'sidesReversed': False,
                'oddsOrientationUnknown': False,
            }
            for r in rows
        ],
    }
    with open(json_path, 'w', encoding='utf-8') as fh:
        json.dump(frontend, fh, ensure_ascii=False, indent=2, default=str)
    return {'csv': csv_path, 'json': json_path}


def _mail_key(row: Dict[str, Any]) -> str:
    return f"{row.get('home_team')}|{row.get('away_team')}".lower()


def _load_ledger(path: str) -> Dict[str, List[str]]:
    try:
        data = json.load(open(path, encoding='utf-8'))
        if isinstance(data, dict):
            return {k: list(v) for k, v in data.items() if isinstance(v, list)}
    except (OSError, ValueError):
        pass
    return {}


def _save_ledger(path: str, ledger: Dict[str, List[str]]) -> None:
    os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(ledger, fh, ensure_ascii=False, indent=2)


INDIVIDUAL_SPORTS = ('tennis', 'table_tennis', 'badminton', 'darts', 'snooker', 'mma', 'boxing')
_CUP_COMP_TYPES = frozenset(('international_cup', 'domestic_cup', 'local_cup', 'national_official'))


def competition_category(comp_type: Optional[str]) -> str:
    """Map fine-grained competition_type into strict UI buckets: league, cup, friendly."""
    ct = str(comp_type or '').strip().lower()
    if ct == 'league':
        return 'league'
    if ct in _CUP_COMP_TYPES:
        return 'cup'
    if ct == 'friendly':
        return 'friendly'
    return 'unknown'


def _slug_part(val: Optional[str]) -> str:
    return re.sub(r'[^a-z0-9]+', '-', str(val or '').strip().lower()).strip('-')


def make_standings_table_id(
    sport: str,
    stage_id: Optional[str],
    country: Optional[str],
    league: Optional[str],
) -> str:
    """Build a stable standings table identifier for snapshot and API lookups."""
    sp = _slug_part(sport) or 'sport'
    st = re.sub(r'[^A-Za-z0-9_-]+', '', str(stage_id or '').strip())
    if st:
        return f'{sp}:{st}'
    ctry = _slug_part(country) or 'intl'
    lg = _slug_part(league) or 'general'
    return f'{sp}:{ctry}:{lg}'


def write_standings_snapshot(tables: Dict[str, Dict[str, Any]], sport: str, date_str: str) -> str:
    """Persist collected league/cup standings tables separately from match rows."""
    os.makedirs('results', exist_ok=True)
    path = os.path.join('results', f'standings_{date_str}_{sport.lower()}.json')
    payload = {
        'date': date_str,
        'sport': sport.lower(),
        'engine': ENGINE_VERSION,
        'generatedAt': datetime.now(timezone.utc).isoformat(),
        'tables': tables,
    }
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2, default=str)
    return path


def merge_standings_files(dst_path: str, src_path: str) -> None:
    """Merge a standings snapshot artifact into dst_path, keeping the richest table per tableId."""
    dst: Dict[str, Any] = {'tables': {}}
    if os.path.exists(dst_path):
        try:
            loaded = json.load(open(dst_path, encoding='utf-8'))
            if isinstance(loaded, dict):
                dst = loaded
        except (OSError, ValueError):
            pass
    try:
        src = json.load(open(src_path, encoding='utf-8'))
    except (OSError, ValueError):
        return
    if not isinstance(src, dict):
        return

    dst_tables = dst.get('tables') if isinstance(dst.get('tables'), dict) else {}
    src_tables = src.get('tables') if isinstance(src.get('tables'), dict) else {}
    for tid, tbl in src_tables.items():
        if not isinstance(tbl, dict):
            continue
        cur = dst_tables.get(tid)
        if not isinstance(cur, dict):
            dst_tables[tid] = tbl
            continue
        cur_n = int(cur.get('rowCount') or len(cur.get('rows') or []))
        new_n = int(tbl.get('rowCount') or len(tbl.get('rows') or []))
        if new_n > cur_n or (new_n == cur_n and str(tbl.get('updatedAt') or '') >= str(cur.get('updatedAt') or '')):
            dst_tables[tid] = tbl

    dst['date'] = src.get('date') or dst.get('date')
    dst['sport'] = src.get('sport') or dst.get('sport')
    dst['engine'] = src.get('engine') or dst.get('engine') or ENGINE_VERSION
    dst['generatedAt'] = datetime.now(timezone.utc).isoformat()
    dst['tables'] = dst_tables
    os.makedirs(os.path.dirname(dst_path) or '.', exist_ok=True)
    with open(dst_path, 'w', encoding='utf-8') as fh:
        json.dump(dst, fh, ensure_ascii=False, indent=2, default=str)


def _fetch_match_bundle(
    client: lfc.LivesportFeedClient,
    match: Dict[str, Any],
    sport: str,
    tables_out: Optional[Dict[str, Dict[str, Any]]] = None,
    tables_lock: Optional[threading.Lock] = None,
    enrich_periods: bool = True,
) -> Tuple[Dict[str, Any], Dict[str, Any], Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
    eid = match['event_id']
    home, away = match['home_team'], match['away_team']
    h2h = client.fetch_h2h(eid, home, away, sport, current_surface=match.get('surface'), limit=50)
    if enrich_periods and sport in ('tennis', 'volleyball') and hasattr(client, 'enrich_bundle_period_scores'):
        try:
            client.enrich_bundle_period_scores(h2h, sport, max_per_side=8 if sport == 'tennis' else 6)
        except Exception:
            pass
    h_st = a_st = None
    if sport not in INDIVIDUAL_SPORTS:
        table = client.fetch_standings(eid, stage_id=match.get('stage_id'))
        if table:
            h_st = lfc.lookup_standing(table, home, match.get('home_id'))
            a_st = lfc.lookup_standing(table, away, match.get('away_id'))
            if tables_out is not None:
                cat = competition_category(match.get('competition_type'))
                if cat in ('league', 'cup'):
                    rows_sorted = lfc.standings_rows_sorted(table)
                    if rows_sorted:
                        tid = make_standings_table_id(sport, match.get('stage_id'), match.get('country'), match.get('league'))
                        entry = {
                            'tableId': tid,
                            'sport': sport,
                            'category': cat,
                            'competitionType': match.get('competition_type'),
                            'league': match.get('league') or '',
                            'country': match.get('country') or '',
                            'stageId': match.get('stage_id') or None,
                            'sampleEventId': eid,
                            'rowCount': len(rows_sorted),
                            'rows': rows_sorted,
                            'updatedAt': datetime.now(timezone.utc).isoformat(),
                        }
                        if tables_lock is not None:
                            with tables_lock:
                                cur = tables_out.get(tid)
                                if not cur or len(rows_sorted) >= int(cur.get('rowCount') or 0):
                                    tables_out[tid] = entry
                        else:
                            cur = tables_out.get(tid)
                            if not cur or len(rows_sorted) >= int(cur.get('rowCount') or 0):
                                tables_out[tid] = entry
        if tables_out is not None and competition_category(match.get('competition_type')) == 'cup':
            def _capture_domestic_league(
                lg_row: Optional[Dict[str, Any]],
                team_name: str,
                team_id: Optional[str],
            ) -> Optional[str]:
                if not lg_row or not lg_row.get('event_id'):
                    return None
                lg_comp = lg_row.get('competition') or ''
                lg_country = lg_row.get('country') or ''
                lg_tid = make_standings_table_id(sport, None, lg_country, lg_comp)
                lg_tbl = client.fetch_standings(lg_row['event_id'], stage_id=f'lg:{lg_tid}')
                if not lg_tbl or not lfc.lookup_standing(lg_tbl, team_name, team_id):
                    return None
                lg_rows = lfc.standings_rows_sorted(lg_tbl)
                if not lg_rows:
                    return None
                lg_entry = {
                    'tableId': lg_tid,
                    'sport': sport,
                    'category': 'league',
                    'competitionType': 'league',
                    'league': lg_comp,
                    'country': lg_country,
                    'stageId': None,
                    'sampleEventId': lg_row['event_id'],
                    'rowCount': len(lg_rows),
                    'rows': lg_rows,
                    'updatedAt': datetime.now(timezone.utc).isoformat(),
                }
                if tables_lock is not None:
                    with tables_lock:
                        cur = tables_out.get(lg_tid)
                        if not cur or len(lg_rows) >= int(cur.get('rowCount') or 0):
                            tables_out[lg_tid] = lg_entry
                else:
                    cur = tables_out.get(lg_tid)
                    if not cur or len(lg_rows) >= int(cur.get('rowCount') or 0):
                        tables_out[lg_tid] = lg_entry
                return lg_tid

            home_lg = lfc.find_latest_league_match(h2h.get('home_overall') or [])
            away_lg = lfc.find_latest_league_match(h2h.get('away_overall') or [])
            match['home_league_table_id'] = _capture_domestic_league(home_lg, home, match.get('home_id'))
            match['away_league_table_id'] = _capture_domestic_league(away_lg, away, match.get('away_id'))
    return match, h2h, h_st, a_st


def _merge_local_lineup_injury_signal(
    sport: str,
    home: str,
    away: str,
    date_str: str,
    ss_deep: Optional[Dict[str, Any]],
    root: Optional[str] = None,
    league: Optional[str] = None,
) -> Dict[str, Any]:
    """Fuse sport-isolated lineups_latest.json + availability_{date}.json into ss_deep.

    Ensures NBA/NHL/Football/Baseball/NFL key absences & goalie outs directly
    adjust PicklyPro Engine probabilities even when SofaScore Deep has no lineup.
    """
    merged: Dict[str, Any] = dict(ss_deep) if isinstance(ss_deep, dict) else {}
    if sport in INDIVIDUAL_SPORTS:
        return merged
    try:
        from tools import squad_analysis as sa
        sq = sa.analyze_squads(
            {'sport': sport, 'homeTeam': home, 'awayTeam': away, 'league': league or ''},
            date_str,
            sport,
            home,
            away,
            root=root or os.path.dirname(os.path.abspath(__file__)),
        )
    except Exception:
        return merged
    if not isinstance(sq, dict) or not sq.get('hasData'):
        return merged

    def _side_counts(side_rep: Any) -> Tuple[int, int, bool, List[Dict[str, Any]]]:
        if not isinstance(side_rep, dict):
            return 0, 0, False, []
        stars = [p for p in (side_rep.get('starsOut') or []) if isinstance(p, dict)]
        keys = [p for p in (side_rep.get('keyOut') or []) if isinstance(p, dict)]
        doubts = [p for p in (side_rep.get('doubtful') or []) if isinstance(p, dict)]
        g = side_rep.get('goalie') if isinstance(side_rep.get('goalie'), dict) else None
        g_out = bool(g and g.get('status') in ('out', 'backup'))
        players: List[Dict[str, Any]] = []
        for p in stars[:3]:
            players.append({'name': p.get('name'), 'reason': p.get('reason'), 'importance': 'star', 'status': 'out'})
        for p in keys[:3]:
            players.append({'name': p.get('name'), 'reason': p.get('reason'), 'importance': 'key', 'status': 'out'})
        for p in doubts[:2]:
            players.append({'name': p.get('name'), 'reason': p.get('reason'), 'importance': 'doubtful', 'status': 'doubtful'})
        return len(stars), len(keys), g_out, players[:6]

    h_stars, h_keys, h_goalie, h_list = _side_counts(sq.get('home'))
    a_stars, a_keys, a_goalie, a_list = _side_counts(sq.get('away'))
    h_pen = min(0.10, h_stars * 0.035 + h_keys * 0.015 + (0.045 if h_goalie else 0.0))
    a_pen = min(0.10, a_stars * 0.035 + a_keys * 0.015 + (0.045 if a_goalie else 0.0))
    local_impact = round(max(-0.10, min(0.10, a_pen - h_pen)), 4)

    existing_imp = float(merged.get('injury_impact') or 0.0)
    if abs(local_impact) > abs(existing_imp):
        merged['injury_impact'] = local_impact

    merged['available'] = True
    merged['lineup_source'] = 'lineups_sync+availability'
    merged['key_missing_home'] = max(int(merged.get('key_missing_home') or 0), h_stars + h_keys + (1 if h_goalie else 0))
    merged['key_missing_away'] = max(int(merged.get('key_missing_away') or 0), a_stars + a_keys + (1 if a_goalie else 0))
    merged['missing_home'] = max(int(merged.get('missing_home') or 0), len(h_list))
    merged['missing_away'] = max(int(merged.get('missing_away') or 0), len(a_list))
    if not isinstance(merged.get('injuries'), dict) and (h_list or a_list):
        merged['injuries'] = {'home': h_list, 'away': a_list}
    return merged


def run_sport(
    sport: str,
    date_str: str,
    max_matches: int = 0,
    min_odds: float = 0.0,
    max_odds: float = 0.0,
    min_score: Optional[float] = None,
    min_sources: int = 2,
    workers: int = 4,
    sofascore_max: int = SOFASCORE_MAX_PER_SPORT,
    use_sofascore: bool = True,
    use_ai: bool = True,
    send_email: bool = True,
    send_telegram: bool = False,
    resend: bool = False,
    include_started: bool = False,
    email_cfg: Optional[Dict[str, str]] = None,
    client: Optional[lfc.LivesportFeedClient] = None,
) -> Dict[str, Any]:
    sport = sport.lower()
    if min_score is None:
        min_score = DEFAULT_MIN_SCORE
    client = client or lfc.LivesportFeedClient()
    t_start = time.time()
    deadline, deadline_src = enrich_deadline(t_start)

    print('=' * 70)
    print(f"🚀 PICKLYPRO ENGINE ({ENGINE_VERSION}) — {sport.upper()} — {date_str}")
    print('=' * 70)

    # ── STAGE 1: Discovery & bulk preloads ──
    print('\n[1/5] Livesport — pełna lista meczów dnia (bez filtrów wstępnych)')
    all_matches = client.fetch_day_matches(sport, date_str, include_started=include_started)
    all_matches = russia_filter.filter_rows(
        all_matches, 'country', 'league', 'raw_league', 'home_team', 'away_team',
        label=f'PicklyPro {sport}', sport=sport,
    )
    print(f"   📋 Odkryto {len(all_matches)} meczów ({sport} @ {date_str})")

    if not all_matches:
        paths = write_outputs([], sport, date_str)
        summary = {
            'sport': sport, 'date': date_str, 'engine': ENGINE_VERSION,
            'total_discovered': 0, 'processed': 0, 'qualified': 0,
            'with_odds': 0, 'odds_pinnacle': 0, 'odds_livesport': 0,
            'odds_superbet': 0, 'odds_sofascore': 0, 'with_h2h': 0,
            'with_standings': 0, 'with_fanvote': 0, 'with_ai': 0,
            'budget_hit': False, 'outputs': paths,
        }
        print(f"   📋 PicklyPro Engine {sport} {date_str}: 0 meczów (z kursami=0, zakwalifikowane=0, Fan Vote=0)")
        os.makedirs('outputs', exist_ok=True)
        with open(os.path.join('outputs', f'pickly_summary_{sport}_{date_str}.json'), 'w', encoding='utf-8') as fh:
            json.dump(summary, fh, ensure_ascii=False, indent=2, default=str)
        return summary

    bulk_odds = client.fetch_day_bulk_odds(sport, date_str)
    print(f"   📋 Bulk odds (fo_): {len(bulk_odds)} meczów z kursami")
    _pinnacle_index(sport)
    elo_lookup = ppe.EloLookup.for_sport(sport)
    elo_teams = len(elo_lookup.model.ratings) if elo_lookup.model else 0
    print(f"   📊 Elo ({sport}): {elo_teams} drużyn/zawodników w pamięci")

    def _priority(m: Dict[str, Any]) -> Tuple[int, int]:
        if pinnacle_odds(m['home_team'], m['away_team'], sport, date_str):
            tier = 0
        elif m['event_id'] in bulk_odds or superbet_odds(m['home_team'], m['away_team'], sport, date_str):
            tier = 1
        else:
            tier = 2
        return (tier, m.get('kickoff_ts') or 0)

    ordered = sorted(all_matches, key=_priority)
    queue = ordered[:max_matches] if (max_matches and max_matches > 0) else ordered
    print(f"   🎯 Kolejka przetwarzania: {len(queue)}/{len(all_matches)} meczów "
          f"(deadline: {datetime.fromtimestamp(deadline, timezone.utc).strftime('%H:%M:%S')} UTC, {deadline_src})")

    # ── STAGE 2: Deep per-match HTTP scraping (batches of 25) ──
    print('\n[2/5] Pobieranie ostatnich 10+ meczów, formy dom/wyjazd, nawierzchni, H2H i tabel')
    fetched: List[Tuple[Dict[str, Any], Dict[str, Any], Optional[Dict[str, Any]], Optional[Dict[str, Any]]]] = []
    standings_tables: Dict[str, Dict[str, Any]] = {}
    tables_lock = threading.Lock()
    budget_hit = False
    batch_size = 25
    with ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
        for start in range(0, len(queue), batch_size):
            if time.time() > deadline:
                budget_hit = True
                print(f"   ⏳ Limit czasu przed batchem {start}/{len(queue)} — zapisuję to, co już mam")
                break
            batch = queue[start:start + batch_size]
            allow_periods = (deadline - time.time()) > 600
            futs = [ex.submit(_fetch_match_bundle, client, m, sport, standings_tables, tables_lock, allow_periods) for m in batch]
            for fut in as_completed(futs):
                try:
                    fetched.append(fut.result())
                except Exception as e:
                    print(f"   ⚠️ Błąd pobierania meczu: {type(e).__name__}: {e}")
            done = min(start + batch_size, len(queue))
            if done % 50 == 0 or done == len(queue):
                print(f"   ↳ Pobrano {done}/{len(queue)} (req={client.stats['requests']}, cache_tbl={client.stats['standings_hits']}, err={client.stats['errors']})")

    # ── STAGE 3: Odds + SofaScore Fan Vote + Prediction Engine ──
    print('\n[3/5] Kursy, SofaScore Fan Vote, PicklyPro Engine i scoring')
    if use_sofascore:
        try:
            import sofascore_scraper as _ss_probe
            if not _ss_probe.probe_reachable_or_disable():
                use_sofascore = False
        except Exception:
            pass

    ss_calls = 0
    ss_deep_calls = 0
    ai_calls = 0
    dec_calls = 0
    rows: List[Dict[str, Any]] = []
    today_d = date.today()
    learned_params = ppe.load_learned_params()

    for idx, (m, h2h_b, h_st, a_st) in enumerate(fetched, 1):
        home, away = m['home_team'], m['away_team']
        bulk_entry = bulk_odds.get(m['event_id'])
        odds = resolve_odds(
            m['event_id'], sport, home, away, date_str,
            bulk_entry=bulk_entry,
            use_sofascore=use_sofascore and (time.time() < deadline),
        )

        ok_odds, odds_reason = _odds_gate(sport, odds.get('home_odds'), odds.get('away_odds'), min_odds, max_odds)

        vote: Dict[str, Any] = {}
        ss_deep: Dict[str, Any] = {}
        if use_sofascore and ok_odds and ss_calls < sofascore_max and time.time() < deadline:
            try:
                import sofascore_fanvote as fanvote
                if not fanvote.is_disabled_for_run():
                    ss_calls += 1
                    vote = fanvote.get_fan_vote(home, away, sport, date_str)
                    _orient_fan_vote(vote, home, away, date_str)
                    orient = vote.get('sofascore_orientation')
                    if orient in ('direct', 'reversed') and ss_deep_calls < SOFASCORE_DEEP_MAX_PER_SPORT:
                        ss_url = str(vote.get('sofascore_url') or '')
                        hit_eid = re.search(r'/match/(\d+)', ss_url)
                        if hit_eid:
                            import sofascore_enrichment as ss_enrich
                            ev_id_int = int(hit_eid.group(1))
                            ss_deep_calls += 1
                            ss_deep = ss_enrich.fetch_deep_enrichment(
                                ev_id_int, orient, sport,
                                event_obj=_SS_EVENT_CACHE.get(ev_id_int),
                                need_h2h=not bool(h2h_b.get('h2h_overall')),
                            )
                            if ss_deep.get('ground_type') and not m.get('surface'):
                                m['surface'] = ss_deep['ground_type']
            except Exception as e:
                print(f"      ⚠️ Fan Vote / SofaScore Deep błąd ({home}): {type(e).__name__}")

        ss_deep = _merge_local_lineup_injury_signal(
            sport, home, away, date_str, ss_deep, league=m.get('league'),
        )

        pred = ppe.predict_match(
            match=m,
            h2h_bundle=h2h_b,
            home_standing=h_st,
            away_standing=a_st,
            elo_lookup=elo_lookup,
            odds=odds,
            sofascore=vote,
            today_date=today_d,
            sofascore_deep=ss_deep,
            learned_params=learned_params,
        )

        hf, hf_dated = _build_dated_form(h2h_b.get('home_overall') or [], 10)
        af, af_dated = _build_dated_form(h2h_b.get('away_overall') or [], 10)
        hhf, hhf_dated = _build_dated_form(h2h_b.get('home_venue') or [], 10)
        aaf, aaf_dated = _build_dated_form(h2h_b.get('away_venue') or [], 10)
        hsf, _ = _build_dated_form(h2h_b.get('home_surface') or [], 10)
        asf, _ = _build_dated_form(h2h_b.get('away_surface') or [], 10)
        h2h_stats = _compute_h2h_stats(h2h_b.get('h2h_overall') or [], home, away, 10)

        row: Dict[str, Any] = {
            'sport': sport,
            'source': SOURCE,
            'prediction_model': ENGINE_VERSION,
            'home_team': home,
            'away_team': away,
            'match_time': m.get('match_time'),
            'match_date': m.get('match_date') or date_str,
            'kickoff_utc': odds.get('kickoff_utc') or m.get('kickoff_utc'),
            'league': m.get('league'),
            'country': m.get('country'),
            'event_id': m.get('event_id'),
            'competition_type': m.get('competition_type'),
            'competition_category': competition_category(m.get('competition_type')),
            'standings_table_id': (
                make_standings_table_id(sport, m.get('stage_id'), m.get('country'), m.get('league'))
                if sport not in INDIVIDUAL_SPORTS and competition_category(m.get('competition_type')) in ('league', 'cup')
                else None
            ),
            'home_league_table_id': m.get('home_league_table_id'),
            'away_league_table_id': m.get('away_league_table_id'),
            'match_url': m.get('match_url'),
            'forebet_url': None,
            'forebet_id': m.get('event_id'),
            'favorite': pred['favorite'],
            'focus_team': 'home' if pred['favorite'] == 'home' else 'away',
            'forebet_fav_prob': pred['fav_prob'],
            'forebet_gap': pred['gap'],
            'forebet_prediction': pred['prediction'],
            'forebet_probability': pred['probability'],
            'forebet_home_prob': pred['home_prob'],
            'forebet_draw_prob': pred['draw_prob'],
            'forebet_away_prob': pred['away_prob'],
            'forebet_exact_score': pred['exact_score'],
            'forebet_avg_goals': pred['avg_goals'],
            'forebet_over_under': pred['over_under'],
            'forebet_btts': pred['btts'],
            'pickly_engine': pred['pickly_engine'],
            'home_odds': odds.get('home_odds'),
            'draw_odds': odds.get('draw_odds'),
            'away_odds': odds.get('away_odds'),
            'odds_threshold': effective_min_odds(sport, min_odds),
            'odds_source': odds.get('odds_source'),
            'bookmaker': odds.get('bookmaker'),
            'odds_note': odds.get('reason'),
            'home_form': hf,
            'away_form': af,
            'home_form_dated': hf_dated,
            'away_form_dated': af_dated,
            'home_form_home': hhf,
            'away_form_away': aaf,
            'home_form_home_dated': hhf_dated,
            'away_form_away_dated': aaf_dated,
            'form_source': 'livesport_feed' if (hf or af) else None,
            'surface': m.get('surface'),
            'home_surface_form': hsf,
            'away_surface_form': asf,
            'surface_form_is_proxy': False if (hsf or asf) else None,
            'sides_reversed': False,
            'skip_reason': None if ok_odds else odds_reason,
            **h2h_stats,
        }
        if vote:
            row.update(vote)
        if isinstance(ss_deep.get('injuries'), dict):
            row['injuries'] = ss_deep['injuries']
            row['injury_counts'] = {
                'home': int(ss_deep.get('missing_home') or 0),
                'away': int(ss_deep.get('missing_away') or 0),
            }
        if ss_deep.get('key_missing_home') or ss_deep.get('key_missing_away'):
            row['home_key_absences'] = int(ss_deep.get('key_missing_home') or 0)
            row['away_key_absences'] = int(ss_deep.get('key_missing_away') or 0)

        try:
            apply_recency(row, today=today_d)
        except Exception as e:
            print(f"      ⚠️ Recency błąd ({home}): {e}")

        score_row(row)
        apply_qualification(row, min_score, min_sources)

        try:
            from prediction_data_contract import enrich_match_with_contract
            enrich_match_with_contract(row)
        except Exception as e:
            print(f"      ⚠️ Contract błąd ({home}): {e}")

        try:
            recency.lower_grade_if_stale(row)
        except Exception:
            pass

        rows.append(row)
        if idx <= 5 or idx % 50 == 0 or idx == len(fetched):
            flag = '✅' if row['qualifies'] else '⛔'
            print(
                f"   [{idx}/{len(fetched)}] {home} vs {away} | {pred['prediction']} "
                f"{pred['home_prob']}/{pred['draw_prob'] if pred['draw_prob'] is not None else '-'}/{pred['away_prob']}% "
                f"| odds={row.get('home_odds')}/{row.get('away_odds')} ({row.get('odds_source') or 'none'}) "
                f"| {flag} grade={row.get('prediction_grade')} score={row.get('scoring_prob')}"
            )

    # ── PASS 3B: Priority AI analysis on highest-conviction qualifying matches ──
    _grade_prio = {'A': 0, 'B': 1, 'C': 2, 'D': 3, 'F': 4}
    if use_ai and rows:
        ai_candidates = [r for r in rows if r.get('qualifies')]
        ai_candidates.sort(key=lambda r: (
            _grade_prio.get(str(r.get('prediction_grade') or 'F').upper(), 5),
            -(float(r['scoring_ev']) if r.get('scoring_ev') is not None else -99.0),
            -(float(r['scoring_prob']) if r.get('scoring_prob') is not None else 0.0),
        ))
        for row in ai_candidates:
            if ai_calls >= AI_ANALYSIS_MAX_PER_SPORT or time.time() >= deadline:
                break
            row.update(run_ai_analysis(row))
            ai_calls += 1
            try:
                from prediction_data_contract import enrich_match_with_contract
                enrich_match_with_contract(row)
            except Exception as e:
                print(f"      ⚠️ Contract post-AI błąd ({row.get('home_team')}): {e}")
            try:
                recency.lower_grade_if_stale(row)
            except Exception:
                pass

    # ── PASS 3C: Priority AI Decision Manager on Grade A/B picks ──
    if use_ai and rows:
        dec_candidates = [
            r for r in rows
            if r.get('qualifies') and str(r.get('prediction_grade') or '').upper() in ('A', 'B')
        ]
        dec_candidates.sort(key=lambda r: (
            0 if str(r.get('prediction_grade') or '').upper() == 'A' else 1,
            -(float(r['scoring_ev']) if r.get('scoring_ev') is not None else -99.0),
        ))
        for row in dec_candidates:
            if dec_calls >= DECISION_MAX_PER_SPORT or time.time() >= deadline:
                break
            try:
                from tools import gemini_manager as gm
                pe_d = row.get('pickly_engine') if isinstance(row.get('pickly_engine'), dict) else {}
                sd_d = pe_d.get('sofascore_deep') if isinstance(pe_d.get('sofascore_deep'), dict) else {}
                home_t, away_t = row.get('home_team') or '', row.get('away_team') or ''
                dec = gm.evaluate_pick({
                    'sport': sport,
                    'match': f'{home_t} vs {away_t}',
                    'league': row.get('league'),
                    'pick': row.get('scoring_pick'),
                    'grade': row.get('prediction_grade'),
                    'edgePct': row.get('scoring_edge'),
                    'modelProbPct': row.get('scoring_prob'),
                    'odds': row.get('home_odds') if row.get('favorite') == 'home' else row.get('away_odds'),
                    'homeForm': ''.join(row.get('home_form') or []),
                    'awayForm': ''.join(row.get('away_form') or []),
                    'injuryRisk': bool((sd_d.get('key_missing_home') or 0) >= 2 and row.get('favorite') == 'home')
                                  or bool((sd_d.get('key_missing_away') or 0) >= 2 and row.get('favorite') == 'away'),
                })
                if isinstance(dec, dict):
                    row['ai_decision'] = dec
                    dec_calls += 1
            except Exception:
                pass

    # ── STAGE 4: Sort chronologically, localize to Warsaw time, save outputs ──
    for r in rows:
        localize_time(r)
    rows.sort(key=lambda r: (str(r.get('match_date') or ''), str(r.get('match_time') or '99:99')))

    print('\n[4/5] Zapis wyników')
    paths = write_outputs(rows, sport, date_str)
    print(f"   💾 {paths['csv']}")
    print(f"   💾 {paths['json']}")
    standings_path = None
    if standings_tables:
        standings_path = write_standings_snapshot(standings_tables, sport, date_str)
        league_n = sum(1 for t in standings_tables.values() if t.get('category') == 'league')
        cup_n = sum(1 for t in standings_tables.values() if t.get('category') == 'cup')
        print(f"   💾 {standings_path} (ligi={league_n}, puchary={cup_n})")

    odds_snapshots_recorded = 0
    try:
        import odds_movement as _om
        today_utc = datetime.now(timezone.utc).strftime('%Y-%m-%d')
        snap_src = 'lookahead' if date_str > today_utc else 'engine'
        snap_rows = [
            {
                'sport': sport,
                'home': r.get('home_team'),
                'away': r.get('away_team'),
                'odds': {
                    'home': r.get('home_odds'),
                    'draw': r.get('draw_odds'),
                    'away': r.get('away_odds'),
                },
                'source': r.get('odds_source') or snap_src,
            }
            for r in rows
            if r.get('home_odds') is not None or r.get('away_odds') is not None
        ]
        if snap_rows:
            odds_snapshots_recorded = _om.record_snapshots(date_str, snap_src, snap_rows, root=os.path.dirname(os.path.abspath(__file__)))
            print(f"   📈 Zapisano {odds_snapshots_recorded} snapshotów kursów ({snap_src} @ {date_str})")
            if date_str == today_utc and odds_snapshots_recorded > 0:
                try:
                    from tools import odds_cause_analyzer as _oca
                    _oca.analyze_day(
                        date_str,
                        root=os.path.dirname(os.path.abspath(__file__)),
                        use_search=False,
                        write_file=True,
                    )
                    _om._CTX.pop((date_str, os.path.dirname(os.path.abspath(__file__))), None)
                except Exception as _ce:
                    print(f"   ⚠️ Odds cause refresh błąd (pomijam): {_ce}")
    except Exception as e:
        print(f"   ⚠️ Odds snapshot błąd (pomijam): {e}")

    try:
        import sofascore_fanvote as fanvote
        fanvote.print_summary()
    except Exception:
        pass

    # ── STAGE 5: Notifications ──
    print('\n[5/5] Powiadomienia')
    qualified = sum(1 for r in rows if r.get('qualifies'))
    if send_email and email_cfg and email_cfg.get('to') and email_cfg.get('from') and sport in EMAIL_ENABLED_SPORTS:
        from email_notifier import send_email_notification
        ledger_path = os.path.join('outputs', f'pickly_mailed_{date_str}_{sport}.json')
        ledger = _load_ledger(ledger_path)
        for tier in ({'A', 'B'}, {'C', 'D'}):
            label = '/'.join(sorted(tier))
            code = ''.join(sorted(tier))
            already = set(ledger.get(code, []))
            if not resend and already:
                pending = [
                    r for r in rows if r.get('qualifies')
                    and str(r.get('prediction_grade') or '') in tier
                    and _mail_key(r) not in already
                ]
                if not pending:
                    continue
            sent_keys: List[str] = []
            try:
                ok = send_email_notification(
                    csv_file=paths['csv'],
                    to_email=email_cfg['to'],
                    from_email=email_cfg['from'],
                    password=email_cfg.get('password', ''),
                    provider=email_cfg.get('provider', 'gmail'),
                    subject=f"🚀 PicklyPro Engine {sport.title()} — {date_str}",
                    date=date_str,
                    skip_no_odds=True,
                    min_odds_threshold=min_odds,
                    grade_filter=tier,
                    fallback_grades=None,
                    manifest_tag=f'pickly_{sport}_{code}',
                    exclude_keys=None if resend else already,
                    sent_keys_out=sent_keys,
                    forebet_layout=True,
                    standings_tables=standings_tables,
                )
                if ok:
                    ledger[code] = sorted(already | set(sent_keys))
                    _save_ledger(ledger_path, ledger)
                print(f"   ✅ E-mail Grade {label} — gotowe")
            except Exception as e:
                print(f"   ⚠️ E-mail Grade {label} błąd: {e}")

    if send_telegram and qualified > 0:
        try:
            from telegram_notifier import send_telegram_summary
            cq = sum(1 for r in rows if r.get('channel_qualifies'))
            send_telegram_summary(rows, cq, date_str)
        except Exception as e:
            print(f"   ⚠️ Telegram błąd: {e}")

    with_odds = sum(1 for r in rows if r.get('home_odds') is not None and r.get('away_odds') is not None)
    with_fv = sum(1 for r in rows if r.get('sofascore_found'))
    with_ss_deep = sum(1 for r in rows if (r.get('pickly_engine') or {}).get('sofascore_deep'))
    with_dec = sum(1 for r in rows if r.get('ai_decision'))
    summary = {
        'sport': sport,
        'date': date_str,
        'engine': ENGINE_VERSION,
        'total_discovered': len(all_matches),
        'processed': len(rows),
        'qualified': qualified,
        'channel_qualified': sum(1 for r in rows if r.get('channel_qualifies')),
        'with_odds': with_odds,
        'odds_pinnacle': sum(1 for r in rows if r.get('odds_source') == PRIMARY_BOOKMAKER),
        'odds_livesport': sum(1 for r in rows if r.get('odds_source') in ('livesport', 'livesport_bulk')),
        'odds_superbet': sum(1 for r in rows if r.get('odds_source') == 'superbet'),
        'odds_sofascore': sum(1 for r in rows if r.get('odds_source') == 'sofascore'),
        'with_h2h': sum(1 for r in rows if (r.get('h2h_count') or 0) > 0),
        'with_standings': sum(1 for r in rows if (r.get('pickly_engine') or {}).get('standings')),
        'standings_tables': len(standings_tables),
        'odds_snapshots_recorded': odds_snapshots_recorded,
        'with_fanvote': with_fv,
        'with_ss_deep': with_ss_deep,
        'with_injuries': sum(1 for r in rows if r.get('injuries') or r.get('home_key_absences') or r.get('away_key_absences')),
        'with_ai': sum(1 for r in rows if r.get('gemini_recommendation')),
        'with_decision': with_dec,
        'budget_hit': budget_hit,
        'elapsed_s': round(time.time() - t_start, 1),
        'outputs': paths,
    }
    print(f"   📋 PicklyPro Engine {sport} {date_str}: {len(rows)} meczów "
          f"(z kursami={with_odds}, zakwalifikowane={qualified}, Fan Vote={with_fv}, "
          f"SS-Deep={with_ss_deep}, AI={summary['with_ai']}, Dec={with_dec})")
    with open(os.path.join('outputs', f'pickly_summary_{sport}_{date_str}.json'), 'w', encoding='utf-8') as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=2, default=str)
    return summary


def main() -> None:
    ap = argparse.ArgumentParser(description='PicklyPro Engine Pipeline (100% Forebet-free, Livesport-first)')
    ap.add_argument('--sport', required=True, help='Sport, comma-separated list, or alias (all, core, extended_team, extended_individual)')
    ap.add_argument('--date', default=datetime.now(timezone.utc).strftime('%Y-%m-%d'))
    ap.add_argument('--max-matches', type=int, default=0)
    ap.add_argument('--min-odds', type=float, default=GLOBAL_MIN_ODDS)
    ap.add_argument('--max-odds', type=float, default=0.0)
    ap.add_argument('--min-score', type=float, default=DEFAULT_MIN_SCORE)
    ap.add_argument('--min-sources', type=int, default=2)
    ap.add_argument('--workers', type=int, default=4)
    ap.add_argument('--sofascore-max', type=int, default=SOFASCORE_MAX_PER_SPORT)
    ap.add_argument('--no-sofascore', action='store_true')
    ap.add_argument('--no-ai', action='store_true')
    ap.add_argument('--no-email', action='store_true')
    ap.add_argument('--telegram', action='store_true')
    ap.add_argument('--resend', action='store_true')
    ap.add_argument('--include-started', action='store_true')
    ap.add_argument('--to', default=os.getenv('EMAIL_RECIPIENT', ''))
    ap.add_argument('--from-email', default=os.getenv('EMAIL_SENDER', ''))
    ap.add_argument('--password', default=os.getenv('EMAIL_PASSWORD', ''))
    ap.add_argument('--provider', default='gmail')
    args = ap.parse_args()

    sports = lfc.resolve_sport_list(args.sport)
    if not sports:
        raise SystemExit(f'No valid sports resolved from: {args.sport}')

    email_cfg = {
        'to': args.to,
        'from': args.from_email,
        'password': args.password,
        'provider': args.provider,
    }
    client = lfc.LivesportFeedClient()
    summaries = []
    for sp in sports:
        s = run_sport(
            sport=sp,
            date_str=args.date,
            max_matches=args.max_matches,
            min_odds=args.min_odds,
            max_odds=args.max_odds,
            min_score=args.min_score,
            min_sources=args.min_sources,
            workers=args.workers,
            sofascore_max=args.sofascore_max,
            use_sofascore=not args.no_sofascore,
            use_ai=not args.no_ai,
            send_email=not args.no_email,
            send_telegram=args.telegram,
            resend=args.resend,
            include_started=args.include_started,
            email_cfg=email_cfg,
            client=client,
        )
        summaries.append({k: v for k, v in s.items() if k != 'outputs'})
    print(json.dumps(summaries if len(summaries) > 1 else summaries[0], ensure_ascii=False, indent=2, default=str))


if __name__ == '__main__':
    main()
