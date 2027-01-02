#!/usr/bin/env python3
"""Strażnik — wykrywa „ciche” awarie runów (zielony status, śmieciowe wyniki).

Przegląda dzisiejsze runy głównych workflow przez `gh` (GH_TOKEN), parsuje logi
jobów, sonduje przekaźniki SOFASCORE_RELAY i — gdy są problemy — wysyła mail.
Zawsze zapisuje results/watchdog_<data>.json.

    python tools/watchdog.py [YYYY-MM-DD] [--email] [--repo owner/name]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent

WORKFLOWS = ['pickly_engine.yml', 'scrape_forebet.yml', 'scrape.yml', 'scrape_away.yml',
             'oddssafari_dropping.yml', 'top_picks.yml', 'daily_digest.yml',
             'fan_favourites.yml', 'scrape_table_tennis_aiscore_home.yml',
             'scrape_table_tennis_aiscore_away.yml', 'coupons.yml',
             'check_results.yml', 'top_live.yml']
FOREBET_SPORTS = ['baseball', 'basketball', 'football', 'handball', 'hockey',
                  'rugby', 'tennis', 'volleyball']
TEAM_SPORTS = ['basketball', 'football', 'handball', 'hockey', 'volleyball']
LONG_RUN_S = 120   # cancelled/timed_out run shorter than this never really ran

# Minimalna liczba meczów z listingu Forebet per sport (poniżej => ALERT).
FOREBET_MIN = {'football': 200, 'basketball': 30, 'hockey': 30,
               'volleyball': 30, 'handball': 30, 'tennis': 20}
PICKLY_MIN = {'football': 25, 'basketball': 10, 'hockey': 5,
              'volleyball': 5, 'handball': 5, 'tennis': 10}
FOREBET_MIN_DEFAULT = 0
FANVOTE_MIN_MATCHES = 20      # Fan Vote 0% przy > tylu meczach => ALERT

ALERT, WARN = 'ALERT', 'WARN'

RE_ANSI = re.compile(r'\x1b\[[0-9;]*[A-Za-z]')
RE_TS = re.compile(r'^\S*\d{4}-\d\d-\d\dT[\d:.]+Z\s?')
RE_FOREBET = re.compile(r'Forebet (\w+) (\d{4}-\d\d-\d\d): (\d+) meczów \(HTML=')
RE_PICKLY = re.compile(r'PicklyPro Engine (\w+) (\d{4}-\d\d-\d\d): (\d+) meczów')
RE_FV_SUMMARY = re.compile(r'Fan Vote: (\d+)/(\d+) z głosami')
RE_FV_FOUND = re.compile(r'Fan Vote: (\d+) found / (\d+) not_found')
# Tylko teksty limitu Google. „N złych odpowiedzi z rzędu” to zepsuty przekaźnik,
# nie limit — ten zgłasza sonda relay_dead.
RE_QUOTA = re.compile(r'dzienny limit Google|zbyt wiele razy|too many times|Service invoked', re.I)
RE_BLOCKED = re.compile(r'SofaScore zablokowany dla IP')
RE_BUDGET = re.compile(r'Czas wyczerpany')
RE_TRACEBACK = re.compile(r'Traceback \(most recent call last\)')

MEANING = {
    'forebet_low': ('Liczba odkrytych meczów poniżej dziennego minimum (sprawdź kalendarz lub źródło).',
                    'Sprawdź log silnika / źródła dla sportu; jeśli trwa dzień meczowy, uruchom ponownie.'),
    'job_failed': ('Job zakończył się błędem — część danych nie powstała.',
                   'Otwórz log joba i napraw przyczynę; ewentualnie re-run.'),
    'traceback': ('W logu jest wyjątek Pythona (run mógł być zielony).',
                  'Zobacz Traceback w logu i popraw kod.'),
    'fanvote_zero': ('Brak Fan Vote dla całego runu — SofaScore/przekaźnik nie działa.',
                     'Sprawdź limity Apps Script (SOFASCORE_RELAY) i blokadę IP.'),
    'relay_quota': ('Przekaźnik Apps Script wyczerpał dzienny limit Google.',
                    'Dodaj kolejny przekaźnik z innego konta albo poczekaj do resetu.'),
    'sofa_blocked': ('SofaScore blokuje IP runnera (403).',
                     'Upewnij się, że SOFASCORE_RELAY jest ustawiony i działa.'),
    'budget': ('Wzbogacanie przerwane limitem czasu — część meczów bez danych.',
               'Rozważ węższy zakres lub dłuższy budżet czasu.'),
    'no_run': ('Workflow zaplanowany na dziś, a nie ma żadnego runu.',
               'Sprawdź, czy workflow nie jest wyłączony; uruchom ręcznie.'),
    'missing_output': ('Expected output file is missing.',
                       'Check the workflow run that should have written it; re-run it.'),
    'empty_output': ('Output file exists but has no data.',
                     'Check the source site / scraper log for that run; re-run it.'),
    'run_cancelled': ('Run was cancelled or timed out after running for a while.',
                      'Open the log; raise timeout or fix the hang; re-run.'),
    'relay_dead': ('Sonda przekaźnika: limit wyczerpany / błąd.',
                   'Wymień lub odciąż ten przekaźnik.'),
}


def _issue(level: str, workflow: str, sport: str, code: str, problem: str,
           url: str = '') -> Dict[str, Any]:
    meaning, action = MEANING[code]
    return {'level': level, 'workflow': workflow, 'sport': sport, 'code': code,
            'problem': problem, 'meaning': meaning, 'action': action, 'url': url}


def gh(args: List[str]) -> str:
    """Wywołuje gh CLI i zwraca stdout (pusty string przy błędzie)."""
    try:
        p = subprocess.run(['gh', *args], capture_output=True, text=True,
                           encoding='utf-8', errors='replace', timeout=180)
    except (OSError, subprocess.TimeoutExpired) as e:
        print(f'   ⚠️ gh {args[:2]}: {e}')
        return ''
    if p.returncode != 0:
        print(f'   ⚠️ gh {" ".join(args[:3])}: {p.stderr.strip()[:200]}')
        return ''
    return p.stdout


def parse_log(text: str, workflow: str, url: str = '') -> List[Dict[str, Any]]:
    """Zamienia log joba na listę problemów wg reguł."""
    issues: List[Dict[str, Any]] = []
    fv_found = fv_total = 0
    fv_seen = False
    quota = blocked = budget = tb = False
    for raw in text.splitlines():
        line = RE_TS.sub('', RE_ANSI.sub('', raw))
        m = RE_FOREBET.search(line)
        if m:
            sport, n = m.group(1), int(m.group(3))
            minimum = FOREBET_MIN.get(sport, FOREBET_MIN_DEFAULT)
            if n < minimum:
                issues.append(_issue(ALERT, workflow, sport, 'forebet_low',
                                     f'Forebet {sport}: {n} meczów (min {minimum})', url))
            continue
        m = RE_PICKLY.search(line)
        if m:
            sport, n = m.group(1), int(m.group(3))
            minimum = PICKLY_MIN.get(sport, FOREBET_MIN_DEFAULT)
            if n < minimum:
                issues.append(_issue(ALERT, workflow, sport, 'forebet_low',
                                     f'PicklyPro Engine {sport}: {n} meczów (min {minimum})', url))
            continue
        m = RE_FV_SUMMARY.search(line)
        if m:
            fv_seen = True
            fv_found += int(m.group(1)); fv_total += int(m.group(2))
            continue
        m = RE_FV_FOUND.search(line)
        if m:
            fv_seen = True
            fv_found += int(m.group(1)); fv_total += int(m.group(1)) + int(m.group(2))
            continue
        if RE_QUOTA.search(line):
            quota = True
        if RE_BLOCKED.search(line):
            blocked = True
        if RE_BUDGET.search(line):
            budget = True
        if RE_TRACEBACK.search(line):
            tb = True
    if fv_seen and fv_found == 0 and fv_total > FANVOTE_MIN_MATCHES:
        issues.append(_issue(ALERT, workflow, '', 'fanvote_zero',
                             f'Fan Vote 0/{fv_total} meczów', url))
    if quota:
        issues.append(_issue(WARN, workflow, '', 'relay_quota',
                             'Przekaźnik SofaScore: dzienny limit wyczerpany', url))
    if blocked:
        issues.append(_issue(WARN, workflow, '', 'sofa_blocked',
                             'SofaScore zablokowany dla IP runnera', url))
    if budget:
        issues.append(_issue(WARN, workflow, '', 'budget',
                             'Czas wyczerpany podczas wzbogacania', url))
    if tb:
        issues.append(_issue(ALERT, workflow, '', 'traceback', 'Traceback w logu', url))
    return issues


def _sport_of(job_name: str) -> str:
    m = re.search(r'\((\w+)', job_name or '')
    return m.group(1) if m else ''


def check_workflow(repo: str, wf: str, day: str) -> Dict[str, Any]:
    out = gh(['run', 'list', '-R', repo, '--workflow', wf, '-L', '20',
              '--json', 'databaseId,createdAt,startedAt,updatedAt,status,conclusion,url'])
    runs = [r for r in (json.loads(out) if out.strip() else [])
            if str(r.get('createdAt', '')).startswith(day)]
    res: Dict[str, Any] = {'workflow': wf, 'runs_today': len(runs), 'issues': []}
    if not runs:
        return res
    run = runs[0]  # gh zwraca od najnowszego
    res['run'] = {k: run.get(k) for k in ('databaseId', 'status', 'conclusion', 'url')}
    if run.get('conclusion') in ('cancelled', 'timed_out') and \
            _duration_s(run.get('startedAt') or run.get('createdAt'), run.get('updatedAt')) >= LONG_RUN_S:
        res['issues'].append(_issue(ALERT, wf, '', 'run_cancelled',
                                    f"Run {run.get('conclusion')}", run.get('url', '')))
    jobs_raw = gh(['api', f'repos/{repo}/actions/runs/{run["databaseId"]}/jobs?per_page=100'])
    jobs = (json.loads(jobs_raw).get('jobs', []) if jobs_raw.strip() else [])
    for job in jobs:
        if job.get('status') != 'completed':
            continue
        url = job.get('html_url', '')
        sport = _sport_of(job.get('name', ''))
        if job.get('conclusion') == 'failure':
            failed = [s['name'] for s in job.get('steps', []) if s.get('conclusion') == 'failure']
            res['issues'].append(_issue(ALERT, wf, sport, 'job_failed',
                                        f'Job „{job.get("name")}” failure'
                                        + (f' (krok: {", ".join(failed)})' if failed else ''), url))
        log = gh(['api', '--allow-escape-sequences', f'repos/{repo}/actions/jobs/{job["id"]}/logs'])
        for it in parse_log(log, wf, url):
            if not it['sport']:
                it['sport'] = sport
            # Late-evening pickly_engine runs naturally see only a few unstarted matches;
            # suppress false forebet_low when the merged day file already meets the daily minimum.
            if wf == 'pickly_engine.yml' and it.get('code') == 'forebet_low' and it.get('sport'):
                sp_name = it['sport']
                day_file = ROOT / 'results' / f'matches_{day}_{sp_name}_forebet.json'
                if day_file.exists():
                    day_data = _load(day_file)
                    if _rows(day_data) >= PICKLY_MIN.get(sp_name, FOREBET_MIN_DEFAULT):
                        continue
            res['issues'].append(it)
    return res


def _duration_s(start: Any, end: Any) -> float:
    try:
        a = dt.datetime.fromisoformat(str(start).replace('Z', '+00:00'))
        b = dt.datetime.fromisoformat(str(end).replace('Z', '+00:00'))
        return (b - a).total_seconds()
    except (TypeError, ValueError):
        return 0.0
def _load(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
def _rows(data: Any) -> int:
    if isinstance(data, list):
        return len(data)
    if isinstance(data, dict):
        for k in ('matches', 'data', 'rows'):
            if isinstance(data.get(k), list):
                return len(data[k])
    return 0
def check_outputs(day: str, now: dt.datetime, root: Optional[Path] = None) -> List[Dict[str, Any]]:
    """Checks that the day's output files exist and are not empty (reads the checkout)."""
    res_dir = (root or ROOT) / 'results'
    issues: List[Dict[str, Any]] = []
    def missing(name: str) -> None:
        issues.append(_issue(ALERT, 'outputs', '', 'missing_output', f'Missing {name}'))
    def empty(name: str) -> None:
        issues.append(_issue(ALERT, 'outputs', '', 'empty_output', f'Empty {name}'))
    if (now.hour, now.minute) >= (12, 0):
        month = dt.date.fromisoformat(day).month
        for sport in FOREBET_SPORTS:
            name = f'matches_{day}_{sport}_forebet.json'
            path = res_dir / name
            if not path.exists():
                missing(name)
                continue
            data = _load(path)
            n = _rows(data)
            # MLB offseason (Nov–Feb): an existing 0-match baseball file is expected, not an outage.
            if sport == 'baseball' and month in (11, 12, 1, 2):
                continue
            mins = PICKLY_MIN if (isinstance(data, dict) and data.get('source') == 'pickly_engine') else FOREBET_MIN
            if n == 0 or n < mins.get(sport, FOREBET_MIN_DEFAULT):
                empty(name)
        for sport in TEAM_SPORTS:
            name = f'matches_{day}_{sport}.json'
            path = res_dir / name
            if not path.exists():
                missing(name)
                continue
            data = _load(path)
            stats = data.get('stats') if isinstance(data, dict) else None
            total = (stats or {}).get('total') if isinstance(stats, dict) else None
            if not total:
                empty(name)
        for side in ('home', 'away'):
            name = f'matches_{day}_table_tennis_aiscore_{side}.json'
            if not (res_dir / name).exists():
                missing(name)
        name = f'fanvote_{day}.json'
        if not (res_dir / name).exists():
            missing(name)
    if (now.hour, now.minute) >= (14, 0):
        name = f'status_top_{day}.json'
        data = _load(res_dir / name)
        if data is None:
            missing(name)
        elif isinstance(data, dict) and data.get('status') == 'waiting_for_data':
            empty(name)
    if now.hour < 12:
        prev = (dt.date.fromisoformat(day) - dt.timedelta(days=1)).isoformat()
        for name, path in ((f'digest_{prev}.xlsx', res_dir / f'digest_{prev}.xlsx'),
                           (f'coupons/coupons_{prev}.json', res_dir / 'coupons' / f'coupons_{prev}.json')):
            if not path.exists():
                missing(name)
    return issues
def scheduled_today(wf_path: Path, day: str, now: dt.datetime) -> bool:
    """Czy workflow ma cron, który dziś już powinien był wystartować."""
    if not wf_path.exists():
        return False
    weekday = (dt.date.fromisoformat(day).isoweekday()) % 7  # cron: 0=niedziela
    for cron in re.findall(r"cron:\s*['\"]([^'\"]+)['\"]", wf_path.read_text(encoding='utf-8')):
        parts = cron.split()
        if len(parts) != 5:
            continue
        minute, hour, _dom, _mon, dow = parts
        if dow != '*' and str(weekday) not in re.split(r'[,-]', dow):
            continue
        first_hour = int(re.split(r'[,\-/]', hour)[0]) if hour != '*' else 0
        first_min = int(re.split(r'[,\-/]', minute)[0]) if minute != '*' else 0
        # +1 h zapasu na opóźnienia schedulera GitHub
        if (now.hour, now.minute) >= (first_hour + 1, first_min):
            return True
    return False


def probe_relays(relays: List[str]) -> List[Dict[str, Any]]:
    import requests
    from urllib.parse import quote
    out = []
    for i, relay in enumerate(relays, 1):
        # Ten sam format co sofascore_scraper: <relay>?url=<www_url>
        target = 'https://www.sofascore.com/api/v1/sport/football/categories'
        url = f'{relay}?url={quote(target, safe="")}'
        try:
            r = requests.get(url, timeout=30)
            body = (r.text or '')[:3000]
            exhausted = bool(re.search(r'zbyt wiele razy|too many times|Service invoked', body, re.I))
            ok = r.status_code == 200 and not exhausted and body.lstrip().startswith('{')
            out.append({'relay': i, 'status': r.status_code, 'exhausted': exhausted, 'ok': ok})
        except Exception as e:  # noqa: BLE001
            out.append({'relay': i, 'status': None, 'exhausted': False, 'ok': False,
                        'error': str(e)[:200]})
    return out


def build_html(issues: List[Dict[str, Any]], day: str) -> str:
    from html import escape
    rows = ''.join(
        f"<tr><td>{'🔴' if i['level'] == ALERT else '🟡'} {escape(i['level'])}</td>"
        f"<td>{escape(i['workflow'])}</td><td>{escape(i['sport'] or '—')}</td>"
        f"<td>{escape(i['problem'])}</td><td>{escape(i['meaning'])}</td>"
        f"<td>{escape(i['action'])}"
        + (f" <a href=\"{escape(i['url'])}\">log</a>" if i.get('url') else '')
        + '</td></tr>' for i in issues)
    return (f'<h2>Strażnik — {escape(day)}</h2>'
            '<table border="1" cellpadding="6" cellspacing="0" style="border-collapse:collapse">'
            '<thead><tr><th>Poziom</th><th>Workflow</th><th>Sport</th><th>Problem</th>'
            '<th>Co to znaczy</th><th>Sugerowana akcja</th></tr></thead>'
            f'<tbody>{rows}</tbody></table>')


def send_email(issues: List[Dict[str, Any]], day: str) -> None:
    import smtplib
    from email.mime.text import MIMEText
    to, frm, pw = (os.getenv('EMAIL_RECIPIENT'), os.getenv('EMAIL_SENDER'),
                   os.getenv('EMAIL_PASSWORD'))
    if not (to and frm and pw):
        print('   ℹ️ Mail Strażnika pominięty (brak EMAIL_*)')
        return
    msg = MIMEText(build_html(issues, day), 'html', 'utf-8')
    msg['Subject'] = f'⚠️ Strażnik: {len(issues)} problemów — {day}'
    msg['From'], msg['To'] = frm, to
    with smtplib.SMTP('smtp.gmail.com', 587) as s:
        s.starttls()
        s.login(frm, pw)
        s.send_message(msg)
    print(f'   📧 Mail Strażnika wysłany ({len(issues)} problemów)')


def run(day: str, repo: str, email: bool, now: Optional[dt.datetime] = None) -> Dict[str, Any]:
    now = now or dt.datetime.now(dt.timezone.utc)
    issues: List[Dict[str, Any]] = []
    workflows = []
    for wf in WORKFLOWS:
        res = check_workflow(repo, wf, day)
        if res['runs_today'] == 0 and scheduled_today(ROOT / '.github' / 'workflows' / wf, day, now):
            res['issues'].append(_issue(ALERT, wf, '', 'no_run', 'Brak runu mimo harmonogramu'))
        issues.extend(res['issues'])
        workflows.append(res)
    issues.extend(check_outputs(day, now))
    relays = [r.strip() for r in os.getenv('SOFASCORE_RELAY', '').split(',') if r.strip()]
    probes = probe_relays(relays) if relays else []
    for p in probes:
        if not p['ok']:
            issues.append(_issue(WARN, 'SOFASCORE_RELAY', '', 'relay_dead',
                                 f"Przekaźnik #{p['relay']}: "
                                 + ('limit wyczerpany' if p['exhausted'] else f"status {p['status']}")))
    report = {'date': day, 'generated_at': now.isoformat(), 'issues': issues,
              'workflows': workflows, 'relays': probes,
              'counts': {ALERT: sum(i['level'] == ALERT for i in issues),
                         WARN: sum(i['level'] == WARN for i in issues)}}
    path = ROOT / 'results' / f'watchdog_{day}.json'
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f"🛡️ Strażnik {day}: {report['counts'][ALERT]} ALERT, {report['counts'][WARN]} WARN")
    for i in issues:
        print(f"   [{i['level']}] {i['workflow']} {i['sport']}: {i['problem']}")
    if issues and email:
        send_email(issues, day)
    elif not issues:
        print('   ✅ Wszystko OK — mail nie jest wysyłany')
    return report


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('date', nargs='?', default=dt.datetime.now(dt.timezone.utc).date().isoformat())
    ap.add_argument('--email', action='store_true')
    ap.add_argument('--repo', default=os.getenv('GITHUB_REPOSITORY', 'JKM872/zapasowy1903138-2'))
    a = ap.parse_args()
    run(a.date, a.repo, a.email)
    return 0


if __name__ == '__main__':
    sys.exit(main())
