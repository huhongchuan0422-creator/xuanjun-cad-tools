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
import xtopen as xt
from xtopen.prt import extract_prt
archive=extract_prt(frame.read_bytes())
for s in archive.streams:
    if s.index not in (2,12,188):continue
    m=xt.extract_brep(xt.parse_xb(s.raw_xb))
    def info(x):
        if isinstance(x,dict):return x
        return {k:getattr(x,k) for k in dir(x) if not k.startswith('_') and not callable(getattr(x,k))}
    data={k:info(next(iter(getattr(m,k).values()))) for k in ['faces','vertices','edges','curves']}
    data['cyl']=info(next(x for x in m.faces.values() if x.surface_type=='cylinder'))
    data['plane']=info(next(x for x in m.faces.values() if x.surface_type=='plane'))
    data['points']=[str(x) for x in m.vertices.values()][:70]
    (out/f'probe{s.index}.json').write_text(json.dumps(data,default=str))
