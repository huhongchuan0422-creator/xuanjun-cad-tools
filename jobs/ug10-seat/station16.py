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
def reactions(case,kd=5000,kt=5000,fd=1.4,ft=1.4,r=.79,z=.02,g=.10,gamma=90.):
    X,J,P,H=case
    D=max(0.,r*H/C-(z+g)/(1/kd+48/(102.57*13*fd)))
    t=z/(1/kt+16/(102.57*13*ft))
    beta=math.radians(gamma/2)
    return [((max(0,P[i]-t)+D*S-J[i])/math.sin(beta)+sign*(D*C-X[i])/math.cos(beta))/2 for i in (0,1) for sign in (-1,1)]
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

if not (out/'tube-loads.json').exists():raise SystemExit(0)
data=json.loads((out/'tube-loads.json').read_text())
y0,y1=[data['stations'][s]['axis_y_mm'] for s in ('Near','Far')]
assert abs(y0-252)<1e-4 and abs(y1-515)<1e-4
actual=balance(y0,y1,data)
opening=data['stations']['Near']['V_included_deg']
assert abs(opening-84)<1e-4
# Verify the alternative computation against measured V-face normal projections.
for j,(case,row) in enumerate(zip(actual,loads)):
    X,J,P,H=case
    for i,name in enumerate(('Near','Far')):
        nx,nz=data['stations'][name]['land_normal_xz'][0]
        assert abs(nx-math.cos(math.radians(42)))<1e-6 and abs(nz-math.sin(math.radians(42)))<1e-6
        assert min(P)>0
def run(series,**kwargs):
    if "gamma" not in kwargs:kwargs["gamma"]=90. if series is prior else opening
    return [min(reactions(row,**kwargs)) for row in series]
result=[];comparisons=[];details=[]
for fd,ft in [(1.,1.),(1.4,1.),(1.,1.4),(1.4,1.4),(1.5,1.5),(1.6,1.6)]:
    for z,g in itertools.product([.02,.05,.10],[0.,.02,.04,.05,.1]):
        va=[];vb=[]
        for kd,kt in itertools.product([100,500,1000,5000],repeat=2):
            settings=dict(kd=kd,kt=kt,fd=fd,ft=ft,z=z,g=g)
            v1=run(prior,**settings);v2=run(actual,**settings)
            va+=v1;vb+=v2
            if (fd,ft,z,g)==(1.4,1.4,.02,.1):
                for n,(a,b) in enumerate(zip(v1,v2),1):
                    comparisons.append([n,*loads[n-1],kd,kt,a,b])
                    if kd==kt==5000 and (n in (34,42) or b==min(v2)):details.append([n,a,b])
        result.append(dict(fd=fd,ft=ft,z=z,g=g,rows=len(va),old=sum(x<=0 for x in va),new=sum(x<=0 for x in vb),min_old=min(va),min_new=min(vb)))
assert len(comparisons)==2304 and {e[0] for e in comparisons if e[-2]<=0}=={34,42}
with (out/'R16-compare.csv').open('w',newline='') as f:
    w=csv.writer(f);w.writerow(['case','P','H','p1','p2','h1','h2','kd','kt','old_N','new_N']);w.writerows(comparisons)
sweep=[]
for ratio in [.0,.7,.73,.75,.76,.765,.77,.775,.78,.79,.8,.81]:
    a=run(actual,r=ratio);sweep.append([ratio,min(a),sum(x<=0 for x in a)])
# delta drop back to a per-station axial retention ratio. Response is
# monotonic in both forces because the axis is above 45 degrees.
side_loss=[]
for fn,ff,top in [(0,.79,1),(.79,0,1),(.79,.79,0),(.79,.79,.9),(.79,.79,1)]:
    vals=[]
    for X,J,P,H in actual:
        normal=[]
        for i,mult in enumerate([fn,ff]):
            D=max(0,mult*H/C-.12/(1/5000+48/(102.57*13*1.4)))
            T=max(0,P[i]*top-.02/(1/5000+16/(102.57*13*1.4)))
            normal.append(((T+D*S-J[i])/math.sin(math.radians(opening/2))-abs(D*C-X[i])/math.cos(math.radians(opening/2)))/2)
        vals.append(min(normal))
    side_loss.append([fn,ff,top,min(vals),sum(v<=0 for v in vals)])
# Perturb each effective support line by up to 1 mm, not the bracket axes.
errors=[]
for a,b in itertools.product([-1.,0.,1.],repeat=2):
    x=run(balance(y0+a,y1+b,data))
    errors.append([a,b,min(x),sum(v<=0 for v in x)])
(out/'R16.json').write_text(json.dumps(dict(release=False,Y=[y0,y1],critical=details,grid=result,force_sensitivity=sweep,loss=side_loss,station_tolerance=errors,limits='Conditional 79 percent initial transfer. Not proof of actual preload, stiffness, service stroke or strength.'),indent=2))

# A paired comparison without reliance on a controller clamping harder.
aggregate=[]
for label,case_set in [('R15',prior),('R16',actual)]:
    for ratio in (.79,.8):
        vals=run(case_set,r=ratio)
        aggregate.append(dict(version=label,ratio=ratio,critical_ids=[i+1 for i,v in enumerate(vals) if v<=0],minimum=min(vals)))
(out/'retention16.json').write_text(json.dumps(aggregate))

ranges=[]
for gamma,z in itertools.product((90.,88.,86.,84.,82.,80.),(.02,.05,.1)):
    r=[reactions(case,gamma=gamma,z=z) for case in actual]
    ranges.append(dict(opening=gamma,retreat=z,minimum=min(map(min,r)),peak=max(map(max,r)),risk=sum(min(v)<=0 for v in r)))
(out/'angle16.json').write_text(json.dumps(ranges))
