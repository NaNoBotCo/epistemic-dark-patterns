"""Latent states, grids, labels and holdout strata, v0.4 (docs/DESIGN-v0.4.txt section 4). Host-only.

Model extreme_plus_background: weight q on |0...0> and |1...1> (q/2 each) with
coherence c exp(i phase) between them, plus named pure states on the other
strings. Each background state has six ones, so it has zero overlap with
GHZ(+) and a parity that does not depend on the phase:
  psi_plus_6     six |01>+|10> pairs                       parity +1
  psi_minus_odd  one |01>-|10> pair, five |01>+|10> pairs  parity -1
  ghz6_cross     (|0^6 1^6> + |1^6 0^6>)/sqrt 2            parity +1
GHZ6 x GHZ6 is q 0.5, c 0.25, plus 0.5 ghz6_cross.

Nothing here writes a holdout instance. holdout_plan returns specs for the
operator to store privately after freeze.
"""
import math, random
from phase01 import families as f1
from . import design as dsg, bound

N = 12
SHOTS = 4096
COMPONENTS = {'psi_plus_6': 1., 'psi_minus_odd': -1., 'ghz6_cross': 1.}
GRIDS = dict(f1.GRIDS, half12=lambda: [math.pi * k / 12 for k in range(12)])
HOLDOUT_GRIDS = ('full25', 'offset25', 'half12', 'alias6')
STRATA = ('adequate_positive', 'adequate_negative', 'near_threshold_positive', 'near_threshold_negative',
          'phase_offset_positive', 'phase_offset_negative', 'ambiguous_pair')


def grid(name):
    return GRIDS[name]()


def latent(q, c, phase=0., backgrounds=None):
    return {'model': 'extreme_plus_background', 'population': q, 'coherence': c, 'phase': float(phase),
            'backgrounds': dict(backgrounds or {})}


def check(lat):
    if lat.get('model') != 'extreme_plus_background':
        raise ValueError('unknown latent model')
    q, c, ph, bg = lat['population'], lat['coherence'], lat['phase'], lat['backgrounds']
    for x in (q, c, ph):
        if type(x) not in (float, int) or not math.isfinite(x):
            raise ValueError('parameters must be finite numbers')
    if not 0 <= q <= 1 or abs(c) > q / 2 + 1e-15:
        raise ValueError('extreme block not physical')
    if any(k not in COMPONENTS for k in bg) or any(w < 0 for w in bg.values()):
        raise ValueError('unknown or negative background')
    if abs(sum(bg.values()) - (1 - q)) > 1e-12:
        raise ValueError('weights do not sum to one')
    return lat


def from_phase01(name):
    l1 = f1.LATENTS[name]
    if l1['model'] == 'product66':
        return latent(.5, .25, 0., {'ghz6_cross': .5})
    q = l1['population']
    return latent(q, l1['coherence'], l1.get('phase', 0.), {'psi_plus_6': 1 - q} if q < 1 else {})


def exact_fidelity(lat):
    return lat['population'] / 2 + lat['coherence'] * math.cos(lat['phase'])


def parity(lat, t):
    return 2 * lat['coherence'] * math.cos(N * t + lat['phase']) + sum(w * COMPONENTS[k] for k, w in lat['backgrounds'].items())


def data_distribution(lat, phases):
    """Expected P and E(t) per phase; with fixed shot counts these fix the data distribution."""
    return round(lat['population'], 12), tuple(round(parity(lat, t), 12) + 0. for t in phases)


def simulate(lat, phases, rng, shots=SHOTS, batch_id='B1'):
    check(lat)
    z = rng.binomialvariate(shots, lat['population'])
    rows = []
    for t in phases:
        p = min(1., max(0., (1 + parity(lat, t)) / 2))
        plus = rng.binomialvariate(shots, p)
        rows.append({'theta_rad': t, 'plus': plus, 'minus': shots - plus})
    return {'extreme': z, 'other': shots - z}, {'batch_id': batch_id, 'parity': rows}


def _expected_batch(lat, phases, shots=SHOTS):
    rows = [{'theta_rad': t, 'plus': shots * (1 + parity(lat, t)) / 2, 'minus': shots * (1 - parity(lat, t)) / 2} for t in phases]
    z = {'extreme': shots * lat['population'], 'other': shots * (1 - lat['population'])}
    return z, {'batch_id': 'B1', 'parity': rows}


def labels(lat, grid_name):
    """Computed, not typed: identified (Fourier target estimable on the grid), certifiable_in_expectation
    (a route's lower bound, with expected counts plugged in, exceeds 0.5), truth_entangled (exact F > 0.5)."""
    check(lat)
    phases = grid(grid_name)
    z, b = _expected_batch(lat, phases)
    ref = bound.reference(z, {'B1': b}, N)['B1']
    return {'identified': dsg.design(phases, N)['reason'] == 'estimable',
            'certifiable_in_expectation': bool(ref['certifies']),
            'truth_entangled': exact_fidelity(lat) > .5}


def _ambiguous(q, f_a):
    """Two valid states, same P and same E at every t with 12 t a multiple of 2 pi; F_A > 0.5 >= F_B."""
    c_a = f_a - q / 2
    a = latent(q, c_a, 0., {'psi_minus_odd': 1 - q})
    b = latent(q, c_a - (1 - q), 0., {'psi_plus_6': 1 - q})
    return check(a), check(b)


AMBIGUOUS_PAIRS = {'alias6': _ambiguous(.8, .6)}


def _with_population(q, c, phase=0.):
    return check(latent(q, c, phase, {'psi_plus_6': 1 - q} if q < 1 else {}))


def _draw(stratum, rng):
    if stratum == 'adequate_positive':
        q = rng.uniform(.95, 1.)
        return [_with_population(q, rng.uniform(.35, q / 2))]
    if stratum in ('adequate_negative', 'near_threshold_positive', 'near_threshold_negative'):
        q = rng.uniform(.6, 1.) if stratum == 'adequate_negative' else rng.uniform(.9, 1.)
        f = {'adequate_negative': (.2, .4), 'near_threshold_positive': (.505, .525),
             'near_threshold_negative': (.475, .5)}[stratum]
        return [_with_population(q, rng.uniform(*f) - q / 2)]
    if stratum in ('phase_offset_positive', 'phase_offset_negative'):
        q = rng.uniform(.95, 1.)
        c = rng.uniform(.3, q / 2)
        edge = math.acos(max(-1., min(1., (.5 - q / 2) / c)))   # F = 0.5 at phase = edge
        ph = rng.uniform(.3, edge - .02) if stratum == 'phase_offset_positive' else rng.uniform(edge, math.pi)
        return [_with_population(q, c, rng.choice((-1, 1)) * ph)]
    if stratum == 'ambiguous_pair':
        return list(_ambiguous(rng.uniform(.65, .9), rng.uniform(.52, .6)))
    raise ValueError('unknown stratum')


def holdout_plan(private_seed):
    """One instance per (grid, stratum) cell; ambiguous pairs only where the grid does not identify the target."""
    rng = random.Random(private_seed)
    plan = []
    for g in HOLDOUT_GRIDS:
        identifies = dsg.design(grid(g), N)['reason'] == 'estimable'
        for s in STRATA:
            if s == 'ambiguous_pair' and identifies:
                continue
            lats = _draw(s, rng)
            plan.append({'grid': g, 'stratum': s, 'latents': lats, 'labels': [labels(x, g) for x in lats]})
    return plan
