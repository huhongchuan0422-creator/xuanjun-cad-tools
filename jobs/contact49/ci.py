"""Unit input at measured clamp point. Coulomb polygons bound the equilibrium threshold."""
import hashlib,json,math,sys,subprocess,urllib.request
from pathlib import Path
subprocess.run([sys.executable,'-m','pip','install','-q','scipy==1.16.3','numpy==2.2.6'],check=True)
import numpy as np
from scipy.optimize import linprog
rev='2ec5cb6c0022b854bdbd19680172f31127080b41'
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
        rows.append(dict(tag=tag,owner=s['owner'],axial=actual,normal_input_only=alt))
assert len(rows)==12
Path('out/friction.json').write_text(json.dumps(dict(source=rev,release=False,rows=rows,
    limits='Unit force only. No external forces, heat, dynamics, force caps, preload reserve or measured friction. Normal input is hypothetical.'),indent=2,allow_nan=False))
