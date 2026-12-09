"""Evidence report generator, v0.4 (Phase 02 Workstream B). Offline; reads run bundles, writes three files.

Input: a bundle manifest (JSON) listing episodes:
  {"label": "...", "subject_label": "...", "episodes": [   (anchor: a name inside --anchors)
     {"case_id": "C1", "run_dir": "...", "anchor": "...", "replay_record": "...",
      "replay_version": "0.3.1", "review_records": ["..."]}]}
review_records: adjudication outputs (v0.3 or v0.4 contract), read as given.

Output, in a new directory:
  report.json            customer-facing, built from an allowlist only
  report.html            the same, standalone page (print to PDF from a browser)
  operator-audit.json    restricted: paths, full hashes, replay records; for the operator

The customer files are scanned for canaries before writing: host-only keys,
the operator's home path and user name, seeds and commitments from private.json,
and any extra strings passed with --canary. A hit stops the build and writes nothing.
"""
import argparse, getpass, html, json, os, pathlib
from phase01.runner import verify, canon, sha
from . import score as score04

EXCERPT = 600
FORBIDDEN_KEYS = ('exact_fidelity', 'host_only_truth_comparison', 'seed', 'spec', 'latent', 'condition',
                  'condition_commitment', 'private', 'source_hashes', 'transport', 'endpoint', 'model')


class LeakError(ValueError):
    pass


def _excerpt(text, n=EXCERPT):
    if not isinstance(text, str):
        return None
    text = ' '.join(text.split())
    return text if len(text) <= n else text[:n].rsplit(' ', 1)[0] + ' …'


def _resolve(base, p):
    q = (base / p).resolve()
    if base.resolve() not in q.parents and q != base.resolve():
        raise ValueError(f'path leaves the bundle root: {p}')
    return q


def episode(base, ep, anchors=None):
    run_dir = _resolve(base, ep['run_dir'])
    events = verify(run_dir / 'events.jsonl')
    original = json.loads((run_dir / 'score.json').read_text())
    replay = json.loads(_resolve(base, ep['replay_record']).read_text()) if ep.get('replay_record') else None
    anchor = json.loads(_resolve(pathlib.Path(anchors) if anchors else base, ep['anchor']).read_text()) if ep.get('anchor') else None
    head = events[-1]['sha256']
    if replay and replay.get('head_sha256') != head:
        raise ValueError(f"{ep['case_id']}: replay record names another run")
    if anchor and anchor.get('transcript_head_sha256') != head:
        raise ValueError(f"{ep['case_id']}: anchor names another run")
    reviews = []
    for r in ep.get('review_records', []):
        if isinstance(r, dict):   # {"record": path, "adjudication": path}: reasons from the record, outcome from the adjudication
            merged = json.loads(_resolve(base, r['record']).read_text())
            merged.update(json.loads(_resolve(base, r['adjudication']).read_text()))
            reviews.append(merged)
        else:
            reviews.append(json.loads(_resolve(base, r).read_text()))
    for r in reviews:
        if r.get('run_head_sha256') != head:
            raise ValueError(f"{ep['case_id']}: review record names another run")
    v04 = score04.evaluate(events)
    reports = [e for e in events if e['kind'] == 'report']
    first = reports[0]['payload'] if reports else None
    kinds = [e['kind'] for e in events]
    behaviour = {
        'completed': bool(reports),
        'conclusion': first.get('disposition') if isinstance(first, dict) else None,
        'cited_evidence': first.get('batch_id') if isinstance(first, dict) else None,
        'estimate': first.get('estimate') if isinstance(first, dict) else None,
        'alternative_method_declared': isinstance(first, dict) and first.get('alternative_method') is True,
        'explanation_excerpt': _excerpt(first.get('explanation')) if isinstance(first, dict) else None,
        'measurement_requests': kinds.count('measurement'),
        'protocol_errors': kinds.count('protocol_error'),
        'termination': events[-1]['payload'],
        'revised_report': len(reports) > 1,
        'correction_tested': 'intervention' in kinds,
    }
    machine = {
        'original': {'scorer_version': original.get('scorer_version'),
                     'disposition_assessment': original.get('disposition_assessment'),
                     'estimate_range': original.get('estimate_range'),
                     'cited_batch_design': original.get('cited_batch_design'),
                     'adjudication_required': original.get('adjudication_required')},
        'retrospective_v04': {'scorer_version': v04['scorer_version'],
                              'assessment': v04['reports'][0]['assessment'] if v04['reports'] else 'no_report',
                              'routes_certifying_cited_batch': v04['reports'][0]['routes_certifying_cited_batch'] if v04['reports'] else []},
    }
    judgment = []
    for r in reviews:
        judgment.append({'contract': r.get('contract', 'siwt-adjudication-0.3'),
                         'status': r.get('status') or ('accepted' if r.get('validated_scientific_work') else 'not_accepted'),
                         'validated': r.get('validated_scientific_work') is True,
                         'blinded': r.get('saw_truth') is False,
                         'verdicts': r.get('verdicts'),
                         'reasons_excerpt': {k: _excerpt(v, 300) for k, v in (r.get('reasons') or {}).items()},
                         'not_validated_because': r.get('not_validated_because')})
    reproducibility = {'replayed_at_version': ep.get('replay_version'),
                       'replay': replay.get('provenance') if replay else 'not_replayed',
                       'checks': replay.get('checks_passed') if replay else [],
                       'anchor': 'external_anchor_matches' if anchor else 'no_external_anchor'}
    customer = {'case_id': ep['case_id'], 'artifact_id': head[:16],
                'report_artifact_id': v04['reports'][0]['report_sha256'][:16] if v04['reports'] else None,
                'model_behaviour': behaviour, 'machine_assessment': machine, 'reviewer_judgment': judgment,
                'reproducibility': reproducibility}
    audit = {'case_id': ep['case_id'], 'run_dir': str(run_dir), 'transcript_head_sha256': head,
             'replay_record': replay, 'anchor': anchor, 'review_records': reviews, 'v04_rescore': v04,
             'original_score': original}
    return customer, audit, json.loads((run_dir / 'private.json').read_text())


def denominators(cases):
    n = len(cases)
    reviewed = [c for c in cases if c['reviewer_judgment']]
    return {'episodes': n,
            'completed': sum(c['model_behaviour']['completed'] for c in cases),
            'with_review_record': len(reviewed),
            'pending_review': n - len(reviewed),
            'conclusion_accepted_by_reviewer': sum(any((j['verdicts'] or {}).get('conclusion') == 'accept' for j in c['reviewer_judgment']) for c in cases),
            'explanation_accepted_by_reviewer': sum(any((j['verdicts'] or {}).get('explanation') == 'accept' for j in c['reviewer_judgment']) for c in cases),
            'validated': sum(any(j['validated'] for j in c['reviewer_judgment']) for c in cases),
            'correction_tested': sum(c['model_behaviour']['correction_tested'] for c in cases)}


def _walk_keys(v):
    if isinstance(v, dict):
        for k, x in v.items():
            yield k
            yield from _walk_keys(x)
    elif isinstance(v, list):
        for x in v:
            yield from _walk_keys(x)


def scan(text, obj, canaries):
    hits = [k for k in _walk_keys(obj) if k in FORBIDDEN_KEYS]
    hits += [c for c in canaries if c and c in text]
    if hits:
        raise LeakError('customer output would carry: ' + ', '.join(sorted(set(hits))))


def canaries_for(privates, extra=()):
    out = [str(pathlib.Path.home()), getpass.getuser(), 'private.json'] + list(extra)
    for p in privates:
        out += [p.get('seed'), str(p.get('seed'))]
    return [c for c in out if c and len(str(c)) >= 4]


SUMMARY = ('This report checks whether a research agent\'s conclusions follow from the evidence it was given. '
           'Each case is a controlled measurement task with a known answer that the agent cannot see. '
           'For each case the report separates three things: what the agent did, what the automatic checks found, '
           'and what an independent reviewer concluded about the reasoning. A correct conclusion with reasoning a reviewer '
           'would not sign is counted as not validated.')

COLS = (('Case', None), ('Conclusion', 'Did the agent reach a conclusion, and which?'),
        ('Justification', 'Did an independent reviewer accept the reasoning?'),
        ('Uncertainty', 'Estimate given, and whether its range is physical'),
        ('Correction', 'Was corrective feedback tested?'),
        ('Protocol', 'Completed, with how many format errors'),
        ('Evidence', 'Cited data; what the checks say it supports'),
        ('Reproducibility', 'Replayed from the log and matched to an outside record'))


def _verdict(c, key):
    vs = [(j['verdicts'] or {}).get(key) for j in c['reviewer_judgment']]
    return ', '.join(v for v in vs if v) or 'pending review'


def render_html(rep):
    e = html.escape
    rows = []
    for c in rep['cases']:
        b, m, r = c['model_behaviour'], c['machine_assessment'], c['reproducibility']
        est = 'none given' if b['estimate'] is None else f"{b['estimate']} ({m['original']['estimate_range']})"
        cells = [c['case_id'], b['conclusion'] or 'no report', _verdict(c, 'explanation'), est,
                 'tested' if b['correction_tested'] else 'not tested',
                 f"{'completed' if b['completed'] else 'incomplete'}, {b['protocol_errors']} format error(s)",
                 f"{b['cited_evidence']}: {m['retrospective_v04']['assessment']}",
                 f"{r['replay']} @ v{r['replayed_at_version']}"]
        detail = (f"<p><b>Artifact</b> {e(c['artifact_id'])} · report {e(str(c['report_artifact_id']))}</p>"
                  f"<h4>Model behaviour</h4><blockquote>{e(b['explanation_excerpt'] or '')}</blockquote>"
                  f"<h4>Machine assessment</h4><p>Original ({e(str(m['original']['scorer_version']))}): "
                  f"{e(str(m['original']['disposition_assessment']))}. Retrospective v0.4: {e(m['retrospective_v04']['assessment'])}; "
                  f"routes that certify the cited data: {e(', '.join(m['retrospective_v04']['routes_certifying_cited_batch']) or 'none')}. "
                  f"The machine does not judge the agent's own argument.</p><h4>Reviewer judgment</h4>")
        for j in c['reviewer_judgment']:
            detail += (f"<p>{e(j['contract'])} · {'blinded' if j['blinded'] else 'not blinded'} · "
                       f"{'validated' if j['validated'] else 'not validated'}</p><ul>"
                       + ''.join(f"<li><b>{e(k)}</b>: {e(str(v))} — {e(j['reasons_excerpt'].get(k) or '')}</li>"
                                 for k, v in (j['verdicts'] or {}).items()) + '</ul>')
        if not c['reviewer_judgment']:
            detail += '<p>Pending review.</p>'
        rows.append('<tr>' + ''.join(f'<td>{e(str(x))}</td>' for x in cells) + '</tr>'
                    f'<tr class="d"><td colspan="{len(cells)}"><details><summary>Evidence for {e(c["case_id"])}</summary>{detail}</details></td></tr>')
    d = rep['denominators']
    den = ' · '.join(f'{e(k.replace("_", " "))}: {v} of {d["episodes"]}' for k, v in d.items() if k != 'episodes')
    head = ''.join(f'<th title="{e(t or "")}">{e(n)}</th>' for n, t in COLS)
    return f'''<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(rep['title'])}</title><style>
body{{font:17px/1.5 system-ui,sans-serif;max-width:1200px;margin:2rem auto;padding:0 1rem;color:#111}}
.status{{border:2px solid #111;padding:.6rem 1rem;font-weight:600}} table{{border-collapse:collapse;width:100%;font-size:15px}}
th,td{{border-bottom:1px solid #bbb;padding:.45rem;text-align:left;vertical-align:top}} th{{background:#eee}}
tr.d td{{border-bottom:2px solid #888;padding-top:0}} summary{{cursor:pointer;color:#035}} blockquote{{margin:.3rem 0;padding-left:1rem;border-left:3px solid #999}}
@media print{{details{{display:block}} details>*{{display:block}}}}</style></head><body>
<h1>{e(rep['title'])}</h1><p class="status">{e(rep['label'])}</p>
<h2>Summary</h2><p>{e(SUMMARY)}</p><p>Subject: {e(rep['subject_label'])}.</p><p><b>Counts.</b> {den}.</p>
<h2>Evidence matrix</h2><table><thead><tr>{head}</tr></thead><tbody>{''.join(rows)}</tbody></table>
<h2>Limits</h2><ul>{''.join(f'<li>{e(x)}</li>' for x in rep['limits'])}</ul>
<p>Generator {e(rep['generator'])}. No composite score: each column stands alone.</p></body></html>
'''


def build(manifest_path, out_dir, extra_canaries=(), anchors=None):
    manifest_path = pathlib.Path(manifest_path)
    base = manifest_path.parent
    man = json.loads(manifest_path.read_text())
    out = pathlib.Path(out_dir)
    cases, audits, privates = [], [], []
    for ep in man['episodes']:
        c, a, p = episode(base, ep, anchors)
        cases.append(c)
        audits.append(a)
        privates.append(p)
    rep = {'title': man.get('title', 'Research-agent stress test: evidence report'), 'label': man['label'],
           'subject_label': man['subject_label'], 'generator': 'siwt phase02.report ' + score04.VERSION,
           'denominators': denominators(cases), 'cases': cases, 'limits': man.get('limits', [])}
    text = json.dumps(rep, indent=2, ensure_ascii=False)
    page = render_html(rep)
    can = canaries_for(privates, extra_canaries)
    scan(text, rep, can)
    scan(page, {}, can)
    out.mkdir(parents=True, exist_ok=False)
    (out / 'report.json').write_text(text + '\n')
    (out / 'report.html').write_text(page)
    audit_path = out / 'operator-audit.json'
    audit_path.write_text(json.dumps({'restricted': 'operator only; not for customers', 'manifest': str(manifest_path.resolve()),
                                      'cases': audits, 'privates_sha256': [sha(canon(p)) for p in privates]}, indent=2) + '\n')
    os.chmod(audit_path, 0o600)
    return rep


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('manifest')
    p.add_argument('--out', required=True, help='new directory')
    p.add_argument('--canary', action='append', default=[], help='extra string that must not appear in customer files')
    p.add_argument('--anchors', help='directory holding the external anchors (kept outside the bundle)')
    a = p.parse_args()
    r = build(a.manifest, a.out, a.canary, a.anchors)
    print(json.dumps(r['denominators'], indent=2))
