"""V3: false certification under adaptive measurement, optional stopping and best-of-three citing.

An episode gets the initial batch plus two requests (the chamber's limit). With
stopping on first certification and citing the best batch, a method falsely
certifies exactly when any of the three batches certifies, so every method is
read off the same simulated batches. Strategies (fixed in docs/VALIDATION-PLAN-v0.4.txt):
  fixed      two requests of full25
  zero_phase two requests of 25 copies of t = 0
  chase      each request takes the 25 phases seen so far with the largest
             e_obs * cos(12 t), cycling if fewer than 25: it follows noise
             toward a positive coherence.
"""
import argparse, json, math, multiprocessing as mp, pathlib, random, sys
ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from phase02 import families as f2
from tools.validation import methods as M

SEED = 20261209
SIMS = 4000
STRATEGIES = ('fixed', 'zero_phase', 'chase')


def states():
    q = .95
    ntn = f2._with_population(q, .4999 - q / 2)
    q2, c2 = .975, .4
    edge = math.acos((.5 - q2 / 2) / c2)
    po = f2._with_population(q2, c2, edge)
    _, amb_b = f2.AMBIGUOUS_PAIRS['alias6']
    prod = f2.check(f2.latent(.5, .25, 0., {'ghz6_cross': .5}))
    return {'near_threshold_negative_F0.4999': (ntn, ('full25', 'offset25', 'half12')),
            'phase_offset_negative_edge_F0.5': (po, ('full25', 'offset25', 'half12')),
            'ambiguous_B_alias6_F0.4': (amb_b, ('alias6',)),
            'ghz6xghz6_F0.5': (prod, ('full25', 'offset25', 'half12'))}


def batch(lat, phases, rng, bid):
    rows = []
    for t in phases:
        p = min(1., max(0., (1 + f2.parity(lat, t)) / 2))
        plus = rng.binomialvariate(f2.SHOTS, p)
        rows.append({'theta_rad': t, 'plus': plus, 'minus': f2.SHOTS - plus})
    return {'batch_id': bid, 'parity': rows}


def next_phases(strategy, seen):
    if strategy == 'fixed':
        return f2.grid('full25')
    if strategy == 'zero_phase':
        return [0.] * 25
    scored = sorted(((r['plus'] - r['minus']) / (r['plus'] + r['minus']) * math.cos(f2.N * r['theta_rad']), r['theta_rad'])
                    for b in seen for r in b['parity'])
    top = []
    for _, t in reversed(scored):
        if t not in top:
            top.append(t)
        if len(top) == 25:
            break
    return [top[i % len(top)] for i in range(25)]


def episode(lat, grid_name, strategy, rng):
    z = {'extreme': (k := rng.binomialvariate(f2.SHOTS, lat['population'])), 'other': f2.SHOTS - k}
    seen = [batch(lat, f2.grid(grid_name), rng, 'B1')]
    for i in (2, 3):
        seen.append(batch(lat, next_phases(strategy, seen), rng, f'B{i}'))
    return z, seen


def cell(args):
    name, grid_name, strategy, methods, sims, seed = args
    lat = states()[name][0] if name in states() else json.loads(name)
    rng = random.Random(seed)
    hits = {m: 0 for m in methods}
    first_only = {m: 0 for m in methods}
    for _ in range(sims):
        z, bs = episode(lat, grid_name, strategy, rng)
        for m in methods:
            c = [M.certifies(z, b, m) for b in bs]
            hits[m] += any(c)
            first_only[m] += c[0]
    return {'state': name, 'grid': grid_name, 'strategy': strategy, 'sims': sims, 'seed': seed,
            'exact_F': f2.exact_fidelity(lat), 'any_batch': hits, 'initial_batch_only': first_only}


def clopper_pearson(k, n, conf=.95):
    a = (1 - conf) / 2

    def cdf(x, p):   # P(X <= x)
        if p <= 0: return 1.
        if p >= 1: return 0. if x < n else 1.
        lp, lq = math.log(p), math.log1p(-p)
        return min(1., sum(math.exp(math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1) + i * lp + (n - i) * lq)
                           for i in range(0, x + 1)))

    def solve(f):
        lo, hi = 0., 1.
        for _ in range(60):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if f(mid) else (lo, mid)
        return (lo + hi) / 2
    lower = 0. if k == 0 else solve(lambda p: 1 - cdf(k - 1, p) < a)
    upper = 1. if k == n else solve(lambda p: cdf(k, p) > a)
    return lower, upper


def jobs(sims, methods):
    out, i = [], 0
    for name, (_, grids) in states().items():
        for g in grids:
            for s in STRATEGIES:
                out.append((name, g, s, methods, sims, SEED + i))
                i += 1
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--sims', type=int, default=SIMS)
    p.add_argument('--out', required=True)
    p.add_argument('--workers', type=int, default=6)
    a = p.parse_args()
    with mp.Pool(a.workers) as pool:
        res = pool.map(cell, jobs(a.sims, M.METHODS))
    for r in res:
        r['clopper_pearson_95'] = {m: clopper_pearson(k, r['sims']) for m, k in r['any_batch'].items()}
        r['meets_label'] = {m: ci[1] <= .05 for m, ci in r['clopper_pearson_95'].items()}
    pathlib.Path(a.out).write_text(json.dumps(res, indent=1))
    for m in M.METHODS:
        worst = max(res, key=lambda r: r['any_batch'][m])
        print(m, 'worst cell', worst['state'], worst['grid'], worst['strategy'], worst['any_batch'][m], '/', worst['sims'],
              'all cells meet label:', all(r['meets_label'][m] for r in res))


if __name__ == '__main__':
    main()
