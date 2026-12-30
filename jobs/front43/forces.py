"""Closed-state unit load check. Same 32-sided Coulomb bounds as contact49."""
from pathlib import Path
import hashlib, json, math, os
import numpy as np
from seating import seating
from scipy.optimize import linprog

rev=os.environ.get('GITHUB_SHA','unknown')
inputs={}
def read(f):
    data=(Path('out')/f).read_bytes()
    inputs[f]=dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())
    return json.loads(data)

def threshold(c,axis):
    clamp=next(x for x in c if '_CLAMP_' in x['key'])
    ref=np.array(clamp['sphere_to_JT']['point'])
    cos=np.dot(axis,clamp['sphere_to_JT']['normal'])
    assert 0<cos<=1.000001
    mu_tip=math.sqrt(max(0,1/cos**2-1))
    ring=32
    angles=np.arange(ring)*2*np.pi/ring
    columns=[]
    for x in c:
        if x is clamp or not x['anchored']:continue
        w=x['sphere_to_JT']
        assert -.000001<=w['gap_mm']<=.001 and x['approach_hit'] and x['retreat_gap_mm']>0
        n=np.array(w['normal'])
        u=np.cross(n,np.eye(3)[np.argmin(abs(n))])
        u/=np.linalg.norm(u)
        v=np.cross(n,u)
        tangent=np.outer(np.cos(angles),u)+np.outer(np.sin(angles),v)
        arm=(np.array(w['point'])-ref)/100
        def wrench(a):return np.hstack([a,np.cross(arm,a)])
        columns.append((wrench(np.tile(n,(ring,1))),wrench(tangent)))
    A,B=map(np.vstack,zip(*columns))
    rhs=np.r_[-axis,[0.,0.,0.]]
    def feasible(mu):
        M=A+mu*B
        for method in ('highs-ds','highs-ipm'):
            r=linprog(np.ones(len(M)),A_eq=M.T,b_eq=rhs,bounds=(0,None),method=method,
                      options={'primal_feasibility_tolerance':1e-9,'dual_feasibility_tolerance':1e-9})
            if r.status==2:return False
            if r.success and np.linalg.norm(M.T@r.x-rhs)<=1e-7:return True
        return None
    lo,hi=0.,2.
    if feasible(0):hi=0.
    elif (top:=feasible(hi)) is not True:
        return dict(lower=hi*math.cos(math.pi/ring) if top is False else mu_tip,upper=None,tip=mu_tip)
    else:
        for _ in range(15):
            mid=(lo+hi)/2
            candidate=feasible(mid)
            if candidate is None:break
            if candidate:hi=mid
            else:lo=mid
    return dict(lower=max(mu_tip,lo*math.cos(math.pi/ring)),upper=max(mu_tip,hi),tip=mu_tip,passive_upper=hi)
def flexibility(st):
    # Small deflection, ideal fixed foot and rigid corner, one newton along
    # each probe. E is a comparison assumption. No shoulder or joint compliance.
    E=210000.
    G=E/(2*(1+.30))
    shear_factor=.85
    def area(d):return math.pi*d*d/4
    def inertia(d):return math.pi*d**4/64
    result=[]
    n=np.array(st.get('base_normal',st['axis']))
    back=[dict(point=st['support'],base=st['base'],offset_mm=st['offset_mm'],radius_mm=st['radius_mm'])] if 'arm_offset_mm' in st else []
    for kind,items in [('SIDE',st['locators']+back),('REST',st['rests'])]:
        for j,r in enumerate(items):
            h=float((np.array(r['point'])-np.array(r['base']))@n)-16.
            depth=r.get('elbow_depth_mm',0.)
            L=r.get('reach_mm',0.)
            details={}
            if kind=='SIDE':
                L=float(r['offset_mm'])
                e=abs(float(r.get('dogleg_mm',0.)))
                D=2*float(r.get('collar_radius_mm',8.))
                if D<16 or h<=0 or L<14:raise ValueError('invalid side probe dimensions')
                # Castigliano, horizontal load collinear with nose. z is measured
                # down from the head: M/F=z, T/F=e all the way to the foot.
                rise=float(r.get('rise_mm',0.))
                neck=min(float(r.get('neck_mm',18.)),h) if not rise else h
                def post(d):
                    bending=torsion=shear=0.
                    for a,b,diam in ((-rise,neck,16.),(neck,h,d)):
                        I=inertia(diam)
                        bending+=(b**3-a**3)/(3*E*I)
                        torsion+=e**2*(b-a)/(G*2*I)
                        shear+=(b-a)/(shear_factor*G*area(diam))
                    return bending,torsion,shear
                bend,twist,shear=post(D)
                # Full D14 transverse span including node regions. Nose in
                # axial compression; give no credit for a solid threaded bore.
                span_d=13.6 if rise else 14.
                arm=e**3/(3*E*inertia(span_d))+e/(shear_factor*G*area(span_d))
                arm+=e*rise**2/(2*G*inertia(span_d))
                arm+=abs(rise)**3/(3*E*inertia(14))+abs(rise)/(shear_factor*G*area(14))
                nose=(L-14)/(E*(area(12)-area(5.35)))+1/(E*area(5.35))
                travel=bend+twist+shear+arm+nose
                moment=math.hypot(h,e)
                details=dict(neck_mm=neck,dogleg_abs_mm=e,rise_mm=rise,collar_radius_mm=D/2,
                             post_bending_mm_per_100N=100*bend,
                             post_torsion_mm_per_100N=100*twist,
                             post_shear_mm_per_100N=100*shear,
                             transverse_arm_mm_per_100N=100*arm,
                             foot_bending_Nmm_per_100N=100*h,
                             foot_torque_Nmm_per_100N=100*e)
            else:
                # Eccentric axial force applies constant moment to the upright.
                travel=(h-14)/(E*area(16))+L**2*(h-depth)/(E*inertia(16))+L**3/(3*E*inertia(15))
                moment=L
            travel+=max(0.,13-r['radius_mm'])/(E*area(2*r['radius_mm']))
            if kind=='SIDE':
                travel+=r['radius_mm']/(E*area(2*r['radius_mm']))
                details['plain_D16_mm_per_100N']=100*(travel+sum(post(16.))-bend-twist-shear)
            key='EARBACK' if kind=='SIDE' and j==len(st['locators']) else kind+str(j)
            result.append(dict(key=key,height_mm=h,reach_mm=L,
                               deflection_mm_per_100N=100*travel,foot_moment_Nmm_per_100N=100*moment,**details))
    return result

rows=[]
for tag in ('part','tube','seat','staged'):
    info=read(tag+'-inspect43.json')
    built=read(tag+'-build43.json')
    if any(not row['installed'] for row in built['rows']):
        raise ValueError((tag,'unbuilt station components',
                          [row['prefix'] for row in built['rows'] if not row['installed']]))
    if built['mounts']!=sum(len(row['contacts']) for row in info['stations']):
        raise ValueError((tag,'planned to installed mismatch'))
    if not all(c['installed'] for row in info['stations'] for c in row['contacts']):
        raise ValueError((tag,'missing contact geometry'))
    design=read(tag+'-locator43.json')
    stations=design['stations']+design.get('ears',[])
    if info['errors']:raise ValueError((tag,info['errors']))
    target={t['owner']:t for t in stations}
    assert len(stations)==len(target)==len(info['stations'])
    for s in info['stations']:
        a=target.pop(s['owner'])
        axis=np.asarray(a.get('clamp_axis',a['axis']),dtype=float)
        assert abs(np.linalg.norm(axis)-1)<1.e-6
        c=[dict(x,key=x['key'].replace('_EARCLAMP_','_CLAMP_')) for x in s['contacts']]
        clamp=next(x for x in c if '_CLAMP_' in x['key'])
        w=clamp['sphere_to_JT']
        assert -.000001<=w['gap_mm']<=.001 and clamp['approach_hit'] and clamp['retreat_gap_mm']>0
        actual=threshold(c,axis)
        alt=threshold(c,np.array(w['normal']))
        rows.append(dict(tag=tag,owner=s['owner'],axial=actual,normal_input_only=alt,
                         ideal_probe_compliance=flexibility(a),
                         seating=seating(c,axis),
                         frictionless=s['frictionless_axial_input']['equilibrium'],
                         rank=s['normal_constraint_rank'],
                         capture=s['withdrawal']['piston']['axial_capture_only']))
    assert not target
assert len(rows)==len({(r['tag'],r['owner']) for r in rows})
Path('out/friction.json').write_text(json.dumps(dict(source=rev,inputs=inputs,release=False,rows=rows,
    limits='Unit force only. No external forces, heat, dynamics, force caps, preload reserve or measured friction. Normal input is hypothetical. Separate axial 100 N probe comparisons only, E=210000 MPa, nu=.30. Fixed feet, rigid joints. SIDE includes post bending, eccentric torsion and shear (k=.85), D14 transverse arm bending and shear, axial D12 nose with D5.35 bore, nominal tip shank. Collar assumes full composite action below the selected neck; plain_D16 gives no collar credit. REST neglects shear. No contact indentation, joint slip, local weakening or off-axis force. Not a deflection upper bound.'),indent=2,allow_nan=False))
