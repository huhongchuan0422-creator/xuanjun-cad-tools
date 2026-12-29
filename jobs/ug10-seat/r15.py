"""Compare all 144 R12 force sets. Separate series-stiffness and imposed geometry trials."""
from pathlib import Path
import json,math,itertools,csv
import numpy as np
out=Path('out')
old=list(csv.DictReader((out/'R12-holding.csv').open()))
assert len(old)==144
ang=math.radians(47)
def calc(v,A,B):
    # row contains negative-X, positive-X normal in the two stations
    return min(min(v[0]+A*(math.sin(ang)-math.cos(ang))/math.sqrt(2),v[1]+A*(math.sin(ang)+math.cos(ang))/math.sqrt(2))-B/math.sqrt(2),
        min(v[2]+A*(math.sin(ang)-math.cos(ang))/math.sqrt(2),v[3]+A*(math.sin(ang)+math.cos(ang))/math.sqrt(2))-B/math.sqrt(2))
def pack(d,n=13):
    # Springmasters D125205 loading branch, 13 single discs in series.
    x=.90-9/13-d/n
    assert .06<=x<=.30
    return float(np.interp(x,[.06,.12,.18,.24,.30],[96,176,243,300,350]))
probe=json.loads((out/'cartridge-motion.json').read_text())
assert len(probe)==4
rows=[];baseline=json.loads((out/'unbalance.json').read_text())
for case in baseline:
    for r in case['rows']:
        ref=old[len(rows)]
        assert [float(ref[k]) for k in ('P','H','p1','p2','h1','h2')]==[case['top'],case['side'],*r[:4]]
        A=.8*float(ref['nominal_N'])
        assert abs(calc(r[4:],A,0.)-float(ref['both_80_min_N']))<.001
        rows.append((r[4:],A,case['top'],case['side'],r[:4]))
studies=[];detail=[]
prior=json.loads((out/'R12-holding.json').read_text())['shared_loss_stiffness']
for travel in (.02,.05,.1):
    for slip in (0.,.02,.04,.05,.1):
        for kd,kt in itertools.product([100,500,1000,5000],repeat=2):
            raw=[];series=[]
            for i,(v,F,P,H,factors) in enumerate(rows):
                # Allow loss of contact but never model a tensile clamp.
                def minimum(D,T):
                    return min(calc(v[:2]*2,max(0.,F-D),min(factors[0]*P,T)),calc(v[2:]*2,max(0.,F-D),min(factors[1]*P,T)))
                raw.append(minimum(kd*(travel+slip),kt*travel))
                # Stiffness target is not the catalogue spring certification.
                series.append(minimum((travel+slip)/(1/kd+1/(102.57*13/48)),travel/(1/kt+1/(102.57*13/16))))
                if travel==.02:detail.append([i+1,slip,kd,kt,raw[-1],series[-1]])
            if slip in (0.,.05) and travel<=.05:
                before=next(x for x in prior if x[:4]==[kd,kt,travel,slip])
                assert before[4]==sum(x<=0 for x in raw)
            studies.append(dict(retreat=travel,backup=slip,kd=kd,kt=kt,old_risk=sum(x<=0 for x in raw),new_risk=sum(x<=0 for x in series),worst=min(series)))
import sys
with (Path(sys.argv[1])/'original.csv').open() as source:
    before=list(csv.reader(source))[1:]
assert len(before)==len(detail)
pairs=[]
for ref,updated in zip(before,detail):
    ref=list(map(float,ref))
    assert ref[:4]==updated[:4] and abs(ref[4]-updated[4])<1e-6
    if ref[1]==.1:
        pairs.append([*updated[:4],ref[-1],updated[-1]])
assert len(pairs)==2304 and sum(v[-2]<=0 for v in pairs)==24
with (out/'paired.csv').open('w',newline='') as fp:
    wr=csv.writer(fp);wr.writerow(['case','backup','kd','kt','R13_N','R15_N']);wr.writerows(pairs)
sensitivity=[]
for factor in [1,1.1,1.2,1.3,1.4,1.5]:
    values=[]
    for v,F,P,H,fac in rows:
        values.append(calc(v,max(0,F-.12/(1/5000+1/(102.57*13/48*factor))),.02/(1/5000+1/(102.57*13/16*factor))))
    sensitivity.append([factor,min(values),sum(x<=0 for x in values)])
(out/'sensitivity15.json').write_text(json.dumps(dict(r13_failed_ids=sorted(set(x[0] for x in pairs if x[-2]<=0)),risks=sum(x[-1]<=0 for x in pairs),min_N=min(x[-1] for x in pairs),stiffness_factors=sensitivity,stop_forces_loading_curve=[pack(.4,n) for n in (16,48)],loaded_stack_N=pack(0),release=False)))
with (out/'R15-compare.csv').open('w',newline='') as f:
    w=csv.writer(f);w.writerow(['case','backup','kd','kt','old_min_N','series_target_min_N']);w.writerows(detail)
# A fixed stack cannot realize every hypothetical force in the original dataset.
# Test it separately; substitute the forces instead of double counting them.
trials=[]
for slip in (0.,.02,.04,.05,.10):
    for loss in (0.,.1,.2):
        D=pack(.02+slip,48)*(1-loss);T=pack(.02,16)*(1-loss)
        vals=[]
        for v,F,P,H,fac in rows:
            vals.append(min(calc(v[:2]*2,D,fac[0]*P-T),calc(v[2:]*2,D,fac[1]*P-T)))
        trials.append(dict(backup=slip,hypothetical_derating=loss,D=D,T=T,minimum_N=min(vals),risk=sum(x<=0 for x in vals)))
(out/'R15-study.json').write_text(json.dumps(dict(release=False,conditional=studies,alternate_fixed_stack=trials,warning='Conditional series model; diagonal 27.78 and top 83.34 N/mm at assumed transfer loads. Separate catalogue interpolation only; loading curve not guaranteed rebound. No spring selected for production.')))

# Residual load still held by the retaining shoulder after unloading.
# Thin tube, shock and cap-thread capacities require independent acceptance.
hardware={}
for key,n in [('top',16),('diag',48)]:
    h=n*9/13
    pressure=pack(.4,n)
    hardware[key]=dict(discs=n,free_mm=n*.9,installed_mm=h,solid_height_ideal_mm=n*.50,
        average_stop_MPa_loading_proxy=pressure/(math.pi*(6.8**2-3.4**2)),
        at_stop_loading_proxy_N=pressure,retained_deflection_mm=n*.90-h-.4,
        minimum_ideal_stack_clearance_mm=h-.12-n*.50,
        release=False)
(out/'captured.json').write_text(json.dumps(hardware,indent=2))

# Independent R14 replay and all R15 comparisons, including adverse excessive slip.
tmp=Path(sys.argv[1])
original=json.loads((tmp/'factor14.json').read_text())
assert baseline==json.loads((tmp/'inputs14.json').read_text())
def normals(row,nd,nt,kd,kt,fd,ft,retreat,backup,ratio=.8):
    v,F,P,H,fac=row
    ddrop=(retreat+backup)/(1/kd+nd/(102.57*13*fd))
    tdrop=retreat/(1/kt+nt/(102.57*13*ft))
    A=max(0.,ratio*H/math.cos(ang)-ddrop)
    return [v[2*j+side]+A*math.sin(ang+(-1 if side==0 else 1)*math.pi/4)-min(tdrop,P*fac[j])/math.sqrt(2) for j in range(2) for side in range(2)]
grid=[100,500,1000,5000]
previous=[min(normals(row,30,13,5000,5000,1.4,1.4,.02,.10)) for row in rows]
assert abs(min(previous)-original['stiffness_factors'][4][1])<1.e-6
assert [j+1 for j,x in enumerate(previous) if x<=0]==[34,42]
report=[];paired=[]
for fd,ft in [(1.,1.),(1.4,1.),(1.,1.4),(1.4,1.4),(1.5,1.5),(1.6,1.6)]:
    for travel,slip in itertools.product([.02,.05,.10],[0.,.02,.04,.05,.1]):
        vals=[];prior=[];idx=[]
        for kd,kt in itertools.product(grid,repeat=2):
            for i,row in enumerate(rows,1):
                before=min(normals(row,30,13,kd,kt,fd,ft,travel,slip))
                after=min(normals(row,48,16,kd,kt,fd,ft,travel,slip))
                vals.append(after);prior.append(before);idx.append([i,kd,kt])
                if (fd,ft,travel,slip)==(1.4,1.4,.02,.1):
                    paired.append([i,kd,kt,before,after])
        report.append(dict(fd=fd,ft=ft,travel=travel,backup=slip,rows=len(vals),R14_nonpositive=sum(v<=0 for v in prior),R15_nonpositive=sum(v<=0 for v in vals),worst=idx[vals.index(min(vals))],minimum_N=min(vals)))
assert len(paired)==2304
assert sum(e['R14_nonpositive'] for e in report if e['fd']==e['ft']==1.)==158
with (out/'R15-140.csv').open('w',newline='') as f:
    w=csv.writer(f);w.writerow(['input','frame_diag','frame_top','R14_min_N','R15_min_N']);w.writerows(paired)
extra={}
for ratio in [.75,.775,.78,.79,.795,.80,.81]:
    x=[min(normals(row,48,16,5000,5000,1.4,1.4,.02,.10,ratio)) for row in rows]
    extra[ratio]=dict(fail=sum(v<=0 for v in x),min_N=min(x))
(out/'R15-audit.json').write_text(json.dumps(dict(release=False,comparison=report,transfer=extra,critical=[p for p in paired if p[0] in (34,42) and p[1]==p[2]==5000]),indent=2))
