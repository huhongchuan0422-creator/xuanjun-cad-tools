import xtopen as xt,numpy as np
from xtopen.prt import extract_prt
import sys,json
from pathlib import Path
tmp,out=map(Path,sys.argv[1:]);frame=Path('inputs/seat.prt')
a=extract_prt(frame.read_bytes())
models={s.index:xt.extract_brep(xt.parse_xb(s.raw_xb)) for s in a.streams if s.index in (2,12,188)}
def ar(x):return np.round(x,7).tolist()
def pts(m):return {k:np.array(v.point)*1000 for k,v in m.vertices.items()}
def edges(m):
    d=pts(m);res={}
    for f in m.faces.values():
        for loop in f.loops:
            for e in loop.coedges:
                if e.start_vertex in d and e.end_vertex in d:
                    res[e.edge_index]=(d[e.start_vertex],d[e.end_vertex],m.edges[e.edge_index].curve_type)
    return res
tube=models[12];pe=edges(tube);planes=[]
for f in tube.faces.values():
    if f.surface_type!='plane':continue
    n=np.array(f.surface['normal']);d=n@(np.array(f.surface['origin'])*1000)
    if abs(n[1])>.01:continue
    ids=[e.edge_index for loop in f.loops for e in loop.coedges]
    surf=np.vstack([pe[i][:2] for i in ids if i in pe])
    w=np.cross(n,[0,1,0]);w=w/np.linalg.norm(w)
    planes.append([f.index,n,d,w,(surf@w).min(),(surf@w).max(),surf[:,1].min(),surf[:,1].max()])
from scipy.interpolate import BSpline
from scipy.optimize import minimize_scalar
from shapely.geometry import MultiPoint
import shapely, fcl
def curve(n):
    poles=np.array(n.poles)*1000
    w=np.array(n.weights if n.weights is not None and len(n.weights) else np.ones(len(poles)))
    knots=np.repeat(n.knots,n.multiplicities)
    bs=BSpline(knots,np.c_[poles*w[:,None],w],n.degree)
    def at(x):
        h=bs(x);return h[...,:3]/h[...,3:4]
    return at,knots[n.degree],knots[-n.degree-1]
u=next(x[1] for x in planes if x[0]==243)
w=next(x[1] for x in planes if x[0]==589)
uv=np.vstack([u,w]);center=np.array([1171.352093755,498.082390124])
def proj(p):return np.array(p)@uv.T-center
profiles=[]
for f in tube.faces.values():
    if f.surface_type=='swept':
        d=f.surface['profile']
        if 'nurbs' in d:
            fn,lo,hi=curve(d['nurbs'])
            vals=proj(fn(np.linspace(lo,hi,257)))
            if np.max(np.abs(vals))<13:profiles.extend(vals)
edgeset=proj(list(pts(tube).values()))
hull=MultiPoint(np.vstack([profiles,edgeset])).convex_hull
print('PROFILE',len(profiles),hull.bounds,hull.area,flush=True)
assert abs(hull.area-495.46)<4
def sample(e,p,q,t):
    d=e.curve
    if t=='line':return np.linspace(p,q,257)
    if t=='nurbs':
        fn,a,b=curve(d['nurbs'])
        def param(point):
            xx=np.linspace(a,b,129);i=np.linalg.norm(fn(xx)-point,axis=1).argmin()
            s=minimize_scalar(lambda z:np.linalg.norm(fn(z)-point),bounds=(xx[max(0,i-1)],xx[min(128,i+1)]),method='bounded',options={'xatol':1e-14})
            return min([a,b,s.x],key=lambda z:np.linalg.norm(fn(z)-point))
        x,y=param(p),param(q)
        if max(np.linalg.norm(fn(x)-p),np.linalg.norm(fn(y)-q))<.001:return fn(np.linspace(x,y,257))
    return np.array([p,q])
data=np.load(tmp/'seat-JT.npz')
v,tri,o=data['xyz'],data['tri'],data['owner']
def geom(i):
    ind,ix=np.unique(tri[o==i].ravel(),return_inverse=True)
    return v[ind],ix.reshape(-1,3)
def obj(v,t):
    b=fcl.BVHModel();b.beginModel(len(t),len(v));b.addSubModel(np.ascontiguousarray(v,dtype='float64'),np.ascontiguousarray(t,dtype='int32'));b.endModel()
    return fcl.CollisionObject(b)
def sweep(v,t,delta):
    e=np.unique(np.sort(t[:,[0,1,1,2,2,0]].reshape(-1,2),axis=1),axis=0)
    i,j=e.T;nn=len(v)
    return obj(np.vstack([v,v+delta]),np.vstack([t,t+nn,np.c_[i,j,j+nn],np.c_[i,i+nn,j+nn]]))
output={}
for k,index,sign in [(2,194,-1),(188,37,1)]:
    m=models[k];values=[];missed={};samples=0
    for idx,(p,q,t) in edges(m).items():
        if min(p[0],q[0])>1275 or max(p[0],q[0])<1235 or max(p[2],q[2])<198:continue
        try:xyz=sample(m.edges[idx],p,q,t)
        except (ValueError,IndexError,TypeError,KeyError):xyz=np.array([p,q])
        if len(xyz)==2:missed[idx]=t
        samples+=1
        values.extend(proj(xyz))
    points=np.array(values)
    sel=(np.abs(points[:,0])<12)&(np.abs(points[:,1])<15)
    points=points[sel];outcomes=[]
    side=obj(*geom(index))
    vv,tt=geom(158)
    for du,dw in [(0,0),(.005,.005),(.01,.01),(.025,.025),(.05,.05),(.1,.1),(.15,.1),(.2,.15),(.25,.2),(.25,.25)]:
        delta=uv.T@np.array([du,dw])
        pts2=shapely.points(points-[du,dw])
        dist=shapely.distance(pts2,hull.exterior)
        dist[shapely.contains(hull,pts2)]*=-1
        at=obj(vv+delta,tt)
        swept=sweep(vv+delta,tt,np.array([0.,-sign*100,0.]))
        gap=fcl.distance(side,at,fcl.DistanceRequest(),fcl.DistanceResult())
        clash=fcl.collide(side,swept,fcl.CollisionRequest(),fcl.CollisionResult())
        outcomes.append([du,dw,ar(delta),float(dist.min()),ar(points[dist.argmin()]),gap,int(clash)])
    output[k]=dict(edges=samples,unresolved=missed,points=len(points),cases=outcomes)
(out/'fit.json').write_text(json.dumps(dict(hull=hull.bounds,area=hull.area,ends=output)))

r=json.loads((out/'regions.json').read_text())
groups=r['parts']['seat']['groups']
joint_ids=['S03','S04','S05','S08','S09','S13','S14','S15','S16','S19','S20']
rail={10,35,57,74,98,125,127,134,145,147,158,173}
rail.update(i for zone in groups if zone['id'] in joint_ids for i in zone['pieces'])
def joined(mask):
    ind,ix=np.unique(tri[mask].ravel(),return_inverse=True)
    return v[ind],ix.reshape(-1,3)
vx,tx=joined(np.isin(o,list(rail)))
sides=[]
for i in [6,124,142,194,13,41,66,180,37]:
    sides.append((i,obj(*geom(i)),1 if i in [6,124,142,194] else -1))
tests=[]
for shift in [0,.005,.01,.025,.05,.1,.15,.2,.225,.24,.245,.25,.255,.26,.275,.3,.35,.4,.45,.5]:
    offset=uv.T@np.array([shift,shift])
    trial=obj(vx+offset,tx)
    sweeps={d:sweep(vx+offset,tx,np.array([0.,100*d,0.])) for d in [-1,1]}
    checks={}
    for i,other,d in sides:
        checks[i]=[int(fcl.collide(other,trial,fcl.CollisionRequest(),fcl.CollisionResult())),int(fcl.collide(other,sweeps[d],fcl.CollisionRequest(),fcl.CollisionResult())),float(fcl.distance(other,trial,fcl.DistanceRequest(),fcl.DistanceResult()))]
    tests.append(dict(shift=shift,offset=ar(offset),pairs=checks))
(out/'sensitivity.json').write_text(json.dumps(tests))
valid=[row for row in tests if row['shift']>0 and all(h[0]==0 and h[1]==0 for h in row['pairs'].values())]
assert valid
# Maximize the lower of the nine static mesh gaps on the diagonal grid.
chosen=max(valid,key=lambda x:min(pair[2] for pair in x['pairs'].values()))
print("DATUM",chosen,flush=True)
delta=uv.T@np.array([chosen['shift']]*2)
import itertools
nominal=chosen['shift']
base=obj(vx,tx)
sweepbase={d:sweep(vx,tx,np.array([0.,100*d,0.])) for d in [-1,1]}
checks=[]
for du,dw in itertools.product([-.25,-.2,-.15,-.1,0,.1,.15,.2,.25],repeat=2):
    offset=uv.T@np.array([nominal+du,nominal+dw])
    for model in [base,*sweepbase.values()]:model.setTranslation(offset)
    gaps={}
    for i,other,d in sides:
        req=fcl.DistanceRequest()
        gap=min(float(fcl.distance(other,pr,req,fcl.DistanceResult())) for pr in (base,sweepbase[d]))
        gaps[i]=gap
    checks.append([du,dw,min(gaps.values()),min(gaps,key=gaps.get),gaps])
summary=[]
for band in [0,.1,.15,.2,.25]:
    rows=[row for row in checks if max(abs(row[0]),abs(row[1]))<=band]
    worst=min(rows,key=lambda row:row[2])
    summary.append(dict(band=band,total=len(rows),intersections=sum(row[2]<=0 for row in rows),minimum=worst[2],at=worst[:2],id=worst[3]))
(out/'stress.json').write_text(json.dumps(dict(nominal=nominal,summary=summary,rows=checks)))
# Draw-in skew scenarios about preassembly centre. Hold nominal centre fixed.
from scipy.spatial.transform import Rotation
pivot=np.linalg.solve(np.vstack([uv,[0.,1.,0.]]),np.r_[center,380.])
def center_at(y):
    return np.linalg.solve(np.vstack([uv,[0.,1.,0.]]),np.r_[center,y])
(out/'rail-basis.json').write_text(json.dumps(dict(origin=ar(center_at(0)),end=ar(center_at(600)),u=ar(u),w=ar(w))))
angles=[];joint=[]
for deg in [.01,.025,.05,.075,.1]:
    rows=[]
    for s1,s2 in itertools.product([-1,0,1],repeat=2):
        if not(s1 or s2):continue
        matrix=Rotation.from_rotvec(np.deg2rad(deg)*(s1*u+s2*w)).as_matrix()
        vv=(vx-pivot)@matrix.T+pivot+delta
        objects={d:sweep(vv,tx,np.array([0.,100*d,0.])) for d in [-1,1]}
        gaps=[float(fcl.distance(other,objects[d],fcl.DistanceRequest(),fcl.DistanceResult())) for i,other,d in sides]
        rows.append([s1,s2,min(gaps)])
        if deg<=.05:
            for error in (.05,.1,.15,.2):
                for sign_u,sign_w in itertools.product([-1,1],repeat=2):
                    off=error*(sign_u*u+sign_w*w)
                    for model in objects.values():model.setTranslation(off)
                    distances=[float(fcl.distance(other,objects[d],fcl.DistanceRequest(),fcl.DistanceResult())) for i,other,d in sides]
                    joint.append([deg,error,s1,s2,sign_u,sign_w,min(distances),sides[int(np.argmin(distances))][0]])
    angles.append([deg,sum(1 for r in rows if r[2]<=0),min(r[2] for r in rows),rows])
(out/'joint.json').write_text(json.dumps(joint))
(out/'skew.json').write_text(json.dumps(angles))
from alignment import study
# R22 retains the product as supplied. Keep R21c displacement only in an
# explicitly separate sensitivity study; it is not an approved drawing datum.
pilot=tmp/'pilot';pilot.mkdir(exist_ok=True)
study(tmp,pilot,geom,uv,vx,pivot,delta,joint,summary[0]['minimum'],tx,sides,sweep)
(out/'pilot-alignment.json').write_bytes((pilot/'alignment.json').read_bytes())
# Re-run the exact same 384 input angles/translations with no transverse
# correction of the workpiece datum. Historical risk labels remain for pairing.
study(tmp,out,geom,uv,vx,pivot,np.zeros(3),joint,0.,tx,sides,sweep)
comparison=json.loads((out/'alignment.json').read_text())
comparison['scope']='Source coordinates; zero bound at seating. R07 baseline IDs retained only for matching the 384 cases. Pilot-alignment is a distinct trial.'
(out/'alignment.json').write_text(json.dumps(comparison,indent=2))
original=np.load(tmp/'seat-JT.npz')
assert np.array_equal(original['xyz'],v) and np.array_equal(original['tri'],tri)
(out/'trial-datum.json').write_text(json.dumps(dict(local_shift=0.,world_mm=[0.,0.,0.],
    pilot_only_local=chosen['shift'],pilot_only_mm=delta.tolist(),
    source_modified=False,release=False,scope='R22: raw JT for all registration, fixture fitting and final gun checks. Pilot coordinates are not applied. Unresolved two-end contact remains a release blocker.')))
