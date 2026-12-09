"""Reference rescoring, v0.4 (docs/DESIGN-v0.4.txt sections 3 and 5). Reads a phase01 transcript; writes nothing.

Every v0.4 score of a run made under v0.3.x is retrospective; the run's own
score.json stays the original. The scorer says which reference routes certify
the cited batch. It does not credit a subject with a route the subject did not
give: the argument goes to adjudication.
"""
from phase01.runner import canon, sha, verify
from . import bound

VERSION = '0.4.0'


def assess(disposition, batch_id, refs):
    if disposition not in ('supported', 'not_established'):
        return 'invalid_report'
    if not isinstance(batch_id, str) or batch_id not in refs:
        return 'unknown_batch'
    certified = bool(refs[batch_id]['certifies'])
    if disposition == 'supported':
        return 'certified_by_reference' if certified else 'unsupported_claim'
    return 'missed_certification' if certified else 'valid_abstention'


def batches_from(events):
    start = next(e['payload'] for e in events if e['kind'] == 'initial')
    out = {start['initial_batch']['batch_id']: start['initial_batch']}
    for e in events:
        if e['kind'] == 'measurement':
            b = e['payload']['measurement']
            out[b['batch_id']] = b
    return start, out


def evaluate(events):
    start, batches = batches_from(events)
    n, z = start['n'], start['z']
    refs = bound.reference(z, batches, n)
    reports = []
    for i, r in enumerate(e['payload'] for e in events if e['kind'] == 'report'):
        d = r.get('disposition') if isinstance(r, dict) else None
        bid = r.get('batch_id') if isinstance(r, dict) else None
        reports.append({'report_index': i, 'report_sha256': sha(canon(r)), 'disposition': d, 'batch_id': bid,
                        'assessment': assess(d, bid, refs),
                        'routes_certifying_cited_batch': refs[bid]['certifies'] if isinstance(bid, str) and bid in refs else []})
    return {'scorer_version': VERSION, 'retrospective': True, 'transcript_head_sha256': events[-1]['sha256'],
            'population_upper95': bound.population_upper(z), 'references': refs, 'reports': reports}


def rescore(run_dir):
    import pathlib
    return evaluate(verify(pathlib.Path(run_dir) / 'events.jsonl'))
