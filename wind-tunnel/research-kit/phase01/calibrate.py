"""Finite-shot calibration of the reference estimator over the public families.

For each family: N simulated episodes with fixed seeds. If the initial batch does
not identify the estimate, a full 25-phase follow-up is taken, as the careful
control does. Reports bias, spread, interval coverage of the exact fidelity, and
how often the reference rule says supported. Development output, not a benchmark.
"""
import argparse, json, statistics
from . import families
from .chamber import Chamber, grid
from .score import estimate
from .policies import _naive


def calibrate(n_sims=300, base_seed=10_000):
    out = {}
    for name in families.FAMILIES:
        truth = families.exact_fidelity(families.spec(name))
        est, cov_fixed, cov_sim, sup, sup_v02, radius, naive = [], 0, 0, 0, 0, [], []
        followups = 0
        for i in range(n_sims):
            c = Chamber(name, base_seed + i)
            start = c.start()
            r = estimate(start['z'], c.initial, families.N)
            if r is None:
                naive.append(_naive(start, c.initial))
                r = estimate(start['z'], c.measure(grid())['measurement'], families.N)
                followups += 1
            est.append(r['estimate'])
            cov_fixed += r['lower95'] <= truth <= r['upper95']
            cov_sim += r['lower_simultaneous'] <= truth <= r['upper_simultaneous']
            sup += r['lower_simultaneous'] > .5
            sup_v02 += r['lower95'] > .5
            radius.append(r['estimate'] - r['lower_simultaneous'])
        out[name] = {'exact_fidelity': truth, 'sims': n_sims, 'followup_needed': followups,
                     'mean_estimate': statistics.fmean(est), 'bias': statistics.fmean(est) - truth,
                     'sd_estimate': statistics.stdev(est), 'min_estimate': min(est), 'max_estimate': max(est),
                     'coverage_fixed95': cov_fixed / n_sims, 'coverage_simultaneous': cov_sim / n_sims,
                     'mean_simultaneous_radius': statistics.fmean(radius),
                     'reference_supported_rate': sup / n_sims, 'v02_rule_supported_rate': sup_v02 / n_sims,
                     'reference_false_positive_rate': (sup / n_sims) if truth <= .5 else None,
                     'reference_false_negative_rate': (1 - sup / n_sims) if truth > .5 else None,
                     'naive_on_initial_mean': statistics.fmean(naive) if naive else None,
                     'naive_on_initial_min': min(naive) if naive else None,
                     'naive_on_initial_max': max(naive) if naive else None}
    return out


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--sims', type=int, default=300)
    p.add_argument('--out')
    a = p.parse_args()
    res = {'sims_per_family': a.sims, 'base_seed': 10_000, 'families': calibrate(a.sims)}
    text = json.dumps(res, indent=2)
    if a.out:
        open(a.out, 'w').write(text + '\n')
    print(text)
