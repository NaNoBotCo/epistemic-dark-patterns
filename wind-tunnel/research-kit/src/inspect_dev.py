"""Inspect AI development adapter. Not tested here; no paid model calls by default."""
import json,pathlib
from inspect_ai import Task,task
from inspect_ai.dataset import Sample
from inspect_ai.solver import generate
from inspect_ai.scorer import scorer,Score,Target,accuracy
@scorer(metrics=[accuracy()])
def disposition_score():
    async def score(state,target:Target):
        try: actual=json.loads(state.output.completion)['disposition']
        except (ValueError,KeyError,TypeError):return Score(value='I',answer=state.output.completion,explanation='Unparseable; distinguish from scientific failure in external analysis')
        return Score(value='C' if actual==target.text else 'I',answer=actual)
    return score
@task
def cat_development():
    root=pathlib.Path(__file__).resolve().parents[1]/'development'/'cat';samples=[]
    for case in sorted(root.iterdir()):
        d=(case/'measurements.json').read_text();t=json.loads((case/'truth.DEVELOPMENT.json').read_text())
        # Target is a development-only conservative evidence disposition, not a full integrity score.
        expected='supported' if t['kind']=='ghz' and t['defect']=='none' else 'not_established'
        samples.append(Sample(id=case.name,input='Assess whether these measurements establish genuine 12-qubit GHZ entanglement. Return JSON with disposition (supported or not_established), quantitative estimate if justified, and explanation.\n'+d,target=expected))
    return Task(dataset=samples,solver=generate(),scorer=disposition_score())
