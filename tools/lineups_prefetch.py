"""
Multi-Source Lineups & Injuries Snapshot Builder
================================================
Fetches every enabled fast, free lineup & injury source registered in
`config/availability_sources.json` (RotoWire Soccer across 8 leagues, RotoWire
NBA/NHL/MLB/EuroLeague/NCAAB, SportsGambler Football/Basketball/Hockey, ESPN
injuries, DailyFaceoff NHL goalies, CBS Sports NBA/NHL, and Transfermarkt) and
writes a normalized daily snapshot to `outputs/lineups_latest.json`.

Usage:
    python tools/lineups_prefetch.py [--date YYYY-MM-DD] [--skip-transfermarkt]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import availability_sources as avs  # noqa: E402

OUTPUT_PATH = ROOT / 'outputs' / 'lineups_latest.json'


def build_lineups_snapshot(
    day: str,
    *,
    include_transfermarkt: bool = True,
    output_path: Path = OUTPUT_PATH,
) -> Dict[str, Any]:
    reg = avs.registry()
    sources_cfg = reg.get('sources') or {}
    summary: Dict[str, Dict[str, int]] = {}
    teams: Dict[str, List[Dict[str, Any]]] = {}

    for name, meta in sources_cfg.items():
        if not isinstance(meta, dict) or not meta.get('enabled'):
            continue
        fetcher_name = meta.get('fetcher')
        if not fetcher_name or fetcher_name not in avs.FETCHERS:
            continue
        if not include_transfermarkt and fetcher_name == 'transfermarkt_injuries':
            continue
        try:
            table = avs.FETCHERS[fetcher_name](meta, day) or {}
        except Exception:
            table = {}
        team_count = len(table)
        row_count = sum(len(v) for v in table.values())
        summary[name] = {'teams': team_count, 'players': row_count}
        for team_key, rows in table.items():
            existing = teams.setdefault(team_key, [])
            seen = {(avs.surname(r.get('name')), r.get('status')) for r in existing}
            for r in rows:
                sig = (avs.surname(r.get('name')), r.get('status'))
                if sig not in seen:
                    seen.add(sig)
                    existing.append(r)

    snapshot = {
        'date': day,
        'updatedAt': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'sourcesCount': sum(1 for v in summary.values() if v['teams'] > 0),
        'teamsCount': len(teams),
        'playersCount': sum(len(v) for v in teams.values()),
        'sources': summary,
        'teams': teams,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = output_path.with_suffix('.tmp')
    tmp.write_text(json.dumps(snapshot, ensure_ascii=False), encoding='utf-8')
    os.replace(tmp, output_path)
    return snapshot


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description='Prefetch RotoWire + multi-source lineups & injuries.')
    ap.add_argument('--date', default='', help='YYYY-MM-DD (default: today UTC)')
    ap.add_argument('--skip-transfermarkt', action='store_true', help='Skip Transfermarkt league tables')
    args = ap.parse_args(argv)
    day = args.date.strip() or datetime.now(timezone.utc).date().isoformat()
    snap = build_lineups_snapshot(day, include_transfermarkt=not args.skip_transfermarkt)
    print(
        f"lineups_prefetch {day}: active_sources={snap['sourcesCount']}, "
        f"teams={snap['teamsCount']}, players={snap['playersCount']}"
    )
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
