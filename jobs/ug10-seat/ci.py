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
fetch(base+'ad244c874f4b26c8397b4b70e71860ffc09cd70a/inputs/2.prt',tmp/'2.prt','a913ab4d392e04229a7c8d19123501b35dd1339d711c04490ae89665fc1f1414')
fetch(base+'5f4ab54deab8a1749823926917ed561b19d0eeaf/inputs/tube.prt',tmp/'tube.prt','1dd61ff5cb81af17807ec2e80861a8aba82785976df39cba8b285d69cbe27bb0')
fetch(base+'29d9a73d9b0b8b641380e08d7b200365bfd965e9/part-DisplayJT-mesh.json',tmp/'part-display.json','9f5d2595e422598d01b33d1601ff4ad8a80b70575bbc3b17a1a45e849d6be060')
for name,path in [('part',tmp/'2.prt'),('tube',tmp/'tube.prt'),('seat',frame)]:gather(path,name)
sp.run([sys.executable,'-m','pip','install','-q','scipy==1.16.3','vtk==9.5.2'],check=True)
sp.run([sys.executable,root/'regions.py',tmp,out.resolve()],check=True)
sp.run([sys.executable,root/'detail.py',tmp,out.resolve()],check=True)
sp.run([sys.executable,'-m','pip','install','-q','python-fcl==0.7.0.10'],check=True)
sp.run([sys.executable,'-m','pip','install','-q','cadquery==2.6.1'],check=True)
fetch(base+'dadf28d22a9b87bff42efe05f516a0b2559e4a68/evaluation.json',tmp/'prior.json','e0b7ae20c1dc2f4f7121bb049f05a13453e730ca15024763a46f94efa9ccf703')
sp.run([sys.executable,'-m','pip','install','-q','shapely==2.1.2'],check=True)
fetch(base+'1f9fc3cd72cc8b3954ac9ca27fd05d3c2a3a9dec/joint.json',tmp/'r07-joint.json','1ea01ab39494f9da4f4293449344b65ce266d209a4aa8e751e4168758d1fcb9e')
sp.run([sys.executable,root/'datum.py',tmp,out.resolve()],check=True)
sp.run([sys.executable,root/'assembly.py',tmp,out.resolve()],check=True)
sp.run([sys.executable,root/'stage.py',tmp,out.resolve()],check=True)
sp.run([sys.executable,root/'report.py',out.resolve()],check=True)
sp.run([sys.executable,root/'thermal.py',tmp,out.resolve()],check=True)
sp.run(['sudo','apt-get','install','-y','libglu1-mesa'],check=True)
sp.run([sys.executable,'-m','pip','install','-q','gmsh==4.13.1','scikit-fem==11.0.0'],check=True)
sp.run([sys.executable,root/'elastic.py',tmp,out.resolve()],check=True,env=dict(os.environ,OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1'))
sp.run([sys.executable,root/'backstop.py'],check=True)
fetch(base+'9a2cd6d5cc080db5a5c69230b83164002ea57f22/unbalance.json',tmp/'r10.json','b515c6f71ecf5690a5934389eaaff1c96102bac42e2b41bc11cb66502a1c388c')
sp.run([sys.executable,root/'balance11.py',tmp],check=True)
fetch(base+'0ea9219452dcccce8c7987526efe6bf1b2ae2776/R11-loads.csv',tmp/'r11-loads.csv','02af83939e13c6f8f2d7a7fdaa1f3f295cf6614594e40d8f8ca8a5ba26891bf1')
sp.run([sys.executable,root/'holding.py',tmp],check=True)
sp.run([sys.executable,root/'faults.py'],check=True)
fetch(base+'47b21bbbc75b09ff54bb41d653d97028777dd456/R13-compare.csv',tmp/'original.csv','11566767535db0870a07436bbd365eca1b2a66796231d01192a8554064df2da8')
fetch(base+'b311a6bf0c0e85b945994c17946ad19ef611f8a4/sensitivity14.json',tmp/'factor14.json','3c99e521d428de1ec636ab6a9bc71c5eb565d627a9e8ba8943e3b63be2cf438a')
fetch(base+'b311a6bf0c0e85b945994c17946ad19ef611f8a4/unbalance.json',tmp/'inputs14.json','1ad03d0fc13e01dbd0c87a8f9f999f13e2a3ac50b234a775de3d2c2893d1592a')
sp.run([sys.executable,root/'r15.py',tmp],check=True)
