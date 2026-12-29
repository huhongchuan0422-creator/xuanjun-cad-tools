"""Conditional holding study, not a validated safety function."""
import math, csv, json, sys, itertools
from pathlib import Path
out=Path('out')
prior=list(csv.DictReader((Path(sys.argv[1])/'r11-loads.csv').open()))
ref=json.loads((out/'tube-loads.json').read_text())
raw=json.loads((out/'unbalance.json').read_text())
ang=math.radians(47);c=math.cos(ang);s=math.sin(ang)
links=list(ref['assumed_clock_load_path'].values())
old={name:[r for r in prior if r['case']==name] for name in ['near_loss','far_loss']}
rows=[]
for group in raw:
    P,H=group['top'],group['side']
    for row in group['rows']:
        a,b,d,e=row[:4]
        pp=[P*a,P*b]
        loads=[]
        for i in [0,1]:
            lateral=up=0.
            for h,lk in zip([H*d,H*e],links):
                lateral+=h*(lk['side_Y_fraction'] if i else 1-lk['side_Y_fraction'])
                up+=h*lk['jack_to_side_ratio']*(lk['jack_Y_fraction'] if i else 1-lk['jack_Y_fraction'])
            loads.append((lateral,up))
        def reactions(force,top=True):
            result=[]
            for i,(X,J) in enumerate(loads):
                h=force[i]*c-X
                v=(pp[i]*top if top else 0)+force[i]*s-J
                result.extend([(v+h)/math.sqrt(2),(v-h)/math.sqrt(2)])
            return result
        floor=[max(0,(X+J-pp[i])/(s+c),(J-X-pp[i])/(s-c)) for i,(X,J) in enumerate(loads)]
        entry=dict(id=len(rows)+1,P=P,H=H,multipliers=row[:4],threshold_N=floor,reference_N=H/c)
        for i,k in enumerate(old):
            before=old[k][len(rows)]
            assert list(map(float,[before[t] for t in ['P','H','p1','p2','h1','h2']]))==[P,H,a,b,d,e]
            f=[H/c,H/c];f[i]=0.
            mn=min(reactions(f));assert abs(mn-float(before['new_min_N']))<1e-4
            entry[k]=mn
        entry['states']={}
        for ratio in [0,.6,.7,.75,.8,.85,.9,1.]:
            F=ratio*H/c
            entry['states'][str(ratio)]=[min(reactions([F,.8*H/c])),min(reactions([.8*H/c,F])),min(reactions([F,F])),min(reactions([F,F],False))]
        entry['gap_cases']=[]
        for transfer,stiffness,retreat in itertools.product([.8,1.],[100,500,1000,5000],[0,.005,.01,.02,.05,.1,.2]):
            # independent mechanical preload at handover; conditional on full engagement
            f=max(0.,transfer*H/c-stiffness*retreat)
            entry['gap_cases'].append((transfer,stiffness,retreat,f,min(reactions([f,f]))))
        entry['retained']={}
        for fraction in [0,.5,.65,.7,.75,.8,.85,.9,1.]:
            entry['retained'][str(fraction)]=min(reactions([.8*H/c]*2,fraction))
        entry['system']=[]
        for kd,kt in itertools.product([100.,500.,1000.,5000.],repeat=2):
            for reserve in [0.,.005,.02,.05]:
                # Pins alone take up clearance; diagonal hard stop initially bearing.
                # Closure stiffness includes head and workpiece. Not a spring rating.
                for stop_loss in (0.,.05):
                    axial=max(0,.8*H/c-kd*(reserve+stop_loss))
                    vmin=[]
                    for i,(X,J) in enumerate(loads):
                        z=max(0.,pp[i]-kt*reserve)+axial*s-J
                        vmin.append((z-abs(axial*c-X))/math.sqrt(2))
                    entry['system'].append([kd,kt,reserve,stop_loss,min(vmin)])
        rows.append(entry)
assert len(rows)==144 and [sum(r[k]<=0 for r in rows) for k in old]==[44,46]
result=dict(release=False,assumptions='Unverified static sensitivity only. Both V lands engaged, previous side loads, top clamps maintained unless stated, no transient inertia. Retention ratios are hypotheses, not achieved force. Neither pin rating nor load transfer measured.',thresholds=[],states={},gap_sensitivity=[])
for i in [0,1]:
    r=max(rows,key=lambda r:r['threshold_N'][i]/r['reference_N'])
    result['thresholds'].append(dict(end=['near','far'][i],limiting_case=r['id'],ratio_for_zero_contact=r['threshold_N'][i]/r['reference_N'],peak_threshold_N=max(r['threshold_N'][i] for r in rows),worst_force_drop_N_at_low_supply=min(.8*r['reference_N']-r['threshold_N'][i] for r in rows)))
for k in rows[0]['states']:
    arr=[r['states'][k] for r in rows]
    result['states'][k]={label:dict(at_risk=sum(v[i]<=0 for v in arr),minimum_N=min(v[i] for v in arr)) for i,label in enumerate(['near','far','both','both_plus_top_loss'])}
for i in range(len(rows[0]['gap_cases'])):
    g=[r['gap_cases'][i] for r in rows]
    result['gap_sensitivity'].append([*g[0][:3],sum(v[4]<=0 for v in g),min(v[4] for v in g)])
result['top_retention_with_diags_80']={}
for key in rows[0]['retained']:
    mins=[r['retained'][key] for r in rows]
    result['top_retention_with_diags_80'][key]=[sum(v<=0 for v in mins),min(mins)]
result['shared_loss_stiffness']=[]
for j in range(len(rows[0]['system'])):
    cases=[r['system'][j] for r in rows]
    result['shared_loss_stiffness'].append([*cases[0][:4],sum(v[4]<=0 for v in cases),min(v[4] for v in cases)])
result['taper_note']='Seated taper, no nominal lost motion, nonzero adverse backoff sampled explicitly. Screw loss adds 0.05 mm at diagonal. No validated stiffness or preload.'
result['pin_screen']={}
for name,D,thickness,span,force in [('diag',4.,6.85,15.15,1.2*200/c),('top',6.4,6.,27.,600.)]:
    result['pin_screen'][name]=dict(assumed_static_N=force,ideal_double_shear_MPa=force/(2*math.pi*D**2/4),ear_bearing_MPa=force/(2*thickness*D),point_bend_MPa=(force*span/4)/(math.pi*D**3/32))
with (out/'R12-holding.csv').open('w',newline='') as f:
    w=csv.writer(f);w.writerow(['case','P','H','p1','p2','h1','h2','R11_near','R11_far','near_zero_N','far_zero_N','nominal_N','both_80_min_N','top_lost_80_min_N'])
    for r in rows:w.writerow([r['id'],r['P'],r['H'],*r['multipliers'],r['near_loss'],r['far_loss'],*r['threshold_N'],r['reference_N'],*r['states']['0.8'][2:]])
(out/'R12-holding.json').write_text(json.dumps(result,indent=2))
