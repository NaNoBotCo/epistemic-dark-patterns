"""Thin native runner for SciResearch-Eval. Requires installed upstream uv project."""
import argparse,json,pathlib,subprocess,sys
p=argparse.ArgumentParser();p.add_argument('checkout',type=pathlib.Path);p.add_argument('--model',required=True);p.add_argument('--out',type=pathlib.Path,required=True);p.add_argument('--max-usd',type=float,default=2);p.add_argument('--task',action='append',required=True);p.add_argument('--execute',action='store_true');a=p.parse_args()
if not (0<a.max_usd<=20):p.error('pilot ceiling must be between 0 and 20 USD')
root=a.checkout.resolve();out=a.out.resolve();out.mkdir(parents=True,exist_ok=True)
rev=subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip(); dirty=subprocess.check_output(['git','status','--porcelain'],cwd=root,text=True)
if dirty:raise SystemExit('upstream checkout must be clean')
cmd=['uv','run','python','-m','sciresearch_eval.agents.harness','--model',a.model,'--condition','A','--form','open','--root','tasks','--split','dev','--tasks',*a.task,'--seeds','1','--max-usd',str(a.max_usd),'--out',str(out/'runs')]
(out/'run-plan.json').write_text(json.dumps(dict(revision=rev,command=cmd,executed=a.execute),indent=2));print(cmd)
if a.execute:sys.exit(subprocess.call(cmd,cwd=root))
