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

DIRECTIONS=[(0.,1.,0.),(1.,0.,0.),(-1.,0.,0.),(0.,-1.,0.)]
gmesh=mesh(gv,gt)
def free(p,m=M):
    return not mask(fcl.CollisionObject(gmesh,fcl.Transform(m,p)))
def block(p,q,m=M):
    return mask(tool(gv@m.T+p,q-p))
def line(p,q,m=M):
    for a in (.5,1.,.25,.75,.125,.375,.625,.875,.0625,.9375):
        if not free(p+(q-p)*a,m):return False
    return not block(p,q,m)
def outside(Q,p):
    start=Q+p
    return (start[:,0].max()<1000 or start[:,1].min()>755 or start[:,0].min()>1865 or start[:,1].max()<5 or start[:,2].max()<-75)
def fallback(p,m):
    rel=gv@m.T
    for delta in ([0,780.,0],[840.,0,0],[-840.,0,0],[0,-930.,0]):
        q=p+delta
        if outside(rel,q) and line(p,q,m):return q
def direct(m,d,length):
    p=tip+length*d
    if not all(line(tip+T*x,p,m) for x in (lo,hi,0.)):return None
    return p
def proof(p,m,d,path):
    full=[]
    for start in (lo,hi,0.):
        way=np.array([tip+start*T]+path)
        checks=[]
        for a,b in zip(way,way[1:]):
            V=gv@m.T+a
            obs0=tool(V,b-a)
            checks.append(dict(hit=mask(obs0),gaps=gaps(obs0),body_gap=gaps(tool(V,b-a,True)),distance=np.linalg.norm(b-a)))
        full.append(dict(offset=start,tip_path=way.tolist(),legs=checks))
    return full
def finish(path,m):
    q=path[-1].copy()
    q[2]=-85.-(gv@m.T)[:,2].max()
    if line(path[-1],q,m):path=path+[q]
    return path
fetch(base+'5bb525a4d6ae8eb1e879347a076775dad4e38444/discovery.json',tmp/'discovery.json','3636aabdce9b6fb537e7af5257342d8c238d3c9f9fcfca4e910da2578def9f8b')
oldpath=load('discovery')[0]['proof'][2]['tip_path']
oldleg=np.array(oldpath[1:])
# Keep transverse work angle, tip registration and seam endpoints fixed.
route=[]
for lean in [-10,-12,-8,-14,-16,-18,-6,-4,-20]:
    for spin in [0]+[v for i in range(1,11) for v in (i,-i)]:
        d,m,Q=pose(lean,spin)
        if any(not free(tip+t*T,m) for t in (lo,hi,0.)):continue
        sweep=tool(Q+T*lo,T*(hi-lo))
        if mask(sweep):continue
        traverse=gaps(sweep);bare=gaps(tool(Q+T*lo,T*(hi-lo),True))
        if min(traverse)<.13:continue
        route.append(dict(lean=lean,spin=spin,nonwire=bare,traverse=traverse))
save('angles.json',route)
candidates=[]
def checkroute(lean,spin,legs):
    d,m,Q=pose(lean,spin)
    rows=[]
    V=Q+lo*T
    for a,b in [(tip+T*lo,tip+T*hi)]+[(tip+T*t,legs[0]) for t in (lo,0.,hi)]+list(zip(legs,legs[1:])):
        vertices=gv@m.T+a
        full=tool(vertices,b-a)
        if mask(full):return None
        rows.append([*gaps(full),*gaps(tool(vertices,b-a,True))])
    return np.array(rows)
def route_data(lean,spin,legs,test):
    d,m,Q=pose(lean,spin)
    return dict(lean=lean,spin=spin,path=legs.tolist(),matrix=m.tolist(),axis=d.tolist(),clearance=test.tolist(),
                bare=float(test[:,2:].min()),fixture=float(test[:,1].min()),work=float(test[:,0].min()),access=float(test[4:,:2].min()))
baseline=checkroute(-10,0,oldleg)
assert baseline is not None
initial=route_data(-10,0,oldleg,baseline)
save('baseline.json',initial)
candidates=[initial]
for r0 in sorted(route,key=lambda row:-min(row['nonwire'])):
    spin=r0['spin'];lean=r0['lean']
    d,m,Q=pose(lean,spin)
    if min(r0['nonwire'])<=max(x['bare'] for x in candidates):continue
    legs=oldleg.copy()
    legs[-1,2]=min(legs[-1,2],-85.-(Q-tip)[:,2].max())
    for lead0 in [40.,30.,50.]:
        legs[0]=tip+lead0*d
        for offset in ([0,0,0],[0,0,-6],[0,0,6],[10,0,-6],[-10,0,6]):
            legs[1]=oldleg[1]+offset
            if not all(free(x,m) for x in legs[:3]):continue
            if any(not free((a+b)/2,m) for a,b in zip(legs,legs[1:])):continue
            outcome=checkroute(lean,spin,legs)
            if outcome is None:continue
            candidate=route_data(lean,spin,legs,outcome)
            if candidate['access']>=2 and candidate['work']>=.15:
                candidates.append(candidate)
                break
        if candidates[-1]['lean']==lean and candidates[-1]['spin']==spin:break
    if monotonic()-clock>295:break
top=max(candidates,key=lambda x:(x['bare'],x['access']))
legs=np.array(top['path'])
for step in (6.,3.):
    if monotonic()-clock>320:break
    for dx,dy,dz in [(0,0,step),(0,0,-step),(step,0,0),(-step,0,0),(0,step,0),(0,-step,0)]:
        proposal=np.array(top['path']);proposal[1]+=[dx,dy,dz]
        outcome=checkroute(top['lean'],top['spin'],proposal)
        if outcome is None:continue
        item=route_data(top['lean'],top['spin'],proposal,outcome)
        if item['bare']>=top['bare']-.00001 and item['access']>top['access']:top=item
m=np.array(top['matrix']);d=np.array(top['axis'])
path=[np.array(s) for s in top['path']]
verified=proof(path[0],m,d,path)
assert all(not any(t['hit'] for t in r['legs']) for r in verified)
park=path[-1]+gv@m.T
assert park[:,2].max()<=-79.
assert (path[-2]+gv@m.T)[:,1].min()>fv[:,1].max()
check_angle=math.degrees(math.acos(np.clip(unit(d-d.dot(T)*T)@unit(A-A.dot(T)*T),-1,1)))
assert check_angle<.001
final=dict(release=False,scope='S13 candidate. Full display gun at fixed rotation in R20c, parked below rear edge. No robot arm, cable bundle, cell table or welding parameters.',datum=load('trial-datum'),old=initial,best=top,projected_angle_change_deg=check_angle,park_top=float(park[:,2].max()),work_angle=phase['work_angle'],found=len(candidates),proof=verified)
save('final.json',final)
with (out/'route-review.csv').open('w',newline='') as f:
    w=csv.writer(f);w.writerow(['geometric_review_only','X_mm','Y_mm','Z_mm','axisX','axisY','axisZ'])
    for name,p in zip(['outside_low','behind_table','under_frame','approach','start','finish','approach','under_frame','behind_table','outside_low'],list(reversed(path))+[tip+lo*T,tip+hi*T]+path):
        w.writerow([name,*p,*d])
def illustrate():
    import matplotlib
    matplotlib.use('Agg')
    from matplotlib.collections import PolyCollection
    from matplotlib.font_manager import FontProperties
    from matplotlib.patches import FancyBboxPatch
    import matplotlib.pyplot as plt
    import glob
    fonts=glob.glob('/usr/share/fonts/**/NotoSansCJK-Regular.ttc',recursive=True)
    if not fonts:
        sp.run(['sudo','apt-get','install','-y','fonts-noto-cjk'],check=True)
        fonts=glob.glob('/usr/share/fonts/**/NotoSansCJK-Regular.ttc',recursive=True)
    cn=FontProperties(fname=fonts[0])
    fig=plt.figure(figsize=(14,9),facecolor='#f4f7fa')
    ax=fig.add_axes([.05,.20,.91,.62])
    def caption(x,y,label,size,color):
        fig.text(x,y,label,fontproperties=cn,fontsize=size,color=color)
    caption(.055,.924,'座框 S13   从工件下方进枪',26,'#17395c')
    caption(.055,.871,'从底板后缘外侧升起，沿座框下方斜向靠近焊缝。图中绿线为枪尖到焊缝中点的路线。',15,'#314e66')
    local=gv@m.T
    track=np.array(verified[2]['tip_path'])[::-1]
    def draw(vv,tt,ink,order):
        poly=PolyCollection(vv[tt][:,:,[1,2]],edgecolors='none',facecolors=ink,zorder=order)
        ax.add_collection(poly)
    for k,(vv,tt) in fixed.items():draw(vv,tt,'#bdcfdc',1)
    draw(pv,pt,'#637e97',2)
    draw(local+tip,gt,'#db6418',3)
    draw(local+track[0],gt,'#12816b',3)
    ax.plot(track[:,1],track[:,2],color='#005445',lw=3.4,zorder=8)
    for i,(a,b) in enumerate(zip(track,track[1:])):
        f=a*.47+b*.53
        ax.annotate('',xy=(f[1],f[2]),xytext=(a[1],a[2]),arrowprops=dict(arrowstyle='-|>',mutation_scale=20,lw=2.5,color='#005445'),zorder=10)
    for i,(p,txt,position) in enumerate(zip(track,['1　低位待机','2　绕过底板后缘','3　进入座框下方','4　斜向靠近','5　S13 焊缝中点'],[(540,-172),(950,46),(740,274),(493,290),(200,270)])):
        ax.scatter([p[1]],[p[2]],color='#bc3023' if i==4 else '#005445',edgecolor='white',s=100,zorder=11)
        ax.annotate(txt,xy=(p[1],p[2]),xytext=position,ha='center',va='center',fontproperties=cn,fontsize=12.5,
            bbox=dict(boxstyle='round,pad=.28',fc='#fff',ec='#c4d0db'),color='#a02c13' if i==4 else '#123952',
            arrowprops=dict(arrowstyle='-',color='#173b54',lw=1.35),zorder=9)
    ax.set_xlim(10,1250);ax.set_ylim(-247,325);ax.set_aspect('equal')
    ax.tick_params(colors='#627388');ax.set_ylabel('Z  /  mm',labelpad=4);ax.set_xlabel('Y  /  mm',labelpad=2)
    ax.grid(True,color='#eef1f4',linewidth=.8);ax.set_axisbelow(True)
    for spine in ax.spines.values():spine.set_edgecolor('#d3dce4')
    caption(.055,.116,'工作角约 45°       枪身至产品最小间隙 %.2f mm       枪身至夹具最小间隙 %.2f mm'%(min(t[2] for t in top['clearance']),top['fixture']),15,'#123952')
    caption(.055,.063,'橙色为焊接姿态，绿色为待机姿态。间隙计算排除估算焊丝。二维投影有遮叠，未核机器人、线缆和实机。',12,'#546475')
    fig.savefig(out/'S13-review.png',dpi=160)
illustrate()
