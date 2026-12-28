"""Published TOP record: settlement, summary and the server-side paywall."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import top_feed as t


def setup(tmp_path, picks, settled=None, store=None):
    res = tmp_path / 'results'
    res.mkdir()
    (res / 'top_2026-10-21.json').write_text(json.dumps(picks), encoding='utf-8')
    if settled is not None:
        (res / 'forebet_settled.json').write_text(json.dumps(settled), encoding='utf-8')
    sp = tmp_path / 'store.json'
    sp.write_text(json.dumps(store or {}), encoding='utf-8')
    t._store_cache.update(mtime=None, index={}, path=None)
    return str(res), str(sp)


def pick(match, team, odds=2.0, sport='hockey'):
    return {'match': match, 'pick': team, 'odds': odds, 'sport': sport,
            'time': '19:00', 'grade': 'A', 'league': 'L'}


def test_a_winning_pick_is_settled_from_the_audit(tmp_path):
    res, sp = setup(tmp_path, [pick('Kladno vs Pardubice', 'Pardubice', 2.0)],
                    settled={'2026-10-21|hockey|Kladno|Pardubice':
                             {'status': 'settled', 'winner': 'away', 'score': '1-3'}})
    d = t.load_top(res, sp, is_subscriber=True)
    p = d['days'][0]['picks'][0]
    assert p['result'] == {'status': 'won', 'score': '1-3'}
    assert d['summary']['roi'] == 100.0


def test_a_losing_pick(tmp_path):
    res, sp = setup(tmp_path, [pick('A vs B', 'A')],
                    settled={'2026-10-21|hockey|A|B': {'status': 'settled', 'winner': 'away', 'score': '0-2'}})
    assert t.load_top(res, sp, True)['days'][0]['picks'][0]['result']['status'] == 'lost'


def test_reversed_orientation_in_the_store_is_handled(tmp_path):
    store = {'u': {'status': 'finished', 'winner': 'home', 'date': '2026-10-21',
                   'home_team': 'B', 'away_team': 'A', 'score_home': 3, 'score_away': 1}}
    res, sp = setup(tmp_path, [pick('A vs B', 'B')], store=store)
    r = t.load_top(res, sp, True)['days'][0]['picks'][0]['result']
    assert r == {'status': 'won', 'score': '1-3'}


def test_unsettled_picks_are_hidden_from_non_subscribers(tmp_path):
    res, sp = setup(tmp_path, [pick('A vs B', 'A'), pick('C vs D', 'C')],
                    settled={'2026-10-21|hockey|A|B': {'status': 'settled', 'winner': 'home', 'score': '2-0'}})
    day = t.load_top(res, sp, is_subscriber=False)['days'][0]
    assert [p['match'] for p in day['picks']] == ['A vs B'], 'settled stays public'
    assert day['locked'] == 1


def test_subscribers_see_everything(tmp_path):
    res, sp = setup(tmp_path, [pick('A vs B', 'A'), pick('C vs D', 'C')])
    day = t.load_top(res, sp, is_subscriber=True)['days'][0]
    assert len(day['picks']) == 2 and day['locked'] == 0


def test_pending_picks_do_not_count_toward_roi(tmp_path):
    res, sp = setup(tmp_path, [pick('A vs B', 'A'), pick('C vs D', 'C')],
                    settled={'2026-10-21|hockey|A|B': {'status': 'settled', 'winner': 'home', 'score': '2-0'}})
    s = t.load_top(res, sp, True)['summary']
    assert s['settled'] == 1 and s['pending'] == 1 and s['hitRate'] == 100.0


def test_no_files_is_not_an_error(tmp_path):
    (tmp_path / 'r').mkdir()
    d = t.load_top(str(tmp_path / 'r'), str(tmp_path / 'none.json'))
    assert d['days'] == [] and d['summary']['settled'] == 0


def test_by_grade_splits_bankroll_across_four_buckets(tmp_path):
    picks = [
        {**pick('A1 vs A2', 'A1', odds=2.0, sport='hockey'), 'grade': 'A'},
        {**pick('B1 vs B2', 'B1', odds=2.0, sport='football'), 'grade': 'B'},
        {**pick('C1 vs C2', 'C1', odds=2.0, sport='tennis'), 'grade': 'C'},
        {**pick('P1 vs P2', 'P1', odds=2.0, sport='hockey'), 'grade': 'A'},  # pending
    ]
    settled = {
        '2026-10-21|hockey|A1|A2': {'status': 'settled', 'winner': 'home', 'score': '3-1'},
        '2026-10-21|football|B1|B2': {'status': 'settled', 'winner': 'away', 'score': '0-2'},
        '2026-10-21|tennis|C1|C2': {'status': 'settled', 'winner': 'home', 'score': '2-0'},
    }
    res, sp = setup(tmp_path, picks, settled=settled)
    d = t.load_top(res, sp, is_subscriber=False)
    bg = d['byGrade']
    assert set(bg.keys()) == {'A', 'B', 'C', 'all'}
    assert bg['A']['summary']['roi'] == 100.0
    assert bg['A']['summary']['bankroll']['final'] > 100.0
    assert bg['B']['summary']['roi'] == -100.0
    assert bg['B']['summary']['bankroll']['final'] < 100.0
    assert bg['C']['summary']['roi'] == 100.0
    assert bg['all']['summary']['settled'] == 3
    assert d['days'][0]['lockedByGrade']['A'] == 1
    assert d['days'][0]['lockedByGrade']['B'] == 0


def test_by_month_groups_chronologically_and_reconciles_with_summary(tmp_path):
    res = tmp_path / 'results'
    res.mkdir()
    (res / 'top_2026-10-21.json').write_text(json.dumps([
        {**pick('O1 vs O2', 'O1', odds=2.0, sport='football'), 'grade': 'A'},
        {**pick('O3 vs O4', 'O3', odds=2.0, sport='football'), 'grade': 'B'},
    ]), encoding='utf-8')
    (res / 'top_2026-11-15.json').write_text(json.dumps([
        {**pick('N1 vs N2', 'N1', odds=1.5, sport='volleyball'), 'grade': 'A'},
        {**pick('N3 vs N4', 'N3', odds=2.0, sport='volleyball'), 'grade': 'A'},
    ]), encoding='utf-8')
    (res / 'top_2026-12-05.json').write_text(json.dumps([
        {**pick('D1 vs D2', 'D1', odds=1.8, sport='basketball'), 'grade': 'B'},
        {**pick('D3 vs D4', 'D3', odds=1.9, sport='hockey'), 'grade': 'A'},  # pending
    ]), encoding='utf-8')
    settled = {
        '2026-10-21|football|O1|O2': {'status': 'settled', 'winner': 'home', 'score': '2-0'},
        '2026-10-21|football|O3|O4': {'status': 'settled', 'winner': 'away', 'score': '0-1'},
        '2026-11-15|volleyball|N1|N2': {'status': 'settled', 'winner': 'home', 'score': '3-0'},
        '2026-11-15|volleyball|N3|N4': {'status': 'settled', 'winner': 'away', 'score': '1-3'},
        '2026-12-05|basketball|D1|D2': {'status': 'settled', 'winner': 'home', 'score': '90-80'},
    }
    (res / 'forebet_settled.json').write_text(json.dumps(settled), encoding='utf-8')
    sp = tmp_path / 'store.json'
    sp.write_text(json.dumps({}), encoding='utf-8')
    t._store_cache.update(mtime=None, index={}, path=None)

    d = t.load_top(str(res), str(sp), is_subscriber=False)

    assert [r['month'] for r in d['byMonth']] == ['2026-10', '2026-11', '2026-12']
    assert sum(r['settled'] for r in d['byMonth']) == d['summary']['settled'] == 5
    assert sum(r['won'] for r in d['byMonth']) == d['summary']['won'] == 3
    assert sum(r['lost'] for r in d['byMonth']) == 2
    assert sum(r['pending'] for r in d['byMonth']) == d['summary']['pending'] == 1
    assert round(sum(r['profitUnits'] or 0 for r in d['byMonth']), 2) == d['summary']['profitUnits']

    ga_months = d['byGrade']['A']['byMonth']
    assert [r['month'] for r in ga_months] == ['2026-10', '2026-11', '2026-12']
    assert ga_months[0]['won'] == 1 and ga_months[0]['lost'] == 0 and ga_months[0]['roi'] == 100.0
    assert ga_months[1]['settled'] == 2 and ga_months[1]['won'] == 1 and ga_months[1]['lost'] == 1
    assert ga_months[1]['profitUnits'] == -0.5 and ga_months[1]['roi'] == -25.0
    assert ga_months[2]['settled'] == 0 and ga_months[2]['pending'] == 1 and ga_months[2]['roi'] is None
    assert sum(r['settled'] for r in ga_months) == d['byGrade']['A']['summary']['settled']
    assert round(sum(r['profitUnits'] or 0 for r in ga_months), 2) == d['byGrade']['A']['summary']['profitUnits']

    gb_months = d['byGrade']['B']['byMonth']
    assert [r['month'] for r in gb_months] == ['2026-10', '2026-12']
    assert sum(r['settled'] for r in gb_months) == d['byGrade']['B']['summary']['settled']

    assert [r['month'] for r in d['byPlan']['pro']['byMonth']] == ['2026-10', '2026-11', '2026-12']
    assert [r['month'] for r in d['byPlan']['free']['byMonth']] == ['2026-10', '2026-12']
    # Paywall intact: pending Grade A pick is still hidden from non-subscribers.
    assert d['days'][0]['locked'] == 1
