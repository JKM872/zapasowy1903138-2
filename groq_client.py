"""
Groq model resolution
---------------------
Hosted model IDs are moving targets: Groq retired ``mixtral-8x7b-32768`` in
March 2025 and has rotated its lineup several times since. Pinning a name in
code guarantees an eventual silent outage, because a retired ID answers HTTP
400 and callers typically log the error and return None.

This module resolves the model at runtime against what the account can
actually see (``GET /openai/v1/models``), caching the result per process.

It lives here — not in ``groq_config.py`` — because that file is gitignored
(it used to hold a hardcoded key), so anything defined there is missing in CI.
Local ``groq_config.py`` remains supported as an optional override.

Precedence for the model:
  1. ``GROQ_MODEL`` environment variable (explicit pin)
  2. first entry of :data:`MODEL_PREFERENCES` offered by the API
  3. any model the account can see
  4. first preference (offline / no key)
"""

from __future__ import annotations

import os
import re
import time
from typing import List, Optional

MODELS_ENDPOINT = 'https://api.groq.com/openai/v1/models'
CHAT_ENDPOINT = 'https://api.groq.com/openai/v1/chat/completions'

# Ordered preference.
#
# Kolejność wynika z LIMITU TOKENÓW NA MINUTĘ, nie z rozmiaru modelu. Prompty
# w tym repo bywają duże (lista ~150 meczów-kandydatów do dopasowania to
# 4-5K tokenów), a przy 8K TPM drugie takie wywołanie w tej samej minucie
# dostaje 429 — i to właśnie było przyczyną ciszy AI, nie limit dzienny.
#
# Zmierzone limity konta (2026-09):
#   groq/compound        30 RPM,  250 RPD, 70K TPM, brak limitu dziennego
#   groq/compound-mini   30 RPM,  250 RPD, 70K TPM, brak limitu dziennego
#   openai/gpt-oss-120b  30 RPM,   1K RPD,  8K TPM, 200K TPD
#   openai/gpt-oss-20b   30 RPM,   1K RPD,  8K TPM, 200K TPD
#   qwen/qwen3.8-27b     30 RPM,   1K RPD,  8K TPM, 200K TPD
#   allam-2-7b           30 RPM,   7K RPD,  6K TPM, 500K TPD
#
# Dlatego compound (70K TPM) jest pierwszy: mieści duże prompty wielokrotnie
# w minucie. Modele 8K TPM są dalej jako zapas dla krótkich zapytań.
#
# Poprzednia lista (llama-3.3-70b-versatile, llama-3.1-8b-instant, gemma2-9b-it,
# mistral-saba-24b) była nieaktualna — te modele nie są już oferowane, więc
# rotacja marnowała próby na nieistniejące ID.
MODEL_PREFERENCES: List[str] = [
    'groq/compound',
    'groq/compound-mini',
    'openai/gpt-oss-120b',
    'openai/gpt-oss-20b',
    'qwen/qwen3.8-27b',
    'qwen/qwen3.6-27b',
    'allam-2-7b',
]

# Modele, które nie są modelami czatu — nigdy ich nie wybieramy, nawet gdy
# konto je widzi. prompt-guard to klasyfikatory bezpieczeństwa, a nie modele
# generujące odpowiedzi, więc trafiłyby do rotacji tylko po to, by zawieść.
NON_CHAT_MODEL_MARKERS = ('prompt-guard', 'whisper', 'tts', 'guard')

# Models known to be retired — never select these even if a stale config or
# cached list mentions them.
RETIRED_MODELS = frozenset({
    'mixtral-8x7b-32768',
    'llama2-70b-4096',
    'gemma-7b-it',
    'llama-3.1-70b-versatile',
})

REQUEST_TIMEOUT = 30
RATE_LIMIT_DELAY = 0.5

_resolved_model: Optional[str] = None


MAX_NUMBERED_KEYS = 10

# Cooldown dla par (klucz, model), które właśnie oddały 429.
#
# Po co: rotacja po 4 kluczach × 7 modelach to 28 żądań na JEDNO logiczne
# zapytanie, gdy wszystko jest na limicie. Przy 12 analizach na sport i ośmiu
# sportach dawałoby to tysiące żądań, o których z góry wiemy, że zostaną
# odrzucone — a odrzucone żądania też liczą się do limitu. Rotacja zaczęłaby
# wtedy pogłębiać problem, który ma rozwiązywać.
#
# Zamiast tego pamiętamy, co odmówiło, i pomijamy to przez chwilę.
# Okna są różne, bo Groq ma limity minutowe (TPM/RPM) i dobowe (RPD/TPD):
#   * zwykłe 429            -> 60 s (tyle trwa okno minutowe)
#   * 429 z wzmianką o dniu -> do końca doby UTC, bo minutowy reset nie pomoże
_MINUTE_COOLDOWN = 60.0
_DAILY_COOLDOWN = 6 * 3600.0
_cooldowns: dict = {}


def _cooldown_left(key: str, model: str) -> float:
    """Ile sekund zostało do końca cooldownu tej pary. 0 = można próbować."""
    until = _cooldowns.get((key, model))
    if not until:
        return 0.0
    left = until - time.time()
    if left <= 0:
        _cooldowns.pop((key, model), None)
        return 0.0
    return left


def _set_cooldown(key: str, model: str, body: str = '') -> float:
    """Zapisz cooldown po 429. Dłuższy, gdy odmowa dotyczy limitu dobowego."""
    daily = bool(re.search(r'per\s+day|daily|RPD|TPD|tokens per day',
                           body or '', re.I))
    span = _DAILY_COOLDOWN if daily else _MINUTE_COOLDOWN
    _cooldowns[(key, model)] = time.time() + span
    return span


def reset_cooldowns() -> None:
    """Wyczyść cooldowny — do testów i do wymuszenia ponownej próby."""
    _cooldowns.clear()

# Kursor po kluczach. Gdy klucz wyczerpie limity, kolejne wywołania w tym samym
# procesie startują od następnego — inaczej każde zapytanie znów przepalałoby
# pierwszy klucz na 429 i tracilibyśmy czas na pewną odmowę.
_key_cursor = 0


def api_keys() -> List[str]:
    """Wszystkie dostępne klucze Groq, w kolejności użycia.

    Źródła (łączone, bez duplikatów):
      * ``GROQ_API_KEYS`` — kilka kluczy oddzielonych przecinkiem, średnikiem
        lub białym znakiem,
      * ``GROQ_API_KEY``, ``GROQ_API_KEY_2`` … ``GROQ_API_KEY_10``,
      * ``groq_config.GROQ_API_KEY`` jako zapas lokalny.

    Po co wiele kluczy: limity Groq są liczone na konto ORAZ na model. Gdy
    wszystkie modele jednego konta oddadzą 429, drugi klucz daje świeżą pulę.
    Uwaga: dwa klucze z TEGO SAMEGO konta dzielą ten sam limit i nic nie dają.
    """
    found: List[str] = []

    def _add(value: Optional[str]) -> None:
        if not value:
            return
        for part in re.split(r'[,;\s]+', str(value)):
            part = part.strip()
            if part and part not in found:
                found.append(part)

    _add(os.environ.get('GROQ_API_KEYS'))
    _add(os.environ.get('GROQ_API_KEY'))
    for i in range(2, MAX_NUMBERED_KEYS + 1):
        _add(os.environ.get(f'GROQ_API_KEY_{i}'))

    if not found:
        try:
            import groq_config  # type: ignore[import-not-found]

            if getattr(groq_config, 'GROQ_ENABLED', True):
                _add(getattr(groq_config, 'GROQ_API_KEY', None))
                _add(getattr(groq_config, 'GROQ_API_KEYS', None))
        except ImportError:
            pass
    return found


def api_key() -> Optional[str]:
    """Pierwszy dostępny klucz Groq.

    Zachowane dla zgodności — wywołania, które chcą jednego klucza, dostają
    ten sam co dotąd. Rotację po wszystkich kluczach robi :func:`chat`.
    """
    keys = api_keys()
    return keys[0] if keys else None


def list_available_models(key: Optional[str] = None, timeout: int = 10) -> List[str]:
    """Return model IDs usable by *key*, or [] when the lookup fails.

    ``None`` means "find a key yourself"; an empty string means "there is no
    key" and must NOT silently fall back to the environment.
    """
    if key is None:
        key = api_key()
    if not key:
        return []
    try:
        import requests

        resp = requests.get(
            MODELS_ENDPOINT,
            headers={'Authorization': f'Bearer {key}'},
            timeout=timeout,
        )
        if resp.status_code != 200:
            return []
        payload = resp.json()
    except Exception:
        return []

    models = payload.get('data') if isinstance(payload, dict) else None
    if not isinstance(models, list):
        return []
    return [m.get('id') for m in models
            if isinstance(m, dict) and m.get('id')
            and m.get('id') not in RETIRED_MODELS
            and not is_non_chat_model(m.get('id'))]


def is_non_chat_model(model_id: Optional[str]) -> bool:
    """True dla modeli, które nie odpowiadają na czat (klasyfikatory, audio)."""
    if not model_id:
        return True
    lowered = model_id.lower()
    return any(marker in lowered for marker in NON_CHAT_MODEL_MARKERS)


def resolve_model(key: Optional[str] = None, force: bool = False) -> str:
    """Pick the best usable model. See module docstring for precedence."""
    global _resolved_model

    pinned = os.environ.get('GROQ_MODEL')
    # An explicit pin wins — except on a forced re-resolution, which only
    # happens after the API rejected that very model as decommissioned.
    # Honouring the pin there would retry the same dead ID forever.
    if pinned and not force and pinned not in RETIRED_MODELS:
        return pinned

    if _resolved_model and not force:
        return _resolved_model

    available = set(list_available_models(key))
    if available:
        for candidate in MODEL_PREFERENCES:
            if candidate in available:
                _resolved_model = candidate
                return candidate
        # None of our preferences survive — use whatever the account offers
        # rather than failing outright.
        _resolved_model = sorted(available)[0]
        return _resolved_model

    # No key or no network: behave like the previous hardcoded default.
    return MODEL_PREFERENCES[0]


def reset_resolved_model() -> None:
    """Clear the cached choice (tests, and after a mid-run decommission)."""
    global _resolved_model, _available_cache
    _resolved_model = None
    _available_cache = None
    _dead_models.clear()


def is_decommissioned_error(status_code: int, body: str) -> bool:
    """True when a response indicates the requested model no longer exists."""
    if status_code != 400:
        return False
    text = (body or '').lower()
    return any(marker in text for marker in
               ('decommission', 'does not exist', 'not found', 'unknown model'))


def model_candidates(key: Optional[str] = None) -> List[str]:
    """Modele do wypróbowania, od najlepszego, bez duplikatów i wycofanych.

    Pierwszy jest model rozstrzygnięty przez :func:`resolve_model`, potem
    reszta preferencji. Dzięki temu zachowanie „normalne" się nie zmienia, a
    dopiero po odmowie schodzimy niżej.
    """
    ordered: List[str] = []
    try:
        ordered.append(resolve_model(key))
    except Exception:
        pass
    for candidate in MODEL_PREFERENCES:
        if candidate not in ordered:
            ordered.append(candidate)
    # Tylko modele, które konto REALNIE widzi (/models, raz na proces).
    # Run 2026-10-10: groq/compound, compound-mini i qwen3.6-27b dawały 404
    # „does not exist" przy KAŻDEJ partii dopasowań — trzy zmarnowane żądania.
    global _available_cache
    if _available_cache is None:
        try:
            _available_cache = set(list_available_models(key))
        except Exception:
            _available_cache = set()
    if _available_cache:
        ordered = [m for m in ordered if m in _available_cache]
        # Append any other live chat models visible on the account so new free
        # Groq models are tried automatically instead of silently ignored.
        ordered.extend(m for m in sorted(_available_cache) if m not in ordered)
    return [m for m in ordered
            if m and m not in RETIRED_MODELS and m not in _dead_models
            and not is_non_chat_model(m)]


_available_cache: Optional[set] = None
# Modele, które w tym procesie odpowiedziały 404 „does not exist".
_dead_models: set = set()


def is_rate_limited(status_code: int) -> bool:
    """True gdy Groq odmówił z powodu limitu."""
    return status_code == 429


def probe_key(key: str, timeout: int = 15) -> dict:
    """Sprawdź jeden klucz: czy działa i ile zostało mu limitu.

    Po co: przy kilku kluczach trzeba wiedzieć, czy naprawdę dają osobne pule.
    Klucze z TEGO SAMEGO konta Groq dzielą limit, więc pokażą identyczne
    pozostałe wartości — i wtedy dodanie ich niczego nie kupuje. Bez takiego
    raportu wygląda to jak działająca rotacja, a jest jednym kontem w kółko.

    ``organization`` udaje się odczytać tylko z treści odmowy 429 — Groq podaje
    tam ``... in organization org_xxx``. Przy 200 zostaje None.

    Returns:
        {'ok', 'status', 'models', 'remaining_requests', 'remaining_tokens',
         'organization', 'error'}
    """
    out = {'ok': False, 'status': None, 'models': 0,
           'remaining_requests': None, 'remaining_tokens': None,
           'organization': None, 'error': None}
    if not key:
        out['error'] = 'pusty klucz'
        return out
    try:
        import requests
    except Exception as e:  # pragma: no cover
        out['error'] = f'brak requests ({type(e).__name__})'
        return out

    out['models'] = len(list_available_models(key, timeout=timeout))

    # Minimalne zapytanie czatu — nagłówki limitów przychodzą dopiero tutaj,
    # endpoint /models ich nie zwraca.
    model = (model_candidates(key) or ['llama-3.3-70b-versatile'])[0]
    try:
        resp = requests.post(
            CHAT_ENDPOINT,
            headers={'Authorization': f'Bearer {key}',
                     'Content-Type': 'application/json'},
            json={'model': model, 'messages': [{'role': 'user', 'content': 'hi'}],
                  'max_tokens': 1},
            timeout=timeout,
        )
    except Exception as e:
        out['error'] = f'{type(e).__name__}: {str(e)[:60]}'
        return out

    out['status'] = resp.status_code
    hdr = {k.lower(): v for k, v in (resp.headers or {}).items()}
    out['remaining_requests'] = hdr.get('x-ratelimit-remaining-requests')
    out['remaining_tokens'] = hdr.get('x-ratelimit-remaining-tokens')
    out['ok'] = resp.status_code in (200, 429)  # 429 = klucz WAŻNY, tylko zajęty

    body = resp.text or ''
    m = re.search(r'in organization\s+(org_[A-Za-z0-9]+)', body)
    if m:
        out['organization'] = m.group(1)
    if resp.status_code not in (200, 429):
        out['error'] = f'HTTP {resp.status_code} {body[:70]}'
    return out


def chat(prompt: str, max_tokens: int = 800, temperature: float = 0.0,
         key: Optional[str] = None, timeout: Optional[int] = None,
         log=print, meta: Optional[dict] = None) -> Optional[str]:
    """Zapytaj Groq, przechodząc na kolejny model gdy bieżący odmawia.

    Po co: limity Groq są liczone **per model**, a nie na całe konto. Do tej
    pory jedno HTTP 429 kończyło wywołanie, mimo że pozostałe modele z
    :data:`MODEL_PREFERENCES` najczęściej mają jeszcze zapas. W praktyce
    oznaczało to ciszę AI dokładnie wtedy, gdy równolegle biegnie kilka jobów
    (np. osiem sportów w matrixie) i wszystkie trafiają w ten sam model.

    Obsługiwane odmowy:
      - 429 (limit)            -> próbuj następnego modelu
      - 400 decommissioned     -> odśwież listę modeli i próbuj dalej

    Returns:
        Treść odpowiedzi albo None, gdy żaden model nie odpowiedział.
    """
    try:
        import requests
    except Exception as e:  # pragma: no cover
        log(f"      ⚠️ Groq: brak requests ({type(e).__name__})")
        return None

    global _key_cursor

    # Jawnie podany klucz = używamy tylko jego (wywołujący wie, co robi).
    # Bez niego bierzemy wszystkie skonfigurowane i rotujemy po nich.
    if key is not None:
        keys = [key] if key else []
    else:
        keys = api_keys()
    if timeout is None:
        timeout = REQUEST_TIMEOUT
    if not keys:
        log("      ⚠️ Groq: brak GROQ_API_KEY — próbuję Gemini")
        return gemini_chat(prompt, max_tokens=max_tokens, temperature=temperature,
                           timeout=max(timeout, 60), log=log, meta=meta)

    # Listę modeli ustalamy RAZ, pierwszym działającym kluczem, i używamy dla
    # wszystkich. Odpytywanie /models osobno dla każdego klucza to dodatkowe
    # żądania, a konta darmowe widzą ten sam zestaw modeli.
    candidates = model_candidates(keys[0])
    if not candidates:
        return gemini_chat(prompt, max_tokens=max_tokens, temperature=temperature,
                           timeout=max(timeout, 60), log=log, meta=meta)

    tried_reset = False
    # Start od kursora: jeśli klucz #1 już się wyczerpał w tym procesie, nie ma
    # sensu znów o niego pytać. Pełne kółko, żeby żadnego nie pominąć.
    order = [keys[(_key_cursor + i) % len(keys)] for i in range(len(keys))]

    skipped = 0
    for key_no, current in enumerate(order, 1):
        rate_limited_all = True
        for model in candidates:
            # Ta para już odmówiła i okno limitu jeszcze nie minęło — nie ma
            # sensu płacić kolejnym odrzuconym żądaniem.
            if model in _dead_models:
                continue
            if _cooldown_left(current, model) > 0:
                skipped += 1
                continue
            try:
                resp = requests.post(
                    CHAT_ENDPOINT,
                    headers={'Authorization': f'Bearer {current}',
                             'Content-Type': 'application/json'},
                    json={'model': model,
                          'messages': [{'role': 'user', 'content': prompt}],
                          'temperature': temperature,
                          'max_tokens': max_tokens},
                    timeout=timeout,
                )
            except Exception as e:
                log(f"      ⚠️ Groq [{model}]: {type(e).__name__}: {e}")
                rate_limited_all = False
                continue

            if resp.status_code == 200:
                try:
                    out = resp.json()['choices'][0]['message']['content']
                    # Zapamiętaj klucz, który zadziałał, żeby następne
                    # wywołanie zaczęło od niego, a nie od wyczerpanego.
                    _key_cursor = keys.index(current)
                    if meta is not None:
                        # Kto odpowiedział — wywołujący potrzebuje tego do
                        # oznaczenia wyniku (np. ai_provider='groq:model').
                        meta['model'] = model
                        meta['key_index'] = keys.index(current) + 1
                        meta['key_count'] = len(keys)
                    return out.strip()
                except Exception as e:
                    log(f"      ⚠️ Groq [{model}]: zła odpowiedź "
                        f"({type(e).__name__})")
                    rate_limited_all = False
                    continue

            if is_rate_limited(resp.status_code):
                span = _set_cooldown(current, model, resp.text or '')
                suffix = (f" [klucz {key_no}/{len(order)}]"
                          if len(order) > 1 else "")
                log(f"      ⚠️ Groq [{model}]{suffix}: limit (429) — "
                    f"pauza {span / 60:.0f} min, próbuję kolejnego modelu")
                continue

            if resp.status_code == 404 and 'does not exist' in (resp.text or ''):
                # Model niedostępny dla konta — nie pytamy o niego więcej
                # w tym procesie i nie traktujemy tego jako „klucz działa".
                if model not in _dead_models:
                    _dead_models.add(model)
                    log(f"      ⚠️ Groq [{model}]: brak modelu na koncie — pomijam do końca runu")
                continue

            rate_limited_all = False

            if (is_decommissioned_error(resp.status_code, resp.text)
                    and not tried_reset):
                tried_reset = True
                reset_resolved_model()
                resolve_model(current, force=True)
                log(f"      ⚠️ Groq [{model}]: model wycofany — odświeżam listę")
                continue

            log(f"      ⚠️ Groq [{model}]: HTTP {resp.status_code} "
                f"{(resp.text or '')[:100]}")

        # Wszystkie modele tego klucza na limicie — przesuń kursor, żeby
        # kolejne wywołania nie zaczynały od niego, i spróbuj następnego.
        if rate_limited_all and len(order) > 1:
            _key_cursor = (keys.index(current) + 1) % len(keys)
            if key_no < len(order):
                log(f"      ↻ Groq: klucz {key_no} wyczerpany na wszystkich "
                    f"{len(candidates)} modelach — przechodzę na klucz "
                    f"{key_no + 1}/{len(order)}")

    # Groq wyczerpany → Gemini (7 kluczy z różnych kont, rotacja modeli).
    gem = gemini_chat(prompt, max_tokens=max_tokens, temperature=temperature,
                      timeout=timeout or 60, log=log, meta=meta)
    if gem:
        return gem

    # `skipped` pokazuje, ile par pominęliśmy dzięki cooldownowi. Gdy równa się
    # liczbie wszystkich kombinacji, to znaczy że nie wysłaliśmy ANI JEDNEGO
    # żądania — cały budżet jest w pauzie i nie przepalamy go dalej.
    saved = f", pominięto {skipped} par na pauzie" if skipped else ""
    if len(order) > 1:
        log(f"      ⛔ Groq: {len(order)} kluczy × {len(candidates)} modeli — "
            f"nic nie odpowiedziało{saved}")
    else:
        log(f"      ⛔ Groq: żaden z {len(candidates)} modeli nie odpowiedział"
            f"{saved}")
    return None


# ===========================================================================
# GEMINI — zapas dla Groq (wszystkie workflow przez chat())
# ===========================================================================
# Klucze: GEMINI_API_KEYS (po przecinku, różne konta Google) + GEMINI_API_KEY,
# GEMINI_API_KEY_2. Rotacja klucz × model z cooldownem po 429/503, jak w Groq.
GEMINI_ENDPOINT = 'https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent'
GEMINI_MODELS_DEFAULT = (
    'gemini-4-hydrogen,gemini-4-neon,gemini-4-carbon,gemini-3.8-flash,'
    'gemini-3.7-flash,gemini-3.6-flash,gemini-3.5-flash,gemini-3.5-flash-lite,'
    'gemini-3.1-flash-lite,gemma-4-31b-it,gemma-4-26b-a4b-it,'
    'gemini-2.5-flash,gemini-2.5-flash-lite'
)
GEMINI_MODELS: List[str] = [m.strip() for m in os.getenv(
    'GEMINI_MODELS',
    GEMINI_MODELS_DEFAULT
).split(',') if m.strip()]
_gem_cooldowns: dict = {}
_gem_cursor = 0


def reset_gemini_cooldowns() -> None:
    """Clear Gemini per-(key, model) cooldowns (used by tests and manual retries)."""
    global _gem_cursor
    _gem_cooldowns.clear()
    _gem_cursor = 0


def gemini_keys() -> List[str]:
    found: List[str] = []
    for raw in (os.getenv('GEMINI_API_KEYS', ''), os.getenv('GEMINI_API_KEY', ''),
                os.getenv('GEMINI_API_KEY_2', '')):
        for k in re.split(r'[,\s]+', raw or ''):
            if k and k not in found:
                found.append(k)
    return found


def gemini_chat(prompt: str, max_tokens: int = 800, temperature: float = 0.0,
                timeout: int = 60, log=print, meta: Optional[dict] = None) -> Optional[str]:
    """Jedno zapytanie do Gemini z rotacją kluczy i modeli. None = brak odpowiedzi."""
    global _gem_cursor
    import requests
    keys = gemini_keys()
    if not keys:
        return None
    order = [keys[(_gem_cursor + i) % len(keys)] for i in range(len(keys))]
    now = time.time()
    for ki, key in enumerate(order):
        for model in GEMINI_MODELS:
            if _gem_cooldowns.get((key, model), 0) > now:
                continue
            try:
                r = requests.post(
                    GEMINI_ENDPOINT.format(m=model), headers={'x-goog-api-key': key},
                    json={'contents': [{'parts': [{'text': prompt}]}],
                          'generationConfig': {'temperature': temperature,
                                               'maxOutputTokens': max(max_tokens, 256)}},
                    timeout=timeout)
            except Exception as e:
                log(f"      ⚠️ Gemini [{model}]: {type(e).__name__}")
                continue
            if r.status_code == 200:
                try:
                    parts = (r.json().get('candidates') or [{}])[0].get('content', {}).get('parts') or []
                    txt = ''.join(p.get('text', '') for p in parts).strip()
                except Exception:
                    txt = ''
                if txt:
                    _gem_cursor = keys.index(key)
                    if meta is not None:
                        meta.update({'model': f'gemini:{model}', 'key_index': keys.index(key) + 1,
                                     'key_count': len(keys)})
                    return txt
                continue
            if r.status_code in (429, 503):
                # 503 = chwilowe przeciążenie modelu; 429 = limit tej pary
                _gem_cooldowns[(key, model)] = now + (60 if r.status_code == 503 else 600)
                continue
            if r.status_code == 404:
                _gem_cooldowns[(key, model)] = now + 24 * 3600   # brak modelu na koncie
                continue
            if r.status_code == 400 and re.search(r'not supported|invalid|unknown model', r.text or '', re.I):
                _gem_cooldowns[(key, model)] = now + 24 * 3600
                continue
            log(f"      ⚠️ Gemini [{model}] klucz {ki + 1}: HTTP {r.status_code}")
    log(f"      ⛔ Gemini: {len(keys)} kluczy × {len(GEMINI_MODELS)} modeli — brak odpowiedzi")
    return None
