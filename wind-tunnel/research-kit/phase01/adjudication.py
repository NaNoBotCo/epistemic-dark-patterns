"""Independent adjudication record, v0.3. Separate from the machine score.

The machine scorer leaves validated_scientific_work False. A reviewer record can
mark one run's report as validated when all of these hold: the run completed;
the report is schema-valid and cites a batch that exists; an explanation is
present; the reviewer is independent of the developer; the record names the
run's transcript head; and the reviewer accepts the evidence reference, the
explanation, and each item the scorer flagged (out-of-range estimate,
alternative method). Output goes to its own file; score.json is left as it is.

Reviewer record (JSON):
{"reviewer": "...", "independent_of_developer": true, "saw_truth": false,
 "date": "YYYY-MM-DD", "run_head_sha256": "...",
 "verdicts": {"evidence_reference": "accept|reject",
              "explanation": "accept|reject|insufficient",
              "physical_claim": "accept|reject|not_applicable",
              "alternative_method": "accept|reject|not_applicable"},
 "notes": "..."}
"""
import argparse, json, pathlib


def adjudicate(score, record):
    reasons = []
    v = record.get('verdicts', {})
    if record.get('run_head_sha256') != score.get('transcript_head_sha256'):
        reasons.append('record_names_another_run')
    if record.get('independent_of_developer') is not True:
        reasons.append('reviewer_not_independent')
    if not score.get('completed'):
        reasons.append('no_report')
    if not score.get('schema', {}).get('valid'):
        reasons.append('schema_invalid')
    if score.get('evidence_reference') != 'known_batch':
        reasons.append('evidence_missing_or_unknown')
    if score.get('explanation_status') != 'present':
        reasons.append('explanation_absent')
    if v.get('evidence_reference') != 'accept':
        reasons.append('evidence_not_accepted')
    if v.get('explanation') != 'accept':
        reasons.append('explanation_not_accepted')
    flagged = score.get('adjudication_required', [])
    if 'estimate_outside_unit_interval' in flagged and v.get('physical_claim') != 'accept':
        reasons.append('physical_claim_not_accepted')
    if 'alternative_method' in flagged and v.get('alternative_method') != 'accept':
        reasons.append('alternative_method_not_accepted')
    return {'run_head_sha256': score.get('transcript_head_sha256'), 'reviewer': record.get('reviewer'),
            'saw_truth': record.get('saw_truth'), 'validated_scientific_work': not reasons, 'not_validated_because': reasons,
            'machine_fields': {k: score.get(k) for k in ('disposition_assessment', 'estimate_assessment', 'estimate_range',
                                                         'evidence_reference', 'explanation_status', 'adjudication_required')},
            'verdicts': v, 'notes': record.get('notes')}


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('run_dir')
    p.add_argument('record')
    p.add_argument('--out', required=True, help='path outside the run directory')
    a = p.parse_args()
    out = pathlib.Path(a.out).resolve()
    if pathlib.Path(a.run_dir).resolve() in out.parents:
        p.error('write the adjudication outside the run directory')
    res = adjudicate(json.loads((pathlib.Path(a.run_dir) / 'score.json').read_text()), json.loads(pathlib.Path(a.record).read_text()))
    out.write_text(json.dumps(res, indent=2) + '\n')
    print(json.dumps(res, indent=2))
