"""Local coupon sensitivity only; no machine settings or material qualification."""
import sys,json,csv,itertools
from pathlib import Path
import numpy as np
from xtopen.prt import extract_prt
import xtopen as xt
tmp,out=map(Path,sys.argv[1:])
r=json.loads((out/'regions.json').read_text())
inventory={}
for tag,path in [('part',tmp/'2.prt'),('tube',tmp/'tube.prt'),('seat',Path('inputs/seat.prt'))]:
    a=extract_prt(path.read_bytes());names=set();errors=[];densities=set()
    for s in a.streams:
        try:
            m=xt.extract_brep(xt.parse_xb(s.raw_xb))
            for attr in m.attributes:
                if any(key in attr.name.upper() for key in ['MATERIAL','STRENGTH','WELD','TEMP','DENSITY','YIELD','MODULUS','FORCE','LOAD']):
                    names.add(attr.name)
                    if 'DENSITY' in attr.name:densities.add(str(attr.values)[:60])
        except Exception:errors.append(s.index)
    inventory[tag]=dict(records=len(a.streams),keys=sorted(names),density_fields=sorted(densities)[:10],unparsed=errors)
(out/'physics-inputs.json').write_text(json.dumps(inventory))
# One-dimensional beam fibres. Plane sections, small strains; elastic-perfectly
# plastic, constant properties. Idealized temperature gradient; cooling followed
# by unclamping. Re-equilibrate both axial force and moment at each increment.
def section(t,peak,gradient,restraint,n=48,steps=30):
    E=200000.;sy=250.;alpha=12e-6
    z=((np.arange(n)+.5)/n-.5)*t
    B=np.stack([np.ones(n),z],axis=1)
    temp=peak*(1-gradient*(.5-z/t))
    plastic=np.zeros(n);u=np.zeros(2);K=E*B.T@B/n
    high=np.zeros(2)
    def balance(thermal,hold):
        nonlocal plastic,u
        for _ in range(100):
            trial=E*(B@u-plastic-thermal)
            sigma=np.clip(trial,-sy,sy)
            residual=B.T@sigma/n+hold*K@u
            if np.max(abs(residual))<1e-7:break
            free=abs(trial)<sy
            jac=E*B[free].T@B[free]/n+hold*K
            if free.sum()<2 and hold==0:jac=K
            u-=np.linalg.solve(jac,residual)
        else:raise ValueError('equilibrium')
        plastic=B@u-thermal-sigma/E
        return abs(hold*K@u)*t
    for a in np.r_[np.linspace(0,1,steps+1),np.linspace(1,0,steps+1)[1:]]:
        high=np.maximum(high,balance(alpha*temp*a,restraint))
    held=u.copy()
    for h in np.linspace(restraint,0,21)[1:]:balance(0,h)
    return np.r_[u,held,high]
cases=[];summ=[]
for t,peak,gradient,hold in itertools.product([1.,1.2,2.],[150.,300.,450.],[0.,.6],[.25,4.]):
    v=section(t,peak,gradient,hold)
    cases.append((t,peak,gradient,hold,v))
    if gradient==0:assert abs(v[1])<1e-8
assert np.max(abs(section(1.,10.,.5,1.)[:2]))<1e-7
test=section(1.2,300.,.6,4.);fine=section(1.2,300.,.6,4.,96,60)
assert np.max(abs(fine[:2]-test[:2]))<.00005
rows=[]
for tag in ('part','tube','seat'):
    d=np.load(tmp/(tag+'-JT.npz'));x=d['xyz'];tri=d['tri'];owner=d['owner']
    for zone in r['parts'][tag]['groups']:
        xyz=x[np.unique(tri[np.isin(owner,zone['pieces'])])]
        axis=np.linalg.svd(xyz-xyz.mean(0),full_matrices=False)[2][0]
        L=float(np.ptp(xyz@axis));station='staged' if zone['id'] in ('S05','S08','S14') else tag
        for t,peak,grad,hold,v in cases:
            eps,k,eh,kh,f,m=v
            rows.append([station,zone['id'],L,t,peak,grad,hold,eps*L,k*L*180/np.pi,k*L*L/8,eh*L,kh*L*L/8,f,m])
assert len(rows)==40*len(cases)
with (out/'thermal.csv').open('w',newline='') as f:
    w=csv.writer(f);w.writerow(['station','candidate','length_mm','assumed_thickness_mm','assumed_peak_rise_K','through_depth_drop_fraction','spring_ratio','released_delta_L_mm','released_rotation_deg','released_mid_sag_mm','held_delta_L_mm','held_mid_sag_mm','peak_reaction_N_per_mm_width','peak_moment_Nmm_per_mm_width']);w.writerows(rows)
for k in ['part','tube','seat','staged']:
    items=[row for row in rows if row[0]==k]
    worst=max(items,key=lambda row:abs(row[9]))
    summ.append(dict(station=k,count=len(items),longest_mm=max(row[2] for row in items),max_abs_local_sag_mm=abs(worst[9]),max_abs_delta_length_mm=max(abs(row[7]) for row in items),sag_case=worst[:7]))
(out/'thermal.json').write_text(json.dumps(dict(release=False,scope='Synthetic local strips only. Neither temperature field nor distortion of the welded assembly is known. No WPS, heat input, grade or real boundary conditions inferred.',assumed_E_MPa=200000,assumed_yield_MPa=250,assumed_alpha_K=12e-6,convergence_abs_error=abs(fine-test).tolist(),stations=summ),indent=2))
