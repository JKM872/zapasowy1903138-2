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
