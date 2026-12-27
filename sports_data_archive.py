"""Daily $0 multi-source historical sports data warehouse builder.

Harvests finished matches across NHL Official, MLB Official, ESPN Public API,
and optionally Livesport; stores canonical deduplicated records (scores,
period scores, stats, timeline/events, lineups, sourceIds, dataSources) into
``results/sports_archive_YYYY-MM-DD.json`` and updates the rolling cross-source
team index at ``outputs/canonical_entities.json``.
"""
from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List

import multi_source_hub as msh


def _atomic_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
    os.replace(tmp, path)


def _merge_record(existing: Dict[str, Any], incoming: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(existing)
    out['sourceIds'] = {**(existing.get('sourceIds') or {}), **(incoming.get('sourceIds') or {})}
    srcs = list(existing.get('dataSources') or [])
    for s in incoming.get('dataSources') or []:
        if s and s not in srcs:
            srcs.append(s)
    out['dataSources'] = srcs

    for field in ('homeScore', 'awayScore', 'league', 'country', 'minute'):
        if out.get(field) in (None, '') and incoming.get(field) not in (None, ''):
            out[field] = incoming[field]
    for list_field in ('periodScores', 'stats', 'events', 'timeline'):
        if len(incoming.get(list_field) or []) > len(out.get(list_field) or []):
            out[list_field] = list(incoming[list_field])
    cur_li = out.get('lineups') if isinstance(out.get('lineups'), dict) else {}
    inc_li = incoming.get('lineups') if isinstance(incoming.get('lineups'), dict) else {}
    if not (cur_li.get('homeStarters') or cur_li.get('awayStarters')) and (
        inc_li.get('homeStarters') or inc_li.get('awayStarters')
    ):
        out['lineups'] = dict(inc_li)
    if not out.get('homeLogo') and incoming.get('homeLogo'):
        out['homeLogo'] = incoming['homeLogo']
    if not out.get('awayLogo') and incoming.get('awayLogo'):
        out['awayLogo'] = incoming['awayLogo']
    return out


def _update_canonical_entities(entities_path: Path, records: List[Dict[str, Any]], now_iso: str) -> int:
    data: Dict[str, Any] = {'updatedAt': now_iso, 'entities': {}}
    if entities_path.exists():
        try:
            loaded = json.loads(entities_path.read_text(encoding='utf-8'))
            if isinstance(loaded, dict) and isinstance(loaded.get('entities'), dict):
                data['entities'] = loaded['entities']
        except Exception:
            pass
    entities: Dict[str, Dict[str, Any]] = data['entities']

    for rec in records:
        sport = str(rec.get('sport') or '').lower()
        league = str(rec.get('league') or '')
        sources = list(rec.get('dataSources') or [])
        for name_key, logo_key in (('homeTeam', 'homeLogo'), ('awayTeam', 'awayLogo')):
            name = str(rec.get(name_key) or '').strip()
            if not name or not sport:
                continue
            ck = f'{sport}|{msh.canonical_team_key(name, sport)}'
            cur = entities.get(ck) or {
                'canonicalName': name,
                'sport': sport,
                'league': league,
                'aliases': [],
                'sources': [],
                'updatedAt': now_iso,
            }
            aliases = set(cur.get('aliases') or [])
            aliases.add(name)
            cur['aliases'] = sorted(aliases)
            srcs = set(cur.get('sources') or [])
            srcs.update(s for s in sources if s)
            cur['sources'] = sorted(srcs)
            if not cur.get('league') and league:
                cur['league'] = league
            if not cur.get('logoUrl') and rec.get(logo_key):
                cur['logoUrl'] = rec[logo_key]
            cur['updatedAt'] = now_iso
            entities[ck] = cur

    data['updatedAt'] = now_iso
    _atomic_write_json(entities_path, data)
    return len(entities)


def archive_date(
    date_str: str,
    sports: List[str],
    results_dir: str = 'results',
    outputs_dir: str = 'outputs',
    max_details: int = 80,
    include_livesport: bool = False,
) -> Dict[str, Any]:
    now_iso = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    today_utc = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    yest_utc = (datetime.now(timezone.utc) - timedelta(days=1)).strftime('%Y-%m-%d')

    clean_sports = [s.strip().lower() for s in sports if s.strip()]
    merged_all: List[Dict[str, Any]] = []

    for sp in clean_sports:
        primary: List[Dict[str, Any]] = []
        if include_livesport and date_str in (today_utc, yest_utc):
            try:
                from livesport_feed_client import LivesportFeedClient
                client = LivesportFeedClient(request_delay=0.05, timeout=10, max_retries=2)
                primary = [
                    r for r in client.fetch_live_scores(sp)
                    if r.get('status') == 'finished'
                ]
            except Exception:
                primary = []

        secondary: Dict[str, List[Dict[str, Any]]] = {}
        if sp == 'hockey':
            secondary['nhl'] = msh.fetch_nhl_live_scores(date_str=date_str)
        if sp == 'baseball':
            secondary['mlb'] = msh.fetch_mlb_live_scores(date_str=date_str)
        if sp in ('football', 'basketball', 'hockey', 'baseball'):
            secondary['espn'] = msh.fetch_espn_live_scores(sport=sp, date_str=date_str)

        merged_all.extend(msh.merge_live_score_sources(primary, secondary))

    finished = [r for r in merged_all if str(r.get('status') or '').lower() == 'finished']
    detail_budget = max(0, int(max_details))
    records: List[Dict[str, Any]] = []

    for row in finished:
        sp = str(row.get('sport') or '').lower()
        home = str(row.get('homeTeam') or '')
        away = str(row.get('awayTeam') or '')
        sids = dict(row.get('sourceIds') or {})
        detail: Dict[str, Any] = {
            'stats': [],
            'events': [],
            'timeline': [],
            'periodScores': [],
            'lineups': {},
            'dataSources': list(row.get('dataSources') or []),
        }
        if detail_budget > 0 and any(sids.get(p) for p in ('nhl', 'mlb', 'espn')):
            detail = msh.fetch_and_fuse_secondary_details(
                detail,
                sport=sp,
                source_ids=sids,
                home=home,
                away=away,
            )
            detail_budget -= 1

        srcs = list(row.get('dataSources') or [])
        for s in detail.get('dataSources') or []:
            if s and s not in srcs:
                srcs.append(s)

        rec: Dict[str, Any] = {
            'canonicalKey': msh.canonical_match_key(sp, home, away),
            'date': date_str,
            'sport': sp,
            'league': row.get('league') or '',
            'country': row.get('country') or '',
            'homeTeam': home,
            'awayTeam': away,
            'homeScore': int(row.get('homeScore') or 0),
            'awayScore': int(row.get('awayScore') or 0),
            'periodScores': detail.get('periodScores') or row.get('periodScores') or [],
            'stats': detail.get('stats') or [],
            'events': detail.get('events') or [],
            'timeline': detail.get('timeline') or [],
            'lineups': detail.get('lineups') or {},
            'sourceIds': sids,
            'dataSources': srcs,
            'archivedAt': now_iso,
        }
        if row.get('homeLogo'):
            rec['homeLogo'] = row['homeLogo']
        if row.get('awayLogo'):
            rec['awayLogo'] = row['awayLogo']
        records.append(rec)

    archive_path = Path(results_dir) / f'sports_archive_{date_str}.json'
    by_key: Dict[str, Dict[str, Any]] = {}
    if archive_path.exists():
        try:
            existing_doc = json.loads(archive_path.read_text(encoding='utf-8'))
            for m in existing_doc.get('matches') or []:
                ck = m.get('canonicalKey')
                if isinstance(m, dict) and ck:
                    by_key[ck] = m
        except Exception:
            pass

    for rec in records:
        ck = rec['canonicalKey']
        by_key[ck] = _merge_record(by_key[ck], rec) if ck in by_key else rec

    final_matches = sorted(
        by_key.values(),
        key=lambda m: (str(m.get('sport') or ''), str(m.get('league') or ''), str(m.get('homeTeam') or '')),
    )
    payload = {
        'date': date_str,
        'updatedAt': now_iso,
        'count': len(final_matches),
        'withStats': sum(1 for m in final_matches if m.get('stats')),
        'withLineups': sum(
            1 for m in final_matches
            if (m.get('lineups') or {}).get('homeStarters') or (m.get('lineups') or {}).get('awayStarters')
        ),
        'sources': sorted({s for m in final_matches for s in (m.get('dataSources') or [])}),
        'matches': final_matches,
    }
    _atomic_write_json(archive_path, payload)

    entities_count = _update_canonical_entities(
        Path(outputs_dir) / 'canonical_entities.json',
        final_matches,
        now_iso,
    )
    return {
        'date': date_str,
        'archivePath': str(archive_path),
        'matches': payload['count'],
        'withStats': payload['withStats'],
        'withLineups': payload['withLineups'],
        'canonicalEntities': entities_count,
        'sources': payload['sources'],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description='Archive finished multi-source sports matches.')
    parser.add_argument('--date', default=None, help='UTC date YYYY-MM-DD (default: yesterday UTC)')
    parser.add_argument('--sports', default='football,basketball,hockey,baseball', help='Comma-separated sports')
    parser.add_argument('--max-details', type=int, default=80, help='Max matches to fetch detailed stats/lineups')
    parser.add_argument('--results-dir', default='results', help='Output directory for archive JSON files')
    parser.add_argument('--outputs-dir', default='outputs', help='Output directory for canonical_entities.json')
    parser.add_argument('--include-livesport', action='store_true', help='Also merge Livesport finished scores')
    args = parser.parse_args()

    target_date = args.date or (datetime.now(timezone.utc) - timedelta(days=1)).strftime('%Y-%m-%d')
    sports = [s.strip() for s in args.sports.split(',') if s.strip()]
    summary = archive_date(
        target_date,
        sports,
        results_dir=args.results_dir,
        outputs_dir=args.outputs_dir,
        max_details=args.max_details,
        include_livesport=args.include_livesport,
    )
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == '__main__':
    main()
