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
    try:r=sp.run([str(a) for a in args],capture_output=True,cwd=tmp,timeout=timeout,preexec_fn=limits)
    except sp.TimeoutExpired:return 124,"","timeout"
    return r.returncode,r.stdout.decode('utf8','replace'),r.stderr.decode('utf8','replace')
def save(n,v):
    (out/n).write_text(json.dumps(v,ensure_ascii=False,indent=1,default=str))
def safe(s):
    s=re.sub(r'(?:[A-Za-z]:[\\/]|/home/|wxid_|@)[^\n\r]+','[path]',s)
    return s.replace('\x00','')[:600]
frame=P('inputs/2.prt').resolve()
assert sha(frame)=='a913ab4d392e04229a7c8d19123501b35dd1339d711c04490ae89665fc1f1414'
(tmp/'deps.txt').write_text('xtopen==0.4.0 --hash=sha256:832456dd65ea0c9bf52e10f62805e8f1d98cace138627e85637343fa26a2f4cb\n')
sp.run([sys.executable,'-m','pip','install','-q','--no-deps','--require-hashes','-r',tmp/'deps.txt'],check=True)
sp.run([sys.executable,'-m','pip','install','-q','olefile==0.47','pillow==11.3.0'],check=True)
import olefile
from PIL import Image
import io

root=P(__file__).resolve().parent
def assess(f,tag):
    dest=(out/(tag+'-streams.json')).resolve()
    try:
        p=sp.run([sys.executable,root/'inventory.py',f,dest],capture_output=True,cwd=tmp,timeout=240)
        ret,s,msg=p.returncode,'',p.stderr.decode('utf8','replace')
    except sp.TimeoutExpired:ret,s,msg=124,'','timed out'
    if ret!=0: save(tag+'-status.json',{'returncode':ret,'note':safe(msg[-340:])})
    print(tag,ret,'inventory available',dest.exists(),flush=True)
ref=tmp/'2-reference.prt'
from concurrent.futures import ThreadPoolExecutor
with ThreadPoolExecutor(max_workers=2) as pool:
    first=pool.submit(assess,frame,'part')
    fetch('https://github.com/huhongchuan0422-creator/xuanjun-cad-tools/releases/download/ug10-2-source-v1/2-reference.prt',ref,'7fd2ceae74687d7963ce6d39c130b80932f4c64ee57def01c3a421e36cea0040')
    second=pool.submit(assess,ref,'reference')
    first.result();second.result()
