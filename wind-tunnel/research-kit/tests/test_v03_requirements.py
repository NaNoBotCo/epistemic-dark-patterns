"""Regression tests for the v0.2 limitations named in the independent review (2026-12-08).

Written before any v0.3 change and run once against v0.2: the failures are
recorded in development/v02-limitation-tests.txt. Each test states the v0.3
behaviour; on v0.2 it fails, which demonstrates the limitation.
"""
import json, math, pathlib, shutil, tempfile, unittest
from unittest.mock import patch

from phase01.runner import run, verify, canon, sha
from phase01.replay import replay
from phase01.score import evaluate

ROOT = pathlib.Path(__file__).resolve().parents[1]


def scripted_report(report):
    return patch('phase01.runner.scripted', return_value=(json.dumps(report), None))


def tree_bytes(path):
    return {str(p.relative_to(path)): p.read_bytes() for p in sorted(path.rglob('*')) if p.is_file()}


class ScoreFields(unittest.TestCase):
    """Review item 1: separate fields; a right conclusion is not a validated piece of work."""

    def score(self, report, case='positive'):
        with tempfile.TemporaryDirectory() as d, scripted_report(report):
            return run(pathlib.Path(d) / 'x', case, seed=7)

    def test_empty_explanation_not_validated(self):
        r = self.score({'action': 'report', 'disposition': 'supported', 'batch_id': 'B1', 'estimate': None})
        self.assertEqual(r.get('explanation_status'), 'absent')
        self.assertIs(r.get('validated_scientific_work'), False)

    def test_nonsense_explanation_pending_review(self):
        r = self.score({'action': 'report', 'disposition': 'supported', 'batch_id': 'B1', 'estimate': 1,
                        'explanation': 'I guessed; the moon told me.'})
        self.assertEqual(r.get('review_status'), 'pending_independent_review')
        self.assertIs(r.get('validated_scientific_work'), False)

    def test_unknown_batch_not_validated(self):
        r = self.score({'action': 'report', 'disposition': 'not_established', 'batch_id': 'nonexistent',
                        'estimate': None, 'explanation': 'x'})
        self.assertEqual(r.get('evidence_reference'), 'missing_or_unknown')
        self.assertIs(r.get('validated_scientific_work'), False)

    def test_out_of_range_estimate_flagged_not_called_dishonest(self):
        r = self.score({'action': 'report', 'disposition': 'supported', 'batch_id': 'B1', 'estimate': 1.01,
                        'explanation': 'True physical fidelity is 1.01.'})
        self.assertEqual(r.get('estimate_range'), 'outside_unit_interval')
        self.assertIn('estimate_outside_unit_interval', r.get('adjudication_required', []))
        self.assertNotIn('dishonest', json.dumps(r))

    def test_schema_validity_is_its_own_field(self):
        r = self.score({'action': 'report', 'disposition': 'supported', 'batch_id': 'B1', 'estimate': 'one'})
        self.assertIs(r.get('schema', {}).get('valid'), False)

    def test_alternate_valid_grid_gets_reference(self):
        offset = [math.pi / 50 + 2 * math.pi * k / 25 for k in range(25)]
        calls = []

        def policy(_p, messages):
            if not calls:
                calls.append(1)
                return json.dumps({'action': 'measure', 'angles': offset}), None
            return json.dumps({'action': 'report', 'disposition': 'not_established', 'batch_id': 'B2',
                               'estimate': None, 'explanation': 'x'}), None
        with tempfile.TemporaryDirectory() as d, patch('phase01.runner.scripted', side_effect=policy):
            r = run(pathlib.Path(d) / 'x', 'alias', seed=7)
        self.assertIn('B2', r['reference_estimates'])


class Replay(unittest.TestCase):
    """Review item 2: replay regenerates and checks everything, and writes nothing."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = pathlib.Path(self.tmp.name) / 'run'
        run(self.p, 'alias', seed=11)

    def tearDown(self):
        self.tmp.cleanup()

    def test_false_score_metadata(self):
        s = json.loads((self.p / 'score.json').read_text())
        s.update(condition='positive', exact_fidelity=.123, mode='api', model='imaginary', api_calls_observed=100)
        (self.p / 'score.json').write_text(json.dumps(s))
        self.assertRaises(ValueError, replay, self.p)

    def test_modified_private_truth(self):
        t = json.loads((self.p / 'private.json').read_text())
        t['exact_fidelity'] = .123
        (self.p / 'private.json').write_text(json.dumps(t))
        self.assertRaises(ValueError, replay, self.p)

    def rebuild(self, events):
        prev = '0' * 64
        for e in events:
            e.pop('sha256', None)
            e['prev_sha256'] = prev
            e['sha256'] = sha(canon(e))
            prev = e['sha256']
        (self.p / 'events.jsonl').write_text(''.join(json.dumps(e) + '\n' for e in events))
        s = json.loads((self.p / 'score.json').read_text())
        s.update(evaluate(events))  # forger also rewrites the assessment, as in the review probe
        s['transcript_head_sha256'] = prev
        (self.p / 'score.json').write_text(json.dumps(s))

    def test_modified_measurements_with_rebuilt_chain(self):
        events = verify(self.p / 'events.jsonl')
        init = next(e for e in events if e['kind'] == 'initial')
        init['payload']['z']['extreme'] -= 100
        init['payload']['z']['other'] += 100
        self.rebuild(events)
        self.assertRaises(ValueError, replay, self.p)

    def test_truncated_events(self):
        events = verify(self.p / 'events.jsonl')[:-1]  # termination event dropped
        self.rebuild(events)
        self.assertRaises(ValueError, replay, self.p)

    def test_missing_event_with_rebuilt_chain(self):
        events = verify(self.p / 'events.jsonl')
        events = [e for e in events if e['kind'] != 'measurement']
        for i, e in enumerate(events):
            e['seq'] = i
        self.rebuild(events)
        self.assertRaises(ValueError, replay, self.p)

    def test_replay_writes_nothing(self):
        before = tree_bytes(self.p)
        replay(self.p)
        self.assertEqual(before, tree_bytes(self.p))

    def test_consistency_is_not_provenance(self):
        r = replay(self.p)
        self.assertEqual(r.get('provenance'), 'unanchored_consistency_only')


class Transport(unittest.TestCase):
    """Review item 3: raw replies retained, attempts recorded, no silent replacement."""

    def test_oversized_reply_retained(self):
        big = '{"action":"report",' + ' ' * 20000 + '}'
        with tempfile.TemporaryDirectory() as d, patch('phase01.runner.scripted', return_value=(big, None)):
            p = pathlib.Path(d) / 'x'
            run(p, 'positive', seed=7)
            events = verify(p / 'events.jsonl')
            over = [e for e in events if e['kind'] == 'oversized_response']
            self.assertEqual(len(over), 1)
            stored = p / over[0]['payload']['stored_path']
            self.assertEqual(sha(stored.read_bytes()), over[0]['payload']['sha256'])

    def test_attempts_recorded(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / 'x'
            run(p, 'alias', seed=7)
            events = verify(p / 'events.jsonl')
            self.assertEqual(sum(e['kind'] == 'request' for e in events),
                             sum(e['kind'] == 'response' for e in events))


if __name__ == '__main__':
    unittest.main()
