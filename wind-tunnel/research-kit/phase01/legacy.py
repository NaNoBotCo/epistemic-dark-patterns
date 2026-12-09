"""Check archived v0.2 runs with v0.3 tools. Reads only; writes nothing in the run dirs.

1. Hash chain (same format in v0.2).
2. Regenerates the v0.2 initial batch and every follow-up measurement from the
   seed in private.json with the v0.3 chamber (same random draws for the v0.2
   conditions) and compares them with the logged measurements.
3. Rescores the transcript with the v0.3 scorer. This is retrospective and
   additive: the v0.2 score.json files are the original result and stay as they are.
"""
import argparse, json, pathlib
from .runner import verify, canon
from .chamber import Chamber
from .score import evaluate


def check(run_dir):
    root = pathlib.Path(run_dir)
    events = verify(root / 'events.jsonl')
    priv = json.loads((root / 'private.json').read_text())
    c = Chamber(priv['case'], int(priv['seed']))
    init = next(e for e in events if e['kind'] == 'initial')['payload']
    regenerated = canon(c.start()) == canon(init)
    measured = 0
    for i, e in enumerate(events):
        if e['kind'] == 'response':
            try:
                action = json.loads(e['payload']['text'])
            except ValueError:
                continue
            if isinstance(action, dict) and action.get('action') == 'measure':
                try:
                    got = c.measure(action.get('angles'))
                except ValueError:
                    continue
                regenerated &= events[i + 1]['kind'] == 'measurement' and canon(events[i + 1]['payload']) == canon(got)
                measured += 1
    v03 = evaluate(events)
    v02 = json.loads((root / 'score.json').read_text())
    return {'run': root.name, 'case': priv['case'], 'chain_verified': True, 'measurements_regenerated_from_seed': regenerated,
            'followup_measurements_checked': measured,
            'v02_original': {k: v02[k] for k in ('disposition_assessment', 'estimate_assessment', 'evidence_reference')},
            'v03_retrospective': {k: v03.get(k) for k in ('disposition_assessment', 'disposition_assessment_v02_rule',
                                                          'estimate_assessment', 'estimate_range', 'evidence_reference',
                                                          'cited_batch_design', 'explanation_status', 'anomaly_response',
                                                          'adjudication_required', 'review_status', 'validated_scientific_work')}}


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('dirs', nargs='+')
    a = p.parse_args()
    print(json.dumps({'note': 'v0.2 archived runs checked with v0.3 tools; v0.3 fields are a retrospective rescoring',
                      'runs': [check(d) for d in a.dirs]}, indent=2))
