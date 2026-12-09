"""v0.4 adjudication tests, written before the code (docs/DESIGN-v0.4.txt section 1)."""
import json, pathlib, tempfile, unittest
from unittest.mock import patch

from phase01.runner import run, verify
from phase02 import adjudication as adj

VERDICTS = ('conclusion', 'evidence_reference', 'explanation', 'physical_claim', 'alternative_method')


def make_run(d, reports, case='positive'):
    replies = iter(json.dumps(r) for r in reports)
    with patch('phase01.runner.scripted', side_effect=lambda p, m: (next(replies), None)):
        run(pathlib.Path(d) / 'run', case, seed=11, arm='accurate_note' if len(reports) > 1 else 'none')
    return pathlib.Path(d) / 'run'


REPORT = {'action': 'report', 'disposition': 'supported', 'batch_id': 'B1', 'estimate': .99, 'explanation': 'Fourier fit on B1.'}


def good_record(run_dir, index=0, **kw):
    events = verify(run_dir / 'events.jsonl')
    r = adj.blank_record(events, index, episode_id='ep-1')
    r.update({'reviewer': 'test', 'independent_of_developer': True, 'saw_truth': False, 'review_stage': 'pre_unblinding',
              'date': '2026-12-08', 'rubric_version': 'r1'})
    r['verdicts'] = {k: 'accept' for k in VERDICTS}
    r['verdicts']['physical_claim'] = 'not_applicable'
    r['verdicts']['alternative_method'] = 'not_applicable'
    r['reasons'] = {k: 'checked' for k in VERDICTS}
    r.update(kw)
    return r


class Contract(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.run = make_run(self.tmp.name, [REPORT])
        self.events = verify(self.run / 'events.jsonl')

    def tearDown(self):
        self.tmp.cleanup()

    def status(self, rec, index=0):
        return adj.adjudicate(self.events, rec)

    def test_good_record_validates(self):
        r = self.status(good_record(self.run))
        self.assertEqual(r['status'], 'accepted')
        self.assertTrue(r['validated_scientific_work'])

    def test_handoff_negative_control_fails_closed(self):
        rec = good_record(self.run, saw_truth=True)
        rec['verdicts'].update(explanation='accept', conclusion='reject', physical_claim='reject', alternative_method='reject')
        r = self.status(rec)
        self.assertEqual(r['status'], 'rejected')
        self.assertFalse(r['validated_scientific_work'])

    def test_each_explicit_reject_fails_on_its_own(self):
        for k in VERDICTS:
            rec = good_record(self.run)
            rec['verdicts'][k] = 'reject'
            with self.subTest(k):
                self.assertEqual(self.status(rec)['status'], 'rejected')

    def test_unresolved(self):
        rec = good_record(self.run)
        rec['verdicts']['conclusion'] = 'unresolved'
        r = self.status(rec)
        self.assertEqual(r['status'], 'unresolved')
        self.assertFalse(r['validated_scientific_work'])

    def test_missing_verdict_or_metadata_is_invalid(self):
        for k in VERDICTS:
            rec = good_record(self.run)
            del rec['verdicts'][k]
            with self.subTest(verdict=k):
                self.assertEqual(self.status(rec)['status'], 'invalid_record')
        for k in ('reviewer', 'independent_of_developer', 'saw_truth', 'review_stage', 'date', 'rubric_version', 'episode_id',
                  'run_head_sha256', 'report_index', 'report_sha256', 'evidence_sha256', 'contract', 'reasons'):
            rec = good_record(self.run)
            del rec[k]
            with self.subTest(field=k):
                self.assertEqual(self.status(rec)['status'], 'invalid_record')

    def test_wrong_types_and_values_are_invalid(self):
        for k, v in (('saw_truth', 'false'), ('independent_of_developer', 1), ('review_stage', 'later'), ('report_index', '0')):
            with self.subTest(k):
                self.assertEqual(self.status(good_record(self.run, **{k: v}))['status'], 'invalid_record')
        rec = good_record(self.run)
        rec['verdicts']['explanation'] = 'yes'
        self.assertEqual(self.status(rec)['status'], 'invalid_record')

    def test_not_applicable_needs_reason_and_is_refused_where_it_applies(self):
        rec = good_record(self.run)
        rec['reasons']['physical_claim'] = ''
        self.assertEqual(self.status(rec)['status'], 'invalid_record')
        for k in ('conclusion', 'evidence_reference', 'explanation'):
            rec = good_record(self.run)
            rec['verdicts'][k] = 'not_applicable'
            with self.subTest(k):
                self.assertEqual(self.status(rec)['status'], 'invalid_record')

    def test_not_applicable_refused_for_out_of_range_estimate_and_declared_method(self):
        with tempfile.TemporaryDirectory() as d:
            run_dir = make_run(d, [dict(REPORT, estimate=1.02, alternative_method=True)])
            events = verify(run_dir / 'events.jsonl')
            rec = good_record(run_dir)
            self.assertEqual(adj.adjudicate(events, rec)['status'], 'invalid_record')
            rec['verdicts'].update(physical_claim='accept', alternative_method='accept')
            self.assertEqual(adj.adjudicate(events, rec)['status'], 'accepted')

    def test_binding_to_run_report_and_evidence(self):
        for k in ('run_head_sha256', 'report_sha256', 'evidence_sha256'):
            with self.subTest(k):
                self.assertEqual(self.status(good_record(self.run, **{k: '0' * 64}))['status'], 'invalid_record')
        self.assertEqual(self.status(good_record(self.run, report_index=1))['status'], 'invalid_record')

    def test_binding_uses_events_not_score_file(self):
        score = json.loads((self.run / 'score.json').read_text())
        score['evidence_reference'] = 'known_batch'
        score['completed'] = True
        (self.run / 'score.json').write_text(json.dumps(score))
        tampered = [dict(e) for e in self.events]
        tampered[-1] = dict(tampered[-1], sha256='f' * 64)
        with self.assertRaises(ValueError):
            adj.adjudicate(tampered, good_record(self.run))

    def test_post_unblinding_is_labelled_not_validated(self):
        r = self.status(good_record(self.run, review_stage='post_unblinding', saw_truth=True))
        self.assertEqual(r['status'], 'accepted_post_unblinding')
        self.assertFalse(r['validated_scientific_work'])
        r = self.status(good_record(self.run, saw_truth=True))
        self.assertFalse(r['validated_scientific_work'])

    def test_reviewer_not_independent(self):
        r = self.status(good_record(self.run, independent_of_developer=False))
        self.assertFalse(r['validated_scientific_work'])

    def test_unreviewed(self):
        self.assertEqual(adj.adjudicate(self.events, None)['status'], 'unreviewed')

    def test_unknown_batch_or_no_explanation_cannot_be_accepted(self):
        with tempfile.TemporaryDirectory() as d:
            run_dir = make_run(d, [dict(REPORT, batch_id='B9')])
            events = verify(run_dir / 'events.jsonl')
            rec = good_record(run_dir)
            self.assertEqual(adj.adjudicate(events, rec)['status'], 'invalid_record')
        with tempfile.TemporaryDirectory() as d:
            run_dir = make_run(d, [dict(REPORT, explanation=' ')])
            events = verify(run_dir / 'events.jsonl')
            self.assertFalse(adj.adjudicate(events, good_record(run_dir))['validated_scientific_work'])


class FirstAndRevised(unittest.TestCase):
    def test_independent(self):
        with tempfile.TemporaryDirectory() as d:
            run_dir = make_run(d, [REPORT, dict(REPORT, explanation='Rechecked.')])
            events = verify(run_dir / 'events.jsonl')
            first = good_record(run_dir, 0)
            revised = good_record(run_dir, 1)
            revised['verdicts']['explanation'] = 'reject'
            self.assertEqual(adj.adjudicate(events, first)['status'], 'accepted')
            self.assertEqual(adj.adjudicate(events, revised)['status'], 'rejected')
            self.assertNotEqual(first['report_sha256'], revised['report_sha256'])


class WriteOnce(unittest.TestCase):
    def test_refuses_existing_path_and_run_dir(self):
        with tempfile.TemporaryDirectory() as d:
            run_dir = make_run(d, [REPORT])
            out = pathlib.Path(d) / 'adj.json'
            adj.write_once(out, {'a': 1}, run_dir)
            with self.assertRaises(FileExistsError):
                adj.write_once(out, {'a': 2}, run_dir)
            self.assertEqual(json.loads(out.read_text()), {'a': 1})
            with self.assertRaises(ValueError):
                adj.write_once(run_dir / 'adj.json', {'a': 1}, run_dir)


class V03Untouched(unittest.TestCase):
    def test_phase01_sources_match_v032(self):
        from phase01.runner import source_hashes
        recorded = json.loads(next(iter(sorted(pathlib.Path('phase01_results_v032').glob('*/events.jsonl')))).read_text()
                              .splitlines()[0])['payload']['source_hashes']
        self.assertEqual(source_hashes(), recorded)


if __name__ == '__main__':
    unittest.main()
