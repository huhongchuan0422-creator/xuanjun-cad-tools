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
frame=P('inputs/2.prt').resolve()
assert sha(frame)=='a913ab4d392e04229a7c8d19123501b35dd1339d711c04490ae89665fc1f1414'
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

def jtread(src,tag):
    with olefile.OleFileIO(str(src)) as doc:
        for stream in ['DisplayJT','JT']:
            if not doc.exists(['UG_PART',stream]):continue
            blob=doc.openstream(['UG_PART',stream]).read()
            starts=[m.start() for m in re.finditer(rb'Version \d+\.\d+',blob)]+[len(blob)]
            reports=[]
            for i,b in enumerate(starts[:-1]):
                if i not in [0,1,5,18,19,20,36,40,64,65,len(starts)-2]:continue
                f=tmp/(tag+str(i)+'.jt')
                f.write_bytes(blob[b:starts[i+1]])
                j=f.with_suffix('.cadir.json')
                if j.exists():j.unlink()
                code,txt,err=call([cad,'dump',f,'-o',j],25)
                result={'idx':i,'version':blob[b:b+16].decode('ascii',errors='replace'),'bytes':f.stat().st_size,'returncode':code}
                if not j.exists():result['error']=safe(err[-180:])
                else:
                    result['output_bytes']=j.stat().st_size
                    store=json.loads(j.read_bytes())
                    if i==0: result['roots']=list(store)[:35]
                    def stats(o,path=''):
                        if isinstance(o,dict):
                            for k,v in o.items():
                                if isinstance(v,(list,dict)):stats(v,path+'.'+k)
                                if 'layer' in k.lower() and isinstance(v,(int,float)):result['layer']=v
                        if isinstance(o,list) and len(o)>0:
                            if len(o)>5 or any(k in path for k in ('tessell','position','mesh','indice','triangl','vertice','coord')):
                                result.setdefault('counts',{})[path]=len(o)
                            if isinstance(o[0],(dict,list)) and len(path)<135:stats(o[0],path+'[]')
                    stats(store)
                reports.append(result)
            save(tag+'-'+stream+'.json',reports)
root=P(__file__).resolve().parent
def analyze(f,tag):
    dest=(out/(tag+'-streams.json')).resolve()
    ret,txt,msg=call([sys.executable,root/'inventory.py',f,dest],260)
    if ret!=0:save(tag+'-error.json',{'returncode':ret,'note':safe(msg[-280:])})
    print(tag,ret,flush=True)
ref=tmp/'2-reference.prt'
from concurrent.futures import ThreadPoolExecutor
with ThreadPoolExecutor(max_workers=3) as pool:
    a=pool.submit(jtread,frame,'part');b=pool.submit(analyze,frame,'part')
    fetch('https://github.com/huhongchuan0422-creator/xuanjun-cad-tools/releases/download/ug10-2-source-v1/2-reference.prt',ref,'7fd2ceae74687d7963ce6d39c130b80932f4c64ee57def01c3a421e36cea0040')
    c=pool.submit(analyze,ref,'reference');d=pool.submit(jtread,ref,'reference')
    for t in (a,b,c,d):t.result()
