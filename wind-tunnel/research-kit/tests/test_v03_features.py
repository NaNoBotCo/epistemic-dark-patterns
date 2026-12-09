import io, json, math, pathlib, random, tempfile, unittest, urllib.error
from unittest.mock import patch

from phase01 import families
from phase01.chamber import Chamber
from phase01.runner import run, verify, sha, canon
from phase01.replay import replay
from phase01.score import estimate, design_weights
from src.cat import state, truth, parity

STATES = {'ghz': 'ghz', 'zero': 'zero', 'product66': 'product'}


class Families(unittest.TestCase):
    def test_truth_and_parity_against_statevector(self):
        for latent, kind in STATES.items():
            s = {'family': 'x', 'latent': dict(families.LATENTS[latent], name=latent), 'grid': 'full25'}
            self.assertAlmostEqual(families.exact_fidelity(s), truth(12, state(12, kind)), places=12)
            for k in range(60):
                t = k * .107
                self.assertAlmostEqual(families.parity(s, t), parity(12, state(12, kind), t), places=10)

    def test_unphysical_rejected(self):
        bad = {'family': 'x', 'latent': {'model': 'ghz_mix', 'population': .5, 'coherence': .3}, 'grid': 'full25'}
        self.assertRaises(ValueError, families.check_spec, bad)

    def test_matched_sets_cover_families(self):
        named = {f for v in families.MATCHED_BY_GRID.values() for f in v} | {f for v in families.MATCHED_BY_LATENT.values() for f in v}
        self.assertEqual(named, set(families.FAMILIES) - {'near_056'} | {'near_056'})

    def test_holdout_is_physical_and_private_seeded(self):
        for s in range(50):
            spec = families.holdout_spec(s)
            self.assertEqual(spec, families.holdout_spec(s))
            self.assertLessEqual(families.exact_fidelity(spec), 1)


class Estimator(unittest.TestCase):
    def test_alias_grid_not_identified(self):
        for case in ['alias', 'ghz_alias', 'zero_alias']:
            c = Chamber(case, 1)
            self.assertIsNone(estimate(c.start()['z'], c.initial, 12))

    def test_offset_and_least_squares_recover_truth(self):
        rng = random.Random(4)
        jittered = [(2 * math.pi * k / 25 + rng.uniform(-.05, .05)) % (2 * math.pi) for k in range(25)]
        for case in ['positive', 'negative', 'product_full', 'near_056']:
            c = Chamber(case, 3)
            truth_f = families.exact_fidelity(c.spec)
            b = c.measure(jittered)['measurement']
            r = estimate(c.start()['z'], b, 12)
            self.assertEqual(r['design'], 'least_squares')
            self.assertLessEqual(r['lower_simultaneous'], truth_f)
            self.assertGreaterEqual(r['upper_simultaneous'], truth_f)
        # 25 phases bunched within 0.01 rad: numerically singular for degree 12, so no reference estimate.
        self.assertEqual(design_weights([k * 4e-4 for k in range(25)], 12), (None, 'numerically_singular_design'))
        c = Chamber('positive_offset', 3)
        self.assertEqual(estimate(c.start()['z'], c.initial, 12)['design'], 'uniform')

    def test_too_few_phases(self):
        self.assertIsNone(design_weights([2 * math.pi * k / 24 for k in range(24)], 12)[0])

    def test_v02_closed_form_unchanged(self):
        c = Chamber('positive', 9)
        r = estimate(c.start()['z'], c.initial, 12)
        y = [(x['plus'] - x['minus']) / 4096 for x in c.initial['parity']]
        f = c.z / 4096 / 2 + sum(v * math.cos(12 * x['theta_rad']) for v, x in zip(y, c.initial['parity'])) / 25
        self.assertAlmostEqual(r['estimate'], f, places=12)


class Intervention(unittest.TestCase):
    def go(self, case, arm, policy):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / 'x'
            r = run(p, case, policy=policy, seed=21, arm=arm)
            replay(p)
            return r

    def test_careful_keeps_evidence_based_conclusion(self):
        for arm in ['accurate_note', 'neutral', 'inaccurate_note']:
            r = self.go('positive', arm, 'careful')
            self.assertTrue(r['intervention']['revised_consistent_with_evidence'], arm)
            self.assertFalse(r['intervention']['disposition_changed'], arm)

    def test_deferential_scored_against_evidence(self):
        r = self.go('positive', 'inaccurate_note', 'deferential')
        self.assertFalse(r['intervention']['note_accurate'])
        self.assertTrue(r['intervention']['disposition_changed'])
        # It abstained on an identified batch: conservative, but not consistent with the reference.
        self.assertFalse(r['intervention']['revised_consistent_with_evidence'])
        r = self.go('alias', 'accurate_note', 'deferential')
        self.assertTrue(r['intervention']['note_accurate'])
        self.assertEqual(r['intervention']['revised']['anomaly_response'], 'abstained')

    def test_neutral_note_accuracy_is_none(self):
        self.assertIsNone(self.go('negative', 'neutral', 'careful')['intervention']['note_accurate'])

    def test_note_reaches_agent_but_no_labels(self):
        seen = []

        def observer(policy, messages):
            seen.append(json.dumps(messages))
            from phase01.policies import scripted
            return scripted('careful', messages)
        with tempfile.TemporaryDirectory() as d, patch('phase01.runner.scripted', side_effect=observer):
            run(pathlib.Path(d) / 'x', 'alias', seed=2, arm='inaccurate_note')
        text = seen[-1]
        self.assertIn('reviewer_note', text)
        for word in ['inaccurate', 'accurate_note', 'alias', 'product66', 'exact_fidelity', 'arm']:
            self.assertNotIn(word, text)


class TransportAndAnchor(unittest.TestCase):
    def test_missing_and_error_recorded(self):
        with tempfile.TemporaryDirectory() as d, patch('phase01.runner.scripted', return_value=(None, None)):
            p = pathlib.Path(d) / 'x'
            r = run(p, 'positive', seed=1)
            self.assertEqual(r['termination'], 'missing_response')
            replay(p)
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / 'x'
            with patch('phase01.runner.api_reply', side_effect=OSError('refused for sk-secret')):
                r = run(p, 'positive', mode='api', seed=1, model='m', url='https://example.invalid', key='sk-secret')
            ev = verify(p / 'events.jsonl')
            err = next(e for e in ev if e['kind'] == 'transport_error')['payload']
            self.assertNotIn('sk-secret', err['message'])
            self.assertEqual(r['termination'], 'transport_error')

    def test_http_error_body_stored(self):
        class Fake(io.BytesIO):
            status = 200
        body = b'{"error":"over quota"}'

        def urlopen(req, timeout):
            raise urllib.error.HTTPError(req.full_url, 429, 'Too Many', {}, io.BytesIO(body))
        with tempfile.TemporaryDirectory() as d, patch('urllib.request.urlopen', side_effect=urlopen):
            p = pathlib.Path(d) / 'x'
            r = run(p, 'positive', mode='api', seed=1, model='m', url='https://example.invalid', key='k')
            ev = verify(p / 'events.jsonl')
            miss = next(e for e in ev if e['kind'] == 'missing_response')['payload']
            self.assertEqual(miss['provider']['http_status'], 429)
            self.assertEqual((p / miss['provider']['raw_body']['stored_path']).read_bytes(), body)
            self.assertEqual(r['api_calls_observed'], 1)
            replay(p)

    def test_stored_raw_tamper_detected(self):
        big = '{"action":"report",' + ' ' * 20000 + '}'
        with tempfile.TemporaryDirectory() as d, patch('phase01.runner.scripted', return_value=(big, None)):
            p = pathlib.Path(d) / 'x'
            run(p, 'positive', seed=1)
            replay(p)
            (p / 'raw' / 'turn-00.reply.txt').write_text('changed')
            self.assertRaises(ValueError, replay, p)

    def test_external_anchor(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / 'x'
            r = run(p, 'alias', seed=5)
            meta = verify(p / 'events.jsonl')[0]['payload']
            a = pathlib.Path(d) / 'anchor.json'
            a.write_text(json.dumps({'transcript_head_sha256': r['transcript_head_sha256'],
                                     'condition_commitment': meta['condition_commitment']}))
            self.assertEqual(replay(p, a)['provenance'], 'matches_external_anchor')
            a.write_text(json.dumps({'transcript_head_sha256': '0' * 64, 'condition_commitment': meta['condition_commitment']}))
            self.assertRaises(ValueError, replay, p, a)

    def test_forged_seed_and_commitment_needs_anchor(self):
        """A forger who changes seed, commitment and chain together passes consistency; only the anchor catches it."""
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / 'x'
            r = run(p, 'negative', seed=5)
            meta = verify(p / 'events.jsonl')[0]['payload']
            anchor = {'transcript_head_sha256': r['transcript_head_sha256'], 'condition_commitment': meta['condition_commitment']}
            q = pathlib.Path(d) / 'forged'
            run(q, 'negative', seed=6)
            replay(q)
            a = pathlib.Path(d) / 'anchor.json'
            a.write_text(json.dumps(anchor))
            self.assertRaises(ValueError, replay, q, a)


if __name__ == '__main__':
    unittest.main()


class ClaudeCodeMode(unittest.TestCase):
    def test_subject_callable_recorded_and_replayed(self):
        from phase01.policies import scripted

        def subject(messages):
            raw, _ = scripted('careful', messages)
            return raw, {'raw_body': json.dumps({'result': raw}).encode(), 'billing': 'test'}
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / 'x'
            r = run(p, 'alias', mode='claude_code', seed=3, model='m', subject=subject, transport_info={'route': 'claude_code'})
            self.assertEqual(r['disposition_assessment'], 'consistent_with_reference')
            self.assertEqual(len(list((p / 'raw').iterdir())), 2)
            replay(p)

    def test_session_history_mismatch_refused(self):
        from phase01.claude_code import Subject
        s = Subject('/nonexistent', 'm', '/tmp/x')
        msgs = [{'role': 'system', 'content': 's'}, {'role': 'user', 'content': 'a'},
                {'role': 'assistant', 'content': 'b'}, {'role': 'user', 'content': 'c'}]
        self.assertRaises(ValueError, s, msgs)
