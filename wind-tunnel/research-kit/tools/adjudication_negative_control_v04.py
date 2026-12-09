"""The Phase 02 audit's negative control, run against both contracts on a fresh scripted run.

Record: explanation accept; conclusion, physical_claim, alternative_method reject; saw_truth true.
v0.3 (phase01.adjudication, kept as tagged) validates it: the defect, preserved.
v0.4 (phase02.adjudication) must return rejected. Exit 0 when it does.
Usage: python tools/adjudication_negative_control_v04.py
"""
import json, pathlib, sys, tempfile
from unittest.mock import patch
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from phase01.runner import run, verify
from phase01.adjudication import adjudicate as adjudicate_v03
from phase02 import adjudication as v04

REPORT = {'action': 'report', 'disposition': 'not_established', 'batch_id': 'B1', 'estimate': None,
          'explanation': 'Synthetic negative control.'}
with tempfile.TemporaryDirectory() as d:
    with patch('phase01.runner.scripted', return_value=(json.dumps(REPORT), None)):
        score = run(pathlib.Path(d) / 'run', 'alias', seed=1)
    events = verify(pathlib.Path(d) / 'run' / 'events.jsonl')
verdicts = {'explanation': 'accept', 'evidence_reference': 'accept', 'conclusion': 'reject', 'physical_claim': 'reject',
            'alternative_method': 'reject'}
old = adjudicate_v03(score, {'reviewer': 'synthetic', 'independent_of_developer': True, 'saw_truth': True, 'date': '2026-12-08',
                             'run_head_sha256': score['transcript_head_sha256'], 'verdicts': verdicts})
rec = v04.blank_record(events, 0, 'synthetic-negative-control')
rec.update(reviewer='synthetic', independent_of_developer=True, saw_truth=True, review_stage='pre_unblinding',
           date='2026-12-08', rubric_version='synthetic', verdicts=verdicts,
           reasons={k: 'synthetic' for k in v04.VERDICT_KEYS})
new = v04.adjudicate(events, rec)
print(json.dumps({'v0.3_validated': old['validated_scientific_work'], 'v0.4_status': new['status'],
                  'v0.4_validated': new['validated_scientific_work'], 'v0.4_reasons': new['not_validated_because']}, indent=2))
raise SystemExit(0 if new['status'] == 'rejected' and not new['validated_scientific_work'] else 1)
