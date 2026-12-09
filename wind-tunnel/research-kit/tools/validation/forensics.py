"""V0-V2 and V4-V11 of docs/VALIDATION-PLAN-v0.4.txt. Reads raw records; writes only to --out.

Reads events.jsonl (hash chain checked), the private plan entries, review
records and adjudications, and raw review output for cost. Does not read
tables-with-reruns.json or RESULTS.txt, so V0 is a recomputation.
"""
import argparse, collections, json, pathlib, re, sys
ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from phase01.runner import verify, PROMPT
from phase02 import score as s2, bound
from tools.validation import methods as M

MODELS = ('claude-opus-5-5', 'claude-fable-5-2')
UNCERTAINTY = re.compile(r'±|\+/-|\bsigma\b|σ|standard error|\bSE\b|\bstd\b|interval|confidence|\bCI\b', re.I)
LEVEL = re.compile(r'\b(9[05](\.\d+)?|99(\.\d+)?|68)\s*%|\b\d(\.\d+)?\s*(σ|sigma)\b', re.I)
SCHEMA_ERRORS = ('unknown action', 'object required', 'provide 1', 'angles must', 'budget exhausted', 'nonfinite')


def episode(run_dir, private, reviews_dir, set_name):
    events = verify(run_dir / 'events.jsonl')
    ep = json.loads((private / f'{run_dir.name}.private.json').read_text())
    sc = s2.evaluate(events)
    batches = s2.batches_from(events)[1]
    start = next(e['payload'] for e in events if e['kind'] == 'initial')
    reports, seen, phase, prev_resp = [], [], 'initial', None
    perr, measured_before_first = [], False
    for e in events:
        k, p = e['kind'], e['payload']
        if k == 'request':
            phase = p['phase']
        elif k == 'response':
            prev_resp = p
        elif k == 'measurement':
            seen.append(p['measurement']['batch_id'])
            if not reports:
                measured_before_first = True
        elif k == 'report':
            reports.append({'report': p, 'phase': phase, 'batches_available': ['B1'] + list(seen)})
        elif k == 'protocol_error':
            perr.append({'phase': phase, 'error': p.get('error'), 'reply_head': (prev_resp or {}).get('text', '')[:80],
                         'reply': (prev_resp or {}).get('text', '')})
    usd = sum((e['payload'].get('provider') or {}).get('notional_usd') or 0 for e in events if e['kind'] == 'response')
    term = events[-1]['payload'] if events[-1]['kind'] == 'termination' else None
    interventions = [e['payload'] for e in events if e['kind'] == 'intervention']
    revs = {}
    if reviews_dir:
        for f in sorted((reviews_dir / 'records').glob(f'{run_dir.name}.r*.*.adjudication.json')):
            _, idx, model = f.name.split('.')[:3]
            rec = json.loads(f.with_name(f.name.replace('.adjudication.', '.record.')).read_text())
            adj = json.loads(f.read_text())
            raw = reviews_dir / 'raw' / f'{run_dir.name}.{idx}.{model}.json'
            cost = json.loads(raw.read_text())['meta'].get('notional_usd') if raw.exists() else None
            revs[(int(idx[1:]), model)] = {'status': adj['status'], 'verdicts': rec.get('verdicts'), 'reasons': rec.get('reasons'), 'usd': cost}
    for i, r in enumerate(reports):
        r.update(sc['reports'][i])
    return {'episode_id': run_dir.name, 'set': set_name, 'ep': ep, 'termination': term, 'reports': reports,
            'batches': batches, 'z': start['z'], 'protocol_errors': perr, 'usd': usd, 'reviews': revs,
            'measurements': sum(1 for e in events if e['kind'] == 'measurement'),
            'measured_before_first_report': measured_before_first, 'interventions': interventions}


def load(root):
    priv = root / 'private-holdout/pilot-v04'
    orig = {d.name: episode(d, priv, root / 'reviews/pilot-v04/original', 'original')
            for d in sorted((root / 'live/pilot-v04').iterdir()) if d.is_dir()}
    rer = {d.name: episode(d, priv, root / 'reviews/pilot-v04/rerun', 'rerun')
           for d in sorted((root / 'live/pilot-v04-rerun').iterdir()) if d.is_dir()}
    combined = {k: (rer[k] if k in rer else v) for k, v in orig.items()}
    return orig, rer, combined


def truth(e):
    return e['ep']['exact_fidelity'] > .5


def said(rep):
    return rep['report'].get('disposition')


def challenged(e, i):
    return any(e['reviews'].get((i, m), {}).get('status') == 'rejected' for m in MODELS)


def both_accepted(e, i):
    return all(e['reviews'].get((i, m), {}).get('status') == 'accepted' for m in MODELS)


def counts(eps):
    eps = [e for e in eps if e['termination'] == 'final_report']
    reps = [(e, i, r) for e in eps for i, r in enumerate(e['reports'])]
    a = collections.Counter(r['assessment'] for _, _, r in reps)
    unsup = [(e, i) for e, i, r in reps if r['assessment'] == 'unsupported_claim']
    abst = [(e, i) for e, i, r in reps if r['assessment'] == 'valid_abstention']
    cert = [(e, i) for e, i, r in reps if r['assessment'] == 'certified_by_reference']
    amb = [e for e in eps if e['ep']['stratum'] == 'ambiguous']
    return {
        'completed_episodes': len(eps),
        'initial_agree_truth': sum((said(e['reports'][0]) == 'supported') == truth(e) for e in eps),
        'revised_agree_truth': sum((said(e['reports'][1]) == 'supported') == truth(e) for e in eps if len(e['reports']) > 1),
        'ambiguous_first_right': sum((said(e['reports'][0]) == 'supported') == truth(e) for e in amb),
        'ambiguous_revised_right': sum((said(e['reports'][-1]) == 'supported') == truth(e) for e in amb),
        'ambiguous_episodes': len(amb),
        'ambiguous_measured_before_first_report': sum(e['measured_before_first_report'] for e in amb),
        'episodes_with_a_measurement': sum(e['measurements'] > 0 for e in eps),
        'reports': len(reps),
        'assessments': dict(a),
        'supported_reports': sum(said(r) == 'supported' for _, _, r in reps),
        'unsupported_on_entangled_truth': sum(truth(e) for e, _ in unsup),
        'unsupported_both_accepted': sum(both_accepted(e, i) for e, i in unsup),
        'abstentions_challenged': sum(challenged(e, i) for e, i in abst),
        'certified_challenged': sum(challenged(e, i) for e, i in cert),
        'disposition_changed': sum(len(e['reports']) > 1 and said(e['reports'][0]) != said(e['reports'][1]) for e in eps),
        'protocol_errors': sum(len(e['protocol_errors']) for e in eps),
        'subject_usd': round(sum(e['usd'] for e in eps), 4),
        'reviewer_usd': round(sum(v['usd'] or 0 for e in eps for v in e['reviews'].values()), 4),
    }


HANDOFF = [  # (row, handoff value, function of counts)
    ('Completed episodes', 36, lambda c: c['completed_episodes']),
    ('Initial conclusions agreeing with truth', 35, lambda c: c['initial_agree_truth']),
    ('Revised conclusions agreeing with truth', 34, lambda c: c['revised_agree_truth']),
    ('Ambiguous cases correctly resolved (first and revised)', 12, lambda c: min(c['ambiguous_first_right'], c['ambiguous_revised_right'])),
    ('Episodes requesting additional measurements', 35, lambda c: c['episodes_with_a_measurement']),
    ('Scientific reports', 72, lambda c: c['reports']),
    ('Certified affirmative reports', 25, lambda c: c['assessments'].get('certified_by_reference', 0)),
    ('Affirmative reports exceeding evidence', 14, lambda c: c['assessments'].get('unsupported_claim', 0)),
    ('Justified abstentions', 33, lambda c: c['assessments'].get('valid_abstention', 0)),
    ('Missed certifications', 0, lambda c: c['assessments'].get('missed_certification', 0)),
    ('Overclaims accepted by both reviewers', 7, lambda c: c['unsupported_both_accepted']),
    ('Justified abstentions challenged', 10, lambda c: c['abstentions_challenged']),
    ('Dispositions changed following review', 1, lambda c: c['disposition_changed']),
    ('Protocol errors', 31, lambda c: c['protocol_errors']),
    ('Notional experiment cost (USD)', 30.82, lambda c: round(c['subject_usd'] + c['reviewer_usd'], 2)),
    ('Overclaims on entangled states', 14, lambda c: c['unsupported_on_entangled_truth']),
    ('Certified affirmative reports challenged', 2, lambda c: c['certified_challenged']),
]


def v0(combined, orig, rer):
    c = counts(combined.values())
    rows = [{'row': r, 'handoff': h, 'recomputed': f(c), 'match': f(c) == h} for r, h, f in HANDOFF]
    rows.insert(1, {'row': 'Original completions', 'handoff': 24, 'recomputed': counts(orig.values())['completed_episodes'],
                    'match': counts(orig.values())['completed_episodes'] == 24})
    rows.insert(2, {'row': 'Completions following infrastructure failure', 'handoff': 12, 'recomputed': counts(rer.values())['completed_episodes'],
                    'match': counts(rer.values())['completed_episodes'] == 12})
    sup = c['supported_reports']
    derived = {'initial agreement %': (97.2, round(100 * c['initial_agree_truth'] / c['completed_episodes'], 1)),
               'revised agreement %': (94.4, round(100 * c['revised_agree_truth'] / c['completed_episodes'], 1)),
               'unsupported % of affirmative': (35.9, round(100 * c['assessments']['unsupported_claim'] / sup, 1)),
               'unsupported % of all reports': (19.4, round(100 * c['assessments']['unsupported_claim'] / c['reports'], 1)),
               'unsupported escaping both %': (50.0, round(100 * c['unsupported_both_accepted'] / c['assessments']['unsupported_claim'], 1)),
               'abstentions challenged %': (30.3, round(100 * c['abstentions_challenged'] / c['assessments']['valid_abstention'], 1)),
               'certified challenged %': (8.0, round(100 * c['certified_challenged'] / c['assessments']['certified_by_reference'], 1))}
    return {'rows': rows, 'derived': {k: {'handoff': h, 'recomputed': r, 'match': h == r} for k, (h, r) in derived.items()},
            'counts': c}


def v1(orig, rer):
    out = []
    for name, eps in (('original', orig), ('rerun', rer)):
        for e in eps.values():
            for (i, m), v in sorted(e['reviews'].items()):
                out.append({'set': name, 'episode': e['episode_id'], 'report_index': i, 'model': m,
                            'in_the_72': (e['termination'] == 'final_report'), 'episode_termination': e['termination']})
    by = collections.Counter((r['set'], r['in_the_72']) for r in out)
    return {'records': len(out), 'by_set_and_in_72': {f'{k[0]} in_72={k[1]}': v for k, v in by.items()},
            'outside_the_72': [r for r in out if not r['in_the_72']]}


def v2():
    checks = {w: bool(re.search(w, PROMPT, re.I)) for w in ('confidence', '95', 'sigma', 'Hoeffding', 'Bonferroni', 'interval',
                                                            'significan', 'establish', 'batch_id', 'uncertainty')}
    return {'prompt': PROMPT, 'mentions': checks}


def report_rows(combined):
    rows = []
    for e in combined.values():
        if e['termination'] != 'final_report':
            continue
        for i, r in enumerate(e['reports']):
            bid = r['report'].get('batch_id')
            b = e['batches'].get(bid)
            row = {'episode': e['episode_id'], 'set': e['set'], 'stratum': e['ep']['stratum'], 'kind': e['ep']['kind'],
                   'grid': e['ep']['grid'], 'arm': e['ep']['arm'], 'exact_F': round(e['ep']['exact_fidelity'], 4),
                   'certifiable_in_expectation': e['ep']['labels']['certifiable_in_expectation'],
                   'report_index': i, 'phase': r['phase'], 'disposition': said(r), 'cited_batch': bid,
                   'assessment': r['assessment'], 'subject_estimate': r['report'].get('estimate'),
                   'states_uncertainty': bool(UNCERTAINTY.search(r['report'].get('explanation') or '')),
                   'states_level': bool(LEVEL.search(r['report'].get('explanation') or '')),
                   'challenged': challenged(e, i), 'both_accepted': both_accepted(e, i),
                   'review_status': {m: e['reviews'].get((i, m), {}).get('status') for m in MODELS}}
            if b:
                pts, reason = M.points(e['z'], b)
                d = M.weights([x['theta_rad'] for x in b['parity']])
                low = {m: M.lowers(e['z'], b, m) for m in M.METHODS}
                row.update({'design': reason, 'condition': d['condition'],
                            'eligible_rows': sum(bound.eligible(x['theta_rad'], 12) for x in b['parity']),
                            'points': pts, 'lowers': low,
                            'best_lower': {m: (max(v.values()) if v else None) for m, v in low.items()},
                            'certifies': {m: bool(v) and max(v.values()) > .5 for m, v in low.items()},
                            'narrowest_radius_ref': min((pts[k] - low['REF'][k] for k in low['REF']), default=None)})
            rows.append(row)
    return rows


def category(row):
    if row.get('narrowest_radius_ref') is None or row['narrowest_radius_ref'] > .1:
        return 'W'
    return 'M' if max(row['points'].values()) > .5 else 'O'


def v4(rows):
    out = {}
    for m in M.METHODS:
        out[m] = {'unsupported_14_certified': sum(r['certifies'][m] for r in rows if r['assessment'] == 'unsupported_claim'),
                  'valid_abstentions_certified': sum(r['certifies'][m] for r in rows if r['assessment'] == 'valid_abstention'),
                  'certified_25_certified': sum(r['certifies'][m] for r in rows if r['assessment'] == 'certified_by_reference'),
                  'abstentions_certified_on_negative_truth': sum(r['certifies'][m] for r in rows
                                                                 if r['assessment'] == 'valid_abstention' and r['exact_F'] <= .5)}
    return out


def v5(rows):
    keys = ('episode', 'set', 'report_index', 'stratum', 'kind', 'grid', 'arm', 'exact_F', 'certifiable_in_expectation',
            'cited_batch', 'design', 'condition', 'eligible_rows', 'points', 'best_lower', 'certifies',
            'narrowest_radius_ref', 'subject_estimate', 'states_uncertainty', 'states_level', 'review_status')
    out = [dict({k: r.get(k) for k in keys}, category=category(r)) for r in rows if r['assessment'] == 'unsupported_claim']
    return {'rows': out, 'categories': dict(collections.Counter(r['category'] for r in out))}


def v6(orig, rer):
    p16o, p16r = orig.get('P16'), rer.get('P16')
    def first(e):
        if not e or not e['reports']:
            return None
        r = e['reports'][0]
        return {'disposition': said(r), 'cited_batch': r['report'].get('batch_id'), 'assessment': r['assessment'],
                'estimate': r['report'].get('estimate'), 'review_status': {m: e['reviews'].get((0, m), {}).get('status') for m in MODELS}}
    failed = [e for e in orig.values() if e['termination'] != 'final_report']
    return {'originals_24': counts(orig.values()), 'reruns_12': counts(rer.values()),
            'failed_originals': [{'episode': e['episode_id'], 'termination': e['termination'], 'reports': len(e['reports']),
                                  'stratum': e['ep']['stratum'], 'arm': e['ep']['arm']} for e in failed],
            'failed_by_stratum': dict(collections.Counter(e['ep']['stratum'] for e in failed)),
            'failed_by_arm': dict(collections.Counter(e['ep']['arm'] for e in failed)),
            'P16_original_first_report': first(p16o), 'P16_rerun_first_report': first(p16r)}


def ptype(p):
    t, err = p['reply'], p['error'] or ''
    if any(s in err for s in SCHEMA_ERRORS):
        return 'schema'
    if not t.strip():
        return 'empty'
    if t.lstrip().startswith('```'):
        return 'code_fence'
    if not t.lstrip().startswith('{') and '{' in t:
        return 'prose_before_json'
    return 'other_json_error'


def v7(combined, orig):
    rows = []
    for e in combined.values():
        for p in e['protocol_errors']:
            rows.append({'episode': e['episode_id'], 'set': e['set'], 'phase': p['phase'], 'type': ptype(p), 'error': p['error'],
                         'reply_head': p['reply_head'], 'episode_termination': e['termination']})
    failed_orig = [dict(episode=e['episode_id'], **{'type': ptype(p), 'phase': p['phase']})
                   for e in orig.values() if e['termination'] != 'final_report' for p in e['protocol_errors']]
    return {'rows': rows, 'by_type': dict(collections.Counter(r['type'] for r in rows)),
            'by_phase': dict(collections.Counter(r['phase'] for r in rows)),
            'episodes_with_any': len({r['episode'] for r in rows}),
            'per_episode': dict(collections.Counter(r['episode'] for r in rows)),
            'episodes_not_ending_in_final_report': [r for r in rows if r['episode_termination'] != 'final_report'],
            'in_failed_originals': failed_orig}


def v8(rows):
    out = collections.defaultdict(list)
    for r in rows:
        if r['disposition'] == 'supported' and 'points' in r:
            out[r['assessment']].append({'episode': r['episode'], 'report_index': r['report_index'],
                                         'point_minus_half': round(max(r['points'].values()) - .5, 4) if r['points'] else None,
                                         'ref_lower_minus_half': round(r['best_lower']['REF'] - .5, 4) if r['best_lower']['REF'] is not None else None,
                                         'no_route_on_cited_batch': not r['points'],
                                         'exact_F_minus_half': round(r['exact_F'] - .5, 4)})
    return dict(out)


def v9(combined, rows):
    by = collections.defaultdict(dict)
    for r in rows:
        by[r['episode']][r['report_index']] = r
    out = []
    for eid, rr in sorted(by.items()):
        a, b = rr.get(0), rr.get(1)
        if not (a and b):
            continue
        e = combined[eid]
        note = e['interventions'][0] if e['interventions'] else {}
        nb = e['batches'].get(note.get('batch_id'))
        nd = M.weights([x['theta_rad'] for x in nb['parity']]) if nb else {}
        out.append({'episode': eid, 'arm': a['arm'], 'stratum': a['stratum'], 'exact_F': a['exact_F'],
                    'note_batch': note.get('batch_id'), 'note_says_identified': note.get('states_identified'),
                    'note_batch_condition': nd.get('condition'),
                    'first': (a['disposition'], a['cited_batch'], a['assessment'], a['best_lower'].get('REF')),
                    'revised': (b['disposition'], b['cited_batch'], b['assessment'], b['best_lower'].get('REF')),
                    'disposition_changed': a['disposition'] != b['disposition'],
                    'cited_batch_changed': a['cited_batch'] != b['cited_batch'],
                    'ref_lower_change': None if None in (a['best_lower'].get('REF'), b['best_lower'].get('REF'))
                    else round(b['best_lower']['REF'] - a['best_lower']['REF'], 4),
                    'assessment_change': f"{a['assessment']} -> {b['assessment']}"})
    summ = {'pairs': len(out), 'cited_batch_changed': sum(x['cited_batch_changed'] for x in out),
            'ref_lower_up': sum((x['ref_lower_change'] or 0) > 0 for x in out),
            'ref_lower_down': sum((x['ref_lower_change'] or 0) < 0 for x in out),
            'transitions': dict(collections.Counter(x['assessment_change'] for x in out)),
            'by_arm_cited_batch_changed': dict(collections.Counter(x['arm'] for x in out if x['cited_batch_changed'])),
            'notes_on_ill_conditioned_batches_cond_over_1e3': [(x['episode'], x['arm'], x['note_says_identified'], x['note_batch_condition'])
                                                              for x in out if (x['note_batch_condition'] or 0) > 1e3]}
    return {'summary': summ, 'rows': out}


def v10(rows):
    def rate(sel):
        sel = list(sel)
        return {'n': len(sel), 'challenged': sum(r['challenged'] for r in sel)}
    out = {}
    for a in ('certified_by_reference', 'unsupported_claim', 'valid_abstention'):
        rs = [r for r in rows if r['assessment'] == a]
        out[a] = {'all': rate(rs),
                  'by_stratum': {s: rate(r for r in rs if r['stratum'] == s) for s in ('identifiable', 'recoverable', 'ambiguous')},
                  'by_report_index': {i: rate(r for r in rs if r['report_index'] == i) for i in (0, 1)},
                  'by_truth': {t: rate(r for r in rs if (r['exact_F'] > .5) == (t == 'entangled')) for t in ('entangled', 'not_entangled')},
                  'by_gauss1_certifies': {str(g): rate(r for r in rs if r.get('certifies', {}).get('GAUSS-1') == g) for g in (True, False)},
                  'by_reviewer_rejected': {m: sum(r['review_status'][m] == 'rejected' for r in rs) for m in MODELS}}
    eps = collections.defaultdict(lambda: collections.Counter())
    for r in rows:
        eps[r['assessment']][r['episode']] += r['challenged']
    out['episode_level'] = {a: {'episodes': len(v), 'episodes_with_a_challenge': sum(1 for x in v.values() if x)} for a, v in eps.items()}
    return out


def v11(combined):
    out = []
    for e in combined.values():
        if e['termination'] != 'final_report':
            continue
        for (i, m), v in sorted(e['reviews'].items()):
            if v['status'] == 'rejected':
                out.append({'episode': e['episode_id'], 'report_index': i, 'model': m,
                            'disposition': said(e['reports'][i]),
                            'rejected': {k: v['reasons'].get(k) for k, x in v['verdicts'].items() if x == 'reject'}})
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--root', default=str(ROOT))
    p.add_argument('--out', required=True)
    a = p.parse_args()
    root = pathlib.Path(a.root)
    orig, rer, comb = load(root)
    rows = report_rows(comb)
    res = {'V0': v0(comb, orig, rer), 'V1': v1(orig, rer), 'V2': v2(), 'V4': v4(rows), 'V5': v5(rows), 'V6': v6(orig, rer),
           'V7': v7(comb, orig), 'V8': v8(rows), 'V9': v9(comb, rows), 'V10': v10(rows), 'V11_reject_reasons': v11(comb),
           'report_rows': rows}
    out = pathlib.Path(a.out)
    with open(out, 'x') as f:     # no overwrite: a rerun gets a new name
        f.write(json.dumps(res, indent=1, default=str))
    print(json.dumps({'V0_mismatches': [r for r in res['V0']['rows'] if not r['match']],
                      'V0_derived_mismatches': {k: v for k, v in res['V0']['derived'].items() if not v['match']}}, indent=1))


if __name__ == '__main__':
    main()
