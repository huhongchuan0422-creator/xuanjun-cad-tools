"""Read the two designated CFB files on a GitHub hosted runner. Never execute file content."""
import hashlib,os,json,sys,subprocess as sp,shutil,tarfile,re,resource
from pathlib import Path as P
if os.getenv("RUNNER_ENVIRONMENT")!="github-hosted":raise RuntimeError("hosted jobs only")
out=P("out");out.mkdir(exist_ok=True)
tmp=P(os.environ['RUNNER_TEMP'])/"weld2"
tmp.mkdir(exist_ok=True)
def sha(f):
    with open(f,'rb') as fd:return hashlib.file_digest(fd,'sha256').hexdigest()
def fetch(url,where,checksum):
    sp.run(['curl','-fsSL','--proto','=https','--proto-redir','=https','--retry','1','--max-time','95',url,'-o',where],check=True)
    if sha(where)!=checksum:raise ValueError('invalid source hash')
def limits():
    mem=6800*1024*1024
    resource.setrlimit(resource.RLIMIT_AS,(mem,mem))
    resource.setrlimit(resource.RLIMIT_FSIZE,(2_000_000_000,2_000_000_000))
def call(args,timeout=70):
    try:r=sp.run([str(a) for a in args],capture_output=True,cwd=tmp,timeout=timeout)
    except sp.TimeoutExpired:return 124,"","timeout"
    return r.returncode,r.stdout.decode('utf8','replace'),r.stderr.decode('utf8','replace')
def save(n,v):
    (out/n).write_text(json.dumps(v,ensure_ascii=False,indent=1,default=str))
def safe(s):
    s=re.sub(r'(?:[A-Za-z]:[\\/]|/home/|wxid_|@)[^\n\r]+','[path]',s)
    return s.replace('\x00','')[:600]
frame=P('inputs/seat.prt').resolve()
if frame.is_file():assert sha(frame)==P('inputs/seat.sha256').read_text().strip()
tool=tmp/'cadmpeg.tar.xz'
fetch('https://github.com/cadmpeg/cadmpeg/releases/download/v0.7.18/cadmpeg-x86_64-unknown-linux-gnu.tar.xz',tool,'acf80de78bcf58bc7c953d5e0e7f23372062341a6c3d1871b3b991d2866c09a4')
with tarfile.open(tool) as archive:
    exact=next(a for a in archive if P(a.name).name=='cadmpeg' and a.isfile())
    cad=tmp/'cadmpeg'
    with cad.open('wb') as fh:shutil.copyfileobj(archive.extractfile(exact),fh)
    cad.chmod(0o700)
(tmp/'deps.txt').write_text('xtopen==0.4.0 --hash=sha256:832456dd65ea0c9bf52e10f62805e8f1d98cace138627e85637343fa26a2f4cb\n')
sp.run([sys.executable,'-m','pip','install','-q','--no-deps','--require-hashes','-r',tmp/'deps.txt'],check=True)
sp.run([sys.executable,'-m','pip','install','-q','olefile==0.47','pillow==11.3.0'],check=True)
import olefile
from PIL import Image
import io

sp.run([sys.executable,'-m','pip','install','-q','ijson==3.4.0.post0','numpy==2.3.4'],check=True)
import ijson,collections


from concurrent.futures import ThreadPoolExecutor
import numpy as np
def xyz(v):
    if isinstance(v,list):return v[:3]
    if 'x' in v:return [v[z] for z in ('x','y','z')]
    for s in ('position','point','xyz','value','coordinates','coords'):
        if s in v:return xyz(v[s])
    raise ValueError('vertex keys '+','.join(v.keys()))
def gather(src,tag):
    with olefile.OleFileIO(str(src)) as doc:
        for stream in ('JT',):
            if not doc.exists(['UG_PART',stream]):continue
            blob=doc.openstream(['UG_PART',stream]).read()
            starts=[m.start() for m in re.finditer(rb'Version \d+\.\d+',blob)]+[len(blob)]
            def extract(i):
                prefix=tag+stream+str(i);f=tmp/(prefix+'.jt');dest=tmp/(prefix+'.cadir.json')
                try:
                    f.write_bytes(blob[starts[i]:starts[i+1]])
                    code,txt,err=call([cad,'dump',f,'-o',dest],40)
                    if code or not dest.exists():return [],'decoder '+str(code)
                    ir=json.loads(dest.read_bytes())
                    built=[]
                    for item in ir.get('model',{}).get('tessellations',[]):
                        m=item['mesh']
                        if not m.get('vertices') or not m.get('triangles'):continue
                        pts=np.asarray([xyz(v) for v in m['vertices']],dtype='f8')
                        idx=np.asarray(m['triangles'],dtype='i8')
                        if idx.ndim!=2 or idx.shape[1]!=3 or idx.min()<0 or idx.max()>=len(pts) or not np.isfinite(pts).all():raise ValueError('invalid mesh')
                        built.append((pts,idx))
                    return built,'ok' if built else 'no triangles'
                except Exception as ex:return [],type(ex).__name__+':'+str(ex)[:95]
                finally:
                    if f.is_file():f.unlink()
                    if dest.is_file():dest.unlink()
            with ThreadPoolExecutor(max_workers=3) as pool:
                results=list(pool.map(extract,range(len(starts)-1)))
            status=collections.Counter();arr=[];tri=[];owners=[];desc=[];count=0
            for i,(objects,code) in enumerate(results):
                status[code]+=1
                for points,idx in objects:
                    arr.append(points);tri.append(idx+count);owners.extend([i]*len(idx));count+=len(points)
                    desc.append([i,len(idx)]+[round(float(v),6) for v in np.concatenate((points.min(axis=0),points.max(axis=0)))])
            name=tag+'-'+stream
            report={'document_count':len(starts)-1,'status':dict(status),'meshes':len(desc),'faces':len(owners),'parts':desc}
            print(name,len(desc),len(owners),flush=True)
            if arr:
                pts=np.vstack(arr)
                report['bounds']=[pts.min(axis=0).tolist(),pts.max(axis=0).tolist()]
                np.savez(tmp/(name+'.npz'),xyz=pts,tri=np.vstack(tri),owner=np.asarray(owners))
            save(name+'-mesh.json',report)
root=P(__file__).resolve().parent
base='https://raw.githubusercontent.com/huhongchuan0422-creator/xuanjun-cad-tools/'
gather(frame,'seat')
sp.run([sys.executable,'-m','pip','install','-q','scipy==1.16.3','shapely==2.1.2','python-fcl==0.7.0.10'],check=True)
import xtopen as xt,numpy as np
from xtopen.prt import extract_prt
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
    for du,dw in [(0,0),(.005,.005),(.01,.01),(.025,.025),(.05,.05),(.1,.1),(.15,.1),(.2,.15),(.25,.2)]:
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
