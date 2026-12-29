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
(tmp/'deps.txt').write_text('xtopen==0.4.0 --hash=sha256:832456dd65ea0c9bf52e10f62805e8f1d98cace138627e85637343fa26a2f4cb\n')
sp.run([sys.executable,'-m','pip','install','-q','--no-deps','--require-hashes','-r',tmp/'deps.txt'],check=True)
sp.run([sys.executable,'-m','pip','install','-q','olefile==0.47','pillow==11.3.0'],check=True)
import olefile
from PIL import Image
import io

sp.run([sys.executable,'-m','pip','install','-q','ijson==3.4.0.post0','numpy==2.3.4'],check=True)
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
(out/'walls.json').write_text(json.dumps([[i,ar(n),d,b-a,y0,y1] for i,n,d,w,a,b,y0,y1 in planes]))
for k in [2,188]:
    m=models[k];results=[];near=[]
    for idx,(p,q,t) in edges(m).items():
        if min(p[0],q[0])>1275 or max(p[0],q[0])<1235 or max(p[2],q[2])<198:continue
        for i,n,d,w,lo,hi,y0,y1 in planes:
            x=float(p@n-d);y=float(q@n-d)
            if x*y>=0:continue
            root=p+x/(x-y)*(q-p)
            margin=min(root@w-lo,hi-root@w,root[1]-y0,y1-root[1])
            if margin<0:continue
            results.append([idx,t,i,ar(root),round(float(margin),5),round(x,6),round(y,6),ar(p),ar(q)])
        near.append([idx,t,ar(p),ar(q)])
    (out/f'hits{k}.json').write_text(json.dumps(results))
    (out/f'near{k}.json').write_text(json.dumps(near))
