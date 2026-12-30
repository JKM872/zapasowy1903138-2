"""
Moduł do wysyłania powiadomień email o kwalifikujących się meczach

NOWE: Sekcje pre-posortowanych kursów (home/draw/away) - od najwyższych do najniższych
"""

import smtplib
import math
import json
import os
import re
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import Any, Dict, List, Optional, Tuple
import pandas as pd
from datetime import datetime


# ============================================================================
# GLOBAL HELPER FUNCTIONS - Obsługa NaN, None i różnych formatów danych
# ============================================================================

def ensure_ai_prediction_dict(val: Any) -> Dict[str, Any]:
    """
    Normalizuje ai_prediction do dict.
    Po read_csv dict jest serializowany do stringa JSON — ta funkcja odwraca to.
    Obsługuje: dict (passthrough), JSON string, None, NaN, pusty string.
    """
    if isinstance(val, dict):
        return {str(k): v for k, v in val.items()}  # type: ignore[union-attr]
    if val is None:
        return {}
    if isinstance(val, float):
        return {}  # NaN z pandas
    if isinstance(val, str):
        s = val.strip()
        if not s or s.lower() in ('nan', 'none', '{}'):
            return {}
        try:
            parsed = json.loads(s.replace("'", '"'))
            if isinstance(parsed, dict):
                return {str(k): v for k, v in parsed.items()}  # type: ignore[union-attr]
        except (json.JSONDecodeError, ValueError):
            pass
    return {}


def _is_smtp_suppressed() -> bool:
    """Return True when scheduled runs silence SMTP while preserving manifests."""
    return os.environ.get('PICKLY_SUPPRESS_SMTP', '').strip().lower() in ('1', 'true', 'yes')


def is_nan_or_none(val: Any) -> bool:
    """
    Sprawdza czy wartość jest NaN, None lub pustym stringiem.
    Obsługuje różne formaty pandas/numpy NaN.
    """
    if val is None:
        return True
    if isinstance(val, str):
        return val.strip() == '' or val.lower() == 'nan' or val.lower() == 'none'
    if isinstance(val, float):
        try:
            return math.isnan(val)
        except (TypeError, ValueError):
            return False
    return False


def safe_value(val: Any, default: Any = '') -> Any:
    """
    Zwraca wartość lub default jeśli wartość jest NaN/None.
    """
    if is_nan_or_none(val):
        return default
    return val


def safe_float(val: Any, default: float = 0.0) -> float:
    """
    Bezpiecznie konwertuje wartość na float.
    Obsługuje NaN, None, stringi, etc.
    """
    if is_nan_or_none(val):
        return default
    try:
        result = float(val)
        if math.isnan(result):
            return default
        return result
    except (ValueError, TypeError):
        return default


def parse_form_list(form_data: Any) -> List[str]:
    """
    Parsuje dane formy z różnych formatów (string, lista, etc.) do listy.
    Obsługuje formaty: ['W', 'L', 'D'], "['W', 'L', 'D']", "W-L-D", "WLD", etc.
    """
    if is_nan_or_none(form_data):
        return []
    
    # Już jest listą
    if isinstance(form_data, list):
        return [str(x).strip().upper() for x in form_data if x]  # type: ignore[union-attr]
    
    # String - parsuj
    if isinstance(form_data, str):
        form_str = form_data.strip()
        if not form_str:
            return []
        
        # Format: "['W', 'L', 'D']" - stringified list
        if form_str.startswith('[') and form_str.endswith(']'):
            try:
                import ast
                parsed = ast.literal_eval(form_str)
                if isinstance(parsed, list):
                    return [str(x).strip().upper() for x in parsed if x]  # type: ignore[union-attr]
            except (ValueError, SyntaxError):
                pass
        
        # Format: "W-L-D" lub "W,L,D"
        for sep in ['-', ',', ' ', ';']:
            if sep in form_str:
                return [x.strip().upper() for x in form_str.split(sep) if x.strip()]
        
        # Format: "WLDWD" - pojedyncze znaki
        if all(c.upper() in 'WLD' for c in form_str if c.strip()):
            return [c.upper() for c in form_str if c.upper() in 'WLD']
    
    return []


# Ile ostatnich meczów pokazujemy w kafelku formy. Silnik liczy formę z tego
# samego okna (football_scoring_engine.FORM_DECAY_WINDOW), więc czytelnik widzi
# dokładnie te mecze, na których oparta jest predykcja — a nie pierwsze pięć
# z dłuższej serii, jak było wcześniej.
FORM_ICONS_SHOWN = 5

# Ile z nich rozpisujemy z datą, wynikiem i przeciwnikiem.
RECENT_MATCHES_SHOWN = 5


def _render_recent_matches(recent: Any, title: str,
                           limit: int = RECENT_MATCHES_SHOWN) -> str:
    """Rozpisuje ostatnie mecze: data, wynik, przeciwnik, gdzie grano.

    Same kolorowe kółka mówią tylko tyle, że ktoś przegrał — nie z kim ani jak.
    Przy formie liczonej z magazynu wyników mamy realne wyniki, więc pokazujemy
    je wprost; to jedyny sposób, żeby czytelnik mógł ocenić, czy seria zwycięstw
    to seria nad kimkolwiek.
    """
    if not isinstance(recent, list) or not recent:
        return ''

    colors = {'W': '#4CAF50', 'L': '#F44336', 'D': '#FF9800'}
    rows: list[str] = []
    for item in recent[:limit]:
        if not isinstance(item, dict):
            continue
        outcome = str(item.get('outcome', '')).upper()[:1]
        date = safe_value(item.get('date'), '')
        score = safe_value(item.get('score'), '')
        opponent = safe_value(item.get('opponent'), '')
        venue = '🏠' if item.get('at_home') else '✈️'
        rows.append(
            '<div style="display:flex;justify-content:space-between;'
            'font-size:10px;color:#555;padding:2px 0;'
            'border-bottom:1px solid #f0f0f0;">'
            f'<span style="width:14px;color:{colors.get(outcome, "#999")};'
            f'font-weight:bold;">{outcome or "?"}</span>'
            f'<span style="width:64px;color:#999;">{date}</span>'
            f'<span style="width:16px;">{venue}</span>'
            f'<span style="flex:1;text-align:left;overflow:hidden;">{opponent}</span>'
            f'<span style="width:40px;text-align:right;font-weight:bold;">{score or "—"}</span>'
            '</div>'
        )

    if not rows:
        return ''
    return (
        '<div style="margin-top:6px;padding-top:4px;border-top:1px solid #eee;">'
        f'<div style="font-size:9px;color:#999;margin-bottom:2px;">{title}</div>'
        + ''.join(rows) + '</div>'
    )


def format_odds_value(val: Any) -> str:
    """
    Formatuje wartość kursu do wyświetlenia.
    """
    if is_nan_or_none(val):
        return '—'
    try:
        f = float(val)
        if math.isnan(f) or f <= 0:
            return '—'
        return f'{f:.2f}'
    except (ValueError, TypeError):
        return '—'


def has_valid_odds(match: Dict[str, Any]) -> bool:
    """
    Sprawdza czy mecz ma przynajmniej jeden ważny kurs.
    """
    home = safe_float(match.get('home_odds'))
    away = safe_float(match.get('away_odds'))
    return home > 0 or away > 0


def _render_team_logos_row(home_logo: str, away_logo: str, home_name: str, away_name: str) -> str:
    """Render an optional row of team badge images above the team names line."""
    if not home_logo and not away_logo:
        return ''
    parts: list[str] = []
    if home_logo:
        parts.append(
            f'<img src="{home_logo}" alt="{home_name}" width="36" height="36" '
            f'style="border-radius:50%;object-fit:contain;background:#f5f5f5;" '
            f'onerror="this.style.display=\'none\'">'
        )
    else:
        parts.append('<span style="display:inline-block;width:36px;"></span>')
    parts.append('<span style="display:inline-block;width:24px;"></span>')
    if away_logo:
        parts.append(
            f'<img src="{away_logo}" alt="{away_name}" width="36" height="36" '
            f'style="border-radius:50%;object-fit:contain;background:#f5f5f5;" '
            f'onerror="this.style.display=\'none\'">'
        )
    else:
        parts.append('<span style="display:inline-block;width:36px;"></span>')
    return f'<div style="margin-bottom:8px;">{"".join(parts)}</div>'


def _clean_odds_for_render(val: Any) -> Optional[float]:
    """
    Czyści wartość kursu przed renderowaniem - zamienia string 'nan' na None.
    Obsługuje: None, string 'nan', float NaN, pandas NaN, numpy NaN.
    """
    if val is None:
        return None
    
    # Sprawdź pandas/numpy NaN
    try:
        if pd.isna(val):
            return None
    except (TypeError, ValueError):
        pass
    
    if isinstance(val, str):
        if val.lower() == 'nan' or val.lower() == 'none' or val.strip() == '':
            return None
        try:
            return float(val)
        except ValueError:
            return None
    if isinstance(val, float):
        if math.isnan(val):
            return None
        return val
    try:
        return float(val)
    except (ValueError, TypeError):
        return None


def _sofascore_status(match: Dict[str, Any]) -> Optional[bool]:
    """Zwróć tri-state status SofaScore dla rekordu meczu.

    - ``True``  — scraper próbował i znalazł dane (mogą być częściowe);
    - ``False`` — scraper próbował i jawnie nie znalazł (placeholder w mailu);
    - ``None``  — nie wiemy (legacy CSV/dict bez kolumny ``sofascore_found``).

    Czytane jest pole ``match['sofascore_found']``; akceptujemy wartości
    bool, stringi ``'true'/'false'/'nan'/'none'`` i ``None``/NaN, bo CSV
    często serializuje wszystko do stringa.
    """
    raw = match.get('sofascore_found')
    if raw is None:
        return None
    if isinstance(raw, bool):
        return raw
    try:
        if pd.isna(raw):  # type: ignore[arg-type]
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(raw, str):
        s = raw.strip().lower()
        if s in ('true', '1', 'yes'):
            return True
        if s in ('false', '0', 'no'):
            return False
        if s in ('', 'nan', 'none'):
            return None
    if isinstance(raw, (int, float)):
        try:
            if math.isnan(float(raw)):
                return None
        except (TypeError, ValueError):
            pass
        return bool(raw)
    return None


def _summarize_sofascore_coverage(matches: List[Dict[str, Any]]) -> Dict[str, int]:
    """Podlicz pokrycie SofaScore Fan Vote w paczce meczów wysyłanych mailem.

    Zwraca słownik z licznikami:
    - ``with_data``     — sekcja Fan Vote będzie wyrenderowana z liczbami,
    - ``placeholder``   — sekcja będzie pokazana jako "brak danych" (sofascore_found=False),
    - ``hidden``        — sekcja będzie cicho ukryta (legacy, brak sofascore_found).
    Plus rozbicie ``skip_reasons`` (np. ``not_found=12``).

    Logujemy to przed wysyłką, żeby od razu wiedzieć, czy problem leży w
    scraperze (mass ``placeholder``/``not_found``) czy w starym CSV bez
    flagi (mass ``hidden``).
    """
    counts = {"with_data": 0, "placeholder": 0, "hidden": 0}
    skip_reasons: Dict[str, int] = {}
    for m in matches:
        h, d, a, v = _sofascore_from_match(m)
        has_data = h is not None or d is not None or a is not None or v > 0
        if has_data:
            counts["with_data"] += 1
            continue
        status = _sofascore_status(m)
        if status is False:
            counts["placeholder"] += 1
            reason = m.get("sofascore_skip_reason") or "unknown"
            if isinstance(reason, float):
                try:
                    if math.isnan(reason):
                        reason = "unknown"
                except (TypeError, ValueError):
                    pass
            key = str(reason).split(":", 1)[0]
            skip_reasons[key] = skip_reasons.get(key, 0) + 1
        else:
            counts["hidden"] += 1
    if skip_reasons:
        counts["_skip_reasons"] = skip_reasons  # type: ignore[assignment]
    return counts


def _log_sofascore_coverage(matches: List[Dict[str, Any]], label: str = "") -> None:
    """Wypisz na stdout zwięzłe podsumowanie pokrycia SofaScore.

    Cel: gdy użytkownik raportuje "nie ma sofascore fan vote w mailu",
    od razu po logach widać, czy to problem braku danych (scraper) czy
    błędnego mapowania (legacy hidden).
    """
    if not matches:
        return
    summary = _summarize_sofascore_coverage(matches)
    total = len(matches)
    prefix = f"   🗳️ SofaScore Fan Vote{f' [{label}]' if label else ''}:"
    print(
        f"{prefix} {summary['with_data']}/{total} z danymi"
        f" | {summary['placeholder']} placeholder (próbowano, brak)"
        f" | {summary['hidden']} ukryte (legacy)"
    )
    skip = summary.get("_skip_reasons")
    if isinstance(skip, dict) and skip:
        parts = [f"{k}={v}" for k, v in sorted(skip.items())]
        print(f"      ↳ skip_reasons: {', '.join(parts)}")


def _h2h_line(match: Dict[str, Any], home: str, away: str, subject: str = '') -> str:
    """Readable H2H: 'H2H: Arsenal 3-1-1 (last: 2026-04-12 Arsenal 2-1 Chelsea)'."""
    import ast
    import html
    import h2h_summary
    rows = match.get('h2h_last5')
    if isinstance(rows, str):
        try:
            rows = ast.literal_eval(rows)
        except (ValueError, SyntaxError):
            rows = []
    s = h2h_summary.summarize(rows, home, away)
    if not s.get('edge'):
        return h2h_summary.NO_H2H
    return html.escape(h2h_summary.format_line(s, home, away, subject or None))


def _sofascore_from_match(match: Dict[str, Any]) -> tuple:
    """Zwróć (home, draw, away, votes) dla bloku Fan Vote w mailu.

    Najpierw bierze płaskie pola (`sofascore_home_win_prob`, …), a w razie
    braku — sięga do zagnieżdżonego ``match['sofascore']`` (klucze ``home`` /
    ``draw`` / ``away`` / ``votes``), żeby zachować spójność z kontraktem
    używanym w :mod:`api_server` i artefaktach JSON. ``sofascore`` może być
    słownikiem albo stringiem JSON (po round-tripie przez CSV).
    """
    flat_home = match.get('sofascore_home_win_prob')
    if is_nan_or_none(flat_home):
        flat_home = match.get('sofascore_home')
    flat_draw = match.get('sofascore_draw_prob')
    if is_nan_or_none(flat_draw):
        flat_draw = match.get('sofascore_draw')
    flat_away = match.get('sofascore_away_win_prob')
    if is_nan_or_none(flat_away):
        flat_away = match.get('sofascore_away')
    flat_votes = match.get('sofascore_total_votes')
    if is_nan_or_none(flat_votes):
        flat_votes = match.get('sofascore_votes')

    nested_raw = match.get('sofascore')
    nested: Dict[str, Any] = {}
    if isinstance(nested_raw, dict):
        nested = nested_raw  # type: ignore[assignment]
    elif isinstance(nested_raw, str):
        s = nested_raw.strip()
        if s and s.lower() not in ('nan', 'none'):
            try:
                parsed = json.loads(s.replace("'", '"'))
                if isinstance(parsed, dict):
                    nested = parsed  # type: ignore[assignment]
            except (json.JSONDecodeError, ValueError):
                nested = {}

    def _coalesce(flat: Any, key: str) -> Any:
        if not is_nan_or_none(flat):
            return flat
        return nested.get(key) if nested else None

    home_raw = _coalesce(flat_home, 'home')
    draw_raw = _coalesce(flat_draw, 'draw')
    away_raw = _coalesce(flat_away, 'away')
    votes_raw = _coalesce(flat_votes, 'votes')

    home = safe_float(home_raw) if not is_nan_or_none(home_raw) else None
    draw = safe_float(draw_raw) if not is_nan_or_none(draw_raw) else None
    away = safe_float(away_raw) if not is_nan_or_none(away_raw) else None
    votes = int(safe_float(votes_raw)) if not is_nan_or_none(votes_raw) else 0
    return home, draw, away, votes


def _canonical_pick_code(raw: Any, is_tennis: bool = False) -> Optional[str]:
    """
    Normalizuj surowy typ modelu/Forebet do kodu '1' / 'X' / '2'.

    Dwa silniki mówią różnymi językami i litera 'A' znaczy w nich co innego:
    w 1X2 (Forebet, piłka) 'A' to *Away*, a w silniku tenisowym 'A' to
    *gracz A*, czyli GOSPODARZ. Bez rozróżnienia typ tenisowy 'A' był
    tłumaczony na '2' i ten sam mecz pokazywał w jednym mailu dwóch
    przeciwnych zawodników: blok „Tennis Engine" pisał „Ivo Taichman"
    (poprawnie, A → gospodarz), a linia „Typ modelu" — „Gracz 2 — Marek
    Blejchar", razem z kursem złej strony. Litera 'B' nie była obsługiwana
    wcale, więc typ na gracza B po prostu znikał.

    Dlatego *is_tennis* jest obowiązkową częścią kontraktu: dla tenisa i
    tenisa stołowego 'A' → '1', 'B' → '2'.
    """
    if raw is None:
        return None
    s = str(raw).strip().upper()
    if not s or s in ('NONE', 'NAN'):
        return None
    if is_tennis:
        if s in ('1', 'A', 'H'):
            return '1'
        if s in ('2', 'B'):
            return '2'
        return None
    if s in ('1', 'H', '1X'):
        return '1'
    if s in ('2', 'A', 'X2'):
        return '2'
    if s == 'X':
        return 'X'
    return None


def _pick_odds_value(pick: Optional[str], home_odds: Optional[float],
                     draw_odds: Optional[float], away_odds: Optional[float]) -> Optional[float]:
    """Zwróć kurs odpowiadający znormalizowanemu pickowi ('1'/'X'/'2')."""
    if pick == '1':
        return home_odds if home_odds and home_odds > 0 else None
    if pick == '2':
        return away_odds if away_odds and away_odds > 0 else None
    if pick == 'X':
        return draw_odds if draw_odds and draw_odds > 0 else None
    return None


def _model_pick_code(match: Dict[str, Any], is_tennis: bool) -> Tuple[Optional[str], str]:
    """Pick shown in the „Typ modelu" line: scoring_pick, else Forebet 1X2."""
    pick = _canonical_pick_code(match.get('scoring_pick'), is_tennis=is_tennis)
    if pick is not None:
        return pick, 'Scoring'
    # Forebet always speaks 1X2, whatever the sport.
    return _canonical_pick_code(match.get('forebet_prediction')), 'Forebet'


def _is_tennis_match(match: Dict[str, Any]) -> bool:
    url = str(match.get('match_url', '')).lower()
    return (match.get('sport') in ('tennis', 'table_tennis') or '/tenis/' in url
            or '/tennis/' in url or '/table-tennis/' in url)


def break_even_text(odds: Optional[float]) -> str:
    """'kurs 1.60 → potrzeba 62.5% trafień' — the hit rate a flat stake needs."""
    if not odds or odds <= 1.0:
        return ''
    return f'kurs {odds:.2f} → potrzeba {100.0 / odds:.1f}% trafień, by wyjść na zero'


# Grade C in the Forebet mail, recomputed 2026-11-12 from settled history
# (matches_*_forebet.json emailQualifies rows × forebet_settled.json): flat-stake
# ROI of Grade C was negative in these sports and positive in hockey/rugby.
GRADE_C_LOSING_SPORTS = frozenset({'football', 'basketball', 'handball', 'tennis',
                                   'volleyball', 'baseball'})


def grade_c_label(sport: Any) -> str:
    sp = str(sport or '').lower()
    if sp in GRADE_C_LOSING_SPORTS:
        return 'Grade C – historycznie stratny'
    return 'Grade C – niższa pewność'


# Forebet mail sections, by the side the model picked. Draw last.
_SIDE_SECTIONS = (('1', '🏠 Typy na gospodarzy'), ('2', '✈️ Typy na gości'), ('X', '🤝 Typy na remis'))


def _render_model_pick_section(match: Dict[str, Any],
                               home_odds: Optional[float],
                               draw_odds: Optional[float],
                               away_odds: Optional[float],
                               is_tennis: bool,
                               show_break_even: bool = False) -> str:
    """
    Renderuj wyraźną linię „Typ modelu" z pickiem i odpowiadającym mu kursem.

    Pick pochodzi ze `scoring_pick` (lub `forebet_prediction` jako fallback),
    znormalizowany przez :func:`_canonical_pick_code`. Dzięki temu użytkownik
    widzi jasną rekomendację zamiast domyślać się jej z kolorowania sekcji
    kursów (gdzie zielony = najniższy kurs, a nie typ modelu).
    """
    pick, source = _model_pick_code(match, is_tennis)
    if pick is None:
        return ''

    home = safe_value(match.get('home_team'), '')
    away = safe_value(match.get('away_team'), '')
    if is_tennis:
        pick_labels = {'1': f'Gracz 1 — {home}' if home else 'Gracz 1',
                       '2': f'Gracz 2 — {away}' if away else 'Gracz 2',
                       'X': 'Remis (X)'}
    else:
        pick_labels = {'1': f'Gospodarze (1) — {home}' if home else 'Gospodarze (1)',
                       '2': f'Goście (2) — {away}' if away else 'Goście (2)',
                       'X': 'Remis (X)'}
    label = pick_labels.get(pick, pick)

    odds_val = _pick_odds_value(pick, home_odds, draw_odds, away_odds)
    odds_str = f'@ {odds_val:.2f}' if odds_val else ''
    be = break_even_text(odds_val) if show_break_even else ''
    be_html = (f'<div style="font-size: 11px; color: rgba(255,255,255,0.85); margin-top: 4px;">'
               f'⚖️ Próg opłacalności: {be}</div>') if be else ''

    return f'''
    <div style="margin-bottom: 12px; padding: 12px; background: linear-gradient(135deg, #1b5e20 0%, #2e7d32 100%); border-radius: 8px; color: white;">
        <div style="font-size: 11px; color: rgba(255,255,255,0.75); margin-bottom: 4px;">🎯 Typ modelu ({source})</div>
        <div style="font-size: 18px; font-weight: 700;">{pick} — {label} <span style="color: #ffd740;">{odds_str}</span></div>
        {be_html}
    </div>
    '''


def _render_odds_section(home_odds: Optional[float], draw_odds: Optional[float], away_odds: Optional[float]) -> str:
    """
    Renderuje sekcję kursów w HTML.
    """
    # 🔧 Czyść wartości przed renderowaniem - zamień string 'nan' na None
    home_odds = _clean_odds_for_render(home_odds)
    draw_odds = _clean_odds_for_render(draw_odds)
    away_odds = _clean_odds_for_render(away_odds)
    
    # Zbierz wszystkie ważne kursy
    valid_odds: List[float] = []
    if home_odds is not None and home_odds > 0:
        valid_odds.append(home_odds)
    if draw_odds is not None and draw_odds > 0:
        valid_odds.append(draw_odds)
    if away_odds is not None and away_odds > 0:
        valid_odds.append(away_odds)
    
    if not valid_odds:
        return ''
    
    min_odds = min(valid_odds)
    
    # Formatuj wartości
    home_str = f'{home_odds:.2f}' if home_odds and home_odds > 0 else '—'
    draw_str = f'{draw_odds:.2f}' if draw_odds and draw_odds > 0 else None
    away_str = f'{away_odds:.2f}' if away_odds and away_odds > 0 else '—'
    
    # Sprawdź które jest minimalne (faworytem)
    home_is_min = home_odds is not None and home_odds > 0 and home_odds == min_odds
    draw_is_min = draw_odds is not None and draw_odds > 0 and draw_odds == min_odds
    away_is_min = away_odds is not None and away_odds > 0 and away_odds == min_odds
    
    html = '''
    <div style="margin-bottom: 12px; padding: 10px; background: white; border-radius: 8px;">
        <div style="font-size: 11px; color: #666; margin-bottom: 4px;">💰 Kursy bukmacherskie</div>
        <div style="font-size: 10px; color: #999; margin-bottom: 8px;">Zielone podświetlenie = najniższy kurs (faworyt bukmachera), nie typ modelu</div>
        <div style="display: flex; justify-content: space-around;">
    '''
    
    # Home odds
    home_bg = '#4CAF50' if home_is_min else '#f5f5f5'
    home_color = 'white' if home_is_min else '#333'
    html += f'''
            <div style="text-align: center; padding: 5px 15px; background: {home_bg}; border-radius: 8px;">
                <div style="font-size: 16px; font-weight: bold; color: {home_color};">{home_str}</div>
                <div style="font-size: 10px; color: {home_color if home_is_min else '#888'};">1</div>
            </div>
    '''
    
    # Draw odds (tylko jeśli istnieje)
    if draw_str:
        draw_bg = '#4CAF50' if draw_is_min else '#f5f5f5'
        draw_color = 'white' if draw_is_min else '#333'
        html += f'''
            <div style="text-align: center; padding: 5px 15px; background: {draw_bg}; border-radius: 8px;">
                <div style="font-size: 16px; font-weight: bold; color: {draw_color};">{draw_str}</div>
                <div style="font-size: 10px; color: {draw_color if draw_is_min else '#888'};">X</div>
            </div>
        '''
    
    # Away odds
    away_bg = '#4CAF50' if away_is_min else '#f5f5f5'
    away_color = 'white' if away_is_min else '#333'
    html += f'''
            <div style="text-align: center; padding: 5px 15px; background: {away_bg}; border-radius: 8px;">
                <div style="font-size: 16px; font-weight: bold; color: {away_color};">{away_str}</div>
                <div style="font-size: 10px; color: {away_color if away_is_min else '#888'};">2</div>
            </div>
        </div>
    </div>
    '''
    
    return html


def _render_forebet_section(fb_pred: Optional[str], fb_prob: Optional[float], fb_exact: Optional[str]) -> str:
    """
    Renderuje sekcję predykcji Forebet w HTML.
    """
    # 🔧 Czyść wartości - zamień string 'nan' na None
    if isinstance(fb_pred, str) and fb_pred.lower() == 'nan':
        fb_pred = None
    if isinstance(fb_exact, str) and fb_exact.lower() == 'nan':
        fb_exact = None
    fb_prob = _clean_odds_for_render(fb_prob)  # Reuse helper function
    
    if not fb_pred or fb_prob is None or fb_prob <= 0:
        return ''
    
    html = f'''
    <div style="padding: 15px; background: linear-gradient(135deg, #FF9800, #FF5722); border-radius: 10px; box-shadow: 0 2px 8px rgba(255,87,34,0.3);">
        <div style="display: flex; justify-content: space-between; align-items: center;">
            <div>
                <div style="font-size: 14px; font-weight: bold; color: rgba(255,255,255,0.9); text-shadow: 1px 1px 2px rgba(0,0,0,0.3);">🎯 Forebet</div>
                <div style="font-size: 32px; font-weight: bold; color: white; text-shadow: 1px 1px 3px rgba(0,0,0,0.3);">{fb_pred}</div>
            </div>
            <div style="text-align: right;">
                <div style="font-size: 14px; font-weight: bold; color: rgba(255,255,255,0.9); text-shadow: 1px 1px 2px rgba(0,0,0,0.3);">Prawdopodobieństwo</div>
                <div style="font-size: 36px; font-weight: bold; color: white; text-shadow: 1px 1px 3px rgba(0,0,0,0.3);">{fb_prob:.0f}%</div>
            </div>
    '''
    
    if fb_exact:
        html += f'''
            <div style="background: rgba(255,255,255,0.25); padding: 8px 14px; border-radius: 8px;">
                <div style="font-size: 12px; font-weight: bold; color: rgba(255,255,255,0.9); text-shadow: 1px 1px 2px rgba(0,0,0,0.3);">Wynik</div>
                <div style="font-size: 22px; font-weight: bold; color: white; text-shadow: 1px 1px 3px rgba(0,0,0,0.3);">{fb_exact}</div>
            </div>
        '''
    
    html += '''
        </div>
    </div>
    '''
    
    return html


# ============================================================================
# SORTED ODDS SECTIONS - Pre-posortowane kursy w emailu
# ============================================================================

def create_sorted_odds_sections(matches: List[Dict[str, Any]], limit: int = 15) -> str:
    """
    Tworzy HTML sekcje z meczami posortowanymi po kursach (od najwyższych).
    
    Args:
        matches: Lista meczów z kursami
        limit: Max liczba meczów w każdej sekcji (default 15)
    
    Returns:
        HTML string z trzema sekcjami: Home Odds, Draw Odds, Away Odds
    """
    # Filtruj mecze z kursami - używaj globalnej funkcji has_valid_odds
    matches_with_odds = [m for m in matches if has_valid_odds(m)]
    
    if not matches_with_odds:
        return ""
    
    def get_time_str(match: Dict[str, Any]) -> str:
        """Wyciąga godzinę meczu."""
        match_time = match.get('match_time', '')
        if match_time:
            time_match = re.search(r'(\d{1,2}:\d{2})', str(match_time))
            if time_match:
                return time_match.group(1)
        return ''
    
    # Sortuj po home_odds (malejąco)
    by_home = sorted(
        [m for m in matches_with_odds if safe_float(m.get('home_odds')) > 0],
        key=lambda x: safe_float(x.get('home_odds')),
        reverse=True
    )[:limit]
    
    # Sortuj po draw_odds (malejąco) - tylko dla sportów z remisami
    by_draw = sorted(
        [m for m in matches_with_odds if safe_float(m.get('draw_odds')) > 0],
        key=lambda x: safe_float(x.get('draw_odds')),
        reverse=True
    )[:limit]
    
    # Sortuj po away_odds (malejąco)
    by_away = sorted(
        [m for m in matches_with_odds if safe_float(m.get('away_odds')) > 0],
        key=lambda x: safe_float(x.get('away_odds')),
        reverse=True
    )[:limit]
    
    html = """
    <div class="odds-sections-container">
        <div class="odds-sections-header">
            💰 KURSY POSORTOWANE (od najwyższych) 💰
        </div>
    """
    
    # Sekcja HOME ODDS
    if by_home:
        html += """
        <div class="odds-section">
            <div class="odds-section-title">🏠 Kursy na GOSPODARZY (1)</div>
            <table class="odds-table">
                <tr class="odds-table-header">
                    <th>#</th>
                    <th>Mecz</th>
                    <th>Godz.</th>
                    <th>Kurs</th>
                </tr>
        """
        for i, m in enumerate(by_home, 1):
            home = m.get('home_team', 'N/A')
            away = m.get('away_team', 'N/A')
            odds = safe_float(m.get('home_odds'))
            time_str = get_time_str(m)
            html += f"""
                <tr>
                    <td class="rank">{i}</td>
                    <td class="teams">{home} vs {away}</td>
                    <td class="time">{time_str}</td>
                    <td class="odds-value">{odds:.2f}</td>
                </tr>
            """
        html += """
            </table>
        </div>
        """
    
    # Sekcja DRAW ODDS (tylko jeśli są remisy)
    if by_draw:
        html += """
        <div class="odds-section">
            <div class="odds-section-title">🤝 Kursy na REMIS (X)</div>
            <table class="odds-table">
                <tr class="odds-table-header">
                    <th>#</th>
                    <th>Mecz</th>
                    <th>Godz.</th>
                    <th>Kurs</th>
                </tr>
        """
        for i, m in enumerate(by_draw, 1):
            home = m.get('home_team', 'N/A')
            away = m.get('away_team', 'N/A')
            odds = safe_float(m.get('draw_odds'))
            time_str = get_time_str(m)
            html += f"""
                <tr>
                    <td class="rank">{i}</td>
                    <td class="teams">{home} vs {away}</td>
                    <td class="time">{time_str}</td>
                    <td class="odds-value">{odds:.2f}</td>
                </tr>
            """
        html += """
            </table>
        </div>
        """
    
    # Sekcja AWAY ODDS
    if by_away:
        html += """
        <div class="odds-section">
            <div class="odds-section-title">✈️ Kursy na GOŚCI (2)</div>
            <table class="odds-table">
                <tr class="odds-table-header">
                    <th>#</th>
                    <th>Mecz</th>
                    <th>Godz.</th>
                    <th>Kurs</th>
                </tr>
        """
        for i, m in enumerate(by_away, 1):
            home = m.get('home_team', 'N/A')
            away = m.get('away_team', 'N/A')
            odds = safe_float(m.get('away_odds'))
            time_str = get_time_str(m)
            html += f"""
                <tr>
                    <td class="rank">{i}</td>
                    <td class="teams">{home} vs {away}</td>
                    <td class="time">{time_str}</td>
                    <td class="odds-value">{odds:.2f}</td>
                </tr>
            """
        html += """
            </table>
        </div>
        """
    
    html += """
    </div>
    """
    
    return html


# CSS dla sekcji kursów
ODDS_SECTIONS_CSS = """
    .odds-sections-container {
        background: linear-gradient(135deg, #1a1a2e 0%, #16213e 100%);
        border-radius: 12px;
        padding: 25px;
        margin: 25px 0;
        box-shadow: 0 10px 30px rgba(0,0,0,0.3);
    }
    .odds-sections-header {
        color: #ffd700;
        font-size: 24px;
        font-weight: bold;
        text-align: center;
        margin-bottom: 25px;
        text-shadow: 2px 2px 4px rgba(0,0,0,0.5);
        letter-spacing: 1px;
    }
    .odds-section {
        background: rgba(255,255,255,0.05);
        border-radius: 8px;
        padding: 15px;
        margin: 15px 0;
        border: 1px solid rgba(255,255,255,0.1);
    }
    .odds-section-title {
        color: #00d4ff;
        font-size: 18px;
        font-weight: bold;
        margin-bottom: 15px;
        padding-bottom: 10px;
        border-bottom: 2px solid rgba(0,212,255,0.3);
    }
    .odds-table {
        width: 100%;
        border-collapse: collapse;
        color: #fff;
    }
    .odds-table-header th {
        background: rgba(0,212,255,0.2);
        color: #00d4ff;
        padding: 10px 8px;
        text-align: left;
        font-size: 12px;
        text-transform: uppercase;
        letter-spacing: 0.5px;
    }
    .odds-table tr:nth-child(even) {
        background: rgba(255,255,255,0.03);
    }
    .odds-table tr:hover {
        background: rgba(0,212,255,0.1);
    }
    .odds-table td {
        padding: 10px 8px;
        border-bottom: 1px solid rgba(255,255,255,0.05);
    }
    .odds-table .rank {
        color: #ffd700;
        font-weight: bold;
        width: 30px;
        text-align: center;
    }
    .odds-table .teams {
        color: #fff;
        font-weight: 500;
    }
    .odds-table .time {
        color: #aaa;
        font-size: 13px;
        width: 60px;
    }
    .odds-table .odds-value {
        color: #00ff88;
        font-weight: bold;
        font-size: 16px;
        text-align: right;
        width: 70px;
    }
"""

# Konfiguracja SMTP
SMTP_CONFIG: Dict[str, Dict[str, Any]] = {
    'gmail': {
        'server': 'smtp.gmail.com',
        'port': 587,
        'use_tls': True
    },
    'outlook': {
        'server': 'smtp-mail.outlook.com',
        'port': 587,
        'use_tls': True
    },
    'yahoo': {
        'server': 'smtp.mail.yahoo.com',
        'port': 587,
        'use_tls': True
    }
}

_CARDS_START = '<!--MATCH-CARDS-START-->'
_CARDS_END = '<!--MATCH-CARDS-END-->'


_CAUSE_LABELS_PL = {
    'lineup_injury': '🩹 Skład / Kontuzje',
    'confirmed_xi': '✅ Potwierdzony skład / Bramkarz',
    'fatigue_schedule': '📅 Zmęczenie / Terminarz',
    'cup_rotation': '🔄 Ryzyko rotacji (puchar)',
    'motivation_context': '🏆 Stawka meczu / Tabela',
    'weather_pitch': '🌧️ Pogoda / Warunki',
    'coach_offfield': '📰 Trener / News',
    'sharp_money': '⚡ Ostry kapitał / Korekta rynku',
    'market_unknown': '❓ Ruch rynkowy (bez potwierdzonej przyczyny)',
}


def _match_fair_info(match, side):
    """Compute No-Vig fair odds & vig% for the match odds."""
    try:
        from pinnacle_full_odds import remove_vig_three_way, remove_vig_two_way
        ho = safe_float(match.get('home_odds'))
        do = safe_float(match.get('draw_odds'))
        ao = safe_float(match.get('away_odds'))
        odds_obj = match.get('odds') if isinstance(match.get('odds'), dict) else {}
        if not ho:
            ho = safe_float(odds_obj.get('home'))
        if not do:
            do = safe_float(odds_obj.get('draw'))
        if not ao:
            ao = safe_float(odds_obj.get('away'))
        if not (ho and ao and ho > 1.0 and ao > 1.0):
            return None, None, None
        if do and do > 1.0:
            fh, fd, fa, vig = remove_vig_three_way(ho, do, ao)
        else:
            fh, fa, vig = remove_vig_two_way(ho, ao)
            fd = None
        pick_o = ho if side == 'home' else (ao if side == 'away' else (do if side == 'draw' else None))
        pick_p = fh if side == 'home' else (fa if side == 'away' else (fd if side == 'draw' else None))
        fair_o = round(100.0 / pick_p, 2) if pick_p and pick_p > 0 else None
        return pick_o, fair_o, vig
    except Exception:
        return None, None, None


def _odds_move_html(match, day, home, away, focus_team=None) -> str:
    """Styled odds movement block: Open -> 08:00 -> 15:00 -> Now, Fair no-vig odds & cause."""
    from html import escape as _esc
    try:
        import odds_movement as om
        pick = _model_pick_code(match, _is_tennis_match(match))[0] or om.displayed_pick(match)
        side = om.side_of_pick(pick, str(home), str(away))
        item: Dict[str, Any] = {}
        om.enrich(
            item,
            str(day or '')[:10],
            str(match.get('sport') or 'football').lower(),
            str(home),
            str(away),
            side,
            root=om.ROOT,
        )
        mv = item.get('oddsMove') or {}
    except Exception:
        side = focus_team if focus_team in ('home', 'away') else None
        mv = {}

    pick_o, fair_o, vig = _match_fair_info(match, side or focus_team)
    fair_txt = f' · Fair bez marży: <b>{fair_o:.2f}</b>' if fair_o else ''
    if vig is not None:
        fair_txt += f' (marża {vig:.1f}%)'

    if not mv:
        if not pick_o:
            return ''
        try:
            from zoneinfo import ZoneInfo
            _warsaw_hour = datetime.now(ZoneInfo('Europe/Warsaw')).hour
        except Exception:
            from datetime import timezone, timedelta
            _warsaw_hour = datetime.now(timezone(timedelta(hours=1))).hour
        _hint = (
            '— kurs stabilny (brak zarejestrowanego ruchu ≥2%)'
            if _warsaw_hour >= 15
            else '— pełne porównanie ruchu o 15:00'
        )
        return (
            '<div style="margin-top: 8px; padding: 8px 10px; background: #f4f6f9; '
            'border: 1px solid #e1e6ed; border-radius: 8px; font-size: 11px; color: #455a64; text-align: left;">'
            f'📌 <b>Kurs bazowy (otwarcie):</b> {pick_o:.2f}{fair_txt}'
            f' <span style="color: #78909c;">{_hint}</span>'
            '</div>'
        )

    p_mv = mv.get('pick')
    op_mv = mv.get('opponent')
    st = mv.get('stance')
    bg, bdr, fg = (
        ('#e8f5e9', '#a5d6a7', '#1b5e20') if st == 'with'
        else ('#ffebee', '#ef9a9a', '#b71c1c') if st == 'against'
        else ('#f4f6f9', '#dce2ea', '#455a64')
    )
    parts: List[str] = []
    if p_mv:
        pts = [f"{p_mv['opening']:.2f}"]
        if mv.get('morningOdds'):
            pts.append(f"08:00 {float(mv['morningOdds']):.2f}")
        if mv.get('afternoonOdds'):
            pts.append(f"15:00 {float(mv['afternoonOdds']):.2f}")
        pts.append(f"{p_mv['current']:.2f}")
        arrow = '▼' if p_mv['direction'] == 'down' else ('▲' if p_mv['direction'] == 'up' else '=')
        verdict = 'rynek ZA typem' if st == 'with' else ('rynek PRZECIW typowi' if st == 'against' else 'stabilny')
        parts.append(
            f"<b>📈 Ruch kursu:</b> {' → '.join(pts)} "
            f"<span style='font-weight:bold;'>({arrow}{abs(p_mv['changePct']):.1f}% · {verdict})</span>"
        )
    elif op_mv:
        arrow = '▼' if op_mv['direction'] == 'down' else ('▲' if op_mv['direction'] == 'up' else '=')
        parts.append(
            f"<b>📈 Kurs rywala:</b> {op_mv['opening']:.2f} → {op_mv['current']:.2f} "
            f"({arrow}{abs(op_mv['changePct']):.1f}%)"
        )
    if fair_o:
        parts.append(f"<span style='color:#455a64;'>Fair bez marży: <b>{fair_o:.2f}</b>"
                     + (f" (marża {vig:.1f}%)" if vig is not None else '') + "</span>")

    cause = mv.get('cause') if isinstance(mv.get('cause'), dict) else None
    cause_html = ''
    if cause and cause.get('summary'):
        c_lbl = _CAUSE_LABELS_PL.get(str(cause.get('category') or ''), '🔍 Przyczyna ruchu')
        cause_html = (
            f"<div style='margin-top: 4px; padding-top: 4px; border-top: 1px dashed {bdr}; "
            f"font-size: 11px; color: #37474f;'><b>{_esc(c_lbl)}:</b> {_esc(str(cause['summary']))}</div>"
        )

    return (
        f'<div style="margin-top: 8px; padding: 8px 10px; background: {bg}; border: 1px solid {bdr}; '
        f'border-radius: 8px; font-size: 11px; color: {fg}; text-align: left;">'
        f'{" · ".join(parts)}{cause_html}</div>'
    )


def format_sport_factors_items(row: Dict[str, Any], compact: bool = False) -> List[str]:
    """Return concise Polish bullets summarizing SOS and sport-specific model factors."""
    if not isinstance(row, dict):
        return []
    pe = row.get('pickly_engine') if isinstance(row.get('pickly_engine'), dict) else row.get('picklyEngine')
    if not isinstance(pe, dict):
        return []

    def _fnum(v: Any) -> Optional[float]:
        if isinstance(v, bool) or v is None:
            return None
        try:
            f = float(v)
            return f if (f == f and abs(f) != float('inf')) else None
        except (TypeError, ValueError):
            return None

    items: List[str] = []
    sos = pe.get('sos') if isinstance(pe.get('sos'), dict) else {}
    sh = sos.get('home') if isinstance(sos.get('home'), dict) else {}
    sa = sos.get('away') if isinstance(sos.get('away'), dict) else {}
    hp, ap = _fnum(sh.get('perf_elo')), _fnum(sa.get('perf_elo'))
    hn, an = _fnum(sh.get('n')), _fnum(sa.get('n'))
    ho, ao = _fnum(sh.get('avg_opp_elo')), _fnum(sa.get('avg_opp_elo'))
    if hp is not None and ap is not None and (hn is None or hn >= 2) and (an is None or an >= 2):
        if compact:
            txt = f'SOS: {hp:.0f} vs {ap:.0f} Elo'
            if ho is not None and ao is not None and abs(ho - ao) >= 25:
                txt += f' (rywal {ho:.0f}/{ao:.0f})'
        else:
            if ho is not None and ao is not None:
                txt = f'Siła rywali (SOS): {hp:.0f} vs {ap:.0f} Elo (śr. rywal {ho:.0f} vs {ao:.0f})'
            else:
                txt = f'Siła rywali (SOS): {hp:.0f} vs {ap:.0f} Elo'
        items.append(txt)

    sf = pe.get('sport_factors') if isinstance(pe.get('sport_factors'), dict) else {}

    def _side_label(h_flag: Any, a_flag: Any) -> str:
        if h_flag and a_flag:
            return 'obie strony'
        if h_flag:
            return 'gospodarz'
        if a_flag:
            return 'gość'
        return ''

    td = sf.get('tennis_deep') if isinstance(sf.get('tennis_deep'), dict) else None
    if td:
        hg, ag = _fnum(td.get('home_games_pct')), _fnum(td.get('away_games_pct'))
        if hg is not None and ag is not None:
            items.append(f'Gemy: {hg * 100:.1f}% vs {ag * 100:.1f}%')
        hm, am = _fnum(td.get('home_game_margin_set')), _fnum(td.get('away_game_margin_set'))
        if hm is not None and am is not None:
            items.append(f'Marża/set: {hm:+.1f} vs {am:+.1f}')
        ht, at = _fnum(td.get('home_tiebreak_rate')), _fnum(td.get('away_tiebreak_rate'))
        if ht is not None and at is not None:
            items.append(f'Tie-breaki: {ht * 100:.0f}% vs {at * 100:.0f}%')
        hc, ac = _fnum(td.get('home_court_min_4d')), _fnum(td.get('away_court_min_4d'))
        if (hc or 0) > 0 or (ac or 0) > 0:
            items.append(f'Kort 4d: {hc or 0:.0f}m vs {ac or 0:.0f}m')
        eg, el = _fnum(td.get('expected_games')), _fnum(td.get('expected_games_line'))
        if eg is not None and el is not None:
            items.append(f'Prognoza gemów: ~{eg:.1f} (linia {el:.1f})')

    hd = sf.get('hockey_deep') if isinstance(sf.get('hockey_deep'), dict) else None
    if hd:
        if hd.get('reg_scores_used'):
            items.append('Gole 60-min')
        kto = _side_label(hd.get('b2b_home'), hd.get('b2b_away'))
        if kto:
            items.append(f'B2B: {kto}')
        ot_d = _fnum(hd.get('ot_luck_diff'))
        if ot_d is not None and ot_d != 0:
            items.append(f'OT/SO luck: {int(round(ot_d)):+d}')

    bd = sf.get('basketball_deep') if isinstance(sf.get('basketball_deep'), dict) else None
    if bd:
        kto = _side_label(bd.get('b2b_home'), bd.get('b2b_away'))
        if kto:
            items.append(f'B2B: {kto}')
        rm = _fnum(bd.get('rest_margin_shift'))
        if rm is not None and rm != 0:
            items.append(f'Zmęczenie: {rm:+.1f} pkt')
        sm = _fnum(bd.get('sos_margin_shift'))
        if sm is not None and abs(sm) >= 0.3:
            items.append(f'Korekta SOS: {sm:+.1f} pkt')

    vd = sf.get('volleyball_deep') if isinstance(sf.get('volleyball_deep'), dict) else None
    if vd:
        hr, ar = _fnum(vd.get('home_rally_pts_pct')), _fnum(vd.get('away_rally_pts_pct'))
        if hr is not None and ar is not None:
            items.append(f'Małe pkt akcji: {hr * 100:.1f}% vs {ar * 100:.1f}%')
        kto = _side_label(vd.get('home_five_set_recent'), vd.get('away_five_set_recent'))
        if kto:
            items.append(f'5-setowiec: {kto}')

    hbd = sf.get('handball_deep') if isinstance(sf.get('handball_deep'), dict) else None
    if hbd:
        sm = _fnum(hbd.get('sos_margin_shift'))
        if sm is not None and abs(sm) >= 0.1:
            items.append(f'Korekta SOS: {sm:+.2f} br.')
        pdw = _fnum(hbd.get('pace_draw_width'))
        if pdw is not None:
            items.append(f'Tempo remisu: {pdw:.2f}')

    fd = sf.get('football_deep') if isinstance(sf.get('football_deep'), dict) else None
    if fd:
        hc, ac = _fnum(fd.get('home_clean_sheet_rate')), _fnum(fd.get('away_clean_sheet_rate'))
        if hc is not None and ac is not None:
            items.append(f'Czyste konta: {hc * 100:.0f}% vs {ac * 100:.0f}%')
        s_h, s_a = _fnum(fd.get('sos_adj_home')), _fnum(fd.get('sos_adj_away'))
        if s_h is not None and s_a is not None and abs(s_h - s_a) >= 0.01:
            items.append(f'Wsp. SOS: {s_h:.2f} vs {s_a:.2f}')

    bad = sf.get('baseball_deep') if isinstance(sf.get('baseball_deep'), dict) else None
    if bad:
        bp = _fnum(bad.get('bullpen_adj'))
        if bp is not None and bp != 0:
            items.append(f'Zmęczenie bullpenu: {bp * 100:+.1f}%')
        s_adj = _fnum(bad.get('sos_prob_adj'))
        if s_adj is not None and abs(s_adj) >= 0.005:
            items.append(f'Korekta SOS: {s_adj * 100:+.1f}%')

    cd = sf.get('combat_deep') if isinstance(sf.get('combat_deep'), dict) else None
    if cd:
        ch = cd.get('home') if isinstance(cd.get('home'), dict) else {}
        ca = cd.get('away') if isinstance(cd.get('away'), dict) else {}
        method = str(cd.get('expected_method') or '').strip()
        fp = _fnum(cd.get('finish_prob_pct'))
        if method:
            items.append(
                f'Typ zakończenia: {method}' + (f' ({fp:.0f}% przed czasem)' if fp is not None else '')
            )
        hko, hsub = _fnum(ch.get('ko_rate')), _fnum(ch.get('sub_rate'))
        ako, asub = _fnum(ca.get('ko_rate')), _fnum(ca.get('sub_rate'))
        if hko is not None and hsub is not None and ako is not None and asub is not None:
            items.append(f'KO/Sub: {hko * 100:.0f}%/{hsub * 100:.0f}% vs {ako * 100:.0f}%/{asub * 100:.0f}%')
        if (_fnum(ch.get('chin_pen')) or 0) > 0 or (_fnum(ca.get('chin_pen')) or 0) > 0:
            items.append('Ryzyko KO (chin)')
        hl, al = _fnum(ch.get('layoff_days')), _fnum(ca.get('layoff_days'))
        if hl is not None and al is not None and (max(hl, al) > 180 or min(hl, al) < 45):
            items.append(f'Przerwa: {hl:.0f}d vs {al:.0f}d')

    crd = sf.get('cricket_deep') if isinstance(sf.get('cricket_deep'), dict) else None
    if crd:
        fmt = str(crd.get('format') or '').strip()
        if fmt:
            items.append(f'Format: {fmt}')
        hr, ar = _fnum(crd.get('home_avg_runs')), _fnum(crd.get('away_avg_runs'))
        if hr is not None and ar is not None:
            items.append(f'Śr. runy: {hr:.0f} vs {ar:.0f}')
        hd_v, ad_v = _fnum(crd.get('home_dominance')), _fnum(crd.get('away_dominance'))
        if hd_v is not None and ad_v is not None:
            items.append(f'Dominacja: {hd_v:+.2f} vs {ad_v:+.2f}')

    md = sf.get('margin_deep') if isinstance(sf.get('margin_deep'), dict) else None
    if md:
        sm = _fnum(md.get('sos_margin_shift'))
        if sm is not None and abs(sm) >= 0.2:
            items.append(f'Korekta SOS: {sm:+.2f} pkt')

    return items


def _sport_factors_html(match: Dict[str, Any]) -> str:
    """Compact inline-styled sport-specific factor summary block for email cards."""
    from html import escape as _esc
    items = format_sport_factors_items(match, compact=False)
    if not items:
        return ''
    joined = ' · '.join(_esc(x) for x in items)
    return (
        '<div style="margin-top: 8px; padding: 7px 10px; background: #eef2ff; '
        'border-left: 3px solid #6366f1; border-radius: 6px; font-size: 11px; '
        'color: #312e81; text-align: left;">'
        f'🔬 <b>Czynniki sportu i SOS:</b> {joined}</div>'
    )


def _squad_analysis_html(match, day, home, away, focus_team=None) -> str:
    """Two-column professional squad & lineup breakdown card for PicklyPro Engine emails."""
    from html import escape as _esc
    try:
        from tools import squad_analysis as sa
        import odds_movement as om
        pick = _model_pick_code(match, _is_tennis_match(match))[0] or om.displayed_pick(match)
        side = om.side_of_pick(pick, str(home), str(away)) or (focus_team if focus_team in ('home', 'away') else None)
        rep = sa.analyze_squads(match, str(day or '')[:10], str(match.get('sport') or 'football').lower(),
                                str(home), str(away), pick_side=side, root=sa.ROOT)
    except Exception:
        return ''
    if not rep or not rep.get('hasData'):
        return ''

    edge = rep.get('edgeSide')
    impact = rep.get('pickImpact')
    if impact == 'weakens_pick':
        badge_bg, badge_txt = '#d32f2f', '⚠️ Uwaga: osłabienie naszego typu'
    elif impact == 'supports_pick':
        badge_bg, badge_txt = '#2e7d32', '✅ Przewaga kadrowa za typem'
    elif edge in ('home', 'away'):
        badge_bg, badge_txt = '#1565c0', f"Przewaga kadrowa: {home if edge == 'home' else away}"
    else:
        badge_bg, badge_txt = '#546e7a', 'Równowaga kadrowa'

    def _side_col(s_rep, label_icon):
        lines = [
            f"<div style='font-size:11px;font-weight:bold;color:#1a237e;'>{label_icon} {_esc(str(s_rep['team']))}</div>",
            f"<div style='font-size:10px;color:#546e7a;margin-bottom:4px;'>{_esc(s_rep['statusLabelPl'])}</div>",
        ]
        if s_rep.get('goalie'):
            g = s_rep['goalie']
            g_col = '#d32f2f' if g.get('status') in ('out', 'backup') else '#2e7d32'
            lines.append(f"<div style='font-size:10px;color:{g_col};margin-bottom:3px;'>🧤 Bramkarz: {_esc(g['name'])} ({_esc(g['reason'])})</div>")
        if s_rep.get('starters'):
            lines.append(f"<div style='font-size:10px;color:#37474f;margin-bottom:3px;'><b>XI/Start:</b> {_esc(', '.join(s_rep['starters'][:6]))}</div>")
        for p in s_rep.get('starsOut') or []:
            lines.append(f"<div style='font-size:10px;color:#c62828;'>★ {_esc(p['name'])} — {_esc(p['reason'])}</div>")
        for p in (s_rep.get('keyOut') or [])[:3]:
            lines.append(f"<div style='font-size:10px;color:#e65100;'>• {_esc(p['name'])} — {_esc(p['reason'])}</div>")
        for p in (s_rep.get('doubtful') or [])[:2]:
            lines.append(f"<div style='font-size:10px;color:#f57f17;'>? {_esc(p['name'])} — {_esc(p['reason'])}</div>")
        if s_rep.get('fatigue') and s_rep['fatigue'].get('high'):
            lines.append(f"<div style='font-size:10px;color:#6a1b9a;margin-top:2px;'>📅 {s_rep['fatigue']['matches7d']} mecze w 7 dni</div>")
        if not (s_rep.get('starsOut') or s_rep.get('keyOut') or s_rep.get('doubtful')):
            lines.append("<div style='font-size:10px;color:#607d8b;'>Brak kluczowych absencji</div>")
        return ''.join(lines)

    return (
        '<div style="margin-bottom:12px;padding:10px;background:#ffffff;border:1px solid #dfe5ec;border-radius:8px;text-align:left;">'
        '<div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:6px;margin-bottom:8px;">'
        '<span style="font-size:11px;font-weight:bold;color:#1a237e;">📋 Profesjonalna analiza składów</span>'
        f'<span style="background:{badge_bg};color:#fff;padding:2px 8px;border-radius:10px;font-size:10px;font-weight:bold;">{_esc(badge_txt)}</span>'
        '</div>'
        '<table style="width:100%;border-collapse:collapse;"><tr>'
        f'<td style="width:50%;vertical-align:top;padding-right:8px;border-right:1px solid #eee;">{_side_col(rep["home"], "🏠")}</td>'
        f'<td style="width:50%;vertical-align:top;padding-left:8px;">{_side_col(rep["away"], "✈️")}</td>'
        '</tr></table>'
        f'<div style="margin-top:6px;padding-top:5px;border-top:1px dashed #e0e0e0;font-size:10px;color:#455a64;">{_esc(rep["summaryPl"])}</div>'
        '</div>'
    )


_AVAIL_CACHE: Dict[str, Dict[str, Any]] = {}
_AVAIL_COLORS = {'star_out': '#d32f2f', 'star_doubtful': '#f57c00', 'reserves': '#f57c00',
                 'lineups_ok': '#388e3c', 'no_key_absence': '#607d8b', 'unknown': '#9e9e9e'}


def _availability_html(match, day, home, away, focus_team=None) -> str:
    """Availability badge + up to 3 key-player lines (information only: it never
    changes which matches are listed, their order or their grade)."""
    try:
        from tools import availability_agent as aa
        d = str(day or '')[:10]
        if d not in _AVAIL_CACHE:
            _AVAIL_CACHE[d] = aa.load(d) if d else {}
        sport = str(match.get('sport') or 'football').lower()
        rec = _AVAIL_CACHE[d].get(aa.key_of(sport, str(home), str(away)))
        side = None
        try:
            import odds_movement as om
            pick = _model_pick_code(match, _is_tennis_match(match))[0] or om.displayed_pick(match)
            side = om.side_of_pick(pick, str(home), str(away))
        except Exception:
            side = None
        side = side or (focus_team if focus_team in ('home', 'away') else None) or (rec or {}).get('side')
        b = aa.badge_pl(rec, side, sport)
        lines = aa.key_lines(rec, side) if rec else []
    except Exception:
        return ''
    from html import escape as _esc
    color = _AVAIL_COLORS.get(b['kind'], '#9e9e9e')
    out = (f'<div class="availability" style="margin-top: 6px; font-size: 12px;">'
           f'<span style="background: {color}; color: white; padding: 3px 9px; border-radius: 10px; '
           f'font-weight: bold;">🩺 Dostępność: {_esc(b["text"])}</span></div>')
    for ln in lines:
        out += f'<div style="font-size: 11px; color: #555; margin-top: 2px;">{_esc(ln)}</div>'
    return out


# ============================================================================
# TABELE LIGOWE I PUCHAROWE W KARCIE MECZU (tylko z dysku / pamięci — 0 sieci)
# ============================================================================

_EMAIL_INDIVIDUAL_SPORTS = frozenset((
    'tennis', 'table_tennis', 'badminton', 'darts', 'snooker', 'mma', 'boxing',
))
_EMAIL_CUP_TYPES = frozenset((
    'international_cup', 'domestic_cup', 'local_cup', 'national_official',
))
_EMAIL_DRAW_SPORTS = frozenset((
    'football', 'hockey', 'handball', 'rugby', 'water_polo', 'futsal', 'floorball',
))
_EMAIL_CUP_SUBLABELS = {
    'international_cup': 'puchar międzynarodowy',
    'domestic_cup': 'puchar krajowy',
    'local_cup': 'puchar lokalny',
    'national_official': 'turniej reprezentacji',
}
EMAIL_STANDINGS_FULL_MAX_ROWS = 8


def _norm_email_team(name: Any) -> str:
    import unicodedata
    s = str(name or '').replace('ł', 'l').replace('Ł', 'L')
    s = ''.join(ch for ch in unicodedata.normalize('NFKD', s) if not unicodedata.combining(ch))
    return re.sub(r'[^a-z0-9]+', ' ', s.strip().lower()).strip()


def _find_email_standing_idx(rows: List[Dict[str, Any]], team_name: Any) -> int:
    target = _norm_email_team(team_name)
    if not rows or not target:
        return -1
    for i, row in enumerate(rows):
        if isinstance(row, dict) and _norm_email_team(row.get('team')) == target:
            return i
    target_toks = set(target.split())
    best_idx, best_score = -1, 0.0
    for i, row in enumerate(rows):
        if not isinstance(row, dict):
            continue
        rtoks = set(_norm_email_team(row.get('team')).split())
        if not target_toks or not rtoks:
            continue
        inter = len(target_toks & rtoks)
        if inter == 0:
            continue
        sc = inter / min(len(target_toks), len(rtoks))
        if sc > best_score:
            best_idx, best_score = i, sc
    return best_idx if best_score >= 0.6 else -1


def _parse_pickly_engine_dict(val: Any) -> Dict[str, Any]:
    if isinstance(val, dict):
        return val
    if is_nan_or_none(val) or not isinstance(val, str):
        return {}
    s = val.strip()
    if not s or s.lower() in ('nan', 'none', '{}'):
        return {}
    try:
        parsed = json.loads(s)
        if isinstance(parsed, dict):
            return parsed
    except (ValueError, TypeError):
        pass
    try:
        import ast
        parsed = ast.literal_eval(s)
        if isinstance(parsed, dict):
            return parsed
    except (ValueError, SyntaxError):
        pass
    return {}


def _resolve_email_comp_meta(match: Dict[str, Any]) -> Tuple[str, str]:
    sport = str(safe_value(match.get('sport'), 'football')).strip().lower()
    league = str(safe_value(match.get('league'), '')).strip()
    country = str(safe_value(match.get('country'), '')).strip()
    ct = str(safe_value(match.get('competition_type') or match.get('competitionType'), '')).strip().lower()
    cat = str(safe_value(match.get('competition_category') or match.get('competitionCategory'), '')).strip().lower()
    if not ct:
        try:
            from competition_classifier import classify_competition
            ct = str(classify_competition(league, country, sport=sport) or '').strip().lower()
        except Exception:
            ct = ''
    if cat in ('league', 'cup', 'friendly'):
        return ct, cat
    if ct == 'league':
        return ct, 'league'
    if ct in _EMAIL_CUP_TYPES:
        return ct, 'cup'
    if ct == 'friendly':
        return ct, 'friendly'
    return ct, 'unknown'


def _load_email_standings_index(
    date_str: str,
    extra_tables: Optional[Dict[str, Any]] = None,
    results_dir: Optional[str] = None,
) -> Dict[str, Any]:
    rdir = results_dir or os.path.join(os.path.dirname(os.path.abspath(__file__)), 'results')
    snap_pat = re.compile(r'^standings_(\d{4}-\d{2}-\d{2})_([a-z_]+)\.json$')
    by_date: Dict[str, List[str]] = {}
    if os.path.isdir(rdir):
        for fname in os.listdir(rdir):
            m = snap_pat.match(fname)
            if m:
                d = m.group(1)
                if not date_str or d <= date_str:
                    by_date.setdefault(d, []).append(os.path.join(rdir, fname))

    by_id: Dict[str, Dict[str, Any]] = {}

    def _ingest_tables(raw_tables: Any, snap_date: str) -> None:
        if not isinstance(raw_tables, dict):
            return
        for tid, raw in raw_tables.items():
            if not isinstance(raw, dict):
                continue
            sport = str(raw.get('sport') or 'football').strip().lower()
            if sport in _EMAIL_INDIVIDUAL_SPORTS:
                continue
            cat = str(raw.get('category') or '').strip().lower()
            ct = str(raw.get('competitionType') or '').strip().lower()
            if cat not in ('league', 'cup'):
                if ct == 'league':
                    cat = 'league'
                elif ct in _EMAIL_CUP_TYPES:
                    cat = 'cup'
                else:
                    continue
            rows = raw.get('rows')
            if not isinstance(rows, list) or not rows:
                continue
            entry_id = str(raw.get('tableId') or tid)
            by_id[entry_id] = {
                'tableId': entry_id,
                'sport': sport,
                'category': cat,
                'competitionType': ct or ('league' if cat == 'league' else 'domestic_cup'),
                'league': str(raw.get('league') or '').strip(),
                'country': str(raw.get('country') or '').strip(),
                'rows': rows,
                'snapshotDate': snap_date,
                'updatedAt': str(raw.get('updatedAt') or ''),
            }

    for d in sorted(by_date.keys())[-14:]:
        for path in sorted(by_date[d]):
            try:
                with open(path, encoding='utf-8') as fh:
                    payload = json.load(fh)
            except (OSError, ValueError):
                continue
            if isinstance(payload, dict):
                _ingest_tables(payload.get('tables'), d)

    if isinstance(extra_tables, dict) and extra_tables:
        _ingest_tables(extra_tables, date_str or '')

    leagues = sorted(
        (t for t in by_id.values() if t['category'] == 'league'),
        key=lambda t: (t.get('snapshotDate') or '', t.get('updatedAt') or ''),
        reverse=True,
    )
    cups = sorted(
        (t for t in by_id.values() if t['category'] == 'cup'),
        key=lambda t: (t.get('snapshotDate') or '', t.get('updatedAt') or ''),
        reverse=True,
    )
    return {'by_id': by_id, 'leagues': leagues, 'cups': cups}


def _partial_standing_row(raw: Any, team_name: str, team_id_fallback: Optional[str] = None) -> Optional[Dict[str, Any]]:
    if not isinstance(raw, dict):
        return None
    rank = raw.get('rank')
    if rank is None:
        return None
    try:
        pos = int(rank)
    except (TypeError, ValueError):
        return None
    gf, ga = raw.get('gf'), raw.get('ga')
    gd = (gf - ga) if (isinstance(gf, (int, float)) and isinstance(ga, (int, float))) else None
    return {
        'position': pos,
        'team': str(raw.get('name') or team_name or '').strip(),
        'teamId': raw.get('team_id') or team_id_fallback,
        'played': int(raw.get('played') or 0),
        'won': int(raw.get('wins') or 0),
        'draw': int(raw.get('draws') or 0),
        'lost': int(raw.get('losses') or 0),
        'goalsFor': gf,
        'goalsAgainst': ga,
        'goalDifference': gd,
        'points': raw.get('points'),
        'ppg': raw.get('ppg'),
    }


def _resolve_match_email_tables(
    match: Dict[str, Any],
    index: Dict[str, Any],
) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]], Optional[Dict[str, Any]], Optional[Dict[str, Any]], str, str]:
    sport = str(safe_value(match.get('sport'), 'football')).strip().lower()
    league = str(safe_value(match.get('league'), '')).strip()
    country = str(safe_value(match.get('country'), '')).strip()
    home = str(safe_value(match.get('home_team'), '')).strip()
    away = str(safe_value(match.get('away_team'), '')).strip()
    comp_type, req_cat = _resolve_email_comp_meta(match)

    league_tbl: Optional[Dict[str, Any]] = None
    cup_tbl: Optional[Dict[str, Any]] = None
    home_league_tbl: Optional[Dict[str, Any]] = None
    away_league_tbl: Optional[Dict[str, Any]] = None

    def _assign(ent: Optional[Dict[str, Any]]) -> None:
        nonlocal league_tbl, cup_tbl
        if not ent or ent.get('sport') != sport:
            return
        if ent.get('category') == 'league' and league_tbl is None:
            league_tbl = ent
        elif ent.get('category') == 'cup' and cup_tbl is None:
            cup_tbl = ent

    tid = str(safe_value(match.get('standings_table_id') or match.get('standingsTableId'), '')).strip()
    if tid and tid in index.get('by_id', {}):
        _assign(index['by_id'][tid])

    league_low, country_low = league.lower(), country.lower()
    if league_low:
        for ent in index.get('leagues', []):
            if ent['sport'] == sport and ent['league'].lower() == league_low and (not country_low or ent['country'].lower() == country_low):
                _assign(ent)
                break
        for ent in index.get('cups', []):
            if ent['sport'] == sport and ent['league'].lower() == league_low and (not country_low or ent['country'].lower() == country_low):
                _assign(ent)
                break

    if home and away:
        if league_tbl is None:
            for ent in index.get('leagues', []):
                if ent['sport'] != sport or ent.get('category') != 'league':
                    continue
                if _find_email_standing_idx(ent['rows'], home) >= 0 and _find_email_standing_idx(ent['rows'], away) >= 0:
                    league_tbl = ent
                    break
        if cup_tbl is None:
            for ent in index.get('cups', []):
                if ent['sport'] != sport or ent.get('category') != 'cup':
                    continue
                if _find_email_standing_idx(ent['rows'], home) >= 0 and _find_email_standing_idx(ent['rows'], away) >= 0:
                    cup_tbl = ent
                    break

    if req_cat == 'cup' and league_tbl is None:
        h_tid = str(safe_value(match.get('home_league_table_id') or match.get('homeLeagueTableId'), '')).strip()
        a_tid = str(safe_value(match.get('away_league_table_id') or match.get('awayLeagueTableId'), '')).strip()
        if h_tid and h_tid in index.get('by_id', {}):
            cand = index['by_id'][h_tid]
            if cand.get('sport') == sport and cand.get('category') == 'league':
                home_league_tbl = cand
        if a_tid and a_tid in index.get('by_id', {}):
            cand = index['by_id'][a_tid]
            if cand.get('sport') == sport and cand.get('category') == 'league':
                away_league_tbl = cand
        if home and home_league_tbl is None:
            for ent in index.get('leagues', []):
                if ent['sport'] == sport and ent.get('category') == 'league' and _find_email_standing_idx(ent['rows'], home) >= 0:
                    home_league_tbl = ent
                    break
        if away and away_league_tbl is None:
            for ent in index.get('leagues', []):
                if ent['sport'] == sport and ent.get('category') == 'league' and _find_email_standing_idx(ent['rows'], away) >= 0:
                    away_league_tbl = ent
                    break
        if home_league_tbl and away_league_tbl:
            same_id = home_league_tbl.get('tableId') and home_league_tbl.get('tableId') == away_league_tbl.get('tableId')
            same_name = (
                (home_league_tbl.get('league') or '').lower() != ''
                and (home_league_tbl.get('country') or '').lower() == (away_league_tbl.get('country') or '').lower()
                and (home_league_tbl.get('league') or '').lower() == (away_league_tbl.get('league') or '').lower()
            )
            if same_id or same_name:
                league_tbl = home_league_tbl
                home_league_tbl = None
                away_league_tbl = None

    if req_cat in ('league', 'cup'):
        pe = _parse_pickly_engine_dict(match.get('pickly_engine'))
        st = pe.get('standings') if isinstance(pe.get('standings'), dict) else {}
        h_row = _partial_standing_row(st.get('home'), home)
        a_row = _partial_standing_row(st.get('away'), away)
        partial_rows = sorted(
            [r for r in (h_row, a_row) if r is not None],
            key=lambda r: r['position'],
        )
        if partial_rows:
            partial_tbl = {
                'tableId': tid or '',
                'sport': sport,
                'category': req_cat,
                'competitionType': comp_type or ('league' if req_cat == 'league' else 'domestic_cup'),
                'league': league,
                'country': country,
                'rows': partial_rows,
                'is_partial': True,
            }
            if req_cat == 'league' and league_tbl is None:
                league_tbl = partial_tbl
            elif req_cat == 'cup' and cup_tbl is None:
                cup_tbl = partial_tbl

    return league_tbl, cup_tbl, home_league_tbl, away_league_tbl, comp_type, req_cat


def _render_single_standings_table_html(
    tbl: Dict[str, Any],
    home: str,
    away: str,
    sport: str,
    *,
    focus_side: str = 'both',
) -> str:
    import html as _html
    from urllib.parse import urlencode

    rows = tbl.get('rows') or []
    if not rows:
        return ''

    is_cup = tbl.get('category') == 'cup'
    has_draws = sport in _EMAIL_DRAW_SPORTS
    home_idx = _find_email_standing_idx(rows, home) if focus_side in ('both', 'home') else -1
    away_idx = _find_email_standing_idx(rows, away) if focus_side in ('both', 'away') else -1

    if len(rows) <= EMAIL_STANDINGS_FULL_MAX_ROWS:
        keep_indices = list(range(len(rows)))
    else:
        keep = {0}
        if home_idx >= 0:
            for j in range(max(0, home_idx - 1), min(len(rows), home_idx + 2)):
                keep.add(j)
        if away_idx >= 0:
            for j in range(max(0, away_idx - 1), min(len(rows), away_idx + 2)):
                keep.add(j)
        if home_idx < 0 and away_idx < 0:
            keep.update(range(min(5, len(rows))))
        keep_indices = sorted(keep)

    if focus_side == 'home':
        hdr_bg, hdr_fg, hdr_bd = '#e8f5e9', '#1b5e20', '#c8e6c9'
        title_prefix = f'🛡️ Liga gospodarza ({home})'
    elif focus_side == 'away':
        hdr_bg, hdr_fg, hdr_bd = '#e3f2fd', '#0d47a1', '#bbdefb'
        title_prefix = f'🛡️ Liga gościa ({away})'
    elif is_cup:
        sub = _EMAIL_CUP_SUBLABELS.get(str(tbl.get('competitionType') or '').lower(), 'puchar')
        hdr_bg, hdr_fg, hdr_bd = '#fff8e1', '#92400e', '#fde68a'
        title_prefix = f'🏆 Tabela pucharowa ({sub})'
    else:
        hdr_bg, hdr_fg, hdr_bd = '#e8f5e9', '#1b5e20', '#c8e6c9'
        title_prefix = '🛡️ Tabela ligowa'

    loc = ' — '.join(p for p in (tbl.get('country') or '', tbl.get('league') or '') if p)
    header_label = _html.escape(f'{title_prefix} · {loc}' if loc else title_prefix)
    if tbl.get('is_partial'):
        header_label += ' <span style="font-weight:normal;opacity:0.8;">(wyciąg)</span>'

    col_span = 9 if has_draws else 8
    th_style = 'padding:4px 5px;font-size:10px;color:#555;border-bottom:1px solid #e0e0e0;text-align:center;'
    body_rows: List[str] = []
    prev_idx: Optional[int] = None
    for idx in keep_indices:
        if prev_idx is not None and idx - prev_idx > 1:
            body_rows.append(
                f'<tr><td colspan="{col_span}" style="text-align:center;font-size:10px;'
                f'color:#999;padding:2px 0;background:#fafafa;border-bottom:1px solid #f0f0f0;">···</td></tr>'
            )
        prev_idx = idx
        row = rows[idx]
        is_home = idx == home_idx
        is_away = idx == away_idx and not is_home

        if is_home:
            tr_style = 'background:#e8f5e9;border-left:3px solid #2e7d32;font-weight:bold;'
            tag_html = '<span style="background:#2e7d32;color:#fff;font-size:9px;padding:1px 4px;border-radius:3px;margin-left:4px;font-weight:bold;">DOM</span>'
        elif is_away:
            tr_style = 'background:#e3f2fd;border-left:3px solid #1565c0;font-weight:bold;'
            tag_html = '<span style="background:#1565c0;color:#fff;font-size:9px;padding:1px 4px;border-radius:3px;margin-left:4px;font-weight:bold;">GOŚĆ</span>'
        else:
            tr_style = 'background:#ffffff;'
            tag_html = ''

        gf, ga = row.get('goalsFor'), row.get('goalsAgainst')
        bilans = f'{gf}:{ga}' if (gf is not None and ga is not None) else '—'
        ppg_val = row.get('ppg')
        ppg_str = f'{float(ppg_val):.2f}' if isinstance(ppg_val, (int, float)) else '—'
        pts_val = row.get('points')
        pts_str = str(pts_val) if pts_val is not None else '—'
        pos_val = row.get('position')
        pos_str = str(pos_val) if pos_val is not None else '—'
        team_esc = _html.escape(str(row.get('team') or ''))

        draw_td = (
            f'<td style="padding:4px 4px;text-align:center;color:#666;border-bottom:1px solid #f0f0f0;">{int(row.get("draw") or 0)}</td>'
            if has_draws else ''
        )
        body_rows.append(
            f'<tr style="{tr_style}">'
            f'<td style="padding:4px 5px;text-align:center;color:#555;border-bottom:1px solid #f0f0f0;">{pos_str}</td>'
            f'<td style="padding:4px 6px;text-align:left;color:#222;border-bottom:1px solid #f0f0f0;">{team_esc}{tag_html}</td>'
            f'<td style="padding:4px 4px;text-align:center;border-bottom:1px solid #f0f0f0;">{int(row.get("played") or 0)}</td>'
            f'<td style="padding:4px 4px;text-align:center;color:#2e7d32;border-bottom:1px solid #f0f0f0;">{int(row.get("won") or 0)}</td>'
            f'{draw_td}'
            f'<td style="padding:4px 4px;text-align:center;color:#c62828;border-bottom:1px solid #f0f0f0;">{int(row.get("lost") or 0)}</td>'
            f'<td style="padding:4px 4px;text-align:center;color:#555;border-bottom:1px solid #f0f0f0;white-space:nowrap;">{bilans}</td>'
            f'<td style="padding:4px 5px;text-align:center;font-weight:bold;color:#111;border-bottom:1px solid #f0f0f0;">{pts_str}</td>'
            f'<td style="padding:4px 5px;text-align:center;color:#555;border-bottom:1px solid #f0f0f0;">{ppg_str}</td>'
            f'</tr>'
        )

    draw_th = f'<th style="{th_style}">R</th>' if has_draws else ''
    footer_html = ''
    if tbl.get('tableId'):
        qs = urlencode({
            'table': tbl['tableId'],
            'category': tbl['category'],
            'sport': sport,
            'home': home,
            'away': away,
        })
        link = f'https://picklypro.com/standings?{qs}'
        footer_html = (
            f'<div style="padding:5px 8px;background:#fafafa;border-top:1px solid #eee;'
            f'text-align:right;font-size:10px;">'
            f'<a href="{_html.escape(link)}" style="color:#1565c0;text-decoration:none;font-weight:bold;">'
            f'📊 Pełna tabela w PicklyPro →</a></div>'
        )

    return (
        f'<div style="margin-bottom:10px;border:1px solid {hdr_bd};border-radius:8px;overflow:hidden;background:#fff;">'
        f'<div style="padding:6px 10px;background:{hdr_bg};color:{hdr_fg};font-size:11px;'
        f'font-weight:bold;border-bottom:1px solid {hdr_bd};">{header_label}</div>'
        f'<table style="width:100%;border-collapse:collapse;font-size:11px;font-family:Arial,sans-serif;">'
        f'<thead><tr style="background:#f7f7f7;">'
        f'<th style="{th_style}">#</th>'
        f'<th style="{th_style}text-align:left;">Drużyna</th>'
        f'<th style="{th_style}">M</th>'
        f'<th style="{th_style}">W</th>'
        f'{draw_th}'
        f'<th style="{th_style}">P</th>'
        f'<th style="{th_style}">Bilans</th>'
        f'<th style="{th_style}">Pkt</th>'
        f'<th style="{th_style}">PPG</th>'
        f'</tr></thead>'
        f'<tbody>{"".join(body_rows)}</tbody>'
        f'</table>{footer_html}</div>'
    )


def _render_match_standings_html(match: Dict[str, Any], index: Dict[str, Any]) -> str:
    import html as _html

    sport = str(safe_value(match.get('sport'), 'football')).strip().lower()
    if sport in _EMAIL_INDIVIDUAL_SPORTS:
        return ''
    home = str(safe_value(match.get('home_team'), '')).strip()
    away = str(safe_value(match.get('away_team'), '')).strip()
    league_name = str(safe_value(match.get('league'), '')).strip()

    league_tbl, cup_tbl, home_league_tbl, away_league_tbl, _, req_cat = _resolve_match_email_tables(match, index)
    if req_cat == 'friendly':
        return ''

    parts: List[str] = []
    if req_cat == 'cup':
        if cup_tbl:
            parts.append(_render_single_standings_table_html(cup_tbl, home, away, sport))
        else:
            lbl = _html.escape(league_name or 'puchar')
            parts.append(
                f'<div style="margin-bottom:8px;padding:6px 10px;background:#fff8e1;'
                f'border:1px solid #fde68a;border-radius:8px;font-size:11px;color:#92400e;">'
                f'🏆 Rozgrywki pucharowe ({lbl}) — faza pucharowa bez tabeli grupowej'
                f'</div>'
            )
        if league_tbl:
            parts.append(_render_single_standings_table_html(league_tbl, home, away, sport))
        else:
            if home_league_tbl:
                parts.append(_render_single_standings_table_html(home_league_tbl, home, away, sport, focus_side='home'))
            if away_league_tbl:
                parts.append(_render_single_standings_table_html(away_league_tbl, home, away, sport, focus_side='away'))
    elif req_cat == 'league':
        if league_tbl:
            parts.append(_render_single_standings_table_html(league_tbl, home, away, sport))
        if cup_tbl:
            parts.append(_render_single_standings_table_html(cup_tbl, home, away, sport))
    else:
        if league_tbl:
            parts.append(_render_single_standings_table_html(league_tbl, home, away, sport))
        if cup_tbl:
            parts.append(_render_single_standings_table_html(cup_tbl, home, away, sport))

    return ''.join(parts)


def create_html_email(matches: List[Dict[str, Any]], date: str, sort_by: str = 'time', 
                      include_sorted_odds: bool = False, odds_limit: int = 15,
                      cards_only: bool = False, forebet_layout: bool = False,
                      availability: Optional[bool] = None,
                      standings_tables: Optional[Dict[str, Any]] = None) -> str:
    """
    Tworzy ładny HTML email z listą meczów

    forebet_layout: mail Forebet — sekcje wg strony typu (gospodarze / goście /
    remis, kolejność w sekcji bez zmian), próg opłacalności przy typie i
    etykieta Grade C. Tylko układ: żaden mecz nie jest dodawany ani usuwany.
    
    Args:
        matches: Lista meczów
        date: Data
        sort_by: 'time' (godzina), 'wins' (liczba wygranych), 'team' (alfabetycznie)
        include_sorted_odds: Parametr zachowany dla kompatybilności; sekcje kursów nie są już renderowane w mailu
        odds_limit: Parametr zachowany dla kompatybilności; nie wpływa już na HTML maila
        availability: badge dostępności zawodników (results/availability_<date>.json);
            domyślnie tylko w mailu Forebet. Wyłącznie informacja.
    """
    show_availability = forebet_layout if availability is None else bool(availability)
    standings_index = _load_email_standings_index(date, extra_tables=standings_tables)
    
    # SORTOWANIE MECZÓW
    sorted_matches = matches.copy()
    
    if sort_by == 'time':
        # Sortuj po godzinie meczu
        def get_time_key(match: Dict[str, Any]) -> str:
            match_time = match.get('match_time', '')
            # NaN (float) slips past `not match_time` because float('nan') is
            # truthy; coerce any non-string (NaN from an all-empty CSV column,
            # numbers, None) to the "no time" sentinel so re.search never crashes.
            if not match_time or not isinstance(match_time, str):
                return '99:99'  # Mecze bez czasu na końcu
            
            # Wyciągnij godzinę z różnych formatów
            # Format: DD.MM.YYYY HH:MM lub HH:MM
            # Klucz: (data, HH:MM z zerem). Bez zera '9:30' > '19:30' tekstowo,
            # a bez daty mecz po północy wskakiwał na początek listy.
            time_match = re.search(r'(\d{1,2}):(\d{2})', match_time)
            if not time_match:
                return '99:99'
            hhmm = f"{int(time_match.group(1)):02d}:{time_match.group(2)}"
            date_part = ''
            dm = re.search(r'(\d{4})-(\d{2})-(\d{2})', match_time) or None
            if dm:
                date_part = dm.group(0)
            else:
                dm = re.search(r'(\d{2})\.(\d{2})\.(\d{4})', match_time)
                if dm:
                    date_part = f"{dm.group(3)}-{dm.group(2)}-{dm.group(1)}"
            if not date_part:
                md = match.get('match_date')
                if isinstance(md, str) and re.match(r'^\d{4}-\d{2}-\d{2}', md):
                    date_part = md[:10]
            return f"{date_part} {hhmm}"
        
        sorted_matches = sorted(sorted_matches, key=get_time_key)

        # Grupowanie po lidze tylko dla tenisa stołowego (Setka Cup itp.) —
        # w pozostałych sportach mail ma iść ściśle po godzinie.
        def _is_tt(m: Dict[str, Any]) -> bool:
            return str(m.get('sport') or '').lower().replace('-', '_') in ('table_tennis',)
        if sorted_matches and all(_is_tt(m) for m in sorted_matches):
            def get_league_key(match: Dict[str, Any]) -> str:
                lg = match.get('league', '')
                if not lg or not isinstance(lg, str) or lg.strip().lower() in ('', 'nan', 'none'):
                    return 'zzzzzz'
                return lg.strip().lower()
            sorted_matches = sorted(sorted_matches, key=get_league_key)
    
    elif sort_by == 'wins':
        # Sortuj po liczbie wygranych (malejąco) - uwzględnij tryb away_team_focus
        def get_wins(match: Dict[str, Any]) -> Any:
            focus_team = match.get('focus_team', 'home')
            if focus_team == 'away':
                return match.get('away_wins_in_h2h_last5', 0)
            else:
                return match.get('home_wins_in_h2h_last5', 0)
        sorted_matches = sorted(sorted_matches, key=get_wins, reverse=True)
    
    elif sort_by == 'team':
        # Sortuj alfabetycznie po nazwie gospodarzy
        sorted_matches = sorted(sorted_matches, key=lambda x: x.get('home_team', '').lower())

    # Reprezentacje: sparingi pomijane, reszta w osobnej sekcji na końcu
    # (stabilnie — kolejność w obu grupach jak wyżej).
    import form_schema
    sorted_matches = [m for m in sorted_matches if not form_schema.is_national_friendly(m)]
    sorted_matches = sorted(sorted_matches, key=form_schema.is_national)

    def _side_of(m: Dict[str, Any]) -> str:
        return _model_pick_code(m, _is_tennis_match(m))[0] or '?'

    _side_rank = {code: n for n, (code, _) in enumerate(_SIDE_SECTIONS)}
    if forebet_layout:
        # Stabilnie: w sekcji zostaje dotychczasowa kolejność. Mecz bez typu
        # (nie powinien się zdarzyć) idzie na koniec, ale nie znika.
        sorted_matches = sorted(sorted_matches,
                                key=lambda m: _side_rank.get(_side_of(m), len(_SIDE_SECTIONS)))
    
    html = f"""
    <html>
    <head>
        <style>
            body {{
                font-family: Arial, sans-serif;
                line-height: 1.6;
                color: #333;
            }}
            .header {{
                background-color: #4CAF50;
                color: white;
                padding: 20px;
                text-align: center;
            }}
            .content {{
                padding: 20px;
            }}
            .match {{
                border: 1px solid #ddd;
                border-radius: 5px;
                padding: 15px;
                margin: 10px 0;
                background-color: #f9f9f9;
            }}
            .match-title {{
                font-size: 18px;
                font-weight: bold;
                color: #2196F3;
            }}
            .match-details {{
                margin: 5px 0;
                color: #666;
            }}
            .match-time {{
                font-size: 20px;
                color: #FF5722;
                font-weight: bold;
            }}
            .stats {{
                background-color: #fff3cd;
                padding: 10px;
                border-radius: 3px;
                margin-top: 10px;
            }}
            .footer {{
                text-align: center;
                padding: 20px;
                color: #888;
                font-size: 12px;
            }}
            .h2h-record {{
                color: #4CAF50;
                font-weight: bold;
            }}
            .time-badge {{
                display: inline-block;
                background-color: #FF5722;
                color: white;
                padding: 5px 10px;
                border-radius: 3px;
                margin-right: 10px;
            }}
        </style>
    </head>
    <body>
        <div class="header">
            <h1>🏆 Kwalifikujące się mecze - {date}</h1>
            <p>🎾 Tennis: Advanced scoring (≥45/100) | ⚽ Drużynowe: Gospodarze wygrali ≥60% H2H</p>
            <p style="font-size: 14px; margin-top: 10px;">🤖 <strong>Gemini AI Analysis</strong> | ⏰ Posortowane chronologicznie</p>
        </div>
        
        <div class="content">
    """
    
    # ========================================================================
    # REGULAR MATCHES SECTION
    # ========================================================================
    html += f"""
            <p style="margin-top: 30px;">Znaleziono <strong>{len(sorted_matches)}</strong> kwalifikujących się meczów:</p>
    {_CARDS_START}"""
    
    for i, match in enumerate(sorted_matches, 1):
        home = match.get('home_team', 'N/A')
        away = match.get('away_team', 'N/A')
        
        focus_team = match.get('focus_team', 'home')
        match_time = match.get('match_time', 'Brak danych')
        match_url = match.get('match_url', '#')
        
        time_badge = ''
        if isinstance(match_time, str) and match_time and match_time != 'Brak danych':
            time_match = re.search(r'(\d{1,2}:\d{2})', match_time)
            if time_match:
                time_badge = time_match.group(1)
        
        # ========== KOMPAKTOWA KARTA MECZU Z IKONAMI ==========
        # Zbierz wszystkie dane w jednym miejscu - UŻYWAMY BEZPIECZNYCH FUNKCJI
        
        # FORMA - parsuj z różnych formatów (string/lista)
        home_form_overall = parse_form_list(match.get('home_form_overall', match.get('home_form', [])))
        home_form_home = parse_form_list(match.get('home_form_home', []))
        away_form_overall = parse_form_list(match.get('away_form_overall', match.get('away_form', [])))
        away_form_away = parse_form_list(match.get('away_form_away', []))
        form_advantage = bool(match.get('form_advantage', False))
        last_meeting_date = safe_value(match.get('last_meeting_date', match.get('last_h2h_date', '')), '—')
        last_h2h_score = safe_value(match.get('last_h2h_score', ''), '')
        last_h2h_home = safe_value(match.get('last_h2h_home', ''), '')
        last_h2h_away = safe_value(match.get('last_h2h_away', ''), '')
        
        def form_to_icons(form_list: List[str], limit: int = FORM_ICONS_SHOWN) -> str:
            """Konwertuje listę wyników na ikony emoji (najnowsze pierwsze)."""
            icons = {'W': '🟢', 'L': '🔴', 'D': '🟡'}
            if not form_list:
                return '—'
            return ''.join([icons.get(str(r).upper(), '⚪') for r in form_list[:limit]])

        # FORMA SEZONOWA (recency) — obok formy ogólnej, tylko gdy są daty.
        def _season_n(v: Any) -> Optional[int]:
            try:
                f = float(v)
            except (TypeError, ValueError):
                return None
            return None if f != f else int(f)

        season_conflict = str(match.get('season_form_conflict')).strip().lower() in ('true', '1')
        season_fav = match.get('favorite')

        def _season_html(side: str) -> str:
            lst = parse_form_list(match.get(f'{side}_season_form', []))
            n = _season_n(match.get(f'{side}_season_match_count'))
            if not lst and n != 0:
                return ''
            txt = f'📅 Sezon: {form_to_icons(lst)}'
            if n is not None:
                txt += f' ({n})'
            if season_conflict and season_fav == side:
                txt += ' ⚠️'
            return f'<div style="font-size: 10px; color: #888; margin-top: 3px;">{txt}</div>'

        home_season_html = _season_html('home')
        away_season_html = _season_html('away')
        
        # H2H - bezpieczne pobieranie liczb
        h2h_count = int(safe_float(match.get('h2h_count', 0)))
        win_rate = safe_float(match.get('win_rate', 0.0))
        if focus_team == 'away':
            wins = int(safe_float(match.get('away_wins_in_h2h_last5', 0)))
        else:
            wins = int(safe_float(match.get('home_wins_in_h2h_last5', 0)))
        # Whose record is this? `win_rate`/`wins` are always framed on the FOCUS
        # side, while the engine's `favorite` is framed on player A/B. Showing
        # "4/6 67%" next to the opponent's name (because he is the model's
        # favourite) read as a contradiction, so the H2H box now names its own
        # subject explicitly.
        h2h_subject = (match.get('away_team') or '') if focus_team == 'away' \
            else (match.get('home_team') or '')
        
        h2h_line = _h2h_line(match, home, away, h2h_subject)
        # SofaScore - jednolita ekstrakcja z płaskich pól lub zagnieżdżonego dict
        ss_home, ss_draw, ss_away, ss_votes = _sofascore_from_match(match)
        # Flaga: pokaż SofaScore jeśli DOWOLNA wartość jest dostępna (home/away/draw/votes)
        has_sofascore = (ss_home is not None or ss_away is not None or 
                         ss_draw is not None or ss_votes > 0)
        _ss_draw_color = '#FFC107' if (ss_draw is not None and ss_draw >= max(ss_home or 0, ss_draw or 0, ss_away or 0)) else '#333'
        # Tri-state: rozróżnij "nie próbowano" vs "próbowano i nie znaleziono".
        # Gdy scraper jawnie zwrócił sofascore_found=False i nie mamy żadnej
        # wartości, pokazujemy mały placeholder zamiast cicho ukrywać sekcję
        # — żeby użytkownik widział, że SofaScore był sprawdzany, ale brak danych.
        ss_status = _sofascore_status(match)
        ss_skip_reason = match.get('sofascore_skip_reason')
        if isinstance(ss_skip_reason, float):
            try:
                if math.isnan(ss_skip_reason):
                    ss_skip_reason = None
            except (TypeError, ValueError):
                pass
        show_sofascore_placeholder = (not has_sofascore) and (ss_status is False)
        
        # Odds - bezpieczne pobieranie z obsługą NaN
        home_odds_raw = match.get('home_odds')
        draw_odds_raw = match.get('draw_odds')
        away_odds_raw = match.get('away_odds')
        
        home_odds = safe_float(home_odds_raw) if not is_nan_or_none(home_odds_raw) else None
        draw_odds = safe_float(draw_odds_raw) if not is_nan_or_none(draw_odds_raw) else None
        away_odds = safe_float(away_odds_raw) if not is_nan_or_none(away_odds_raw) else None
        
        # Sprawdź czy mamy ważne kursy do wyświetlenia
        has_odds = (home_odds is not None and home_odds > 0) or (away_odds is not None and away_odds > 0)
        
        # Forebet - bezpieczne pobieranie
        fb_pred = safe_value(match.get('forebet_prediction'), None)
        fb_prob_raw = match.get('forebet_probability')
        fb_prob = safe_float(fb_prob_raw) if not is_nan_or_none(fb_prob_raw) else None
        fb_exact = safe_value(match.get('forebet_exact_score'), None)
        
        # SCORING ENGINE - bezpieczne pobieranie
        sc_pick = safe_value(match.get('scoring_pick'), None)
        sc_prob_raw = match.get('scoring_prob')
        sc_prob = safe_float(sc_prob_raw) if not is_nan_or_none(sc_prob_raw) else None
        sc_ev_raw = match.get('scoring_ev')
        sc_ev = safe_float(sc_ev_raw) if not is_nan_or_none(sc_ev_raw) else None
        sc_edge_raw = match.get('scoring_edge')
        sc_edge = safe_float(sc_edge_raw) if not is_nan_or_none(sc_edge_raw) else None
        sc_kelly_raw = match.get('scoring_kelly')
        sc_kelly = safe_float(sc_kelly_raw) if not is_nan_or_none(sc_kelly_raw) else None
        sc_conf_raw = match.get('scoring_confidence')
        sc_conf = safe_float(sc_conf_raw) if not is_nan_or_none(sc_conf_raw) else None
        sc_ph_raw = match.get('scoring_prob_home')
        sc_ph = safe_float(sc_ph_raw) if not is_nan_or_none(sc_ph_raw) else None
        sc_pd_raw = match.get('scoring_prob_draw')
        sc_pd = safe_float(sc_pd_raw) if not is_nan_or_none(sc_pd_raw) else None
        sc_pa_raw = match.get('scoring_prob_away')
        sc_pa = safe_float(sc_pa_raw) if not is_nan_or_none(sc_pa_raw) else None
        # Tennis scoring: prob_a / prob_b (no draw)
        sc_tpa_raw = match.get('scoring_prob_a')
        sc_tpa = safe_float(sc_tpa_raw) if not is_nan_or_none(sc_tpa_raw) else None
        sc_tpb_raw = match.get('scoring_prob_b')
        sc_tpb = safe_float(sc_tpb_raw) if not is_nan_or_none(sc_tpb_raw) else None
        # Pokaż blok Scoring Engine, jeśli dostępny jest choć pick lub prob.
        # Brakujące pola renderują się jako "—", więc użytkownik nie widzi
        # dziury w miejsce promowanej rekomendacji.
        has_scoring = sc_pick is not None or sc_prob is not None
        sc_prob_str = f"{sc_prob:.0f}%" if sc_prob is not None else "—"
        # A raw 'A'/'B' (tennis/table-tennis engine) or '1'/'2' tells the reader
        # nothing and looked like a Grade letter. Show who the model actually
        # picked. The A/B frame is player_a = home, player_b = away.
        _pick_names = {
            'A': match.get('home_team'), '1': match.get('home_team'),
            'B': match.get('away_team'), '2': match.get('away_team'),
        }
        if sc_pick is None:
            sc_pick_str = "—"
        else:
            _token = str(sc_pick).strip().upper()
            _named = _pick_names.get(_token)
            if _token == 'X':
                sc_pick_str = 'Remis'
            elif _named:
                sc_pick_str = str(_named)
            else:
                sc_pick_str = str(sc_pick)
        
        # AI PREDICTION PRO - bezpieczne pobieranie
        ai_pred = ensure_ai_prediction_dict(match.get('ai_prediction'))
        ai_pick = ai_pred.get('pick')
        ai_pick_label = ai_pred.get('pickLabel', '')
        ai_conf = ai_pred.get('compositeConfidence')
        ai_tier = ai_pred.get('confidenceTier', '')
        ai_full_verdict = ai_pred.get('verdict', '')
        ai_consensus = ai_pred.get('consensus', {})
        ai_risk = ai_pred.get('risk', {})
        ai_value = ai_pred.get('valueRating', '')
        ai_ev = ai_pred.get('ev')
        ai_edge = ai_pred.get('edge')
        ai_args_for = ai_pred.get('keyArgumentsFor', [])
        ai_args_against = ai_pred.get('keyArgumentsAgainst', [])
        ai_dnb = ai_pred.get('doNotBetReasons', [])
        ai_dq = ai_pred.get('dataQualityLabel', '')
        has_ai_pred = ai_pick is not None and ai_conf is not None
        
        # AI Prediction tier color mapping
        _ai_tier_colors = {
            'VERY HIGH': ('#00e676', '#1b5e20'),
            'HIGH': ('#69f0ae', '#1b5e20'),
            'MEDIUM': ('#ffd740', '#4e3800'),
            'LOW': ('#ff9100', '#4e2600'),
            'VERY LOW': ('#ff5252', '#4a0000'),
        }
        _ai_risk_colors = {'LOW': '#69f0ae', 'MEDIUM': '#ffd740', 'HIGH': '#ff5252'}
        _ai_value_colors = {'EXCELLENT': '#00e676', 'GOOD': '#69f0ae', 'FAIR': '#ffd740', 'NONE': '#ff5252'}
        _ai_tc = _ai_tier_colors.get(ai_tier, ('#9e9e9e', '#333'))
        
        # TENNIS-SPECIFIC: Wykryj czy to tenis (po polu sport lub URL)
        is_tennis = (match.get('sport') in ('tennis', 'table_tennis') or
                     '/tenis/' in str(match.get('match_url', '')).lower() or
                     '/tennis/' in str(match.get('match_url', '')).lower() or
                     '/table-tennis/' in str(match.get('match_url', '')).lower())
        
        # Tennis: Pobierz ranking i advanced score
        ranking_a = match.get('ranking_a')
        ranking_b = match.get('ranking_b')
        # Table tennis has no rankings — after the CSV round-trip these come back
        # as NaN (float, truthy) and rendered as "#nan". Coerce missing/NaN to
        # None so the ranking section is hidden when there is no real ranking.
        if is_nan_or_none(ranking_a):
            ranking_a = None
        if is_nan_or_none(ranking_b):
            ranking_b = None
        advanced_score = safe_float(match.get('advanced_score', 0))
        favorite = match.get('favorite', 'unknown')
        ranking_info = match.get('ranking_info', '')
        league = safe_value(match.get('league', ''), '')
        if is_nan_or_none(league):
            league = ''

        new_section = False
        if forebet_layout:
            side = _side_of(match)
            new_section = i == 1 or _side_of(sorted_matches[i - 2]) != side
            if new_section:
                title = dict(_SIDE_SECTIONS).get(side, '❔ Typy bez strony')
                n_side = sum(1 for m in sorted_matches if _side_of(m) == side)
                html += (f'<h2 class="side-section" style="margin: 25px 0 5px; color: #333;">'
                         f'{title} ({n_side})</h2>')
        if form_schema.is_national(match) and (
                i == 1 or new_section or not form_schema.is_national(sorted_matches[i - 2])):
            html += ('<h2 style="margin: 25px 0 5px; color: #333;">🏳️ Reprezentacje</h2>')
        form_block_html = '' if is_tennis else form_schema.form_html(
            form_schema.block_from_row(match), str(home), str(away))
        standings_block_html = '' if is_tennis else _render_match_standings_html(
            match, standings_index)
        
        html += f"""
            <div style="background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); border-radius: 12px; margin: 15px 0; box-shadow: 0 4px 15px rgba(0,0,0,0.2); overflow: hidden;">
                <!-- HEADER -->
                <div style="padding: 15px 20px; background: rgba(255,255,255,0.1); display: flex; justify-content: space-between; align-items: center;">
                    <div style="color: white; font-size: 12px;">
                        <span style="background: #FF5722; padding: 5px 12px; border-radius: 15px; font-weight: bold;">🕐 {time_badge.replace('<span class="time-badge">', '').replace('</span>', '') if time_badge else 'TBD'}</span>
                    </div>
                    {f'<div style="color: white; font-size: 12px; font-weight: bold; text-align: center; flex: 1;"><span style="background: rgba(255,255,255,0.18); padding: 4px 12px; border-radius: 15px;">{SPORT_EMOJI.get(str(match.get("sport") or "").lower(), "🏆")} {league}</span></div>' if league else ''}
                    <div style="color: white; font-size: 11px; opacity: 0.8;">
                        #{i}
                    </div>
                </div>
                
                <!-- DRUŻYNY -->
                <div style="background: white; padding: 20px; text-align: center;">
                    {_render_team_logos_row(match.get('home_logo_url', ''), match.get('away_logo_url', ''), home, away)}
                    <div style="font-size: 22px; font-weight: bold; color: #333;">
                        {'🎾' if is_tennis else '🏠'} {home} <span style="color: #999; font-size: 16px;">vs</span> {away} {'🎾' if is_tennis else '✈️'}
                    </div>
                    {f'<div style="margin-top: 5px;"><span style="background: #FFD700; color: #333; padding: 3px 8px; border-radius: 10px; font-size: 11px; font-weight: bold;">🔥 Przewaga { "gości" if focus_team == "away" else "gospodarzy" }!</span></div>' if form_advantage and not is_tennis else ''}
                    {f'<div style="margin-top: 8px;"><span style="background: #4CAF50; color: white; padding: 4px 12px; border-radius: 15px; font-size: 12px; font-weight: bold;">🏆 Advanced Score: {advanced_score:.0f}/100</span></div>' if is_tennis and advanced_score > 0 else ''}
                    {f'<div style="margin-top: 5px; font-size: 12px; color: #666;">{ranking_info}</div>' if is_tennis and ranking_info else ''}
                    {_render_drop_badge(match)}
                    {_odds_move_html(match, date, home, away, focus_team)}
                    {_availability_html(match, date, home, away, focus_team) if show_availability else ''}
                    {_squad_analysis_html(match, date, home, away, focus_team) if (forebet_layout and not is_tennis) else ''}
                    {_sport_factors_html(match)}
                </div>
                
                <!-- DANE MECZU - GRID -->
                <div style="background: #f8f9fa; padding: 15px 20px;">
                    
                    <!-- FORMA DRUŻYN -->
                    <div style="display: flex; justify-content: space-between; margin-bottom: 12px; padding: 10px; background: white; border-radius: 8px;">
                        <div style="flex: 1; text-align: center; border-right: 1px solid #eee; padding-right: 8px;">
                            <div style="font-size: 11px; color: #666; margin-bottom: 5px;">📊 {home} (ostatnie {len(home_form_overall[:FORM_ICONS_SHOWN]) or '—'})</div>
                            <div style="font-size: 16px;">{form_to_icons(home_form_overall)}</div>
                            {f'<div style="font-size: 10px; color: #888; margin-top: 3px;">🏠 U siebie: {form_to_icons(home_form_home)}</div>' if home_form_home else ''}
                            {home_season_html}
                            {_render_recent_matches(match.get('home_recent_matches'), f'Ostatnie mecze {home}')}
                        </div>
                        <div style="flex: 1; text-align: center; padding-left: 8px;">
                            <div style="font-size: 11px; color: #666; margin-bottom: 5px;">📊 {away} (ostatnie {len(away_form_overall[:FORM_ICONS_SHOWN]) or '—'})</div>
                            <div style="font-size: 16px;">{form_to_icons(away_form_overall)}</div>
                            {f'<div style="font-size: 10px; color: #888; margin-top: 3px;">✈️ Na wyjeździe: {form_to_icons(away_form_away)}</div>' if away_form_away else ''}
                            {away_season_html}
                            {_render_recent_matches(match.get('away_recent_matches'), f'Ostatnie mecze {away}')}
                        </div>
                    </div>
                    {form_block_html}
                    {standings_block_html}
                    
                    <!-- TENNIS: RANKING SECTION -->
                    {f'''
                    <div style="display: flex; justify-content: space-between; margin-bottom: 12px; padding: 10px; background: linear-gradient(135deg, #2196F3 0%, #21CBF3 100%); border-radius: 8px;">
                        <div style="flex: 1; text-align: center; border-right: 1px solid rgba(255,255,255,0.3);">
                            <div style="font-size: 11px; color: rgba(255,255,255,0.8);">🏆 Ranking {home}</div>
                            <div style="font-size: 22px; font-weight: bold; color: white;">#{ranking_a if ranking_a else "?"}</div>
                        </div>
                        <div style="flex: 1; text-align: center;">
                            <div style="font-size: 11px; color: rgba(255,255,255,0.8);">🏆 Ranking {away}</div>
                            <div style="font-size: 22px; font-weight: bold; color: white;">#{ranking_b if ranking_b else "?"}</div>
                        </div>
                    </div>
                    ''' if is_tennis and (ranking_a or ranking_b) else ''}
                    
                    <!-- H2H + OSTATNI MECZ -->
                    <div style="font-size: 13px; font-weight: bold; color: #333; margin-bottom: 6px;">🔄 {h2h_line}</div>
                    <div style="display: flex; justify-content: space-between; margin-bottom: 12px; padding: 10px; background: white; border-radius: 8px;">
                        <div style="flex: 1; text-align: center; border-right: 1px solid #eee;">
                            <div style="font-size: 11px; color: #666;">🔄 H2H</div>
                            <div style="font-size: 18px; font-weight: bold; color: {'#4CAF50' if win_rate >= 0.6 else '#FF9800'};">
                                {f'{wins}/{h2h_count}' if h2h_count > 0 else '—'}
                            </div>
                            <div style="font-size: 12px; color: #888;">{f'{win_rate*100:.0f}%' if h2h_count > 0 else ''}</div>
                            {f'<div style="font-size: 10px; color: #999; margin-top: 2px;">dla: {h2h_subject}</div>' if h2h_count > 0 and h2h_subject else ''}
                            {('<div style="font-size: 10px; color: #c62828; margin-top: 2px;">⏳ H2H nieaktualne (&gt;24 mies.) — pominięte</div>' if str(match.get('h2h_all_stale')) == 'True' else (f'<div style="font-size: 10px; color: #999; margin-top: 2px;">⏳ pominięte stare H2H: {int(safe_float(match.get("h2h_stale_ignored", 0)))}</div>' if safe_float(match.get('h2h_stale_ignored', 0)) > 0 else ''))}
                        </div>
                        <div style="flex: 1; text-align: center;">
                            <div style="font-size: 11px; color: #666;">{'🎾 Faworytem' if is_tennis else '📅 Ostatni mecz'}</div>
                            <div style="font-size: 14px; font-weight: bold; color: #333;">
                                {(home if favorite == 'player_a' else (away if favorite == 'player_b' else 'Równi')) if is_tennis else (f'{last_meeting_date} — {last_h2h_score}' if last_h2h_score else (last_meeting_date if last_meeting_date else '—'))}
                            </div>
                            {f'<div style="font-size: 10px; color: #888; margin-top: 2px;">🏠 {last_h2h_home} vs {last_h2h_away} ✈️</div>' if last_h2h_score and last_h2h_home and not is_tennis else ''}
                            {f'<div style="font-size: 10px; color: #888; margin-top: 4px;">📅 Ostatni mecz: {last_meeting_date}{f" ({last_h2h_score})" if last_h2h_score else ""}</div>' if is_tennis and (last_meeting_date or last_h2h_score) else ''}
                        </div>
                    </div>
                    
                    <!-- SOFASCORE FAN VOTES -->
                    {f'''
                    <div style="margin-bottom: 12px; padding: 10px; background: white; border-radius: 8px;">
                        <div style="font-size: 11px; color: #666; margin-bottom: 8px;">🗳️ SofaScore Fan Vote {f'({ss_votes} głosów)' if ss_votes else ''}</div>
                        <div style="display: flex; justify-content: space-around;">
                            <div style="text-align: center;">
                                <div style="font-size: 18px; font-weight: bold; color: {'#4CAF50' if ss_home and ss_home >= max(ss_home or 0, ss_draw or 0, ss_away or 0) else '#333'};">{ss_home}%</div>
                                <div style="font-size: 10px; color: #888;">🏠</div>
                            </div>
                            {f'<div style="text-align: center;"><div style="font-size: 18px; font-weight: bold; color: {_ss_draw_color};">{ss_draw}%</div><div style="font-size: 10px; color: #888;">🤝</div></div>' if ss_draw is not None else ''}
                            <div style="text-align: center;">
                                <div style="font-size: 18px; font-weight: bold; color: {'#F44336' if ss_away and ss_away >= max(ss_home or 0, ss_draw or 0, ss_away or 0) else '#333'};">{ss_away}%</div>
                                <div style="font-size: 10px; color: #888;">✈️</div>
                            </div>
                        </div>
                    </div>
                    ''' if has_sofascore else (f'''
                    <div style="margin-bottom: 12px; padding: 10px; background: #fff8e1; border: 1px dashed #ffc107; border-radius: 8px;">
                        <div style="font-size: 11px; color: #8a6d3b;">🗳️ SofaScore Fan Vote: brak danych{f" ({ss_skip_reason})" if ss_skip_reason else ""}</div>
                    </div>
                    ''' if show_sofascore_placeholder else '')}
                    
                    <!-- TYP MODELU (wyraźna rekomendacja) -->
                    {_render_model_pick_section(match, home_odds, draw_odds, away_odds, is_tennis, show_break_even=forebet_layout)}

                    <!-- KURSY -->
                    {_render_odds_section(home_odds, draw_odds, away_odds) if has_odds else ''}
                    
                    <!-- FOREBET PREDICTION -->
                    {_render_forebet_section(fb_pred, fb_prob, fb_exact) if fb_pred and fb_prob is not None and fb_prob > 0 else ''}
                    
                    <!-- SCORING ENGINE -->
                    {f'''
                    <div style="margin-bottom: 12px; padding: 12px; background: linear-gradient(135deg, #1a237e 0%, #283593 100%); border-radius: 8px; color: white;">
                        <div style="font-size: 11px; color: rgba(255,255,255,0.8); margin-bottom: 8px;">{"🎾 Tennis Engine (5-factor)" if is_tennis else "🧠 Scoring Engine (7-source model)"}</div>
                        <div style="display: flex; justify-content: space-around; flex-wrap: wrap;">
                            <div style="text-align: center; min-width: 60px;">
                                <div style="font-size: {'14px' if len(sc_pick_str) > 6 else '20px'}; font-weight: bold; color: #ffd740;">{sc_pick_str}</div>
                                <div style="font-size: 9px; color: rgba(255,255,255,0.6);">TYP</div>
                            </div>
                            <div style="text-align: center; min-width: 60px;">
                                <div style="font-size: 20px; font-weight: bold;">{sc_prob_str}</div>
                                <div style="font-size: 9px; color: rgba(255,255,255,0.6);">PROB</div>
                            </div>
                            <div style="text-align: center; min-width: 60px;">
                                <div style="font-size: 20px; font-weight: bold; color: {"#69f0ae" if sc_ev and sc_ev > 0 else "#ff5252"};">{f"+{sc_ev:.3f}" if sc_ev and sc_ev > 0 else f"{sc_ev:.3f}" if sc_ev else "—"}</div>
                                <div style="font-size: 9px; color: rgba(255,255,255,0.6);">EV</div>
                            </div>
                            <div style="text-align: center; min-width: 60px;">
                                <div style="font-size: 20px; font-weight: bold; color: {"#69f0ae" if sc_edge and sc_edge > 0 else "#ff5252"};">{f"+{sc_edge:.1f}" if sc_edge and sc_edge > 0 else f"{sc_edge:.1f}" if sc_edge else "—"}%</div>
                                <div style="font-size: 9px; color: rgba(255,255,255,0.6);">EDGE</div>
                            </div>
                            <div style="text-align: center; min-width: 60px;">
                                <div style="font-size: 20px; font-weight: bold;">{(sc_conf or 0):.0f}</div>
                                <div style="font-size: 9px; color: rgba(255,255,255,0.6);">CONF</div>
                            </div>
                        </div>
                        <div style="margin-top: 8px; text-align: center; font-size: 10px; color: rgba(255,255,255,0.5);">
                            {f"A: {sc_tpa:.0f}% | B: {sc_tpb:.0f}%" if is_tennis and sc_tpa is not None and sc_tpb is not None else f"1: {sc_ph:.0f}% | X: {sc_pd:.0f}% | 2: {sc_pa:.0f}%" if sc_ph is not None and sc_pd is not None and sc_pa is not None else ""}
                            {f" | Kelly: {sc_kelly:.1f}%" if sc_kelly and sc_kelly > 0 else ""}
                        </div>
                        {f'<div style="margin-top: 6px; text-align: center;"><span style="background: #69f0ae; color: #1a237e; padding: 3px 10px; border-radius: 10px; font-size: 11px; font-weight: bold;">✅ VALUE BET</span></div>' if sc_ev and sc_ev > 0 else ""}
                    </div>
                    ''' if has_scoring else ''}
                    
                    {f'''
                    <!-- AI PREDICTION PRO -->
                    <div style="margin-top: 10px; background: linear-gradient(135deg, #1a1a2e 0%, #16213e 100%); border-radius: 12px; padding: 16px; border: 1px solid {_ai_tc[0]}33;">
                        <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px;">
                            <div style="font-size: 11px; font-weight: 700; color: {_ai_tc[0]}; letter-spacing: 1px;">🤖 AI PREDICTION PRO</div>
                            <span style="background: {_ai_tc[0]}; color: {_ai_tc[1]}; padding: 2px 10px; border-radius: 10px; font-size: 10px; font-weight: 700;">{ai_tier}</span>
                        </div>
                        <div style="display: flex; justify-content: space-around; text-align: center; margin-bottom: 12px;">
                            <div>
                                <div style="font-size: 28px; font-weight: 800; color: {_ai_tc[0]};">{ai_pick}</div>
                                <div style="font-size: 9px; color: rgba(255,255,255,0.5);">{ai_pick_label}</div>
                            </div>
                            <div>
                                <div style="font-size: 28px; font-weight: 800; color: white;">{ai_conf:.0f}%</div>
                                <div style="font-size: 9px; color: rgba(255,255,255,0.5);">CONFIDENCE</div>
                            </div>
                            <div>
                                <div style="font-size: 28px; font-weight: 800; color: {_ai_risk_colors.get(ai_risk.get("level",""), "#999")};">{ai_risk.get("score", "?")}/10</div>
                                <div style="font-size: 9px; color: rgba(255,255,255,0.5);">RISK</div>
                            </div>
                        </div>
                        <div style="display: flex; justify-content: space-around; text-align: center; margin-bottom: 10px; padding: 8px 0; border-top: 1px solid rgba(255,255,255,0.08); border-bottom: 1px solid rgba(255,255,255,0.08);">
                            <div>
                                <div style="font-size: 14px; font-weight: 700; color: white;">{ai_consensus.get("sources",0)}/{ai_consensus.get("total",0)}</div>
                                <div style="font-size: 9px; color: rgba(255,255,255,0.5);">CONSENSUS</div>
                            </div>
                            <div>
                                <div style="font-size: 14px; font-weight: 700; color: {_ai_value_colors.get(ai_value, "#999")};">{ai_value}</div>
                                <div style="font-size: 9px; color: rgba(255,255,255,0.5);">VALUE</div>
                            </div>
                            <div>
                                <div style="font-size: 14px; font-weight: 700; color: {"#69f0ae" if ai_ev and ai_ev > 0 else "#ff5252"};">{f"+{ai_ev:.2f}" if ai_ev and ai_ev > 0 else f"{ai_ev:.2f}" if ai_ev else "—"}</div>
                                <div style="font-size: 9px; color: rgba(255,255,255,0.5);">EV</div>
                            </div>
                            <div>
                                <div style="font-size: 14px; font-weight: 700; color: {"#69f0ae" if ai_edge and ai_edge > 0 else "#ff5252"};">{f"+{ai_edge:.1f}%" if ai_edge and ai_edge > 0 else f"{ai_edge:.1f}%" if ai_edge else "—"}</div>
                                <div style="font-size: 9px; color: rgba(255,255,255,0.5);">EDGE</div>
                            </div>
                        </div>
                        {('<div style="margin-bottom: 8px; padding: 10px; background: rgba(255,255,255,0.04); border-radius: 8px; font-size: 12px; color: rgba(255,255,255,0.85); line-height: 1.5;">' + ai_full_verdict + '</div>') if ai_full_verdict else ''}
                        {('<div style="margin-bottom: 6px;"><div style="font-size: 9px; color: #69f0ae; font-weight: 600; margin-bottom: 4px;">KEY ARGUMENTS</div>' + ''.join('<div style="font-size: 11px; color: rgba(255,255,255,0.7); padding: 2px 0;">&bull; ' + a + '</div>' for a in ai_args_for[:3]) + '</div>') if ai_args_for else ''}
                        {('<div style="margin-bottom: 6px;"><div style="font-size: 9px; color: #ff5252; font-weight: 600; margin-bottom: 4px;">COUNTER ARGUMENTS</div>' + ''.join('<div style="font-size: 11px; color: rgba(255,255,255,0.7); padding: 2px 0;">&bull; ' + a + '</div>' for a in ai_args_against[:2]) + '</div>') if ai_args_against else ''}
                        {('<div style="margin-top: 8px; padding: 8px; background: rgba(255,82,82,0.15); border: 1px solid rgba(255,82,82,0.3); border-radius: 8px;"><div style="font-size: 9px; color: #ff5252; font-weight: 700; margin-bottom: 4px;">DO NOT BET</div>' + ''.join('<div style="font-size: 11px; color: #ff8a80; padding: 1px 0;">&bull; ' + r + '</div>' for r in ai_dnb) + '</div>') if ai_dnb else ''}
                        <div style="margin-top: 6px; text-align: right; font-size: 9px; color: rgba(255,255,255,0.3);">Data Quality: {ai_dq} | {ai_consensus.get("strength", "")}</div>
                    </div>
                    ''' if has_ai_pred else ''}
                    
                </div>
                
                <!-- FOOTER -->
                <div style="background: rgba(0,0,0,0.1); padding: 10px 20px; text-align: center;">"""

        # Model explanation: prediction grade + primary factors
        grade = match.get('prediction_grade', '')
        explanation = match.get('explanation')
        grade_colors = {'A': '#00e676', 'B': '#69f0ae', 'C': '#ffd740', 'D': '#ff9100', 'F': '#ff5252'}
        if grade and grade in grade_colors:
            gc = grade_colors[grade]
            html += f"""
                    <div style="margin-bottom: 6px;">
                        <span style="display: inline-block; background: {gc}; color: #111; font-weight: 700; font-size: 11px; padding: 2px 8px; border-radius: 4px;">Grade {grade}</span>
                    </div>"""
        if forebet_layout and grade == 'C':
            html += f"""
                    <div style="margin-bottom: 6px;">
                        <span class="grade-c-badge" style="display: inline-block; background: #ff5252; color: white; font-weight: 700; font-size: 11px; padding: 2px 8px; border-radius: 4px;">⚠️ {grade_c_label(match.get('sport'))}</span>
                    </div>"""
        # Bramka rynkowa (recency): Forebet > rynek o >20 pp → ocena obniżona.
        if str(match.get('stale_model')).strip().lower() in ('true', '1'):
            gap_pp = safe_float(match.get('market_gap_pp'), None)
            raw_g = match.get('prediction_grade_raw')
            raw_g = raw_g if isinstance(raw_g, str) and raw_g in grade_colors else None
            gap_txt = f' +{gap_pp:.0f} pp' if gap_pp is not None and gap_pp == gap_pp else ''
            was_txt = f' (było {raw_g})' if raw_g else ''
            html += f"""
                    <div style="font-size: 10px; color: #ff8a80; margin-bottom: 3px;">⚠️ model{gap_txt} nad rynkiem{was_txt}</div>"""
        if isinstance(explanation, dict):
            factors = explanation.get('primary_factors', [])
            risks = explanation.get('risk_factors', [])
            if factors:
                html += f"""
                    <div style="font-size: 10px; color: rgba(255,255,255,0.6); margin-bottom: 3px;">✅ {' · '.join(str(f) for f in factors[:3])}</div>"""
            if risks:
                html += f"""
                    <div style="font-size: 10px; color: #ff8a80; margin-bottom: 3px;">⚠️ {' · '.join(str(r) for r in risks[:2])}</div>"""
        html += f"""
                    <a href="{match_url}" style="color: white; text-decoration: none; font-size: 12px;">🔗 Zobacz szczegóły meczu →</a>
                </div>
            </div>
        """
    
    html += f"""
    {_CARDS_END}"""

    if cards_only:
        # Just the per-match cards, for a mail that wraps them in its own
        # header — see dropping_odds_email, which used to keep a second copy of
        # this card and drifted away from it.
        start = html.find(_CARDS_START)
        end = html.find(_CARDS_END)
        if start >= 0 and end > start:
            return html[start + len(_CARDS_START):end]

    html += """
        </div>
        
        <div class="footer">
            <p>📧 Wygenerowano automatycznie przez Livesport H2H Scraper v6.1</p>
            <p>🔔 <strong>Kryteria kwalifikacji:</strong></p>
            <p>🎾 <strong>Tennis:</strong> Multi-factor scoring (H2H + ranking + forma + powierzchnia + kursy) ≥ 45/100</p>
            <p>⚽ <strong>Sporty drużynowe:</strong></p>
            <p style="margin-left: 20px;">
                1️⃣ Gospodarze wygrali ≥60% H2H<br>
                2️⃣ <strong>ZAAWANSOWANA ANALIZA FORMY (3 źródła):</strong><br>
                &nbsp;&nbsp;&nbsp;&nbsp;• Forma ogólna (ostatnie 5 meczów)<br>
                &nbsp;&nbsp;&nbsp;&nbsp;• Forma gospodarzy U SIEBIE<br>
                &nbsp;&nbsp;&nbsp;&nbsp;• Forma gości NA WYJEŹDZIE<br>
                3️⃣ Gospodarze w dobrej formie + Goście w słabej = 🔥 Przewaga!
            </p>
        </div>
    </body>
    </html>
    """
    
    return html


def send_email_notification(
    csv_file: str,
    to_email: str,
    from_email: str,
    password: str,
    provider: str = 'gmail',
    subject: Optional[str] = None,
    sort_by: str = 'time',
    only_form_advantage: bool = False,
    skip_no_odds: bool = True,
    include_sorted_odds: bool = True,
    odds_limit: int = 15,
    min_odds_threshold: float = 0.0,
    grade_filter: Optional[set] = None,
    fallback_grades: Optional[set] = None,
    date: Optional[str] = None,
    manifest_tag: str = '',
    exclude_keys: Optional[set] = None,
    sent_keys_out: Optional[list] = None,
    forebet_layout: bool = False,
    standings_tables: Optional[Dict[str, Any]] = None,
) -> bool:
    """
    Wysyła email z powiadomieniem o kwalifikujących się meczach
    
    Args:
        csv_file: Ścieżka do pliku CSV z wynikami
        to_email: Email odbiorcy
        from_email: Email nadawcy
        password: Hasło do email (lub App Password dla Gmail)
        provider: 'gmail', 'outlook', lub 'yahoo'
        subject: Opcjonalny tytuł emaila
        sort_by: Sortowanie: 'time' (godzina), 'wins' (wygrane), 'team' (alfabetycznie)
        only_form_advantage: Wysyłaj tylko mecze z przewagą formy gospodarzy (🔥)
        skip_no_odds: Pomijaj mecze bez kursów bukmacherskich
        include_sorted_odds: Parametr zachowany dla kompatybilności; sekcje kursów nie są już renderowane
        odds_limit: Parametr zachowany dla kompatybilności; nie wpływa już na HTML maila
        min_odds_threshold: Minimalny kurs (np. 1.19) — mecze z jakimkolwiek kursem poniżej są pomijane
        grade_filter: Optional set of allowed prediction_grade values (e.g. {'A','B'}).
                      None = send all grades (legacy behavior).
    """
    
    # Wczytaj dane
    print(f"Wczytuje dane z: {csv_file}")
    df = pd.read_csv(csv_file, encoding='utf-8')
    
    # 🔧 Czyść DataFrame po wczytaniu z CSV - zamień string 'nan' na None
    def clean_dataframe_for_email(df_in: pd.DataFrame) -> pd.DataFrame:
        """Czyści DataFrame po wczytaniu z CSV - zamienia string 'nan' na None"""
        # Zamień stringi 'nan' na None
        df_in = df_in.replace({'nan': None, 'NaN': None, 'None': None})

        # Dla kolumn numerycznych (kursy, prawdopodobieństwa) - zamień NaN na None
        numeric_cols = ['home_odds', 'draw_odds', 'away_odds',
                        'forebet_probability', 'sofascore_home_win_prob',
                        'sofascore_draw_prob', 'sofascore_away_win_prob',
                        'sofascore_total_votes', 'gemini_confidence']
        for col in numeric_cols:
            if col in df_in.columns:
                df_in[col] = df_in[col].apply(
                    lambda x: None if pd.isna(x) or (isinstance(x, str) and x.lower() == 'nan') else x  # type: ignore[arg-type]
                )

        # `sofascore_found` po round-tripie przez CSV bywa stringiem "True"/"False" /"nan".
        # Normalizujemy do bool/None, by renderer maila mógł odróżnić
        # "nie próbowano" (None) od "próbowano i brak danych" (False).
        if 'sofascore_found' in df_in.columns:
            def _norm_found(v: Any) -> Any:
                if v is None:
                    return None
                try:
                    if pd.isna(v):
                        return None
                except (TypeError, ValueError):
                    pass
                if isinstance(v, bool):
                    return v
                if isinstance(v, str):
                    s = v.strip().lower()
                    if s in ('true', '1', 'yes'):
                        return True
                    if s in ('false', '0', 'no'):
                        return False
                    if s in ('', 'nan', 'none'):
                        return None
                return v
            df_in['sofascore_found'] = df_in['sofascore_found'].apply(_norm_found)

        return df_in
    
    df = clean_dataframe_for_email(df)
    print(f"   🔧 Wyczyszczono dane z 'nan' stringów")
    
    # Filtruj kwalifikujące się mecze — use centralized qualification gate if available
    # EMAIL channel ignores the fan-vote filter (uses email_qualifies); Telegram
    # keeps the stricter channel_qualifies. Fall back gracefully if older rows
    # lack the email_qualifies column.
    _email_gate = 'email_qualifies' in df.columns and df['email_qualifies'].notna().any()
    _gate_used = _email_gate or ('channel_qualifies' in df.columns and df['channel_qualifies'].notna().any())
    if _email_gate:
        qualified = df[df['email_qualifies'] == True]
        print(f"   🚦 Email qualification gate (fan-vote off): {len(qualified)} matches")
    elif _gate_used:
        qualified = df[df['channel_qualifies'] == True]
        print(f"   🚦 Unified qualification gate: {len(qualified)} matches")
    else:
        qualified = df[df['qualifies'] == True]
    
    # OPCJA 1: Filtruj tylko mecze z przewagą formy
    if only_form_advantage:
        print("🔥 TRYB: Tylko mecze z PRZEWAGĄ FORMY (gospodarzy/gości)")
        if 'form_advantage' in qualified.columns:
            qualified = qualified[qualified['form_advantage'] == True]
            print(f"   Przefiltrowano do meczów z przewagą formy")
        else:
            print("   ⚠️ Brak kolumny 'form_advantage' w danych - pokazuję wszystkie kwalifikujące")
    
    # OPCJA 2: Pomijaj mecze bez kursów
    if skip_no_odds:
        print("💰 TRYB: Pomijam mecze BEZ KURSÓW bukmacherskich")
        before_count = len(qualified)
        # Filtruj mecze, które mają OBA kursy (home_odds i away_odds)
        if 'home_odds' in qualified.columns and 'away_odds' in qualified.columns:
            qualified = qualified[(qualified['home_odds'].notna()) & (qualified['away_odds'].notna())]
            skipped = before_count - len(qualified)
            print(f"   Pominięto {skipped} meczów bez kursów")
        else:
            print("   ⚠️ Brak kolumn z kursami w danych - pokazuję wszystkie mecze")

    # OPCJA 3: Filtr progów kursowych per sport (AND — oba kursy >= progu)
    # Skip when qualification gate already applied odds filtering
    if _gate_used:
        print("📉 Progi kursowe: pomijam (już zastosowane w qualification gate)")
    else:
        print("📉 TRYB: Progi kursowe per sport (AND)")
        before_count = len(qualified)
        if 'home_odds' in qualified.columns and 'away_odds' in qualified.columns:
            sport_col = 'sport' if 'sport' in qualified.columns else None

            def _sport_odds_ok(row: pd.Series) -> bool:  # type: ignore[type-arg]
                sp = row[sport_col] if sport_col else 'football'
                return _passes_sport_odds_threshold(sp, row.get('home_odds'), row.get('away_odds'), min_odds_threshold)

            qualified = qualified[qualified.apply(_sport_odds_ok, axis=1)]
            skipped = before_count - len(qualified)
            print(f"   Pominięto {skipped} meczów poniżej progu kursowego per sport")

    # OPCJA 4: Filtr po grade (A/B vs C-F tier split)
    if grade_filter is not None:
        before_count = len(qualified)
        if 'prediction_grade' in qualified.columns:
            qualified, grade_label = _select_grade_tier(
                qualified, grade_filter, fallback_grades)
            if not grade_label:
                grade_label = '/'.join(sorted(grade_filter))
        else:
            # No grade column — if filtering for premium only, skip all
            if grade_filter == {'A', 'B'}:
                qualified = qualified.iloc[0:0]
            grade_label = '/'.join(sorted(grade_filter))
        skipped = before_count - len(qualified)
        print(f"🏅 Grade filter [{grade_label}]: {len(qualified)} matches (pominięto {skipped})")
        if subject and grade_label:
            subject = f"{subject} [Grade {grade_label}]"

    if len(qualified) == 0:
        messages: List[str] = []
        if only_form_advantage:
            messages.append("PRZEWAGĄ FORMY")
        if skip_no_odds:
            messages.append("KURSAMI")
        
        if messages:
            print(f"Brak kwalifikujacych sie meczow z {' i '.join(messages)} do wyslania")
        else:
            print("Brak kwalifikujacych sie meczow do wyslania")
        return False

    if exclude_keys:
        _ex = {str(k).lower() for k in exclude_keys}
        _keys = qualified.apply(lambda r: f"{r.get('home_team')}|{r.get('away_team')}".lower(), axis=1)
        before_count = len(qualified)
        qualified = qualified[~_keys.isin(_ex)]
        print(f"   ⏭️ Pominięto {before_count - len(qualified)} meczów już wysłanych")
        if len(qualified) == 0:
            return False

    # Policz mecze z kursami i bez (tylko jeśli nie pomijamy meczów bez kursów)
    if not skip_no_odds:
        with_odds = qualified[(qualified['home_odds'].notna()) & (qualified['away_odds'].notna())]
        without_odds = len(qualified) - len(with_odds)
    else:
        without_odds = 0  # Wszystkie mają kursy, bo filtrujemy

    # Komunikat o znalezionych meczach
    msg_parts: List[str] = []
    if only_form_advantage:
        msg_parts.append("z PRZEWAGĄ FORMY 🔥")
    if skip_no_odds:
        msg_parts.append("z KURSAMI 💰")
    
    if msg_parts:
        print(f"Znaleziono {len(qualified)} kwalifikujacych sie meczow {' i '.join(msg_parts)}")
    else:
        print(f"Znaleziono {len(qualified)} kwalifikujacych sie meczow")
    
    if without_odds > 0 and not skip_no_odds:
        print(f"   W tym {without_odds} meczow bez kursow bukmacherskich")
    
    # Przygotuj dane
    matches = qualified.to_dict('records')
    for m in matches:
        m['ai_prediction'] = ensure_ai_prediction_dict(m.get('ai_prediction'))
    _log_sofascore_coverage(matches)
    # Spójność z `send_split_emails_by_sport`: bierzemy `--date` z wołającego
    # zamiast `datetime.now()`, żeby manifest pasował do scrapingu.
    if not date:
        date = datetime.now().strftime('%Y-%m-%d')

    # Zapisz manifest meczów wysłanych mailem (źródło prawdy dla rozliczenia)
    if matches:
        _save_mailed_manifest(list(matches), date, manifest_tag)  # type: ignore[arg-type]

    if _is_smtp_suppressed():
        print("🔇 PICKLY_SUPPRESS_SMTP=1 — pomijam wysyłkę SMTP (manifest zapisany dla rozliczeń; wysyłka skonsolidowana w digest 06/13/16).")
        if sent_keys_out is not None:
            sent_keys_out.extend(f"{m.get('home_team')}|{m.get('away_team')}".lower() for m in matches)
        return True
    
    if subject is None:
        subject_parts: List[str] = []
        if only_form_advantage:
            subject_parts.append("🔥 PRZEWAGA FORMY")
        if skip_no_odds:
            subject_parts.append("💰 Z KURSAMI")
        
        if subject_parts:
            subject = f"{len(qualified)} meczów ({' + '.join(subject_parts)}) - {date}"
        else:
            subject = f"{len(qualified)} kwalifikujacych sie meczow - {date}"
    
    # Utwórz wiadomość
    msg = MIMEMultipart('alternative')
    msg['Subject'] = subject
    msg['From'] = from_email
    msg['To'] = to_email
    
    # Dodaj treść HTML
    html_content = create_html_email(
        matches, date,  # type: ignore[arg-type]
        sort_by=sort_by,
        include_sorted_odds=include_sorted_odds,
        odds_limit=odds_limit,
        forebet_layout=forebet_layout,
        standings_tables=standings_tables,
    )
    html_part = MIMEText(html_content, 'html')
    msg.attach(html_part)
    
    # Wyślij email
    try:
        print(f"\nWysylam email do: {to_email}")
        print(f"   Provider: {provider}")
        
        smtp_config = SMTP_CONFIG[provider]
        
        with smtplib.SMTP(smtp_config['server'], smtp_config['port']) as server:
            if smtp_config['use_tls']:
                server.starttls()
            
            server.login(from_email, password)
            server.send_message(msg)
        
        print("Email wyslany pomyslnie!")
        if sent_keys_out is not None:
            sent_keys_out.extend(f"{m.get('home_team')}|{m.get('away_team')}".lower() for m in matches)
        return True
        
    except Exception as e:
        print(f"Blad wysylania emaila: {e}")
        print("\nWSKAZOWKI:")
        print("   - Dla Gmail: uzyj App Password (nie zwyklego hasla)")
        print("     Jak uzyskac: https://myaccount.google.com/apppasswords")
        print("   - Sprawdz czy SMTP jest wlaczony w ustawieniach konta")
        print("   - Sprawdz dane logowania")
        return False


# ---------------------------------------------------------------------------
# Split emails: 2 maile na każdy sport (form_advantage vs zwykłe)
# ---------------------------------------------------------------------------

SPORT_EMOJI = {
    'football': '⚽', 'basketball': '🏀', 'handball': '🤾',
    'volleyball': '🏐', 'tennis': '🎾', 'hockey': '🏒', 'rugby': '🏉',
    'table_tennis': '🏓', 'baseball': '⚾', 'esports': '🎮',
}

SPORT_LABEL = {
    'football': 'Piłka nożna', 'basketball': 'Koszykówka', 'handball': 'Piłka ręczna',
    'volleyball': 'Siatkówka', 'tennis': 'Tenis', 'hockey': 'Hokej', 'rugby': 'Rugby',
}

# ---------------------------------------------------------------------------
# Per-sport minimum odds thresholds
# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# Manifest: snapshot of matches that actually made it into the email
# ---------------------------------------------------------------------------

_MANIFEST_FIELDS = [
    'match_url', 'match_date', 'match_time', 'sport', 'league',
    'home_team', 'away_team', 'home_odds', 'draw_odds', 'away_odds',
    'win_rate', 'h2h_count', 'home_wins_in_h2h_last5', 'away_wins_in_h2h_last5',
    'form_advantage', 'forebet_prediction', 'forebet_probability',
    # Forma, na której oparta jest predykcja. Bez niej w manifeście nie da się
    # potem odpowiedzieć, czy typy oparte na dziesięciu meczach biją te oparte
    # na trzech — a to jest różnica, przez którą zmieniliśmy okno.
    'home_form_overall', 'home_form_home', 'away_form_overall', 'away_form_away',
    'gemini_prediction', 'gemini_recommendation', 'gemini_confidence',
    # `gemini_pick` is the machine-readable 1/X/2 token — the only AI field the
    # scoring engine can consume. Its absence here is why the AI signal never
    # survived into the manifest or the backtest export: the calibrator
    # measured 0 AI coverage across 1000 settled matches while the pipeline was
    # in fact producing picks. `ai_provider` records which backend answered, so
    # a dead Gemini is visible rather than merely absent.
    'gemini_pick', 'ai_provider',
    'scoring_pick', 'scoring_prob', 'scoring_ev', 'scoring_edge',
    'scoring_confidence',
    # The grade decides what gets mailed, so it has to travel with the pick.
    # Without it the accuracy report could not answer whether Grade A actually
    # beats Grade C — the filter was steering the mail on an untested claim.
    'prediction_grade', 'advanced_score',
    'qualifies', 'focus_team',
]


# Flat manifest field -> key inside a nested ``odds`` dict.
#
# Rows reach the mailer in two shapes. Pipelines that build a row in memory keep
# flat ``home_odds``; anything re-read from ``results/*.json`` carries prices only
# under ``odds: {home, draw, away}``. The manifest read the flat keys alone, so
# every table-tennis pick was recorded as unpriced — 28 of 99 on 2026-08-03 had a
# SofaScore price that never reached the report, which is why ROI rested on a
# handful of matches and read -44%. ``export_settled`` already resolved both
# shapes; the manifest has to as well, or the settlement never sees the price.
_NESTED_ODDS_KEYS = {
    'home_odds': 'home',
    'draw_odds': 'draw',
    'away_odds': 'away',
}


def _manifest_field(match: Dict[str, Any], field: str) -> Any:
    """Value for a manifest field, accepting flat or nested odds."""
    val = match.get(field)
    if val is not None:
        return val

    nested_key = _NESTED_ODDS_KEYS.get(field)
    if not nested_key:
        return val

    odds = match.get('odds')
    if isinstance(odds, dict):
        return odds.get(nested_key)
    return None


def _save_mailed_manifest(matches: List[Dict[str, Any]], date: str, tag: str = '') -> str:
    """Save a JSON manifest of matches that were actually emailed.

    Returns the path of the written file.
    """
    os.makedirs('outputs', exist_ok=True)
    suffix = f'_{tag}' if tag else ''
    path = f'outputs/mailed_manifest_{date}{suffix}.json'

    # Keep only stable fields (drop huge HTML blobs etc.)
    records: List[Dict[str, Any]] = []
    for m in matches:
        rec: Dict[str, Any] = {}
        for field in _MANIFEST_FIELDS:
            val = _manifest_field(m, field)
            # Convert pandas NaN / numpy NaN to None for clean JSON
            if val is not None:
                try:
                    if isinstance(val, float) and math.isnan(val):
                        val = None
                except (TypeError, ValueError):
                    pass
            rec[field] = val
        records.append(rec)

    # Append-safe: if a manifest already exists for this date+tag, merge
    existing: List[Dict[str, Any]] = []
    if os.path.exists(path):
        try:
            with open(path, 'r', encoding='utf-8') as f:
                existing = json.load(f)
        except (json.JSONDecodeError, OSError):
            existing = []

    # Deduplicate by match_url
    seen_urls = {r.get('match_url') for r in existing if r.get('match_url')}
    for rec in records:
        if rec.get('match_url') not in seen_urls:
            existing.append(rec)
            seen_urls.add(rec.get('match_url'))

    with open(path, 'w', encoding='utf-8') as f:
        json.dump(existing, f, ensure_ascii=False, indent=2)

    print(f"📋 Manifest mailed events zapisany: {path} ({len(existing)} meczów)")
    return path


def _save_empty_manifest_marker(date: str, reason: str) -> str:
    """Zapisz pusty/diagnostyczny manifest, gdy żaden mecz nie kwalifikuje się
    do wysyłki.

    Plik trafia do `outputs/mailed_manifest_{date}_empty.json` i ma kształt
    listy z jednym opisowym rekordem, dzięki czemu `check_results.py`
    rozpoznaje "scraping ok, ale brak meczów do wysyłki" zamiast pokazywać
    twardy błąd "brak manifestów" (z którym nie wiadomo co zrobić).
    """
    os.makedirs('outputs', exist_ok=True)
    path = f'outputs/mailed_manifest_{date}_empty.json'
    payload = [{
        'match_url': None,
        'home_team': None,
        'away_team': None,
        'sport': None,
        'qualifies': False,
        'channel_qualifies': False,
        'empty_reason': reason,
        'note': 'Pipeline run finished but no matches qualified for delivery.',
    }]
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    print(f"📋 Empty manifest marker zapisany: {path} (reason={reason})")
    return path


GLOBAL_MIN_ODDS: float = 1.35
SPORT_MIN_ODDS: Dict[str, float] = {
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
SPORT_MIN_ODDS_FALLBACK: float = GLOBAL_MIN_ODDS


def _passes_sport_odds_threshold(sport: str, home_odds: Any, away_odds: Any,
                                  min_odds_threshold: float = 0.0) -> bool:
    """Return True when BOTH home AND away odds meet the sport's threshold.

    Rules:
      - threshold is looked up per sport; unknown sports use SPORT_MIN_ODDS_FALLBACK
      - hard global floor of GLOBAL_MIN_ODDS (1.35) always applies
      - if min_odds_threshold > 0, effective threshold = max(threshold, min_odds_threshold)
      - condition is AND: float(home_odds) >= threshold AND float(away_odds) >= threshold
      - if either odds is missing / unparseable the match is rejected
    """
    threshold = max(SPORT_MIN_ODDS.get(sport, SPORT_MIN_ODDS_FALLBACK), GLOBAL_MIN_ODDS)
    if min_odds_threshold > 0:
        threshold = max(threshold, min_odds_threshold)
    ho_ok = False
    ao_ok = False
    try:
        if home_odds is not None and not (isinstance(home_odds, float) and math.isnan(home_odds)):
            ho_ok = float(home_odds) >= threshold
    except (ValueError, TypeError):
        pass
    try:
        if away_odds is not None and not (isinstance(away_odds, float) and math.isnan(away_odds)):
            ao_ok = float(away_odds) >= threshold
    except (ValueError, TypeError):
        pass
    return ho_ok and ao_ok


def _render_drop_badge(match: Dict[str, Any]) -> str:
    """Render the odds-drop banner, when the row carries one.

    Lets the dropping-odds mail reuse this template instead of maintaining its
    own copy of a match card. The two had drifted: the dropping-odds card showed
    no grade, no advanced score, no value-bet badge and no match link, so the
    same fixture looked different depending on which mail it arrived in.

    Expects ``match['dropping_odds']`` as
    ``{'drop_pct': 37.0, 'side': '2', 'open': 3.70, 'current': 2.34}``.

    ``bookmakers`` is optional: the coupon-based upcoming pipeline knows how many
    books priced the outcome, which says how well-formed the price is, while the
    dropping-odds table does not expose it. Rendered only when present, so the
    existing mails are unchanged.
    """
    info = match.get('dropping_odds')
    if not isinstance(info, dict):
        return ''

    pct = safe_float(info.get('drop_pct'))
    if pct <= 0:
        return ''

    side = str(info.get('side') or '').strip().upper()
    side_label = {'1': 'Gospodarze (1)', '2': 'Goście (2)', 'X': 'Remis (X)'}.get(
        side, side or '?')
    colour = '#c62828' if pct >= 25 else '#e65100' if pct >= 15 else '#ef6c00'
    opened, current = safe_float(info.get('open')), safe_float(info.get('current'))
    movement = (f'{opened:.2f} → {current:.2f}'
                if opened > 0 and current > 0 else '')
    books = int(safe_float(info.get('bookmakers')))
    # Ruch od poprzedniego uruchomienia pipeline'u. ``drop_pct`` liczy spadek od
    # kursu otwarcia, więc sam nie odpowiada na pytanie, czy kurs nadal spada,
    # czy już odbił. Pole jest opcjonalne — pojawia się tylko tam, gdzie
    # wywołujący prowadzi historię kursów.
    since_prev = str(info.get('since_prev') or '').strip()

    return f"""
                    <div style="margin-top: 10px; padding: 8px 12px; background: {colour}; border-radius: 10px; display: inline-block;">
                        <span style="color: #fff; font-size: 13px; font-weight: bold;">↓ {pct:.1f}%</span>
                        <span style="color: rgba(255,255,255,0.9); font-size: 11px; margin-left: 8px;">na: {side_label}</span>
                        {f'<span style="color: #fff; font-size: 12px; margin-left: 8px; font-weight: bold;">{movement}</span>' if movement else ''}
                        {f'<span style="color: rgba(255,255,255,0.9); font-size: 11px; margin-left: 8px;">{books} bukmacherów</span>' if books > 0 else ''}
                    </div>{f'''
                    <div style="margin-top: 6px; font-size: 11px; color: #555;">🔄 {since_prev}</div>''' if since_prev else ''}"""


"""Etykiety dwóch grup, na jakie dzielimy wysyłkę."""
ROLE_FAVOURITE = 'faworyt'
ROLE_REST = 'reszta'

ROLE_LABEL = {
    ROLE_FAVOURITE: 'Faworyt rynku',
    ROLE_REST: 'Wyższy kurs',
}


def classify_pick_role(match: Dict[str, Any]) -> str:
    """Czy stawiamy na tańszą stronę, czy na droższą?

    Porównuje kurs na nasz typ z kursem na stronę przeciwną, pomijając remis.
    Niższy kurs = bukmacher się z nami zgadza, wyższy = zajmujemy pozycję
    przeciw rynkowi.

    Zmierzone na 18 786 rozliczonych meczach z prawdziwymi kursami: te dwie
    grupy zachowują się zupełnie inaczej i różnica jest stabilna w czasie —
    trafność 72.3% wobec 30.8% na pełnej próbie i 73.0% wobec 36.5% na ostatnich
    sześciu tygodniach. Dlatego warto je rozdzielić.

    Czego ten podział NIE robi: nie podnosi ROI sam z siebie. Na pełnej próbie
    faworyt wychodził −1.1% a underdog −3.4%, ale w oknie odłożonym kolejność
    się odwraca (−5.7% wobec −4.1%). To segmentacja, nie filtr zysku.

    Typ na remis oraz mecz bez obu kursów trafiają do „reszty" — grupa faworyta
    ma zawierać wyłącznie przypadki, w których porównanie faktycznie wyszło.
    """
    pick = str(match.get('scoring_pick') or '').strip().upper()
    if pick not in ('1', '2'):
        return ROLE_REST

    ours = safe_float(match.get('home_odds' if pick == '1' else 'away_odds'))
    theirs = safe_float(match.get('away_odds' if pick == '1' else 'home_odds'))
    if ours <= 1 or theirs <= 1:
        return ROLE_REST
    return ROLE_FAVOURITE if ours < theirs else ROLE_REST


def _select_grade_tier(sport_df: 'pd.DataFrame', primary: set,
                       fallback: Optional[set]) -> Tuple['pd.DataFrame', str]:
    """Pick the best available tier for one sport's rows.

    Returns the selected rows and a label naming the tier that was used, so the
    subject can say which one it is. A sport with nothing in the primary tier
    drops to *fallback* rather than sending nothing: football had zero A/B picks
    out of 26 qualifying rows on 2026-07-29, and silence hides the day's card
    instead of showing it as second rate.
    """
    def _grades(allowed: set) -> 'pd.DataFrame':
        return sport_df[sport_df['prediction_grade'].apply(
            lambda g: (g if isinstance(g, str) else 'F').strip().upper() in allowed
        )]

    top = _grades(set(primary))
    if len(top) > 0:
        return top, '/'.join(sorted(primary))

    if fallback:
        lower = _grades(set(fallback))
        if len(lower) > 0:
            return lower, '/'.join(sorted(fallback))

    return sport_df.iloc[0:0], ''


def send_split_emails_by_sport(
    csv_file: str,
    to_email: str,
    from_email: str,
    password: str,
    provider: str = 'gmail',
    sort_by: str = 'time',
    include_sorted_odds: bool = True,
    odds_limit: int = 15,
    min_odds_threshold: float = 0.0,
    grade_filter: Optional[set] = None,
    fallback_grades: Optional[set] = None,
    date: Optional[str] = None,
    split_by_role: bool = True,
    manifest_suffix: str = '',
):
    """
    Wysyła 1 mail dla każdego sportu z kwalifikującymi się meczami.

    Filtry:
      - brak kursów → pominięty
      - per-sport progi kursowe (AND — oba kursy >= progu sportu)
      - grade_filter: zbiór dozwolonych `prediction_grade` (np. {'A','B'}).
        None = wszystkie grade'y (legacy).
      - fallback_grades: tier zapasowy używany TYLKO dla sportu, który nie ma
        ani jednego meczu w `grade_filter` (np. {'C','D'}). Temat maila nazywa
        tier, który faktycznie poszedł, żeby gorsze mecze nie wyglądały jak
        premium.
      - split_by_role: rozdziela wysyłkę na typy, gdzie nasz kurs jest niższy
        od kursu przeciwnika (faworyt rynku), i całą resztę. Te dwie grupy mają
        trafność 72% wobec 31%, więc mieszanie ich w jednym mailu opisywało
        jedną średnią dla dwóch niepodobnych rzeczy.
    """
    # Sprawdzane na wejściu, nie 40 minut później przy SMTP_CONFIG[provider].
    # Gdy wywołujący przekazał tu coś innego niż nazwę dostawcy, cały scraping
    # przebiegał, manifesty się zapisywały, a wysyłka padała na `TypeError:
    # unhashable type` — workflow raportował sukces i nikt nie dostawał maila.
    # Typ sprawdzany osobno: `x in SMTP_CONFIG` dla listy albo słownika samo
    # rzuca TypeError, więc bez tego komunikat byłby równie nieczytelny jak błąd,
    # który ta walidacja ma zastąpić.
    if not isinstance(provider, str) or provider not in SMTP_CONFIG:
        raise ValueError(
            f'Nieznany dostawca poczty: {provider!r} (typ {type(provider).__name__}). '
            f'Dozwolone: {sorted(SMTP_CONFIG)}'
        )

    _grade_label = '/'.join(sorted(grade_filter)) if grade_filter else 'all grades'
    if fallback_grades:
        _grade_label += f" → {'/'.join(sorted(fallback_grades))}"
    print("=" * 70)
    print(f"📧 TRYB: 1 mail na każdy sport ({_grade_label})")
    print("   Progi kursowe per sport (AND)")
    print("=" * 70)

    # --- wczytaj i wyczyść ---
    df = pd.read_csv(csv_file, encoding='utf-8')
    df = df.replace({'nan': None, 'NaN': None, 'None': None})
    numeric_cols = ['home_odds', 'draw_odds', 'away_odds',
                    'forebet_probability', 'sofascore_home_win_prob',
                    'sofascore_draw_prob', 'sofascore_away_win_prob',
                    'sofascore_total_votes', 'gemini_confidence']
    for col in numeric_cols:
        if col in df.columns:
            df[col] = df[col].apply(
                lambda x: None if pd.isna(x) or (isinstance(x, str) and x.lower() == 'nan') else x  # type: ignore[arg-type]
            )

    # Normalizuj `sofascore_found` (string po round-tripie CSV) do bool/None,
    # tak jak w `send_email_notification` — żeby placeholder "brak danych
    # SofaScore" w mailu zachowywał się spójnie w obu ścieżkach.
    if 'sofascore_found' in df.columns:
        def _norm_found_split(v: Any) -> Any:
            if v is None:
                return None
            try:
                if pd.isna(v):
                    return None
            except (TypeError, ValueError):
                pass
            if isinstance(v, bool):
                return v
            if isinstance(v, str):
                s = v.strip().lower()
                if s in ('true', '1', 'yes'):
                    return True
                if s in ('false', '0', 'no'):
                    return False
                if s in ('', 'nan', 'none'):
                    return None
            return v
        df['sofascore_found'] = df['sofascore_found'].apply(_norm_found_split)

    # --- filtruj kwalifikujące ---
    # EMAIL ignores fan-vote (email_qualifies); Telegram keeps channel_qualifies.
    _email_gate = 'email_qualifies' in df.columns and df['email_qualifies'].notna().any()
    _gate_used = _email_gate or ('channel_qualifies' in df.columns and df['channel_qualifies'].notna().any())
    if _email_gate:
        qualified = df[df['email_qualifies'] == True].copy()
        print(f"   🚦 Email qualification gate (fan-vote off): {len(qualified)} matches")
    elif _gate_used:
        qualified = df[df['channel_qualifies'] == True].copy()
        print(f"   🚦 Unified qualification gate: {len(qualified)} matches")
    else:
        qualified = df[df['qualifies'] == True].copy()
        print(f"   Kwalifikujące się: {len(qualified)}")

    # --- filtr: brak kursów ---
    # Sporty gdzie kursy są opcjonalne (np. baseball — OddsSafari rzadko ma
    # linie baseballowe, a Forebet/Gemini wystarczają do predykcji).
    _ODDS_OPTIONAL_SPORTS = {'baseball', 'cricket'}
    if 'home_odds' in qualified.columns and 'away_odds' in qualified.columns:
        before = len(qualified)
        if 'sport' in qualified.columns:
            # Zachowaj mecze ze sportów gdzie kursy są opcjonalne
            has_odds = (qualified['home_odds'].notna()) & (qualified['away_odds'].notna())
            is_odds_optional_sport = qualified['sport'].isin(_ODDS_OPTIONAL_SPORTS)
            qualified = qualified[has_odds | is_odds_optional_sport]
        else:
            qualified = qualified[(qualified['home_odds'].notna()) & (qualified['away_odds'].notna())]
        print(f"   Pominięto {before - len(qualified)} meczów bez kursów")

    # --- filtr: progi kursowe per sport (AND) — skip when gate already ran ---
    if _gate_used:
        print(f"   📉 Progi kursowe: pomijam (już zastosowane w qualification gate)")
    elif 'home_odds' in qualified.columns:
        before = len(qualified)
        sport_col = 'sport' if 'sport' in qualified.columns else None

        def _above(row: pd.Series) -> bool:  # type: ignore[type-arg]
            sp = row[sport_col] if sport_col else 'football'
            return _passes_sport_odds_threshold(sp, row.get('home_odds'), row.get('away_odds'), min_odds_threshold)

        qualified = qualified[qualified.apply(_above, axis=1)]
        print(f"   Pominięto {before - len(qualified)} meczów poniżej progu kursowego per sport")

    # --- filtr: grade (np. tylko A/B) ---
    # Stosowany PER SPORT niżej, nie globalnie: sport bez żadnego meczu w
    # górnym tierze ma dostać maila z tierem zapasowym, a nie ciszę. Piłka
    # nożna miała 29.07 zero meczów w A/B na 26 kwalifikujących się (C 11,
    # D 10, F 5), więc globalny filtr po prostu nie wysyłał nic.
    if grade_filter is not None:
        if 'prediction_grade' not in qualified.columns:
            # Brak kolumny grade — nie da się potwierdzić tieru, więc nic nie wysyłamy
            qualified = qualified.iloc[0:0]
            print("   ⚠️ Brak kolumny 'prediction_grade' — nie mogę potwierdzić tieru")
        else:
            allowed = set(grade_filter) | set(fallback_grades or set())
            before = len(qualified)
            qualified = qualified[qualified['prediction_grade'].apply(
                lambda g: (g if isinstance(g, str) else 'F').strip().upper() in allowed
            )]
            print(f"   🏅 Grade filter [{'/'.join(sorted(grade_filter))}"
                  + (f" → fallback {'/'.join(sorted(fallback_grades))}"
                     if fallback_grades else '')
                  + f"]: {len(qualified)} meczów w grze "
                    f"(odrzucono {before - len(qualified)})")

    # Data dla nazewnictwa manifestu MUSI być spójna z `--date` użytym przy
    # scrapowaniu — `Check Results` szuka plików po tej dacie. Wcześniej brana
    # była z `datetime.now()`, co przy uruchomieniach o północy / w innej
    # strefie potrafiło zapisać manifest pod inną datą niż folder `results/`.
    if not date:
        date = datetime.now().strftime('%Y-%m-%d')

    if len(qualified) == 0:
        print("   ⚠️ Brak meczów po filtrach — żaden email nie zostanie wysłany")
        # Zapisujemy diagnostyczną notatkę, żeby `check_results` mógł odróżnić
        # "manifest zaginął" od "świadomie nie wysłano nic".
        try:
            _save_empty_manifest_marker(date, reason='no_qualified_after_filters')
        except Exception:
            pass
        return 0

    # --- podział po sporcie ---
    if 'sport' not in qualified.columns:
        qualified['sport'] = 'football'  # fallback

    sports = qualified['sport'].unique()
    sent_count = 0

    # ── Najpierw zapisz manifesty per sport (PRZED SMTP) ──
    # Zapis manifestu przed wysyłką sprawia, że `check_results` ma z czego
    # liczyć skuteczność predykcji nawet jeśli SMTP padnie (np. zła konfiguracja
    # serwera, hasło, baseballowy workflow z dummy SMTP). Manifest opisuje co
    # było *zakwalifikowane* do wysłania, a nie co dotarło do skrzynki — to
    # jest oczekiwana semantyka dla raportu accuracy.
    # Klucz to (sport, rola). Rola jest '' gdy podział jest wyłączony, więc
    # zachowanie bez `split_by_role` zostaje dokładnie takie jak wcześniej.
    sport_payloads: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
    sport_tiers: Dict[str, str] = {}
    for sport in sorted(sports):
        sport_df: pd.DataFrame = qualified[qualified['sport'] == sport]  # type: ignore[assignment]
        if len(sport_df) == 0:  # type: ignore[arg-type]
            continue

        tier_label = ''
        if grade_filter is not None and 'prediction_grade' in sport_df.columns:
            sport_df, tier_label = _select_grade_tier(
                sport_df, grade_filter, fallback_grades)
            if len(sport_df) == 0:
                print(f"   ⏭️ {sport}: brak meczów w żadnym dopuszczonym tierze")
                continue
            print(f"   🏅 {sport}: tier {tier_label} — {len(sport_df)} meczów")
        sport_tiers[sport] = tier_label

        matches_list: List[Dict[str, Any]] = sport_df.to_dict('records')  # type: ignore[assignment]
        for m in matches_list:
            m['ai_prediction'] = ensure_ai_prediction_dict(m.get('ai_prediction'))

        # Tier wybieramy na całym sporcie, a dopiero potem dzielimy na role —
        # inaczej sport z jednym meczem grade A wśród faworytów zsyłałby resztę
        # do tieru zapasowego i dwa maile opisywałyby różną jakość pod tą samą
        # nazwą.
        if split_by_role:
            groups: Dict[str, List[Dict[str, Any]]] = {}
            for m in matches_list:
                groups.setdefault(classify_pick_role(m), []).append(m)
        else:
            groups = {'': matches_list}

        for role in (ROLE_FAVOURITE, ROLE_REST, ''):
            group = groups.get(role)
            if not group:
                continue
            tag = (f'{sport}_{role}' if role else sport) + manifest_suffix
            _log_sofascore_coverage(group, label=tag)
            _save_mailed_manifest(group, date, tag=tag)
            sport_payloads[(sport, role)] = group
            if role:
                print(f"      ↳ {ROLE_LABEL[role]}: {len(group)} meczów")

    smtp_config = SMTP_CONFIG[provider]

    # ── Krótki preflight: dummy SMTP credentials = nie próbuj logować się ──
    # Baseballowy workflow z `--send-email false` przekazuje `noreply@localhost`
    # / `dummy`, więc próba SMTP jest gwarantowanym błędem. Manifest jest już
    # zapisany powyżej, więc po prostu nie próbujemy logować się i raportujemy
    # to jasno w logach.
    if _is_smtp_suppressed():
        print("   🔇 PICKLY_SUPPRESS_SMTP=1 — pomijam wysyłkę SMTP (manifesty zapisane dla rozliczeń; wysyłka skonsolidowana w digest 06/13/16).")
        return 0

    is_dummy_smtp = (
        not from_email
        or 'noreply@localhost' in str(from_email).lower()
        or str(password).strip().lower() in ('', 'dummy')
    )
    if is_dummy_smtp:
        print("   ℹ️ Dummy SMTP credentials — pomijam realną wysyłkę "
              "(manifest został zapisany dla raportu accuracy).")
        return 0

    try:
        with smtplib.SMTP(smtp_config['server'], smtp_config['port']) as server:
            if smtp_config['use_tls']:
                server.starttls()
            server.login(from_email, password)

            for (sport, role), matches_list in sport_payloads.items():
                emoji = SPORT_EMOJI.get(sport, '🏆')
                label = SPORT_LABEL.get(sport, sport.capitalize())
                # Nazwij tier, który faktycznie poszedł — inaczej mail z tierem
                # zapasowym wyglądałby jak mail premium.
                _t = sport_tiers.get(sport) or ''
                _tier = f" [Grade {_t}]" if _t else ''
                # Rola w temacie, bo obie grupy trafiają do tej samej skrzynki
                # i bez tego nie da się ich rozróżnić przed otwarciem.
                _role = f" · {ROLE_LABEL[role]}" if role else ''
                subj = (f"{emoji} {label}{_tier}{_role}: "
                        f"{len(matches_list)} meczów — {date}")
                html = create_html_email(matches_list, date, sort_by=sort_by,
                                         include_sorted_odds=include_sorted_odds,
                                         odds_limit=odds_limit)
                msg = MIMEMultipart('alternative')
                msg['Subject'] = subj
                msg['From'] = from_email
                msg['To'] = to_email
                msg.attach(MIMEText(html, 'html'))
                server.send_message(msg)
                sent_count += 1
                print(f"   ✅ Wysłano: {subj}")

    except Exception as e:
        print(f"   ❌ Błąd wysyłania: {e}")

    print(f"\n📧 Wysłano łącznie {sent_count} maili")
    return sent_count


def main():
    """Przykład użycia"""
    import argparse
    
    parser = argparse.ArgumentParser(description='Wyślij powiadomienie email o kwalifikujących się meczach')
    parser.add_argument('--csv', required=True, help='Plik CSV z wynikami')
    parser.add_argument('--to', required=True, help='Email odbiorcy')
    parser.add_argument('--from-email', required=True, help='Email nadawcy')
    parser.add_argument('--password', required=True, help='Hasło email (lub App Password)')
    parser.add_argument('--provider', default='gmail', choices=['gmail', 'outlook', 'yahoo'], 
                       help='Provider email')
    parser.add_argument('--subject', help='Opcjonalny tytuł emaila')
    parser.add_argument('--sort', default='time', choices=['time', 'wins', 'team'],
                       help='Sortowanie: time (godzina), wins (wygrane), team (alfabetycznie)')
    parser.add_argument('--only-form-advantage', action='store_true',
                       help='🔥 Wyślij tylko mecze z PRZEWAGĄ FORMY gospodarzy')
    parser.add_argument('--skip-no-odds', action='store_true',
                       help='💰 Pomijaj mecze BEZ KURSÓW bukmacherskich')
    parser.add_argument('--min-odds', type=float, default=0.0,
                       help='📉 Minimalny kurs — mecze z kursem poniżej są pomijane (np. 1.19)')
    parser.add_argument('--split-emails', action='store_true',
                       help='📧 Wyślij 2 osobne maile na każdy sport (forma vs zwykłe)')
    parser.add_argument('--grades', default='A,B',
                       help="🏅 Które grade'y wysyłać, np. 'A,B' (domyślnie) lub 'all'")
    
    args = parser.parse_args()

    _grades_raw = (args.grades or '').strip().lower()
    if _grades_raw in ('', 'all', 'none'):
        grade_filter = None
    else:
        grade_filter = {g.strip().upper() for g in args.grades.split(',') if g.strip()}
    
    if args.split_emails:
        send_split_emails_by_sport(
            csv_file=args.csv,
            to_email=args.to,
            from_email=args.from_email,
            password=args.password,
            provider=args.provider,
            sort_by=args.sort,
            min_odds_threshold=args.min_odds if args.min_odds > 0 else GLOBAL_MIN_ODDS,
            grade_filter=grade_filter,
        )
    else:
        send_email_notification(
            csv_file=args.csv,
            to_email=args.to,
            from_email=args.from_email,
            password=args.password,
            provider=args.provider,
            subject=args.subject,
            sort_by=args.sort,
            only_form_advantage=args.only_form_advantage,
            skip_no_odds=args.skip_no_odds,
            min_odds_threshold=args.min_odds,
            grade_filter=grade_filter,
        )


if __name__ == '__main__':
    main()

