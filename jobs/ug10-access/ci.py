"""Read the three product files on a GitHub hosted runner. Never execute file content."""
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
fetch(base+'ad244c874f4b26c8397b4b70e71860ffc09cd70a/inputs/2.prt',tmp/'2.prt','a913ab4d392e04229a7c8d19123501b35dd1339d711c04490ae89665fc1f1414')
fetch(base+'5f4ab54deab8a1749823926917ed561b19d0eeaf/inputs/tube.prt',tmp/'tube.prt','1dd61ff5cb81af17807ec2e80861a8aba82785976df39cba8b285d69cbe27bb0')
for name,path in [('part',tmp/'2.prt'),('tube',tmp/'tube.prt'),('seat',frame)]:gather(path,name)
origin=base+'4d604332c1bfae6f14b0eeedb3630e6584a35d22/'
refs={"R16-compare.csv":"d13c243f81b3dea9538d0b15a44568838d56116af7b2684a747ffe863a101f61","S13-full.json":"bad581921b291990dc7723875e9f3d4ed2544908b83cb422603f8ac4e4803500","evaluation.json":"c3c02cd437f2c8304477b047bcf5376ed9ad9dc6b74c35cd06ff13c04259c14a","part-REVIEW-ONLY.stp":"700381ee0334b9c0410d34e97a1629ecf761315d3453e2cb2efd8da9cb1df06b","part-inspection.json":"25c88c94df064b75898d733916cdf079cbbec9e4b32efa3e82fe16d0c125b12a","passive.json":"dbc29f8e403b77136bcb93c4bc72bf2c1d50c6f511f10d257e9978624227e462","regions.json":"0aea5dc855d31bc45c8db1bc612c977289335ecc4ad211831315799c3202a6b1","rocker.json":"66dd90a2ec950c2eabeff7eb35cd3f714b60b162c83fd1bed5b16f98cecaec5b","seat-REVIEW-ONLY.stp":"822b5816fe72dc0b3108bee1529d65f33cd926407addd8bc6a077d8d553b1ee1","seat-inspection.json":"b2a964a8a82aec2917421a369126c4722b7e88e60dda967e1ab488d1046df203","sequence.json":"afb411fc4420078034c6ed6426bf56e828e4d6e032513b24850a808661a25caf","stage-evaluation.json":"420a54970c4804cf2ea5f14f02d86ba3740f33ef4c19830be8c287f3c34db265","staged-REVIEW-ONLY.stp":"7449a4f85599bf87310b2b73d05aa65271922dcdf2ad20eab737cbbcccf53460","staged-inspection.json":"459fc5543e1581e23bf5f4db0b50b2a7eda8fdf7a70ecddf1a107771c0f838c3","trial-datum.json":"acb866330579e02c25bdeb8027533a9396d045d8f954f880081ccd95880f92c1","tube-REVIEW-ONLY.stp":"5944b4d7a43c48332b8513b36bbff87c4d372d67e504036a4d43e3ce8cf6e1eb","tube-inspection.json":"713ad361b568a335fa1c5d6c8a156c37c49a4c74794b6c01be0b78b23dc090a2","tube-loads.json":"4c8a0fb9600a768c16896e25964768f45eff784d5db11423f93bf8934a198d61"}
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

from time import monotonic
def hit(a,b):return fcl.collide(a,b,fcl.CollisionRequest(),fcl.CollisionResult())>0
def gap(a,b):return float(fcl.distance(a,b,fcl.DistanceRequest(),fcl.DistanceResult()))
def shell(t,n):
    i,j=np.unique(np.sort(t[:,[0,1,1,2,2,0]].reshape(-1,2),axis=1),axis=0).T
    return np.vstack([t,t+n,np.c_[i,j,j+n],np.c_[i,i+n,j+n]])
def check(tag):
    model='seat' if tag=='staged' else tag
    r=load('regions')['parts'][model];gun=r['gun_candidate']
    raw=np.load(tmp/(model+'-JT.npz'));v=raw['xyz'];o=raw['owner'];t=raw['tri']
    if model=='seat':
        rail=set(load('sequence')['retained'])
        v[np.unique(t[np.isin(o,list(rail))])]+=np.array(load('trial-datum')['world_mm'])
    def sub(mask):
        a,b=np.unique(t[mask].ravel(),return_inverse=True)
        return v[a],b.reshape(-1,3)
    gv,gt=sub(o==gun);allpoints,_=sub(o!=gun)
    pv,pt=sub(np.isin(o,list(rail)) if tag=='staged' else o!=gun)
    start=gv[cKDTree(allpoints).query(gv)[0].argmin()]
    local=np.unique(gv[np.linalg.norm(gv-start,axis=1)<2],axis=0)
    assert len(local)==17
    gv-=local.mean(axis=0)
    axis=np.linalg.svd(local-local.mean(axis=0),full_matrices=False)[2][-1]
    if axis@gv.mean(axis=0)<0:axis=-axis
    along=gv@axis
    wire=(np.linalg.norm(gv-np.outer(along,axis),axis=1)<.85)&(along<17)&(along>-.01)
    sh=shell(gt,len(gv));bare=shell(gt[~wire[gt].all(1)],len(gv))
    expected=set(load(tag+'-inspection')['names']);labels=[];coords=[];tris=[];offset=0
    for names,solid in readstep(tmp/(tag+'-REVIEW-ONLY.stp')):
        name=next(k for k in names if k in expected);labels.append(name)
        verts,faces=solid.tessellate(.04,.1)
        coords.append(np.array([p.toTuple() for p in verts]));tris.append(np.array(faces)+offset);offset+=len(verts)
    assert set(labels)==expected and len(labels)==len(expected)
    fv=np.vstack(coords);ft=np.vstack(tris)
    stock=fcl.CollisionObject(mesh(pv,pt));fixture=fcl.CollisionObject(mesh(fv,ft))
    scene=np.vstack([pv,fv]);lower=scene.min(0);upper=scene.max(0)
    poses=load('stage-evaluation' if tag=='staged' else 'evaluation')[model]['poses']
    if tag=='seat':poses=[p for p in poses if p['id'] not in ('S05','S08','S14')]
    stationary_gun=mesh(gv,gt)
    def collision(obj):
        return int(hit(obj,stock))+2*int(hit(obj,fixture))
    # A purely geometric connector between all accepted exterior poses.
    # The translated mesh stays in an exterior half-space for each segment.
    # Rigid rotation about a common bounding sphere centre is separated in Z.
    gun_center=(gv.min(0)+gv.max(0))/2
    enclosing=float(np.linalg.norm(gv-gun_center,axis=1).max())
    shared=(upper+lower)/2
    shared[2]=upper[2]+enclosing+30.
    def join_outside(p,M):
        V=gv@M.T
        start=p.copy();target=shared-M@gun_center
        up=upper+30.-V.min(0)
        below=lower-30.-V.max(0)
        def separate(p,q):
            return float(max((np.minimum(p,q)+V.min(0)-upper).max(),(lower-np.maximum(p,q)-V.max(0)).max()))
        path=[start]
        if separate(start,target)<.00001:
            if start[2]+V[:,2].max()<lower[2] and min((start[:2]+V.min(0)[:2]-upper[:2]).max(),0.)<0.:
                q=start.copy();q[0]=up[0];path.append(q)
            q=path[-1].copy();q[2]=target[2];path.append(q)
        path.append(target)
        gaps=[separate(u,v) for u,v in zip(path,path[1:])]
        return dict(center=shared.tolist(),radius=enclosing,tip_transfer=[v.tolist() for v in path],clearances=gaps,
            geometric_only=bool(min(gaps)>0 and shared[2]-enclosing>upper[2]))
    def pathfor(p):
        start_time=monotonic()
        M=Rot.from_matrix(p['matrix']).as_matrix();A=unit(np.array(p['axis']))
        assert np.linalg.norm(M@axis-A)<.00001
        V=gv@M.T;T=unit(np.array(p['tangent']));tip=np.array(p['tip'])
        a,b=p['path_span'];ends=[tip+a*T,tip,tip+b*T]
        mx,mn=V.max(0),V.min(0)
        front=upper+30-mn;back=lower-30-mx
        def sweeper(start,end,bare_only=False):
            return fcl.CollisionObject(mesh(np.vstack([V+start,V+end]),bare if bare_only else sh))
        def clear(pos):
            return not collision(fcl.CollisionObject(stationary_gun,fcl.Transform(M,pos)))
        def reach(u,v):
            if np.linalg.norm(u-v)<1e-5:return clear(u)
            if not all(clear(u+(v-u)*k) for k in (1.,.5,.25,.75,.125,.875)):return False
            return not collision(sweeper(u,v))
        def outside(q):
            return float(max((q+mn-upper).max(),(lower-q-mx).max()))
        def direct(q,ax):
            # Choose the first exterior half-space reachable on the ray.
            trials=[(float(edge[i]-q[i])/ax[i]) for i in range(3) for edge in [front,back] if abs(ax[i])>1.e-6 and (edge[i]-q[i])*ax[i]>0]
            return q+min(trials)*ax
        def straight(q):
            for a in directions:
                place=direct(q,a)
                if outside(place)>29.999 and reach(q,place):return [place]
        directions=[A]+sorted([np.eye(3)[i]*s for i in range(3) for s in [1,-1]],key=lambda d:-A@d)
        original=originals[p['id']]
        method=original['method']
        correction=tip-np.array(original['tip'])
        M0=Rot.from_matrix(original['matrix']).as_matrix()
        A0=unit(np.array(original['axis']))
        work0=unit(A-A.dot(T)*T)
        using_prior=np.linalg.norm(unit(A0-A0.dot(T)*T)-work0)<.00001
        if not using_prior:M0=M;A0=A
        M=M0;A=A0;V=gv@M.T;mn=V.min(0);mx=V.max(0)
        front=upper+30-mn;back=lower-30-mx
        assert np.linalg.norm(M@axis-A)<.00001
        axial=direct(tip,A)
        straight_status=[collision(sweeper(u,axial+(u-tip))) for u in ends]
        branches=[[np.array(v['end'])+correction for v in ls] for ls in original['legs']]
        if p['id']=='S13':
            s13=load('S13-full')['legs']
            branches=[[np.array(row['end'])]+[np.array(z['end']) for z in s13[4:]] for row in s13[:3]]
        elif not using_prior or method=='axial':
            branches=[[direct(pos,A)] for pos in ends];method='axial'
        # When the pose projection is different, do not use a previous angle
        # on the new workpiece. Re-evaluate each segment including weld pass.
        if any(not reach(a,b) for u,ls in zip(ends,branches) for a,b in zip([u]+ls,ls)) or not reach(ends[0],ends[2]):
            M=Rot.from_matrix(p['matrix']).as_matrix();A=unit(np.array(p['axis']))
            V=gv@M.T;mn=V.min(0);mx=V.max(0)
            front=upper+30-mn;back=lower-30-mx
            branches=[[direct(pos,A)] for pos in ends];method='axial'
            if not all(reach(pos,ls[0]) for pos,ls in zip(ends,branches)):
                for length in (60.,40.,20.,10.):
                    elbow=tip+length*A
                    if not all(reach(pos,elbow) for pos in ends):continue
                    for vec in [A]+directions:
                        dest=direct(elbow,vec)
                        if reach(elbow,dest):
                            branches=[[elbow,dest] for pos in ends];method='one bend';break
                    if method=='one bend':break
        axial=direct(tip,A)
        straight_status=[collision(sweeper(u,axial+(u-tip))) for u in ends]
        initial_score=original['prior_body']
        tests=original['tested'];lean=original['tilt_delta'];spin=original['roll_delta']
        if p['id']=='S16' and method=='axial':
            assert method=='axial'
            # Include the individual seam-end offset when leaving the box.
            for j,u in enumerate(ends):
                dest=direct(u,A)
                if outside(branches[j][-1])<30.:
                    branches[j]=[dest]
        assert np.linalg.norm(unit(A-A.dot(T)*T)-work0)<1e-5
        def report(u,z):
            full=sweeper(u,z);rigid=sweeper(u,z,True)
            return dict(start=u.tolist(),end=z.tolist(),mask=collision(full),product=gap(full,stock),fixture=gap(full,fixture),body_product=gap(rigid,stock),body_fixture=gap(rigid,fixture))
        weld=report(ends[0],ends[2]);legs=[];rests=[]
        for u,path in zip(ends,branches):
            row=[]
            for end in path:
                row.append(report(u,end));u=end
            legs.append(row);rests.append(outside(u))
        flat=[weld]+sum(legs,[])
        ok=bool(len(legs)==3 and min(rests)>20. and not any(l['mask'] for l in flat)
                and all(np.isfinite(l[k]) and l[k]>0. for k in ('body_product','body_fixture','product','fixture') for l in flat))
        worst=min([(min(l['body_product'],l['body_fixture']),index,'product' if l['body_product']<=l['body_fixture'] else 'fixture') for index,l in enumerate(flat)])
        transfers=[join_outside(pts[-1],M) for pts in branches]
        return dict(zone=p['id'],worst_nonwire=worst,transfers=transfers,seed_tilt=original['seed_tilt'],seed_roll=original['seed_roll'],tested=tests,prior_body=initial_score,tilt_delta=lean,roll_delta=spin,angle=p['work_angle'],workstation=tag,pass_mesh=ok,direct_masks=straight_status,method=method,exterior=rests,
                    min_body=min(min(l['body_product'],l['body_fixture']) for l in flat),
                    min_full=min(min(l['product'],l['fixture']) for l in flat),seam=weld,legs=legs,matrix=M.tolist(),axis=A.tolist(),tip=tip.tolist())
    for pose in poses:
        q=pathfor(pose);results.append(q)
        print('EXTERIOR',tag,q['zone'],q['method'],q['pass_mesh'],flush=True)
        save('exterior.json',results)
fetch(base+'9a81e6126af2f2ed46c14340614860bccd193d23/exterior.json',tmp/'first.json','2cc7a8508eaace9cc0fe77713c5ff1f1c9a1346b8c559b81ac0131a1f9981a51')
originals={q['zone']:q for q in load('first')}
results=[]
for name in ('part','tube','staged','seat'):check(name)
assert len(results)==len(set(r['zone'] for r in results))==40
summary=dict(count=len(results),direct=sum(not any(q['direct_masks']) for q in results),open=[q['zone'] for q in results if not q['pass_mesh']],
    close=sorted([(q['min_body'],q['zone']) for q in results if q['pass_mesh']])[:10],methods=dict(collections.Counter(str(q['method']) for q in results)),release=False,
    limits='Full gun mesh on unblended straight transfers, constant orientation, exterior to stock and modeled fixture only. No cell floor, mounting table, safety boundaries, reach, cables, tolerance or WPS approval.')
save('exterior-summary.json',summary)
with (out/'exterior.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.writer(f);w.writerow(['焊区','工位','原直线扫掠编码 1产品 2夹具','进出候选','网格通行','枪体最小间距mm','含丝最小间距mm','生产状态'])
    for q in results:w.writerow([q['zone'],q['workstation'],q['direct_masks'],q['method'],q['pass_mesh'],round(q['min_body'],4),round(q['min_full'],4),'待验证'])

# Each stroke of the actual weld (branch 0 to branch 2) in source coordinates.
with (out/'gun-review.csv').open('w',newline='') as f:
    w=csv.writer(f)
    w.writerow(['station','zone','ordinal','stage','Xmm','Ymm','Zmm']+['R%d%d'%(i+1,j+1) for i in range(3) for j in range(3)])
    for q in results:
        if not q['pass_mesh']:continue
        entry=[leg['end'] for leg in q['legs'][0]][::-1]
        exit0=[leg['end'] for leg in q['legs'][2]]
        for i,position in enumerate(entry+[q['seam']['start'],q['seam']['end']]+exit0):
            stage='in' if i<len(entry) else ('start' if i==len(entry) else ('finish' if i==len(entry)+1 else 'out'))
            w.writerow([q['workstation'],q['zone'],i,stage,*position,*np.array(q['matrix']).reshape(-1)])
save('transfer.json',dict(release=False,connected=sum(q['pass_mesh'] and len(q['transfers'])==3 and all(v['geometric_only'] for v in q['transfers']) for q in results),source=origin,scope='Empty exterior-space proof only. Common centres are per station. Unmodeled cell, table support, operator areas, wrist limits and robot reach may invalidate the transfer. Gun-review.csv is not a controller file.'))

assert len(results)==40
# Keep failed candidate routes in the diagnostic archive. The output CSV
# contains only mesh-cleared candidates and never claims production release.
save('path-gate.json',dict(all_mesh=all(r['pass_mesh'] for r in results),outside=all(v['geometric_only'] for row in results for v in row['transfers']),release=False))
