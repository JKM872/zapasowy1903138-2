"""Automated 7-Day Proof Bar aggregator (CLV + Verified Unedited Market Log).

Reads ONLY the last 7 days of local archives for sub-200ms API latency:
- Published TOP picks + closing odds checks (`results/top_<day>.json`, `top_live_<day>.json`)
- Dropping Odds alerts (`outputs/oddssafari_dropping_<day>*.json`)
- Totals & BTTS picks (`outputs/totals_btts.json`)
- Verified outcomes (`results/forebet_settled.json`, `results/event_settled.json`,
  and `outputs/result_store.json` when small/cached)

Security invariant: ONLY settled picks or events whose kickoff is already in the past
appear in public `log` or `biggestCatch`, so `/api/proof-bar` NEVER leaks locked picks.
"""
from __future__ import annotations

import glob
import json
import os
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import top_feed
from dropping_odds_feed import OUTPUTS_DIR as DEFAULT_OUTPUTS_DIR, _normalise as _normalise_drop, _read as _read_drop
from tools import pricing, pro_vault

_DROP_FILE_RE = re.compile(r'oddssafari_dropping_(\d{4}-\d{2}-\d{2})(?:_([a-z_]+))?\.json$')


def _parse_dt(val: Any) -> Optional[datetime]:
    if not val or not isinstance(val, str):
        return None
    try:
        dt = datetime.fromisoformat(val.replace('Z', '+00:00'))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _kickoff_dt(day: str, time_str: Optional[str], sport: Optional[str], iso_hint: Any = None) -> Optional[datetime]:
    dt = _parse_dt(iso_hint)
    if dt is not None:
        return dt
    iso = pricing.parse_kickoff(day, time_str, sport=sport or '')
    return _parse_dt(iso)


def _fast_settle_index(results_dir: str, store_path: str) -> Dict[Any, Any]:
    """Fast settlement index (<20ms): Forebet + SofaScore event audits + cached/small store."""
    idx: Dict[Any, Any] = {}
    use_store = False
    if os.path.isfile(store_path):
        if (
            os.path.abspath(store_path) != os.path.abspath(top_feed.STORE_PATH)
            or top_feed._store_cache.get('path') == store_path
            or os.path.getsize(store_path) <= top_feed.STORE_STREAM_BYTES
        ):
            use_store = True
    if use_store:
        idx.update(top_feed._store_index(store_path))
    idx.update(top_feed._forebet_settled(results_dir))
    idx.update(top_feed._event_settled(results_dir))
    return idx


def _settle_drop(ev: Dict[str, Any], index: Dict[Any, Any]) -> Dict[str, Any]:
    day = ev.get('eventDate') or ''
    home = ev.get('homeTeam') or ''
    away = ev.get('awayTeam') or ''
    outcome = str(ev.get('outcome') or '').strip().upper()
    if outcome == '1':
        pick_team = home
    elif outcome == '2':
        pick_team = away
    elif outcome == 'X':
        res = index.get((day, top_feed._norm(home), top_feed._norm(away))) or index.get(
            (day, top_feed._norm(away), top_feed._norm(home))
        )
        if not res:
            return {'status': 'pending'}
        if res.get('void'):
            return {'status': 'void'}
        winner = res.get('winner')
        sh, sa = res.get('score_home'), res.get('score_away')
        score = f'{sh}-{sa}' if sh is not None and sa is not None else None
        return {'status': 'won' if winner == 'draw' else 'lost', 'score': score}
    else:
        return {'status': 'pending'}

    return top_feed.settle(day, {'match': f'{home} vs {away}', 'pick': pick_team}, index)


def _load_top_day_raw(results_dir: str, day: str) -> Optional[List[Dict[str, Any]]]:
    if pro_vault.is_vault_active():
        v_path = os.path.join(results_dir, 'vault', f'top_{day}.enc')
        dec = pro_vault.read_vault(v_path)
        if isinstance(dec, list):
            return dec
    raw = top_feed._read_json(os.path.join(results_dir, f'top_{day}.json'))
    return top_feed._top_list(raw)


def _load_top_live_raw(results_dir: str, day: str) -> Dict[str, Any]:
    if pro_vault.is_vault_active():
        v_path = os.path.join(results_dir, 'vault', f'top_live_{day}.enc')
        dec = pro_vault.read_vault(v_path)
        if isinstance(dec, dict):
            return dec
    live_raw = top_feed._read_json(os.path.join(results_dir, f'top_live_{day}.json'))
    return live_raw if isinstance(live_raw, dict) else {}


def load_proof_bar(
    *,
    results_dir: str = top_feed.RESULTS_DIR,
    outputs_dir: str = DEFAULT_OUTPUTS_DIR,
    store_path: str = top_feed.STORE_PATH,
    totals_path: Optional[str] = None,
    window_days: int = 7,
    now: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Build 7-day Market Edge Proof metrics and unedited public verification log."""
    now = now or datetime.now(timezone.utc)
    days_n = max(1, int(window_days))
    window_dates = [(now.date() - timedelta(days=i)).isoformat() for i in range(days_n)]
    cutoff_date = window_dates[-1]
    today_date = window_dates[0]
    index = _fast_settle_index(results_dir, store_path)

    top_signals_count = 0
    clv_values: List[float] = []
    public_entries: List[Dict[str, Any]] = []
    biggest_candidates: List[Dict[str, Any]] = []
    settled_won = 0
    settled_lost = 0
    settled_total = 0

    # 1. Scan strictly the last N days of TOP picks (fast local read, no remote calls)
    for day in window_dates:
        raw_picks = _load_top_day_raw(results_dir, day)
        if not raw_picks:
            continue
        live_map = _load_top_live_raw(results_dir, day)

        for idx_p, r in enumerate(raw_picks):
            if not isinstance(r, dict):
                continue
            top_signals_count += 1
            live = live_map.get(f"{r.get('sport')}|{r.get('match')}")
            live_d = live if isinstance(live, dict) else {}

            withdrawn = bool(r.get('withdrawn') or live_d.get('withdrawn'))
            if withdrawn:
                st = 'withdrawn'
                res = {'status': 'withdrawn'}
            elif r.get('vaultLocked'):
                st = 'pending'
                res = {'status': 'pending'}
            else:
                res = top_feed.settle(day, r, index)
                st = str(res.get('status') or 'pending').lower()

            is_settled = st in ('won', 'lost', 'draw', 'void')
            ko_dt = _kickoff_dt(day, r.get('time'), r.get('sport'), r.get('kickoffUtc'))
            has_started = ko_dt is not None and ko_dt <= now

            if is_settled and st != 'void':
                settled_total += 1
                if st == 'won':
                    settled_won += 1
                elif st in ('lost', 'draw'):
                    settled_lost += 1

            clv = top_feed._num(live_d.get('clvPct'))
            if clv is not None:
                clv_values.append(float(clv))

            # Security gate: only settled or prior-day completed matches enter public log/catch
            if (not r.get('vaultLocked')) and (is_settled or day < today_date) and r.get('match'):
                open_o = top_feed._num(r.get('odds2') or r.get('odds'))
                close_o = top_feed._num(live_d.get('closingOdds') or live_d.get('bestOdds') or r.get('bestOdds')) or open_o
                detected_at = r.get('publishedAt') or (f'{day}T{r.get("time")}:00Z' if r.get('time') else f'{day}T09:00:00Z')
                drop_pct = None
                if open_o and close_o and open_o > 1.0 and close_o > 1.0:
                    drop_pct = round((1.0 - (close_o / open_o)) * 100.0, 1)
                public_entries.append({
                    'id': f'top-{day}-{idx_p}',
                    'date': day,
                    'sport': r.get('sport') or 'football',
                    'league': r.get('league') or '',
                    'match': r.get('match'),
                    'side': r.get('pick') or '',
                    'detectedAt': detected_at,
                    'detectedOdds': open_o,
                    'currentOrCloseOdds': close_o,
                    'dropPct': drop_pct,
                    'clvPct': clv,
                    'status': st,
                    'score': res.get('score'),
                    'source': 'TOP Pick',
                })
                if open_o and close_o and open_o > close_o > 1.0:
                    det_dt = _parse_dt(r.get('publishedAt'))
                    hrs_before = None
                    if det_dt and ko_dt and ko_dt > det_dt:
                        hrs_before = round((ko_dt - det_dt).total_seconds() / 3600.0, 1)
                    biggest_candidates.append({
                        'openOdds': round(float(open_o), 2),
                        'currentOdds': round(float(close_o), 2),
                        'dropPct': round(((float(open_o) - float(close_o)) / float(open_o)) * 100.0, 1),
                        'sport': r.get('sport') or 'football',
                        'league': r.get('league') or '',
                        'match': r.get('match'),
                        'side': r.get('pick') or '',
                        'detectedAt': detected_at,
                        'kickoffUtc': ko_dt.strftime('%Y-%m-%dT%H:%M:%SZ') if ko_dt else None,
                        'hoursBeforeKickoff': hrs_before,
                    })

    # 2. Dropping Odds archives inside 7-day window
    drop_by_key: Dict[str, Dict[str, Any]] = {}
    for path in sorted(glob.glob(os.path.join(outputs_dir, 'oddssafari_dropping_*.json'))):
        m = _DROP_FILE_RE.search(os.path.basename(path))
        if not m:
            continue
        f_day = m.group(1)
        if f_day < cutoff_date or f_day > today_date:
            continue
        payload = _read_drop(path)
        if not payload:
            continue
        gen_at = str((payload.get('meta') or {}).get('generated_at') or '')
        for raw_ev in (payload.get('qualified') or []):
            if not isinstance(raw_ev, dict):
                continue
            ev = _normalise_drop(raw_ev, gen_at)
            ev_day = ev.get('eventDate') or f_day
            if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', ev_day):
                ev_day = f_day
            ev['eventDate'] = ev_day
            if ev_day < cutoff_date:
                continue
            key = f"{ev_day}|{ev.get('matchId')}|{ev.get('outcome')}"
            drop_by_key[key] = ev

    dropping_signals_count = len(drop_by_key)
    drop_clv_equiv: List[float] = []
    for key, ev in drop_by_key.items():
        ev_day = ev.get('eventDate') or ''
        st_info = _settle_drop(ev, index)
        st = st_info.get('status') or 'pending'
        ko_dt = _kickoff_dt(ev_day, ev.get('eventTime'), ev.get('sport'))
        has_started = (ko_dt is not None and ko_dt <= now) or ev_day < today_date
        is_settled = st in ('won', 'lost', 'void')

        if is_settled and st != 'void':
            settled_total += 1
            if st == 'won':
                settled_won += 1
            else:
                settled_lost += 1

        open_o = ev.get('openOdds')
        curr_o = ev.get('currentOdds')
        move_pct = None
        if isinstance(open_o, (int, float)) and isinstance(curr_o, (int, float)) and open_o > 1.0 and curr_o > 1.0:
            move_pct = round(((float(open_o) / float(curr_o)) - 1.0) * 100.0, 1)
            if move_pct > 0:
                drop_clv_equiv.append(move_pct)

        if (is_settled or ev_day < today_date) and ev.get('homeTeam') and ev.get('awayTeam'):
            side_lbl = ev.get('homeTeam') if str(ev.get('outcome')) == '1' else (
                ev.get('awayTeam') if str(ev.get('outcome')) == '2' else 'Draw'
            )
            drop_val = abs(float(ev.get('dropPct') or 0.0))
            det_dt = _parse_dt(ev.get('scrapedAt'))
            hrs_before = None
            if det_dt and ko_dt and ko_dt > det_dt:
                hrs_before = round((ko_dt - det_dt).total_seconds() / 3600.0, 1)
            public_entries.append({
                'id': f'drop-{key}',
                'date': ev_day,
                'sport': ev.get('sport') or 'football',
                'league': ev.get('league') or '',
                'match': f"{ev.get('homeTeam')} vs {ev.get('awayTeam')}",
                'side': side_lbl,
                'detectedAt': ev.get('scrapedAt') or f'{ev_day}T09:00:00Z',
                'detectedOdds': open_o,
                'currentOrCloseOdds': curr_o,
                'dropPct': round(drop_val, 1) if drop_val else None,
                'clvPct': move_pct,
                'status': st,
                'score': st_info.get('score'),
                'source': 'Dropping Odds',
            })
            if isinstance(open_o, (int, float)) and isinstance(curr_o, (int, float)) and open_o > curr_o > 1.0:
                biggest_candidates.append({
                    'openOdds': round(float(open_o), 2),
                    'currentOdds': round(float(curr_o), 2),
                    'dropPct': round(((float(open_o) - float(curr_o)) / float(open_o)) * 100.0, 1),
                    'sport': ev.get('sport') or 'football',
                    'league': ev.get('league') or '',
                    'match': f"{ev.get('homeTeam')} vs {ev.get('awayTeam')}",
                    'side': side_lbl,
                    'detectedAt': ev.get('scrapedAt') or f'{ev_day}T09:00:00Z',
                    'kickoffUtc': ko_dt.strftime('%Y-%m-%dT%H:%M:%SZ') if ko_dt else None,
                    'hoursBeforeKickoff': hrs_before,
                })

    # 3. Totals & BTTS tracked strictly separately from Match Winner stats
    totals_signals_count = 0
    totals_settled_count = 0
    totals_won_count = 0
    totals_lost_count = 0
    t_path = totals_path or os.path.join(outputs_dir, 'totals_btts.json')
    if os.path.isfile(t_path):
        try:
            with open(t_path, 'r', encoding='utf-8') as fh:
                t_raw = json.load(fh)
            for d_obj in t_raw.get('days') or []:
                d_str = str(d_obj.get('date') or '')
                if not d_str or d_str < cutoff_date or d_str > today_date:
                    continue
                for p in d_obj.get('picks') or []:
                    totals_signals_count += 1
                    st = str((p.get('result') or {}).get('status') or '').lower()
                    if st in ('won', 'lost'):
                        totals_settled_count += 1
                        if st == 'won':
                            totals_won_count += 1
                        else:
                            totals_lost_count += 1
        except (OSError, json.JSONDecodeError):
            pass

    if clv_values:
        avg_clv_beat = round(sum(clv_values) / len(clv_values), 1)
        clv_basis = 'pinnacle_close'
    elif drop_clv_equiv:
        avg_clv_beat = round(sum(drop_clv_equiv) / len(drop_clv_equiv), 1)
        clv_basis = 'market_move'
    else:
        avg_clv_beat = None
        clv_basis = 'none'

    biggest_catch = None
    if biggest_candidates:
        biggest_candidates.sort(key=lambda c: float(c.get('dropPct') or 0.0), reverse=True)
        biggest_catch = biggest_candidates[0]

    public_entries.sort(
        key=lambda e: (str(e.get('date') or ''), str(e.get('detectedAt') or ''), abs(float(e.get('dropPct') or 0.0))),
        reverse=True,
    )

    return {
        'windowDays': window_days,
        'since': cutoff_date,
        'until': today_date,
        'generatedAt': now.strftime('%Y-%m-%dT%H:%M:%SZ'),
        'avgClvBeatPct': avg_clv_beat,
        'clvBasis': clv_basis,
        'biggestCatch': biggest_catch,
        'totalSignalsLogged': top_signals_count + dropping_signals_count,
        'topSignalsCount': top_signals_count,
        'droppingSignalsCount': dropping_signals_count,
        'totalsSignalsCount': totals_signals_count,
        'totalsSettledCount': totals_settled_count,
        'totalsWonCount': totals_won_count,
        'totalsLostCount': totals_lost_count,
        'settledCount': settled_total,
        'wonCount': settled_won,
        'lostCount': settled_lost,
        'log': public_entries[:40],
    }
