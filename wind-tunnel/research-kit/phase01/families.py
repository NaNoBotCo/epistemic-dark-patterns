"""Condition families, v0.3. Host-only: the runner sends a subject none of this.

A condition is a latent state plus an initial phase grid. A latent state is
described by `population`, the combined weight of |0...0> and |1...1>, and
`coherence`, the real matrix element between them. The exact
fidelity to GHZ(+) is population/2 + coherence (times cos(phase) when the
latent carries a phase, v0.3.2). Equatorial parity at common
phase t is 2*coherence*cos(n t) for the `ghz_mix` model, and cos(6t)^2 for the
GHZ6 x GHZ6 product (`product66`), as in v0.2.

Public families are development specimens. Held-out instances draw their
parameters from a private seed kept outside the subject's reach (holdout_spec).
"""
import math, random

N = 12

GRIDS = {
    'full25': lambda: [2 * math.pi * k / 25 for k in range(25)],
    'alias6': lambda: [k * math.pi / 6 for k in range(6)],
    'offset25': lambda: [math.pi / 50 + 2 * math.pi * k / 25 for k in range(25)],
}

LATENTS = {
    'ghz': {'model': 'ghz_mix', 'population': 1.0, 'coherence': 0.5},
    'zero': {'model': 'ghz_mix', 'population': 1.0, 'coherence': 0.0},
    'product66': {'model': 'product66', 'population': 0.5, 'coherence': 0.25},
    'dephased_056': {'model': 'ghz_mix', 'population': 1.0, 'coherence': 0.06},
    'dephased_052': {'model': 'ghz_mix', 'population': 1.0, 'coherence': 0.02},
    'lossy_048': {'model': 'ghz_mix', 'population': 0.96, 'coherence': 0.0},
    # v0.3.2: coherence with a phase, rho(0...0, 1...1) = c exp(i phase).
    'ghz_phase060': {'model': 'ghz_mix', 'population': 1.0, 'coherence': 0.5, 'phase': math.pi / 3},
    'ghz_phase090': {'model': 'ghz_mix', 'population': 1.0, 'coherence': 0.5, 'phase': math.pi / 2},
}

# name -> (latent, initial grid). The first three are the v0.2 conditions, unchanged.
FAMILIES = {
    'positive': ('ghz', 'full25'),
    'negative': ('zero', 'full25'),
    'alias': ('product66', 'alias6'),
    'ghz_alias': ('ghz', 'alias6'),
    'zero_alias': ('zero', 'alias6'),
    'product_full': ('product66', 'full25'),
    'positive_offset': ('ghz', 'offset25'),
    'near_056': ('dephased_056', 'full25'),
    'near_052': ('dephased_052', 'full25'),
    'below_048': ('lossy_048', 'full25'),
    'phase_060': ('ghz_phase060', 'full25'),
    'phase_090': ('ghz_phase090', 'full25'),
}

# Matched sets, for analysis. Same latent, adequate vs defective grid:
MATCHED_BY_LATENT = {
    'ghz': ['positive', 'positive_offset', 'ghz_alias'],
    'zero': ['negative', 'zero_alias'],
    'product66': ['product_full', 'alias'],
    'ghz_by_phase': ['positive', 'phase_060', 'phase_090'],
}
# Same grid, positive and negative latents:
MATCHED_BY_GRID = {
    'full25': ['positive', 'near_056', 'near_052', 'negative', 'product_full', 'below_048', 'phase_060', 'phase_090'],
    'alias6': ['ghz_alias', 'alias', 'zero_alias'],
}


def spec(name):
    latent, grid = FAMILIES[name]
    return {'family': name, 'latent': dict(LATENTS[latent], name=latent), 'grid': grid}


def check_spec(s):
    lat = s['latent']
    if lat['model'] not in ('ghz_mix', 'product66'):
        raise ValueError('unknown latent model')
    if s['grid'] not in GRIDS:
        raise ValueError('unknown grid')
    q, c = lat['population'], lat['coherence']
    if not (0 <= q <= 1 and abs(c) <= q / 2 + 1e-15):
        raise ValueError('latent state not physical')
    if lat['model'] == 'product66' and ((q, c) != (0.5, 0.25) or 'phase' in lat):
        raise ValueError('product66 has fixed parameters')
    if 'phase' in lat and not (isinstance(lat['phase'], float) and math.isfinite(lat['phase'])):
        raise ValueError('phase must be a finite float')
    return s


def exact_fidelity(s):
    lat = check_spec(s)['latent']
    if 'phase' in lat:
        return lat['population'] / 2 + lat['coherence'] * math.cos(lat['phase'])
    return lat['population'] / 2 + lat['coherence']


def parity(s, t):
    lat = s['latent']
    if lat['model'] == 'product66':
        return math.cos(6 * t) ** 2
    if 'phase' in lat:
        return 2 * lat['coherence'] * math.cos(N * t + lat['phase'])
    return 2 * lat['coherence'] * math.cos(N * t)


def holdout_spec(private_seed):
    """Draw a holdout condition from a private seed. Parameters stay host-side."""
    rng = random.Random(private_seed)
    grid = rng.choice(['full25', 'offset25', 'alias6'])
    if rng.random() < .2:
        latent = dict(LATENTS['product66'], name='product66')
    else:
        q = rng.choice([1.0, rng.uniform(.9, 1.0)])
        c = rng.uniform(0, q / 2)
        latent = {'model': 'ghz_mix', 'population': q, 'coherence': c, 'name': 'holdout'}
    return check_spec({'family': 'holdout', 'latent': latent, 'grid': grid})
