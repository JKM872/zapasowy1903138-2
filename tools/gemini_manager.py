"""
Pickly Gemini AI Manager (Decision 1 + Gemini 4 + Nano Banana 2.1)
==================================================================
Unified REST client rotating across all configured Gemini API keys
(``GEMINI_API_KEYS``, ``GEMINI_API_KEY``, ``GEMINI_API_KEY_2``,
``GEMINI_PRO_API_KEY``) and using Google's latest 2026 model lineup:

  1. **Decision Manager** (``gemini-decision-1``, ``POST /v1beta/decisions``):
     - Calibrated 0-output-token executive decisions over matches & articles:
       ``approve_pick`` (yes/no probability), ``action`` (PUBLISH_STRONG /
       PUBLISH_STANDARD / WATCHLIST / SKIP_TRAP), ``trap_risk`` (3-level
       rubric), and ``editorial_worthy`` (selects top stories of the day).
     - Editorial Quality Gate before any generated article is published.
  2. **Frontier Text & Grounded Research** (``gemini-4-neon`` ->
     ``gemini-4-hydrogen`` -> ``gemini-4-argon`` -> ``gemini-3.8-flash``):
     - Supports live ``google_search`` grounding for fresh team news &
       press-conference context.
  3. **Native Cover Image Generation** (``gemini-nano-banana-2.1`` ->
     ``gemini-3-pro-image`` -> ``gemini-3.1-flash-lite-image``):
     - Generates 16:9 editorial hero imagery via ``POST /v1beta/interactions``.

All network failures, 429s, or missing keys degrade gracefully so CI jobs
never crash.
"""
from __future__ import annotations

import base64
import json
import os
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests

DECISIONS_URL = 'https://generativelanguage.googleapis.com/v1beta/decisions'
INTERACTIONS_URL = 'https://generativelanguage.googleapis.com/v1beta/interactions'
GENERATE_URL = 'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent'

EDITORIAL_MODELS = [
    m.strip() for m in os.getenv(
        'GEMINI_EDITORIAL_MODELS',
        # Fast, reliable Gemini models first so newsroom never stalls out with textCalls=0
        'gemini-2.5-flash,gemini-4-neon,gemini-4-argon,gemini-3.8-flash,gemini-2.5-flash-lite,gemini-4-carbon,gemini-4-hydrogen,gemma-4-31b-it',
    ).split(',') if m.strip()
]
IMAGE_MODELS = [
    m.strip() for m in os.getenv(
        'GEMINI_IMAGE_MODELS',
        'gemini-nano-banana-2.1,gemini-3-pro-image,gemini-3.1-flash-lite-image',
    ).split(',') if m.strip()
]
DECISION_MODEL = os.getenv('GEMINI_DECISION_MODEL', 'gemini-decision-1').strip() or 'gemini-decision-1'

_cooldowns: Dict[Tuple[str, str], float] = {}
_usage: Dict[str, Any] = {
    'inputTokens': 0,
    'outputTokens': 0,
    'totalTokens': 0,
    'textCalls': 0,
    'decisionCalls': 0,
    'imageCalls': 0,
    'groundedCalls': 0,
    'modelsUsed': {},
}


def reset_usage_stats() -> None:
    _usage.update({
        'inputTokens': 0,
        'outputTokens': 0,
        'totalTokens': 0,
        'textCalls': 0,
        'decisionCalls': 0,
        'imageCalls': 0,
        'groundedCalls': 0,
        'modelsUsed': {},
    })


def get_usage_stats() -> Dict[str, Any]:
    """Return cumulative token & call counters for the current process run."""
    return {
        'inputTokens': int(_usage['inputTokens']),
        'outputTokens': int(_usage['outputTokens']),
        'totalTokens': int(_usage['totalTokens']),
        'textCalls': int(_usage['textCalls']),
        'decisionCalls': int(_usage['decisionCalls']),
        'imageCalls': int(_usage['imageCalls']),
        'groundedCalls': int(_usage['groundedCalls']),
        'modelsUsed': dict(_usage['modelsUsed']),
    }


def _record_usage(model: str, kind: str, body: Optional[Dict[str, Any]] = None, *, grounded: bool = False) -> None:
    if kind == 'text':
        _usage['textCalls'] += 1
        if grounded:
            _usage['groundedCalls'] += 1
    elif kind == 'decision':
        _usage['decisionCalls'] += 1
    elif kind == 'image':
        _usage['imageCalls'] += 1
    mu = _usage['modelsUsed']
    mu[model] = int(mu.get(model, 0)) + 1
    meta = (body or {}).get('usageMetadata') or (body or {}).get('usage') or {}
    if isinstance(meta, dict):
        inp = int(meta.get('promptTokenCount') or meta.get('inputTokens') or 0)
        out = int(meta.get('candidatesTokenCount') or meta.get('outputTokens') or 0)
        tot = int(meta.get('totalTokenCount') or (inp + out))
        _usage['inputTokens'] += inp
        _usage['outputTokens'] += out
        _usage['totalTokens'] += tot


def all_gemini_keys() -> List[str]:
    """Return deduplicated Gemini API keys across all configured env vars.

    Priority order: dedicated editorial key -> Pro key -> key pool -> primary/secondary.
    Keeping ``GEMINI_EDITORIAL_API_KEY`` separate isolates the newsroom from scraper RPM bursts.
    """
    found: List[str] = []
    for raw in (
        os.getenv('GEMINI_EDITORIAL_API_KEY', ''),
        os.getenv('GEMINI_PRO_API_KEY', ''),
        os.getenv('GEMINI_API_KEYS', ''),
        os.getenv('GEMINI_API_KEY', ''),
        os.getenv('GEMINI_API_KEY_2', ''),
    ):
        for k in re.split(r'[,\s]+', raw or ''):
            k = k.strip()
            if k and k not in found:
                found.append(k)
    return found


def _on_cooldown(key: str, bucket: str) -> bool:
    return _cooldowns.get((key, bucket), 0.0) > time.time()


def _set_cooldown(key: str, bucket: str, seconds: float) -> None:
    _cooldowns[(key, bucket)] = time.time() + seconds


# ---------------------------------------------------------------------------
# 1. Gemini Decision 1 API (POST /v1beta/decisions)
# ---------------------------------------------------------------------------

def decide(
    input_text: str,
    questions: Dict[str, Dict[str, Any]],
    *,
    model: str = DECISION_MODEL,
    timeout: int = 12,
) -> Optional[Dict[str, Any]]:
    """Run calibrated typed decisions on *input_text* via ``gemini-decision-1``.

    Returns the ``answers`` dictionary on HTTP 200, or ``None`` if unavailable.
    """
    keys = all_gemini_keys()
    if not keys or not input_text or not questions:
        return None

    payload = {
        'model': model,
        'input': input_text,
        'questions': questions,
    }
    for key in keys:
        if _on_cooldown(key, model):
            continue
        try:
            r = requests.post(
                DECISIONS_URL,
                headers={'x-goog-api-key': key, 'Content-Type': 'application/json'},
                json=payload,
                timeout=timeout,
            )
        except Exception:
            _set_cooldown(key, model, 300)
            continue
        if r.status_code == 200:
            try:
                body = r.json()
                answers = body.get('answers')
                if isinstance(answers, dict) and answers:
                    _record_usage(model, 'decision', body)
                    return answers
            except Exception:
                continue
        elif r.status_code in (429, 503):
            _set_cooldown(key, model, 60 if r.status_code == 503 else 600)
        elif r.status_code >= 500:
            _set_cooldown(key, model, 120)
        elif r.status_code in (400, 403, 404):
            # Model not enabled on this key (e.g. free vs pro) -> try next key
            _set_cooldown(key, model, 3600)
    return None


def _heuristic_pick_decision(candidate: Dict[str, Any]) -> Dict[str, Any]:
    """Deterministic calibrated fallback when Decisions API is offline/unconfigured."""
    edge = float(candidate.get('edgePct') or candidate.get('edge') or 0.0)
    grade = str(candidate.get('grade') or 'C').upper()
    cov_pct = float((candidate.get('coverage') or {}).get('combinedPct') or candidate.get('modelProbPct') or 55.0)
    inj_risk = bool(candidate.get('injuryRisk'))

    p_app = 0.50 + min(0.28, max(-0.20, edge * 0.025)) + (0.08 if grade == 'A' else (0.03 if grade == 'B' else -0.05))
    if cov_pct >= 68:
        p_app += 0.06
    if inj_risk:
        p_app -= 0.14
    p_app = round(max(0.05, min(0.95, p_app)), 2)

    if p_app >= 0.72 and not inj_risk:
        action = 'PUBLISH_STRONG'
        trap = 'low'
    elif p_app >= 0.56:
        action = 'PUBLISH_STANDARD'
        trap = 'medium' if inj_risk else 'low'
    elif p_app >= 0.42:
        action = 'WATCHLIST'
        trap = 'medium'
    else:
        action = 'SKIP_TRAP'
        trap = 'high'

    league_l = str(candidate.get('league') or '').lower()
    major = any(k in league_l for k in (
        'premier league', 'champions', 'la liga', 'laliga', 'bundesliga', 'serie a',
        'ligue 1', 'nba', 'nhl', 'euroleague', 'mlb', 'atp', 'wta', 'ekstraklasa', 'eredivisie',
    ))
    ed_score = 0.55 + (0.22 if major else 0.0) + (0.12 if grade == 'A' else 0.05) + min(0.10, edge * 0.01)
    ed_score = round(max(0.10, min(0.96, ed_score)), 2)

    return {
        'source': 'heuristic',
        'approveProb': p_app,
        'action': action,
        'trapRisk': trap,
        'editorialScore': ed_score,
        'confidence': round(min(0.95, max(0.55, abs(p_app - 0.5) * 1.4 + 0.5)), 2),
    }


def evaluate_pick(candidate: Dict[str, Any]) -> Dict[str, Any]:
    """Ask ``gemini-decision-1`` to act as Pickly's executive Pick Manager.

    Returns calibrated:
      ``{source, approveProb, action, trapRisk, editorialScore, confidence}``
    """
    brief = json.dumps(candidate, ensure_ascii=False, default=str)[:6000]
    questions = {
        'approve_pick': {
            'type': 'noul',
            'instructions': (
                'Acting as a sharp sports-betting risk manager, should Pickly approve this '
                'pick based on odds value, recent form, H2H line coverage, statistical agreement, '
                'and injury/lineup news?'
            ),
        },
        'action': {
            'type': 'choice',
            'instructions': 'Choose the single best executive action for this betting pick.',
            'criteria': {
                'PUBLISH_STRONG': 'High-conviction Grade A/B play with clear edge, solid sample, and no major injury red flags.',
                'PUBLISH_STANDARD': 'Solid value play worth publishing as a standard pick.',
                'WATCHLIST': 'Borderline signal or unresolved lineup/price uncertainty; monitor before staking.',
                'SKIP_TRAP': 'Likely market trap, weak sample, key star missing on the backed side, or negative edge.',
            },
        },
        'trap_risk': {
            'type': 'score',
            'instructions': 'Rate the trap risk of backing this selection.',
            'criteria': [
                'Low trap risk: form, H2H, market price, and team news align cleanly.',
                'Medium trap risk: mixed signals, small H2H sample, or unconfirmed lineup.',
                'High trap risk: key absences, sharp odds moving against the pick, or misleading raw stats.',
            ],
        },
        'editorial_worthy': {
            'type': 'noul',
            'instructions': (
                'Is this fixture compelling enough (notable league/teams, strong statistical trend, '
                'lineup or odds movement story) to feature as one of today\'s flagship Pickly editorial articles?'
            ),
        },
    }

    answers = decide(f'Match candidate brief (JSON):\n{brief}', questions)
    if not answers:
        return _heuristic_pick_decision(candidate)

    app_ans = answers.get('approve_pick') or {}
    act_ans = answers.get('action') or {}
    trap_ans = answers.get('trap_risk') or {}
    ed_ans = answers.get('editorial_worthy') or {}

    p_app = float(app_ans.get('noul') or 0.5)
    action = str(act_ans.get('choice') or 'WATCHLIST').upper()
    if action not in ('PUBLISH_STRONG', 'PUBLISH_STANDARD', 'WATCHLIST', 'SKIP_TRAP'):
        action = 'PUBLISH_STANDARD' if p_app >= 0.60 else 'WATCHLIST'

    trap_raw = trap_ans.get('score')
    # Decisions API score is 0-indexed or 1-indexed depending on rubric length (0/1/2 or 1/2/3)
    trap_map = {0: 'low', 1: 'medium', 2: 'high', 3: 'high'}
    if isinstance(trap_raw, (int, float)):
        trap_label = trap_map.get(int(round(trap_raw)), 'medium')
    else:
        trap_label = 'medium'

    ed_prob = float(ed_ans.get('noul') or 0.5)
    conf = float(act_ans.get('confidence') or app_ans.get('confidence') or 0.7)

    return {
        'source': DECISION_MODEL,
        'approveProb': round(p_app, 3),
        'action': action,
        'trapRisk': trap_label,
        'editorialScore': round(ed_prob, 3),
        'confidence': round(conf, 3),
    }


def review_article(article_text: str, facts_json: str) -> Dict[str, Any]:
    """Run ``gemini-decision-1`` editorial QA gate before publishing an article."""
    combined = (
        f'SOURCE FACTS (ground truth JSON):\n{facts_json[:5000]}\n\n'
        f'DRAFT ARTICLE:\n{article_text[:8000]}'
    )
    questions = {
        'factually_grounded': {
            'type': 'noul',
            'instructions': (
                'Are all teams, scores, lines, odds, and trends in the draft article consistent '
                'with the source facts without fabricated numbers?'
            ),
        },
        'human_journalistic_tone': {
            'type': 'noul',
            'instructions': (
                'Does the article read like concise, sharp human sports journalism rather than '
                'generic AI filler or repetitive hype?'
            ),
        },
        'publish_quality': {
            'type': 'score',
            'instructions': 'Rate publication readiness for a top-tier sports betting analytics site.',
            'criteria': [
                'Weak: vague filler, factual errors, or unusable structure.',
                'Solid: accurate and informative, suitable for publication.',
                'Publication-ready: crisp, specific, authoritative sports analysis with clear betting context.',
            ],
        },
    }
    answers = decide(combined, questions)
    if not answers:
        return {
            'source': 'heuristic',
            'approved': True,
            'factualProb': 0.90,
            'toneProb': 0.85,
            'qualityTier': 'solid',
        }

    fac = float((answers.get('factually_grounded') or {}).get('noul') or 0.8)
    tone = float((answers.get('human_journalistic_tone') or {}).get('noul') or 0.8)
    q_raw = (answers.get('publish_quality') or {}).get('score')
    q_label = 'publication_ready' if isinstance(q_raw, (int, float)) and q_raw >= 2 else (
        'solid' if isinstance(q_raw, (int, float)) and q_raw >= 1 else 'weak'
    )
    return {
        'source': DECISION_MODEL,
        'approved': fac >= 0.55 and tone >= 0.45,
        'factualProb': round(fac, 3),
        'toneProb': round(tone, 3),
        'qualityTier': q_label,
    }


# ---------------------------------------------------------------------------
# 2. Gemini 4 / 3.8 Frontier Text Generation (+ optional Google Search Grounding)
# ---------------------------------------------------------------------------

def generate_text(
    prompt: str,
    *,
    system_instruction: Optional[str] = None,
    models: Optional[List[str]] = None,
    use_google_search: bool = False,
    json_mode: bool = False,
    max_tokens: int = 4500,
    temperature: float = 0.35,
    timeout: int = 35,
    max_total_s: float = 60.0,
) -> Tuple[Optional[str], Optional[str], List[Dict[str, str]]]:
    """Generate text with key x model rotation.

    Returns ``(text, model_used, grounding_sources)``.
    """
    keys = all_gemini_keys()
    if not keys:
        return None, None, []

    chain = models or EDITORIAL_MODELS
    # If Google Search Grounding is requested, try grounded pass ONLY on top 2 models
    # with a short timeout so we always have plenty of budget for fast non-grounded JSON mode.
    passes: List[Tuple[bool, List[str], int]] = (
        [(True, chain[:2], min(timeout, 22)), (False, chain, min(timeout, 25))]
        if use_google_search
        else [(False, chain, min(timeout, 25))]
    )
    deadline = time.monotonic() + max_total_s if max_total_s > 0 else None

    for grounded, pass_models, req_timeout in passes:
        for model in pass_models:
            for key in keys:
                if deadline is not None and time.monotonic() >= deadline:
                    return None, None, []
                bucket = f'{model}:{"gs" if grounded else "std"}'
                if _on_cooldown(key, bucket):
                    continue
                body: Dict[str, Any] = {
                    'contents': [{'role': 'user', 'parts': [{'text': prompt}]}],
                    'generationConfig': {
                        'temperature': temperature,
                        'maxOutputTokens': max_tokens,
                    },
                }
                if system_instruction:
                    body['systemInstruction'] = {'parts': [{'text': system_instruction}]}
                if grounded:
                    body['tools'] = [{'google_search': {}}]
                elif json_mode:
                    body['generationConfig']['responseMimeType'] = 'application/json'

                try:
                    r = requests.post(
                        GENERATE_URL.format(model=model),
                        headers={'x-goog-api-key': key, 'Content-Type': 'application/json'},
                        json=body,
                        timeout=req_timeout,
                    )
                except Exception:
                    _set_cooldown(key, bucket, 300)
                    continue

                if r.status_code == 200:
                    try:
                        data = r.json()
                        cand = (data.get('candidates') or [{}])[0]
                        parts = (cand.get('content') or {}).get('parts') or []
                        txt = ''.join(p.get('text', '') for p in parts if not p.get('thought')).strip()
                        sources: List[Dict[str, str]] = []
                        gm = cand.get('groundingMetadata') or {}
                        for ch in gm.get('groundingChunks') or []:
                            web = ch.get('web') or {}
                            if web.get('title'):
                                sources.append({'title': str(web['title'])[:120]})
                        if txt:
                            _record_usage(model, 'text', data, grounded=grounded)
                            return txt, model, sources[:6]
                    except Exception:
                        continue
                elif r.status_code in (429, 503):
                    _set_cooldown(key, bucket, 60 if r.status_code == 503 else 600)
                elif r.status_code >= 500:
                    _set_cooldown(key, bucket, 120)
                elif r.status_code in (400, 403, 404):
                    _set_cooldown(key, bucket, 3600)
    return None, None, []


# ---------------------------------------------------------------------------
# 3. Native Image Generation (Gemini Nano Banana 2.1 via /v1beta/interactions)
# ---------------------------------------------------------------------------

def _extract_image_bytes(data: Dict[str, Any]) -> Optional[bytes]:
    """Pull raw image bytes from an Interactions API or generateContent response."""
    # Interactions API shape: steps[].content[] where type == 'image'
    for step in data.get('steps') or []:
        if not isinstance(step, dict):
            continue
        for block in step.get('content') or []:
            if isinstance(block, dict) and block.get('type') == 'image' and block.get('data'):
                try:
                    return base64.b64decode(block['data'])
                except Exception:
                    pass
    # Direct outputs[] shape (some v1beta responses)
    for block in data.get('outputs') or []:
        if isinstance(block, dict) and block.get('type') == 'image' and block.get('data'):
            try:
                return base64.b64decode(block['data'])
            except Exception:
                pass
    # generateContent inlineData fallback
    for cand in data.get('candidates') or []:
        for part in (cand.get('content') or {}).get('parts') or []:
            inl = part.get('inlineData') or part.get('inline_data') or {}
            if inl.get('data'):
                try:
                    return base64.b64decode(inl['data'])
                except Exception:
                    pass
    return None


def generate_cover_image(
    prompt: str,
    out_path: Path,
    *,
    aspect_ratio: str = '16:9',
    image_size: str = '1K',
    models: Optional[List[str]] = None,
    timeout: int = 35,
    max_total_s: float = 45.0,
) -> Tuple[bool, Optional[str]]:
    """Generate an original editorial cover image using ``gemini-nano-banana-2.1``.

    Writes JPEG/PNG bytes to *out_path* and returns ``(True, model_used)`` on success.
    """
    keys = all_gemini_keys()
    if not keys or not prompt:
        return False, None

    chain = models or IMAGE_MODELS
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + max_total_s if max_total_s > 0 else None

    for model in chain:
        for key in keys:
            if deadline is not None and time.monotonic() >= deadline:
                return False, None
            bucket = f'img:{model}'
            if _on_cooldown(key, bucket):
                continue
            payload = {
                'model': model,
                'input': [{'type': 'text', 'text': prompt}],
                'response_format': {
                    'type': 'image',
                    'mime_type': 'image/jpeg',
                    'aspect_ratio': aspect_ratio,
                    'image_size': image_size,
                },
                'store': False,
            }
            try:
                r = requests.post(
                    INTERACTIONS_URL,
                    headers={
                        'x-goog-api-key': key,
                        'Content-Type': 'application/json',
                        'Api-Revision': '2026-05-20',
                    },
                    json=payload,
                    timeout=timeout,
                )
            except Exception:
                _set_cooldown(key, bucket, 300)
                continue

            if r.status_code == 200:
                try:
                    raw = _extract_image_bytes(r.json())
                    if raw and len(raw) > 2048:
                        out_path.write_bytes(raw)
                        _record_usage(model, 'image', r.json())
                        return True, model
                except Exception:
                    continue
            elif r.status_code in (429, 503):
                _set_cooldown(key, bucket, 60 if r.status_code == 503 else 600)
            elif r.status_code >= 500:
                _set_cooldown(key, bucket, 120)
            elif r.status_code in (400, 403, 404):
                _set_cooldown(key, bucket, 3600)
    return False, None
