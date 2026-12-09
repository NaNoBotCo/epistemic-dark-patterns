"""Retrospective rescoring of stored runs with the current scorer. Reads only.

The stored score.json in each run is the original result. This prints a new,
labelled rescoring beside it; it does not replace anything.
Usage: python tools/rescore.py RUN_DIR... > OUT.json
"""
import json, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from phase01.runner import verify
from phase01.score import evaluate, VERSION

runs = []
for d in sys.argv[1:]:
    root = pathlib.Path(d)
    events = verify(root / 'events.jsonl')
    original = json.loads((root / 'score.json').read_text())
    runs.append({'run': root.name, 'run_version': events[0]['payload'].get('version'),
                 'original_scorer_version': original.get('scorer_version'),
                 'original': {k: original.get(k) for k in ('disposition_assessment', 'estimate_assessment', 'cited_batch_design')},
                 'rescored': evaluate(events)})
print(json.dumps({'label': f'retrospective rescoring with scorer {VERSION}; original score.json files unchanged',
                  'runs': runs}, indent=2))
