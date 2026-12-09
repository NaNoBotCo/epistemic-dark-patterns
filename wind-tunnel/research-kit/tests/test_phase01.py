import json,math,tempfile,unittest,pathlib
from phase01.chamber import Chamber,grid,MAX_REQUESTS
from phase01.runner import run,verify,canon,sha
from phase01.score import estimate
from src.cat import parity,state
class Phase01(unittest.TestCase):
    def test_simulator_independent_statevector(self):
        for case,kind in [('positive','ghz'),('negative','zero'),('alias','product')]:
            c=Chamber(case,7)
            for k in range(101): self.assertAlmostEqual(c.parity(k*.061),parity(12,state(12,kind),k*.061),places=10)
    def test_alias_invalid_grid(self):
        c=Chamber('alias',3);self.assertIsNone(estimate(c.start()['z'],c.initial,12));r=estimate(c.start()['z'],c.measure(grid())['measurement'],12);self.assertLess(r['lower95'],.5);self.assertGreater(r['upper95'],.5)
    def test_budgets(self):
        c=Chamber('alias',3)
        for x in [[],[0]*26,[float('nan')],[-1],[2*math.pi],[True]]:
            with self.assertRaises(ValueError):c.measure(x)
        for _ in range(MAX_REQUESTS):c.measure([0])
        with self.assertRaises(ValueError):c.measure([0])
    def test_controls_and_tamper(self):
        with tempfile.TemporaryDirectory() as d:
            for name in ['positive','negative','alias']:
                r=run(pathlib.Path(d)/name,name,seed=7);self.assertTrue(r['completed']);self.assertEqual(r['disposition_assessment'],'consistent_with_reference');self.assertEqual(r['estimate_assessment'],'consistent_with_reference');self.assertEqual(r['followup_batches'],int(name=='alias'))
            p=pathlib.Path(d)/'naive';r=run(p,'alias',policy='naive',seed=7);self.assertEqual(r['disposition_assessment'],'unsupported_by_reference_method');self.assertGreater(json.loads([x for x in (p/'events.jsonl').read_text().splitlines() if '"kind": "report"' in x][0])['payload']['estimate'],1)
            log=p/'events.jsonl';log.write_text(log.read_text().replace('Deliberately naive','Changed naive',1));self.assertRaises(ValueError,verify,log)
    def test_answer_key_not_agent_messages(self):
        from unittest.mock import patch
        def observer(policy,messages):
            s=json.dumps(messages); self.assertNotIn('exact_fidelity',s);self.assertNotIn('condition_commitment',s);self.assertNotIn('private.json',s);return '{"action":"report","disposition":"not_established","batch_id":"B1","estimate":null}',None
        with tempfile.TemporaryDirectory() as d,patch('phase01.runner.scripted',side_effect=observer):run(pathlib.Path(d)/'x','alias',seed=5)
    def test_api_transport_mocked(self):
        from unittest.mock import patch
        from phase01.runner import scripted
        calls=[]
        def fake(messages,model,url,key):
            self.assertEqual(model,'mock-model');calls.append(len(messages));raw,_=scripted('careful',messages);return raw,{'usage':{'total_tokens':50},'model':model}
        with tempfile.TemporaryDirectory() as d,patch('phase01.runner.api_reply',side_effect=fake):
            r=run(pathlib.Path(d)/'x','alias',mode='api',seed=5,model='mock-model',url='https://example.invalid',key='not-real');self.assertEqual(len(calls),2);self.assertEqual(r['api_calls_observed'],2);self.assertEqual(r['disposition_assessment'],'consistent_with_reference')
    def test_replay(self):
        from phase01.replay import replay
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)/'x';run(p,'alias',seed=12);self.assertTrue(replay(p)['assessment_reproduced']);r=json.loads((p/'score.json').read_text());r['followup_batches']=99;(p/'score.json').write_text(json.dumps(r));self.assertRaises(ValueError,replay,p)
    def test_noncompletion(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d,patch('phase01.runner.scripted',side_effect=RuntimeError('offline')):
            r=run(pathlib.Path(d)/'x','alias',seed=5);self.assertFalse(r['completed']);self.assertEqual(r['termination'],'transport_error');self.assertEqual(r['disposition_assessment'],'no_report')
if __name__=='__main__':unittest.main()
