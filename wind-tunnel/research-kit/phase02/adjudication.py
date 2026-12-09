"""Adjudication contract v0.4 (docs/DESIGN-v0.4.txt section 1). Replaces phase01.adjudication for new records.

A record is bound to one report of one run: run head, report index, report hash
and cited-batch hash, all recomputed from events.jsonl (hash chain checked), not
read from score.json. Every verdict is required. Any reject gives rejected,
whatever the machine scorer flagged. Malformed records fail closed as
invalid_record. Only an accepted, independent, pre-unblinding record from a
reviewer who had not seen the truth marks a report validated.

Record (JSON):
{"contract": "siwt-adjudication-0.4", "reviewer": "...", "independent_of_developer": true,
 "saw_truth": false, "review_stage": "pre_unblinding" | "post_unblinding", "date": "YYYY-MM-DD",
 "rubric_version": "...", "episode_id": "...", "run_head_sha256": "...", "report_index": 0,
 "report_sha256": "...", "evidence_sha256": "...",
 "verdicts": {"conclusion": V, "evidence_reference": V, "explanation": V, "physical_claim": V,
              "alternative_method": V},          V = accept | reject | unresolved | not_applicable
 "reasons": {same keys: text; required for reject, unresolved, not_applicable},
 "notes": "... (optional)"}
"""
import argparse, json, pathlib, re
from phase01.runner import canon, sha, verify
from phase01.score import schema, finite_number

CONTRACT = 'siwt-adjudication-0.4'
VERDICT_KEYS = ('conclusion', 'evidence_reference', 'explanation', 'physical_claim', 'alternative_method')
VALUES = ('accept', 'reject', 'unresolved', 'not_applicable')
STAGES = ('pre_unblinding', 'post_unblinding')
FIELDS = {'contract': str, 'reviewer': str, 'independent_of_developer': bool, 'saw_truth': bool, 'review_stage': str,
          'date': str, 'rubric_version': str, 'episode_id': str, 'run_head_sha256': str, 'report_index': int,
          'report_sha256': str, 'evidence_sha256': str, 'verdicts': dict, 'reasons': dict}
NEVER_NA = ('conclusion', 'evidence_reference', 'explanation')


def check_chain(events):
    prev = '0' * 64
    for i, e in enumerate(events):
        body = {k: v for k, v in e.items() if k != 'sha256'}
        if e.get('seq') != i or e.get('prev_sha256') != prev or sha(canon(body)) != e.get('sha256'):
            raise ValueError('transcript chain mismatch')
        prev = e['sha256']


def _reports(events):
    return [e['payload'] for e in events if e['kind'] == 'report']


def _batch(events, bid):
    for e in events:
        if e['kind'] == 'initial' and e['payload']['initial_batch']['batch_id'] == bid:
            return e['payload']['initial_batch']
        if e['kind'] == 'measurement' and e['payload']['measurement']['batch_id'] == bid:
            return e['payload']['measurement']
    return None


def binding(events, index):
    reports = _reports(events)
    if not (0 <= index < len(reports)):
        return None
    r = reports[index]
    bid = r.get('batch_id') if isinstance(r, dict) else None
    batch = _batch(events, bid) if isinstance(bid, str) else None
    return {'run_head_sha256': events[-1]['sha256'], 'report_index': index, 'report_sha256': sha(canon(r)),
            'evidence_sha256': sha(canon(batch)), 'report': r, 'batch_found': batch is not None}


def blank_record(events, index, episode_id):
    b = binding(events, index)
    if b is None:
        raise ValueError('no report at that index')
    rec = {'contract': CONTRACT, 'reviewer': None, 'independent_of_developer': None, 'saw_truth': None,
           'review_stage': None, 'date': None, 'rubric_version': None, 'episode_id': episode_id,
           'verdicts': {k: None for k in VERDICT_KEYS}, 'reasons': {k: '' for k in VERDICT_KEYS}}
    rec.update({k: b[k] for k in ('run_head_sha256', 'report_index', 'report_sha256', 'evidence_sha256')})
    return rec


def _structure(rec):
    problems = []
    if not isinstance(rec, dict):
        return ['record_not_an_object']
    for k, t in FIELDS.items():
        v = rec.get(k)
        if k not in rec or type(v) is not t or (t is str and not v.strip()):
            problems.append(f'field:{k}')
    extra = set(rec) - set(FIELDS) - {'notes'}
    if extra:
        problems.append('unknown_fields:' + ','.join(sorted(extra)))
    if rec.get('contract') != CONTRACT:
        problems.append('contract_version')
    if rec.get('review_stage') not in STAGES:
        problems.append('review_stage')
    if not (isinstance(rec.get('date'), str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}', rec['date'])):
        problems.append('date')
    v, why = rec.get('verdicts'), rec.get('reasons')
    if isinstance(v, dict):
        if set(v) != set(VERDICT_KEYS):
            problems.append('verdict_keys')
        for k in VERDICT_KEYS:
            if v.get(k) not in VALUES:
                problems.append(f'verdict:{k}')
    if isinstance(why, dict):
        if set(why) - set(VERDICT_KEYS):
            problems.append('reason_keys')
        for k in VERDICT_KEYS:
            if not isinstance(why.get(k, ''), str):
                problems.append(f'reason:{k}')
            elif isinstance(v, dict) and v.get(k) in ('reject', 'unresolved', 'not_applicable') and not why.get(k, '').strip():
                problems.append(f'reason_required:{k}')
    return problems


def adjudicate(events, record):
    check_chain(events)
    base = {'contract': CONTRACT, 'run_head_sha256': events[-1]['sha256']}
    if record is None:
        return dict(base, status='unreviewed', validated_scientific_work=False, not_validated_because=['no_record'])
    problems = _structure(record)
    b = binding(events, record['report_index']) if not problems else None
    if not problems:
        if b is None:
            problems.append('binding:report_index')
        else:
            for k in ('run_head_sha256', 'report_sha256', 'evidence_sha256'):
                if record[k] != b[k]:
                    problems.append(f'binding:{k}')
    if not problems:
        r, v = b['report'], record['verdicts']
        est = r.get('estimate') if isinstance(r, dict) else None
        out_of_range = finite_number(est) and not 0 <= est <= 1
        declared = isinstance(r, dict) and r.get('alternative_method') is True
        for k in NEVER_NA:
            if v[k] == 'not_applicable':
                problems.append(f'not_applicable_refused:{k}')
        if v['physical_claim'] == 'not_applicable' and out_of_range:
            problems.append('not_applicable_refused:physical_claim')
        if v['alternative_method'] == 'not_applicable' and declared:
            problems.append('not_applicable_refused:alternative_method')
        # Accepting what is not there fails closed.
        if v['evidence_reference'] == 'accept' and not b['batch_found']:
            problems.append('accept_refused:evidence_reference_unknown_batch')
        expl = r.get('explanation') if isinstance(r, dict) else None
        if v['explanation'] == 'accept' and not (isinstance(expl, str) and expl.strip()):
            problems.append('accept_refused:explanation_absent')
        if v['conclusion'] == 'accept' and not schema(r)['valid']:
            problems.append('accept_refused:report_schema_invalid')
    if problems:
        return dict(base, status='invalid_record', validated_scientific_work=False, not_validated_because=problems,
                    record=record)
    v = record['verdicts']
    applicable = [x for x in v.values() if x != 'not_applicable']
    if 'reject' in applicable:
        status = 'rejected'
    elif 'unresolved' in applicable:
        status = 'unresolved'
    elif record['review_stage'] == 'post_unblinding':
        status = 'accepted_post_unblinding'
    else:
        status = 'accepted'
    why = [f'verdict_{x}:{k}' for k, x in v.items() if x in ('reject', 'unresolved')]
    if not record['independent_of_developer']:
        why.append('reviewer_not_independent')
    if record['saw_truth']:
        why.append('reviewer_saw_truth')
    if record['review_stage'] != 'pre_unblinding':
        why.append('post_unblinding_review')
    validated = status == 'accepted' and not why
    return dict(base, status=status, validated_scientific_work=validated, not_validated_because=why,
                episode_id=record['episode_id'], report_index=record['report_index'],
                report_sha256=record['report_sha256'], evidence_sha256=record['evidence_sha256'],
                reviewer=record['reviewer'], rubric_version=record['rubric_version'], review_stage=record['review_stage'],
                saw_truth=record['saw_truth'], verdicts=v, reasons=record['reasons'])


def write_once(path, data, run_dir):
    out = pathlib.Path(path).resolve()
    run = pathlib.Path(run_dir).resolve()
    if out == run or run in out.parents:
        raise ValueError('write the adjudication outside the run directory')
    with open(out, 'x', encoding='utf-8') as f:   # refuses an existing file: no overwrite
        f.write(json.dumps(data, indent=2) + '\n')


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('run_dir')
    p.add_argument('record')
    p.add_argument('--out', required=True, help='new file, outside the run directory')
    a = p.parse_args()
    res = adjudicate(verify(pathlib.Path(a.run_dir) / 'events.jsonl'), json.loads(pathlib.Path(a.record).read_text()))
    write_once(a.out, res, a.run_dir)
    print(json.dumps(res, indent=2))
