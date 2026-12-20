"""
Dropping Odds Email Notifier
=============================

Sends an HTML email with all qualifying dropping-odds events for today.
Shows:
  - All matches in the odds range (1.35 - 2.20)
  - Form of both teams (overall + venue-specific)
  - How much the odds dropped (open → current, drop %)
  - Forebet prediction (if available)
  - SofaScore Fan Vote (if available)
  - Scoring engine pick + EV (if available)
  - Current odds from Livesport/Pinnacle

Designed to run after oddssafari_dropping_pipeline.py in GitHub Actions.
"""

from __future__ import annotations

import json
import math
import os
import re
import smtplib
import sys
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

WARSAW_TZ = ZoneInfo("Europe/Warsaw")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _safe_float(val: Any, default: float = 0.0) -> float:
    if val is None:
        return default
    if isinstance(val, float) and math.isnan(val):
        return default
    try:
        return float(val)
    except (ValueError, TypeError):
        return default


def _format_form(form_list: Any) -> str:
    """Convert form list ['W','L','D'] to emoji string."""
    if not form_list:
        return "—"
    if isinstance(form_list, str):
        import ast
        try:
            form_list = ast.literal_eval(form_list)
        except (ValueError, SyntaxError):
            # Try splitting
            form_list = [c for c in form_list if c.upper() in "WDL"]
    if not isinstance(form_list, list):
        return "—"
    
    icons = {"W": "W✅", "D": "D🟡", "L": "L❌"}
    return " ".join(icons.get(str(r).upper()[:1], str(r)) for r in form_list[:5])


def _pick_form(enrichment: Dict[str, Any], side: str) -> List[Any]:
    """Pick the best available form list for the given side ('home' or 'away').

    Tries multiple field names because livesport_h2h_scraper writes the form
    under different keys depending on the path it took (full advanced form,
    fallback, tennis-specific). Returns the first non-empty list it finds.
    """
    # NOTE: venue form (``home_form_home`` / ``away_form_away``) is deliberately
    # NOT a fallback here. It used to be, which made venue form silently
    # masquerade as general form and hid the fact that general form was missing.
    # Venue form is rendered as its own row in the match card instead.
    candidates = (
        f"{side}_form",
        f"{side}_form_overall",
        "form_a" if side == "home" else "form_b",  # tennis player form
    )
    for key in candidates:
        val = enrichment.get(key)
        if val:
            if isinstance(val, str):
                # CSV round-trip leaves this as a stringified list
                import ast
                try:
                    parsed = ast.literal_eval(val)
                    if parsed:
                        return parsed
                except (ValueError, SyntaxError):
                    continue
            elif isinstance(val, list) and len(val) > 0:
                return val
    return []


def _event_day(event: Dict[str, Any], report_date: str = "") -> Optional[datetime]:
    """Zwróć dzień meczu jako ``datetime`` (bez godziny) albo ``None``.

    OddsSafari podaje datę jako ``DD/MM`` bez roku, więc rok bierzemy z daty
    raportu i korygujemy go na przełomie roku (01/01 w raporcie z 31/12 należy
    do następnego roku).
    """
    raw_date = str(event.get("event_date") or event.get("match_date") or "").strip()

    year = None
    if report_date:
        m = re.match(r"(\d{4})-(\d{2})-(\d{2})", str(report_date))
        if m:
            year = int(m.group(1))
    if year is None:
        year = datetime.now().year

    # Pełna data ``YYYY-MM-DD`` (np. z enrichmentu) — użyj jej bezpośrednio.
    m = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})$", raw_date)
    if m:
        try:
            return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None

    m = re.match(r"^(\d{1,2})[/.-](\d{1,2})$", raw_date)
    if not m:
        return None

    day, month = int(m.group(1)), int(m.group(2))
    try:
        candidate = datetime(year, month, day)
    except ValueError:
        return None

    if report_date:
        try:
            ref = datetime.strptime(str(report_date)[:10], "%Y-%m-%d")
            if (candidate - ref).days < -180:
                candidate = candidate.replace(year=year + 1)
            elif (candidate - ref).days > 180:
                candidate = candidate.replace(year=year - 1)
        except ValueError:
            pass
    return candidate


def _event_time_tuple(event: Dict[str, Any]) -> Optional[tuple]:
    """Zwróć godzinę meczu jako ``(hour, minute)`` albo ``None``."""
    raw_time = str(
        event.get("event_time") or event.get("match_time") or ""
    ).strip()
    m = re.match(r"^(\d{1,2}):(\d{2})", raw_time)
    if not m:
        return None
    hour, minute = int(m.group(1)), int(m.group(2))
    if 0 <= hour <= 23 and 0 <= minute <= 59:
        return (hour, minute)
    return None


def _event_sort_key(event: Dict[str, Any], report_date: str = "") -> tuple:
    """Klucz sortowania chronologicznego: (dzień, godzina, -spadek).

    Zdarzenia bez daty lub godziny idą na koniec, żeby brak danych nie udawał
    wczesnej godziny.
    """
    day_key = _event_day(event, report_date)
    time_key = _event_time_tuple(event)

    # Brak daty/godziny -> na koniec listy.
    missing = day_key is None or time_key is None
    return (
        1 if missing else 0,
        day_key or datetime.max,
        time_key or (99, 99),
        -_safe_float(event.get("drop_pct")),
    )


# Dni tygodnia po polsku — nagłówek grupy czyta się lepiej niż samo "07/09".
_PL_WEEKDAYS = ("pon", "wt", "śr", "czw", "pt", "sob", "niedz")


def _event_when_label(event: Dict[str, Any], report_date: str = "") -> str:
    """Data i godzina meczu w jednym stringu, np. ``06/09 20:45``.

    Zwraca ``—`` tylko wtedy, gdy OddsSafari nie podało ani daty, ani godziny.
    """
    day = _event_day(event, report_date)
    time_tuple = _event_time_tuple(event)

    date_part = day.strftime("%d/%m") if day else str(
        event.get("event_date") or event.get("match_date") or ""
    ).strip()
    time_part = (
        f"{time_tuple[0]:02d}:{time_tuple[1]:02d}" if time_tuple else str(
            event.get("event_time") or event.get("match_time") or ""
        ).strip()
    )

    label = " ".join(p for p in (date_part, time_part) if p)
    return label or "—"


def _group_events_by_day(
    events: List[Dict[str, Any]], report_date: str = ""
) -> List[tuple]:
    """Pogrupuj zdarzenia po dniu, zachowując kolejność chronologiczną.

    Zwraca listę ``(etykieta_dnia, [zdarzenia])``. Karta meczu w głównym
    rendererze pokazuje wyłącznie godzinę, więc dzień musi wynikać z nagłówka
    grupy — inaczej przy meczach z kilku dni nie da się ich rozróżnić.
    """
    groups: Dict[str, List[Dict[str, Any]]] = {}
    order: List[str] = []

    for event in events:
        day = _event_day(event, report_date)
        if day is not None:
            label = f"{day.strftime('%d/%m')} ({_PL_WEEKDAYS[day.weekday()]})"
        else:
            label = "Bez daty"
        if label not in groups:
            groups[label] = []
            order.append(label)
        groups[label].append(event)

    return [(label, groups[label]) for label in order]


def _has_any_analysis_data(event: Dict[str, Any]) -> bool:
    """Czy zdarzenie ma cokolwiek, na czym można oprzeć ocenę.

    Bez formy, H2H i formy na nawierzchni model liczy typ z samych kursów i
    priorów, a karta pokazywała wtedy pewnie wyglądający typ z prawdopodobieństwem
    i EV, mimo że nie stało za tym żadne dane o drużynach.
    """
    enr = event.get("enrichment") or {}
    if not enr:
        return False
    keys = (
        "home_form", "away_form", "home_form_overall", "away_form_overall",
        "home_form_home", "away_form_away", "form_a", "form_b",
        "surface_form_a", "surface_form_b", "h2h_last5",
    )
    for key in keys:
        val = enr.get(key)
        if isinstance(val, (list, tuple)) and len(val) > 0:
            return True
        if isinstance(val, str) and val.strip() not in ("", "[]", "—"):
            return True
    # Same liczniki H2H też są informacją.
    return bool(enr.get("h2h_count"))


def _passes_recent_form_filter(
    event: Dict[str, Any],
    min_wins: int = 1,
    window: int = 3,
) -> tuple:
    """Dropping-odds-specific qualification: the focused team must have
    at least `min_wins` wins in their last `window` form matches.
    
    Rules:
    - If form data is missing → auto-qualify (don't penalize scraper gaps)
    - If no H2H data → auto-qualify (dropping odds doesn't require H2H)
    - Focus team must have at least 1 win in last 3 matches
    
    Returns (passes, reason).
    """
    enrichment = event.get("enrichment") or {}
    focus = event.get("focus_team") or "home"
    
    # No enrichment at all (resolve_failed) → pass through
    # We still want to show these in the email with whatever OddsSafari data we have
    if not enrichment:
        return True, "no_enrichment_passthrough"
    
    # Pick the form for the focused side
    if focus == "away":
        form = _pick_form(enrichment, "away")
    else:
        form = _pick_form(enrichment, "home")
    
    if not form:
        # No form data available → auto-qualify (don't penalize)
        return True, "no_form_data_passthrough"
    
    # Normalize to first letters W/D/L
    recent = []
    for r in list(form)[:window]:
        s = str(r).strip().upper()[:1]
        if s in ("W", "D", "L"):
            recent.append(s)
    
    if not recent:
        return True, "no_form_data_passthrough"
    
    wins = sum(1 for r in recent if r == "W")
    if wins >= min_wins:
        return True, None
    return False, f"only_{wins}_wins_in_last_{len(recent)}"


def _outcome_label(outcome: str) -> str:
    """Human-readable outcome label."""
    labels = {"1": "Gospodarze (1)", "2": "Goście (2)", "X": "Remis (X)"}
    return labels.get(str(outcome).strip(), str(outcome))


def _drop_badge_color(drop_pct: float) -> str:
    """Color for the drop percentage badge."""
    if drop_pct >= 15:
        return "#d32f2f"  # dark red - big drop
    if drop_pct >= 10:
        return "#f44336"  # red
    if drop_pct >= 5:
        return "#ff9800"  # orange
    return "#4caf50"  # green - small drop


# ---------------------------------------------------------------------------
# Scoring engine integration
# ---------------------------------------------------------------------------

def _build_scoring_input(event: Dict[str, Any]) -> Dict[str, Any]:
    """Assemble the match dict the scoring engines expect.

    Note on H2H: the engines read the raw ``h2h_last5`` list, not the
    pre-aggregated ``win_rate``/``h2h_count`` pair. Passing only the latter
    left the H2H factor (weight 0.16) permanently neutral.
    """
    enrichment = event.get("enrichment") or {}
    return {
        "home_team": event.get("home_team", ""),
        "away_team": event.get("away_team", ""),
        "sport": event.get("sport", "football"),
        "focus_team": event.get("focus_team", "home"),
        # Form — both the plain and *_overall keys the extractors look for.
        "home_form": enrichment.get("home_form", []),
        "away_form": enrichment.get("away_form", []),
        "home_form_overall": enrichment.get("home_form_overall", []),
        "away_form_overall": enrichment.get("away_form_overall", []),
        "home_form_home": enrichment.get("home_form_home", []),
        "away_form_away": enrichment.get("away_form_away", []),
        "form_advantage": enrichment.get("form_advantage"),
        # Odds
        "home_odds": enrichment.get("home_odds"),
        "draw_odds": enrichment.get("draw_odds"),
        "away_odds": enrichment.get("away_odds"),
        # Forebet
        "forebet_prediction": enrichment.get("forebet_prediction"),
        "forebet_probability": enrichment.get("forebet_probability"),
        "forebet_exact_score": enrichment.get("forebet_exact_score"),
        # SofaScore
        "sofascore_home_win_prob": enrichment.get("sofascore_home_win_prob"),
        "sofascore_draw_prob": enrichment.get("sofascore_draw_prob"),
        "sofascore_away_win_prob": enrichment.get("sofascore_away_win_prob"),
        "sofascore_total_votes": enrichment.get("sofascore_total_votes"),
        # H2H — raw list is what the engines actually consume.
        "h2h_last5": enrichment.get("h2h_last5", []),
        "h2h_count": enrichment.get("h2h_count", 0),
        "win_rate": enrichment.get("win_rate", 0),
        "home_wins_in_h2h_last5": enrichment.get("home_wins_in_h2h_last5"),
        "away_wins_in_h2h_last5": enrichment.get("away_wins_in_h2h_last5"),
        # Tennis-specific inputs (ignored by the football engine)
        "surface": enrichment.get("surface", ""),
        "ranking_a": enrichment.get("ranking_a"),
        "ranking_b": enrichment.get("ranking_b"),
        "surface_form_a": enrichment.get("surface_form_a", []),
        "surface_form_b": enrichment.get("surface_form_b", []),
        "last_match_a_date": enrichment.get("last_match_a_date"),
        "last_match_a_result": enrichment.get("last_match_a_result"),
        "last_match_b_date": enrichment.get("last_match_b_date"),
        "last_match_b_result": enrichment.get("last_match_b_result"),
        "availability": enrichment.get("availability", {}),
        "data_quality": enrichment.get("data_quality", {}),
    }


def _run_scoring_engine(event: Dict[str, Any],
                        match_data: Optional[Dict[str, Any]] = None,
                        ) -> Optional[Dict[str, Any]]:
    """Score an enriched event with the engine matching its sport.

    Tennis has its own two-outcome engine (no draw, no home advantage); using
    the football engine there produced a phantom draw probability and framed
    the match in home/away terms that do not apply.
    """
    # The caller may pass a row that already carries the dropped price; without
    # it the engine sees no odds at all and EV/edge stay empty on every card.
    if match_data is None:
        match_data = _build_scoring_input(event)
    sport = (event.get("sport") or "football").lower()

    try:
        # Table tennis belongs here too: routed to the football engine it was
        # given a ~19% draw probability, which then appeared in the mail for a
        # sport that cannot draw.
        if sport in ("tennis", "table_tennis"):
            from tennis_scoring_engine import TennisScoringEngine

            scored_t = TennisScoringEngine().score_match(match_data)
            # Normalise to the same 1/X/2 shape the email/API expect.
            return {
                "best_pick": "1" if scored_t.best_pick == "A" else "2",
                "prob_1": round(scored_t.cal_a, 4),
                "prob_X": 0.0,
                "prob_2": round(scored_t.cal_b, 4),
                "best_prob": round(scored_t.best_prob, 4),
                "best_odds": scored_t.best_odds,
                "ev": round(scored_t.ev, 4),
                "edge": round(scored_t.edge, 2),
                "kelly": round(scored_t.kelly, 2),
                "confidence": round(scored_t.confidence, 1),
                "data_quality": round(scored_t.data_quality, 2),
                "engine": "tennis",
            }

        from football_scoring_engine import FootballScoringEngine

        scored = FootballScoringEngine().score_match(match_data)
        out = scored.to_dict()
        out["engine"] = "football"
        return out
    except Exception:
        return None


# ---------------------------------------------------------------------------
# HTML email builder
# ---------------------------------------------------------------------------

def event_to_match_row(event: Dict[str, Any]) -> Dict[str, Any]:
    """Turn a dropping-odds event into a row the main e-mail template renders.

    The two mails had drifted apart because this module kept its own match card:
    the dropping-odds version carried no grade, no advanced score, no value-bet
    badge and no link to the fixture, so the same match looked different
    depending on which mail it arrived in. Reusing the main renderer makes the
    per-event content identical by construction, and keeps it identical as the
    main template changes.
    """
    row = _build_scoring_input(event)
    enrichment = event.get("enrichment") or {}

    row.update({
        "sport": event.get("sport", "football"),
        "league": event.get("league") or enrichment.get("league") or "",
        # OddsSafari names these event_date/event_time; the main template reads
        # match_time. Without the mapping every card showed "TBD".
        "match_time": (event.get("match_time") or enrichment.get("match_time")
                       or event.get("event_time") or event.get("start_time") or ""),
        "match_date": (event.get("match_date") or enrichment.get("match_date")
                       or event.get("event_date")),
        "match_url": (event.get("match_url") or enrichment.get("match_url")
                      or event.get("livesport_url") or ""),
        "qualifies": True,
        # What makes this mail different from the main one: the price movement.
        "dropping_odds": {
            "drop_pct": _safe_float(event.get("drop_pct")),
            "side": event.get("outcome") or event.get("drop_outcome") or "",
            "open": _safe_float(event.get("opening_odds")
                                or event.get("open_odds")),
            "current": _safe_float(event.get("current_odds")
                                   or event.get("max_odds")),
        },
        # Odds shown in the card: prefer the enriched book, fall back to the
        # OddsSafari price that triggered the drop so the card is never blank.
        "odds_bookmaker": enrichment.get("odds_bookmaker") or "OddsSafari",
        # The last meeting. The enrichment carries these under *last_h2h_*,
        # which the main template reads as last_meeting_date — without the
        # mapping every card showed "Ostatni mecz —" even though the date had
        # been scraped.
        "last_meeting_date": (enrichment.get("last_h2h_date")
                              or enrichment.get("last_meeting_date")),
        "last_h2h_score": enrichment.get("last_h2h_score"),
        "last_h2h_home": enrichment.get("last_h2h_home"),
        "last_h2h_away": enrichment.get("last_h2h_away"),
    })

    # How many books price the outcome is known only to the coupon-based
    # upcoming pipeline; the dropping-odds table does not expose it. Added only
    # when present, so the movement badge for dropping events is untouched.
    _books = _safe_float(event.get("bookmakers"))
    if _books > 0:
        row["dropping_odds"]["bookmakers"] = _books

    # Ruch kursu od poprzedniego runu — widoczny na karcie pod badge'em spadku.
    _since_prev = _odds_change_note(event)
    if _since_prev:
        row["dropping_odds"]["since_prev"] = _since_prev

    # The dropped price is a real quote, so give it to the engine: without any
    # odds on the row, EV and edge can never be computed and every card showed
    # a dash. Only the side that moved is known, and the engine simply skips
    # outcomes it has no price for.
    dropped_side = str(event.get("outcome") or event.get("drop_outcome") or '').strip()
    dropped_price = _safe_float(event.get("current_odds") or event.get("max_odds"))
    side_field = {'1': 'home_odds', 'X': 'draw_odds', '2': 'away_odds'}.get(
        dropped_side.upper())
    if side_field and dropped_price > 1.0 and not row.get(side_field):
        row[side_field] = dropped_price

    # Bez żadnych danych o drużynach model liczyłby typ wyłącznie z kursu i
    # priorów, a karta pokazywała go tak samo pewnie jak typ oparty na formie
    # i H2H (np. "Remis 28%, EV -0.332" dla meczu bez ani jednej danej).
    # W takim wypadku nie podajemy typu — brak danych ma być widoczny.
    has_data = _has_any_analysis_data(event)
    if not has_data:
        row["no_analysis_data"] = True
        row["no_analysis_reason"] = (
            event.get("enrichment_status") or "brak danych o drużynach"
        )

    scored = _run_scoring_engine(event, match_data=row) if has_data else None
    if scored:
        # The engines return -999 for "no market to price against". Passing that
        # through printed an EV of -999.000 in the card; the template shows a
        # dash for None.
        ev = scored.get("ev")
        if ev is None or _safe_float(ev, -999.0) <= -900:
            ev = None

        row.update({
            "scoring_pick": scored.get("best_pick"),
            "scoring_prob": round(_safe_float(scored.get("best_prob")) * 100, 1),
            "scoring_ev": ev,
            "scoring_edge": scored.get("edge"),
            "scoring_confidence": scored.get("confidence"),
            "scoring_prob_1": scored.get("prob_1"),
            "scoring_prob_x": scored.get("prob_X"),
            "scoring_prob_2": scored.get("prob_2"),
        })

    # Grade and the data-quality block, exactly as the main pipeline computes
    # them — otherwise the card would show an empty grade for every event.
    try:
        from prediction_data_contract import enrich_match_with_contract
        enrich_match_with_contract(row)
    except Exception:
        pass

    return row


def _build_match_card(event: Dict[str, Any], index: int) -> str:
    """Build one match card HTML block."""
    home = event.get("home_team", "?")
    away = event.get("away_team", "?")
    league = event.get("league", "")
    sport = event.get("sport", "football")
    outcome = event.get("dropped_outcome") or event.get("outcome", "")
    
    open_odds = _safe_float(event.get("open_odds"))
    current_odds = _safe_float(event.get("current_odds"))
    drop_pct = _safe_float(event.get("drop_pct"))
    
    # Calculate drop if not provided
    if drop_pct == 0 and open_odds > 0 and current_odds > 0:
        drop_pct = ((open_odds - current_odds) / open_odds) * 100
    
    enrichment = event.get("enrichment") or {}
    enrichment_status = event.get("enrichment_status", "")
    
    # Form data — try multiple field names so we always show something
    home_form = _pick_form(enrichment, "home")
    away_form = _pick_form(enrichment, "away")
    home_form_venue = enrichment.get("home_form_home") or []
    away_form_venue = enrichment.get("away_form_away") or []
    
    # Odds from Livesport
    home_odds = _safe_float(enrichment.get("home_odds"))
    draw_odds = _safe_float(enrichment.get("draw_odds"))
    away_odds = _safe_float(enrichment.get("away_odds"))
    
    # Forebet
    fb_pred = enrichment.get("forebet_prediction")
    fb_prob = _safe_float(enrichment.get("forebet_probability"))
    fb_ou = enrichment.get("forebet_over_under")
    fb_btts = enrichment.get("forebet_btts")
    
    # SofaScore
    ss_home = enrichment.get("sofascore_home_win_prob")
    ss_draw = enrichment.get("sofascore_draw_prob")
    ss_away = enrichment.get("sofascore_away_win_prob")
    ss_votes = enrichment.get("sofascore_total_votes")
    
    # H2H
    h2h_count = enrichment.get("h2h_count", 0)
    win_rate = _safe_float(enrichment.get("win_rate"))
    
    # Scoring engine
    scoring = event.get("scoring")
    
    # Event date + time. OddsSafari gives the date as DD/MM; showing it matters
    # because late fixtures roll past midnight into the next day.
    event_time = event.get("event_time", "")
    event_date = event.get("event_date", "")
    when = " ".join(p for p in (event_date, event_time) if p)
    
    # Drop badge
    drop_color = _drop_badge_color(drop_pct)
    
    html = f'''
    <div style="background: #ffffff; border-radius: 12px; margin: 16px 0; padding: 0; box-shadow: 0 2px 12px rgba(0,0,0,0.08); overflow: hidden; border-left: 4px solid {drop_color};">
        <!-- Header -->
        <div style="background: linear-gradient(135deg, #1a237e 0%, #283593 100%); padding: 14px 18px; color: white;">
            <div style="display: flex; justify-content: space-between; align-items: center;">
                <div>
                    <span style="font-size: 11px; color: rgba(255,255,255,0.7);">#{index} | {league}</span>
                    <div style="font-size: 18px; font-weight: 700; margin-top: 4px;">{home} vs {away}</div>
                </div>
                <div style="text-align: right;">
                    <div style="font-size: 11px; color: rgba(255,255,255,0.7);">{when}</div>
                    <div style="background: {drop_color}; padding: 4px 10px; border-radius: 12px; font-size: 13px; font-weight: 700; margin-top: 4px;">
                        ↓ {drop_pct:.1f}%
                    </div>
                </div>
            </div>
        </div>
        
        <!-- Body -->
        <div style="padding: 16px 18px;">
            <!-- Odds drop info -->
            <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 14px; padding: 10px; background: #f5f5f5; border-radius: 8px;">
                <div>
                    <div style="font-size: 11px; color: #666;">Spadek kursu na: <strong>{_outcome_label(outcome)}</strong></div>
                    <div style="font-size: 15px; margin-top: 4px;">
                        <span style="color: #999; text-decoration: line-through;">{open_odds:.2f}</span>
                        <span style="margin: 0 8px;">→</span>
                        <span style="color: {drop_color}; font-weight: 700;">{current_odds:.2f}</span>
                    </div>
                </div>
                <div style="text-align: right;">
                    <div style="font-size: 11px; color: #666;">Sport</div>
                    <div style="font-size: 13px; font-weight: 600;">{sport}</div>
                </div>
            </div>
    '''
    
    # Form section — always show, even with placeholders
    home_form_str = _format_form(home_form)
    away_form_str = _format_form(away_form)
    
    # Venue form is always rendered (with an em-dash placeholder when absent) so
    # a missing value is visibly missing rather than silently omitted. Tennis has
    # no home/away split — surface form is its analogue.
    is_tennis = str(sport).lower() in ("tennis", "tenis")
    if is_tennis:
        surface = enrichment.get("surface") or "?"
        venue_rows = (
            (f"na nawierzchni ({surface})", _format_form(enrichment.get("surface_form_a"))),
            (f"na nawierzchni ({surface})", _format_form(enrichment.get("surface_form_b"))),
        )
    else:
        venue_rows = (
            ("u siebie", _format_form(home_form_venue)),
            ("na wyjeździe", _format_form(away_form_venue)),
        )

    venue_html = f'''
                <div style="margin-top: 8px; padding-top: 8px; border-top: 1px solid #e8e8e8;">
                    <div style="font-size: 11px; color: #666; margin-bottom: 4px;">🏠 Forma szczegółowa</div>
                    <div style="margin-bottom: 3px;">
                        <span style="font-size: 12px; color: #333; font-weight: 600;">{home}</span>
                        <span style="font-size: 11px; color: #888;"> ({venue_rows[0][0]}):</span>
                        <span style="font-size: 12px;">{venue_rows[0][1]}</span>
                    </div>
                    <div>
                        <span style="font-size: 12px; color: #333; font-weight: 600;">{away}</span>
                        <span style="font-size: 11px; color: #888;"> ({venue_rows[1][0]}):</span>
                        <span style="font-size: 12px;">{venue_rows[1][1]}</span>
                    </div>
                </div>
    '''

    html += f'''
            <div style="margin-bottom: 14px; padding: 10px; background: #fafafa; border-radius: 8px;">
                <div style="font-size: 11px; color: #666; margin-bottom: 6px;">📊 Forma ogólna (ostatnie 5)</div>
                <div style="margin-bottom: 4px;">
                    <span style="font-size: 12px; color: #333; font-weight: 600;">{home}:</span>
                    <span style="font-size: 12px;">{home_form_str}</span>
                </div>
                <div>
                    <span style="font-size: 12px; color: #333; font-weight: 600;">{away}:</span>
                    <span style="font-size: 12px;">{away_form_str}</span>
                </div>
                {venue_html}
            </div>
    '''
    
    # H2H section
    h2h_rows = enrichment.get("h2h_last5") or []
    if isinstance(h2h_rows, str):
        import ast
        try:
            h2h_rows = ast.literal_eval(h2h_rows)
        except (ValueError, SyntaxError):
            h2h_rows = []
    if not isinstance(h2h_rows, list):
        h2h_rows = []

    h2h_wins_line = ""
    hw = enrichment.get("home_wins_in_h2h_last5")
    aw = enrichment.get("away_wins_in_h2h_last5")
    dr = enrichment.get("draws_in_h2h_last5")
    if hw is not None or aw is not None:
        parts = [f"{home}: {hw or 0}"]
        if dr is not None:
            parts.append(f"remisy: {dr}")
        parts.append(f"{away}: {aw or 0}")
        h2h_wins_line = (
            '<div style="font-size: 12px; color: #333; margin-top: 4px;">'
            + " &nbsp;|&nbsp; ".join(parts)
            + "</div>"
        )

    # Per-meeting list of direct encounters — this is the "H2H bezpośredni"
    # detail that was previously collected but never rendered.
    h2h_list_html = ""
    if h2h_rows:
        items = []
        for entry in h2h_rows[:5]:
            if not isinstance(entry, dict):
                continue
            e_date = entry.get("date") or ""
            e_home = entry.get("home") or ""
            e_away = entry.get("away") or ""
            e_score = entry.get("score") or ""
            items.append(
                f'<div style="font-size: 11px; color: #444; padding: 2px 0;">'
                f'<span style="color: #888;">{e_date}</span> &nbsp;'
                f'{e_home} <strong>{e_score}</strong> {e_away}</div>'
            )
        if items:
            h2h_list_html = (
                '<div style="margin-top: 6px; padding-top: 6px; border-top: 1px solid #c8e6c9;">'
                '<div style="font-size: 11px; color: #666; margin-bottom: 2px;">Bezpośrednie spotkania:</div>'
                + "".join(items)
                + "</div>"
            )

    if h2h_count and h2h_count > 0:
        last_date = enrichment.get("last_h2h_date") or ""
        last_score = enrichment.get("last_h2h_score") or ""
        last_home = enrichment.get("last_h2h_home") or ""
        last_away = enrichment.get("last_h2h_away") or ""
        last_line = ""
        if last_date or last_score:
            parts = []
            if last_home and last_away and last_score:
                parts.append(f"{last_home} {last_score} {last_away}")
            elif last_score:
                parts.append(last_score)
            if last_date:
                parts.append(f"({last_date})")
            last_line = f'<div style="font-size: 11px; color: #666; margin-top: 4px;">Ostatni mecz: {" ".join(parts)}</div>'
        html += f'''
            <div style="margin-bottom: 14px; padding: 10px; background: #e8f5e9; border-radius: 8px;">
                <div style="font-size: 11px; color: #666; margin-bottom: 4px;">⚔️ H2H bezpośredni (ostatnie {h2h_count} meczów)</div>
                <div style="font-size: 14px; font-weight: 600;">Win rate: {win_rate*100:.0f}%</div>
                {h2h_wins_line}
                {last_line}
                {h2h_list_html}
            </div>
        '''
    elif h2h_list_html:
        # Counts missing but we do have the meetings — still show them.
        html += f'''
            <div style="margin-bottom: 14px; padding: 10px; background: #e8f5e9; border-radius: 8px;">
                <div style="font-size: 11px; color: #666; margin-bottom: 4px;">⚔️ H2H bezpośredni</div>
                {h2h_list_html}
            </div>
        '''
    else:
        html += '''
            <div style="margin-bottom: 14px; padding: 10px; background: #f5f5f5; border-radius: 8px;">
                <div style="font-size: 11px; color: #666;">⚔️ H2H bezpośredni: brak danych</div>
            </div>
        '''
    
    # Livesport odds
    if home_odds > 0 or away_odds > 0:
        h_str = f"{home_odds:.2f}" if home_odds > 0 else "—"
        d_str = f"{draw_odds:.2f}" if draw_odds > 0 else "—"
        a_str = f"{away_odds:.2f}" if away_odds > 0 else "—"
        html += f'''
            <div style="margin-bottom: 14px; padding: 10px; background: #fff3e0; border-radius: 8px;">
                <div style="font-size: 11px; color: #666; margin-bottom: 6px;">💰 Kursy (Pinnacle)</div>
                <div style="display: flex; justify-content: space-around; text-align: center;">
                    <div><div style="font-size: 16px; font-weight: 700;">{h_str}</div><div style="font-size: 10px; color: #888;">1</div></div>
                    <div><div style="font-size: 16px; font-weight: 700;">{d_str}</div><div style="font-size: 10px; color: #888;">X</div></div>
                    <div><div style="font-size: 16px; font-weight: 700;">{a_str}</div><div style="font-size: 10px; color: #888;">2</div></div>
                </div>
            </div>
        '''
    
    # Forebet section
    if fb_pred and fb_prob > 0:
        extras = []
        if fb_ou:
            extras.append(f"O/U: {fb_ou}")
        if fb_btts:
            extras.append(f"BTTS: {fb_btts}")
        extras_str = f' | <span style="color: #666;">{" | ".join(extras)}</span>' if extras else ""
        html += f'''
            <div style="margin-bottom: 14px; padding: 10px; background: linear-gradient(135deg, #FF9800, #FF5722); border-radius: 8px; color: white;">
                <div style="font-size: 11px; color: rgba(255,255,255,0.8);">🎯 Forebet</div>
                <div style="font-size: 16px; font-weight: 700; margin-top: 4px;">
                    {fb_pred} ({fb_prob:.0f}%){extras_str}
                </div>
            </div>
        '''
    
    # SofaScore Fan Vote
    if ss_home is not None or ss_away is not None:
        ss_h = _safe_float(ss_home)
        ss_d = _safe_float(ss_draw)
        ss_a = _safe_float(ss_away)
        votes_str = f" ({int(ss_votes)} głosów)" if ss_votes else ""
        html += f'''
            <div style="margin-bottom: 14px; padding: 10px; background: #e3f2fd; border-radius: 8px;">
                <div style="font-size: 11px; color: #666; margin-bottom: 6px;">🗳️ SofaScore Fan Vote{votes_str}</div>
                <div style="display: flex; justify-content: space-around; text-align: center;">
                    <div><div style="font-size: 14px; font-weight: 700; color: #1565c0;">{ss_h:.0f}%</div><div style="font-size: 10px;">1</div></div>
                    <div><div style="font-size: 14px; font-weight: 700; color: #666;">{ss_d:.0f}%</div><div style="font-size: 10px;">X</div></div>
                    <div><div style="font-size: 14px; font-weight: 700; color: #c62828;">{ss_a:.0f}%</div><div style="font-size: 10px;">2</div></div>
                </div>
            </div>
        '''
    
    # Scoring engine result
    if scoring:
        pick = scoring.get("best_pick", "")
        ev = _safe_float(scoring.get("ev"))
        edge = _safe_float(scoring.get("edge"))
        confidence = _safe_float(scoring.get("confidence"))
        prob_1 = _safe_float(scoring.get("prob_1")) * 100
        prob_x = _safe_float(scoring.get("prob_X")) * 100
        prob_2 = _safe_float(scoring.get("prob_2")) * 100
        
        # The engine returns a sentinel (-999) when the pick has no usable
        # odds; printing it as "EV: -999.000" reads like a real valuation.
        ev_block = (
            '<div style="font-size: 12px; color: rgba(255,255,255,0.75);">'
            'EV: brak kursu</div>'
            if ev <= -900 else
            f'<div style="font-size: 14px; font-weight: 700; '
            f'color: {"#ffd740" if ev > 0 else "#ff8a80"};">EV: {ev:+.3f}</div>'
        )
        html += f'''
            <div style="margin-bottom: 14px; padding: 10px; background: linear-gradient(135deg, #1b5e20 0%, #2e7d32 100%); border-radius: 8px; color: white;">
                <div style="font-size: 11px; color: rgba(255,255,255,0.7);">🧠 Algorytm (Scoring Engine)</div>
                <div style="display: flex; justify-content: space-between; align-items: center; margin-top: 6px;">
                    <div>
                        <div style="font-size: 18px; font-weight: 700;">Pick: {pick}</div>
                        <div style="font-size: 11px; color: rgba(255,255,255,0.8);">P: {prob_1:.0f}% / {prob_x:.0f}% / {prob_2:.0f}%</div>
                    </div>
                    <div style="text-align: right;">
                        {ev_block}
                        <div style="font-size: 11px; color: rgba(255,255,255,0.8);">Edge: {edge:+.1f}% | Conf: {confidence:.0f}</div>
                    </div>
                </div>
            </div>
        '''
    
    # No enrichment warning
    if enrichment_status and enrichment_status != "enriched":
        html += f'''
            <div style="padding: 8px 10px; background: #fff9c4; border-radius: 6px; font-size: 11px; color: #f57f17;">
                ⚠️ Brak pełnych danych ({enrichment_status})
            </div>
        '''
    
    html += '''
        </div>
    </div>
    '''
    return html


def _build_skipped_card(event: Dict[str, Any], index: int) -> str:
    """Compact card for events rejected by the recent-form filter."""
    home = event.get("home_team", "?")
    away = event.get("away_team", "?")
    league = event.get("league", "")
    outcome = event.get("dropped_outcome") or event.get("outcome", "")
    current_odds = _safe_float(event.get("current_odds"))
    drop_pct = _safe_float(event.get("drop_pct"))
    open_odds = _safe_float(event.get("open_odds"))
    if drop_pct == 0 and open_odds > 0 and current_odds > 0:
        drop_pct = ((open_odds - current_odds) / open_odds) * 100
    
    enrichment = event.get("enrichment") or {}
    home_form_str = _format_form(_pick_form(enrichment, "home"))
    away_form_str = _format_form(_pick_form(enrichment, "away"))
    
    skip_reason = event.get("recent_form_skip_reason", "")
    
    return f'''
    <div style="background: #ffffff; border-radius: 10px; padding: 12px 14px; margin: 8px 0; box-shadow: 0 1px 4px rgba(0,0,0,0.05); opacity: 0.85; border-left: 3px solid #bdbdbd;">
        <div style="display: flex; justify-content: space-between; align-items: center;">
            <div style="flex: 1;">
                <div style="font-size: 10px; color: #999;">#{index} | {league}</div>
                <div style="font-size: 14px; font-weight: 600; color: #555;">{home} vs {away}</div>
                <div style="font-size: 11px; color: #777; margin-top: 4px;">
                    <span style="color: #333;">{home}:</span> {home_form_str}
                </div>
                <div style="font-size: 11px; color: #777;">
                    <span style="color: #333;">{away}:</span> {away_form_str}
                </div>
            </div>
            <div style="text-align: right; min-width: 90px;">
                <div style="font-size: 11px; color: #666;">{_outcome_label(outcome)}</div>
                <div style="font-size: 14px; font-weight: 700; color: #555;">{current_odds:.2f} <span style="font-size: 10px; color: #999;">↓{drop_pct:.0f}%</span></div>
                <div style="font-size: 9px; color: #aaa; margin-top: 2px;">{skip_reason}</div>
            </div>
        </div>
    </div>
    '''


# Powody odsiewu z pipeline'u (``is_qualifying_row``) po polsku. Bez tego w
# mailu widniałyby surowe klucze typu ``odds_out_of_range``.
_SKIP_REASON_LABELS = {
    "odds_out_of_range": "kurs poza zakresem",
    "missing_current_odds": "brak kursu",
    "unsupported_sport": "sport bez analizy",
    "missing_teams": "brak drużyn",
    "unknown": "—",
}


# Jednoznakowe znaczniki do tabeli — rozwinięte w legendzie pod nią. Pełne
# opisy powtórzone w kilkuset wierszach kosztowały kilkadziesiąt kilobajtów.
_SKIP_REASON_SHORT = {
    "odds_out_of_range": "kurs",
    "missing_current_odds": "brak",
    "unsupported_sport": "sport",
    "missing_teams": "druż.",
    "unknown": "×",
}


def _skip_reason_label(event: Dict[str, Any]) -> str:
    """Czytelny status wiersza: okazja albo powód pominięcia."""
    if event.get("qualifies"):
        return "okazja"
    reason = str(event.get("skip_reason") or "unknown").strip()
    return _SKIP_REASON_LABELS.get(reason, reason.replace("_", " "))


def _day_heading(day_label: str, count: int) -> str:
    """Nagłówek grupy dnia wstawiany między karty meczów."""
    return (
        f'<div style="background:linear-gradient(135deg,#1565c0,#1976d2);'
        f'border-radius:8px;padding:8px 14px;margin:18px 0 10px;color:#fff;'
        f'font-size:13px;font-weight:700;">📅 {day_label} — {count} '
        f'{"mecz" if count == 1 else "meczów"}</div>'
    )


def _odds_change_cell(event: Dict[str, Any]) -> str:
    """Komórka ``<td>`` ze zmianą kursu od poprzedniej analizy.

    ``drop_pct`` z OddsSafari mierzy spadek od kursu otwarcia i nie mówi, co
    stało się od ostatniego runu — kurs mógł spaść wczoraj i od tamtej pory
    odbić. To pokazuje właśnie ten ruch.

    Uwaga na kierunek: dalszy **spadek** kursu jest sygnałem pozytywnym (rynek
    mocniej wierzy w ten wynik), więc jest zielony; **wzrost** oznacza, że kurs
    się cofa.

    Kolor niesie klasa samej komórki, bez zagnieżdżonego ``<span>`` — przy
    kilkuset wierszach ten jeden dodatkowy tag kosztował ponad 10 KB, czyli
    realne miejsce dla kolejnych meczów przed limitem obcięcia Gmaila.
    """
    change = event.get("odds_change")
    if not isinstance(change, dict):
        return '<td class="sc cn">nowy</td>'

    direction = str(change.get("direction") or "").lower()
    pct = abs(_safe_float(change.get("change_pct")))

    if direction == "down":
        return f'<td class="sc cd">↓{pct:.1f}%</td>'
    if direction == "up":
        return f'<td class="sc cu">↑{pct:.1f}%</td>'
    return '<td class="sc cf">=</td>'


def _odds_change_note(event: Dict[str, Any]) -> str:
    """Opis słowny zmiany do kart okazji, np. ``2.30 → 1.84 (↓20% od 15:01)``."""
    change = event.get("odds_change")
    if not isinstance(change, dict):
        return ""
    prev = _safe_float(change.get("prev_odds"))
    cur = _safe_float(change.get("current_odds"))
    pct = _safe_float(change.get("change_pct"))
    direction = str(change.get("direction") or "").lower()
    if prev <= 0 or cur <= 0:
        return ""

    seen = str(change.get("prev_seen_at") or "")
    when = ""
    m = re.search(r"T(\d{2}:\d{2})", seen)
    if m:
        when = f" o {m.group(1)}"
    date_m = re.match(r"(\d{4})-(\d{2})-(\d{2})", seen)
    if date_m and when:
        when = f" {date_m.group(3)}/{date_m.group(2)}{when}"

    if direction == "flat":
        return f"kurs bez zmian od poprzedniej analizy{when} ({cur:.2f})"
    arrow = "↓" if direction == "down" else "↑"
    word = "spadł" if direction == "down" else "wzrósł"
    return (
        f"od poprzedniej analizy{when} kurs {word}: "
        f"{prev:.2f} → {cur:.2f} ({arrow}{abs(pct):.1f}%)"
    )


def _build_scanned_rows(
    events: List[Dict[str, Any]], report_date: str = ""
) -> str:
    """Zbuduj wiersze tabeli ze wszystkimi przeskanowanymi meczami.

    Świadomie bardzo oszczędny HTML: przy kilkuset meczach pełne karty
    przekroczyłyby limit, po którym Gmail obcina wiadomość i ukrywa treść pod
    "pokaż całą wiadomość".
    """
    rows_html = ""
    for event in events:
        # Sama godzina: dzień niesie nagłówek grupy nad tabelą. Gdy godziny
        # brakuje, wracamy do pełnej etykiety, żeby wiersz nie był bezczasowy.
        time_tuple = _event_time_tuple(event)
        time_part = (
            f"{time_tuple[0]:02d}:{time_tuple[1]:02d}" if time_tuple
            else _event_when_label(event, report_date)
        )
        home = event.get("home_team") or "?"
        away = event.get("away_team") or "?"
        league = event.get("league") or ""
        outcome = event.get("dropped_outcome") or event.get("outcome") or ""
        current_odds = _safe_float(event.get("current_odds"))
        open_odds = _safe_float(event.get("open_odds"))
        drop_pct = _safe_float(event.get("drop_pct"))
        if drop_pct == 0 and open_odds > 0 and current_odds > 0:
            drop_pct = ((open_odds - current_odds) / open_odds) * 100

        qualifies = bool(event.get("qualifies"))

        odds_cell = f"{current_odds:.2f}" if current_odds > 0 else "—"
        drop_cell = f"↓{drop_pct:.0f}%" if drop_pct > 0 else ""
        side = f" {outcome}" if outcome else ""

        # Budżet bajtowy: Gmail ucina wiadomość ~102 KB, a przy 500+ meczach
        # każdy zbędny bajt w wierszu odbiera miejsce kolejnym meczom. Dlatego
        # pola, które nic nie wnoszą, są pomijane:
        #  * data — stoi w nagłówku dnia bezpośrednio nad tabelą, w wierszu
        #    zostaje sama godzina,
        #  * liga i znacznik statusu — tylko przy okazjach; dla odrzuconych
        #    wystarczy szare tło, którego znaczenie wyjaśnia legenda.
        if qualifies:
            league_short = league if len(league) <= 24 else league[:23].rstrip() + "…"
            extra = f'<div class="sl">{league_short}</div>' if league_short else ""
            status_cell = '<td class="st">✔</td>'
        else:
            extra = ""
            status_cell = ""

        row_class = "sq" if qualifies else "sn"
        rows_html += (
            f'<tr class="{row_class}">'
            f'<td class="sw">{time_part}</td>'
            f'<td class="sm">{home} - {away}{extra}</td>'
            f'<td class="so">{odds_cell}{side} {drop_cell}</td>'
            f'{_odds_change_cell(event)}'
            f'{status_cell}'
            f'</tr>'
        )
    return rows_html


# Styl sekcji z pełną listą. Trzymany raz w <head>, nie w każdej komórce.
_SCANNED_STYLES = """
    .sq td { background: #f1f8e9; }
    .sn td { background: #ffffff; }
    .sq td, .sn td { padding: 5px 6px; border-bottom: 1px solid #eee;
                     font-size: 11px; vertical-align: top; }
    .sw { white-space: nowrap; font-weight: 600; color: #333; }
    .sm { color: #222; }
    .sl { font-size: 9px; color: #999; }
    .so { text-align: right; white-space: nowrap; color: #555; font-size: 10px; }
    .st { text-align: right; white-space: nowrap; font-size: 9px; color: #2e7d32;
          font-weight: 700; }
    .sc { text-align: right; white-space: nowrap; font-size: 9px; }
    .cd { color: #2e7d32; font-weight: 700; }
    .cu { color: #c62828; font-weight: 700; }
    .cf { color: #bbb; }
    .cn { color: #1976d2; }
    .sday { font-size: 12px; font-weight: 700; color: #37474f; background: #eceff1;
            padding: 6px 10px; border-radius: 6px; margin: 12px 0 4px; }
    .cl { font-size: 11px; color: #444; padding: 3px 6px;
          border-bottom: 1px solid #f2f2f2; }
    .cl i { color: #777; font-style: normal; }
    .cl b { color: #222; }
"""

# Ile bajtów wolno zająć sekcji z pełną listą. Gmail obcina wiadomość około
# 102 KB; resztę budżetu zostawiamy nagłówkowi, legendzie i marginesowi na
# różnice między klientami pocztowymi.
SCANNED_SECTION_BUDGET_B = 78 * 1024


def _build_compact_line(event: Dict[str, Any], report_date: str = "") -> str:
    """Jedna linia dla meczu, który nie przeszedł filtra kursów.

    Wiersz tabeli kosztuje ~145 bajtów, z czego dwie trzecie to same tagi
    ``<td>``. Przy 500+ meczach to przesądza o tym, czy lista zmieści się pod
    limitem obcięcia Gmaila, dlatego odrzucone mecze dostają zwykłą linię —
    kolumny i tak niosły tu mniej niż zajmowały.
    """
    time_tuple = _event_time_tuple(event)
    time_part = (
        f"{time_tuple[0]:02d}:{time_tuple[1]:02d}" if time_tuple
        else _event_when_label(event, report_date)
    )
    home = event.get("home_team") or "?"
    away = event.get("away_team") or "?"
    current_odds = _safe_float(event.get("current_odds"))
    drop_pct = _safe_float(event.get("drop_pct"))
    outcome = event.get("dropped_outcome") or event.get("outcome") or ""

    odds_txt = f"{current_odds:.2f}" if current_odds > 0 else "—"
    drop_txt = f" ↓{drop_pct:.0f}%" if drop_pct > 0 else ""

    change = event.get("odds_change")
    move = ""
    if isinstance(change, dict):
        direction = str(change.get("direction") or "").lower()
        pct = abs(_safe_float(change.get("change_pct")))
        if direction == "down":
            move = f' <b class="cd">↓{pct:.1f}%</b>'
        elif direction == "up":
            move = f' <b class="cu">↑{pct:.1f}%</b>'
    else:
        move = ' <b class="cn">nowy</b>'

    return (
        f'<div class="cl"><b>{time_part}</b> {home} - {away} '
        f'<i>{odds_txt} {outcome}{drop_txt}</i>{move}</div>'
    )


def _build_scanned_section(
    events: List[Dict[str, Any]], report_date: str = ""
) -> str:
    """Sekcja "wszystkie przeskanowane mecze", pogrupowana po dniu."""
    if not events:
        return ""

    events_sorted = sorted(events, key=lambda e: _event_sort_key(e, report_date))
    qualified_n = sum(1 for e in events_sorted if e.get("qualifies"))

    # Twardy budżet bajtowy. Liczba meczów jest zmienna (widziano 336, potem
    # 615), więc bez tego lista raz się mieści, a raz przepada w obcięciu
    # Gmaila. Gdy budżet się kończy, mówimy to wprost zamiast dać się uciąć
    # w losowym miejscu.
    budget = SCANNED_SECTION_BUDGET_B
    used = 0
    omitted = 0

    tables = ""
    for day_label, day_events in _group_events_by_day(events_sorted, report_date):
        header = f'<div class="sday">📅 {day_label} — {len(day_events)}</div>'
        # Okazje zostają w tabeli — jest ich mało i zasługują na czytelne
        # kolumny; reszta idzie kompaktowymi liniami.
        day_qualified = [e for e in day_events if e.get("qualifies")]
        day_rest = [e for e in day_events if not e.get("qualifies")]

        chunk = header
        if day_qualified:
            chunk += (
                f'<table style="width:100%;border-collapse:collapse;">'
                f'{_build_scanned_rows(day_qualified, report_date)}'
                f'</table>'
            )
        for event in day_rest:
            line = _build_compact_line(event, report_date)
            if used + len(chunk.encode("utf-8")) + len(line.encode("utf-8")) > budget:
                omitted += 1
                continue
            chunk += line

        chunk_size = len(chunk.encode("utf-8"))
        if used + chunk_size > budget:
            omitted += len(day_rest)
            continue
        tables += chunk
        used += chunk_size

    if omitted:
        tables += (
            f'<div style="font-size:11px;color:#e65100;padding:8px 4px;">'
            f'… pozostałe {omitted} meczów pominięto, żeby wiadomość nie '
            f'przekroczyła limitu, po którym Gmail ją obcina. Pełna lista jest '
            f'w załączanym do runu pliku JSON.</div>'
        )

    return f'''
        <div style="margin-top:24px;">
            <div style="background:#ffffff;border-radius:10px;padding:12px 16px;margin-bottom:4px;">
                <div style="font-size:14px;font-weight:700;color:#37474f;">
                    📋 Wszystkie przeskanowane mecze ({len(events_sorted)})
                </div>
                <div style="font-size:11px;color:#888;margin-top:4px;">
                    Pełna lista z OddsSafari — data i godzina każdego meczu.
                    Zielone wiersze ({qualified_n}) to okazje w zakresie kursów,
                    opisane szczegółowo w kartach poniżej.
                </div>
                <div style="font-size:10px;color:#aaa;margin-top:4px;">
                    Kolumny: godzina (dzień w nagłówku powyżej) · mecz ·
                    kurs z typem i spadkiem od otwarcia · zmiana od poprzedniej
                    analizy · <strong style="color:#2e7d32;">✔</strong> = okazja.
                    Wiersze na białym tle nie przeszły filtra kursów.
                </div>
                <div style="font-size:10px;color:#aaa;margin-top:3px;">
                    Zmiana od <em>poprzedniej analizy</em> (nie od otwarcia):
                    <span class="cd">↓</span> kurs dalej spada
                    (sygnał się umacnia) ·
                    <span class="cu">↑</span> kurs odbił ·
                    <span class="cf">=</span> bez zmian ·
                    <span class="cn">nowy</span> pierwszy raz widziany
                </div>
            </div>
            <div style="background:#ffffff;border-radius:10px;padding:8px 12px;">
                {tables}
            </div>
        </div>
    '''


def build_dropping_odds_email_html(
    events: List[Dict[str, Any]],
    meta: Dict[str, Any],
    date: str,
    sport: Optional[str] = None,
    skipped_events: Optional[List[Dict[str, Any]]] = None,
    total_events: Optional[int] = None,
    scanned_events: Optional[List[Dict[str, Any]]] = None,
) -> str:
    """Build the full HTML email body."""
    
    skipped_events = skipped_events or []
    if total_events is None:
        total_events = (
            len(scanned_events) if scanned_events
            else meta.get("totals", {}).get("events", len(events))
        )
    qualified_count = len(events)
    skipped_count = len(skipped_events)
    min_odds = meta.get("filter", {}).get("min_odds", 1.35)
    max_odds = meta.get("filter", {}).get("max_odds", 2.20)
    
    sport_emoji = {
        "football": "⚽", "basketball": "🏀", "tennis": "🎾",
        "hockey": "🏒", "handball": "🤾", "volleyball": "🏐",
        "baseball": "⚾", "rugby": "🏉", "esports": "🎮",
    }
    sport_label = ""
    if sport:
        emoji = sport_emoji.get(sport.lower(), "🏆")
        sport_label = f" {emoji} {sport.upper()}"
    
    # Chronologicznie: dzień, potem godzina. Sortowanie po spadku mieszało
    # mecze z różnych dni i godzin, co przy zdarzeniach przechodzących przez
    # północ (np. 02:00 następnego dnia) łatwo prowadziło do pomyłek przy
    # czytaniu listy.
    events_sorted = sorted(events, key=lambda e: _event_sort_key(e, date))
    skipped_sorted = sorted(skipped_events, key=lambda e: _event_sort_key(e, date))
    
    # Build qualifying match cards with the MAIN pipeline's renderer, so every
    # event carries the same information as in the scraper mail. Falls back to
    # the local card only if that import fails, so a broken import degrades to
    # the old look instead of an empty mail.
    # Karty pokazują wyłącznie godzinę meczu, więc dzień niesie nagłówek grupy.
    # Bez tego mecze z kilku dni (OddsSafari podaje też jutrzejsze) wyglądały
    # identycznie i nie dało się ich rozróżnić.
    day_groups = _group_events_by_day(events_sorted, date)

    cards_html = ""
    if events_sorted:
        try:
            from email_notifier import create_html_email

            for day_label, day_events in day_groups:
                rows = [event_to_match_row(e) for e in day_events]
                group_cards = create_html_email(rows, date, sort_by='none',
                                                include_sorted_odds=False,
                                                cards_only=True)
                cards_html += _day_heading(day_label, len(day_events)) + group_cards
        except Exception as e:
            print(f"   ⚠️ Główny renderer niedostępny ({e}) — używam lokalnych kart")
            cards_html = ""
            index = 1
            for day_label, day_events in day_groups:
                cards_html += _day_heading(day_label, len(day_events))
                for event in day_events:
                    cards_html += _build_match_card(event, index)
                    index += 1
    
    # If empty, show a friendly placeholder. Rozróżniamy dwa różne "pusto":
    # brak jakichkolwiek meczów vs. mecze były, ale żaden nie wpadł w zakres
    # kursów — wcześniej oba pokazywały ten sam, mylący komunikat.
    if not events_sorted:
        if scanned_events:
            cards_html = f'''
        <div style="background: #fff3e0; border-radius: 12px; padding: 24px; text-align: center; margin: 16px 0;">
            <div style="font-size: 40px; margin-bottom: 12px;">🔍</div>
            <div style="font-size: 16px; font-weight: 700; color: #e65100;">Brak okazji w zakresie kursów</div>
            <div style="font-size: 12px; color: #888; margin-top: 8px;">
                Zeskanowano {len(scanned_events)} meczów, ale żaden nie mieści się
                w zakresie {min_odds}-{max_odds}. Pełna lista z datą i godziną
                każdego meczu znajduje się powyżej.
            </div>
        </div>
        '''
        else:
            cards_html = '''
        <div style="background: #fff3e0; border-radius: 12px; padding: 24px; text-align: center; margin: 16px 0;">
            <div style="font-size: 40px; margin-bottom: 12px;">😴</div>
            <div style="font-size: 16px; font-weight: 700; color: #e65100;">Brak zdarzeń w tym sporcie dziś</div>
            <div style="font-size: 12px; color: #888; margin-top: 8px;">
                Pipeline przeszedł poprawnie, ale OddsSafari nie wystawiło dziś
                żadnego spadku kursu dla tego sportu (poza sezonem lub brak meczów).
            </div>
        </div>
        '''
    
    # Build skipped section (matches that were qualified by the OddsSafari
    # filter but rejected by the recent-form filter — still useful to see)
    skipped_html = ""
    if skipped_sorted:
        skipped_cards = ""
        for i, event in enumerate(skipped_sorted, 1):
            skipped_cards += _build_skipped_card(event, i)
        skipped_html = f'''
        <div style="margin-top: 24px;">
            <div style="background: #fafafa; border-radius: 10px; padding: 12px 16px; margin-bottom: 12px;">
                <div style="font-size: 14px; font-weight: 700; color: #555;">
                    ⏭️ Odrzucone przez filtr formy ({len(skipped_sorted)})
                </div>
                <div style="font-size: 11px; color: #888; margin-top: 4px;">
                    Te mecze przeszły zakres kursów, ale focus drużyna nie wygrała żadnego z ostatnich 3 meczów.
                </div>
            </div>
            {skipped_cards}
        </div>
        '''
    
    # Pełna lista wszystkiego, co scraper zobaczył — łącznie z meczami poza
    # zakresem kursów, których karty się nie budują.
    scanned_html = _build_scanned_section(scanned_events or [], date)

    # Kafelek z ruchem kursów od poprzedniego runu. Pokazujemy go tylko, gdy
    # historia w ogóle działa — inaczej sugerowałby, że nic się nie zmieniło.
    change_counts = meta.get("odds_change_counts") or {}
    change_tile = ""
    if change_counts:
        moved_down = int(change_counts.get("down") or 0)
        moved_up = int(change_counts.get("up") or 0)
        change_tile = f'''
                <div style="background: rgba(255,255,255,0.15); padding: 8px 14px; border-radius: 8px;">
                    <div style="font-size: 22px; font-weight: 700;">
                        <span style="color:#a5d6a7;">↓{moved_down}</span>
                        <span style="color:#ef9a9a; margin-left:6px;">↑{moved_up}</span>
                    </div>
                    <div style="font-size: 10px; color: rgba(255,255,255,0.7);">Ruch od ost. analizy</div>
                </div>'''

    now = datetime.now(WARSAW_TZ).strftime("%H:%M")
    
    html = f'''<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <style>{_SCANNED_STYLES}</style>
</head>
<body style="margin: 0; padding: 0; background: #f0f2f5; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;">
    <div style="max-width: 640px; margin: 0 auto; padding: 20px;">
        <!-- Header -->
        <div style="background: linear-gradient(135deg, #0d47a1 0%, #1565c0 50%, #1976d2 100%); border-radius: 16px; padding: 24px; margin-bottom: 20px; text-align: center; color: white;">
            <div style="font-size: 28px; font-weight: 800; margin-bottom: 8px;">📉 Dropping Odds{sport_label}</div>
            <div style="font-size: 14px; color: rgba(255,255,255,0.85);">{date} | Wygenerowano o {now}</div>
            <div style="margin-top: 12px; display: flex; justify-content: center; gap: 12px; flex-wrap: wrap;">
                <div style="background: rgba(255,255,255,0.15); padding: 8px 14px; border-radius: 8px;">
                    <div style="font-size: 22px; font-weight: 700;">{qualified_count}</div>
                    <div style="font-size: 10px; color: rgba(255,255,255,0.7);">Okazje</div>
                </div>
                <div style="background: rgba(255,255,255,0.15); padding: 8px 14px; border-radius: 8px;">
                    <div style="font-size: 22px; font-weight: 700;">{skipped_count}</div>
                    <div style="font-size: 10px; color: rgba(255,255,255,0.7);">Odrzucone (forma)</div>
                </div>
                <div style="background: rgba(255,255,255,0.15); padding: 8px 14px; border-radius: 8px;">
                    <div style="font-size: 22px; font-weight: 700;">{total_events}</div>
                    <div style="font-size: 10px; color: rgba(255,255,255,0.7);">Wszystkich</div>
                </div>
                <div style="background: rgba(255,255,255,0.15); padding: 8px 14px; border-radius: 8px;">
                    <div style="font-size: 22px; font-weight: 700;">{min_odds}-{max_odds}</div>
                    <div style="font-size: 10px; color: rgba(255,255,255,0.7);">Zakres</div>
                </div>
                {change_tile}
            </div>
        </div>
        
        <!-- Legend -->
        <div style="background: #ffffff; border-radius: 10px; padding: 12px 16px; margin-bottom: 16px; font-size: 11px; color: #666;">
            <strong>Legenda:</strong> 
            ↓% = spadek kursu od otwarcia | 
            W✅ = wygrana | D🟡 = remis | L❌ = przegrana |
            Sortowanie: chronologicznie (dzień, godzina) |
            📅 = nagłówek dnia | poniżej pełna lista wszystkich zeskanowanych
            meczów z datą i godziną, a pod nią szczegółowe karty okazji
        </div>
        
        <!-- All scanned matches: first, because the detailed cards below are
             heavy enough that Gmail may clip the tail of the message. -->
        {scanned_html}

        <!-- Match cards -->
        {cards_html}
        
        <!-- Skipped events -->
        {skipped_html}
        
        <!-- Footer -->
        <div style="text-align: center; padding: 20px; color: #999; font-size: 11px;">
            OddsSafari Dropping Odds Pipeline | Automatyczny email z GitHub Actions
        </div>
    </div>
</body>
</html>'''
    
    return html


# ---------------------------------------------------------------------------
# Email sending
# ---------------------------------------------------------------------------

SMTP_CONFIG = {
    "gmail": {"server": "smtp.gmail.com", "port": 587, "use_tls": True},
    "outlook": {"server": "smtp-mail.outlook.com", "port": 587, "use_tls": True},
    "yahoo": {"server": "smtp.mail.yahoo.com", "port": 587, "use_tls": True},
}


def send_dropping_odds_email(
    json_path: str,
    to_email: str,
    from_email: str,
    password: str,
    provider: str = "gmail",
    run_scoring: bool = True,
    sport: Optional[str] = None,
    send_empty: bool = True,
    min_recent_wins: int = 0,
    recent_window: int = 3,
    include_scanned_list: bool = True,
) -> bool:
    """Load the pipeline JSON output and send the dropping odds email.

    With *include_scanned_list* (default) the mail ends with a compact table of
    **every** scanned fixture and its date and time, not just the ones inside
    the qualifying odds range.

    Returns True on success, False on failure.
    """
    if not os.path.isfile(json_path):
        print(f"❌ Plik nie istnieje: {json_path}")
        # Not an error: per-sport job may have produced no JSON simply
        # because there were no rows in OddsSafari for that sport.
        return True
    
    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    
    meta = data.get("meta", {})
    qualified_raw = data.get("qualified", [])
    all_events = data.get("events", [])
    
    # Apply additional dropping-odds-specific qualification:
    # the focused team (the one whose price dropped) must have at least
    # `min_recent_wins` wins in their last `recent_window` form matches.
    # Otherwise we still keep the event in the email but mark it as skipped.
    qualified: List[Dict[str, Any]] = []
    skipped_no_recent_win: List[Dict[str, Any]] = []

    if min_recent_wins <= 0:
        # Form filter disabled: the report is meant to show every event, with
        # its form and scoring, and let the reader judge.
        qualified = list(qualified_raw)
        print(f"📊 Filtr formy: wyłączony — pokazuję wszystkie {len(qualified)} zdarzeń")
    else:
        for event in qualified_raw:
            passes, reason = _passes_recent_form_filter(event, min_recent_wins, recent_window)
            if passes:
                qualified.append(event)
            else:
                event["recent_form_skip_reason"] = reason
                skipped_no_recent_win.append(event)

        print(f"📊 Wynik filtru formy ({min_recent_wins}+ W w ostatnich {recent_window}):")
        print(f"   ✅ Przechodzą: {len(qualified)}")
        print(f"   ⏭️  Odrzucone (brak ostatniej wygranej): {len(skipped_no_recent_win)}")
    
    if not qualified and not skipped_no_recent_win:
        print("⚠️ Brak kwalifikujących się meczów dla tego sportu/dnia")
        if not send_empty:
            print("ℹ️  Pomijam wysyłkę email (--no-send-empty)")
            return True  # not an error, just nothing to send
        print("📧 Wysyłam pusty email statusowy...")
    
    # Run scoring engine on enriched events
    if run_scoring and qualified:
        scored_count = 0
        for event in qualified:
            if event.get("enrichment"):
                scoring_result = _run_scoring_engine(event)
                if scoring_result:
                    event["scoring"] = scoring_result
                    scored_count += 1
        print(f"   🧠 Scoring engine: {scored_count}/{len(qualified)} meczów ocenionych")
    
    # Build email
    date = meta.get("target_date", datetime.now(WARSAW_TZ).strftime("%Y-%m-%d"))
    html = build_dropping_odds_email_html(
        qualified, meta, date, sport=sport,
        skipped_events=skipped_no_recent_win,
        total_events=len(all_events),
        # Wszystko, co scraper zobaczył — nie tylko wiersze w zakresie kursów.
        scanned_events=all_events if include_scanned_list else None,
    )
    
    sport_label = f" [{sport.upper()}]" if sport else ""
    min_odds = meta.get("filter", {}).get("min_odds", 1.35)
    max_odds = meta.get("filter", {}).get("max_odds", 2.20)
    if qualified:
        subject = (
            f"📉 Dropping Odds{sport_label} — {date} | {len(qualified)} okazji "
            f"z {len(all_events)} meczów ({min_odds}-{max_odds})"
        )
    else:
        subject = (
            f"📉 Dropping Odds{sport_label} — {date} | brak okazji "
            f"({len(all_events)} meczów zeskanowanych)"
        )
    
    # Send
    smtp_cfg = SMTP_CONFIG.get(provider, SMTP_CONFIG["gmail"])
    
    recipients = [a.strip() for a in str(to_email or "").split(",") if a.strip()]
    if not recipients:
        print("❌ Brak poprawnych adresów odbiorców email")
        return False

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = from_email
    msg["To"] = ", ".join(recipients)
    msg.attach(MIMEText(html, "html", "utf-8"))
    
    try:
        server = smtplib.SMTP(smtp_cfg["server"], smtp_cfg["port"])
        server.ehlo()
        if smtp_cfg.get("use_tls"):
            server.starttls()
            server.ehlo()
        server.login(from_email, password)
        server.sendmail(from_email, recipients, msg.as_string())
        server.quit()
        print(f"✅ Email wysłany do {', '.join(recipients)}")
        print(f"   Temat: {subject}")
        return True
    except Exception as e:
        print(f"❌ Błąd wysyłania email: {e}")
        return False


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    import argparse
    
    parser = argparse.ArgumentParser(description="Send Dropping Odds email notification")
    parser.add_argument("json_path", help="Path to oddssafari_dropping_*.json output")
    parser.add_argument("--to", required=True, help="Recipient email")
    parser.add_argument("--from-email", required=True, help="Sender email")
    parser.add_argument("--password", required=True, help="Email password / app password")
    parser.add_argument("--provider", default="gmail", choices=["gmail", "outlook", "yahoo"])
    parser.add_argument("--no-scoring", action="store_true", help="Skip scoring engine")
    parser.add_argument("--sport", default=None, help="Sport label for the email subject/header")
    parser.add_argument("--send-empty", dest="send_empty", action="store_true", default=True,
                        help="Send a status email even when there are no qualifying matches (default)")
    parser.add_argument("--no-send-empty", dest="send_empty", action="store_false",
                        help="Skip sending email when there are no qualifying matches")
    parser.add_argument("--min-recent-wins", type=int, default=0,
                        help="Min wins in the recent form window required for the "
                             "focus team. 0 (default) disables the filter so the "
                             "email lists every event.")
    parser.add_argument("--recent-window", type=int, default=3,
                        help="How many recent form matches to inspect for --min-recent-wins (default: 3).")
    parser.add_argument("--no-scanned-list", dest="include_scanned_list",
                        action="store_false", default=True,
                        help="Skip the closing table that lists every scanned "
                             "fixture with its date and time.")
    
    args = parser.parse_args()
    
    success = send_dropping_odds_email(
        json_path=args.json_path,
        to_email=args.to,
        from_email=args.from_email,
        password=args.password,
        provider=args.provider,
        run_scoring=not args.no_scoring,
        sport=args.sport,
        send_empty=args.send_empty,
        min_recent_wins=args.min_recent_wins,
        recent_window=args.recent_window,
        include_scanned_list=args.include_scanned_list,
    )
    
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
