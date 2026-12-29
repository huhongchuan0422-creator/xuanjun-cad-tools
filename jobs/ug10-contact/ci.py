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
sp.run([sys.executable,'-m','pip','install','-q','cadquery==2.6.1','python-fcl==0.7.0.10'],check=True)
import cadquery as cq,fcl,csv,math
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

def ob(v,t):
    m=fcl.BVHModel();m.beginModel(len(t),len(v));m.addSubModel(np.asarray(v,dtype='float64'),np.asarray(t,dtype='int32'));m.endModel()
    return fcl.CollisionObject(m)
origin=base+'4d604332c1bfae6f14b0eeedb3630e6584a35d22/'
refs={"R16-compare.csv":"d13c243f81b3dea9538d0b15a44568838d56116af7b2684a747ffe863a101f61","S13-full.json":"bad581921b291990dc7723875e9f3d4ed2544908b83cb422603f8ac4e4803500","evaluation.json":"c3c02cd437f2c8304477b047bcf5376ed9ad9dc6b74c35cd06ff13c04259c14a","part-REVIEW-ONLY.stp":"700381ee0334b9c0410d34e97a1629ecf761315d3453e2cb2efd8da9cb1df06b","part-inspection.json":"25c88c94df064b75898d733916cdf079cbbec9e4b32efa3e82fe16d0c125b12a","passive.json":"dbc29f8e403b77136bcb93c4bc72bf2c1d50c6f511f10d257e9978624227e462","regions.json":"0aea5dc855d31bc45c8db1bc612c977289335ecc4ad211831315799c3202a6b1","rocker.json":"66dd90a2ec950c2eabeff7eb35cd3f714b60b162c83fd1bed5b16f98cecaec5b","seat-REVIEW-ONLY.stp":"822b5816fe72dc0b3108bee1529d65f33cd926407addd8bc6a077d8d553b1ee1","seat-inspection.json":"b2a964a8a82aec2917421a369126c4722b7e88e60dda967e1ab488d1046df203","sequence.json":"afb411fc4420078034c6ed6426bf56e828e4d6e032513b24850a808661a25caf","stage-evaluation.json":"420a54970c4804cf2ea5f14f02d86ba3740f33ef4c19830be8c287f3c34db265","staged-REVIEW-ONLY.stp":"7449a4f85599bf87310b2b73d05aa65271922dcdf2ad20eab737cbbcccf53460","staged-inspection.json":"459fc5543e1581e23bf5f4db0b50b2a7eda8fdf7a70ecddf1a107771c0f838c3","trial-datum.json":"acb866330579e02c25bdeb8027533a9396d045d8f954f880081ccd95880f92c1","tube-REVIEW-ONLY.stp":"5944b4d7a43c48332b8513b36bbff87c4d372d67e504036a4d43e3ce8cf6e1eb","tube-inspection.json":"713ad361b568a335fa1c5d6c8a156c37c49a4c74794b6c01be0b78b23dc090a2","tube-loads.json":"4c8a0fb9600a768c16896e25964768f45eff784d5db11423f93bf8934a198d61"}
for n,d in refs.items():fetch(origin+n,tmp/n,d)
def read(name):return json.loads((tmp/(name+'.json')).read_text())
r=read('regions')
rail=set(read('sequence')['retained'])
assert max(abs(x) for x in read('trial-datum')['world_mm'])<1e-9
offset=np.array(read('trial-datum')['pilot_only_mm'])
def marked(tag):
    p=r['parts'][tag]
    return {ix:z['id'] for z in p['groups'] for ix in z['pieces']}
def pending(tag):return set(r['parts'][tag]['circular_candidates_pending'])
def spec(tag):
    markers=marked(tag)
    rings={i:tag+'-'+str(i) for i in pending(tag)}
    if tag=='seat':
        for ref,rows in r['links'].items():
            for pair in rows:
                i=pair['from'];j=pair['seat']
                if i in marked(ref):markers[j]='sub/'+marked(ref)[i]
                if i in pending(ref):rings[j]='sub/'+ref+'-'+str(i)
    return markers,rings
def probes(tag,shift):
    kind='seat' if tag=='staged' else tag
    sheet=r['parts'][kind]
    marks,rings=spec(kind)
    d=np.load(tmp/(kind+'-JT.npz'))
    v=d['xyz'];t=d['tri'];own=d['owner']
    scene=set(map(int,np.unique(own)))-{sheet['gun_candidate']}
    if tag=='staged':scene&=rail
    models={}
    for n in sorted(scene):
        ids,ix=np.unique(t[own==n].ravel(),return_inverse=True)
        vv=v[ids]
        if kind=='seat' and shift and n in rail:vv=vv+offset
        models[n]=(ob(vv,ix.reshape(-1,3)),vv.min(0),vv.max(0))
    return models,marks,rings
def clearance(a,b):
    output=fcl.DistanceResult()
    dist=float(fcl.distance(a,b,fcl.DistanceRequest(enable_nearest_points=True),output))
    assert math.isfinite(dist)
    return dist,[np.round(pt,5).tolist() for pt in output.nearest_points]
def role(k,tag):
    return bool(re.search({'part':r'_(JAW|PAD|STOP)$','seat':r'_(CRADLE|JAW|PAD|SIDE|BUTTON|STOP|SLIDE)$','staged':r'_(stop|rest|screw)$','tube':r'(_V_saddle|_clamp_shoe|_diag_tip|_button|_clock_clamp_shoe|_R[1-4]_pad)$'}[tag],k))
contacts=[];neighbors=[];counts={}
for tag in ['part','seat','staged','tube']:
    expects=set(read(tag+'-inspection')['names'])
    actual={}
    for labels,s in readstep(tmp/(tag+'-REVIEW-ONLY.stp')):
        name=next(k for k in labels if k in expects)
        verts,faces=s.tessellate(.015,.06)
        vv=np.array([pt.toTuple() for pt in verts])
        actual[name]=(ob(vv,np.array(faces)),vv.min(0),vv.max(0))
    assert set(actual)==expects
    counts[tag]=len(actual)
    for mode in (['review','pilot'] if tag in ('seat','staged') else ['review']):
        model,marks,rings=probes(tag,mode=='pilot')
        for name,(a,lo,hi) in actual.items():
            if not role(name,tag):continue
            def lower(n):
                _,l,h=model[n]
                return float(np.linalg.norm(np.maximum(np.maximum(l-hi,lo-h),0)))
            nearest={}
            for n in sorted(model,key=lower):
                group='ring' if n in rings else 'mark' if n in marks else 'other'
                if group in nearest and lower(n)>max(0.,nearest[group]['gap']):continue
                gap,pts=clearance(a,model[n][0])
                if group not in nearest or gap<nearest[group]['gap']:
                    nearest[group]=dict(index=n,name=rings.get(n,marks.get(n,'')),gap=gap,pair=pts)
            best=min(nearest,key=lambda z:nearest[z]['gap'])
            contacts.append(dict(station=tag,mode=mode,name=name,closest=best,nearest=nearest))
        for n,label in rings.items():
            if n not in model:continue
            obj,lo,hi=model[n]
            best=math.inf;member=None
            for name,(a,l,h) in actual.items():
                if np.linalg.norm(np.maximum(np.maximum(l-hi,lo-h),0))>=max(best,0.):continue
                val,pts=clearance(a,obj)
                if val<best:best=val;member=name;location=pts
            neighbors.append(dict(station=tag,mode=mode,ring=label,index=n,fixture=member,gap=best,pair=location))
save('contacts.json',contacts)
save('ring-gaps.json',neighbors)
obs=[c for c in contacts if c['mode']=='review']
def key(c):return [c['station'],c['name'],c['nearest'][c['closest']]['index'],c['nearest'][c['closest']]['gap']]
summary=dict(release=False,ref=origin,counts=counts,selected=len(obs),review_nearest_mark=[key(c) for c in obs if c['closest']!='other'],
    review_intersections=[key(c) for c in obs if c['nearest'][c['closest']]['gap']<=0],pilot_intersections=[key(c) for c in contacts if c['mode']=='pilot' and c['nearest'][c['closest']]['gap']<=0],
    uneven_gaps=[key(c) for c in obs if c['nearest']['other']['gap']>.10],limits='Frame links inherited by envelope association. Distance between display triangles and neutral STEP tooling only. Other does not prove a load-bearing product wall. Positive distance is not pressure, and nearest category does not establish process ownership. No tolerance, layer or strength sign-off.')
save('contact-summary.json',summary)
with (out/'contacts.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.writer(f);w.writerow(['工位','坐标假设','部件','最近类别','其它几何序号','其它几何距离mm','候选焊区','焊区距离mm','待定环形对象','环形距离mm'])
    for c in contacts:
        n=c['nearest']
        w.writerow([c['station'],c['mode'],c['name'],c['closest'],n['other']['index'],n['other']['gap'],n.get('mark',{}).get('name'),n.get('mark',{}).get('gap'),n.get('ring',{}).get('name'),n.get('ring',{}).get('gap')])
