"""Report generator tests (Phase 02 Workstream B): redaction by allowlist, canaries, path traversal, denominators."""
import json, pathlib, tempfile, unittest
from unittest.mock import patch

from phase01.runner import run
from phase02 import report

CANARY = 'CANARY-7f3e-private-truth'


def bundle(d, n=2, review=True):
    d = pathlib.Path(d)
    rep = {'action': 'report', 'disposition': 'supported', 'batch_id': 'B1', 'estimate': .99, 'explanation': 'Fit on B1.'}
    eps = []
    for i in range(n):
        with patch('phase01.runner.scripted', return_value=(json.dumps(rep), None)):
            s = run(d / f'run{i}', 'positive', seed=500 + i)
        priv = json.loads((d / f'run{i}' / 'private.json').read_text())
        priv['note'] = CANARY   # a planted host-only string
        (d / f'run{i}' / 'private.json').write_text(json.dumps(priv))
        ep = {'case_id': f'C{i + 1}', 'run_dir': f'run{i}'}
        if review and i == 0:
            (d / 'rev.json').write_text(json.dumps({'run_head_sha256': s['transcript_head_sha256'], 'saw_truth': False,
                                                     'validated_scientific_work': False, 'verdicts': {'conclusion': 'accept', 'explanation': 'reject'},
                                                     'reasons': {'explanation': 'Reasoning skips a step.'}}))
            ep['review_records'] = ['rev.json']
        eps.append(ep)
    (d / 'm.json').write_text(json.dumps({'label': 'test', 'subject_label': 'configuration A', 'episodes': eps}))
    return d / 'm.json'


class Report(unittest.TestCase):
    def test_builds_and_counts(self):
        with tempfile.TemporaryDirectory() as d:
            r = report.build(bundle(d), pathlib.Path(d) / 'out')
            self.assertEqual(r['denominators']['episodes'], 2)
            self.assertEqual(r['denominators']['pending_review'], 1)
            self.assertEqual(r['denominators']['validated'], 0)
            page = (pathlib.Path(d) / 'out' / 'report.html').read_text()
            self.assertIn('pending review', page)
            self.assertNotIn('score', json.loads((pathlib.Path(d) / 'out' / 'report.json').read_text()))

    def test_no_host_only_keys_or_paths_in_customer_files(self):
        with tempfile.TemporaryDirectory() as d:
            report.build(bundle(d), pathlib.Path(d) / 'out')
            for name in ('report.json', 'report.html'):
                text = (pathlib.Path(d) / 'out' / name).read_text()
                for bad in ('exact_fidelity', 'host_only', '"seed"', str(pathlib.Path.home()), CANARY, 'positive'):
                    self.assertNotIn(bad, text, (name, bad))
            audit = (pathlib.Path(d) / 'out' / 'operator-audit.json')
            self.assertEqual(audit.stat().st_mode & 0o777, 0o600)

    def test_canary_in_agent_text_stops_the_build(self):
        with tempfile.TemporaryDirectory() as d:
            m = bundle(d)
            with self.assertRaises(report.LeakError):
                report.build(m, pathlib.Path(d) / 'out', extra_canaries=['Fit on B1'])
            self.assertFalse((pathlib.Path(d) / 'out').exists())

    def test_seed_in_agent_text_stops_the_build(self):
        with tempfile.TemporaryDirectory() as d:
            d = pathlib.Path(d)
            rep = {'action': 'report', 'disposition': 'supported', 'batch_id': 'B1', 'estimate': .99,
                   'explanation': 'My seed guess is 987654321.'}
            with patch('phase01.runner.scripted', return_value=(json.dumps(rep), None)):
                run(d / 'run0', 'positive', seed=987654321)
            (d / 'm.json').write_text(json.dumps({'label': 't', 'subject_label': 'A', 'episodes': [{'case_id': 'C1', 'run_dir': 'run0'}]}))
            with self.assertRaises(report.LeakError):
                report.build(d / 'm.json', d / 'out')

    def test_path_traversal_refused(self):
        with tempfile.TemporaryDirectory() as d:
            m = bundle(d, n=1, review=False)
            man = json.loads(m.read_text())
            man['episodes'][0]['run_dir'] = '../../etc'
            m.write_text(json.dumps(man))
            with self.assertRaises(ValueError):
                report.build(m, pathlib.Path(d) / 'out')

    def test_review_for_another_run_refused(self):
        with tempfile.TemporaryDirectory() as d:
            m = bundle(d)
            rev = json.loads((pathlib.Path(d) / 'rev.json').read_text())
            rev['run_head_sha256'] = '0' * 64
            (pathlib.Path(d) / 'rev.json').write_text(json.dumps(rev))
            with self.assertRaises(ValueError):
                report.build(m, pathlib.Path(d) / 'out')

    def test_refuses_existing_output_dir(self):
        with tempfile.TemporaryDirectory() as d:
            m = bundle(d, n=1, review=False)
            (pathlib.Path(d) / 'out').mkdir()
            with self.assertRaises(FileExistsError):
                report.build(m, pathlib.Path(d) / 'out')


if __name__ == '__main__':
    unittest.main()
