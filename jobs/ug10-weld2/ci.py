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
def inspect(f,tag):
    data={'sha256':sha(f),'bytes':f.stat().st_size,'verifiedInNX':False}
    keep=[]
    with olefile.OleFileIO(str(f)) as ole:
        streams=ole.listdir()
        data['directoryCount']=len(streams)
        for i,k in enumerate(streams):
            n=ole.get_size(k)
            if re.search('UG_PART|[Pp]arasolid|[Pp]review|DisplayJT|[Ll]ayer|\\.jpg|\\.png|IAI|PARTITION|[Bb]od(y|ies)', '/'.join(k)):
                keep.append(['.'.join(k)[-64:],n])
            if 400<n<12_000_000:
                b=ole.openstream(k).read()
                if b[:3]==b'\xff\xd8\xff' or b.startswith(b'\x89PNG'):
                    try:
                        im=Image.open(io.BytesIO(b))
                        im.thumbnail((960,960))
                        im.convert('RGB').save(out/(tag+'-preview-'+str(i)+'.jpg'),quality=90)
                    except Exception:pass
        data['streams']=sorted(keep,key=lambda p:-p[1])[:32]
    save(tag+'.json',data)
    def attempt(key,args,timeout=75):
        ret,s,msg=call(args,timeout)
        info={'status':ret,'size':len(s),'note':safe(msg[-700:])}
        if ret==0:
            try:
                parsed=json.loads(s)
                if isinstance(parsed,dict):
                    info['keys']=list(parsed.keys())[:40]
                    if key=='xtinfo':
                        prt=parsed.get('prt',{})
                        ss=prt.get('streams',[])
                        info['prt']={k:v for k,v in prt.items() if k in ('container','stream_count','has_preview')}
                        info['prt']['first_streams']=ss[:15]
                        info['prt']['total_bodies']=sum(a.get('bodies') or 0 for a in ss)
                        info['prt']['total_faces']=sum(a.get('faces') or 0 for a in ss)
                    if key.startswith('xt'):
                        info['info']={k:v for k,v in parsed.items() if k in ('stream_count','container','has_preview','node_count','geometry','topology','counts','bbox','valid','stats','shape','errors') and len(str(v))<3200}
                    if key=='cad':
                        info['fields']={k:v for k,v in parsed.items() if len(str(v))<200 and re.search('layer|count|status|dialect|format|valid|kind|version',k,re.I)}
                        info['layerLines']=[safe(y)[:130] for y in s.splitlines() if 'layer' in y.lower()][:12]
            except Exception:info['description']=safe(s[:550])
        elif not msg:info['note']=safe(s[-550:])
        data[key]=info
        save(tag+'.json',data)
    attempt('xtinfo',['xtopen','info',f,'--json'])
    attempt('cad',[cad,'inspect',f,'--json'])
    attempt('xtvalidate',['xtopen','validate',f,'--stream','0','--json'])
    if tag=='part':
        attempt('cadMeasure',[cad,'measure',f,'--json'])
        attempt('cadFeatures',[cad,'query','features',f,'--json'])
    print(tag,'read status',data['xtinfo']['status'],data['cad']['status'])
inspect(frame,'part')
ref=tmp/'2-reference.prt'
url='https://github.com/huhongchuan0422-creator/xuanjun-cad-tools/releases/download/ug10-2-source-v1/2-reference.prt'
try:
    fetch(url,ref,'7fd2ceae74687d7963ce6d39c130b80932f4c64ee57def01c3a421e36cea0040')
except sp.CalledProcessError:
    print('Reference not yet published. Workpiece inspected.')
else:inspect(ref,'reference')
