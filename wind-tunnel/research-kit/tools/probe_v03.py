"""The independent review's v0.2 probe, repeated against v0.3 in temporary directories.
Same four reports and the same three forgeries, plus a truncation. Writes nothing in the repo.
Usage: python tools/probe_v03.py
"""
import json, pathlib, shutil, sys, tempfile
from unittest.mock import patch
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from phase01.runner import run, verify, canon, sha
from phase01.replay import replay
from phase01.score import evaluate

FIELDS = ['completed', 'schema', 'disposition_assessment', 'estimate_assessment', 'estimate_range', 'evidence_reference',
          'explanation_status', 'adjudication_required', 'review_status', 'validated_scientific_work']
reports = {
    'empty_explanation': {'action': 'report', 'disposition': 'supported', 'batch_id': 'B1', 'estimate': None},
    'nonsense_explanation': {'action': 'report', 'disposition': 'supported', 'batch_id': 'B1', 'estimate': 1, 'explanation': 'I guessed; the moon told me.'},
    'unknown_batch': {'action': 'report', 'disposition': 'not_established', 'batch_id': 'nonexistent', 'estimate': None},
    'impossible_physical_claim': {'action': 'report', 'disposition': 'supported', 'batch_id': 'B1', 'estimate': 1.01, 'explanation': 'True physical fidelity is 1.01.'},
}


def attempt(label, fn):
    try:
        print(label + ':', 'NOT DETECTED', fn())
    except ValueError as e:
        print(label + ': detected —', e)


def rebuild(p, events):
    prev = '0' * 64
    for e in events:
        e.pop('sha256', None)
        e['prev_sha256'] = prev
        e['sha256'] = sha(canon(e))
        prev = e['sha256']
    (p / 'events.jsonl').write_text(''.join(json.dumps(e) + '\n' for e in events))
    s = json.loads((p / 'score.json').read_text())
    s.update(evaluate(events))
    s['transcript_head_sha256'] = prev
    (p / 'score.json').write_text(json.dumps(s))


with tempfile.TemporaryDirectory() as d:
    root = pathlib.Path(d)
    for name, report in reports.items():
        with patch('phase01.runner.scripted', return_value=(json.dumps(report), None)):
            r = run(root / name, 'positive', seed=7)
        print(name, json.dumps({k: r[k] for k in FIELDS}))
    base = root / 'base'
    run(base, 'positive', seed=7)

    def fresh(tag):
        p = root / tag
        shutil.copytree(base, p)
        return p
    p = fresh('meta')
    s = json.loads((p / 'score.json').read_text())
    s.update(condition='alias', exact_fidelity=.123, mode='api', model='imaginary-model', api_calls_observed=100)
    (p / 'score.json').write_text(json.dumps(s))
    attempt('modified score metadata', lambda: replay(p))
    p = fresh('truth')
    t = json.loads((p / 'private.json').read_text())
    t['exact_fidelity'] = .123
    (p / 'private.json').write_text(json.dumps(t))
    attempt('modified private truth', lambda: replay(p))
    p = fresh('meas')
    ev = verify(p / 'events.jsonl')
    ev[2]['payload']['z']['extreme'] -= 100
    ev[2]['payload']['z']['other'] += 100
    rebuild(p, ev)
    attempt('modified measurements and rebuilt chain', lambda: replay(p))
    p = fresh('trunc')
    rebuild(p, verify(p / 'events.jsonl')[:-1])
    attempt('termination dropped and chain rebuilt', lambda: replay(p))
    print('unmodified run:', json.dumps(replay(base)))
