"""Kategoria TOP â€” pereĹ‚ki wybrane spoĹ›rĂłd zakwalifikowanych Grade A/B.

Zasada: typowana druĹĽyna DOMINUJE rywala we wszystkim, co mamy:
  * forma ogĂłlna (ostatnie 5) â€” wiÄ™cej punktĂłw niĹĽ rywal,
  * forma u siebie / na wyjeĹşdzie â€” nie gorsza niĹĽ rywala,
  * H2H â€” typowana strona wygraĹ‚a wiÄ™cej (albo brak H2H),
  * Forebet, scoring i rynek wskazujÄ… tÄ™ samÄ… stronÄ™ (kurs â‰¤ kurs rywala),
  * Fan Vote, jeĹ›li jest â€” wiÄ™kszoĹ›Ä‡ za typowanÄ… stronÄ….
PiĹ‚ka: kurs na typowanÄ… druĹĽynÄ™ â‰Ą 2.0 (TOP_MIN_ODDS_FOOTBALL).

UĹĽycie: python tools/top_picks.py [YYYY-MM-DD] [--grades A,B]
"""
from __future__ import annotations

import glob
import json
import os
import sys
from datetime import date
from typing import Any, Dict, List, Optional

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
import russia_filter  # noqa: E402
import h2h_summary  # noqa: E402


def h2h_texts(m: Dict[str, Any], team: Optional[str] = None) -> tuple:
    """(line, last) readable H2H for a normalised match; integer W-D-L."""
    h2h = m.get('h2h') if isinstance(m.get('h2h'), dict) else {}
    home, away = m.get('homeTeam') or '', m.get('awayTeam') or ''
    s = h2h if h2h.get('edge') else h2h_summary.summarize(
        h2h.get('meetings') or m.get('h2h_last5'), home, away)
    if not s.get('edge') and h2h.get('total'):
        # Older JSON without meetings: integer counts + last meeting fields.
        hw, aw, tot = (int(h2h.get('homeWins') or 0), int(h2h.get('awayWins') or 0),
                       int(h2h.get('total') or 0))
        dr_raw = h2h.get('draws')
        has_real = (
            (hw + aw > 0)
            or (dr_raw is not None and int(dr_raw) > 0)
            or bool(h2h.get('lastScore') or h2h.get('lastDate'))
        )
        if tot and has_real:
            dr = max(tot - hw - aw, 0)
            sc = h2h_summary._SCORE.search(str(h2h.get('lastScore') or ''))
            ls = f"{sc.group(1)}-{sc.group(2)}" if sc else str(h2h.get('lastScore') or '')
            s = {'edge': {'team': home if hw > aw else (away if aw > hw else 'even'),
                          'wins': hw, 'draws': dr, 'losses': aw, 'even': hw == aw},
                 'last': {'date': h2h_summary.norm_date(h2h.get('lastDate')), 'score': ls,
                          'winner': '', 'home': '', 'away': ''}}
            return (h2h_summary.format_line(s, home, away, team),
                    f"{s['last']['date']} {ls}".strip() or h2h_summary.NO_H2H)
    return (h2h_summary.format_line(s, home, away, team),
            h2h_summary.last_line(s) if s.get('last') else h2h_summary.NO_H2H)
from tools import best_price, league_tier, pricing, pro_vault, staking, top_rules  # noqa: E402

# Learned segment rules (outputs/top_rules.json, tools/top_rules.py); a missing,
# stale or invalid file logs "WARNING rules fallback" and gives the safe gate.
RULES = top_rules.load()
MIN_ODDS = {'football': float(os.getenv('TOP_MIN_ODDS_FOOTBALL', '2.0'))}
# Wykluczenia sportów ze słabym bilansem historycznym (handball -17.9%, baseball -41.6%).
EXCLUDED_SPORTS = {s.strip() for s in os.getenv('TOP_EXCLUDED_SPORTS', 'handball,baseball').split(',') if s.strip()}
# Górny limit kursu 2-way: powyżej 2.20 historyczny bilans TOP to -17.8% (Grade A: -72.5%).
MAX_ODDS2 = float(os.getenv('TOP_MAX_ODDS2', '2.20'))
# Grade A minimum 2-way price: sub-1.35 favorites lost -14.0% ROI on TOP Grade A.
GRADE_A_MIN_ODDS2 = float(os.getenv('TOP_GRADE_A_MIN_ODDS2', '1.35'))
# Block publishing a Grade A pick if sharp Pinnacle already drifted strongly against it.
GRADE_A_MAX_ADVERSE_CLV_PCT = float(os.getenv('TOP_GRADE_A_MAX_ADVERSE_CLV_PCT', '-6.0'))
# Data-proven Grade A TOP filters: tennis (-9.9% ROI) excluded from Grade A;
# volleyball away (-37.5% ROI) and basketball away (-38% ROI) blocked while HOME stays (+9.4% / +19.3%).
GRADE_A_EXCLUDED_SPORTS = {
    s.strip().lower() for s in os.getenv('TOP_GRADE_A_EXCLUDED_SPORTS', 'tennis').split(',') if s.strip()
}
GRADE_A_HOME_ONLY_SPORTS = {
    s.strip().lower() for s in os.getenv('TOP_GRADE_A_HOME_ONLY_SPORTS', 'volleyball,basketball').split(',') if s.strip()
}
# Piłka nożna: Grade A na plusie (+5.4% ROI), Grade B traciło -11.9% (-19.94u).
FOOTBALL_GRADES = tuple(g.strip().upper() for g in os.getenv('TOP_FOOTBALL_GRADES', 'A').split(',') if g.strip())
# Backtest 2026-09-12..10-22 (1 714 settled qualified matches, split in halves):
#   old rules  (A/B, 3 wins of 5): 131 picks, 3.9/day, ROI +24.9% (+18.6% at -5% odds)
#   relaxed    (A/B/C, 2 of 5)   : 370 picks, 10/day,  ROI +22.9% (+16.7% at -5% odds)
# The added picks earned on their own in BOTH halves (+43.9% / +15.0%), except
# basketball, where the extra picks were flat after a realistic price
# (-0.2%) — so basketball keeps the old, stricter rules.
MIN_WINS = int(os.getenv('TOP_MIN_WINS', '3'))
DEFAULT_GRADES = tuple(g for g in os.getenv('TOP_GRADES', 'A,B').split(',') if g)
# Budżet czasu (od startu procesu): po nim bez wywołań sieciowych (Fan Vote,
# absencje, best price), analityk tylko z zapasem TOP_ANALYST_BUDGET_S.
_T0 = __import__('time').monotonic()
BUILD_BUDGET_S = float(os.getenv('TOP_BUILD_BUDGET_S', '1500'))
ANALYST_BUDGET_S = float(os.getenv('TOP_ANALYST_BUDGET_S', '300'))


def budget_left() -> float:
    return BUILD_BUDGET_S - (__import__('time').monotonic() - _T0)
STRICT_SPORTS = {s for s in os.getenv('TOP_STRICT_SPORTS', 'basketball').split(',') if s}
STRICT_MIN_WINS = 3
STRICT_GRADES = ('A', 'B')
PTS = {'W': 3, 'D': 1, 'L': 0}


def _pts(form: Optional[List[str]]) -> Optional[int]:
    f = [x for x in (form or []) if x in PTS]
    return sum(PTS[x] for x in f[:5]) if len(f) >= 3 else None


def evaluate(m: Dict[str, Any], sport: str, day: Optional[str] = None,
             apply_rules: bool = True) -> Optional[Dict[str, Any]]:
    """None = nie TOP, inaczej dict z uzasadnieniem.

    ``apply_rules=False`` gives the pre-rules gates only (tools/top_rules.py
    replays them as the "before" set); ``day`` lets the pick carry kickoffUtc.
    """
    # Dane z poprzedniego sezonu (recency w forebet_pipeline): mało meczów w
    # sezonie, model daleko od rynku, albo forma ogólna sprzeczna z sezonową.
    if m.get('earlySeason') or m.get('staleModel') or m.get('seasonFormConflict'):
        return None
    if apply_rules and sport in EXCLUDED_SPORTS:
        return None
    if apply_rules and sport == 'football' and FOOTBALL_GRADES:
        if str(m.get('predictionGrade') or '').upper() not in FOOTBALL_GRADES:
            return None
    strict = sport in STRICT_SPORTS
    if strict and (m.get('predictionGrade') or '') not in STRICT_GRADES:
        return None
    min_wins = STRICT_MIN_WINS if strict else MIN_WINS
    pick = (m.get('scoring') or {}).get('pick')
    if pick not in ('1', '2'):
        return None
    fb = m.get('forebet') or {}
    if fb.get('prediction') != pick:
        return None
    me, op = ('home', 'away') if pick == '1' else ('away', 'home')
    odds = m.get('odds') or {}
    o_me, o_op = odds.get(me), odds.get(op)
    if not o_me or not o_op or float(o_me) > float(o_op):
        return None
    if float(o_me) < MIN_ODDS.get(sport, 0):
        return None

    # Dominacja liczona ze WSZYSTKICH dostępnych sygnałów (Forebet, forma,
    # forma u siebie/wyjazd, H2H, SofaScore Fan Vote, model). Każdy sygnał
    # musi być za typem albo neutralny — żaden nie może być przeciw — i
    # większość musi być wyraźnie za. Brak danego sygnału nie odrzuca meczu.
    form = m.get('form') or {}
    h2h = m.get('h2h') or {}
    ss = m.get('sofascore') or {}
    signals: Dict[str, int] = {}   # +1 za, 0 neutralnie, -1 przeciw

    def _cmp(a, b):
        if a is None or b is None:
            return None
        return 1 if a > b else (-1 if a < b else 0)

    fp_me = fb.get('homeProb' if me == 'home' else 'awayProb')
    fp_op = fb.get('awayProb' if me == 'home' else 'homeProb')
    signals['forebet'] = _cmp(fp_me, fp_op)
    p_me, p_op = _pts(form.get(me)), _pts(form.get(op))
    signals['forma'] = _cmp(p_me, p_op)
    v_me = _pts(form.get('homeAtHome' if me == 'home' else 'awayAtAway'))
    v_op = _pts(form.get('awayAtAway' if me == 'home' else 'homeAtHome'))
    signals['forma_dom_wyj'] = _cmp(v_me, v_op)
    if h2h.get('effectiveTotal') is not None:
        # H2H ważone wiekiem; same stare spotkania = brak H2H (neutralnie).
        w_me = h2h.get('homeWinsEff' if me == 'home' else 'awayWinsEff') or 0
        w_op = h2h.get('awayWinsEff' if me == 'home' else 'homeWinsEff') or 0
        has_h2h = (h2h.get('effectiveTotal') or 0) > 0
    else:
        w_me = h2h.get('homeWins' if me == 'home' else 'awayWins') or 0
        w_op = h2h.get('awayWins' if me == 'home' else 'homeWins') or 0
        has_h2h = bool(h2h.get('total'))
    signals['h2h'] = _cmp(w_me, w_op) if has_h2h else None
    if ss.get('found'):
        fv_me = ss.get('homeProb' if me == 'home' else 'awayProb') or 0
        signals['fanvote'] = 1 if fv_me > 55 else (-1 if fv_me < 45 else 0)
    sp = (m.get('scoring') or {}).get('prob')
    signals['model'] = None if sp is None else (1 if sp >= 55 else (-1 if sp < 45 else 0))

    # Wnioski z rozliczenia 17.10:
    # (a) faworyt musi mieć min. 3 wygrane z 5 — ogólnie I u siebie/na wyjeździe
    #     (Pribram 1-4 przegrał mimo rywala 0-5),
    # (b) koszykówka: nie typujemy gości z bilansem wyjazdowym 2-3 lub gorszym,
    #     chyba że gospodarz u siebie ma 0-5 (Gaziantep, Maia, Oradea, Avenida).
    def _wins(f):
        f = [x for x in (f or []) if x in PTS][:5]
        return sum(1 for x in f if x == 'W') if len(f) >= 3 else None
    venue_me = form.get('homeAtHome' if me == 'home' else 'awayAtAway')
    venue_op = form.get('awayAtAway' if me == 'home' else 'homeAtHome')
    if (_wins(form.get(me)) or 0) < min_wins:
        return None
    if _wins(venue_me) is not None and _wins(venue_me) < min_wins:
        return None
    if sport == 'basketball' and me == 'away':
        if (_wins(venue_me) or 0) <= 2 and _wins(venue_op) != 0:
            return None

    if m.get('nationalFriendly') is True:    # sparing reprezentacji — pomijamy
        return None

    have = {k: v for k, v in signals.items() if v is not None}
    if not have or any(v < 0 for v in have.values()):
        return None
    if 'forma' not in have or have['forma'] <= 0:   # forma musi być lepsza
        return None
    if sum(1 for v in have.values() if v > 0) < max(3, round(len(have) * 0.75)):
        return None

    try:
        from tools import injuries as _inj
    except Exception:
        _inj = None
    # Absencje: odrzucamy tylko gdy typowana strona traci więcej niż rywal.
    if _inj and _inj.excludes(m, me):
        return None

    team = m.get('homeTeam') if me == 'home' else m.get('awayTeam')

    def _f(x):
        return ''.join(x) if isinstance(x, list) else (x or '')
    season_form = ((_f(form.get('homeSeason' if me == 'home' else 'awaySeason')) + ' / '
                    + _f(form.get('awaySeason' if me == 'home' else 'homeSeason')))
                   if (form.get('homeSeason') is not None or form.get('awaySeason') is not None)
                   else '')
    out = {
        'sport': sport, 'time': m.get('time'), 'league': m.get('league'),
        'match': f"{m.get('homeTeam')} vs {m.get('awayTeam')}", 'pick': team,
        'odds': float(o_me), 'grade': m.get('predictionGrade'),
        'score': (m.get('scoring') or {}).get('prob'),
        'form': f"{''.join(form.get(me) or [])} ({p_me} pkt) vs {''.join(form.get(op) or [])} ({p_op} pkt)",
        'h2h': h2h_texts(m, team)[0],
        'h2hLast': h2h_texts(m, team)[1],
        'fanvote': f"{ss.get('homeProb' if me == 'home' else 'awayProb')}%" if ss.get('found') else 'brak',
        'signals': f"{sum(1 for v in have.values() if v > 0)}/{len(have)} za",
        'seasonForm': season_form,
        'category': m.get('category'),
        'formBlock': _form_block(m),
        **(_inj.fields(m) if _inj else {}),
    }
    if not apply_rules:
        return out
    return _apply_rules(out, m, sport, me, odds, day)


def _apply_rules(out: Dict[str, Any], m: Dict[str, Any], sport: str, me: str,
                 odds: Dict[str, Any], day: Optional[str]) -> Optional[Dict[str, Any]]:
    """Rules gate (design K1/K5): None when the segment is excluded, else the
    pick with odds2/oddsMarket/segment/floorOdds/pCal/stakePct/kickoffUtc."""
    o2, market = pricing.side_price(odds, sport, me)
    o2 = float(o2 or out['odds'])
    if MAX_ODDS2 > 0 and o2 > MAX_ODDS2:
        return None
    grade = (m.get('predictionGrade') or '').upper()
    sport_l = str(sport or '').strip().lower()
    if grade == 'A' and sport_l in GRADE_A_EXCLUDED_SPORTS:
        return None
    if grade == 'A' and sport_l in GRADE_A_HOME_ONLY_SPORTS and me != 'home':
        return None
    if grade == 'A' and GRADE_A_MIN_ODDS2 > 0 and o2 < GRADE_A_MIN_ODDS2:
        return None
    # Learned rules decide only when outputs/top_rules.json says enforcement.enforce
    # (holdout >= 3 picks/day and ROI -5% > 0); else the safe gate decides and the
    # learned decision is just recorded (top_rules.gate, mode shadow/fallback).
    d = top_rules.gate(RULES, sport, o2, me, grade, league_tier.tier(m, sport))
    if d['decision'] != 'allow':
        return None
    out.update({
        'odds2': o2, 'oddsMarket': market, 'segment': d['segment'],
        'rulesMode': d['mode'], 'learnedDecision': d['learnedDecision'],
        'learnedSegment': d['learnedSegment'],
        'floorOdds': d['floorOdds'] or 1.0, 'pCal': d['pCal'],
        'stakePct': staking.stake_pct(grade, d['pCal'], o2),
        # Forebet time read per sport (pricing.FOREBET_TZ_BY_SPORT); replaced by
        # an explicit source kickoff when best_price finds one.
        'kickoffUtc': pricing.parse_kickoff(day, m.get('time'), [m.get('kickoffUtc')], sport) if day else None,
        'kickoffApprox': not m.get('kickoffUtc'),
    })
    from tools import injuries
    ev = injuries.event_from_row(m)
    if ev:
        out['sofascoreEventId'], out['sofascoreOrientation'] = ev
    return out


def _live_withdrawn(day: str) -> set:
    """Keys withdrawn by the live job (vault or results/top_live_<day>.json); none when missing."""
    live = None
    if pro_vault.is_vault_active():
        v_path = os.path.join(ROOT, 'results', 'vault', f'top_live_{day}.enc')
        dec = pro_vault.read_vault(v_path)
        if isinstance(dec, dict):
            live = dec
    if live is None:
        p = os.path.join(ROOT, 'results', f'top_live_{day}.json')
        if not os.path.exists(p):
            return set()
        try:
            live = json.load(open(p, encoding='utf-8-sig'))
        except Exception as e:
            print(f"WARNING top_live_{day}.json unreadable ({type(e).__name__}) – no live withdrawals",
                  file=sys.stderr)
            return set()
    if not isinstance(live, dict):
        return set()
    return {k for k, v in live.items() if isinstance(v, dict) and v.get('withdrawn')}


def withdraw_published(old: List[Dict[str, Any]], day: str, rec_of, note_of, now) -> None:
    """Mark published picks withdrawn on a top_block availability record, but only
    before kick-off: after kick-off the pick counts in the record (design K3)."""
    for r in old:
        rec = rec_of(r)
        if not (rec and rec.get('top_block')) or r.get('withdrawn'):
            continue
        ko = pricing._parse_ts(r.get('kickoffUtc')
                               or pricing.parse_kickoff(day, r.get('time'), None, r.get('sport')))
        if ko is None or now >= ko:
            print(f"   ⏱ TOP not withdrawn (kick-off passed or unknown): {r.get('match')}")
            continue
        r['withdrawn'] = True
        r['withdrawReason'] = note_of(rec) or 'Key player absences'
        r['withdrawKind'] = 'availability'
        r['withdrawnAt'] = now.strftime('%Y-%m-%dT%H:%M:%SZ')
        print(f"   🚑 TOP wycofany (absencje): {r.get('match')} — {r['withdrawReason']}")


def select_new(picks: List[Dict[str, Any]], old: List[Dict[str, Any]],
               day: str) -> List[Dict[str, Any]]:
    """Picks not yet published today, minus live withdrawals, through the floor gate."""
    known = {_key(r) for r in old}
    # Withdrawn by the live job (pre-kickoff check) => never published again.
    live_out = _live_withdrawn(day)
    new = []
    for r in picks:
        if _key(r) in known:
            continue
        if _key(r) in live_out:
            print(f"   🚫 TOP not re-added (withdrawn live): {r.get('match')}")
            continue
        new.append(r)
    return publish_gate(new, day)


def publish_gate(new: List[Dict[str, Any]], day: str) -> List[Dict[str, Any]]:
    """New picks only: best price, never below floorOdds, stake at the price we get."""
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    out = []
    for r in new:
        bp = (best_price.best_price(r, day) if budget_left() > 0 else
              {'bestOdds': None, 'bestOddsSource': None, 'bestOddsAt': None,
               'booksCount': 0, 'kickoff': None})
        price = bp['bestOdds'] or r.get('odds2') or r['odds']
        is_grade_a = str(r.get('grade') or '').upper() == 'A'
        floor = float(r.get('floorOdds') or 1.0)
        if is_grade_a and GRADE_A_MIN_ODDS2 > 0:
            floor = max(floor, GRADE_A_MIN_ODDS2)
        if price < floor:
            print(f"   ⛔ TOP below floor: {r.get('match')} {price:.2f} < {floor:.2f}")
            continue
        if is_grade_a and GRADE_A_MAX_ADVERSE_CLV_PCT < 0:
            pin_q = (bp.get('quotes') or {}).get('pinnacle')
            pub_o2 = r.get('odds2') or r.get('odds')
            if pin_q and pub_o2 and float(pin_q) > 1.0 and float(pub_o2) > 1.0:
                drift_clv = round((float(pub_o2) / float(pin_q) - 1.0) * 100.0, 1)
                if drift_clv <= GRADE_A_MAX_ADVERSE_CLV_PCT:
                    print(
                        f"   ⛔ TOP Grade A adverse sharp drift: {r.get('match')} "
                        f"{float(pub_o2):.2f} -> Pinnacle {float(pin_q):.2f} (CLV {drift_clv:+.1f}%)"
                    )
                    continue
        r.update({k: bp[k] for k in ('bestOdds', 'bestOddsSource', 'bestOddsAt', 'booksCount')})
        k = pricing.parse_kickoff(day, None, [bp['kickoff']], r.get('sport')) if bp.get('kickoff') else None
        if k:
            r['kickoffUtc'], r['kickoffApprox'] = k, False
        p_for_stake = r.get('pCal')
        if p_for_stake is None and is_grade_a:
            p_for_stake = staking.grade_a_prior_pcal(r.get('sport'))
        r['stakePct'] = staking.stake_pct(r.get('grade'), p_for_stake, price)
        r['publishedAt'] = now
        out.append(r)
    return out


def _form_block(m: Dict[str, Any]) -> str:
    """Wspólny blok 'Forma' / 'Sezon' (form_schema) jako tekst wieloliniowy."""
    try:
        if ROOT not in sys.path:
            sys.path.insert(0, ROOT)
        import form_schema
        return '\n'.join(form_schema.form_lines(
            form_schema.block_from_json(m.get('form')), m.get('homeTeam') or '',
            m.get('awayTeam') or ''))
    except Exception:
        return ''


def _without_russia(ms: List[Dict[str, Any]], sport: str) -> List[Dict[str, Any]]:
    """Bez lig, klubów i reprezentacji Rosji w sportach drużynowych (także
    kody lig Forebet RU1/RU2/RU4/RUW/RUC; plik z danymi mógł je zachować)."""
    return russia_filter.filter_rows(ms, 'league', 'country', 'homeTeam', 'awayTeam',
                                     label=f'TOP {sport}', sport=sport)


def _engine_match_files(day: str) -> List[tuple]:
    """Return sorted (sport, path) pairs for both *_forebet.json and *_pickly.json."""
    out: List[tuple] = []
    for suffix in ('_forebet.json', '_pickly.json'):
        prefix = f'matches_{day}_'
        for p in sorted(glob.glob(os.path.join(ROOT, 'results', f'{prefix}*{suffix}'))):
            base = os.path.basename(p)
            sport = base[len(prefix):-len(suffix)]
            out.append((sport, p))
    return sorted(out, key=lambda x: (x[0], x[1]))


def collect(day: str, grades=DEFAULT_GRADES) -> List[Dict[str, Any]]:
    out = []
    seen = set()
    for sport, p in _engine_match_files(day):
        if sport in EXCLUDED_SPORTS:
            continue
        try:
            ms = json.load(open(p, encoding='utf-8-sig')).get('matches') or []
        except Exception:
            continue
        for m in _without_russia(ms, sport):
            k = (sport, str(m.get('homeTeam') or '').lower(), str(m.get('awayTeam') or '').lower())
            if k in seen:
                continue
            if m.get('qualifies') and (m.get('predictionGrade') or '') in grades:
                r = evaluate(m, sport, day)
                if r:
                    seen.add(k)
                    out.append(r)
    return sorted(out, key=lambda r: (r['time'] or '99:99'))


def enrich_fanvote(m: Dict[str, Any], sport: str, day: str) -> None:
    """Dociągnij Fan Vote z SofaScore (przez przekaźnik), gdy go brak."""
    ss = m.get('sofascore') or {}
    if ss.get('found'):
        return
    try:
        sys.path.insert(0, ROOT)
        import sofascore_fanvote as fv
        from forebet_pipeline import _orient_fan_vote
        v = fv.get_fan_vote(m.get('homeTeam'), m.get('awayTeam'), sport, day)
        _orient_fan_vote(v, m.get('homeTeam'), m.get('awayTeam'), day)
        _remember_event(v, sport, m)
        if v.get('sofascore_found'):
            m['sofascore'] = {'found': True, 'votes': v.get('sofascore_total_votes'),
                              'homeProb': v.get('sofascore_home_win_prob'),
                              'awayProb': v.get('sofascore_away_win_prob')}
    except Exception as e:
        print(f"   ⚠️ Fan Vote {m.get('homeTeam')}: {type(e).__name__}")


def _remember_event(v: Dict[str, Any], sport: str, m: Dict[str, Any]) -> None:
    """Zweryfikowane zdarzenie Fan Vote -> do pobrania absencji bez szukania."""
    import re
    hit = re.search(r'/match/(\d+)', str(v.get('sofascore_url') or ''))
    if hit and v.get('sofascore_orientation') in ('direct', 'reversed'):
        from tools import injuries
        injuries.remember_event(sport, m.get('homeTeam'), m.get('awayTeam'),
                                int(hit.group(1)), v['sofascore_orientation'])


def enrich_injuries(m: Dict[str, Any], sport: str, day: str, side: Optional[str] = None) -> None:
    """Absencje dla kandydata TOP/Twierdzy; błąd => brak danych."""
    try:
        if ROOT not in sys.path:
            sys.path.insert(0, ROOT)
        from tools import injuries
        if side is None:
            side = 'away' if (m.get('scoring') or {}).get('pick') == '2' else 'home'
        injuries.attach(m, sport, day, side)
    except Exception as e:
        print(f"   ⚠️ Absencje {m.get('homeTeam')}: {type(e).__name__}")


def collect_enriched(day: str, grades=DEFAULT_GRADES) -> List[Dict[str, Any]]:
    """Jak collect(), ale kandydatom bez Fan Vote dociąga go przed oceną."""
    out = []
    seen = set()
    for sport, p in _engine_match_files(day):
        if sport in EXCLUDED_SPORTS:
            continue
        try:
            ms = json.load(open(p, encoding='utf-8-sig')).get('matches') or []
        except Exception:
            continue
        for m in _without_russia(ms, sport):
            k = (sport, str(m.get('homeTeam') or '').lower(), str(m.get('awayTeam') or '').lower())
            if k in seen:
                continue
            if not (m.get('qualifies') and (m.get('predictionGrade') or '') in grades):
                continue
            if not evaluate(m, sport, day):     # bez szans — nie pytamy SofaScore
                continue
            if budget_left() > 0:
                enrich_fanvote(m, sport, day)
                enrich_injuries(m, sport, day)
            r = evaluate(m, sport, day)
            if r:
                seen.add(k)
                out.append(r)
    return sorted(out, key=lambda r: (r['time'] or '99:99'))


RECENCY_FLAGS = ('earlySeason', 'staleModel', 'seasonFormConflict')
TEAM_MATCH_MIN = 0.5


def recency_flagged(day: str) -> List[tuple]:
    """(sport, home, away) meczów z flagą recency na dany dzień."""
    out = []
    seen = set()
    for sport, p in _engine_match_files(day):
        try:
            ms = json.load(open(p, encoding='utf-8-sig')).get('matches') or []
        except Exception:
            continue
        for m in ms:
            if any(m.get(k) for k in RECENCY_FLAGS):
                k = (sport, m.get('homeTeam') or '', m.get('awayTeam') or '')
                if k not in seen:
                    seen.add(k)
                    out.append(k)
    return out


def _overlap(a: str, b: str) -> float:
    # Ten sam matcher nazw co pipeline (Forebet vs Livesport: „Sydney” vs
    # „Sydney Kings”, sufiksy K/W); recency ma zapasowy, gdy import zawiedzie.
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    if 'forebet_pipeline' not in sys.modules:
        try:
            import forebet_pipeline  # noqa: F401  (rejestruje _name_overlap)
        except Exception:
            pass
    import recency
    return recency.name_overlap(a or '', b or '')


def is_flagged(flagged: List[tuple], sport: str, home: str, away: str) -> bool:
    """Czy mecz (dowolna nazwa / orientacja) jest na liście flag recency."""
    for s, fh, fa in flagged:
        if s != sport:
            continue
        if ((_overlap(home, fh) >= TEAM_MATCH_MIN and _overlap(away, fa) >= TEAM_MATCH_MIN)
                or (_overlap(home, fa) >= TEAM_MATCH_MIN and _overlap(away, fh) >= TEAM_MATCH_MIN)):
            return True
    return False


def drop_flagged(rows: List[Dict[str, Any]], day: str) -> List[Dict[str, Any]]:
    """Usuń z zapisanych TOP mecze, które w bieżących danych mają flagę recency."""
    flagged = recency_flagged(day)
    if not flagged:
        return rows
    out = []
    for r in rows:
        home, _, away = str(r.get('match') or '').partition(' vs ')
        if is_flagged(flagged, r.get('sport'), home, away):
            print(f"   ➖ TOP usunięty (recency): {r.get('match')}")
            continue
        out.append(r)
    return out


def _key(r: Dict[str, Any]) -> str:
    return f"{r['sport']}|{r['match']}"


def _top_vault_path(day: str) -> str:
    return os.path.join(ROOT, 'results', 'vault', f'top_{day}.enc')


def _load_top_day(day: str) -> List[Dict[str, Any]]:
    """Read a day's TOP picks — prefers decrypted Pro vault, falls back to plaintext JSON."""
    dec = pro_vault.read_vault(_top_vault_path(day))
    if isinstance(dec, list):
        return dec
    p = os.path.join(ROOT, 'results', f'top_{day}.json')
    if os.path.exists(p):
        try:
            data = json.load(open(p, encoding='utf-8-sig'))
            if isinstance(data, list):
                return data
        except Exception:
            pass
    return []


def _save_top_day(day: str, merged: List[Dict[str, Any]]) -> None:
    """Persist TOP picks: encrypt full payload to vault & redact public JSON when PICKLY_DATA_KEY is active."""
    out_p = os.path.join(ROOT, 'results', f'top_{day}.json')
    if pro_vault.is_vault_active():
        pro_vault.write_vault(_top_vault_path(day), merged)
        public_payload = pro_vault.redact_top_picks_for_public(merged)
        with open(out_p, 'w', encoding='utf-8') as fh:
            json.dump(public_payload, fh, ensure_ascii=False, indent=1)
        print(f"   🔐 Pro Vault: zapisano zaszyfrowane results/vault/top_{day}.enc + zanonimizowano publiczny JSON")
    else:
        with open(out_p, 'w', encoding='utf-8') as fh:
            json.dump(merged, fh, ensure_ascii=False, indent=1)


def write_excel(day: str) -> Optional[str]:
    """results/TOP.xlsx — arkusz „Do gry” (dzisiaj) + „Wszystkie” (historia)."""
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill
    except ImportError:
        print('   ⚠️ brak openpyxl — pomijam Excel')
        return None
    hist = []
    days_seen = sorted({
        os.path.basename(p)[4:-5]
        for p in glob.glob(os.path.join(ROOT, 'results', 'top_*.json'))
    } | {
        os.path.basename(p)[4:-4]
        for p in glob.glob(os.path.join(ROOT, 'results', 'vault', 'top_*.enc'))
    })
    for d in days_seen:
        for r in _load_top_day(d):
            if isinstance(r, dict) and not r.get('vaultLocked'):
                hist.append({'date': d, **r})
    cols = [('date', 'Data'), ('time', 'Godz.'), ('sport', 'Sport'), ('league', 'Liga'),
            ('match', 'Mecz'), ('pick', 'Typ'), ('odds', 'Kurs'), ('grade', 'Grade'),
            ('score', 'Score'), ('signals', 'Sygnały za'), ('form', 'Forma'),
            ('h2h', 'H2H'), ('fanvote', 'Fan Vote'), ('stars', 'Siła'),
            ('seasonForm', 'Forma sezon')]
    wb = Workbook()
    hdr_fill = PatternFill('solid', fgColor='FFD966')
    for title, rows in (('Do gry', [r for r in hist if r['date'] == day]),
                        ('Wszystkie', list(reversed(hist)))):
        ws = wb.active if title == 'Do gry' else wb.create_sheet(title)
        ws.title = title
        ws.append([c[1] for c in cols])
        for c in ws[1]:
            c.font, c.fill = Font(bold=True), hdr_fill
        for r in rows:
            full = str(r.get('signals', '')).split('/')
            r['stars'] = '⭐⭐⭐' if len(full) == 2 and full[0] == full[1].split()[0] else '⭐⭐'
            ws.append([r.get(k) for k, _ in cols])
        ws.freeze_panes = 'A2'
        ws.auto_filter.ref = ws.dimensions
        for col, w in zip('ABCDEFGHIJKLMNO', (11, 7, 11, 16, 38, 24, 7, 7, 7, 10, 34, 7, 9, 7, 14)):
            ws.column_dimensions[col].width = w
    out = os.path.join(ROOT, 'results', 'TOP.xlsx')
    wb.save(out)
    print(f"   📊 Excel: {out} ({len(hist)} TOP w historii)")
    return out


def _analyst_html(analyst: Optional[List[Dict[str, Any]]]) -> str:
    try:
        if ROOT not in sys.path:
            sys.path.insert(0, ROOT)
        from tools.ai_analyst import html_section
        return html_section(analyst or [])
    except Exception:
        return ''


def _analyst_saved(day: str) -> List[Dict[str, Any]]:
    try:
        from tools.ai_analyst import load
        return load(day)
    except Exception:
        return []


def run_analyst(day: str, merged: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Analityk AI na TOP + Twierdza; każdy błąd => []."""
    try:
        if ROOT not in sys.path:
            sys.path.insert(0, ROOT)
        from tools import ai_analyst
        try:
            from tools.daily_digest import twierdza
            tw = twierdza(day)
        except Exception as e:
            print(f"   ⚠️ Twierdza dla analityka: {type(e).__name__}")
            tw = []
        return ai_analyst.run(day, merged, tw)
    except Exception as e:
        print(f"   ⚠️ Analityk AI: {type(e).__name__}")
        return []


def _pick_lines(r: Dict[str, Any], day: str) -> List[str]:
    try:
        import odds_movement as om
        h, _, a = str(r.get('match') or '').partition(' vs ')
        return om.mail_lines(day, r.get('sport') or '', h, a, om.side_of_pick(r.get('pick'), h, a))
    except Exception:
        return []


def send_email(picks: List[Dict[str, Any]], day: str, attach: Optional[str] = None,
               new_count: Optional[int] = None,
               analyst: Optional[List[Dict[str, Any]]] = None,
               subject_suffix: str = '') -> bool:
    import smtplib
    from email.mime.text import MIMEText
    from html import escape
    to, frm, pw = (os.getenv('EMAIL_RECIPIENT'), os.getenv('EMAIL_SENDER'),
                   os.getenv('EMAIL_PASSWORD'))
    if not (to and frm and pw):
        print('   ℹ️ Mail TOP pominięty (brak EMAIL_*)')
        return False
    def row(r):
        if r.get('withdrawn'):
            return (f"<tr><td colspan='11'><s>{escape(str(r.get('time')))} {escape(str(r.get('sport')))} "
                    f"{escape(str(r.get('match')))} — {escape(str(r.get('pick')))}</s><br>"
                    f"<small>Wycofany: {escape(str(r.get('withdrawReason') or ''))}</small></td></tr>")
        return (
        f"<tr><td>{escape(str(r['time']))}</td><td>{escape(r['sport'])}</td>"
        f"<td>{escape(r['match'])}<br><small>{escape(str(r['league']))}</small>"
        + (f"<br><small>{escape(r['injuryLine'])}{' ⚠️' if r.get('injury_risk') else ''}</small>"
           if r.get('injuryLine') else '')
        + ''.join(f"<br><small>{escape(x)}</small>" for x in _pick_lines(r, day)) + "</td>"
        f"<td><b>{escape(str(r['pick']))}</b> @ {r['odds']:.2f}</td>"
        f"<td>{escape(str(r['grade']))} / {r['score']}</td><td>{escape(r['form'])}</td>"
        f"<td>{escape(r['h2h'])}</td><td>{escape(r['fanvote'])}</td><td>{escape(r['signals'])}</td>"
        f"<td>{escape(r.get('seasonForm') or '')}</td>"
        f"<td style='white-space:pre;font-size:11px'>{escape(r.get('formBlock') or '')}</td></tr>")
    rows_for = lambda rs: ''.join(row(r) for r in rs)  # noqa: E731
    clubs = [r for r in picks if r.get('category') != 'reprezentacje']
    national = [r for r in picks if r.get('category') == 'reprezentacje']
    withdrawn = [r for r in picks if r.get('withdrawn')]
    clubs = [r for r in clubs if not r.get('withdrawn')]
    national = [r for r in national if not r.get('withdrawn')]
    rows = rows_for(clubs)
    if national:
        rows += ("<tr><th colspan='11' style='text-align:left'>🏳️ Reprezentacje</th></tr>"
                 + rows_for(national))
    if withdrawn:
        rows += ("<tr><th colspan='11' style='text-align:left'>Wycofane</th></tr>"
                 + rows_for(withdrawn))
    html = (_analyst_html(analyst)
            + f"<h2>⭐ TOP — {day}</h2><p>Perełki z Grade A/B: typowana drużyna dominuje "
            f"we wszystkich danych (Forebet, forma, dom/wyjazd, H2H, SofaScore, model).</p>"
            f"<table border='1' cellpadding='5' style='border-collapse:collapse;font-family:sans-serif'>"
            f"<tr><th>Godz.</th><th>Sport</th><th>Mecz</th><th>Typ</th><th>Grade/score</th>"
            f"<th>Forma</th><th>H2H</th><th>Fan Vote</th><th>Sygnały</th><th>Forma sezon</th><th>Forma / Sezon</th></tr>{rows}</table>")
    from email.mime.multipart import MIMEMultipart
    from email.mime.application import MIMEApplication
    msg = MIMEMultipart()
    msg.attach(MIMEText(html, 'html', 'utf-8'))
    if attach and os.path.exists(attach):
        part = MIMEApplication(open(attach, 'rb').read(), Name=os.path.basename(attach))
        part['Content-Disposition'] = f'attachment; filename="{os.path.basename(attach)}"'
        msg.attach(part)
    extra = f", nowe: {new_count}" if new_count is not None else ''
    msg['Subject'] = f"⭐ TOP — {day} ({len(picks)}{extra}){subject_suffix}"
    msg['From'], msg['To'] = frm, to
    try:
        with smtplib.SMTP('smtp.gmail.com', 587) as s:
            s.starttls()
            s.login(frm, pw)
            s.sendmail(frm, [x.strip() for x in to.split(',')], msg.as_string())
    except Exception as e:
        print(f"   ❌ Mail TOP nie wysłany: {type(e).__name__}: {e}")
        return False
    print(f"   ✅ Mail TOP wysłany ({len(picks)} meczów)")
    return True


def _ledger_path(day: str) -> str:
    return os.path.join(ROOT, 'outputs', f'top_mail_sent_{day}.json')


def load_ledger(day: str) -> Dict[str, Any]:
    try:
        d = json.load(open(_ledger_path(day), encoding='utf-8'))
        return {'sent': list(d.get('sent') or []), 'statusMailSent': bool(d.get('statusMailSent'))}
    except Exception:
        return {'sent': [], 'statusMailSent': False}


def save_ledger(day: str, led: Dict[str, Any]) -> None:
    p = _ledger_path(day)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(led, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, p)


def mail_only(day: str, force: bool = False) -> bool:
    """Mailuje perełki z odszyfrowanego vaulta / results/top_<day>.json, których nie ma w ledgerze."""
    merged = [r for r in _load_top_day(day) if isinstance(r, dict) and not r.get('vaultLocked')]
    led = load_ledger(day)
    new = [r for r in merged if not r.get('withdrawn') and _key(r) not in led['sent']]
    if not new and not force:
        print(f"   ℹ️ TOP {day}: brak nowych do wysłania")
        return False
    analyst = None
    if budget_left() >= ANALYST_BUDGET_S and merged:
        analyst = run_analyst(day, merged)
    xlsx_p = os.path.join(ROOT, 'results', 'TOP.xlsx')
    if not os.path.exists(xlsx_p):
        write_excel(day)
    ok = send_email(merged, day, attach=xlsx_p,
                    new_count=len(new), analyst=analyst,
                    subject_suffix=' — wysyłka ręczna' if force else '')
    if ok:
        led['sent'] = list(dict.fromkeys(led['sent'] + [_key(r) for r in merged]))
        save_ledger(day, led)
    return ok


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    day = args[0] if args else date.today().isoformat()
    if '--mail-only' in sys.argv:
        mail_only(day, force='--force-email' in sys.argv)
        sys.exit(0)
    grades = DEFAULT_GRADES
    for a in sys.argv[1:]:
        if a.startswith('--grades='):
            grades = tuple(a.split('=', 1)[1].split(','))
    _fb = _engine_match_files(day)
    _status_p = os.path.join(ROOT, 'results', f'status_top_{day}.json')

    def _status(state, cand, n):
        from datetime import datetime as _dt, timezone as _tz
        with open(_status_p, 'w', encoding='utf-8') as fh:
            json.dump({'day': day, 'state': state,
                       'forebetSports': sorted({sp for sp, _ in _fb}),
                       'candidates': cand, 'picks': n, 'mailed': len(load_ledger(day)['sent']),
                       'updatedAt': _dt.now(_tz.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}, fh, indent=1)
    if not _fb:
        print(f"   ⏳ TOP {day}: brak plików Forebet — czekam na dane")
        _status('waiting_for_data', 0, 0)
        sys.exit(0)
    picks = collect_enriched(day, grades) if '--fanvote' in sys.argv else collect(day, grades)
    out_p = os.path.join(ROOT, 'results', f'top_{day}.json')
    # Tryb równoległy: workflow odpala się co godzinę w trakcie Forebet —
    # łączymy z tym, co już wysłaliśmy, i mailujemy tylko gdy są NOWE perełki.
    old = [r for r in _load_top_day(day) if isinstance(r, dict) and not r.get('vaultLocked')]
    # Wcześniejszy przebieg mógł dodać mecz, który teraz ma flagę recency.
    old = drop_flagged(old, day)
    # Availability agent (tools/availability_agent.py): stars missing on the
    # picked side block a new pick; a published pick is marked withdrawn only
    # before its kick-off, which the site shows and the record excludes.
    try:
        from tools import availability_agent as _av
        _avail = _av.load(day)
    except Exception:
        _av, _avail = None, {}

    def _avail_rec(r):
        h, _, a = str(r.get('match') or '').partition(' vs ')
        return _avail.get(f"{r.get('sport')}|{h}|{a}")

    from datetime import datetime, timezone
    withdraw_published(old, day, _avail_rec, lambda rec: _av.note(rec),
                       datetime.now(timezone.utc))
    blocked = [r for r in picks if (_avail_rec(r) or {}).get('top_block')]
    for r in blocked:
        print(f"   🚑 TOP zablokowany (absencje): {r.get('match')} — {_av.note(_avail_rec(r))}")
    picks = [r for r in picks if r not in blocked]
    for r in picks:
        n = _av.note(_avail_rec(r)) if _av else ''
        if n:
            r['availabilityNote'] = n
    new = select_new(picks, old, day)
    merged = old + new
    merged.sort(key=lambda r: (r.get('time') or '99:99'))
    _save_top_day(day, merged)
    print(f"   ➕ nowe TOP w tym przebiegu: {len(new)} (łącznie dziś {len(merged)})")
    xlsx = write_excel(day)
    _status('published' if merged else 'no_picks', len(picks), len(merged))
    if '--email' in sys.argv and new:
        mail_only(day, force='--force-email' in sys.argv)
    elif (merged and len(_analyst_saved(day)) < len(merged)
          and budget_left() >= ANALYST_BUDGET_S):
        run_analyst(day, merged)   # brak/niepełne werdykty bez nowych TOP — tylko zapis
    print(f"â­ TOP {day} (Grade {'/'.join(grades)}): {len(picks)}")
    for r in picks:
        print(f"{r['time']} {r['sport']:<10} {r['match']} | {r['league']}\n"
              f"   âžś {r['pick']} @ {r['odds']:.2f} | Grade {r['grade']} score {r['score']}"
              f" | forma {r['form']} | H2H {r['h2h']} | FanVote {r['fanvote']} | {r['signals']}")
