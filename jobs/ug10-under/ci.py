"""Read the seat product files on a GitHub hosted runner. Never execute file content."""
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
origin=base+'a616755711580e2e4ade0cb1a1c5a4adcf2ab605/'
refs={"evaluation.json":"953bf7b9cee85171ed5767659e45d90638689ef61998ae0ba311717273306274","regions.json":"1900d282598911f35ffc2efa38d61093f8529eb99948e6f97fd4fe6b375b2dc5","seat-REVIEW-ONLY.stp":"ca2ce97511740733c472adb1269b276b0b13cdbac5fd67fbc7c09a4ad6f455bb","seat-inspection.json":"175d1048e6c3399231c89f7fd08061c900d9c6641c4a203b5f9fa9ca40f09d23","trial-datum.json":"32063157f8c9f12942d7933af19e3aa5a9014c7520e2c3841d49dea224e983a8"}
for k,digest in refs.items():fetch(origin+k,tmp/k,digest)
sp.run([sys.executable,'-m','pip','install','-q','python-fcl==0.7.0.10','cadquery==2.6.1','scipy==1.16.3','matplotlib==3.10.3'],check=True)
import cadquery as cq, fcl
from OCP.STEPCAFControl import STEPCAFControl_Reader
from OCP.TDocStd import TDocStd_Document
from OCP.TCollection import TCollection_ExtendedString
from OCP.XCAFDoc import XCAFDoc_DocumentTool
from OCP.TDF import TDF_LabelSequence,TDF_Label
from OCP.TDataStd import TDataStd_Name
from OCP.IFSelect import IFSelect_RetDone
from OCP.TopLoc import TopLoc_Location
def readstep(path):
    doc=TDocStd_Document(TCollection_ExtendedString("MDTV-XCAF"))
    r=STEPCAFControl_Reader();r.SetNameMode(True)
    assert r.ReadFile(str(path))==IFSelect_RetDone and r.Transfer(doc)
    st=XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    seq=TDF_LabelSequence();st.GetFreeShapes(seq)
    def name(l):
        a=TDataStd_Name()
        if l.FindAttribute(TDataStd_Name.GetID_s(),a):return a.Get().ToExtString()
        return ''
    def walk(l,loc,parents):
        if st.IsReference_s(l):
            ref=TDF_Label();assert st.GetReferredShape_s(l,ref)
            yield from walk(ref,loc.Multiplied(st.GetLocation_s(l)),parents+[name(l)])
        elif st.IsAssembly_s(l):
            sub=TDF_LabelSequence();st.GetComponents_s(l,sub,False)
            for n in range(1,sub.Length()+1):yield from walk(sub.Value(n),loc,parents+[name(l)])
        else:
            s=cq.Shape.cast(st.GetShape_s(l).Moved(loc))
            yield parents+[name(l)],s
    for i in range(1,seq.Length()+1):yield from walk(seq.Value(i),TopLoc_Location(),[])

import csv,itertools,math
from scipy.spatial.transform import Rotation as Rot
from scipy.spatial import cKDTree
def unit(x):return x/np.linalg.norm(x)
def mesh(v,t):
    b=fcl.BVHModel();b.beginModel(len(t),len(v))
    b.addSubModel(np.ascontiguousarray(v,dtype='float64'),np.ascontiguousarray(t,dtype='int32'));b.endModel()
    return b
def load(n):return json.loads((tmp/(n+'.json')).read_text())
R=load('regions')['parts']['seat']
phase=next(z for z in load('evaluation')['seat']['poses'] if z['id']=='S13')
group=next(z for z in R['groups'] if z['id']=='S13')
D=np.load(tmp/'seat-JT.npz');v=D['xyz'];tri=D['tri'];o=D['owner']
rail={10,35,57,74,98,125,127,134,145,147,158,173}
selected=['S03','S04','S05','S08','S09','S13','S14','S15','S16','S19','S20']
rail.update(i for z in R['groups'] if z['id'] in selected for i in z['pieces'])
v[np.unique(tri[np.isin(o,list(rail))])]+=np.array(load('trial-datum')['world_mm'])
def subset(mask):
    ids,ix=np.unique(tri[mask].ravel(),return_inverse=True)
    return v[ids],ix.reshape(-1,3)
pv,pt=subset(o!=196);gv,gt=subset(o==196)
start=gv[cKDTree(pv).query(gv)[0].argmin()]
local=np.unique(gv[np.linalg.norm(gv-start,axis=1)<2],axis=0)
assert len(local)==17
gv-=local.mean(axis=0)
axis=np.linalg.svd(local-local.mean(axis=0),full_matrices=False)[2][-1]
if axis@gv.mean(axis=0)<0:axis=-axis
av=gv@axis
wire=(np.linalg.norm(gv-np.outer(av,axis),axis=1)<.85)&(av<17)&(av>-.01)
body=gt[~wire[gt].all(1)]
fixed={};expected=set(load('seat-inspection')['names']);xyz=[];faces=[];offset=0
for labels,s in readstep(tmp/'seat-REVIEW-ONLY.stp'):
    name=next(k for k in labels if k in expected)
    vv,tt=s.tessellate(.04,.1)
    verts=np.array([p.toTuple() for p in vv]);tt=np.array(tt)
    fixed[name]=(verts,tt);xyz.append(verts);faces.append(tt+offset);offset+=len(verts)
assert set(fixed)==expected
fv,ft=np.vstack(xyz),np.vstack(faces)
obs=[fcl.CollisionObject(mesh(pv,pt)),fcl.CollisionObject(mesh(fv,ft))]
def build_shell(t):
    i,j=np.unique(np.sort(t[:,[0,1,1,2,2,0]].reshape(-1,2),1),axis=0).T
    nn=len(gv)
    return np.vstack([t,t+nn,np.c_[i,j,j+nn],np.c_[i,i+nn,j+nn]])
shell=build_shell(gt);bshell=build_shell(body)
def tool(V,delta=None,bare=False):
    if delta is None:return fcl.CollisionObject(mesh(V,body if bare else gt))
    return fcl.CollisionObject(mesh(np.vstack([V,V+delta]),bshell if bare else shell))
def hit(a,b):return fcl.collide(a,b,fcl.CollisionRequest(),fcl.CollisionResult())>0
def gap(a,b):return float(fcl.distance(a,b,fcl.DistanceRequest(),fcl.DistanceResult()))
def mask(a):return sum(1<<i for i,b in enumerate(obs) if hit(a,b))
def gaps(a):return [gap(a,b) for b in obs]
T=unit(np.array(phase['tangent']));A=unit(np.array(phase['axis']))
tip=np.array(phase['tip']);M=Rot.from_matrix(phase['matrix']).as_matrix()
assert np.linalg.norm(M@axis-A)<1.e-5
lo,hi=phase['path_span'];lead=np.array([lo,0.,hi])
Z=np.array([0.,0.,1.]);B=gv@M.T+tip
old={}
for length in (14,60,100,180,300,650):
    old[length]=[mask(tool(B+T*t,A*length)) for t in lead]
save('prior.json',dict(source=origin,refs=refs,pose=phase,old=old,limits=[B.min(0).tolist(),B.max(0).tolist()],offset60=(A*60).tolist()))
from time import monotonic
clock=monotonic()
def rot(axis,angle):return Rot.from_rotvec(np.radians(angle)*axis).as_matrix()
def pose(lean,spin):
    perp=unit(A-(A@T)*T)
    d=perp*math.cos(math.radians(lean))+T*math.sin(math.radians(lean))
    r=rot(d,spin)@rot(unit(np.cross(perp,T)),lean-math.degrees(math.asin(A@T)))@M
    assert np.linalg.norm(r@axis-d)<.00001
    return d,r,gv@r.T+tip
def path(Q,d,length,ex):
    return [Q+T*ex,Q+d*length+T*ex,Q+d*length+T*ex-Z*(max(0.,(Q+d*length+T*ex)[:,2].max()+80.))]
def test(Q,d,length):
    for end in (lo,hi,0.):
        a,b,c=path(Q,d,length,end)
        if mask(tool(b,c[0]-b[0])):return False
        if mask(tool(a,b[0]-a[0])):return False
    return True
def detail(Q,d,length):
    rows=[]
    for end in (lo,hi,0.):
        a,b,c=path(Q,d,length,end)
        rows.append([end,gaps(tool(a,b[0]-a[0])),gaps(tool(b,c[0]-b[0])),gaps(tool(a,b[0]-a[0],True))])
    return rows
summary=[];successful=[];progress=[]
for lean in (-10,-30,-45,-20,-40,-50,-55,-60,-15,-25,-35,-65,-70,-75):
    counts=[0,0,0,0,0];attempts=0
    for spin in [0]+[x for i in range(15,181,15) for x in (i,-i) if x!=-180]:
        d,r,Q=pose(lean,spin)
        if mask(tool(Q+T*lo,(hi-lo)*T)):continue
        counts[0]+=1
        if mask(tool(Q+T*lo,d*15)):continue
        counts[1]+=1
        if mask(tool(Q+T*hi,d*15)):continue
        counts[2]+=1
        for length in (30.,15.,45.,60.,10.,5.,2.,1.,80.):
            attempts+=1
            if test(Q,d,length):
                counts[3]+=1
                values=detail(Q,d,length)
                successful.append(dict(lean=lean,spin=spin,length=length,values=values,axis=d.tolist(),matrix=r.tolist(),tip=tip.tolist()))
                break
        if monotonic()-clock>365:break
    progress.append([lean,counts,attempts])
    save('scan.json',dict(progress=progress,success=successful))
    print('SCAN',lean,counts,attempts,flush=True)
    if monotonic()-clock>365:break
