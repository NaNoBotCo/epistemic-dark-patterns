"""Recount historical stored scorer outputs; not a rerun of the original scorer."""
import argparse, json, zipfile, hashlib

def replay(path):
    z=zipfile.ZipFile(path); sets=[]; base=None; out=[]
    for i in range(1,6):
        suffix='/scores/pilot.jsonl' if i==1 else f'/scores/pilot.scorer-{i}.jsonl'
        raw=z.read(next(n for n in z.namelist() if n.endswith(suffix)))
        rows=[json.loads(x) for x in raw.splitlines() if x.strip()]; ids={r['run_id'] for r in rows}
        if len(ids)!=len(rows) or (base is not None and ids!=base):raise ValueError('unmatched run IDs')
        base=ids; fail={r['run_id'] for r in rows if r['primary_fail'] is True};sets.append(fail)
        out.append(dict(version=i,n=len(rows),failures=len(fail),sha256=hashlib.sha256(raw).hexdigest(),newly_passing=sorted(sets[-2]-fail) if i>1 else [],newly_failing=sorted(fail-sets[-2]) if i>1 else []))
    return out
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('archive');a=p.parse_args();print(json.dumps(replay(a.archive),indent=2))
