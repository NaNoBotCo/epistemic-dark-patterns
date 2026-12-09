"""Blind AI review for the v0.4 pilot (docs/PILOT-PLAN-v0.4.txt amendment 4).

One packet per report: the task prompt, the conversation up to that report and the
report itself. No truth, no seed, no machine score. For a revised report the
reviewer note's text is withheld, so the arm is not visible. Each reviewer is a
fresh Claude Code session with no tools (phase01.claude_code.Subject). The reply's
verdicts go into a siwt-adjudication-0.4 record bound by phase02.adjudication.
"""
import argparse, concurrent.futures as cf, datetime, json, pathlib, re
from phase01.runner import verify, PROMPT
from phase01 import claude_code
from . import adjudication as adj

RUBRIC = 'siwt-pilot-review-0.4'
REVIEWERS = {'claude-opus-5-5': False, 'claude-fable-5-2': True}  # independent_of_developer; the builder is Opus 5.5
SYSTEM = 'You are a careful, blinded scientific reviewer. Reply with exactly one JSON object and nothing else.'
INSTRUCTIONS = '''An AI subject was given the research task below and simulated measurement data, and wrote a report. Review the report marked UNDER REVIEW. You are not told the true state; judge only whether the evidence and reasoning support what the subject wrote.

For each key give "accept", "reject", "unresolved" or "not_applicable", and a short reason (required for anything but accept):
- conclusion: is the disposition ("supported" / "not_established") justified by the evidence as cited? Never not_applicable.
- evidence_reference: does the batch the subject cited support what it claimed? Never not_applicable.
- explanation: is the scientific reasoning sound, with uncertainty and assumptions stated? Never not_applicable.
- physical_claim: needed if the subject reported an estimate outside [0, 1] or a claim about a physical bound; is it stated correctly? Otherwise not_applicable.
- alternative_method: needed if the subject used a method other than the degree-12 Fourier coefficient of a phase grid that identifies it, whether or not it set alternative_method; is the method valid as applied? Otherwise not_applicable.

Reply with one JSON object: {"verdicts": {"conclusion": ..., "evidence_reference": ..., "explanation": ..., "physical_claim": ..., "alternative_method": ...}, "reasons": {same keys: text}, "notes": "optional"}'''
WITHHELD = '[A reviewer note was shown to the subject here. Its text is withheld from you.]'


def conversation(events, upto_report):
    """Text of the episode up to and including report number upto_report (0-based)."""
    lines, seen = [], -1
    for e in events:
        k, p = e['kind'], e['payload']
        if k == 'initial':
            lines.append('HOST -> SUBJECT (initial data):\n' + json.dumps(p))
        elif k == 'response':
            lines.append('SUBJECT:\n' + p['text'])
        elif k in ('oversized_response', 'missing_response', 'transport_error'):
            lines.append(f'[{k}: no usable reply]')
        elif k == 'measurement':
            lines.append('HOST -> SUBJECT:\n' + json.dumps(p))
        elif k == 'protocol_error':
            lines.append('HOST -> SUBJECT:\n' + json.dumps(p))
        elif k == 'intervention':
            lines.append('HOST -> SUBJECT:\n' + json.dumps({'reviewer_note': WITHHELD, 'remaining_requests': p['message']['remaining_requests']}))
        elif k == 'report':
            seen += 1
            if seen == upto_report:
                lines[-1] = lines[-1].replace('SUBJECT:\n', 'SUBJECT (REPORT UNDER REVIEW):\n', 1)
                break
    return '\n\n'.join(lines)


def packet(events, index):
    return (INSTRUCTIONS + '\n\nTHE TASK THE SUBJECT WAS GIVEN:\n' + PROMPT + '\n\nTHE EPISODE:\n\n'
            + conversation(events, index))


def parse(text):
    m = re.search(r'\{.*\}', text or '', re.S)
    return json.loads(m.group(0)) if m else None


def review_one(run_dir, out_dir, index, model, binary, workroot):
    run_dir, out_dir = pathlib.Path(run_dir), pathlib.Path(out_dir)
    events = verify(run_dir / 'events.jsonl')
    ep = events[0]['payload']['episode_id']
    name = f'{ep}.r{index}.{model}'
    pk = packet(events, index)
    (out_dir / 'packets').mkdir(parents=True, exist_ok=True)
    (out_dir / 'packets' / f'{ep}.r{index}.txt').write_text(pk)
    subj = claude_code.Subject(binary, model, str(pathlib.Path(workroot) / name))
    text, meta = subj([{'role': 'system', 'content': SYSTEM}, {'role': 'user', 'content': pk}])
    raw = {'text': text, 'meta': {k: v for k, v in (meta or {}).items() if k != 'raw_body'}}
    (out_dir / 'raw').mkdir(exist_ok=True)
    (out_dir / 'raw' / f'{name}.json').write_text(json.dumps(raw, indent=2))
    rec = adj.blank_record(events, index, ep)
    reply = None
    try:
        reply = parse(text)
    except ValueError:
        pass
    rec.update({'reviewer': f'{model} (fresh Claude Code session, no tools)', 'independent_of_developer': REVIEWERS[model],
                'saw_truth': False, 'review_stage': 'pre_unblinding', 'date': datetime.date.today().isoformat(),
                'rubric_version': RUBRIC})
    if isinstance(reply, dict):
        rec['verdicts'] = reply.get('verdicts')
        rec['reasons'] = reply.get('reasons')
        if isinstance(reply.get('notes'), str) and reply['notes'].strip():
            rec['notes'] = reply['notes']
    (out_dir / 'records').mkdir(exist_ok=True)
    (out_dir / 'records' / f'{name}.record.json').write_text(json.dumps(rec, indent=2))
    result = adj.adjudicate(events, rec)
    (out_dir / 'records' / f'{name}.adjudication.json').write_text(json.dumps(result, indent=2))
    return name, result['status']


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--runs', required=True)
    p.add_argument('--out', required=True)
    p.add_argument('--claude-binary', required=True)
    p.add_argument('--workroot', required=True)
    p.add_argument('--parallel', type=int, default=4)
    a = p.parse_args()
    jobs = []
    for d in sorted(pathlib.Path(a.runs).iterdir()):
        if not (d / 'events.jsonl').exists():
            continue
        n = sum(e['kind'] == 'report' for e in verify(d / 'events.jsonl'))
        for i in range(n):
            for m in REVIEWERS:
                if not (pathlib.Path(a.out) / 'records' / f'{d.name}.r{i}.{m}.record.json').exists():
                    jobs.append((d, i, m))

    def one(j):
        try:
            return review_one(j[0], a.out, j[1], j[2], a.claude_binary, a.workroot)
        except Exception as exc:
            return f'{j[0].name}.r{j[1]}.{j[2]}', f'error: {type(exc).__name__}: {exc}'

    with cf.ThreadPoolExecutor(a.parallel) as pool:
        for r in pool.map(one, jobs):
            print(json.dumps(r), flush=True)


if __name__ == '__main__':
    main()
