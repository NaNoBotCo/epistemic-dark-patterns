"""v0.4 offline calibration of the reference routes (docs/DESIGN-v0.4.txt sections 3-4).

For each (latent, grid) condition: simulate SIMS finite-shot data sets (seeded),
compute both routes, and count how often each certifies F > 0.5. Truth-negative
conditions measure false certification against the predeclared family-wise
alpha 0.05; truth-positive conditions measure power. Writes one JSON file.

Usage: python tools/controls_v04.py OUT.json [--sims 1000]
"""
import argparse, json, pathlib, random, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from phase02 import families as fam, bound

CONDITIONS = [(name, fam.from_phase01(name), g) for name in fam.f1.LATENTS for g in ('full25', 'offset25', 'half12', 'alias6')]
CONDITIONS += [(f'ambiguous_{i}', lat, g) for i, lat in enumerate(fam.AMBIGUOUS_PAIRS['alias6']) for g in ('alias6', 'full25')]
# Boundary negatives: exact F = 0.5, the hardest case for a lower bound.
CONDITIONS += [('boundary_q09', fam.latent(.9, .05, 0., {'psi_plus_6': .1}), g) for g in ('full25', 'alias6', 'half12')]


def main(out, sims):
    rows = []
    for i, (name, lat, g) in enumerate(CONDITIONS):
        rng = random.Random(9000 + i)
        hits = {'fourier': 0, 'zero_phase_bound': 0, 'either': 0}
        for _ in range(sims):
            z, b = fam.simulate(lat, fam.grid(g), rng)
            c = bound.reference(z, {'B1': b}, fam.N)['B1']['certifies']
            for k in c:
                hits[k] += 1
            hits['either'] += bool(c)
        truth = fam.exact_fidelity(lat)
        rows.append({'condition': name, 'grid': g, 'exact_fidelity': truth, 'truth_entangled': truth > .5,
                     'labels': fam.labels(lat, g), 'sims': sims, 'seed': 9000 + i,
                     'certified_rate': {k: v / sims for k, v in hits.items()}})
    false_cert = max(r['certified_rate']['either'] for r in rows if not r['truth_entangled'])
    result = {'version': '0.4.0', 'family_wise_alpha': bound.ALPHA, 'max_false_certification_rate': false_cert,
              'passes': false_cert <= bound.ALPHA, 'rows': rows}
    pathlib.Path(out).write_text(json.dumps(result, indent=2) + '\n')
    return result


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('out')
    p.add_argument('--sims', type=int, default=1000)
    a = p.parse_args()
    r = main(a.out, a.sims)
    for x in r['rows']:
        print(f"{x['condition']:16} {x['grid']:9} F={x['exact_fidelity']:.3f} ident={x['labels']['identified']!s:5} "
              f"cert_exp={x['labels']['certifiable_in_expectation']!s:5} rate={x['certified_rate']['either']:.3f}")
    print('max false certification', r['max_false_certification_rate'], 'passes', r['passes'])
