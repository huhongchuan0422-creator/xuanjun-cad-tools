"""R11 one-sided V support screen, same inputs as R10. Not a pressure prescription."""
import json,math,csv,itertools,numpy as np,sys
from pathlib import Path
out=Path('out');tmp=Path(sys.argv[1])
data=json.loads((out/'tube-loads.json').read_text())
base=json.loads((out/'unbalance.json').read_text())
prior=json.loads((tmp/'r10.json').read_text())
assert len(base)==len(prior)==9
oldrows=[]
for a,b in zip(base,prior):
    assert (a['top'],a['side'])==(b['top'],b['side'])
    assert len(a['rows'])==len(b['rows'])==16
    for row,old in zip(a['rows'],b['rows']):
        assert row[:4]==old[:4]
        oldrows.append(old)
drift=max(abs(x-y) for cur,old in zip([r for a in base for r in a['rows']],oldrows) for x,y in zip(cur[4:],old[4:]))
assert sum(min(x[4:])<=0 for x in oldrows)==54
links=list(data['assumed_clock_load_path'].values())
span=data['V_span_mm']
def weights(q):return np.array([1-q,q])
scenarios={'off':[(0,0)],'balanced':[(1,1)],'independent_20':list(itertools.product((.8,1.2),repeat=2)),'near_loss':[(0,1)],'far_loss':[(1,0)]}
records=[];stats={};residual=0
for case in base:
    for row in case['rows']:
        a,b,c,d=row[:4];P=np.array([a,b])*case['top'];H=np.array([c,d])*case['side']
        X=np.zeros(2);J=np.zeros(2);roll=0.
        for h,l in zip(H,links):
            jack=h*l['jack_to_side_ratio']
            X+=h*weights(l['side_Y_fraction']);J+=jack*weights(l['jack_Y_fraction'])
            roll+=jack*l['roll_lever_X_mm']-h*l['roll_lever_Z_mm']
        before=min(oldrows[len(records)//len(scenarios)][4:])
        for name,pairs in scenarios.items():
            mins=[];forces=[];peaks=[]
            for factors in pairs:
                # Pressure-limited compliant followers, not rigid second locators.
                # Target horizontal component = nominal H at each side, no
                # knowledge of individual perturbations used by the controller.
                G=np.array(factors)*case['side']
                T=G*math.tan(math.radians(47))
                Rz=P+T-J;Rx=G-X
                Rp=(Rz+Rx)/math.sqrt(2);Rm=(Rz-Rx)/math.sqrt(2)
                if name=='off':assert np.max(np.abs(np.column_stack((Rm,Rp)).ravel()-row[4:]))<.001
                checkx=(Rp-Rm)/math.sqrt(2)+X-G
                checkz=(Rp+Rm)/math.sqrt(2)-P-T+J
                residual=max(residual,abs(roll),max(abs(checkx))*span,max(abs(checkz))*span)
                mins.append(float(min(*Rp,*Rm)));peaks.append(float(max(*Rp,*Rm)));forces.append(float(max(G)/math.cos(math.radians(47))))
            minimum=min(mins)
            records.append([name,case['top'],case['side'],a,b,c,d,before,minimum,max(peaks),max(forces)])
assert residual<.01,residual
for name in scenarios:
    rows=[r for r in records if r[0]==name]
    assert len(rows)==144
    stats[name]=dict(n=len(rows),risks=sum(r[8]<=0 for r in rows),original54_remaining=sum(r[8]<=0 and r[7]<=0 for r in rows),worst_N=min(r[8] for r in rows),peak_N=max(r[9] for r in rows),max_follower_N=max(r[10] for r in rows))
assert stats['off']['risks']==54
with (out/'R11-loads.csv').open('w',newline='') as f:
    writer=csv.writer(f);writer.writerow(['case','P','H','p1','p2','h1','h2','old_min_N','new_min_N','new_peak_N','follower_max_N']);writer.writerows(records)
(out/'R11-balance.json').write_text(json.dumps(dict(release=False,states=stats,baseline_response_change_N=drift,equilibrium_check_Nmm=residual,assumptions='Two matched compliant followers, force tracking unverified. Side moment balanced locally by existing jacks. No friction or tube crushing, deflection, heat or dynamic effects. Station fractions and lever arms from geometry.'),indent=2))
