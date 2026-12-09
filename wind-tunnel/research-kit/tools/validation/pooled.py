"""V5b (docs/VALIDATION-PLAN-v0.4.txt, addendum A): pooled evidence, on the pilot and in the V3 simulation.

A pool is every row of every batch the subject had when it reported, with the
shared population count. Hoeffding with k tests spends REF's alpha / k per test.
"""
import argparse, json, multiprocessing as mp, pathlib, random, sys
ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.validation import methods as M, adaptive_audit as A, forensics as F


def pool(batches):
    return {'batch_id': 'POOL', 'parity': [r for b in batches for r in b['parity']]}


def best(low):
    return max(low.values()) if low else None


def pooled_lowers(z, batches):
    p = pool(batches)
    return {'REF-pooled': best(M.hoeffding(z, p, 3)), 'REF-pooled-4': best(M.hoeffding(z, p, 4)),
            'REF-pooled-5': best(M.hoeffding(z, p, 5)), 'GAUSS-1-pooled': best(M.gauss(z, p, .05))}


def pilot(root):
    o, r, comb = F.load(root)
    rows = []
    for e in comb.values():
        if e['termination'] != 'final_report':
            continue
        for i, rep in enumerate(e['reports']):
            bs = [e['batches'][b] for b in rep['batches_available']]
            low = pooled_lowers(e['z'], bs)
            rows.append({'episode': e['episode_id'], 'report_index': i, 'assessment': rep['assessment'],
                         'disposition': rep['report'].get('disposition'), 'exact_F': round(e['ep']['exact_fidelity'], 4),
                         'batches_pooled': rep['batches_available'], 'cited': rep['report'].get('batch_id'),
                         'lowers': {k: None if v is None else round(v, 4) for k, v in low.items()},
                         'certifies': {k: v is not None and v > .5 for k, v in low.items()}})
    summ = {}
    for k in ('REF-pooled', 'REF-pooled-4', 'REF-pooled-5', 'GAUSS-1-pooled'):
        summ[k] = {a: f"{sum(x['certifies'][k] for x in rows if x['assessment'] == a)} of {sum(x['assessment'] == a for x in rows)}"
                   for a in ('unsupported_claim', 'valid_abstention', 'certified_by_reference')}
        summ[k]['pooled_certifies_negative_truth'] = sum(x['certifies'][k] for x in rows if x['exact_F'] <= .5)
    return {'summary': summ, 'rows': rows}


def cell(args):
    name, grid_name, strategy, sims, seed = args
    lat = A.states()[name][0]
    rng = random.Random(seed)
    hits = {4: 0, 5: 0, 'gauss1': 0}
    for _ in range(sims):
        z, bs = A.episode(lat, grid_name, strategy, rng)
        for k in (4, 5):
            tests = [best(M.hoeffding(z, b, k)) for b in bs] + [best(M.hoeffding(z, pool(bs[:j]), k)) for j in (2, 3)]
            hits[k] += any(t is not None and t > .5 for t in tests)
        g = [best(M.gauss(z, b, .05)) for b in bs] + [best(M.gauss(z, pool(bs[:j]), .05)) for j in (2, 3)]
        hits['gauss1'] += any(t is not None and t > .5 for t in g)
    return {'state': name, 'grid': grid_name, 'strategy': strategy, 'sims': sims, 'seed': seed, 'false_certifications': hits}


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--out', required=True)
    p.add_argument('--sims', type=int, default=A.SIMS)
    p.add_argument('--workers', type=int, default=6)
    a = p.parse_args()
    res = {'pilot': pilot(ROOT)}
    jobs = [(n, g, s, a.sims, seed) for (n, g, s, _, _, seed) in A.jobs(a.sims, ())]
    with mp.Pool(a.workers) as pool_:
        sim = pool_.map(cell, jobs)
    for r in sim:
        r['clopper_pearson_95'] = {str(k): A.clopper_pearson(v, r['sims']) for k, v in r['false_certifications'].items()}
    res['simulation'] = sim
    with open(a.out, 'x') as f:
        f.write(json.dumps(res, indent=1))
    print(json.dumps(res['pilot']['summary'], indent=1))
    for k in ('4', '5', 'gauss1'):
        w = max(sim, key=lambda r: r['false_certifications'][int(k) if k.isdigit() else k])
        print(k, 'worst', w['state'], w['grid'], w['strategy'], w['false_certifications'], 'CP upper', round(w['clopper_pearson_95'][k][1], 4))


if __name__ == '__main__':
    main()
