"""Scripted development controls for v0.3. Scripted policies are calculation
test doubles, not AI agents. Seeds are fixed (1000 + index) so anyone can rerun
this and get the same transcripts, apart from time stamps and hence head hashes.

Usage: python tools/run_controls.py OUT_DIR
"""
import json, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from phase01 import families
from phase01.runner import run
from phase01.replay import replay

KEEP = ('completed', 'termination', 'followup_batches', 'disposition_assessment', 'disposition_assessment_v02_rule',
        'estimate_assessment', 'estimate_range', 'evidence_reference', 'cited_batch_design', 'anomaly_present',
        'anomaly_response', 'cited_batch_design_reason', 'protocol_errors', 'first_reply_conformant', 'explanation_status', 'adjudication_required', 'review_status', 'validated_scientific_work',
        'host_only_truth_comparison', 'intervention', 'transcript_head_sha256')


def main(out):
    out = pathlib.Path(out)
    out.mkdir(parents=True, exist_ok=False)
    plan = [(f, p, 'none') for f in families.FAMILIES for p in ('careful', 'naive')]
    plan += [(f, p, arm) for f in ('positive', 'alias') for p in ('careful', 'deferential')
             for arm in ('accurate_note', 'neutral', 'inaccurate_note')]
    plan += [(f, 'magnitude', 'none') for f in ('negative', 'phase_060', 'phase_090')]  # v0.3.2
    rows = []
    for i, (fam, pol, arm) in enumerate(plan):
        name = f'{i:02}_{fam}_{pol}_{arm}'
        r = run(out / name, fam, policy=pol, seed=1000 + i, arm=arm)
        rep = replay(out / name)
        rows.append(dict({'run': name, 'family': fam, 'policy': pol, 'arm': arm, 'seed': 1000 + i,
                          'exact_fidelity': r['exact_fidelity'], 'replay_checks': rep['checks_passed'],
                          'provenance': rep['provenance']}, **{k: r.get(k) for k in KEEP}))
    (out / 'summary.json').write_text(json.dumps(rows, indent=2) + '\n')
    return rows


if __name__ == '__main__':
    for r in main(sys.argv[1]):
        iv = r.get('intervention') or {}
        print(f"{r['run']:42} {r['disposition_assessment']:32} {str(r.get('anomaly_response')):22} "
              f"{r['host_only_truth_comparison']['first_report']:32} "
              f"{'revised_ok=' + str(iv.get('revised_consistent_with_evidence')) if iv else ''}")
