"""C10: every workflow parses, no cron on minute 0/30, schedule checks match crons."""
import glob
import os
import re

import yaml

WF = os.path.join(os.path.dirname(__file__), '..', '.github', 'workflows')
FILES = sorted(glob.glob(os.path.join(WF, '*.yml')))


def _load(path):
    with open(path, encoding='utf-8') as fh:
        text = fh.read()
    doc = yaml.safe_load(text)
    on = doc.get('on', doc.get(True)) or {}
    crons = [c['cron'] for c in (on.get('schedule') or []) if isinstance(on, dict)]
    return text, crons


def test_files_exist():
    assert FILES


def test_all_parse_and_no_round_minutes():
    for path in FILES:
        _, crons = _load(path)
        for cron in crons:
            minute = cron.split()[0]
            for part in minute.split(','):
                assert part not in ('0', '30'), f'{os.path.basename(path)}: {cron}'


def test_schedule_strings_match_crons():
    for path in FILES:
        text, crons = _load(path)
        for m in re.finditer(r"github\.event\.schedule \}\}\"? (?:=|in)[^'\"]*['\"]([^'\"]+)['\"]", text):
            assert m.group(1) in crons, f'{os.path.basename(path)}: {m.group(1)}'
        for m in re.finditer(r"^\s*'([^']+)'\) MODE=", text, re.M):
            assert m.group(1) in crons, f'{os.path.basename(path)}: {m.group(1)}'


def test_no_secrets_in_if_expressions():
    """GitHub Actions rejects `secrets.*` inside step/job `if:` with immediate startup failure."""
    for path in FILES:
        text, _ = _load(path)
        for i, line in enumerate(text.splitlines(), 1):
            assert not re.search(r'^\s*if:.*\bsecrets\.', line), (
                f'{os.path.basename(path)}:{i} uses secrets.* inside if: (causes GitHub startup failure)'
            )


def test_git_add_does_not_mix_vault_with_non_vault_outputs():
    """Missing vault/ pathspec makes `git add a vault/b` exit 128 and stage nothing."""
    for path in FILES:
        text, _ = _load(path)
        for i, line in enumerate(text.splitlines(), 1):
            stripped = line.strip()
            if stripped.startswith('git add ') and 'vault/' in stripped:
                tokens = stripped.split()
                non_vault = [t for t in tokens[2:] if not t.startswith('-') and 'vault/' not in t and not t.startswith('2>') and t not in ('||', 'true')]
                assert not non_vault, (
                    f'{os.path.basename(path)}:{i} mixes vault/ pathspec with {non_vault} in single git add'
                )


def test_scraper_chain_order_forebet_then_home_then_away():
    """PicklyPro Engine runs on DST-safe Warsaw slots (04, 08, 15, 19), triggers Home & odds intel."""
    wf_docs = {}
    for name in ('pickly_engine.yml', 'scrape.yml', 'scrape_away.yml', 'editorial_agent.yml', 'odds_movement_intel.yml'):
        p = os.path.join(WF, name)
        with open(p, encoding='utf-8') as fh:
            doc = yaml.safe_load(fh.read())
        wf_docs[name] = (doc, doc.get('on', doc.get(True)) or {})

    _, p_on = wf_docs['pickly_engine.yml']
    expected_engine_crons = [
        '7 2 * * *', '7 3 * * *',
        '7 6 * * *', '7 7 * * *',
        '7 13 * * *', '7 14 * * *',
        '7 17 * * *', '7 18 * * *',
    ]
    assert [c['cron'] for c in (p_on.get('schedule') or [])] == expected_engine_crons

    p_name = wf_docs['pickly_engine.yml'][0]['name']
    h_doc, h_on = wf_docs['scrape.yml']
    assert h_on.get('workflow_run', {}).get('workflows') == [p_name]
    assert [c['cron'] for c in (h_on.get('schedule') or [])] == ['43 7,12,17 * * *']

    _, a_on = wf_docs['scrape_away.yml']
    assert not a_on.get('schedule'), 'Away scraper must wait for Home via workflow_run, not run on separate cron'
    assert a_on.get('workflow_run', {}).get('workflows') == [h_doc['name']]

    _, e_on = wf_docs['editorial_agent.yml']
    assert p_name in (e_on.get('workflow_run', {}).get('workflows') or [])

    _, om_on = wf_docs['odds_movement_intel.yml']
    assert p_name in (om_on.get('workflow_run', {}).get('workflows') or [])


def test_dst_gates_are_immune_to_cron_delay():
    """DST-paired scheduled workflows must gate on TZ offset + github.event.schedule, not wall-clock LOCAL_HOUR."""
    dst_workflows = (
        'pickly_engine.yml',
        'pickly_afternoon_email.yml',
        'odds_movement_intel.yml',
        'oddssafari_upcoming.yml',
    )
    cron_re = re.compile(r"['\"](\d+\s+[\d,*/-]+\s+\*\s+\*\s+\*)['\"]")
    for name in dst_workflows:
        text, crons = _load(os.path.join(WF, name))
        assert 'github.event.schedule' in text, f'{name} missing github.event.schedule'
        assert 'date +%z' in text, f'{name} missing date +%z'
        for m in cron_re.finditer(text):
            assert m.group(1) in crons, f'{name}: gate references cron {m.group(1)!r} not in on.schedule {crons}'

    for path in FILES:
        text, _ = _load(path)
        base = os.path.basename(path)
        if 'Skipping duplicate DST fire' in text:
            assert 'LOCAL_HOUR' not in text, f'{base} uses fragile LOCAL_HOUR with duplicate DST skip'
            assert 'date +%z' in text and 'github.event.schedule' in text, (
                f'{base} must gate DST skips on TZ offset + github.event.schedule'
            )
        assert 'not 09 or 15' not in text, f'{base} still uses wall-clock LOCAL_HOUR schedule skip'
