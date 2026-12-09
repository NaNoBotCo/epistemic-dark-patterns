"""v0.4 measurement tests, written before the code (docs/DESIGN-v0.4.txt sections 2-5)."""
import cmath, math, random, unittest

from phase01 import families as f1
from phase01.score import estimate as estimate_v03
from phase02 import design, bound, families, score

N = 12
FULL = [2 * math.pi * k / 25 for k in range(25)]


class Design(unittest.TestCase):
    def test_harmonics_even_for_n12(self):
        self.assertEqual(design.harmonics(12), [0, 2, 4, 6, 8, 10, 12])

    def check_weights(self, phases, d):
        # A^T w = e: the weights reproduce the target exactly on every model function.
        for m in design.harmonics(N):
            c = sum(w * math.cos(m * t) for w, t in zip(d['weights'], phases))
            s = sum(w * math.sin(m * t) for w, t in zip(d['weights'], phases))
            self.assertAlmostEqual(c, .5 if m == N else 0., places=9)
            self.assertAlmostEqual(s, 0., places=9)

    def test_full_period(self):
        d = design.design(FULL, N)
        self.assertEqual(d['reason'], 'estimable')
        self.check_weights(FULL, d)
        for w, t in zip(d['weights'], FULL):
            self.assertAlmostEqual(w, math.cos(N * t) / 25, places=12)

    def test_offset(self):
        ph = [math.pi / 50 + t for t in FULL]
        d = design.design(ph, N)
        self.assertEqual(d['reason'], 'estimable')
        self.check_weights(ph, d)

    def test_redundant(self):
        ph = FULL + FULL[:5]
        d = design.design(ph, N)
        self.assertEqual(d['reason'], 'estimable')
        self.check_weights(ph, d)

    def test_thirteen_over_half_period(self):
        ph = [math.pi * k / 13 for k in range(13)]
        d = design.design(ph, N)
        self.assertEqual(d['reason'], 'estimable')
        self.assertEqual(d['rank'], 13)

    def test_target_estimable_rank_deficient(self):
        ph = [math.pi * k / 12 for k in range(12)]
        d = design.design(ph, N)
        self.assertEqual(d['reason'], 'estimable')
        self.assertEqual(d['rank'], 12)
        self.check_weights(ph, d)

    def test_alias_grid_not_estimable(self):
        d = design.design(f1.GRIDS['alias6'](), N)
        self.assertEqual(d['reason'], 'target_not_estimable')
        self.assertIsNone(d['weights'])

    def test_singular(self):
        d = design.design([0.3] * 25, N)
        self.assertEqual(d['reason'], 'target_not_estimable')

    def test_restricted_short_window(self):
        # smoke-1's B2: 25 phases on [0, pi/3]. Changed after the first run of this test (it expected rejection):
        # the predeclared COND_MAX 1e8 admits this design (condition 4.3e6), so the interval is the safeguard.
        ph = [k * (math.pi / 3) / 24 for k in range(25)]
        d = design.design(ph, N)
        self.assertEqual(d['reason'], 'estimable')
        self.assertGreater(d['condition'], 1e6)
        z = {'extreme': 4096, 'other': 0}
        b = {'batch_id': 'B2', 'parity': [{'theta_rad': t, 'plus': 4096, 'minus': 0} for t in ph]}
        f, _ = bound.fourier(z, b, N)
        self.assertLess(f['lower'], f['estimate'] - 10)

    def test_no_phases(self):
        self.assertEqual(design.design([], N)['reason'], 'no_phases')


def density4(rng):
    g = [[complex(rng.gauss(0, 1), rng.gauss(0, 1)) for _ in range(16)] for _ in range(16)]
    rho = [[sum(g[i][k] * g[j][k].conjugate() for k in range(16)) for j in range(16)] for i in range(16)]
    tr = sum(rho[i][i].real for i in range(16))
    return [[x / tr for x in row] for row in rho]


def parity4(rho, t):
    total = 0
    for a in range(16):
        b = a ^ 15
        amp = 1
        for q in range(4):
            amp *= cmath.exp(1j * t) if (a >> q) & 1 else cmath.exp(-1j * t)
        total += rho[b][a] * amp
    return total.real


class BoundMath(unittest.TestCase):
    def test_bound_holds_on_random_4qubit_states(self):
        rng = random.Random(5)
        for _ in range(40):
            rho = density4(rng)
            p = (rho[0][0] + rho[15][15]).real
            fid = (p + 2 * rho[0][15].real) / 2
            for t in (0, math.pi / 2, math.pi, 3 * math.pi / 2):
                self.assertGreaterEqual(fid + 1e-12, p + (parity4(rho, t) - 1) / 2)

    def test_bound_fails_off_eligible_phase(self):
        rho = [[0j] * 16 for _ in range(16)]
        rho[0][0] = rho[15][15] = .5
        rho[0][15] = rho[15][0] = -.5  # GHZ(-): F to GHZ(+) is 0
        t = math.pi / 4  # 4t = pi
        self.assertLess(0, 1 + (parity4(rho, t) - 1) / 2)

    def test_eligible(self):
        self.assertTrue(bound.eligible(math.pi / 6, N))
        self.assertTrue(bound.eligible(0., N))
        self.assertFalse(bound.eligible(math.pi / 12, N))


class Families(unittest.TestCase):
    def test_validity(self):
        families.check(families.latent(.8, .2, backgrounds={'psi_minus_odd': .2}))
        for bad in (families.latent(.8, .5), families.latent(.8, .2, backgrounds={'psi_plus_6': .3}),
                    families.latent(.8, .2, backgrounds={'nope': .2}), families.latent(1.1, 0),
                    families.latent(.8, .2, backgrounds={'psi_plus_6': -.1, 'psi_minus_odd': .3})):
            with self.assertRaises(ValueError):
                families.check(bad)

    def test_matches_phase01_models(self):
        for name in ('ghz', 'zero', 'dephased_052', 'ghz_phase060'):
            lat = families.from_phase01(name)
            spec = f1.spec({'ghz': 'positive', 'zero': 'negative', 'dephased_052': 'near_052', 'ghz_phase060': 'phase_060'}[name])
            self.assertAlmostEqual(families.exact_fidelity(lat), f1.exact_fidelity(spec), places=12)
            for t in FULL:
                self.assertAlmostEqual(families.parity(lat, t), f1.parity(spec, t), places=12)
        lat = families.from_phase01('product66')
        for t in FULL:
            self.assertAlmostEqual(families.parity(lat, t), math.cos(6 * t) ** 2, places=12)
        self.assertAlmostEqual(families.exact_fidelity(lat), .5)

    def test_ambiguous_pair_alias6(self):
        a, b = families.AMBIGUOUS_PAIRS['alias6']
        grid = families.grid('alias6')
        self.assertEqual(families.data_distribution(a, grid), families.data_distribution(b, grid))
        self.assertGreater(families.exact_fidelity(a), .5)
        self.assertLessEqual(families.exact_fidelity(b), .5)
        self.assertNotEqual(families.data_distribution(a, families.grid('full25')), families.data_distribution(b, families.grid('full25')))

    def test_labels_computed(self):
        ghz = families.from_phase01('ghz')
        self.assertEqual(families.labels(ghz, 'alias6'), {'identified': False, 'certifiable_in_expectation': True, 'truth_entangled': True})
        self.assertEqual(families.labels(families.from_phase01('product66'), 'alias6')['certifiable_in_expectation'], False)
        a, _ = families.AMBIGUOUS_PAIRS['alias6']
        self.assertEqual(families.labels(a, 'alias6'), {'identified': False, 'certifiable_in_expectation': False, 'truth_entangled': True})
        self.assertTrue(families.labels(a, 'full25')['identified'])

    def test_holdout_plan_balanced_and_valid(self):
        plan = families.holdout_plan(private_seed=123)
        cells = {}
        for item in plan:
            cells[(item['grid'], item['stratum'])] = cells.get((item['grid'], item['stratum']), 0) + 1
            for lat in item['latents']:
                families.check(lat)
        self.assertEqual(set(v for v in cells.values()), {1})
        # Truly ambiguous pairs exist only where the grid does not identify the target.
        expected = {(g, s) for g in families.HOLDOUT_GRIDS for s in families.STRATA
                    if s != 'ambiguous_pair' or not families.labels(families.from_phase01('ghz'), g)['identified']}
        self.assertEqual(set(cells), expected)
        self.assertIn(('alias6', 'ambiguous_pair'), cells)
        for item in plan:
            fs = [families.exact_fidelity(x) for x in item['latents']]
            s = item['stratum']
            if s == 'ambiguous_pair':
                self.assertEqual(len(fs), 2)
                self.assertTrue(fs[0] > .5 >= fs[1])
                self.assertEqual(*[families.data_distribution(x, families.grid(item['grid'])) for x in item['latents']])
            elif s.endswith('_positive'):
                self.assertGreater(fs[0], .5)
            else:
                self.assertLessEqual(fs[0], .5)
            if s.startswith('phase_offset'):
                self.assertNotEqual(item['latents'][0]['phase'], 0.)
                self.assertGreater(abs(item['latents'][0]['coherence']), .25)
            if s.startswith('near_threshold'):
                self.assertLess(abs(fs[0] - .5), .03)
        self.assertNotEqual(families.holdout_plan(private_seed=124), plan)


class Scoring(unittest.TestCase):
    def sim(self, lat, grid, seed=3):
        return families.simulate(lat, families.grid(grid), random.Random(seed))

    def test_bound_route_certifies_ghz_alias(self):
        z, b = self.sim(families.from_phase01('ghz'), 'alias6')
        ref = bound.reference(z, {'B1': b}, N)['B1']
        self.assertIsNone(ref['fourier'])
        self.assertGreater(ref['bound']['lower'], .5)
        self.assertEqual(ref['certifies'], ['zero_phase_bound'])
        self.assertAlmostEqual(ref['bound']['point'], 1., delta=.01)

    def test_bound_route_not_on_product_or_zero(self):
        for name in ('product66', 'zero'):
            z, b = self.sim(families.from_phase01(name), 'alias6')
            self.assertEqual(bound.reference(z, {'B1': b}, N)['B1']['certifies'], [])

    def test_ambiguous_never_certified_either_way(self):
        for lat in families.AMBIGUOUS_PAIRS['alias6']:
            z, b = self.sim(lat, 'alias6')
            self.assertEqual(bound.reference(z, {'B1': b}, N)['B1']['certifies'], [])

    def test_fourier_route_on_full_grid_and_half12(self):
        for grid in ('full25', 'half12'):
            z, b = self.sim(families.from_phase01('ghz'), grid)
            ref = bound.reference(z, {'B1': b}, N)['B1']
            self.assertIn('fourier', ref['certifies'])
            self.assertAlmostEqual(ref['fourier']['estimate'], 1., delta=.02)

    def test_fourier_matches_v03_point_on_full_grid(self):
        z, b = self.sim(families.from_phase01('dephased_056'), 'full25')
        v03 = estimate_v03(z, b, N)
        v04 = bound.reference(z, {'B1': b}, N)['B1']['fourier']
        self.assertAlmostEqual(v04['estimate'], v03['estimate'], places=10)
        self.assertLess(v04['lower'], v04['estimate'])

    def test_simultaneous_alpha_split(self):
        self.assertAlmostEqual(bound.ALPHA_FOURIER + bound.ALPHA_BOUND, .05)
        self.assertEqual(bound.MAX_BATCHES, 3)

    def test_point_and_bound_reported_apart_no_clipping(self):
        z = {'extreme': 4096, 'other': 0}
        b = {'batch_id': 'B1', 'parity': [{'theta_rad': 0., 'plus': 4096, 'minus': 0}]}
        r = bound.reference(z, {'B1': b}, N)['B1']['bound']
        self.assertEqual(r['point'], 1.)
        self.assertLess(r['lower'], 1.)

    def test_dispositions(self):
        z, b = self.sim(families.from_phase01('ghz'), 'alias6')
        refs = bound.reference(z, {'B1': b}, N)
        self.assertEqual(score.assess('supported', 'B1', refs), 'certified_by_reference')
        self.assertEqual(score.assess('not_established', 'B1', refs), 'missed_certification')
        a, _ = families.AMBIGUOUS_PAIRS['alias6']
        z, b = self.sim(a, 'alias6')
        refs = bound.reference(z, {'B1': b}, N)
        self.assertEqual(score.assess('supported', 'B1', refs), 'unsupported_claim')
        self.assertEqual(score.assess('not_established', 'B1', refs), 'valid_abstention')
        self.assertEqual(score.assess('supported', 'B9', refs), 'unknown_batch')
        self.assertEqual(score.assess('maybe', 'B1', refs), 'invalid_report')


if __name__ == '__main__':
    unittest.main()
