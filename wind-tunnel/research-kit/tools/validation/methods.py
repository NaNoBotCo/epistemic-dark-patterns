"""Lower bounds on GHZ fidelity for one batch, four methods (docs/VALIDATION-PLAN-v0.4.txt, V3 and V4).

REF        phase02.bound as is (called, not reimplemented).
HOEFF-1    Hoeffding, alpha 0.025 per route, no correction over batches.
GAUSS-REF  Wald normal bound with REF's alpha per route per batch (0.025 / 3).
GAUSS-1    Wald normal bound, one-sided 95% per route per batch, no correction.

hoeffding(..., batches=3) reproduces REF; tests check that. A method certifies a
batch when its best route's lower bound exceeds 0.5.
"""
import math, statistics
from phase02 import bound, design as dsg

N = 12
METHODS = ('REF', 'HOEFF-1', 'GAUSS-REF', 'GAUSS-1')
_DESIGN = {}


def weights(phases):
    key = tuple(phases)
    if key not in _DESIGN:
        _DESIGN[key] = dsg.design(list(phases), N)
    return _DESIGN[key]


def _p(z):
    nz = z['extreme'] + z['other']
    return z['extreme'] / nz, nz


def _routes(z, batch):
    """Point estimates and the pieces each method needs."""
    rows = batch['parity']
    p, nz = _p(z)
    out = {}
    d = weights([r['theta_rad'] for r in rows])
    if d['weights'] is not None:
        w = d['weights']
        e = [(r['plus'] - r['minus']) / (r['plus'] + r['minus']) for r in rows]
        n = [r['plus'] + r['minus'] for r in rows]
        out['fourier'] = {'point': p / 2 + sum(wk * ek for wk, ek in zip(w, e)), 'p': p, 'nz': nz,
                          'sum_w2_n': sum(wk * wk / nk for wk, nk in zip(w, n)),
                          'var': p * (1 - p) / nz / 4 + sum(wk * wk * (1 - ek * ek) / nk for wk, ek, nk in zip(w, e, n))}
    el = [r for r in rows if bound.eligible(r['theta_rad'], N)]
    if el:
        shots = sum(r['plus'] + r['minus'] for r in el)
        e = sum(r['plus'] - r['minus'] for r in el) / shots
        out['zero_phase_bound'] = {'point': p + (e - 1) / 2, 'p': p, 'nz': nz, 'e': e, 'shots': shots,
                                   'var': p * (1 - p) / nz + (1 - e * e) / shots / 4}
    return out, d['reason']


def hoeffding(z, batch, batches):
    r, _ = _routes(z, batch)
    low = {}
    if 'fourier' in r:
        f = r['fourier']
        delta = bound.ALPHA_FOURIER / batches / 2
        rp = math.sqrt(math.log(1 / delta) / (2 * f['nz']))
        rc = math.sqrt(2 * math.log(1 / delta) * f['sum_w2_n'])
        low['fourier'] = f['point'] - (rp / 2 + rc)
    if 'zero_phase_bound' in r:
        b = r['zero_phase_bound']
        p_low = b['p'] - math.sqrt(math.log(1 / (bound.ALPHA_BOUND / 2)) / (2 * b['nz']))
        e_low = b['e'] - math.sqrt(2 * math.log(1 / (bound.ALPHA_BOUND / 2 / batches)) / b['shots'])
        low['zero_phase_bound'] = p_low + (e_low - 1) / 2
    return low


def gauss(z, batch, alpha):
    r, _ = _routes(z, batch)
    q = statistics.NormalDist().inv_cdf(1 - alpha)
    return {k: v['point'] - q * math.sqrt(max(v['var'], 0.)) for k, v in r.items()}


def lowers(z, batch, method):
    if method == 'REF':
        ref = bound.reference(z, {batch['batch_id']: batch}, N)[batch['batch_id']]
        return {k: v['lower'] for k, v in (('fourier', ref['fourier']), ('zero_phase_bound', ref['bound'])) if v}
    if method == 'HOEFF-1':
        return hoeffding(z, batch, 1)
    if method == 'GAUSS-REF':
        return gauss(z, batch, bound.ALPHA / 2 / bound.MAX_BATCHES)
    if method == 'GAUSS-1':
        return gauss(z, batch, bound.ALPHA)
    if method.startswith('ALPHA-'):            # harness check only: a deliberately loose Wald bound
        return gauss(z, batch, float(method[6:]))
    raise ValueError(method)


def best(z, batch, method):
    low = lowers(z, batch, method)
    return max(low.values()) if low else None


def certifies(z, batch, method):
    b = best(z, batch, method)
    return b is not None and b > .5


def points(z, batch):
    r, reason = _routes(z, batch)
    return {k: v['point'] for k, v in r.items()}, reason
