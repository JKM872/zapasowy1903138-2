"""
Gemini AI Analyzer - Inteligentna analiza meczów
------------------------------------------------
Wykorzystuje Google Gemini API do głębokiej analizy meczów na podstawie:
- H2H (ostatnie 5 spotkań bezpośrednich)
- Forma drużyn (home/away)
- Forebet predictions (jeśli dostępne)
- Odds (kursy bukmacherskie)

Output: 
- gemini_prediction: krótka, zwięzła predykcja (1-2 zdania)
- gemini_confidence: 0-100% (pewność AI)
- gemini_reasoning: szczegółowe uzasadnienie (opcjonalne)

Wymagania:
- pip install google-generativeai
- Darmowy API key z: https://makersuite.google.com/app/apikey
- Limit: 60 requests/minute (wystarczające dla większości zastosowań)

Usage:
    from gemini_analyzer import analyze_match
    
    result = analyze_match(
        home_team="Resovia",
        away_team="BBTS Bielsko-Biała",
        h2h_data={"home_wins": 3, "away_wins": 1, "draws": 1},
        home_form="7/10",
        away_form="2/10",
        forebet_prediction="62% home win",
        home_odds=1.45,
        away_odds=2.80
    )
    
    print(result['prediction'])  # ⭐ HIGH: Dom wygrał 3/5 H2H...
    print(result['confidence'])  # 85
"""

import os
import time
from typing import Dict, Optional, Any

try:
    import requests as _requests
    GEMINI_AVAILABLE = True
except ImportError:
    _requests = None
    GEMINI_AVAILABLE = False
    print("⚠️ requests not installed. Gemini REST disabled.")


# ============================================
# KONFIGURACJA
# ============================================

# API Key (pobierz z: https://makersuite.google.com/app/apikey)
# Można też ustawić jako zmienną środowiskową: GEMINI_API_KEY / GEMINI_API_KEYS
try:
    from gemini_config import GEMINI_API_KEY
except ImportError:
    GEMINI_API_KEY = os.getenv('GEMINI_API_KEY', None)

# Model - Gemini 4 Hydrogen / Neon / Carbon / 3.x Flash / Gemma 4 (free tier)
GEMINI_MODEL = "gemini-4-hydrogen"

# v9.0 — pełny łańcuch darmowych modeli Gemini 4 / 3.x / Gemma 4 / 2.5 próbowanych
# przez REST API z rotacją WSZYSTKICH kluczy (bez przestarzałego google-generativeai).
# Override przez env var: GEMINI_MODEL_CHAIN=model1,model2,...
_GEMINI_MODEL_CHAIN_DEFAULT = [
    "gemini-4-hydrogen",
    "gemini-4-neon",
    "gemini-4-carbon",
    "gemini-3.8-flash",
    "gemini-3.7-flash",
    "gemini-3.6-flash",
    "gemini-3.5-flash",
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemma-4-31b-it",
    "gemma-4-26b-a4b-it",
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
]
GEMINI_MODEL_CHAIN = [
    m.strip().removeprefix('models/') for m in (
        os.getenv('GEMINI_MODEL_CHAIN', '').strip()
        or ','.join(_GEMINI_MODEL_CHAIN_DEFAULT)
    ).split(',') if m.strip()
]
_GEMINI_ACTIVE_MODEL: Optional[str] = None
_GEMINI_COOLDOWNS: Dict[tuple, float] = {}
_GEMINI_KEY_CURSOR = 0


def reset_gemini_cooldowns() -> None:
    global _GEMINI_KEY_CURSOR, _GEMINI_ACTIVE_MODEL
    _GEMINI_COOLDOWNS.clear()
    _GEMINI_KEY_CURSOR = 0
    _GEMINI_ACTIVE_MODEL = None


def _resolve_gemini_keys() -> list:
    keys: list = []
    try:
        import groq_client
        for k in groq_client.gemini_keys():
            if k and k not in keys:
                keys.append(k)
    except Exception:
        pass
    if GEMINI_API_KEY and GEMINI_API_KEY not in keys:
        keys.insert(0, GEMINI_API_KEY)
    return keys


def _is_quota_or_rate_error(exc: BaseException) -> bool:
    msg = f"{type(exc).__name__}: {exc}".lower()
    return any(n in msg for n in (
        '429', 'resource_exhausted', 'quota', 'rate limit',
        'rate_limit', 'too many requests', 'overloaded',
    ))


def _is_model_unavailable_error(exc: BaseException) -> bool:
    msg = f"{type(exc).__name__}: {exc}".lower()
    return any(n in msg for n in (
        'model_not_found', 'model not found', 'decommissioned',
        'deprecated', 'does not exist', 'invalid model',
        'not_found_error', 'unsupported model', '404',
    ))


# Timeout i retry
REQUEST_TIMEOUT = 10  # sekundy
MAX_RETRIES = 2


# ============================================
# GŁÓWNA FUNKCJA ANALIZY
# ============================================

def analyze_match(
    home_team: str,
    away_team: str,
    sport: str = "volleyball",
    h2h_data: Optional[Dict[str, int]] = None,
    home_form: Optional[str] = None,
    away_form: Optional[str] = None,
    home_form_away: Optional[str] = None,
    away_form_away: Optional[str] = None,
    forebet_prediction: Optional[str] = None,
    home_odds: Optional[float] = None,
    away_odds: Optional[float] = None,
    draw_odds: Optional[float] = None,
    additional_info: Optional[str] = None
) -> Dict[str, Any]:
    """
    Analizuje mecz używając Gemini AI
    
    Args:
        home_team: Nazwa gospodarzy
        away_team: Nazwa gości
        sport: Sport (volleyball, football, etc.)
        h2h_data: {"home_wins": 3, "away_wins": 1, "draws": 1, "total": 5}
        home_form: Forma gospodarzy ogólna (np. "7/10")
        away_form: Forma gości ogólna (np. "4/10")
        home_form_away: Forma gospodarzy u siebie (np. "8/10")
        away_form_away: Forma gości na wyjeździe (np. "2/10")
        forebet_prediction: Predykcja z Forebet (np. "62% home win")
        home_odds: Kurs na gospodarzy (np. 1.45)
        away_odds: Kurs na gości (np. 2.80)
        draw_odds: Kurs na remis (jeśli dostępny)
        additional_info: Dodatkowe info (ligi, ostatnia data H2H, etc.)
    
    Returns:
        {
            'prediction': str,      # Krótka predykcja (1-2 zdania)
            'confidence': int,      # 0-100%
            'reasoning': str,       # Szczegółowe uzasadnienie
            'recommendation': str,  # HIGH/MEDIUM/LOW/SKIP
            'error': str            # Jeśli wystąpił błąd
        }
    """
    
    # Przygotuj prompt dla AI (wspólny dla wszystkich backendów)
    prompt = _build_analysis_prompt(
        home_team=home_team,
        away_team=away_team,
        sport=sport,
        h2h_data=h2h_data,
        home_form=home_form,
        away_form=away_form,
        home_form_away=home_form_away,
        away_form_away=away_form_away,
        forebet_prediction=forebet_prediction,
        home_odds=home_odds,
        away_odds=away_odds,
        draw_odds=draw_odds,
        additional_info=additional_info
    )

    # ------------------------------------------------------------------
    # Backend selection (multi-key Gemini REST -> multi-key Groq).
    # ------------------------------------------------------------------
    gemini_keys = _resolve_gemini_keys() if GEMINI_AVAILABLE else []
    gemini_usable = bool(GEMINI_AVAILABLE and _requests is not None and gemini_keys)

    if not gemini_usable:
        groq_result = _analyze_with_groq(prompt)
        if groq_result is not None:
            return groq_result
        return {
            'prediction': 'Brak dostępnego backendu AI',
            'confidence': 0,
            'reasoning': ('Gemini: brak requests lub klucza; Groq: brak GROQ_API_KEY '
                          'lub błąd API'),
            'recommendation': 'SKIP',
            'error': 'No AI backend available',
        }

    # v9.0 — rotacja po WSZYSTKICH kluczach × WSZYSTKICH darmowych modelach
    # Gemini 4 / 3.x / Gemma 4 / 2.5 z cooldownem per (key, model).
    global _GEMINI_ACTIVE_MODEL, _GEMINI_KEY_CURSOR
    chain = [m.removeprefix('models/') for m in GEMINI_MODEL_CHAIN]
    if _GEMINI_ACTIVE_MODEL and _GEMINI_ACTIVE_MODEL in chain:
        chain.remove(_GEMINI_ACTIVE_MODEL)
        chain.insert(0, _GEMINI_ACTIVE_MODEL)

    endpoint = 'https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent'
    order = [gemini_keys[(_GEMINI_KEY_CURSOR + i) % len(gemini_keys)] for i in range(len(gemini_keys))]
    now = time.time()
    last_err: Optional[str] = None

    for key in order:
        for model_name in chain:
            if _GEMINI_COOLDOWNS.get((key, model_name), 0) > now:
                continue
            try:
                resp = _requests.post(
                    endpoint.format(m=model_name),
                    headers={'x-goog-api-key': key},
                    json={
                        'contents': [{'parts': [{'text': prompt}]}],
                        'generationConfig': {'temperature': 0.2, 'maxOutputTokens': 700},
                    },
                    timeout=max(REQUEST_TIMEOUT, 20),
                )
            except Exception as e:
                last_err = f'{type(e).__name__}: {str(e)[:80]}'
                _GEMINI_COOLDOWNS[(key, model_name)] = now + 60
                continue

            if resp.status_code == 200:
                try:
                    parts = (resp.json().get('candidates') or [{}])[0].get('content', {}).get('parts') or []
                    text = ''.join(p.get('text', '') for p in parts).strip()
                except Exception as e:
                    last_err = f'parse:{type(e).__name__}'
                    continue
                if text:
                    result = _parse_gemini_response(text)
                    result['ai_provider'] = f'gemini:{model_name}'
                    result['error'] = None
                    _GEMINI_ACTIVE_MODEL = model_name
                    _GEMINI_KEY_CURSOR = gemini_keys.index(key)
                    if len(gemini_keys) > 1:
                        result['ai_key_index'] = _GEMINI_KEY_CURSOR + 1
                    return result
                last_err = 'empty_response'
                continue

            if resp.status_code in (429, 503):
                _GEMINI_COOLDOWNS[(key, model_name)] = now + (60 if resp.status_code == 503 else 600)
                last_err = f'HTTP {resp.status_code}'
                continue
            if resp.status_code in (400, 404):
                _GEMINI_COOLDOWNS[(key, model_name)] = now + 24 * 3600
                last_err = f'HTTP {resp.status_code}'
                continue
            last_err = f'HTTP {resp.status_code}'
            _GEMINI_COOLDOWNS[(key, model_name)] = now + 120

    # Gemini chain exhausted — fall back to Groq before giving up.
    print(f"   ↻ Gemini wyczerpany ({len(gemini_keys)} kluczy × {len(chain)} modeli) — przechodzę na Groq")
    groq_result = _analyze_with_groq(prompt)
    if groq_result is not None:
        return groq_result

    return {
        'prediction': f'Błąd API (po {len(chain)} modelach)',
        'confidence': 0,
        'reasoning': str(last_err) if last_err else 'unknown',
        'recommendation': 'SKIP',
        'error': f'API error: {last_err or "?"}'
    }


_GROQ_WARNED: set = set()


def _warn_groq_unavailable(reason: str) -> None:
    """Say once per reason why the AI fallback is not answering.

    Per-match logging would bury the run in identical lines; saying nothing at
    all is how a dead AI backend went unnoticed across 1000 settled matches.
    """
    if reason in _GROQ_WARNED:
        return
    _GROQ_WARNED.add(reason)
    print(f"   ⚠️ Groq niedostępny: {reason} — analiza AI wyłączona")


def _analyze_with_groq(prompt: str) -> Optional[Dict[str, Any]]:
    """Run the analysis prompt through Groq. Returns None when unavailable.

    Uses the same prompt and the same response parser as Gemini, so the output
    shape (prediction/confidence/reasoning/recommendation) is identical and
    downstream consumers need no changes. ``ai_provider`` records which backend
    actually answered.
    """
    try:
        import groq_client
        import requests
    except ImportError as e:
        _warn_groq_unavailable(f'brak modułu ({e})')
        return None

    if not groq_client.api_key():
        # Silence here is what hid the outage: with Gemini's quota gone and no
        # Groq key, every match recorded 'Błąd API' and nothing said why. In CI
        # this is the difference between a five-second fix and a week of
        # AI-free predictions.
        _warn_groq_unavailable('GROQ_API_KEY nie ustawiony')
        return None

    # Delegujemy do groq_client.chat(), bo ono rotuje PO WSZYSTKICH kluczach i
    # PO WSZYSTKICH modelach. Poprzednia wersja miała własną pętlę na JEDNYM
    # kluczu (api_key()) i JEDNYM modelu (resolve_model()) — dlatego w runie
    # z 13.09 każdy mecz kończył się „Groq API 429" i „AI: SKIP (0%)", mimo że
    # pozostałe modele miały zapas. Dodanie kolejnych kluczy nic by tu nie
    # dało, bo ta ścieżka i tak brała tylko pierwszy.
    #
    # Prompt, parser i kształt wyniku bez zmian — różni się tylko sposób
    # wykonania zapytania.
    meta: Dict[str, Any] = {}
    text = groq_client.chat(
        prompt,
        max_tokens=700,
        temperature=0.2,
        meta=meta,
    )
    if not text:
        return None

    result = _parse_gemini_response(text)
    model_used = meta.get('model') or 'nieznany'
    result['ai_provider'] = f'groq:{model_used}'
    if meta.get('key_count', 1) > 1:
        result['ai_key_index'] = meta.get('key_index')
    return result


# ============================================
# HELPER FUNCTIONS
# ============================================

def _build_analysis_prompt(
    home_team: str,
    away_team: str,
    sport: str,
    h2h_data: Optional[Dict[str, int]],
    home_form: Optional[str],
    away_form: Optional[str],
    home_form_away: Optional[str],
    away_form_away: Optional[str],
    forebet_prediction: Optional[str],
    home_odds: Optional[float],
    away_odds: Optional[float],
    draw_odds: Optional[float],
    additional_info: Optional[str]
) -> str:
    """Build an Ultra PRO analysis prompt for Gemini API (English output)."""

    prompt = f"""You are a professional sports analyst with deep expertise in {sport}.
Provide a comprehensive, data-driven analysis of the upcoming match.

## MATCH
{home_team} (home) vs {away_team} (away)
Sport: {sport}

## DATA
"""

    # H2H
    if h2h_data:
        total_h2h = h2h_data.get('total', 5)
        hw = h2h_data.get('home_wins', 0)
        aw = h2h_data.get('away_wins', 0)
        dr = h2h_data.get('draws', 0)
        prompt += f"\n### Head-to-Head (last {total_h2h} meetings)\n"
        prompt += f"- {home_team} wins: {hw}\n"
        prompt += f"- {away_team} wins: {aw}\n"
        if dr:
            prompt += f"- Draws: {dr}\n"
        if total_h2h > 0:
            wr = hw / total_h2h * 100
            prompt += f"- Home H2H win rate: {wr:.0f}%\n"

    # Overall form
    if home_form or away_form:
        prompt += "\n### Recent Form (overall)\n"
        if home_form:
            prompt += f"- {home_team}: {home_form}\n"
        if away_form:
            prompt += f"- {away_team}: {away_form}\n"

    # Venue-specific form
    if home_form_away or away_form_away:
        prompt += "\n### Venue-Specific Form\n"
        if home_form_away:
            prompt += f"- {home_team} at HOME: {home_form_away}\n"
        if away_form_away:
            prompt += f"- {away_team} AWAY: {away_form_away}\n"

    # Forebet
    if forebet_prediction:
        prompt += f"\n### Forebet Prediction\n{forebet_prediction}\n"

    # Odds
    if home_odds or away_odds:
        prompt += "\n### Bookmaker Odds\n"
        if home_odds:
            prompt += f"- {home_team}: {home_odds}\n"
        if away_odds:
            prompt += f"- {away_team}: {away_odds}\n"
        if draw_odds:
            prompt += f"- Draw: {draw_odds}\n"

    # Additional info
    if additional_info:
        prompt += f"\n### Additional Context\n{additional_info}\n"

    # Instructions
    prompt += """

## TASK
Analyze ALL available data above and respond **in English** using EXACTLY this format:

PICK: [exactly one of: 1 | X | 2 — where 1 = home win, X = draw, 2 = away win. Use X only in sports that can end level.]
PREDICTION: [1-2 sentence prediction with key reasoning]
CONFIDENCE: [0-100 integer]
REASONING: [4-6 sentences covering: H2H patterns, form trends, home/away advantage, odds analysis, and overall risk assessment. Mention specific numbers.]
KEY_FACTORS: [Comma-separated list of 3-5 main factors driving your prediction, e.g. "Strong H2H record (4/5 wins), Excellent home form, Favorable odds value"]
RISK_FACTORS: [Comma-separated list of 1-3 risks or counter-arguments, e.g. "Away team improving form, Close odds suggest uncertainty"]
RECOMMENDATION: [HIGH/MEDIUM/LOW/SKIP]

RULES:
- Be specific and data-driven. Reference actual numbers from the data.
- CONFIDENCE reflects prediction certainty: 85+ only when multiple strong signals align.
- HIGH recommendation: strong data support, confidence ≥ 75, clear edge visible.
- MEDIUM: decent signals but some uncertainty, confidence 55-74.
- LOW: weak signals or conflicting data, confidence 35-54.
- SKIP: insufficient data or high risk, confidence < 35.
"""

    return prompt


def _parse_gemini_response(response_text: str) -> Dict[str, Any]:
    """Parse structured Gemini response including new KEY_FACTORS / RISK_FACTORS."""

    result: Dict[str, Any] = {
        'prediction': '',
        # Machine-readable outcome. The scoring engine maps the prediction to a
        # side via its FIRST CHARACTER, so a prose sentence ("Wisla is likely…")
        # silently read as a draw signal. The model is now asked for an explicit
        # 1/X/2 token, and empty means "no usable pick" so the engine abstains.
        'pick': '',
        'confidence': 0,
        'reasoning': '',
        'recommendation': 'SKIP',
        'key_factors': [],
        'risk_factors': [],
        'error': None
    }

    try:
        lines = response_text.strip().split('\n')

        for line in lines:
            line = line.strip()

            if line.startswith('PICK:'):
                token = line.replace('PICK:', '').strip().upper()
                # Tolerate decorations like "**1**" or "1 (home win)".
                for candidate in ('1', 'X', '2'):
                    if candidate in token:
                        result['pick'] = candidate
                        break

            elif line.startswith('PREDICTION:'):
                result['prediction'] = line.replace('PREDICTION:', '').strip()

            elif line.startswith('CONFIDENCE:'):
                conf_str = line.replace('CONFIDENCE:', '').strip()
                import re
                match = re.search(r'(\d+)', conf_str)
                if match:
                    result['confidence'] = int(match.group(1))

            elif line.startswith('REASONING:'):
                result['reasoning'] = line.replace('REASONING:', '').strip()

            elif line.startswith('KEY_FACTORS:'):
                raw = line.replace('KEY_FACTORS:', '').strip()
                result['key_factors'] = [f.strip() for f in raw.split(',') if f.strip()]

            elif line.startswith('RISK_FACTORS:'):
                raw = line.replace('RISK_FACTORS:', '').strip()
                result['risk_factors'] = [f.strip() for f in raw.split(',') if f.strip()]

            elif line.startswith('RECOMMENDATION:'):
                rec = line.replace('RECOMMENDATION:', '').strip().upper()
                if rec in ['HIGH', 'MEDIUM', 'LOW', 'SKIP']:
                    result['recommendation'] = rec

        # Fallback: if parsing failed, use raw text
        if not result['prediction'] and response_text:
            result['prediction'] = response_text[:200]
            result['confidence'] = 50
            result['reasoning'] = response_text
            result['recommendation'] = 'MEDIUM'

    except Exception as e:
        result['error'] = f'Parse error: {e}'
        result['prediction'] = 'Response parsing error'

    return result


# ============================================
# BATCH ANALYSIS (dla wielu meczów)
# ============================================

def analyze_matches_batch(matches_data: list, delay_between_requests: float = 1.0) -> list:
    """
    Analizuje wiele meczów z opóźnieniem między requestami (rate limiting)
    
    Args:
        matches_data: Lista słowników z danymi meczów (jak argumenty analyze_match)
        delay_between_requests: Opóźnienie między requestami (sekundy)
    
    Returns:
        Lista wyników analizy
    """
    results = []
    
    for i, match_data in enumerate(matches_data):
        print(f"🤖 Analyzing match {i+1}/{len(matches_data)}: {match_data.get('home_team')} vs {match_data.get('away_team')}")
        
        result = analyze_match(**match_data)
        results.append(result)
        
        # Rate limiting
        if i < len(matches_data) - 1:  # Nie czekaj po ostatnim
            time.sleep(delay_between_requests)
    
    return results


# ============================================
# TEST
# ============================================

if __name__ == "__main__":
    print("🤖 Gemini AI Analyzer - Test")
    print("=" * 50)
    
    if not GEMINI_AVAILABLE:
        print("❌ ERROR: google-generativeai not installed")
        print("   Run: pip install google-generativeai")
        exit(1)
    
    if not GEMINI_API_KEY:
        print("❌ ERROR: GEMINI_API_KEY not configured")
        print("   1. Get free API key: https://makersuite.google.com/app/apikey")
        print("   2. Create gemini_config.py with: GEMINI_API_KEY = 'your-key-here'")
        print("   OR set environment variable: GEMINI_API_KEY")
        exit(1)
    
    print("✅ Configuration OK")
    print(f"✅ API Key: {GEMINI_API_KEY[:10]}...{GEMINI_API_KEY[-5:]}")
    print(f"✅ Model: {GEMINI_MODEL}")
    print()
    
    # Test analysis
    print("Testing analysis...")
    result = analyze_match(
        home_team="Resovia Rzeszów",
        away_team="BBTS Bielsko-Biała",
        sport="volleyball",
        h2h_data={"home_wins": 3, "away_wins": 1, "draws": 0, "total": 5},
        home_form="7/10",
        away_form="4/10",
        home_form_away="8/10",
        away_form_away="2/10",
        forebet_prediction="65% home win",
        home_odds=1.45,
        away_odds=2.80
    )
    
    print("\n" + "=" * 50)
    print("📊 RESULTS:")
    print("=" * 50)
    print(f"🔮 Prediction: {result['prediction']}")
    print(f"📈 Confidence: {result['confidence']}%")
    print(f"💡 Reasoning: {result['reasoning']}")
    print(f"⭐ Recommendation: {result['recommendation']}")
    
    if result.get('error'):
        print(f"⚠️ Error: {result['error']}")
    
    print("\n✅ Test complete!")
