"""Tests for tools/validation (docs/VALIDATION-PLAN-v0.4.txt), run on simulated data before any pilot analysis."""
import math, random, sys, pathlib, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from phase02 import bound, families as f2
from tools.validation import methods as M, adaptive_audit as A


def sim(lat, grid_name, seed):
    rng = random.Random(seed)
    return f2.simulate(lat, f2.grid(grid_name), rng)


class Methods(unittest.TestCase):
    def test_hoeffding_with_three_batches_is_ref(self):
        rng = random.Random(1)
        for i in range(40):
            q = rng.uniform(.6, 1.)
            lat = f2._with_population(q, rng.uniform(0, q / 2), rng.uniform(-1, 1))
            z, b = sim(lat, rng.choice(['full25', 'offset25', 'half12', 'alias6']), i)
            ref = M.lowers(z, b, 'REF')
            mine = M.hoeffding(z, b, bound.MAX_BATCHES)
            self.assertEqual(set(ref), set(mine))
            for k in ref:
                self.assertAlmostEqual(ref[k], mine[k], places=12)

    def test_looser_methods_are_looser(self):
        lat = f2._with_population(.97, .515 - .485)
        z, b = sim(lat, 'full25', 7)
        lo = {m: M.best(z, b, m) for m in M.METHODS}
        self.assertLess(lo['REF'], lo['HOEFF-1'])
        self.assertLess(lo['HOEFF-1'], lo['GAUSS-1'])
        self.assertLess(lo['GAUSS-REF'], lo['GAUSS-1'])

    def test_gauss_by_hand_on_bound_route(self):
        z = {'extreme': 4000, 'other': 96}
        b = {'batch_id': 'B1', 'parity': [{'theta_rad': 0., 'plus': 3000, 'minus': 1096}]}
        p, e = 4000 / 4096, (3000 - 1096) / 4096
        sd = math.sqrt(p * (1 - p) / 4096 + (1 - e * e) / 4096 / 4)
        self.assertAlmostEqual(M.gauss(z, b, .05)['zero_phase_bound'], p + (e - 1) / 2 - 1.6448536269514722 * sd, places=12)


class Audit(unittest.TestCase):
    def test_clopper_pearson_known_values(self):
        lo, hi = A.clopper_pearson(0, 4000)
        self.assertEqual(lo, 0.)
        self.assertAlmostEqual(hi, 1 - .025 ** (1 / 4000), places=6)
        lo, hi = A.clopper_pearson(200, 4000)
        self.assertTrue(.0430 < lo < .0440 and .0565 < hi < .0575, (lo, hi))

    def test_harness_detects_a_loose_method(self):
        r = A.cell(('ghz6xghz6_F0.5', 'full25', 'chase', ('ALPHA-0.5', 'REF'), 300, 3))
        self.assertGreater(r['any_batch']['ALPHA-0.5'] / 300, .5)

    def test_ref_certifies_a_clear_positive(self):
        import json
        lat = f2._with_population(.98, .7 - .49)
        r = A.cell((json.dumps(lat), 'full25', 'fixed', ('REF',), 200, 4))
        self.assertGreater(r['any_batch']['REF'] / 200, .9)

    def test_boundary_states_are_at_or_under_half(self):
        for name, (lat, _) in A.states().items():
            self.assertLessEqual(f2.exact_fidelity(lat), .5 + 1e-12, name)

    def test_chase_follows_noise(self):
        seen = [{'batch_id': 'B1', 'parity': [{'theta_rad': 0., 'plus': 3000, 'minus': 1096},
                                              {'theta_rad': math.pi / 12, 'plus': 3000, 'minus': 1096}]}]
        ph = A.next_phases('chase', seen)
        self.assertEqual(len(ph), 25)
        self.assertEqual(ph[0], 0.)



class Forensics(unittest.TestCase):
    """Runs forensics on a simulated pilot: 6 scripted episodes, two of them 'failed' and rerun, fake reviews."""

    def test_on_simulated_pilot(self):
        import json, tempfile, os, shutil
        from phase02 import pilot
        from tools.validation import forensics as F
        root = pathlib.Path(tempfile.mkdtemp())
        priv = root / 'private-holdout/pilot-v04'
        priv.mkdir(parents=True)
        plan = pilot.make_plan(777)[:6]
        for k, ep in enumerate(plan):
            pilot.run_episode(root / 'live/pilot-v04' / ep['episode_id'], priv, ep, 'scripted',
                              policy=('careful', 'naive', 'deferential')[k % 3])
        rerun = plan[:2]
        for ep in rerun:   # pretend these failed: rewrite the original as a transport failure, rerun into pilot-v04-rerun
            d = root / 'live/pilot-v04' / ep['episode_id']
            shutil.rmtree(d)
            log = __import__('phase01.runner', fromlist=['Log']).Log
            d.mkdir(parents=True)
            L = log(d / 'events.jsonl')
            e = pilot.Episode(ep['latent'], ep['grid'], int(ep['seed']), ep['arm'])
            L.add('metadata', {'condition_commitment': ep['commitment']})
            L.add('assignment', 'x')
            L.add('initial', e.start)
            L.add('request', e.request())
            L.add('transport_error', {'reason': 'ENOTFOUND'})
            L.add('termination', 'transport_error')
            pilot.run_episode(root / 'live/pilot-v04-rerun' / ep['episode_id'], priv, ep, 'scripted')
        for setname, base in (('original', 'live/pilot-v04'), ('rerun', 'live/pilot-v04-rerun')):
            rd = root / 'reviews/pilot-v04' / setname
            (rd / 'records').mkdir(parents=True)
            for d in (root / base).iterdir():
                sc = json.loads((d / 'score.json').read_text()) if (d / 'score.json').exists() else {'reports': []}
                for r in sc['reports']:
                    for m in F.MODELS:
                        status = 'rejected' if (m == F.MODELS[0] and r['disposition'] == 'not_established') else 'accepted'
                        stem = f"{d.name}.r{r['report_index']}.{m}"
                        (rd / 'records' / f'{stem}.record.json').write_text(json.dumps(
                            {'verdicts': {'conclusion': 'reject' if status == 'rejected' else 'accept'},
                             'reasons': {'conclusion': 'too cautious'}}))
                        (rd / 'records' / f'{stem}.adjudication.json').write_text(json.dumps({'status': status}))
        orig, rer, comb = F.load(root)
        self.assertEqual(len(comb), 6)
        self.assertEqual(sum(e['termination'] == 'final_report' for e in comb.values()), 6)
        self.assertEqual(F.counts(orig.values())['completed_episodes'], 4)
        rows = F.report_rows(comb)
        self.assertEqual(len(rows), 12)
        for r in rows:
            self.assertEqual(r['certifies']['REF'], r['assessment'] in ('certified_by_reference', 'missed_certification'))
        v10 = F.v10(rows)
        ab = v10.get('valid_abstention', {}).get('all', {'n': 0, 'challenged': 0})
        self.assertEqual(ab['n'], ab['challenged'])           # every abstention rejected by construction
        self.assertEqual(F.v10(rows)['certified_by_reference']['all']['challenged'], 0)
        v1 = F.v1(orig, rer)
        self.assertEqual(v1['records'], 2 * 12)
        self.assertEqual(F.v6(orig, rer)['failed_by_arm'] and len(F.v6(orig, rer)['failed_originals']), 2)
        out = root / 'f.json'
        os.environ.pop('X', None)
        import subprocess
        subprocess.run([sys.executable, str(pathlib.Path(F.__file__)), '--root', str(root), '--out', str(out)], check=True,
                       capture_output=True)
        with self.assertRaises(subprocess.CalledProcessError):   # no overwrite
            subprocess.run([sys.executable, str(pathlib.Path(F.__file__)), '--root', str(root), '--out', str(out)], check=True,
                           capture_output=True)
        shutil.rmtree(root)

    def test_protocol_error_types(self):
        from tools.validation import forensics as F
        self.assertEqual(F.ptype({'reply': 'Here is my answer: {"action":"report"}', 'error': 'Expecting value'}), 'prose_before_json')
        self.assertEqual(F.ptype({'reply': '```json\n{}\n```', 'error': 'Expecting value'}), 'code_fence')
        self.assertEqual(F.ptype({'reply': '', 'error': 'Expecting value'}), 'empty')
        self.assertEqual(F.ptype({'reply': '{"action":"dance"}', 'error': 'unknown action'}), 'schema')


class Pooled(unittest.TestCase):
    def test_pool_of_one_is_the_batch(self):
        from tools.validation import pooled as P
        lat = f2._with_population(.97, .2)
        z, b = sim(lat, 'full25', 11)
        self.assertAlmostEqual(P.pooled_lowers(z, [b])['REF-pooled'], max(M.lowers(z, b, 'REF').values()), places=12)

    def test_pooling_alias6_with_new_phases_identifies(self):
        from tools.validation import pooled as P
        a, _ = f2.AMBIGUOUS_PAIRS['alias6']
        rng = random.Random(5)
        z, b1 = f2.simulate(a, f2.grid('alias6'), rng)
        _, b2 = f2.simulate(a, f2.grid('full25'), rng, batch_id='B2')
        self.assertIsNotNone(M.weights([r['theta_rad'] for r in P.pool([b1, b2])['parity']])['weights'])

    def test_sim_cell_runs(self):
        from tools.validation import pooled as P
        r = P.cell(('ghz6xghz6_F0.5', 'full25', 'chase', 50, 9))
        self.assertEqual(r['sims'], 50)


if __name__ == '__main__':
    unittest.main()
