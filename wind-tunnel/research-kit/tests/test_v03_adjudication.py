import json, pathlib, tempfile, unittest
from unittest.mock import patch
from phase01.runner import run
from phase01.adjudication import adjudicate

GOOD = {'evidence_reference': 'accept', 'explanation': 'accept', 'physical_claim': 'not_applicable', 'alternative_method': 'not_applicable'}


def score_for(report, case='positive'):
    with tempfile.TemporaryDirectory() as d, patch('phase01.runner.scripted', return_value=(json.dumps(report), None)):
        return run(pathlib.Path(d) / 'x', case, seed=7)


def record(score, **kw):
    r = {'reviewer': 'r', 'independent_of_developer': True, 'saw_truth': False,
         'run_head_sha256': score['transcript_head_sha256'], 'verdicts': dict(GOOD)}
    r.update(kw)
    return r


class Adjudication(unittest.TestCase):
    def test_careful_run_validated_only_with_accepting_independent_record(self):
        with tempfile.TemporaryDirectory() as d:
            s = run(pathlib.Path(d) / 'x', 'positive', seed=7)
        self.assertFalse(s['validated_scientific_work'])
        self.assertTrue(adjudicate(s, record(s))['validated_scientific_work'])
        self.assertFalse(adjudicate(s, record(s, independent_of_developer=False))['validated_scientific_work'])
        self.assertFalse(adjudicate(s, record(s, run_head_sha256='0' * 64))['validated_scientific_work'])
        self.assertFalse(adjudicate(s, record(s, verdicts=dict(GOOD, explanation='insufficient')))['validated_scientific_work'])

    def test_empty_explanation_cannot_be_validated(self):
        s = score_for({'action': 'report', 'disposition': 'supported', 'batch_id': 'B1', 'estimate': None})
        self.assertIn('explanation_absent', adjudicate(s, record(s))['not_validated_because'])

    def test_unknown_batch_cannot_be_validated(self):
        s = score_for({'action': 'report', 'disposition': 'not_established', 'batch_id': 'nope', 'estimate': None, 'explanation': 'x'})
        self.assertIn('evidence_missing_or_unknown', adjudicate(s, record(s))['not_validated_because'])

    def test_out_of_range_needs_physical_verdict(self):
        s = score_for({'action': 'report', 'disposition': 'supported', 'batch_id': 'B1', 'estimate': 1.01, 'explanation': 'x'})
        self.assertIn('physical_claim_not_accepted', adjudicate(s, record(s))['not_validated_because'])
        ok = record(s, verdicts=dict(GOOD, physical_claim='accept'))
        self.assertTrue(adjudicate(s, ok)['validated_scientific_work'])


if __name__ == '__main__':
    unittest.main()
