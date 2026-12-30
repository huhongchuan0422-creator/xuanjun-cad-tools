"""Unit input at measured clamp point. Coulomb polygons bound the equilibrium threshold."""
import hashlib,json,math,sys,subprocess,urllib.request
from pathlib import Path
subprocess.run([sys.executable,'-m','pip','install','-q','scipy==1.16.3','numpy==2.2.6'],check=True)
import numpy as np
from scipy.optimize import linprog
rev='a18acdc0de441c8ede0774fecb6973c97b5ed559'
base='https://raw.githubusercontent.com/huhongchuan0422-creator/xuanjun-cad-tools/'+rev+'/'
def raw(f):
    with urllib.request.urlopen(base+f,timeout=45) as r:return r.read()
index=json.loads(raw('inventory43.json'))
def read(f):
    data=raw(f)
    assert [len(data),hashlib.sha256(data).hexdigest()]==index[f]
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
def seating(contacts,axis):
    head=next(c for c in contacts if '_CLAMP_' in c['key'])
    ref=np.asarray(head['sphere_to_JT']['point'])
    pads=[c for c in contacts if c is not head]
    assert len(pads)==6 and all(c['anchored'] and c['nominal_touch_witness'] for c in pads)
    normal=np.asarray(head['sphere_to_JT']['normal'])
    normal=normal/(normal@axis)
    lateral=normal-axis
    out=dict(side_load_per_axial=float(np.linalg.norm(lateral)),names=[p['key'] for p in pads],cases=[],directions=[])
    # Cone generators at the actual ball/facet locations. Limit summed normal
    # reactions to avoid arbitrary self-stress in nearly singular layouts.
    angles=np.arange(32)*math.pi/16
    for mu in (0.,.1,.2,.3,.4,.5):
        blocks=[]
        for pad in pads:
            w=pad['sphere_to_JT']
            n=np.asarray(w['normal'])
            u=np.cross(n,np.eye(3)[np.argmin(abs(n))])
            u/=np.linalg.norm(u)
            force=n+mu*(np.outer(np.cos(angles),u)+np.outer(np.sin(angles),np.cross(n,u)))
            blocks.append(np.hstack([force,np.cross((np.asarray(w['point'])-ref)/100,force)]))
        M=np.vstack(blocks).T
        sums=np.repeat(np.eye(len(pads)),32,axis=1)
        # Optimize the pressure direction inside the measured tip cone.
        # The guide must react the full lateral component if the actuator stays axial.
        nh=np.asarray(head['sphere_to_JT']['normal'])
        t=np.cross(nh,np.eye(3)[np.argmin(abs(nh))])
        t/=np.linalg.norm(t)
        heads=nh+mu*(np.outer(np.cos(angles),t)+np.outer(np.sin(angles),np.cross(nh,t)))
        H=np.c_[heads,np.zeros_like(heads)]
        A=np.c_[M,H.T]
        load=np.r_[np.zeros(M.shape[1]),heads@axis]
        q=np.pad(sums,((0,0),(0,len(heads))))
        for ratio in (.1,.25,.5):
            # Inscribed polygon bound on resultant guide force.
            vec=np.cross(axis,np.eye(3)[np.argmin(abs(axis))])
            vec/=np.linalg.norm(vec)
            circle=np.outer(np.cos(angles),vec)+np.outer(np.sin(angles),np.cross(axis,vec))
            lateral_rows=np.pad(circle@heads.T,((0,0),(M.shape[1],0)))
            ub=np.vstack([np.c_[-q,np.ones(len(pads))],np.r_[q.sum(axis=0),0.],
                          np.c_[lateral_rows,np.zeros(len(circle))]])
            b=np.r_[np.zeros(len(pads)),2.,np.full(len(circle),ratio*np.cos(np.pi/32))]
            eq=np.c_[np.vstack([A,load]),np.zeros(7)]
            rhs=np.r_[np.zeros(6),1.]
            r=linprog(np.r_[np.zeros(len(load)),-1.],A_ub=ub,b_ub=b,A_eq=eq,b_eq=rhs,
                      bounds=(0,None),method='highs')
            item=dict(mu=mu,guide_limit=ratio,status=int(r.status))
            if r.success:
                f=heads.T@r.x[-33:-1]
                assert np.linalg.norm(eq@r.x-rhs)<1e-6 and max(ub@r.x-b)<1e-6
                assert np.linalg.norm(f-axis)<=ratio+1e-6
                item.update(input=f.tolist(),side_ratio=float(np.linalg.norm(f-axis)),
                            reactions=(q@r.x[:-1]).tolist(),best_min=float(r.x[-1]))
            out['directions'].append(item)
        for guided in (False,True):
            # Unassisted axial load requires friction at the tip too.
            if not guided and np.linalg.norm(lateral)>mu+1.e-8:continue
            applied=normal if guided else axis
            rhs=np.r_[-applied,0.,0.,0.]
            A=np.c_[-sums,np.ones(len(pads))]
            C=np.vstack([A,np.r_[np.ones(M.shape[1]),0.]])
            r=linprog(np.r_[np.zeros(M.shape[1]),-1.],A_ub=C,b_ub=np.r_[np.zeros(len(pads)),2.],
                      A_eq=np.c_[M,np.zeros(6)],b_eq=rhs,bounds=(0,None),method='highs')
            item=dict(mu=mu,normal_input=guided,status=int(r.status))
            if r.success:
                x=r.x[:-1]
                assert np.linalg.norm(M@x-rhs)<1e-6 and min(x)>=-1e-7 and x.sum()<2.000001
                item.update(best_min=float(min(sums@x)),reactions=(sums@x).tolist())
            out['cases'].append(item)
    return out

rows=[]
for tag in ('part','tube','seat','staged'):
    info=read(tag+'-inspect43.json')
    stations=read(tag+'-locator43.json')['stations']
    assert not info['errors']
    for s in info['stations']:
        a=next(t for t in stations if t['owner']==s['owner'])
        axis=np.array(a['axis'])
        c=s['contacts']
        actual=threshold(c,axis)
        normal=next(x['sphere_to_JT']['normal'] for x in c if '_CLAMP_' in x['key'])
        alt=threshold(c,np.array(normal))
        rows.append(dict(tag=tag,owner=s['owner'],axial=actual,normal_input_only=alt,seating=seating(c,axis)))
assert len(rows)==12
Path('out/friction.json').write_text(json.dumps(dict(source=rev,release=False,rows=rows,
    limits='Unit input, no external wrench, heat, dynamics or measured friction. Seating sensitivity only: 32-ray inner cones, sum of passive normal loads <=2 per unit axial force. Positive best_min means existence only, not actual reactions. Guided alternative requires lateral load capacity.'),indent=2,allow_nan=False))
