"""Reference routes, v0.4 (docs/DESIGN-v0.4.txt section 3).

Route 1, fourier: F = P/2 + Re(c_n), with c_n from the even-harmonic design
weights (phase02.design).
Route 2, zero_phase_bound: F >= P + (E(t) - 1)/2 at every t with n t a multiple
of 2 pi, for any state. E is pooled over every eligible row of a batch.

Simultaneous one-sided 95% lower bounds, predeclared: alpha 0.025 per route,
Bonferroni over MAX_BATCHES batches; the bound route spends 0.0125 on one shared
population bound and 0.0125 / MAX_BATCHES on each batch's pooled parity. All
Hoeffding. Point values and lower bounds are reported apart; nothing is clipped.
"""
import math
from . import design as dsg

ALPHA = .05
ALPHA_FOURIER = ALPHA / 2
ALPHA_BOUND = ALPHA / 2
MAX_BATCHES = 3
ELIGIBLE_TOL = 1e-9


def eligible(t, n):
    x = n * t / (2 * math.pi)
    return abs(x - round(x)) < ELIGIBLE_TOL


def _p(z):
    nz = z['extreme'] + z['other']
    return z['extreme'] / nz, nz


def fourier(z, batch, n):
    rows = batch['parity']
    d = dsg.design([r['theta_rad'] for r in rows], n)
    if d['weights'] is None:
        return None, d['reason']
    p, nz = _p(z)
    c = sum(w * (r['plus'] - r['minus']) / (r['plus'] + r['minus']) for w, r in zip(d['weights'], rows))
    delta = ALPHA_FOURIER / MAX_BATCHES / 2          # split between P and the coefficient
    rp = math.sqrt(math.log(1 / delta) / (2 * nz))
    rc = math.sqrt(2 * math.log(1 / delta) * sum(w * w / (r['plus'] + r['minus']) for w, r in zip(d['weights'], rows)))
    f = p / 2 + c
    return {'estimate': f, 'lower': f - (rp / 2 + rc), 'rank': d['rank'], 'condition': d['condition']}, d['reason']


def zero_phase(z, batch, n):
    rows = [r for r in batch['parity'] if eligible(r['theta_rad'], n)]
    if not rows:
        return None
    p, nz = _p(z)
    shots = sum(r['plus'] + r['minus'] for r in rows)
    e = sum(r['plus'] - r['minus'] for r in rows) / shots
    p_low = p - math.sqrt(math.log(1 / (ALPHA_BOUND / 2)) / (2 * nz))
    e_low = e - math.sqrt(2 * math.log(1 / (ALPHA_BOUND / 2 / MAX_BATCHES)) / shots)  # +-1 outcomes, range 2
    return {'eligible_rows': len(rows), 'p_hat': p, 'e_bar': e, 'point': p + (e - 1) / 2,
            'p_lower': p_low, 'e_lower': e_low, 'lower': p_low + (e_low - 1) / 2}


def reference(z, batches, n):
    out = {}
    for bid, b in batches.items():
        f, reason = fourier(z, b, n)
        zb = zero_phase(z, b, n)
        certifies = [name for name, r in (('fourier', f), ('zero_phase_bound', zb)) if r and r['lower'] > .5]
        out[bid] = {'design': reason, 'fourier': f, 'bound': zb, 'certifies': certifies}
    return out


def population_upper(z):
    """One-sided 95% Hoeffding upper bound on P (as v0.3.2). F <= P for any state."""
    p, nz = _p(z)
    return p + math.sqrt(math.log(1 / ALPHA) / (2 * nz))
