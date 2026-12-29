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
sp.run([sys.executable,'-m','pip','install','-q','scipy==1.16.3','vtk==9.5.2'],check=True)
"""Physical grouping screen for the three related workpieces. Preserve unassigned geometry."""
import sys, numpy as np, json,itertools,csv
from scipy.spatial import cKDTree
from scipy.optimize import linear_sum_assignment
from scipy.spatial.distance import cdist
from scipy.sparse.csgraph import connected_components
from pathlib import Path

datasets={}
for tag in ('part','tube','seat'):
    data=np.load(tmp/(tag+'-JT.npz'))
    v,t,o=data['xyz'],data['tri'],data['owner']
    ids=sorted(map(int,np.unique(o)))
    datasets[tag]={i:np.unique(v[t[o==i].ravel()],axis=0) for i in ids}
sources=[('part',65,66),('tube',23,24),('seat',196,197)]
for tag,g,n in sources:assert set(datasets[tag])==set(range(n)),(tag,len(datasets[tag]))
def box(v):return np.r_[v.min(axis=0),v.max(axis=0)]
def arr(vec):return np.round(np.array(vec),5).tolist()
def center(v):
    x=box(v);return (x[:3]+x[3:])*.5
def compare(group,skip):
    a=datasets[group];b=datasets['seat']
    idx=[i for i in a if i!=skip]
    az=[box(a[i]) for i in idx];bz=[box(b[i]) for i in b]
    costs=cdist(az,bz,metric='chebyshev')
    ri,ci=linear_sum_assignment(costs)
    rows=[]
    for row,col in zip(ri,ci):
        u=a[idx[row]];v=b[int(col)]
        ab=cKDTree(u).query(v)[0];ba=cKDTree(v).query(u)[0]
        rows.append({'from':idx[row],'seat':int(col),'envelope_max_delta':round(costs[row,col],6),
                   'sample_vertex_bidirectional_max':round(max(ab.max(),ba.max()),5),
                   'sample_vertex_bidirectional_rms':round(float(np.mean(np.r_[ab,ba]**2)**.5),6)})
    return rows
links={k:compare(k,g) for k,g,n in sources[:2]}
prior={x['seat'] for m in links.values() for x in m}
assert len(prior)==88 and 196 not in prior
assert max(x['envelope_max_delta'] for m in links.values() for x in m)<.25
import vtk,csv
from vtk.util.numpy_support import numpy_to_vtk,numpy_to_vtkIdTypeArray
raw={}
for tag in datasets:
    mesh=np.load(tmp/(tag+'-JT.npz'))
    raw[tag]={}
    for i in datasets[tag]:
        ids,ix=np.unique(mesh['tri'][mesh['owner']==i].ravel(),return_inverse=True)
        raw[tag][i]=(mesh['xyz'][ids],ix.reshape(-1,3))
def sample(q):
    vs,faces=q
    points=vs[faces]
    a,b,c=points.transpose(1,0,2)
    area=.5*np.linalg.norm(np.cross(b-a,c-a),axis=1)
    return np.unique(np.vstack([vs,(a+b)*.5,(b+c)*.5,(a+c)*.5,(a+b+c)/3]),axis=0),float(area.sum())
def locate(test,target):
    vs,tri=target
    cells=np.c_[np.full(len(tri),3,np.int64),tri].astype('int64').ravel()
    pts=vtk.vtkPoints();pts.SetData(numpy_to_vtk(np.ascontiguousarray(vs,dtype='float64'),deep=True))
    polygons=vtk.vtkCellArray();polygons.SetCells(len(tri),numpy_to_vtkIdTypeArray(cells,deep=True))
    pd=vtk.vtkPolyData();pd.SetPoints(pts);pd.SetPolys(polygons)
    index=vtk.vtkCellLocator();index.SetDataSet(pd);index.BuildLocator()
    distance=vtk.mutable(0.);cell=vtk.mutable(0);sub=vtk.mutable(0);hit=[0.,0.,0.]
    vals=[]
    for pt in test:
        index.FindClosestPoint(pt,hit,cell,sub,distance)
        vals.append(float(distance))
    ds=np.sqrt(np.maximum(0,vals))
    assert np.isfinite(ds).all()
    return [len(test),float(ds.max()),float(np.sqrt(np.mean(ds**2))),test[ds.argmax()].tolist()]
rows=[]
for tag,items in links.items():
    for link in items:
        i=link['from'];j=link['seat']
        source=raw[tag][i];target=raw['seat'][j]
        v,a=sample(source);w,b=sample(target)
        to=locate(v,target);back=locate(w,source)
        rows.append(dict(tag=tag,source_id=i,seat_id=j,source_area=a,seat_area=b,delta_area=abs(a-b),vertex_gap=link['sample_vertex_bidirectional_max'],max_surface_gap=max(to[1],back[1]),to=to,back=back))
assert len(rows)==len(set(t['seat_id'] for t in rows))==88
summary={}
for tag in links:
    group=[r for r in rows if r['tag']==tag]
    summary[tag]=dict(count=len(group),samples=sum(r['to'][0]+r['back'][0] for r in group),largest=max(group,key=lambda v:v['max_surface_gap']),largest_vertex=max(group,key=lambda v:v['vertex_gap']),more_than_0_1=sum(r['max_surface_gap']>.1 for r in group),more_than_0_25=sum(r['max_surface_gap']>.25 for r in group))
save('surface-audit.json',dict(release=False,summary=summary,scope='Untransformed product JT. Original envelope assignment, both directions at vertices, edge midpoints and triangle centroids. Sampled geometry only. No layer, feature class or welding sequence inference. Reporting bins in mm, not production tolerances.'))
save('matches.json',rows)
with (out/'index.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.writer(f);w.writerow(['来源','子件几何序号','座框几何序号','子件显示表面积mm2','座框显示表面积mm2','最大点对点mm','最大点对面mm','双向取样数'])
    for r in rows:w.writerow([r['tag'],r['source_id'],r['seat_id'],r['source_area'],r['seat_area'],r['vertex_gap'],r['max_surface_gap'],r['to'][0]+r['back'][0]])

# Compare each disputed display shell to both independent fixture assemblies
# at its original world coordinates. Trial rail shift does not apply to these IDs.
sp.run([sys.executable,'-m','pip','install','-q','cadquery==2.6.1','python-fcl==0.7.0.10','matplotlib==3.10.3'],check=True)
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

def ob(v,t):
    m=fcl.BVHModel();m.beginModel(len(t),len(v));m.addSubModel(np.asarray(v,dtype='float64'),np.asarray(t,dtype='int32'));m.endModel()
    return fcl.CollisionObject(m)
def scene(name):
    tmpfile=tmp/name
    fetch(base+'1d7ba9ff226fa69e0855ee18d0eaa722812da017/'+name,tmpfile,refs[name])
    models=[]
    for keys,s in readstep(tmpfile):
        label=next((k for k in reversed(keys) if k.startswith(('SF_','A1','A2','A3','S4','BASE'))),keys[-1])
        v,t=s.tessellate(.02,.08)
        models.append((label,ob([p.toTuple() for p in v],t)))
    return models
refs={"part-REVIEW-ONLY.stp":"c09ec44ff37f82d83f3527205dc02d35c9abefb9ce1f03deca8801370c3fcf8f","seat-REVIEW-ONLY.stp":"f06e592dbbf426a7889b354b9dcd17d444d9dec8ec7c03c2d67317ffdfc1535d"}
measure=[]
for name in refs:
    group=scene(name)
    checklist=name.split('-')[0]+'-inspection.json'
    fetch(base+'1d7ba9ff226fa69e0855ee18d0eaa722812da017/' + checklist,tmp/checklist,{"R16-compare.csv":"d13c243f81b3dea9538d0b15a44568838d56116af7b2684a747ffe863a101f61","S13-full.json":"c12b09f3bae0525d5abab397ab5bbb9e8dc6692b2ce2dfa4526a6e7365a59408","evaluation.json":"5c5e17687b7653a8295c49f1a362632d7094f6250324732ff2728cef4281a42c","part-REVIEW-ONLY.stp":"c09ec44ff37f82d83f3527205dc02d35c9abefb9ce1f03deca8801370c3fcf8f","part-inspection.json":"25c88c94df064b75898d733916cdf079cbbec9e4b32efa3e82fe16d0c125b12a","passive.json":"dbc29f8e403b77136bcb93c4bc72bf2c1d50c6f511f10d257e9978624227e462","regions.json":"1900d282598911f35ffc2efa38d61093f8529eb99948e6f97fd4fe6b375b2dc5","rocker.json":"66dd90a2ec950c2eabeff7eb35cd3f714b60b162c83fd1bed5b16f98cecaec5b","seat-REVIEW-ONLY.stp":"f06e592dbbf426a7889b354b9dcd17d444d9dec8ec7c03c2d67317ffdfc1535d","seat-inspection.json":"7a3c913efcc4617313186f0708d6dedf335a622771ec36bd8676dc186b50896a","sequence.json":"afb411fc4420078034c6ed6426bf56e828e4d6e032513b24850a808661a25caf","stage-evaluation.json":"4827ea8294b4352094298f6ed97d58ae4232f1a5c76c4e2083fe9e1f22270861","staged-REVIEW-ONLY.stp":"df153539be2211984f182eda440dad151ca1c5e8b047820adde919dc582e48c6","staged-inspection.json":"177d45e4e0302d922a173770b4c7e5077d5f42cf9e39d6576dd397e53cbaf70c","trial-datum.json":"32063157f8c9f12942d7933af19e3aa5a9014c7520e2c3841d49dea224e983a8","tube-REVIEW-ONLY.stp":"d281b8dd3ad6756fcbbbc6340e3736db2b314d789d6a95bb51225837c91dd636","tube-inspection.json":"713ad361b568a335fa1c5d6c8a156c37c49a4c74794b6c01be0b78b23dc090a2","tube-loads.json":"4c8a0fb9600a768c16896e25964768f45eff784d5db11423f93bf8934a198d61"}[checklist])
    assert len(group)==json.loads((tmp/checklist).read_text())['count']
    for link in rows:
        if link['tag']!='part' or link['max_surface_gap']<=.10:continue
        for k,i in [('part',link['source_id']),('seat',link['seat_id'])]:
            obj=ob(*raw[k][i])
            results=sorted((float(fcl.distance(obj,n,fcl.DistanceRequest(),fcl.DistanceResult())),label) for label,n in group)
            measure.append(dict(fixture=name,variant=k,index=i,closest=results[:3],hits=[name for d,name in results if d<=0]))
save('variant-fit.json',dict(release=False,ref=refs,scope='Static triangle-surface distance to R21c closed fixture. Original display coordinates, excluding gun, opening and product-product contacts. No solid identity or tolerance inferred.',checks=measure))
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
# Largest point-to-face discrepancy. Show actual open triangle edges rather
# than filling an inferred solid or smoothing across missing facets.
fig,axes=plt.subplots(3,1,figsize=(12,7.5),constrained_layout=True)
features={}
for tag,i,color in [('part',53,'#1763bd'),('seat',9,'#dd4a1c')]:
    vv,tt=raw[tag][i]
    uniq,inverse=np.unique(vv,axis=0,return_inverse=True)
    tri=inverse.ravel()[tt]
    e=np.vstack([tri[:,[0,1]],tri[:,[1,2]],tri[:,[0,2]]])
    edges,count=np.unique(np.sort(e,axis=1),axis=0,return_counts=True)
    features[tag]=dict(triangles=len(tt),boundary_edges=int((count==1).sum()),free_edge_length=float(np.linalg.norm(uniq[edges[count==1,1]]-uniq[edges[count==1,0]],axis=1).sum()))
    for ax,(i1,i2) in zip(axes,[(0,2),(0,1),(1,2)]):
        ax.add_collection(LineCollection(uniq[edges][:,:,[i1,i2]],lw=.8,alpha=.82,color=color,label=tag+' / '+str(i)))
        ax.autoscale();ax.set_aspect('equal',adjustable='box')
        ax.set_xlabel('XYZ'[i1]+' (mm)');ax.set_ylabel('XYZ'[i2]+' (mm)')
        ax.ticklabel_format(useOffset=False)
axes[0].legend(loc='upper left',bbox_to_anchor=(1,1))
fig.suptitle('Display JT overlay  |  raw product coordinates  |  review only')
fig.savefig(out/'surface-53-9.png',dpi=150)
save('topology.json',features)

sp.run([sys.executable,root/'section.py',tmp,out.resolve()],check=True)
