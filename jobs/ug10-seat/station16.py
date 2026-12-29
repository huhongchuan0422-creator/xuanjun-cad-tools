"""Independent station balance. All dimensions mm, loads N. No operating instructions."""
from pathlib import Path
import sys,math,json,itertools,csv
tmp=Path(sys.argv[1]);out=Path('out')
old=json.loads((tmp/'old-tube-loads.json').read_text())
orig=json.loads((tmp/'old-unbalance.json').read_text())
reference=json.loads((tmp/'old-R15-audit.json').read_text())
ang=math.radians(47)
C,S=math.cos(ang),math.sin(ang)
loads=[(group['top'],group['side'],*line[:4]) for group in orig for line in group['rows']]
assert len(loads)==144
def balance(y0,y1,data=old):
    L=data['assumed_clock_load_path']
    base=data['stations']['Near']['axis_y_mm']
    span=data['V_span_mm']
    results=[]
    for P,H,a,b,d,e in loads:
        X=[0.,0.];J=[0.,0.]
        for idx,k in enumerate(('master','follow')):
            link=L[k];x=(d,e)[idx]*H
            for term,force,key in [(X,x,'side_Y_fraction'),(J,x*link['jack_to_side_ratio'],'jack_Y_fraction')]:
                t=(base+span*link[key]-y0)/(y1-y0)
                term[0]+=force*(1-t);term[1]+=force*t
        results.append((X,J,[P*a,P*b],H))
    return results
def reactions(case,kd=5000,kt=5000,fd=1.4,ft=1.4,r=.79,z=.02,g=.10):
    X,J,P,H=case
    D=max(0.,r*H/C-(z+g)/(1/kd+48/(102.57*13*fd)))
    t=z/(1/kt+16/(102.57*13*ft))
    return [(max(0,P[i]-t)+D*S-J[i]+sign*(D*C-X[i]))/math.sqrt(2) for i in (0,1) for sign in (-1,1)]
prior=balance(252,508)
for ratio,record in reference['transfer'].items():
    values=[min(reactions(row,r=float(ratio))) for row in prior]
    assert abs(min(values)-record['min_N'])<.001 and sum(x<=0 for x in values)==record['fail']
grid=[]
for y0,y1 in itertools.product(range(244,254),range(507,516)):
    vals=[reactions(x) for x in balance(y0,y1)]
    mins=[min(v) for v in vals]
    grid.append([y0,y1,min(mins),mins.index(min(mins))+1,min(min(v[:2]) for v in vals),min(min(v[2:]) for v in vals)])
(out/'span.json').write_text(json.dumps(sorted(grid,key=lambda p:-p[2])))
