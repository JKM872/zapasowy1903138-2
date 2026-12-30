#!/usr/bin/env python3
"""Final 16:45 Warsaw PicklyPro Engine email digest.

Sends a complete afternoon snapshot of EVERY qualifying PicklyPro Engine event
of the day WITHOUT morning dedup blocking and WITHOUT touching
`outputs/mailed_manifest_*.json` (so `check_results.py` never double-counts):

  1. Email #1 — Master 16:45 Executive Summary:
       KPIs (total events, drops, rises, confirmed causes, Grade A/B),
       top odds movers (drops & rises >= 3%) with Warsaw checkpoints
       (Open -> 08:00 -> 15:00 -> Now), Fair no-vig odds, Polish movement
       cause & squad status, plus a compact table of ALL qualifying events.
  2. Emails #2..N — Detailed per-sport PicklyPro Engine cards
       using `email_notifier.create_html_email(..., forebet_layout=True)`
       (auto-split to stay strictly under Gmail's 102 KB clipping limit).

Usage:
    python tools/pickly_afternoon_mail.py --date 2026-12-29 --dry-run
    python tools/pickly_afternoon_mail.py --provider gmail --to ... --from-email ... --password ...
"""
from __future__ import annotations

import argparse
import glob
import html as _html
import json
import os
import re
import smtplib
import sys
from datetime import datetime, timedelta, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import email_notifier as en  # noqa: E402
import livesport_feed_client as lfc  # noqa: E402
import odds_movement as om  # noqa: E402
from tools import odds_cause_analyzer as oca  # noqa: E402
from tools import squad_analysis as sa  # noqa: E402

WARSAW_TZ = ZoneInfo('Europe/Warsaw')
GMAIL_SAFE_BYTES = 94_000
MAX_MASTER_MOVERS = 25
MOVER_MIN_ABS_PCT = 3.0
GRADE_ORDER: Dict[str, int] = {'A': 0, 'B': 1, 'C': 2, 'D': 3, 'F': 4, '-': 5}
SLOT_META: Dict[str, Tuple[str, str, str]] = {
    '06': ('🌅', '06:00 Poranny', 'Przegląd poranny · Grade A + ruchy kursów + wyniki wczoraj'),
    '13': ('☀️', '13:00 Weekendowy', 'Przegląd weekendowy · Grade A + południowe ruchy kursów'),
    '16': ('⚡', '16:00 Popołudniowy', 'Przegląd główny 16:00 · Grade A + pełna analiza kursów 08:00→15:00 i składów'),
}
_VENDOR_SCRUB_RE = re.compile(
    r'\b(livesport|flashscore|sofascore|forebet|oddssafari|rotowire|sportsgambler|'
    r'dailyfaceoff|transfermarkt|espn|thesportsdb|aiscore)\b',
    re.IGNORECASE,
)


def _esc(val: Any) -> str:
    s = '' if val is None else str(val)
    return _html.escape(s, quote=True)


def _scrub(val: Any) -> str:
    s = ' '.join(str(val or '').split())
    if not s:
        return ''
    return _VENDOR_SCRUB_RE.sub('PicklyPro', s)


def _safe_float(val: Any) -> Optional[float]:
    if val is None or isinstance(val, bool):
        return None
    try:
        v = float(val)
    except (TypeError, ValueError):
        return None
    return v if v == v else None


def _today_warsaw() -> str:
    try:
        return datetime.now(WARSAW_TZ).strftime('%Y-%m-%d')
    except Exception:
        return datetime.now(timezone(timedelta(hours=1))).strftime('%Y-%m-%d')


def _convert_dated_recent(dated: Any, limit: int = 5) -> List[Dict[str, Any]]:
    if not isinstance(dated, list):
        return []
    out: List[Dict[str, Any]] = []
    for item in dated[:limit]:
        if not isinstance(item, dict):
            continue
        out.append({
            'outcome': str(item.get('result') or item.get('outcome') or '').upper()[:1],
            'date': str(item.get('date') or '')[:10],
            'score': str(item.get('score') or ''),
            'opponent': str(item.get('opponent') or ''),
            'at_home': bool(item.get('at_home')),
        })
    return out


def _sport_from_filename(filename: str, day: str) -> Optional[str]:
    m = re.match(rf'^matches_{re.escape(day)}_([a-z0-9_]+)_(forebet|pickly)\.json$', filename)
    return m.group(1) if m else None


def json_match_to_email_row(m: Dict[str, Any], sport: str, day: str) -> Dict[str, Any]:
    """Convert a PicklyPro Engine JSON match entry to `create_html_email` flat dict."""
    home = str(m.get('homeTeam') or m.get('home_team') or '').strip()
    away = str(m.get('awayTeam') or m.get('away_team') or '').strip()
    fb = m.get('forebet') if isinstance(m.get('forebet'), dict) else {}
    sc = m.get('scoring') if isinstance(m.get('scoring'), dict) else {}
    od = m.get('odds') if isinstance(m.get('odds'), dict) else {}
    ss = m.get('sofascore') if isinstance(m.get('sofascore'), dict) else {}
    fm = m.get('form') if isinstance(m.get('form'), dict) else {}
    h2h = m.get('h2h') if isinstance(m.get('h2h'), dict) else {}
    ai = m.get('ai') if isinstance(m.get('ai'), dict) else {}
    pe = m.get('picklyEngine') if isinstance(m.get('picklyEngine'), dict) else {}

    fav = fb.get('favorite') or m.get('favorite')
    pick = sc.get('pick') or fb.get('prediction')
    if pick == '1':
        focus = 'home'
    elif pick == '2':
        focus = 'away'
    else:
        focus = 'home' if fav == 'home' else ('away' if fav == 'away' else 'home')

    ho = _safe_float(od.get('home'))
    do = _safe_float(od.get('draw'))
    ao = _safe_float(od.get('away'))

    h2h_rows = h2h.get('last5') or h2h.get('matches') or []
    if not isinstance(h2h_rows, list):
        h2h_rows = []

    row: Dict[str, Any] = {
        'sport': sport,
        'source': m.get('source') or 'pickly_engine',
        'home_team': home,
        'away_team': away,
        'match_date': day,
        'match_time': m.get('time') or '',
        'match_url': m.get('matchUrl') or '#',
        'league': m.get('league') or '',
        'country': m.get('country') or '',
        'event_id': m.get('eventId') or '',
        'competition_type': m.get('competitionType') or pe.get('competition_type') or '',
        'competition_category': m.get('competitionCategory') or '',
        'standings_table_id': m.get('standingsTableId'),
        'home_league_table_id': m.get('homeLeagueTableId'),
        'away_league_table_id': m.get('awayLeagueTableId'),
        'home_odds': ho,
        'draw_odds': do,
        'away_odds': ao,
        'odds': {'home': ho, 'draw': do, 'away': ao},
        'bookmaker': od.get('bookmaker') or '',
        'odds_source': od.get('source') or '',
        'favorite': fav,
        'focus_team': focus,
        'forebet_prediction': fb.get('prediction'),
        'forebet_probability': _safe_float(fb.get('probability')),
        'forebet_home_prob': _safe_float(fb.get('homeProb')),
        'forebet_draw_prob': _safe_float(fb.get('drawProb')),
        'forebet_away_prob': _safe_float(fb.get('awayProb')),
        'forebet_exact_score': fb.get('exactScore'),
        'forebet_avg_goals': fb.get('avgGoals'),
        'forebet_over_under': fb.get('overUnder'),
        'forebet_btts': fb.get('btts'),
        'scoring_pick': pick,
        'scoring_prob': _safe_float(sc.get('prob')),
        'scoring_ev': _safe_float(sc.get('ev')),
        'scoring_edge': _safe_float(sc.get('edge')),
        'scoring_sources': sc.get('sources'),
        'advanced_score': _safe_float(sc.get('prob')),
        'prediction_grade': str(m.get('predictionGrade') or '-').strip().upper() or '-',
        'qualifies': bool(m.get('qualifies')),
        'email_qualifies': bool(m.get('emailQualifies', m.get('qualifies'))),
        'national_friendly': bool(m.get('nationalFriendly')),
        'stale_model': bool(m.get('staleModel')),
        'season_form_conflict': bool(m.get('seasonFormConflict')),
        'home_form': fm.get('home') or [],
        'away_form': fm.get('away') or [],
        'home_form_overall': fm.get('home') or [],
        'away_form_overall': fm.get('away') or [],
        'home_form_home': fm.get('homeAtHome') or [],
        'away_form_away': fm.get('awayAtAway') or [],
        'home_season_form': fm.get('homeSeason') or [],
        'away_season_form': fm.get('awaySeason') or [],
        'home_season_match_count': fm.get('homeSeasonMatches'),
        'away_season_match_count': fm.get('awaySeasonMatches'),
        'home_recent_matches': _convert_dated_recent(fm.get('homeDated')),
        'away_recent_matches': _convert_dated_recent(fm.get('awayDated')),
        'h2h_count': h2h.get('total') or 0,
        'home_wins_in_h2h_last5': h2h.get('homeWins') or 0,
        'away_wins_in_h2h_last5': h2h.get('awayWins') or 0,
        'last_h2h_date': h2h.get('lastDate') or '',
        'last_h2h_score': h2h.get('lastScore') or '',
        'h2h_last5': h2h_rows,
        'sofascore_found': ss.get('found'),
        'sofascore_total_votes': ss.get('votes'),
        'sofascore_home_win_prob': _safe_float(ss.get('homeProb')),
        'sofascore_away_win_prob': _safe_float(ss.get('awayProb')),
        'sofascore_skip_reason': ss.get('skipReason'),
        'sofascore': ss,
        'gemini_prediction': ai.get('prediction'),
        'gemini_confidence': _safe_float(ai.get('confidence')),
        'gemini_recommendation': ai.get('recommendation'),
        'gemini_reasoning': ai.get('reasoning'),
        'ai_provider': ai.get('provider'),
        'pickly_engine': pe,
        'picklyEngine': pe,
        'injuries': m.get('injuries'),
        'injury_counts': m.get('injuryCounts'),
    }
    if m.get('homeLogoUrl'):
        row['home_logo_url'] = m['homeLogoUrl']
    if m.get('awayLogoUrl'):
        row['away_logo_url'] = m['awayLogoUrl']
    return row


def _has_valid_odds(row: Dict[str, Any]) -> bool:
    ho = _safe_float(row.get('home_odds'))
    ao = _safe_float(row.get('away_odds'))
    return bool((ho and ho > 1.0) and (ao and ao > 1.0))


def _load_standings(results_dir: str, day: str, sport: str) -> Dict[str, Any]:
    path = os.path.join(results_dir, f'standings_{day}_{sport.lower()}.json')
    if not os.path.isfile(path):
        return {}
    try:
        doc = json.load(open(path, encoding='utf-8'))
        tables = doc.get('tables') if isinstance(doc, dict) else {}
        return tables if isinstance(tables, dict) else {}
    except (OSError, ValueError):
        return {}


def _is_engine_row(m: Dict[str, Any], doc_source: str) -> bool:
    if doc_source == 'pickly_engine':
        return True
    if m.get('source') == 'pickly_engine':
        return True
    fb = m.get('forebet') if isinstance(m.get('forebet'), dict) else {}
    return bool(fb.get('engine') == 'pickly_v2' or m.get('picklyEngine'))


def _apply_cause_fallback(
    mv: Dict[str, Any],
    causes_movers: Dict[str, Any],
    sport: str,
    home: str,
    away: str,
    side: Optional[str],
) -> None:
    if not mv or not causes_movers:
        return
    try:
        c_rec = causes_movers.get(f'{sport}|{home} vs {away}')
        if not isinstance(c_rec, dict):
            nh, na = om._h2h_norm(home), om._h2h_norm(away)
            for ck, cv in causes_movers.items():
                if not isinstance(cv, dict):
                    continue
                sp, _, ms = str(ck).partition('|')
                if sp != sport:
                    continue
                ch = cv.get('homeTeam') or ms.partition(' vs ')[0]
                ca = cv.get('awayTeam') or ms.partition(' vs ')[2]
                if (om._h2h_norm(ch), om._h2h_norm(ca)) in ((nh, na), (na, nh)):
                    c_rec = cv
                    break
        if not isinstance(c_rec, dict):
            return
        if not mv.get('cause') and isinstance(c_rec.get('cause'), dict):
            mv['cause'] = c_rec['cause']
        if c_rec.get('side') in (side, None) or side == 'draw':
            for field in ('morningOdds', 'afternoonOdds', 'morningToAfternoonPct', 'velocity', 'trajectory'):
                if not mv.get(field) and c_rec.get(field) is not None:
                    mv[field] = c_rec[field]
    except Exception:
        pass


def collect_afternoon_data(
    day: str,
    root: str = ROOT,
) -> Tuple[List[Dict[str, Any]], Dict[str, Dict[str, Any]]]:
    """Load and enrich all qualifying PicklyPro Engine events and standings for `day`."""
    results_dir = os.path.join(root, 'results')
    causes_path = os.path.join(results_dir, f'odds_causes_{day}.json')
    causes_by_key: Dict[str, Any] = {}

    if not os.path.isfile(causes_path):
        try:
            computed = oca.analyze_day(day, root=root, use_search=False, write_file=False)
            if isinstance(computed, dict) and isinstance(computed.get('movers'), dict):
                causes_by_key = computed['movers']
        except Exception as e:
            print(f'   ⚠️ Zero-search odds cause fallback failed: {type(e).__name__}: {e}')
    else:
        om._CTX.pop((day, root), None)

    files = sorted(
        glob.glob(os.path.join(results_dir, f'matches_{day}_*_forebet.json'))
        + glob.glob(os.path.join(results_dir, f'matches_{day}_*_pickly.json'))
    )
    rows: List[Dict[str, Any]] = []
    standings_by_sport: Dict[str, Dict[str, Any]] = {}
    seen: set = set()

    for path in files:
        sp = _sport_from_filename(os.path.basename(path), day)
        if not sp:
            continue
        try:
            doc = json.load(open(path, encoding='utf-8-sig'))
        except (OSError, ValueError):
            continue
        doc_source = str(doc.get('source') or '') if isinstance(doc, dict) else ''
        matches = doc.get('matches', doc) if isinstance(doc, dict) else doc
        if not isinstance(matches, list):
            continue

        sp_tables: Optional[Dict[str, Any]] = None
        for m in matches:
            if not isinstance(m, dict):
                continue
            if not _is_engine_row(m, doc_source):
                continue
            if not m.get('qualifies'):
                continue
            if m.get('nationalFriendly') is True:
                continue
            comp_t = str(m.get('competitionType') or (m.get('picklyEngine') or {}).get('competition_type') or '').lower()
            if comp_t == 'friendly':
                continue
            row = json_match_to_email_row(m, sp, day)
            if not _has_valid_odds(row):
                continue
            dedup_key = (sp, om._h2h_norm(row['home_team']), om._h2h_norm(row['away_team']))
            if dedup_key in seen:
                continue
            seen.add(dedup_key)

            if sp_tables is None:
                sp_tables = _load_standings(results_dir, day, sp)
                if sp_tables:
                    standings_by_sport[sp] = sp_tables

            is_ten = en._is_tennis_match(row)
            pick = en._model_pick_code(row, is_ten)[0] or om.displayed_pick(row)
            side = om.side_of_pick(pick, row['home_team'], row['away_team']) or row['focus_team']

            item: Dict[str, Any] = {}
            try:
                om.enrich(item, day, sp, row['home_team'], row['away_team'], side, root=root)
            except Exception:
                pass
            mv = item.get('oddsMove') if isinstance(item.get('oddsMove'), dict) else {}
            if causes_by_key:
                _apply_cause_fallback(mv, causes_by_key, sp, row['home_team'], row['away_team'], side)

            pick_o, fair_o, vig = en._match_fair_info(row, side)
            squad_rep: Optional[Dict[str, Any]] = None
            if not is_ten:
                try:
                    squad_rep = sa.analyze_squads(
                        row, day, sp, row['home_team'], row['away_team'], pick_side=side, root=root
                    )
                except Exception:
                    squad_rep = None

            row['_meta'] = {
                'side': side,
                'pick_code': pick,
                'pick_odds': pick_o,
                'fair_odds': fair_o,
                'vig': vig,
                'odds_move': mv,
                'squad': squad_rep,
            }
            rows.append(row)

    rows.sort(
        key=lambda r: (
            r['sport'],
            GRADE_ORDER.get(str(r.get('prediction_grade') or '-'), 5),
            str(r.get('match_time') or '99:99'),
        )
    )
    return rows, standings_by_sport


def _fmt_checkpoints(mv: Dict[str, Any], pick_odds: Optional[float]) -> Tuple[str, Optional[float], str]:
    """Return (checkpoint_text, change_pct, direction) for the picked side."""
    p_mv = mv.get('pick') if isinstance(mv.get('pick'), dict) else None
    if p_mv:
        pts = [f"{float(p_mv['opening']):.2f}"]
        if mv.get('morningOdds'):
            pts.append(f"08:{float(mv['morningOdds']):.2f}")
        if mv.get('afternoonOdds'):
            pts.append(f"15:{float(mv['afternoonOdds']):.2f}")
        pts.append(f"{float(p_mv['current']):.2f}")
        pct = _safe_float(p_mv.get('changePct'))
        direction = str(p_mv.get('direction') or 'flat')
        return '→'.join(pts), pct, direction
    if pick_odds:
        return f"{pick_odds:.2f}", None, 'flat'
    return '—', None, 'flat'


def _squad_badge_short(squad: Optional[Dict[str, Any]]) -> str:
    if not isinstance(squad, dict) or not squad.get('hasData'):
        return ''
    impact = squad.get('pickImpact')
    if impact == 'weakens_pick':
        return '<span class="sw">⚠ Osłabienie</span>'
    if impact == 'supports_pick':
        return '<span class="ss">✓ Za typem</span>'
    edge = squad.get('edgeSide')
    if edge in ('home', 'away'):
        return '<span class="sm">Kadra</span>'
    return ''


def _cause_short_html(mv: Dict[str, Any]) -> str:
    cause = mv.get('cause') if isinstance(mv.get('cause'), dict) else None
    if not cause:
        return ''
    cat = str(cause.get('category') or '')
    lbl = en._CAUSE_LABELS_PL.get(cat, '')
    summ = _scrub(cause.get('summary') or '')
    if not lbl and not summ:
        return ''
    if len(summ) > 78:
        summ = summ[:75].rstrip() + '…'
    if lbl and summ:
        return f'<b>{_esc(lbl)}</b>: {_esc(summ)}'
    return _esc(lbl or summ)


def _master_row_html(r: Dict[str, Any], include_cause_summary: bool = False) -> str:
    meta = r.get('_meta') or {}
    mv = meta.get('odds_move') or {}
    cp_txt, pct, direction = _fmt_checkpoints(mv, meta.get('pick_odds'))
    fair_o = meta.get('fair_odds')
    fair_txt = f"{fair_o:.2f}" if fair_o else '—'
    pick_code = meta.get('pick_code') or '?'
    grade = str(r.get('prediction_grade') or '-')
    sp = r.get('sport') or ''
    emoji = en.SPORT_EMOJI.get(sp, '🏅')
    tm = str(r.get('match_time') or '')[:5] or '—'
    home = _esc(r.get('home_team'))
    away = _esc(r.get('away_team'))

    if pct is not None and direction == 'down':
        pct_html = f'<span class="dn">▼{abs(pct):.1f}%</span>'
    elif pct is not None and direction == 'up':
        pct_html = f'<span class="up">▲{abs(pct):.1f}%</span>'
    else:
        pct_html = '<span class="fl">=</span>'

    extra_parts: List[str] = []
    if include_cause_summary:
        ch = _cause_short_html(mv)
        if ch:
            extra_parts.append(ch)
    else:
        cause = mv.get('cause') if isinstance(mv.get('cause'), dict) else None
        if cause and cause.get('category'):
            extra_parts.append(_esc(en._CAUSE_LABELS_PL.get(str(cause['category']), '')))
    sb = _squad_badge_short(meta.get('squad'))
    if sb:
        extra_parts.append(sb)
    note_html = ' '.join(p for p in extra_parts if p) or '<span class="mu">—</span>'

    return (
        f'<tr>'
        f'<td class="tm">{_esc(tm)}</td>'
        f'<td>{emoji} <b>{home}</b> – {away}</td>'
        f'<td class="c"><span class="g g{grade}">{_esc(grade)}</span> {_esc(pick_code)}</td>'
        f'<td class="r">{_esc(cp_txt)} {pct_html}</td>'
        f'<td class="r">{_esc(fair_txt)}</td>'
        f'<td class="n">{note_html}</td>'
        f'</tr>'
    )


def build_master_summary_html(day: str, rows: List[Dict[str, Any]]) -> str:
    """Compact executive overview of ALL PicklyPro Engine events (< 94 KB)."""
    total = len(rows)
    drops_n = 0
    rises_n = 0
    with_cause_n = 0
    grade_ab_n = 0
    movers: List[Tuple[float, Dict[str, Any]]] = []

    for r in rows:
        if str(r.get('prediction_grade') or '') in ('A', 'B'):
            grade_ab_n += 1
        meta = r.get('_meta') or {}
        mv = meta.get('odds_move') or {}
        p_mv = mv.get('pick') if isinstance(mv.get('pick'), dict) else None
        if p_mv:
            pct = _safe_float(p_mv.get('changePct')) or 0.0
            d = str(p_mv.get('direction') or '')
            if d == 'down':
                drops_n += 1
            elif d == 'up':
                rises_n += 1
            if abs(pct) >= MOVER_MIN_ABS_PCT:
                movers.append((abs(pct), r))
        if isinstance(mv.get('cause'), dict) and mv['cause'].get('category') not in (None, '', 'market_unknown'):
            with_cause_n += 1

    movers.sort(key=lambda x: -x[0])
    shown_movers = [r for _, r in movers[:MAX_MASTER_MOVERS]]

    movers_html = ''
    if shown_movers:
        m_rows = ''.join(_master_row_html(r, include_cause_summary=True) for r in shown_movers)
        more_note = (
            f'<div class="mu" style="margin-top:4px;">Pokazano {len(shown_movers)} największych z {len(movers)} ruchów ≥{MOVER_MIN_ABS_PCT:.0f}%.</div>'
            if len(movers) > len(shown_movers) else ''
        )
        movers_html = (
            '<h2>⚡ Największe ruchy kursów (Spadki i Wzrosty ≥3%)</h2>'
            '<table class="t"><tr><th>Godz.</th><th>Mecz</th><th class="c">Typ</th>'
            '<th class="r">Open→08→15→Teraz</th><th class="r">Fair</th><th>Przyczyna / Skład</th></tr>'
            f'{m_rows}</table>{more_note}'
        )
    else:
        movers_html = '<h2>⚡ Największe ruchy kursów</h2><p class="mu">Brak zarejestrowanych ruchów ≥3% na wytypowaną stronę w tym dniu.</p>'

    by_sport: Dict[str, List[Dict[str, Any]]] = {}
    for r in rows:
        by_sport.setdefault(r['sport'], []).append(r)

    def _render_all_sections(include_causes: bool) -> str:
        secs: List[str] = []
        for sp in sorted(by_sport, key=lambda s: -len(by_sport[s])):
            s_rows = by_sport[sp]
            emoji = en.SPORT_EMOJI.get(sp, '🏅')
            label = en.SPORT_LABEL.get(sp, sp.replace('_', ' ').title())
            body = ''.join(_master_row_html(r, include_cause_summary=False) for r in s_rows)
            if not include_causes:
                body = re.sub(r'<td class="n">.*?</td>', '<td class="n">—</td>', body)
            secs.append(
                f'<h3>{emoji} {_esc(label)} ({len(s_rows)})</h3>'
                '<table class="t"><tr><th>Godz.</th><th>Mecz</th><th class="c">Typ</th>'
                '<th class="r">Kurs</th><th class="r">Fair</th><th>Ruch / Skład</th></tr>'
                f'{body}</table>'
            )
        return ''.join(secs)

    def _wrap(all_secs_html: str) -> str:
        return (
            '<!DOCTYPE html><html lang="pl"><head><meta charset="utf-8">'
            '<style>'
            'body{font-family:Arial,sans-serif;font-size:12px;color:#1f2937;margin:0;padding:12px;background:#f8fafc}'
            '.hd{background:linear-gradient(135deg,#0f172a,#1e3a8a);color:#fff;padding:14px 16px;border-radius:10px;margin-bottom:12px}'
            '.hd h1{margin:0;font-size:18px}.hd p{margin:4px 0 0;font-size:11px;color:#cbd5e1}'
            '.kpi{width:100%;border-collapse:separate;border-spacing:6px;margin:0 -6px 10px}'
            '.kpi td{background:#fff;border:1px solid #e2e8f0;border-radius:8px;padding:8px;text-align:center;width:20%}'
            '.kpi b{display:block;font-size:18px;color:#0f172a}.kpi span{font-size:10px;color:#64748b}'
            'h2{font-size:14px;color:#0f172a;margin:14px 0 6px;border-bottom:2px solid #cbd5e1;padding-bottom:3px}'
            'h3{font-size:12px;color:#1e3a8a;margin:10px 0 4px}'
            '.t{width:100%;border-collapse:collapse;background:#fff;border:1px solid #e2e8f0;font-size:11px;margin-bottom:6px}'
            '.t th{background:#f1f5f9;color:#334155;text-align:left;padding:4px 5px;border-bottom:1px solid #cbd5e1;font-size:10px}'
            '.t td{padding:3px 5px;border-bottom:1px solid #f1f5f9;vertical-align:top}'
            '.tm{white-space:nowrap;color:#64748b;width:36px}.c{text-align:center;white-space:nowrap}.r{text-align:right;white-space:nowrap}'
            '.n{font-size:10px;color:#475569}.mu{color:#64748b;font-size:10px}'
            '.dn{color:#15803d;font-weight:700}.up{color:#b91c1c;font-weight:700}.fl{color:#94a3b8}'
            '.g{display:inline-block;padding:0 4px;border-radius:3px;font-weight:700;font-size:10px;color:#fff}'
            '.gA{background:#16a34a}.gB{background:#2563eb}.gC{background:#d97706}.gD{background:#64748b}.gF,.g-{background:#94a3b8}'
            '.ss{color:#15803d;font-weight:700}.sw{color:#b91c1c;font-weight:700}.sm{color:#1d4ed8}'
            '</style></head><body>'
            f'<div class="hd"><h1>📊 PicklyPro Engine — Raport końcowy 16:45 ({_esc(day)})</h1>'
            '<p>Wszystkie zakwalifikowane zdarzenia dnia · Open → 08:00 → 15:00 → Teraz · Fair bez marży · Przyczyny ruchu i składy</p></div>'
            '<table class="kpi"><tr>'
            f'<td><b>{total}</b><span>Wszystkie zdarzenia</span></td>'
            f'<td><b style="color:#15803d">{drops_n}</b><span>Spadki ▼ (za typem)</span></td>'
            f'<td><b style="color:#b91c1c">{rises_n}</b><span>Wzrosty ▲ (przeciw)</span></td>'
            f'<td><b style="color:#1d4ed8">{with_cause_n}</b><span>Z przyczyną ruchu</span></td>'
            f'<td><b style="color:#047857">{grade_ab_n}</b><span>Grade A/B</span></td>'
            '</tr></table>'
            f'{movers_html}'
            f'<h2>📋 Pełna lista wszystkich zdarzeń PicklyPro Engine ({total})</h2>'
            f'{all_secs_html}'
            '<p class="mu" style="text-align:center;margin-top:14px;">PicklyPro Engine · Szczegółowe karty meczów z tabelami i składami wysłane w osobnych mailach per sport.</p>'
            '</body></html>'
        )

    full_html = _wrap(_render_all_sections(include_causes=True))
    if len(full_html.encode('utf-8')) > GMAIL_SAFE_BYTES:
        full_html = _wrap(_render_all_sections(include_causes=False))
    return full_html


def _form_icons(seq: Any, limit: int = 5) -> str:
    if not isinstance(seq, list) or not seq:
        return '—'
    icons = {'W': '🟢', 'D': '🟡', 'L': '🔴'}
    return ''.join(icons.get(str(x).upper()[:1], '⚪') for x in seq[:limit])


def _find_table_rank_line(
    tables: Dict[str, Any],
    table_id: Optional[str],
    team_name: str,
) -> Optional[str]:
    if not table_id or not isinstance(tables, dict):
        return None
    tbl = tables.get(table_id)
    if not isinstance(tbl, dict):
        return None
    rows = tbl.get('rows') or []
    tn = om._h2h_norm(team_name)
    for row in rows:
        if not isinstance(row, dict):
            continue
        rn = om._h2h_norm(row.get('team') or row.get('name') or '')
        if rn and (rn == tn or rn in tn or tn in rn):
            pos = row.get('rank') or row.get('position') or '?'
            pts = row.get('points')
            lg = str(tbl.get('league') or '')
            cat = 'Puchar' if tbl.get('category') == 'cup' else 'Liga'
            pts_txt = f' ({pts} pkt)' if pts is not None else ''
            return f'#{pos} {team_name}{pts_txt} [{cat}{": " + lg if lg else ""}]'
    return None


def _standings_oneline(r: Dict[str, Any], tables: Dict[str, Any]) -> str:
    if not tables:
        return ''
    home = str(r.get('home_team') or '')
    away = str(r.get('away_team') or '')
    comp_cat = str(r.get('competition_category') or '').lower()
    parts: List[str] = []
    tid = r.get('standings_table_id')
    if tid:
        tbl = tables.get(tid)
        if isinstance(tbl, dict):
            rows = tbl.get('rows') or []
            hn, an = om._h2h_norm(home), om._h2h_norm(away)
            h_txt = a_txt = None
            for row in rows:
                if not isinstance(row, dict):
                    continue
                rn = om._h2h_norm(row.get('team') or row.get('name') or '')
                if not rn:
                    continue
                pos = row.get('rank') or row.get('position') or '?'
                pts = row.get('points')
                p_str = f'#{pos} ({pts} pkt)' if pts is not None else f'#{pos}'
                if h_txt is None and (rn == hn or rn in hn or hn in rn):
                    h_txt = f'{home} {p_str}'
                elif a_txt is None and (rn == an or rn in an or an in rn):
                    a_txt = f'{away} {p_str}'
            if h_txt or a_txt:
                lbl = 'Puchar' if tbl.get('category') == 'cup' else 'Liga'
                parts.append(f'<b>{lbl}:</b> {h_txt or home} vs {a_txt or away}')
    if comp_cat == 'cup':
        hl = _find_table_rank_line(tables, r.get('home_league_table_id'), home)
        al = _find_table_rank_line(tables, r.get('away_league_table_id'), away)
        if hl:
            parts.append(hl)
        if al:
            parts.append(al)
    if not parts:
        return ''
    return f'<div class="st">🏆 {" · ".join(_esc(p) if not p.startswith("<b>") else p for p in parts)}</div>'


def _compact_squad_html(squad: Optional[Dict[str, Any]], home: str, away: str) -> str:
    if not isinstance(squad, dict) or not squad.get('hasData'):
        return ''
    impact = squad.get('pickImpact')
    if impact == 'weakens_pick':
        b_cls, b_txt = 'swb', '⚠️ Osłabienie naszego typu'
    elif impact == 'supports_pick':
        b_cls, b_txt = 'ssb', '✅ Przewaga kadrowa za typem'
    elif squad.get('edgeSide') in ('home', 'away'):
        b_cls, b_txt = 'smb', f'Przewaga: {home if squad["edgeSide"] == "home" else away}'
    else:
        b_cls, b_txt = 'snb', 'Równowaga kadrowa'

    def _col(sr: Dict[str, Any], icon: str) -> str:
        bits = [f'<b>{icon} {_esc(sr.get("team"))}</b> <span class="mu">({_esc(sr.get("statusLabelPl"))})</span>']
        g = sr.get('goalie')
        if isinstance(g, dict):
            bits.append(f'🧤 {_esc(g.get("name"))} ({_esc(g.get("reason"))})')
        for p in (sr.get('starsOut') or [])[:2]:
            bits.append(f'<span class="up">★ {_esc(p.get("name"))} ({_esc(p.get("reason"))})</span>')
        for p in (sr.get('keyOut') or [])[:2]:
            bits.append(f'• {_esc(p.get("name"))} ({_esc(p.get("reason"))})')
        for p in (sr.get('doubtful') or [])[:1]:
            bits.append(f'? {_esc(p.get("name"))}')
        ft = sr.get('fatigue')
        if isinstance(ft, dict) and ft.get('high'):
            bits.append(f'📅 {ft.get("matches7d")} m./7d')
        if len(bits) == 1:
            bits.append('<span class="mu">Brak kluczowych absencji</span>')
        return '<br>'.join(bits)

    sum_pl = _scrub(squad.get('summaryPl') or '')
    sum_html = f'<div class="mu">{_esc(sum_pl)}</div>' if sum_pl else ''
    return (
        f'<div class="sq"><div class="sqh"><span>📋 Profesjonalna analiza składów</span>'
        f'<span class="{b_cls}">{_esc(b_txt)}</span></div>'
        f'<table class="sqt"><tr><td>{_col(squad.get("home") or {}, "🏠")}</td>'
        f'<td>{_col(squad.get("away") or {}, "✈️")}</td></tr></table>{sum_html}</div>'
    )


def _compact_factors_html(r: Dict[str, Any]) -> str:
    items = en.format_sport_factors_items(r, compact=True)
    if not items:
        return ''
    joined = ' · '.join(_esc(_scrub(x)) for x in items[:5])
    return f'<div class="sf">🔬 <b>Czynniki:</b> {joined}</div>'


def _compact_card_html(r: Dict[str, Any], tables: Dict[str, Any]) -> str:
    meta = r.get('_meta') or {}
    mv = meta.get('odds_move') or {}
    home = str(r.get('home_team') or '')
    away = str(r.get('away_team') or '')
    sp = str(r.get('sport') or '')
    grade = str(r.get('prediction_grade') or '-')
    tm = str(r.get('match_time') or '')[:5] or '—'
    lg = _scrub(r.get('league') or '')
    comp_cat = str(r.get('competition_category') or '').lower()
    comp_lbl = 'Puchar' if comp_cat == 'cup' else ('Liga' if comp_cat == 'league' else '')
    pick = str(meta.get('pick_code') or '?')
    pick_team = home if pick == '1' else (away if pick == '2' else 'Remis')
    pick_o = meta.get('pick_odds')
    fair_o = meta.get('fair_odds')
    vig = meta.get('vig')
    sc_prob = _safe_float(r.get('scoring_prob'))
    sc_ev = _safe_float(r.get('scoring_ev'))
    be = en.break_even_text(pick_o)

    ho = _safe_float(r.get('home_odds'))
    do = _safe_float(r.get('draw_odds'))
    ao = _safe_float(r.get('away_odds'))
    odds_line = f'1: {ho:.2f}' if ho else '1: —'
    if do:
        odds_line += f' | X: {do:.2f}'
    odds_line += f' | 2: {ao:.2f}' if ao else ' | 2: —'

    p_mv = mv.get('pick') if isinstance(mv.get('pick'), dict) else None
    if p_mv:
        pts = [f"{float(p_mv['opening']):.2f}"]
        if mv.get('morningOdds'):
            pts.append(f"08:00 {float(mv['morningOdds']):.2f}")
        if mv.get('afternoonOdds'):
            pts.append(f"15:00 {float(mv['afternoonOdds']):.2f}")
        pts.append(f"{float(p_mv['current']):.2f}")
        pct = _safe_float(p_mv.get('changePct')) or 0.0
        direction = str(p_mv.get('direction') or 'flat')
        if direction == 'down':
            mv_cls, mv_badge = 'mvd', f'<span class="dn">▼{abs(pct):.1f}% · rynek ZA typem</span>'
        elif direction == 'up':
            mv_cls, mv_badge = 'mvu', f'<span class="up">▲{abs(pct):.1f}% · rynek PRZECIW typowi</span>'
        else:
            mv_cls, mv_badge = 'mvf', 'kurs stabilny'
        mv_txt = f'<b>📈 Ruch:</b> {" → ".join(pts)} ({mv_badge})'
    else:
        mv_cls = 'mvf'
        mv_txt = '<b>📈 Ruch:</b> kurs stabilny (brak ruchu ≥2%)'
    fair_txt = f' · Fair bez marży: <b>{fair_o:.2f}</b>' + (f' (marża {vig:.1f}%)' if vig is not None else '') if fair_o else ''
    cause_html = ''
    cause = mv.get('cause') if isinstance(mv.get('cause'), dict) else None
    if cause:
        c_lbl = en._CAUSE_LABELS_PL.get(str(cause.get('category') or ''), '🔍 Przyczyna ruchu')
        c_sum = _scrub(cause.get('summary') or '')
        cause_html = f'<div class="cs"><b>{_esc(c_lbl)}:</b> {_esc(c_sum)}</div>'

    meta_bits: List[str] = [
        f'Forma: {home[:12]} {_form_icons(r.get("home_form"))} ({_form_icons(r.get("home_form_home"))}) · '
        f'{away[:12]} {_form_icons(r.get("away_form"))} ({_form_icons(r.get("away_form_away"))})'
    ]
    if (r.get('h2h_count') or 0) > 0:
        meta_bits.append(f'H2H: {r.get("home_wins_in_h2h_last5", 0)}-{r.get("away_wins_in_h2h_last5", 0)} ({r.get("h2h_count")})')
    ss_h = _safe_float(r.get('sofascore_home_win_prob'))
    ss_a = _safe_float(r.get('sofascore_away_win_prob'))
    if ss_h is not None and ss_a is not None:
        meta_bits.append(f'Głosy kibiców: {ss_h:.0f}%/{ss_a:.0f}%')

    ai_html = ''
    ai_rec = r.get('gemini_recommendation')
    ai_pred = _scrub(r.get('gemini_prediction') or '')
    if ai_rec or ai_pred:
        ai_txt = f'<b>AI [{_esc(ai_rec or "INFO")}]:</b> {_esc(ai_pred[:140])}'
        ai_html = f'<div class="ai">{ai_txt}</div>'

    ev_txt = f' · EV {sc_ev:+.2f}' if sc_ev is not None else ''
    prob_txt = f' · Model {sc_prob:.1f}%' if sc_prob is not None else ''
    be_html = f' · {_esc(be)}' if be else ''
    eid = str(r.get('event_id') or '').strip()
    link_html = (
        f' <a class="lk" href="https://picklypro.com/match?id={_esc(eid)}&sport={_esc(sp)}">Szczegóły →</a>'
        if eid else ''
    )

    return (
        f'<div class="cd">'
        f'<div class="ch"><span class="tm">{_esc(tm)}</span> '
        f'<b>{_esc(home)} vs {_esc(away)}</b> '
        f'<span class="g g{grade}">{_esc(grade)}</span>'
        f'<span class="lg">{_esc(lg)}{f" · {comp_lbl}" if comp_lbl else ""}</span></div>'
        f'<div class="pk">🎯 <b>{_esc(pick)} — {_esc(pick_team)}</b>'
        f'{f" @ <b>{pick_o:.2f}</b>" if pick_o else ""}'
        f'{prob_txt}{ev_txt}{be_html}<br><span class="mu">{_esc(odds_line)}</span>{link_html}</div>'
        f'<div class="mv {mv_cls}">{mv_txt}{fair_txt}{cause_html}</div>'
        f'{_compact_squad_html(meta.get("squad"), home, away)}'
        f'{_compact_factors_html(r)}'
        f'<div class="ft">{" | ".join(meta_bits)}</div>'
        f'{_standings_oneline(r, tables)}'
        f'{ai_html}'
        f'</div>'
    )


def build_sport_cards_html(
    day: str,
    title: str,
    sport_rows: List[Dict[str, Any]],
    tables: Dict[str, Any],
) -> str:
    """Compact CSS-class per-sport card email (fits 40-60 detailed cards under 94 KB)."""
    side_meta = (
        ('1', '🏠 Typy na gospodarzy'),
        ('2', '✈️ Typy na gości'),
        ('X', '🤝 Typy na remis'),
    )
    sections: List[str] = []
    for code, heading in side_meta:
        grp = [r for r in sport_rows if str((r.get('_meta') or {}).get('pick_code') or '') == code]
        if not grp:
            continue
        grp.sort(key=lambda r: (GRADE_ORDER.get(str(r.get('prediction_grade') or '-'), 5), str(r.get('match_time') or '99:99')))
        cards = ''.join(_compact_card_html(r, tables) for r in grp)
        sections.append(f'<h2>{heading} ({len(grp)})</h2>{cards}')
    other = [r for r in sport_rows if str((r.get('_meta') or {}).get('pick_code') or '') not in ('1', '2', 'X')]
    if other:
        sections.append(f'<h2>❔ Pozostałe ({len(other)})</h2>' + ''.join(_compact_card_html(r, tables) for r in other))

    return (
        '<!DOCTYPE html><html lang="pl"><head><meta charset="utf-8"><style>'
        'body{font-family:Arial,sans-serif;font-size:12px;color:#1e293b;margin:0;padding:10px;background:#f1f5f9}'
        '.hd{background:linear-gradient(135deg,#0f172a,#1e3a8a);color:#fff;padding:12px 14px;border-radius:10px;margin-bottom:10px}'
        '.hd h1{margin:0;font-size:15px}.hd p{margin:3px 0 0;font-size:10px;color:#cbd5e1}'
        'h2{font-size:13px;color:#0f172a;margin:12px 0 6px;border-bottom:2px solid #cbd5e1;padding-bottom:2px}'
        '.cd{background:#fff;border:1px solid #cbd5e1;border-radius:8px;padding:8px 10px;margin-bottom:7px}'
        '.ch{font-size:13px;margin-bottom:4px}.tm{background:#ea580c;color:#fff;padding:1px 5px;border-radius:4px;font-size:10px;font-weight:700}'
        '.lg{float:right;font-size:10px;color:#64748b}'
        '.g{display:inline-block;padding:0 5px;border-radius:4px;font-weight:700;font-size:10px;color:#fff;margin-left:4px}'
        '.gA{background:#16a34a}.gB{background:#2563eb}.gC{background:#d97706}.gD{background:#64748b}.gF,.g-{background:#94a3b8}'
        '.pk{background:#ecfdf5;border-left:3px solid #16a34a;padding:4px 7px;margin:4px 0;font-size:11px;border-radius:3px}'
        '.mv{padding:4px 7px;margin:4px 0;border-radius:4px;font-size:11px}'
        '.mvd{background:#f0fdf4;border:1px solid #86efac;color:#14532d}'
        '.mvu{background:#fef2f2;border:1px solid #fca5a5;color:#7f1d1d}'
        '.mvf{background:#f8fafc;border:1px solid #e2e8f0;color:#475569}'
        '.dn{color:#15803d;font-weight:700}.up{color:#b91c1c;font-weight:700}'
        '.cs{margin-top:2px;font-size:10px;color:#334155}'
        '.sq{border:1px solid #e2e8f0;border-radius:5px;padding:4px 6px;margin:4px 0;font-size:10px;background:#fff}'
        '.sqh{font-weight:700;margin-bottom:2px;color:#1e3a8a}'
        '.sqt{width:100%;border-collapse:collapse}.sqt td{width:50%;vertical-align:top;padding:1px 4px;font-size:10px;border-right:1px solid #f1f5f9}'
        '.ssb,.swb,.smb,.snb{float:right;padding:0 5px;border-radius:4px;font-size:9px;color:#fff}'
        '.ssb{background:#16a34a}.swb{background:#dc2626}.smb{background:#2563eb}.snb{background:#64748b}'
        '.ft,.st,.ai{font-size:10px;color:#475569;margin-top:3px}.st{color:#1e3a8a}.ai{color:#334155;font-style:italic}'
        '.sf{background:#eef2ff;border-left:3px solid #6366f1;padding:3px 6px;margin:3px 0;font-size:10px;color:#312e81;border-radius:3px}'
        '.mu{color:#64748b;font-size:10px}.lk{color:#1d4ed8;text-decoration:none;font-weight:700;float:right}'
        '</style></head><body>'
        f'<div class="hd"><h1>{_esc(title)}</h1>'
        f'<p>PicklyPro Engine · {_esc(day)} · {len(sport_rows)} zdarzeń · Open → 08:00 → 15:00 → Teraz · Fair bez marży · Składy i przyczyny ruchu</p></div>'
        f'{"".join(sections)}'
        '<p class="mu" style="text-align:center;margin-top:10px;">Pełne interaktywne tabele ligowe i pucharowe oraz porównywarka kursów na picklypro.com</p>'
        '</body></html>'
    )


def _render_cards_safe_chunks(
    sport_rows: List[Dict[str, Any]],
    day: str,
    tables: Dict[str, Any],
    base_subject: str,
) -> List[Dict[str, Any]]:
    """Render compact card emails, recursively splitting if any HTML exceeds GMAIL_SAFE_BYTES."""
    if not sport_rows:
        return []

    def _split(chunk: List[Dict[str, Any]], label_suffix: str = '') -> List[Tuple[List[Dict[str, Any]], str]]:
        html = build_sport_cards_html(day, f'{base_subject}{label_suffix}', chunk, tables)
        size = len(html.encode('utf-8'))
        if size <= GMAIL_SAFE_BYTES or len(chunk) <= 1:
            return [(chunk, html)]
        mid = len(chunk) // 2
        return _split(chunk[:mid]) + _split(chunk[mid:])

    parts = _split(sport_rows)
    out: List[Dict[str, Any]] = []
    for idx, (chunk, html) in enumerate(parts, 1):
        suffix = f' (cz. {idx}/{len(parts)})' if len(parts) > 1 else ''
        out.append({
            'subject': f'{base_subject}{suffix}',
            'html': html,
            'count': len(chunk),
            'bytes': len(html.encode('utf-8')),
        })
    return out


def build_afternoon_emails(
    day: str,
    rows: List[Dict[str, Any]],
    standings_by_sport: Dict[str, Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Build Email #1 (Master Summary) + detailed per-sport card emails."""
    if not rows:
        return []

    drops_n = 0
    rises_n = 0
    for r in rows:
        p_mv = ((r.get('_meta') or {}).get('odds_move') or {}).get('pick')
        if isinstance(p_mv, dict):
            if p_mv.get('direction') == 'down':
                drops_n += 1
            elif p_mv.get('direction') == 'up':
                rises_n += 1

    master_html = build_master_summary_html(day, rows)
    emails: List[Dict[str, Any]] = [{
        'subject': (
            f'📊 [16:45 Finał] PicklyPro Engine — Wszystkie zdarzenia ({len(rows)}), '
            f'Spadki ({drops_n}) i Wzrosty ({rises_n}) — {day}'
        ),
        'html': master_html,
        'count': len(rows),
        'bytes': len(master_html.encode('utf-8')),
    }]

    by_sport: Dict[str, List[Dict[str, Any]]] = {}
    for r in rows:
        by_sport.setdefault(r['sport'], []).append(r)

    minor_rows: List[Dict[str, Any]] = []
    core_set = set(lfc.CORE_FOREBET_COMPAT_SPORTS)

    for sp in sorted(by_sport):
        s_rows = by_sport[sp]
        if sp not in core_set and len(s_rows) < 5:
            minor_rows.extend(s_rows)
            continue
        emoji = en.SPORT_EMOJI.get(sp, '🏅')
        label = en.SPORT_LABEL.get(sp, sp.replace('_', ' ').title())
        tables = standings_by_sport.get(sp) or {}
        if len(s_rows) > 45:
            ab = [r for r in s_rows if str(r.get('prediction_grade') or '') in ('A', 'B')]
            rest = [r for r in s_rows if str(r.get('prediction_grade') or '') not in ('A', 'B')]
            if ab:
                emails.extend(_render_cards_safe_chunks(
                    ab, day, tables, f'{emoji} [16:45 Finał] PicklyPro Engine {label} [Grade A/B] — {day}'
                ))
            if rest:
                emails.extend(_render_cards_safe_chunks(
                    rest, day, tables, f'{emoji} [16:45 Finał] PicklyPro Engine {label} [Grade C/D] — {day}'
                ))
        else:
            emails.extend(_render_cards_safe_chunks(
                s_rows, day, tables, f'{emoji} [16:45 Finał] PicklyPro Engine {label} ({len(s_rows)} meczów) — {day}'
            ))

    if minor_rows:
        merged_tables: Dict[str, Any] = {}
        for r in minor_rows:
            merged_tables.update(standings_by_sport.get(r['sport']) or {})
        emails.extend(_render_cards_safe_chunks(
            minor_rows, day, merged_tables,
            f'🏅 [16:45 Finał] PicklyPro Engine — Pozostałe sporty ({len(minor_rows)} meczów) — {day}',
        ))

    return emails


def _send_emails_smtp(
    emails: List[Dict[str, Any]],
    to_email: str,
    from_email: str,
    password: str,
    provider: str = 'gmail',
) -> int:
    if provider not in en.SMTP_CONFIG:
        raise ValueError(f'Unknown email provider: {provider!r}')
    cfg = en.SMTP_CONFIG[provider]
    sent = 0
    with smtplib.SMTP(cfg['server'], cfg['port']) as server:
        if cfg.get('use_tls'):
            server.starttls()
        server.login(from_email, password)
        for item in emails:
            msg = MIMEMultipart('alternative')
            msg['Subject'] = item['subject']
            msg['From'] = from_email
            msg['To'] = to_email
            msg.attach(MIMEText(item['html'], 'html', 'utf-8'))
            server.send_message(msg)
            sent += 1
            print(f"   ✅ Wysłano ({item['bytes'] / 1024:.1f} KB): {item['subject']}")
    return sent


def _infer_warsaw_slot() -> str:
    try:
        hour = datetime.now(WARSAW_TZ).hour
    except Exception:
        hour = (datetime.now(timezone.utc).hour + 1) % 24
    if hour < 11:
        return '06'
    if hour < 15:
        return '13'
    return '16'


def _load_yesterday_recap(day: str, root: str = ROOT) -> Optional[Dict[str, Any]]:
    try:
        prev_day = (datetime.strptime(day, '%Y-%m-%d') - timedelta(days=1)).strftime('%Y-%m-%d')
    except ValueError:
        return None
    for candidate in (
        os.path.join(root, 'outputs', f'results_summary_{prev_day}.json'),
        os.path.join(root, 'results', f'results_summary_{prev_day}.json'),
    ):
        if os.path.isfile(candidate):
            try:
                doc = json.load(open(candidate, encoding='utf-8'))
                if isinstance(doc, dict):
                    doc.setdefault('date', prev_day)
                    return doc
            except (OSError, ValueError):
                continue
    return None


def _load_top_picks_today(day: str, root: str = ROOT) -> List[Dict[str, Any]]:
    raw: Any = None
    vault_path = os.path.join(root, 'results', 'vault', f'top_{day}.enc')
    if os.path.isfile(vault_path) and os.environ.get('PICKLY_DATA_KEY'):
        try:
            from tools import pro_vault
            raw = pro_vault.read_vault(vault_path)
        except Exception:
            raw = None
    if raw is None:
        pub_path = os.path.join(root, 'results', f'top_{day}.json')
        if os.path.isfile(pub_path):
            try:
                raw = json.load(open(pub_path, encoding='utf-8'))
            except (OSError, ValueError):
                raw = None
    picks = raw.get('picks', []) if isinstance(raw, dict) else (raw if isinstance(raw, list) else [])
    return [p for p in picks if isinstance(p, dict) and not p.get('vaultLocked') and p.get('match')]


def _load_watchdog_alerts(day: str, root: str = ROOT) -> List[str]:
    path = os.path.join(root, 'results', f'watchdog_{day}.json')
    if not os.path.isfile(path):
        return []
    try:
        doc = json.load(open(path, encoding='utf-8'))
    except (OSError, ValueError):
        return []
    issues = doc.get('issues') if isinstance(doc, dict) else []
    if not isinstance(issues, list):
        return []
    alerts: List[str] = []
    for iss in issues:
        if not isinstance(iss, dict):
            continue
        sev = str(iss.get('severity') or iss.get('level') or '').upper()
        if sev in ('ALERT', 'ERROR', 'CRITICAL'):
            msg = _scrub(iss.get('detail') or iss.get('message') or iss.get('kind') or 'Alert systemowy')
            if msg:
                alerts.append(msg[:120])
    return alerts[:5]


def _sport_from_any_filename(filename: str, day: str) -> Optional[str]:
    m = re.match(
        rf'^matches_{re.escape(day)}_([a-z0-9_]+?)(?:_forebet|_pickly|_aiscore_home|_aiscore_away|_aiscore)?\.json$',
        filename,
    )
    return m.group(1) if m else None


def _collect_all_grade_a_rows(
    day: str,
    engine_rows: List[Dict[str, Any]],
    root: str = ROOT,
    standings_by_sport: Optional[Dict[str, Dict[str, Any]]] = None,
) -> Tuple[List[Dict[str, Any]], int]:
    """Merge qualifying Grade A picks from engine rows + all daily match files.

    Caps bulk `table_tennis_aiscore_*` Grade A rows at 5 in the digest so they
    don't bury team sports, returning `(rows, omitted_table_tennis_count)`.
    """
    results_dir = os.path.join(root, 'results')
    seen: set = set()
    grade_a: List[Dict[str, Any]] = []
    tt_aiscore_kept = 0
    tt_aiscore_omitted = 0

    for r in engine_rows:
        if str(r.get('prediction_grade') or '').strip().upper() != 'A':
            continue
        key = (r['sport'], om._h2h_norm(r['home_team']), om._h2h_norm(r['away_team']))
        if key in seen:
            continue
        seen.add(key)
        grade_a.append(r)

    daily_files = sorted(glob.glob(os.path.join(results_dir, f'matches_{day}_*.json')))
    for path in daily_files:
        fname = os.path.basename(path)
        sp = _sport_from_any_filename(fname, day)
        if not sp:
            continue
        is_tt_aiscore = ('table_tennis_aiscore' in fname)
        try:
            doc = json.load(open(path, encoding='utf-8-sig'))
        except (OSError, ValueError):
            continue
        matches = doc.get('matches', doc) if isinstance(doc, dict) else doc
        if not isinstance(matches, list):
            continue
        for m in matches:
            if not isinstance(m, dict):
                continue
            g = str(m.get('predictionGrade') or m.get('prediction_grade') or '').strip().upper()
            if g != 'A':
                continue
            if m.get('nationalFriendly') is True:
                continue
            comp_t = str(m.get('competitionType') or (m.get('picklyEngine') or {}).get('competition_type') or '').lower()
            if comp_t == 'friendly':
                continue
            row = json_match_to_email_row(m, sp, day)
            ho = _safe_float(row.get('home_odds'))
            ao = _safe_float(row.get('away_odds'))
            if not (ho and ho >= 1.35 and ao and ao >= 1.35):
                continue
            key = (sp, om._h2h_norm(row['home_team']), om._h2h_norm(row['away_team']))
            if key in seen:
                continue
            if is_tt_aiscore:
                if tt_aiscore_kept >= 5:
                    tt_aiscore_omitted += 1
                    continue
                tt_aiscore_kept += 1
            seen.add(key)

            if standings_by_sport is not None and sp not in standings_by_sport:
                st = _load_standings(results_dir, day, sp)
                if st:
                    standings_by_sport[sp] = st

            is_ten = en._is_tennis_match(row)
            pick = en._model_pick_code(row, is_ten)[0] or om.displayed_pick(row)
            side = om.side_of_pick(pick, row['home_team'], row['away_team']) or row['focus_team']
            item: Dict[str, Any] = {}
            try:
                om.enrich(item, day, sp, row['home_team'], row['away_team'], side, root=root)
            except Exception:
                pass
            mv = item.get('oddsMove') if isinstance(item.get('oddsMove'), dict) else {}
            pick_o, fair_o, vig = en._match_fair_info(row, side)
            squad_rep: Optional[Dict[str, Any]] = None
            if not is_ten:
                try:
                    squad_rep = sa.analyze_squads(
                        row, day, sp, row['home_team'], row['away_team'], pick_side=side, root=root
                    )
                except Exception:
                    squad_rep = None
            row['_meta'] = {
                'side': side,
                'pick_code': pick,
                'pick_odds': pick_o,
                'fair_odds': fair_o,
                'vig': vig,
                'odds_move': mv,
                'squad': squad_rep,
            }
            grade_a.append(row)

    grade_a.sort(
        key=lambda r: (
            0 if ((r.get('_meta') or {}).get('odds_move') or {}).get('pick') else 1,
            str(r.get('match_time') or '99:99'),
            r['sport'],
        )
    )
    return grade_a, tt_aiscore_omitted


def build_scheduled_digest_emails(
    day: str,
    rows: List[Dict[str, Any]],
    standings_by_sport: Dict[str, Dict[str, Any]],
    slot: str = '16',
    root: str = ROOT,
) -> List[Dict[str, Any]]:
    """Build ONE clean consolidated scheduled digest email (< 94 KB) for 06/13/16 PL."""
    slot_key = slot if slot in SLOT_META else '16'
    emoji, slot_label, slot_subtitle = SLOT_META[slot_key]
    merged_standings = dict(standings_by_sport or {})
    grade_a_rows, omitted_tt = _collect_all_grade_a_rows(day, rows, root=root, standings_by_sport=merged_standings)
    grade_b_rows = [r for r in rows if str(r.get('prediction_grade') or '').strip().upper() == 'B']
    top_picks = _load_top_picks_today(day, root=root)
    yesterday_recap = _load_yesterday_recap(day, root=root) if slot_key == '06' else None
    watchdog_alerts = _load_watchdog_alerts(day, root=root)

    if not grade_a_rows and not rows and not top_picks and not yesterday_recap:
        return []

    # KPI metrics across union of Grade A + engine rows (deduped)
    seen_kpi: set = set()
    all_for_kpi: List[Dict[str, Any]] = []
    for r in grade_a_rows + rows:
        k = (r['sport'], om._h2h_norm(r['home_team']), om._h2h_norm(r['away_team']))
        if k not in seen_kpi:
            seen_kpi.add(k)
            all_for_kpi.append(r)

    drops_n = 0
    rises_n = 0
    with_cause_n = 0
    movers: List[Tuple[float, Dict[str, Any]]] = []
    sport_counts: Dict[str, int] = {}
    for r in all_for_kpi:
        sport_counts[r['sport']] = sport_counts.get(r['sport'], 0) + 1
        mv = (r.get('_meta') or {}).get('odds_move') or {}
        p_mv = mv.get('pick') if isinstance(mv.get('pick'), dict) else None
        if p_mv:
            pct = _safe_float(p_mv.get('changePct')) or 0.0
            d = str(p_mv.get('direction') or '')
            if d == 'down':
                drops_n += 1
            elif d == 'up':
                rises_n += 1
            if abs(pct) >= MOVER_MIN_ABS_PCT:
                movers.append((abs(pct), r))
        if isinstance(mv.get('cause'), dict) and mv['cause'].get('category') not in (None, '', 'market_unknown'):
            with_cause_n += 1
    movers.sort(key=lambda x: -x[0])

    # Optional alert strip (only when real ALERT issues exist)
    alert_html = ''
    if watchdog_alerts:
        alert_text = ' · '.join(_esc(a) for a in watchdog_alerts[:3])
        alert_html = f'<div class="al">⚠️ <b>Uwaga systemowa ({len(watchdog_alerts)}):</b> {alert_text}</div>'

    # Optional TOP picks block
    top_html = ''
    if top_picks:
        t_items = []
        for p in top_picks[:8]:
            m_name = _esc(_scrub(p.get('match') or ''))
            p_pick = _esc(_scrub(p.get('pick') or ''))
            p_odds = _safe_float(p.get('odds2') or p.get('odds'))
            p_grade = _esc(str(p.get('grade') or '-').upper())
            sp_em = en.SPORT_EMOJI.get(str(p.get('sport') or ''), '🏅')
            odds_str = f' @ <b>{p_odds:.2f}</b>' if p_odds else ''
            t_items.append(f'<li>{sp_em} <span class="g g{p_grade}">{p_grade}</span> <b>{m_name}</b> → {p_pick}{odds_str}</li>')
        top_html = f'<h2>⭐ TOP Picks dnia ({len(top_picks)})</h2><ul class="tp">{"".join(t_items)}</ul>'

    # Optional yesterday recap (06:00 slot only)
    recap_html = ''
    if isinstance(yesterday_recap, dict):
        y_day = _esc(str(yesterday_recap.get('date') or ''))
        stats = yesterday_recap.get('stats') if isinstance(yesterday_recap.get('stats'), dict) else yesterday_recap
        won = stats.get('won')
        lost = stats.get('lost')
        acc = _safe_float(stats.get('accuracy'))
        roi = _safe_float(stats.get('roi'))
        bits = []
        if won is not None and lost is not None:
            bits.append(f'<b>{won}W / {lost}L</b>')
        if acc is not None:
            bits.append(f'Trafność: <b>{acc:.1f}%</b>')
        if roi is not None:
            bits.append(f'ROI: <b>{roi:+.1f}%</b>')
        if bits:
            recap_html = f'<div class="rc">📊 <b>Wyniki wczoraj ({y_day}):</b> {" · ".join(bits)}</div>'

    # Top movers section
    movers_rows = [_master_row_html(r, include_cause_summary=True) for _, r in movers[:15]]
    if movers_rows:
        movers_html = (
            f'<h2>⚡ Największe ruchy kursów (≥{MOVER_MIN_ABS_PCT:.0f}%)</h2>'
            '<table class="t"><tr><th>Godz.</th><th>Mecz</th><th class="c">Typ</th>'
            '<th class="r">Open→08→15→Teraz</th><th class="r">Fair</th><th>Przyczyna / Skład</th></tr>'
            f'{"".join(movers_rows)}</table>'
        )
    else:
        movers_html = (
            '<h2>⚡ Największe ruchy kursów</h2>'
            '<p class="mu">Brak zarejestrowanych ruchów ≥3% na wytypowaną stronę w tym oknie.</p>'
        )

    sport_summary_line = ' · '.join(
        f"{en.SPORT_EMOJI.get(sp, '🏅')} {_esc(en.SPORT_LABEL.get(sp, sp.replace('_', ' ').title()))} {cnt}"
        for sp, cnt in sorted(sport_counts.items(), key=lambda x: -x[1])
    )
    omitted_tt_note = (
        f'<p class="mu">Ponadto {omitted_tt} dodatkowych typów Grade A z tenisa stołowego dostępnych w aplikacji.</p>'
        if omitted_tt > 0 else ''
    )

    subject = (
        f'{emoji} [{slot_label}] PicklyPro — Grade A ({len(grade_a_rows)}), '
        f'Ruchy kursów (▼{drops_n}/▲{rises_n}) — {day}'
    )

    def _render(ga_slice: List[Dict[str, Any]], gb_limit: int, movers_limit: int, part_label: str = '') -> str:
        if ga_slice:
            ga_html = ''.join(_compact_card_html(r, merged_standings.get(r['sport']) or {}) for r in ga_slice)
        else:
            ga_html = '<div class="mv mvf">Brak gotowych typów Grade A na ten moment — sprawdź poniżej najsilniejsze typy Grade B lub otwórz panel na żywo.</div>'
            if grade_b_rows and not part_label:
                ga_html += ''.join(_compact_card_html(r, merged_standings.get(r['sport']) or {}) for r in grade_b_rows[:5])

        m_html = movers_html
        if movers_limit < len(movers_rows):
            if movers_limit > 0:
                m_html = (
                    f'<h2>⚡ Największe ruchy kursów (≥{MOVER_MIN_ABS_PCT:.0f}%)</h2>'
                    '<table class="t"><tr><th>Godz.</th><th>Mecz</th><th class="c">Typ</th>'
                    '<th class="r">Open→08→15→Teraz</th><th class="r">Fair</th><th>Przyczyna / Skład</th></tr>'
                    f'{"".join(movers_rows[:movers_limit])}</table>'
                )
            else:
                m_html = ''

        gb_html = ''
        if gb_limit > 0 and grade_b_rows:
            b_body = ''.join(_master_row_html(r, include_cause_summary=False) for r in grade_b_rows[:gb_limit])
            more_b = (
                f'<div class="mu" style="margin-top:4px;">Pokazano {min(gb_limit, len(grade_b_rows))} z {len(grade_b_rows)} typów Grade B. Pełna lista na picklypro.com.</div>'
                if len(grade_b_rows) > gb_limit else ''
            )
            gb_html = (
                f'<h2>📋 Skrót Grade B ({len(grade_b_rows)})</h2>'
                '<table class="t"><tr><th>Godz.</th><th>Mecz</th><th class="c">Typ</th>'
                '<th class="r">Kurs</th><th class="r">Fair</th><th>Ruch / Skład</th></tr>'
                f'{b_body}</table>{more_b}'
            )

        return (
            '<!DOCTYPE html><html lang="pl"><head><meta charset="utf-8"><style>'
            'body{font-family:Arial,sans-serif;font-size:12px;color:#1e293b;margin:0;padding:10px;background:#f1f5f9}'
            '.hd{background:linear-gradient(135deg,#0f172a,#1e3a8a);color:#fff;padding:14px 16px;border-radius:10px;margin-bottom:10px}'
            '.hd h1{margin:0;font-size:17px}.hd p{margin:4px 0 10px;font-size:11px;color:#cbd5e1}'
            '.cta{display:inline-block;background:#f59e0b;color:#0f172a!important;text-decoration:none;font-weight:700;padding:8px 14px;border-radius:7px;font-size:12px}'
            '.al{background:#fef2f2;border:1px solid #fca5a5;color:#991b1b;border-radius:7px;padding:7px 10px;margin-bottom:8px;font-size:11px}'
            '.rc{background:#eef2ff;border:1px solid #c7d2fe;color:#1e3a8a;border-radius:7px;padding:7px 10px;margin-bottom:8px;font-size:11px}'
            '.kpi{width:100%;border-collapse:separate;border-spacing:5px;margin:0 -5px 8px}'
            '.kpi td{background:#fff;border:1px solid #e2e8f0;border-radius:8px;padding:7px;text-align:center;width:20%}'
            '.kpi b{display:block;font-size:17px;color:#0f172a}.kpi span{font-size:10px;color:#64748b}'
            'h2{font-size:13px;color:#0f172a;margin:12px 0 6px;border-bottom:2px solid #cbd5e1;padding-bottom:2px}'
            '.cd{background:#fff;border:1px solid #cbd5e1;border-radius:8px;padding:8px 10px;margin-bottom:7px}'
            '.ch{font-size:13px;margin-bottom:4px}.tm{background:#ea580c;color:#fff;padding:1px 5px;border-radius:4px;font-size:10px;font-weight:700}'
            '.lg{float:right;font-size:10px;color:#64748b}'
            '.g{display:inline-block;padding:0 5px;border-radius:4px;font-weight:700;font-size:10px;color:#fff;margin-left:3px}'
            '.gA{background:#16a34a}.gB{background:#2563eb}.gC{background:#d97706}.gD{background:#64748b}.gF,.g-{background:#94a3b8}'
            '.pk{background:#ecfdf5;border-left:3px solid #16a34a;padding:4px 7px;margin:4px 0;font-size:11px;border-radius:3px}'
            '.mv{padding:4px 7px;margin:4px 0;border-radius:4px;font-size:11px}'
            '.mvd{background:#f0fdf4;border:1px solid #86efac;color:#14532d}'
            '.mvu{background:#fef2f2;border:1px solid #fca5a5;color:#7f1d1d}'
            '.mvf{background:#f8fafc;border:1px solid #e2e8f0;color:#475569}'
            '.dn{color:#15803d;font-weight:700}.up{color:#b91c1c;font-weight:700}.fl{color:#94a3b8}'
            '.cs{margin-top:2px;font-size:10px;color:#334155}'
            '.sq{border:1px solid #e2e8f0;border-radius:5px;padding:4px 6px;margin:4px 0;font-size:10px;background:#fff}'
            '.sqh{font-weight:700;margin-bottom:2px;color:#1e3a8a}'
            '.sqt{width:100%;border-collapse:collapse}.sqt td{width:50%;vertical-align:top;padding:1px 4px;font-size:10px;border-right:1px solid #f1f5f9}'
            '.ssb,.swb,.smb,.snb{float:right;padding:0 5px;border-radius:4px;font-size:9px;color:#fff}'
            '.ssb{background:#16a34a}.swb{background:#dc2626}.smb{background:#2563eb}.snb{background:#64748b}'
            '.sf{background:#eef2ff;border-left:3px solid #6366f1;padding:3px 6px;margin:3px 0;font-size:10px;color:#312e81;border-radius:3px}'
            '.ft,.st,.ai{font-size:10px;color:#475569;margin-top:3px}.st{color:#1e3a8a}.ai{color:#334155;font-style:italic}'
            '.t{width:100%;border-collapse:collapse;background:#fff;border:1px solid #e2e8f0;font-size:11px;margin-bottom:6px}'
            '.t th{background:#f1f5f9;color:#334155;text-align:left;padding:4px 5px;border-bottom:1px solid #cbd5e1;font-size:10px}'
            '.t td{padding:3px 5px;border-bottom:1px solid #f1f5f9;vertical-align:top}'
            '.tp{margin:4px 0 8px;padding-left:18px;font-size:11px;line-height:1.5}'
            '.c{text-align:center;white-space:nowrap}.r{text-align:right;white-space:nowrap}.n{font-size:10px;color:#475569}'
            '.mu{color:#64748b;font-size:10px}.lk{color:#1d4ed8;text-decoration:none;font-weight:700;float:right}'
            '.ss{color:#15803d;font-weight:700}.sw{color:#b91c1c;font-weight:700}.sm{color:#1d4ed8}'
            '</style></head><body>'
            f'<div class="hd"><h1>{emoji} PicklyPro — {_esc(slot_label)}{_esc(part_label)} ({_esc(day)})</h1>'
            f'<p>{_esc(slot_subtitle)} · Brak spamu: maile tylko 06:00 i 16:00 (weekend +13:00)</p>'
            '<a class="cta" href="https://picklypro.com/grade-a">👑 Otwórz panel Grade A + Analizę Kursów w aplikacji →</a></div>'
            f'{alert_html}{recap_html}'
            '<table class="kpi"><tr>'
            f'<td><b style="color:#16a34a">{len(grade_a_rows)}</b><span>Grade A</span></td>'
            f'<td><b style="color:#2563eb">{len(grade_b_rows)}</b><span>Grade B</span></td>'
            f'<td><b style="color:#15803d">{drops_n}</b><span>Spadki ▼ (za)</span></td>'
            f'<td><b style="color:#b91c1c">{rises_n}</b><span>Wzrosty ▲ (przeciw)</span></td>'
            f'<td><b style="color:#1d4ed8">{with_cause_n}</b><span>Z przyczyną</span></td>'
            '</tr></table>'
            f'<h2>👑 Grade A Exclusive — pełna analiza kursów i składów ({len(grade_a_rows)})</h2>'
            f'{ga_html}{omitted_tt_note}'
            f'{"" if part_label else m_html}'
            f'{"" if part_label else top_html}'
            f'{"" if part_label else gb_html}'
            + (f'<p class="mu">Sporty w raporcie: {sport_summary_line}</p>' if sport_summary_line else '')
            + '<p class="mu" style="text-align:center;margin-top:12px;">Wszystkie workflow pracują normalnie w tle · Pełna oferta, tabele i ruchy kursów na <a href="https://picklypro.com">picklypro.com</a></p>'
            '</body></html>'
        )

    # First try fitting everything into ONE single email (< 94 KB) by trimming Grade B / movers if needed.
    for gb_lim, mv_lim in ((20, 15), (10, 15), (5, 10), (0, 10), (0, 5), (0, 0)):
        html = _render(grade_a_rows, gb_lim, mv_lim)
        sz = len(html.encode('utf-8'))
        if sz <= GMAIL_SAFE_BYTES:
            return [{
                'subject': subject,
                'html': html,
                'count': len(grade_a_rows) or len(all_for_kpi),
                'bytes': sz,
            }]

    # Fallback: only if Grade A cards ALONE exceed 94 KB, split Grade A cleanly.
    def _split_ga(chunk: List[Dict[str, Any]]) -> List[Tuple[List[Dict[str, Any]], str]]:
        h = _render(chunk, 0, 0, part_label=' ')
        if len(h.encode('utf-8')) <= GMAIL_SAFE_BYTES or len(chunk) <= 1:
            return [(chunk, h)]
        mid = len(chunk) // 2
        return _split_ga(chunk[:mid]) + _split_ga(chunk[mid:])

    parts = _split_ga(grade_a_rows)
    out: List[Dict[str, Any]] = []
    for idx, (chunk, html) in enumerate(parts, 1):
        out.append({
            'subject': f'{subject} (cz. {idx}/{len(parts)})',
            'html': html,
            'count': len(chunk),
            'bytes': len(html.encode('utf-8')),
        })
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description='PicklyPro scheduled digest & final afternoon emailer')
    ap.add_argument('--date', default='', help='Target date YYYY-MM-DD (default: today Europe/Warsaw)')
    ap.add_argument('--slot', default='auto', choices=['auto', '06', '13', '16'], help='Digest window slot')
    ap.add_argument('--digest-only', action='store_true', help='Send ONE consolidated Grade A + odds-movement digest email')
    ap.add_argument('--to', default=os.getenv('EMAIL_RECIPIENT', ''))
    ap.add_argument('--from-email', default=os.getenv('EMAIL_SENDER', ''))
    ap.add_argument('--password', default=os.getenv('EMAIL_PASSWORD', ''))
    ap.add_argument('--provider', default='gmail', choices=['gmail', 'outlook', 'yahoo'])
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--force', action='store_true', help='Send even if ledger already exists for this date/slot')
    ap.add_argument('--out-dir', default='', help='Optional directory to write preview HTML files')
    args = ap.parse_args()

    day = args.date.strip() or _today_warsaw()
    slot = _infer_warsaw_slot() if args.slot == 'auto' else args.slot
    ledger_name = f'pickly_digest_sent_{day}_{slot}.json' if args.digest_only else f'pickly_afternoon_sent_{day}.json'
    ledger_path = os.path.join(ROOT, 'outputs', ledger_name)
    if os.path.isfile(ledger_path) and not args.force and not args.dry_run:
        print(f'ℹ️ Digest already sent for {day} ({ledger_name}) — skipping (use --force to resend).')
        return 0

    rows, standings_by_sport = collect_afternoon_data(day, root=ROOT)
    if args.digest_only:
        emails = build_scheduled_digest_emails(day, rows, standings_by_sport, slot=slot, root=ROOT)
        if not emails:
            print(f'ℹ️ Brak danych do wysłania w oknie {slot}:00 dla {day}.')
            return 0
        print(f'📧 [Digest {slot}:00] {day}: {len(rows)} zdarzeń silnika → {len(emails)} mail(i)')
    else:
        if not rows:
            print(f'ℹ️ Brak zakwalifikowanych zdarzeń PicklyPro Engine z kursami dla {day}.')
            return 0
        emails = build_afternoon_emails(day, rows, standings_by_sport)
        print(f'📧 [16:45 Finał] {day}: {len(rows)} zdarzeń → {len(emails)} maili')

    for i, item in enumerate(emails, 1):
        print(f"   [{i}] {item['bytes'] / 1024:5.1f} KB | {item['count']:3d} meczów | {item['subject']}")

    if args.out_dir:
        os.makedirs(args.out_dir, exist_ok=True)
        for i, item in enumerate(emails, 1):
            prefix = f'digest_{day}_{slot}' if args.digest_only else f'afternoon_{day}'
            p = os.path.join(args.out_dir, f'{prefix}_{i:02d}.html')
            with open(p, 'w', encoding='utf-8') as fh:
                fh.write(item['html'])
        print(f'   💾 Zapisano podglądy HTML w {args.out_dir}')

    if args.dry_run:
        return 0

    if not args.to or not args.from_email or not args.password:
        print('❌ Brak danych SMTP (EMAIL_RECIPIENT / EMAIL_SENDER / EMAIL_PASSWORD).')
        return 1

    sent = _send_emails_smtp(emails, args.to, args.from_email, args.password, provider=args.provider)
    os.makedirs(os.path.dirname(ledger_path), exist_ok=True)
    with open(ledger_path, 'w', encoding='utf-8') as fh:
        json.dump(
            {
                'date': day,
                'slot': slot if args.digest_only else 'afternoon',
                'digest_only': bool(args.digest_only),
                'sent_at': datetime.now(timezone.utc).isoformat(),
                'email_count': sent,
                'total_matches': len(rows),
                'sports': sorted({r['sport'] for r in rows}),
            },
            fh,
            ensure_ascii=False,
            indent=2,
        )
    print(f'📋 Ledger zapisany: {ledger_path}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
