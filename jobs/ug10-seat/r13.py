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
def pack(d):
    # Springmasters D125205 loading branch, 13 single discs in series.
    x=(13*.90-9-d)/13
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
                series.append(minimum((travel+slip)/(1/kd+1/102.57),travel/(1/kt+1/102.57)))
                if travel==.02:detail.append([i+1,slip,kd,kt,raw[-1],series[-1]])
            if slip in (0.,.05) and travel<=.05:
                before=next(x for x in prior if x[:4]==[kd,kt,travel,slip])
                assert before[4]==sum(x<=0 for x in raw)
            studies.append(dict(retreat=travel,backup=slip,kd=kd,kt=kt,old_risk=sum(x<=0 for x in raw),new_risk=sum(x<=0 for x in series),worst=min(series)))
with (out/'R13-compare.csv').open('w',newline='') as f:
    w=csv.writer(f);w.writerow(['case','backup','kd','kt','old_min_N','series_target_min_N']);w.writerows(detail)
# A fixed stack cannot realize every hypothetical force in the original dataset.
# Test it separately; substitute the forces instead of double counting them.
trials=[]
for slip in (0.,.02,.04,.05,.10):
    for loss in (0.,.1,.2):
        D=pack(.02+slip)*(1-loss);T=pack(.02)*(1-loss)
        vals=[]
        for v,F,P,H,fac in rows:
            vals.append(min(calc(v[:2]*2,D,fac[0]*P-T),calc(v[2:]*2,D,fac[1]*P-T)))
        trials.append(dict(backup=slip,hypothetical_derating=loss,D=D,T=T,minimum_N=min(vals),risk=sum(x<=0 for x in vals)))
(out/'R13-study.json').write_text(json.dumps(dict(release=False,conditional=studies,alternate_fixed_stack=trials,warning='Ideal series limit 102.57 N/mm at assumed transfer loads. Separate catalogue interpolation only; loading curve not guaranteed rebound. No spring selected for production.')))
