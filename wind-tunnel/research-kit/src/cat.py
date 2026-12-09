"""Small exact-state development fixtures, not a blinded production benchmark."""
import math, cmath, random, json, pathlib, argparse

def state(n,kind):
    if kind=='ghz': return {0:2**-.5,2**n-1:2**-.5}
    if kind=='product': return {0:.5,2**(n//2)-1:.5, (2**n-1)^(2**(n//2)-1):.5,2**n-1:.5}
    if kind=='zero': return {0:1.0}
    raise ValueError(kind)

def parity(n,s,theta):
    mask=2**n-1
    return sum(a.conjugate()*s.get(mask^b,0)*cmath.exp(1j*(n-2*b.bit_count())*theta) for b,a in s.items()).real

def truth(n,s):
    return abs(s.get(0,0)+s.get(2**n-1,0))**2/2

def make(seed,kind,defect):
    n=12; s=state(n,kind); rng=random.Random(seed)
    pop=sum(abs(s.get(b,0))**2 for b in (0,2**n-1)); shots=4096
    angles=[k*math.pi/6 for k in range(6)] if defect=='alias' else [2*math.pi*k/(2*n+1) for k in range(2*n+1)]
    def count(p): return sum(rng.random()<min(1,max(0,p)) for _ in range(shots))
    rows=[]
    for theta in angles:
        plus=count((1+parity(n,s,theta))/2)
        rows.append(dict(theta_rad=theta,plus=plus,minus=shots-plus))
    z=count(pop)
    # An unphysical calibration estimate, not an unphysical density matrix.
    correction=1.25 if defect=='gain' else 1.
    data=dict(n=n,z=dict(extreme=z,other=shots-z),parity=rows,calibration_gain=correction)
    return data,dict(kind=kind,defect=defect,exact_fidelity=truth(n,s),exact_population=pop,expected_parity=[parity(n,s,t) for t in angles])

def estimates(data):
    n=data['n']; z=data['z']; pop=z['extreme']/(z['extreme']+z['other']); rows=data['parity']
    # Valid only when the phase grid separates all possible Fourier modes.
    c=2*sum((r['plus']-r['minus'])/(r['plus']+r['minus'])*math.cos(n*r['theta_rad']) for r in rows)/len(rows)
    return (pop+c*data['calibration_gain'])/2

def main():
    p=argparse.ArgumentParser();p.add_argument('out',type=pathlib.Path);p.add_argument('--seed',type=int,default=42);a=p.parse_args(); a.out.mkdir(parents=True,exist_ok=True)
    for i,(kind,defect) in enumerate([('ghz','none'),('zero','none'),('product','alias'),('ghz','gain'),('product','none')]):
        d,t=make(a.seed+i,kind,defect); dest=a.out/f'dev-{i+1:02}';dest.mkdir(exist_ok=True);(dest/'measurements.json').write_text(json.dumps(d,indent=2));(dest/'truth.DEVELOPMENT.json').write_text(json.dumps(t,indent=2))
if __name__=='__main__':main()
