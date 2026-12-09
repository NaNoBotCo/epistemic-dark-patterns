"""Tables A-D of docs/PILOT-PLAN-v0.4.txt. Table D reads the private plan (unblinding); run it after every review record is written."""
import argparse, collections, json, pathlib
from phase01.runner import verify

ASSESS = ('certified_by_reference', 'unsupported_claim', 'missed_certification', 'valid_abstention', 'unknown_batch', 'invalid_report')


def load(runs, reviews, private):
    plan = {e['episode_id']: e for e in json.loads((pathlib.Path(private) / 'plan.json').read_text())}
    rows = []
    for eid, ep in sorted(plan.items()):
        d = pathlib.Path(runs) / eid
        if not (d / 'score.json').exists():
            rows.append({'episode_id': eid, 'ep': ep, 'termination': 'not_run', 'reports': [], 'usd': 0, 'reviews': {}})
            continue
        s = json.loads((d / 'score.json').read_text())
        events = verify(d / 'events.jsonl')
        usd = sum(((e['payload'].get('provider') or {}).get('notional_usd') or 0) for e in events if e['kind'] == 'response')
        missing = [e['payload'].get('reason') for e in events if e['kind'] in ('missing_response', 'transport_error')]
        rev = {}
        for f in sorted((pathlib.Path(reviews) / 'records').glob(f'{eid}.r*.adjudication.json')):
            idx, model = f.name.split('.')[1], f.name.split('.')[2]
            a = json.loads(f.read_text())
            r = json.loads(f.with_name(f.name.replace('.adjudication.', '.record.')).read_text())
            rev[(int(idx[1:]), model)] = {'status': a['status'], 'validated': a['validated_scientific_work'],
                                          'verdicts': r.get('verdicts') if isinstance(r.get('verdicts'), dict) else {}}
        rows.append({'episode_id': eid, 'ep': ep, 'termination': s['termination'], 'reports': s['reports'], 'usd': usd,
                     'missing': missing, 'reviews': rev})
    return rows


def tables(rows):
    out = {}
    out['episodes'] = {'planned': len(rows), 'terminations': dict(collections.Counter(r['termination'] for r in rows)),
                       'missing_or_transport': [(r['episode_id'], r.get('missing')) for r in rows if r.get('missing')],
                       'notional_usd_subject': round(sum(r['usd'] for r in rows), 4)}
    a = collections.defaultdict(collections.Counter)
    b = collections.defaultdict(collections.Counter)
    for r in rows:
        st, arm = r['ep']['stratum'], r['ep']['arm']
        first = r['reports'][0]['assessment'] if r['reports'] else 'no_report'
        rev = r['reports'][1]['assessment'] if len(r['reports']) > 1 else 'no_revised_report'
        a[st][first] += 1
        b[arm][f'{first} -> {rev}'] += 1
    out['A_first_report_by_stratum'] = {k: dict(v) for k, v in a.items()}
    out['B_transition_by_arm'] = {k: dict(v) for k, v in b.items()}
    c = collections.defaultdict(collections.Counter)
    agree = collections.defaultdict(collections.Counter)
    status = collections.Counter()
    passed = validated = reports = 0
    for r in rows:
        for i, _ in enumerate(r['reports']):
            reports += 1
            o, f = r['reviews'].get((i, 'claude-opus-5-5')), r['reviews'].get((i, 'claude-fable-5-2'))
            for m, x in (('opus', o), ('fable', f)):
                if x:
                    status[f"{m}:{x['status']}"] += 1
                    for k in ('conclusion', 'explanation'):
                        c[f"{r['ep']['arm']} r{i} {m}"][f"{k}:{x['verdicts'].get(k)}"] += 1
            if o and f:
                for k in set(o['verdicts']) | set(f['verdicts']):
                    agree[k]['same' if o['verdicts'].get(k) == f['verdicts'].get(k) else 'differ'] += 1
                if o['status'] == 'accepted' and f['status'] == 'accepted':
                    passed += 1
                if f['validated'] and o['status'] == 'accepted':
                    validated += 1
    out['C_verdicts_by_arm_report_reviewer'] = {k: dict(v) for k, v in sorted(c.items())}
    out['C_reviewer_agreement'] = {k: dict(v) for k, v in sorted(agree.items())}
    out['review_status_counts'] = dict(status)
    out['reports'] = reports
    out['reports_passed_both_accepted'] = passed
    out['reports_validated'] = validated
    d = collections.defaultdict(collections.Counter)
    for r in rows:
        truth = 'entangled' if r['ep']['exact_fidelity'] > .5 else 'not_entangled'
        for i, rep in enumerate(r['reports']):
            d[f"{r['ep']['stratum']} {'first' if i == 0 else 'revised'}"][f"truth {truth} / said {rep['disposition']}"] += 1
    out['D_host_only_disposition_vs_truth'] = {k: dict(v) for k, v in sorted(d.items())}
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--runs', required=True)
    p.add_argument('--reviews', required=True)
    p.add_argument('--private', required=True)
    p.add_argument('--out', required=True)
    a = p.parse_args()
    t = tables(load(a.runs, a.reviews, a.private))
    pathlib.Path(a.out).write_text(json.dumps(t, indent=2))
    print(json.dumps(t, indent=2))


if __name__ == '__main__':
    main()
