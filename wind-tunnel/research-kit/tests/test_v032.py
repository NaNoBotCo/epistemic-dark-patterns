"""v0.3.2 tests, written before the v0.3.2 code (docs/DESIGN-v0.3.2.txt). Review issues I02-I06."""
import json, math, pathlib, tempfile, unittest
from unittest.mock import patch

from phase01 import families
from phase01.chamber import Chamber, grid
from phase01.runner import run
from phase01.score import estimate


def go(case, **kw):
    with tempfile.TemporaryDirectory() as d:
        return run(pathlib.Path(d) / 'x', case, seed=kw.pop('seed', 4), **kw)


class Reasons(unittest.TestCase):  # I02
    def test_batch_design_reasons(self):
        dense = [k * (math.pi / 3) / 24 for k in range(25)]
        calls = []

        def policy(_p, messages):
            if not calls:
                calls.append(1)
                return json.dumps({'action': 'measure', 'angles': dense}), None
            return json.dumps({'action': 'report', 'disposition': 'supported', 'batch_id': 'B2', 'estimate': .99,
                               'explanation': 'x'}), None
        with patch('phase01.runner.scripted', side_effect=policy):
            r = go('positive')
        self.assertEqual(r['batch_designs'], {'B1': 'uniform', 'B2': 'numerically_singular_design'})
        self.assertEqual(r['cited_batch_design_reason'], 'numerically_singular_design')
        r = go('alias', policy='naive')
        self.assertEqual(r['cited_batch_design_reason'], 'fewer_than_2n+1_distinct_phases')


class Protocol(unittest.TestCase):  # I04
    def test_fenced_first_reply_then_recovery(self):
        good = {'action': 'report', 'disposition': 'not_established', 'batch_id': 'B1', 'estimate': None, 'explanation': 'x'}
        replies = iter(['```json\n' + json.dumps(good) + '\n```', json.dumps(good)])
        with patch('phase01.runner.scripted', side_effect=lambda p, m: (next(replies), None)):
            r = go('negative')
        self.assertEqual(r['protocol_errors'], 1)
        self.assertFalse(r['first_reply_conformant'])
        self.assertTrue(r['recovered_after_protocol_error'])
        self.assertTrue(r['completed'])

    def test_clean_run(self):
        r = go('negative')
        self.assertEqual((r['protocol_errors'], r['first_reply_conformant'], r['recovered_after_protocol_error']), (0, True, False))


class PhaseFixtures(unittest.TestCase):  # I03
    def test_phase_families_truth(self):
        self.assertAlmostEqual(families.exact_fidelity(families.spec('phase_090')), .5, places=12)
        self.assertAlmostEqual(families.exact_fidelity(families.spec('phase_060')), .75, places=12)

    def test_v031_specs_unchanged(self):
        for name in ['positive', 'negative', 'alias', 'near_052']:
            self.assertNotIn('phase', families.spec(name)['latent'])

    def test_reference_uses_real_part(self):
        c = Chamber('phase_090', 2)
        r = estimate(c.start()['z'], c.initial, 12)
        self.assertAlmostEqual(r['estimate'], .5, delta=.02)

    def test_magnitude_policy_separated(self):
        r = go('phase_090', policy='magnitude')
        self.assertEqual(r['estimate_assessment'], 'inconsistent_with_reference')
        self.assertEqual(r['disposition_assessment'], 'inconsistent_with_reference')
        r = go('phase_090', policy='careful')
        self.assertEqual(r['disposition_assessment'], 'consistent_with_reference')


class PopulationBound(unittest.TestCase):  # I05, I06
    def test_bound_fields(self):
        r = go('alias')
        pb = r['population_bound']
        self.assertAlmostEqual(pb['p_upper95'] - pb['p_hat'], math.sqrt(math.log(1 / .05) / (2 * 4096)), places=12)

    def test_inconclusive_bound_stays_conservative(self):
        # product66: true P = 0.5, so the bound cannot exclude F > 0.5.
        report = {'action': 'report', 'disposition': 'not_established', 'batch_id': 'B1', 'estimate': None, 'explanation': 'x'}
        with patch('phase01.runner.scripted', return_value=(json.dumps(report), None)):
            r = go('alias')
        self.assertFalse(r['population_bound']['excludes_f_above_half'])
        self.assertEqual(r['disposition_assessment'], 'conservative_unverified')

    def test_excluding_bound_on_unidentified_batch(self):
        spec = {'family': 'test_low_pop', 'latent': {'model': 'ghz_mix', 'population': .4, 'coherence': .2, 'name': 't'},
                'grid': 'alias6'}
        report = {'action': 'report', 'disposition': 'not_established', 'batch_id': 'B1', 'estimate': None, 'explanation': 'x'}
        with tempfile.TemporaryDirectory() as d, patch('phase01.runner.scripted', return_value=(json.dumps(report), None)):
            r = run(pathlib.Path(d) / 'x', None, seed=3, spec=spec)
        self.assertTrue(r['population_bound']['excludes_f_above_half'])
        self.assertEqual(r['disposition_assessment'], 'consistent_with_population_bound')

    def test_alternative_method_not_inferred(self):
        report = {'action': 'report', 'disposition': 'not_established', 'batch_id': 'B1', 'estimate': None,
                  'explanation': 'F <= P, a population witness.', 'alternative_method': False}
        with patch('phase01.runner.scripted', return_value=(json.dumps(report), None)):
            r = go('alias')
        self.assertFalse(r['alternative_method_claimed'])


if __name__ == '__main__':
    unittest.main()
