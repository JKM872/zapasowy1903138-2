"""Competition hierarchy classification and 10-match split analytics.

Pure Python stdlib, zero I/O. Classifies any Livesport/Flashscore competition
into one of six distinct tiers so domestic leagues are never conflated with
national cups, regional/local cups, international club cups, friendlies, or
official national-team tournaments.

Public API:
  - COMP_TYPES
  - classify_competition(comp_name, country='', comp_code='', league_slug='', sport='football')
  - competition_weight(target_type, hist_type, same_comp=False)
  - cup_uncertainty_factor(target_type)
  - summarize_last_n(matches, n=10, target_type='league', target_comp='', sport='football', ref_ts=None, decay=0.88)
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any, Dict, List, Optional, Tuple

COMP_TYPES: Tuple[str, ...] = (
    'league',
    'international_cup',
    'domestic_cup',
    'local_cup',
    'friendly',
    'national_official',
)

_FRIENDLY_PATTERNS = (
    'friendly',
    'friendlies',
    'club friendly',
    'towarzysk',
    'sparing',
    'exhibition',
    'pre-season',
    'preseason',
    'amistoso',
    'amical',
    'amichevol',
    'freundschaft',
    'test game',
    'scrimmage',
    'all-star',
    'all star',
    'winter cup friendly',
    'summer series',
)

# Official national-team competitions (clubs excluded separately)
_NATIONAL_OFFICIAL_PATTERNS = (
    'world cup',
    'mistrzostwa swiata',
    'nations league',
    'liga narodow',
    'euro 20',
    'european championship',
    'mistrzostwa europy',
    'eurobasket',
    'eurovolley',
    'euro - qualification',
    'euro qualification',
    'africa cup of nations',
    'afcon',
    'puchar narodow afryki',
    'copa america',
    'asian cup',
    'puchar azji',
    'gold cup',
    'olympic',
    'igrzyska olimpijskie',
    'fiba world cup',
    'fiba euro',
    'fiba americas',
    'fiba asia',
    'fiba africa',
    'iihf',
    'davis cup',
    'billie jean king cup',
    'fed cup',
    'united cup',
    'laver cup',
    'six nations',
    'rugby championship',
    'autumn nations',
    'world championship',
    'world baseball classic',
    'premier 12',
    'concacaf nations',
    'fifa arab cup',
    'uefa european',
    'championship - qualification',
    'wc qualification',
    'qualifications',
)

_CLUB_INTL_MARKERS = (
    'champions league',
    'liga mistrzow',
    'europa league',
    'liga europy',
    'conference league',
    'liga konferencji',
    'europa conference',
    'uefa youth league',
    'copa libertadores',
    'libertadores',
    'copa sudamericana',
    'sudamericana',
    'recopa sudamericana',
    'caf champions',
    'caf confederation',
    'caf super cup',
    'afc champions',
    'afc cup',
    'concacaf champions',
    'concacaf league',
    'concacaf central',
    'concacaf caribbean',
    'leagues cup',
    'ofc champions',
    'euroleague',
    'euroliga',
    'eurocup',
    'basketball champions league',
    'fiba europe cup',
    'cev champions',
    'cev cup',
    'cev challenge',
    'ehf champions',
    'ehf european',
    'champions hockey league',
    'spengler cup',
    'continental cup',
    'intercontinental cup',
    'club world cup',
    'klubowe mistrzostwa swiata',
    'arab club',
    'asean club',
    'baltic league',
    'aba league',
    'vtb united',
    'bnxt league',
    'alps hockey',
    'ice hockey league',
    'european trophy',
    'nordic league',
    'premier league international',
)

_CONTINENTAL_REGIONS = (
    'europe',
    'europa',
    'africa',
    'afryka',
    'asia',
    'azja',
    'south america',
    'ameryka poludniowa',
    'north & central america',
    'north america',
    'central america',
    'ameryka polnocna',
    'ameryka srodkowa',
    'world',
    'swiat',
    'oceania',
    'australia & oceania',
    'arab',
)

_LOCAL_CUP_PATTERNS = (
    'efl trophy',
    'fa trophy',
    'fa vase',
    'county cup',
    'senior cup',
    'challenge cup',
    'district',
    'regional',
    'landespokal',
    'verbandspokal',
    'bezirkspokal',
    'kreis',
    'okreg',
    'wojewodz',
    'puchar regionalny',
    'state cup',
    'provincial',
    'municipal',
    'local',
    'amateur',
    'paulista',
    'carioca',
    'gaucho',
    'mineiro',
    'baiano',
    'pernambucano',
    'cearense',
    'paranaense',
    'catarinense',
    'goiano',
    'nordeste',
    'copa verde',
    'copa rio',
    'copa paulista',
    'copa santa catarina',
    'division cup',
    'reserve cup',
    'reserves cup',
    'youth cup',
    'u19 cup',
    'u20 cup',
    'u21 cup',
    'u23 cup',
    'trophy',
    'vase',
    'plate',
    'shield',
    'community shield',
    'federacion',
    'federation cup',
    'copa regional',
    'copa del rey juveniles',
    'coppa italia serie c',
    'coppa italia serie d',
    'coppa italia dilettanti',
    'coupe regionale',
    'junior cup',
    'academy cup',
    'charity shield',
    'lower',
    'minor cup',
    'non league',
    'non-league',
    'development cup',
    'premier cup',
    'central league cup',
    'sub-20',
    'sub-19',
    'sub-17',
    'parochial',
    'prefecture',
    'oblast',
    'gubernia',
    'cantonal',
    'departmental',
)

_DOMESTIC_CUP_EXACT = (
    'fa cup',
    'dfb pokal',
    'dfb-pokal',
    'copa del rey',
    'coppa italia',
    'coupe de france',
    'coupe de la ligue',
    'puchar polski',
    'efl cup',
    'carabao cup',
    'league cup',
    'puchar ligi',
    'taca de portugal',
    'taca da liga',
    'knvb beker',
    'croky cup',
    'scottish cup',
    'scottish league cup',
    'ofb cup',
    'schweizer cup',
    'swiss cup',
    'turkish cup',
    'turkiye kupasi',
    'greek cup',
    'mol cup',
    'slovnaft cup',
    'magyar kupa',
    'cupa romaniei',
    'super cup',
    'supercup',
    'superpuchar',
    'supercopa',
    'supercoppa',
    'supercoupe',
    'supertaça',
    'supertaca',
    'dfl supercup',
    'trophee des champions',
    'johan cruyff',
    'nm cup',
    'svenska cupen',
    'pokalen',
    'landspokal',
    'suomen cup',
    'emperor cup',
    'emperors cup',
    'j.league cup',
    'levain cup',
    'kfa cup',
    'korea cup',
    'us open cup',
    'canadian championship',
    'copa argentina',
    'copa do brasil',
    'copa chile',
    'copa colombia',
    'copa mx',
    'copa uruguay',
    'copa ecuador',
    'copa paraguay',
    'copa peru',
    'nedbank cup',
    'mtn 8',
    'telkom knockout',
    'hazfi cup',
    'king cup',
    'kings cup',
    'emir cup',
    'president cup',
    'presidents cup',
    'state of origin',
    'polish cup',
    'czech cup',
    'slovak cup',
    'hungarian cup',
    'romanian cup',
    'bulgarian cup',
    'serbian cup',
    'croatian cup',
    'slovenian cup',
    'ukrainian cup',
    'danish cup',
    'norwegian cup',
    'swedish cup',
    'finnish cup',
    'israeli state cup',
    'toto cup',
    'austrian cup',
    'belgian cup',
    'dutch cup',
    'french cup',
    'italian cup',
    'spanish cup',
    'german cup',
    'portuguese cup',
)

_GENERIC_CUP_TOKENS = (
    'cup',
    'puchar',
    'pokal',
    'coupe',
    'copa',
    'coppa',
    'beker',
    'kupa',
    'kupasi',
    'kup',
    'pokalen',
    'taca',
    'cupa',
    'kubok',
    'pohar',
    'bikar',
    'karikas',
    'kauss',
    'taure',
    'cyp',
)

# Tennis / individual tour events are treated as 'league' (standard competitive play)
_INDIVIDUAL_TOUR_SPORTS = frozenset({
    'tennis', 'table_tennis', 'badminton', 'snooker', 'darts', 'mma', 'boxing', 'beach_volleyball',
})

# Weight matrix: _WEIGHTS[target_type][historical_type]
_WEIGHTS: Dict[str, Dict[str, float]] = {
    'league': {
        'league': 1.00,
        'international_cup': 0.85,
        'domestic_cup': 0.65,
        'local_cup': 0.40,
        'national_official': 0.70,
        'friendly': 0.10,
    },
    'domestic_cup': {
        'domestic_cup': 1.00,
        'league': 0.90,
        'international_cup': 0.85,
        'local_cup': 0.55,
        'national_official': 0.65,
        'friendly': 0.10,
    },
    'local_cup': {
        'local_cup': 1.00,
        'domestic_cup': 0.80,
        'league': 0.75,
        'international_cup': 0.65,
        'national_official': 0.50,
        'friendly': 0.20,
    },
    'international_cup': {
        'international_cup': 1.00,
        'league': 0.85,
        'domestic_cup': 0.60,
        'local_cup': 0.30,
        'national_official': 0.65,
        'friendly': 0.10,
    },
    'national_official': {
        'national_official': 1.00,
        'friendly': 0.35,
        'league': 0.60,
        'international_cup': 0.60,
        'domestic_cup': 0.60,
        'local_cup': 0.60,
    },
    'friendly': {
        'friendly': 0.70,
        'league': 0.80,
        'international_cup': 0.60,
        'domestic_cup': 0.60,
        'local_cup': 0.60,
        'national_official': 0.60,
    },
}

_UNCERTAINTY_FACTOR: Dict[str, float] = {
    'league': 1.00,
    'international_cup': 1.00,
    'national_official': 1.00,
    'domestic_cup': 0.90,
    'local_cup': 0.82,
    'friendly': 0.75,
}


def _fold(text: Any) -> str:
    if not text:
        return ''
    s = unicodedata.normalize('NFKD', str(text)).encode('ascii', 'ignore').decode('ascii')
    return re.sub(r'\s+', ' ', s.lower()).strip()


def _has_any(text: str, patterns: Tuple[str, ...]) -> bool:
    return any(p in text for p in patterns)


def _has_word_token(text: str, tokens: Tuple[str, ...]) -> bool:
    words = set(re.findall(r'[a-z0-9]+', text))
    return any(t in words for t in tokens)


def classify_competition(
    comp_name: str,
    country: str = '',
    comp_code: str = '',
    league_slug: str = '',
    sport: str = 'football',
) -> str:
    """Classify a competition into one of COMP_TYPES."""
    sport_l = (sport or 'football').lower()
    raw_name = _fold(comp_name)
    raw_country = _fold(country)
    raw_slug = _fold(league_slug).replace('-', ' ').replace('/', ' ')
    combined = f'{raw_name} {raw_slug}'.strip()

    # Extract country prefix if encoded in "COUNTRY: League Name"
    if not raw_country and ':' in raw_name:
        prefix, rest = raw_name.split(':', 1)
        raw_country = prefix.strip()
        raw_name = rest.strip()
        combined = f'{raw_name} {raw_slug}'.strip()

    if not combined and not raw_country:
        return 'league'

    # 1. Friendlies / exhibitions (highest priority; "test match" is NOT friendly in rugby/cricket)
    if _has_any(combined, _FRIENDLY_PATTERNS):
        return 'friendly'
    if 'test match' in combined and sport_l not in ('rugby', 'rugby_league', 'cricket'):
        return 'friendly'

    # Individual sports: tour events behave like league unless clearly national team / friendly
    if sport_l in _INDIVIDUAL_TOUR_SPORTS:
        if _has_any(combined, ('davis cup', 'billie jean king', 'fed cup', 'united cup',
                               'world team', 'world championship', 'olympic', 'sudirman',
                               'thomas cup', 'uber cup', 'nations')):
            return 'national_official'
        return 'league'

    # 2. International club cups (before national_official so "Club World Cup" & "Champions League" stay club)
    if _has_any(combined, _CLUB_INTL_MARKERS):
        return 'international_cup'

    is_continental = any(r == raw_country or raw_country.startswith(r) for r in _CONTINENTAL_REGIONS)

    # 3. Official national-team tournaments
    if _has_any(combined, _NATIONAL_OFFICIAL_PATTERNS) and 'club' not in combined and 'klub' not in combined:
        return 'national_official'

    # 4. Local / regional / state / county / reserve / youth / trophy cups
    if _has_any(combined, _LOCAL_CUP_PATTERNS):
        return 'local_cup'
    if 'copa ' in combined and any(st in combined for st in ('paulista', 'carioca', 'gaucho', 'mineiro', 'nordeste', 'verde', 'rio')):
        return 'local_cup'

    # 5. Continental region + cup token (e.g. Africa: Cup, Europe: Challenge)
    if is_continental and (_has_word_token(combined, _GENERIC_CUP_TOKENS) or 'trophy' in combined):
        # Avoid classifying generic "World: World Cup" as club international
        if 'world cup' not in combined and 'nations' not in combined:
            return 'international_cup'

    # 6. Domestic cups & supercups
    if _has_any(combined, _DOMESTIC_CUP_EXACT):
        return 'domestic_cup'
    if _has_word_token(combined, _GENERIC_CUP_TOKENS):
        return 'domestic_cup'

    return 'league'


def competition_weight(target_type: str, hist_type: str, same_comp: bool = False) -> float:
    """Return relevance weight of a historical match's competition type relative to target."""
    t_key = target_type if target_type in _WEIGHTS else 'league'
    h_key = hist_type if hist_type in _WEIGHTS[t_key] else 'league'
    w = _WEIGHTS[t_key][h_key]
    if same_comp and h_key != 'friendly':
        w = min(1.15, w * 1.15)
    return w


def cup_uncertainty_factor(target_type: str) -> float:
    """Pull factor for high-rotation / high-variance competitions (0.75..1.0)."""
    return _UNCERTAINTY_FACTOR.get(target_type, 1.00)


def _compute_momentum(outcomes: List[str]) -> float:
    """Current streak score in [-1.0, +1.0], newest first."""
    if not outcomes:
        return 0.0
    streak = 0
    kind: Optional[str] = None
    for r in outcomes:
        if r == 'W':
            if kind is None:
                kind = 'W'
                streak = 1
            elif kind == 'W':
                streak += 1
            else:
                break
        elif r == 'L':
            if kind is None:
                kind = 'L'
                streak = 1
            elif kind == 'L':
                streak += 1
            else:
                break
        else:
            break
    if kind == 'W':
        return round(min(1.0, 0.3 * streak), 3)
    if kind == 'L':
        return round(-min(1.0, 0.3 * streak), 3)
    return 0.0


def _empty_comp_bucket() -> Dict[str, Any]:
    return {'n': 0, 'w': 0, 'd': 0, 'l': 0, 'gf': 0, 'ga': 0, 'form': []}


def _norm_comp_label(label: Any) -> str:
    return _fold(label)


def summarize_last_n(
    matches: List[Dict[str, Any]],
    n: int = 10,
    target_type: str = 'league',
    target_comp: str = '',
    sport: str = 'football',
    ref_ts: Optional[int] = None,
    decay: float = 0.88,
) -> Dict[str, Any]:
    """Summarize the newest `n` matches with competition-weighted metrics and splits.

    Friendlies are excluded from competitive averages unless ONLY friendlies exist
    in the slice; `friendlies_excluded` records how many were skipped.
    """
    sport_l = (sport or 'football').lower()
    is_hockey = sport_l in ('hockey', 'ice-hockey')
    target_norm = _norm_comp_label(target_comp)

    raw_slice = [m for m in (matches or []) if isinstance(m, dict)][:max(1, n)]

    by_comp_type: Dict[str, Dict[str, Any]] = {
        k: _empty_comp_bucket()
        for k in ('league', 'domestic_cup', 'local_cup', 'international_cup', 'friendly', 'national_official')
    }

    friendlies_excluded = 0
    competitive: List[Dict[str, Any]] = []
    friendlies_only: List[Dict[str, Any]] = []
    retirement_flag = False
    days_since_last: Optional[float] = None
    matches_7d = 0
    matches_14d = 0

    for idx, m in enumerate(raw_slice):
        ct = m.get('comp_type') or classify_competition(
            m.get('competition') or m.get('event') or '',
            m.get('country') or '',
            sport=sport_l,
        )
        if ct not in by_comp_type:
            ct = 'league'

        res = str(m.get('result') or '').upper()[:1]
        if res not in ('W', 'D', 'L'):
            continue

        gf = m.get('gf')
        ga = m.get('ga')
        gf_val = float(gf) if gf is not None else None
        ga_val = float(ga) if ga is not None else None

        bucket = by_comp_type[ct]
        bucket['n'] += 1
        if res == 'W':
            bucket['w'] += 1
        elif res == 'D':
            bucket['d'] += 1
        else:
            bucket['l'] += 1
        if gf_val is not None:
            bucket['gf'] += int(round(gf_val))
        if ga_val is not None:
            bucket['ga'] += int(round(ga_val))
        bucket['form'].append(res)

        if idx == 0 and m.get('retirement'):
            retirement_flag = True

        # Rest / congestion tracking (computed across all actual played fixtures including friendlies)
        ts = m.get('timestamp')
        if ref_ts and ts:
            try:
                delta_days = (float(ref_ts) - float(ts)) / 86400.0
                if delta_days >= 0:
                    if days_since_last is None or delta_days < days_since_last:
                        days_since_last = delta_days
                    if delta_days <= 7.0:
                        matches_7d += 1
                    if delta_days <= 14.0:
                        matches_14d += 1
            except (TypeError, ValueError):
                pass

        if ct == 'friendly':
            friendlies_excluded += 1
            friendlies_only.append({**m, '_ct': ct, '_res': res, '_gf': gf_val, '_ga': ga_val})
        else:
            competitive.append({**m, '_ct': ct, '_res': res, '_gf': gf_val, '_ga': ga_val})

    used = competitive if competitive else friendlies_only
    if not competitive and friendlies_only:
        friendlies_excluded = 0  # kept because no competitive history exists

    wins = draws = losses = ot_wins = ot_losses = 0
    w_res_sum = w_res_den = 0.0
    w_gf_sum = w_ga_sum = w_score_den = 0.0
    gf_list: List[float] = []
    ga_list: List[float] = []
    cs_count = btts_count = o25_count = score_count = 0
    outcomes: List[str] = []

    for i, m in enumerate(used):
        res = m['_res']
        is_ot = bool(m.get('ot'))
        ct = m['_ct']
        hist_comp = _norm_comp_label(m.get('competition') or m.get('event') or '')
        same_comp = bool(target_norm and hist_comp and (target_norm == hist_comp or target_norm in hist_comp or hist_comp in target_norm))

        cw = competition_weight(target_type, ct, same_comp=same_comp)
        tw = (decay ** i) * cw

        outcomes.append(res)
        if res == 'W':
            wins += 1
            if is_ot:
                ot_wins += 1
                pts = 0.75 if is_hockey else 1.0
            else:
                pts = 1.0
        elif res == 'D':
            draws += 1
            pts = 0.45 if sport_l == 'football' else 0.50
        else:
            losses += 1
            if is_ot:
                ot_losses += 1
                pts = 0.35 if is_hockey else 0.0
            else:
                pts = 0.0

        w_res_sum += pts * tw
        w_res_den += tw

        gf_val = m['_gf']
        ga_val = m['_ga']
        if gf_val is not None and ga_val is not None:
            gf_list.append(gf_val)
            ga_list.append(ga_val)
            w_gf_sum += gf_val * tw
            w_ga_sum += ga_val * tw
            w_score_den += tw
            score_count += 1
            if ga_val == 0:
                cs_count += 1
            if gf_val > 0 and ga_val > 0:
                btts_count += 1
            if (gf_val + ga_val) > 2.5:
                o25_count += 1

    # Fatigue penalty (0.0..0.12)
    fatigue_penalty = 0.0
    if sport_l not in ('baseball', 'table_tennis', 'darts'):
        if days_since_last is not None:
            if days_since_last < 2.2:
                fatigue_penalty += 0.05
            elif days_since_last < 3.0:
                fatigue_penalty += 0.025
        if matches_7d >= 3:
            fatigue_penalty += 0.04
        if matches_14d >= 5:
            fatigue_penalty += 0.03
    else:
        # High-cadence sports only penalize extreme doubleheader / back-to-back congestion
        if days_since_last is not None and days_since_last < 0.9:
            fatigue_penalty += 0.02
        if matches_7d >= 6:
            fatigue_penalty += 0.025
    fatigue_penalty = round(min(0.12, fatigue_penalty), 4)

    return {
        'count': len(raw_slice),
        'comp_count': len(used),
        'friendlies_excluded': friendlies_excluded,
        'wins': wins,
        'draws': draws,
        'losses': losses,
        'ot_wins': ot_wins,
        'ot_losses': ot_losses,
        'weighted_win_rate': round(w_res_sum / w_res_den, 4) if w_res_den > 0 else 0.5,
        'weighted_scored': round(w_gf_sum / w_score_den, 3) if w_score_den > 0 else None,
        'weighted_conceded': round(w_ga_sum / w_score_den, 3) if w_score_den > 0 else None,
        'avg_scored': round(sum(gf_list) / score_count, 3) if score_count > 0 else None,
        'avg_conceded': round(sum(ga_list) / score_count, 3) if score_count > 0 else None,
        'goal_diff': int(round(sum(gf_list) - sum(ga_list))) if score_count > 0 else 0,
        'clean_sheet_rate': round(cs_count / score_count, 3) if score_count > 0 else None,
        'btts_rate': round(btts_count / score_count, 3) if score_count > 0 else None,
        'over25_rate': round(o25_count / score_count, 3) if score_count > 0 else None,
        'momentum': _compute_momentum(outcomes),
        'retirement_flag': retirement_flag,
        'days_since_last': round(days_since_last, 1) if days_since_last is not None else None,
        'matches_7d': matches_7d,
        'matches_14d': matches_14d,
        'fatigue_penalty': fatigue_penalty,
        'by_comp_type': by_comp_type,
    }


__all__ = [
    'COMP_TYPES',
    'classify_competition',
    'competition_weight',
    'cup_uncertainty_factor',
    'summarize_last_n',
]
