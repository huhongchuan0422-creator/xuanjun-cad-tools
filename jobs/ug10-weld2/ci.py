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
def profile(path,tag):
    data={}
    def record():save(tag+'-profile.json',data)
    with olefile.OleFileIO(str(path)) as ole:
        for k in ('JT','DisplayJT'):
            n=['UG_PART',k]
            if ole.exists(n):
                blob=ole.openstream(n).read()
                data[k]={'bytes':len(blob),'version_headers':len(re.findall(rb'Version\s+\d+\.\d+',blob))}
                if k=='JT' and blob.startswith(b'Version'):
                    (tmp/(tag+'.jt')).write_bytes(blob)
    record()
    for t,src in [('prt',path),('jt',tmp/(tag+'.jt'))]:
        if not src.exists():continue
        diag={};data[t]=diag
        output=tmp/(tag+'-'+t+'.cadir.json')
        code,txt,err=call([cad,'dump',src,'-o',output],180)
        diag['decode']=code
        diag['size']=output.stat().st_size if output.exists() else 0
        record()
        if code!=0:continue
        keycounts=collections.Counter()
        nested=collections.Counter()
        arrays=collections.Counter()
        layers=collections.Counter()
        with output.open('rb') as stream:
            for p,e,v in ijson.parse(stream):
                if e=='map_key':
                    if not p:keycounts[v]+=1
                    if (v in ('tessellations','bodies','curves','vertices','faces','points','triangles','positions','meshes','instances','layers','wires','solids','surface','layer','layer_index','layer_number','layer_id','geometries','shells','edges','items','representation_items','measurements','parts','components') and p.count('.')<=10):
                        nested[p+'.'+v]+=1
                    continue
                if 'layer' in p.lower() and e in ('number','string') and str(v).isdigit():layers[(p[:90]+'='+str(v)[:8])]+=1
                if p.endswith('.item') and e in ('start_map','start_array','number') and p.count('.')<=6:
                    arrays[p]+=1
        diag.update(keys=list(keycounts)[:65],interesting=dict(nested.most_common(42)),collections=dict(arrays.most_common(35)),layerfields=dict(layers.most_common(30)))
        record()
    print('Inspection complete:',tag,flush=True)
ref=tmp/'2-reference.prt'
from concurrent.futures import ThreadPoolExecutor
with ThreadPoolExecutor(max_workers=2) as pool:
    p=pool.submit(profile,frame,'part')
    fetch('https://github.com/huhongchuan0422-creator/xuanjun-cad-tools/releases/download/ug10-2-source-v1/2-reference.prt',ref,'7fd2ceae74687d7963ce6d39c130b80932f4c64ee57def01c3a421e36cea0040')
    q=pool.submit(profile,ref,'reference')
    p.result();q.result()
