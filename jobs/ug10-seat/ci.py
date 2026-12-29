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
sp.run([sys.executable,root/'poses.py',tmp,out.resolve()],check=True)

import base64
refs={}
for key,rev,file,digest in [
 ('part','29d9a73d9b0b8b641380e08d7b200365bfd965e9','reference-JT-ax.jpg','cc6ea7090ea94f5a57b9ddaaea05d0713aa4a2090a4608a932019c26025cd798'),
 ('seat','d61bd6a0f6fa80c125db94b699a7d18a2a9225eb','seat-reference-JT-ax.jpg','1d220ae8a786dddd5474b7f08b52e3038e3645ae477d448a9aaf8ca524bed5fe'),
 ('tube','16d75d5cf08c823ffed8a1b1dad16e144bb127ce','tube-reference-JT-ax.jpg','24614ee59f3249e776d6a8d04397c84af4a2b98a101aa8c6e9fe9ee3be9598c1')]:
    fetch('https://raw.githubusercontent.com/huhongchuan0422-creator/xuanjun-cad-tools/'+rev+'/'+file,tmp/file,digest)
    refs[key]='data:image/jpeg;base64,'+base64.b64encode((tmp/file).read_bytes()).decode()
sp.run(['npm','install','--prefix',tmp/'ui','--ignore-scripts','--no-audit','--no-fund','three@0.159.0'],check=True)
lib=tmp/'ui/node_modules/three'
js='/*\n'+(lib/'LICENSE').read_text()+'\n*/\n'+(lib/'build/three.min.js').read_text()
page=out/'UG10-weld-review.html'
page.write_text(page.read_text().replace('/*THREE*/',js.replace('</script',r'<\/script')).replace('/*REFS*/{}',json.dumps(refs)))
print('REVIEW',page.stat().st_size,sha(page),flush=True)
sp.run([sys.executable,'-m','pip','install','-q','playwright==1.52.0'],check=True)
sp.run(['sudo','apt-get','install','-y','--no-install-recommends','fonts-noto-cjk'],check=True)
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=shutil.which('google-chrome'),args=['--no-sandbox','--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader'])
    p=b.new_page(viewport={'width':1340,'height':920})
    errors=[]
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.goto(page.resolve().as_uri())
    assert p.get_attribute('body','data-ready')=='1',(errors,p.inner_text('#err'))
    for k,n in [('part',6),('seat',28),('tube',6)]:
        p.click('#nav button[data-key='+k+']')
        assert p.locator('#grid button').count()==n
        p.wait_for_function('document.querySelector("#reference").naturalWidth>100')
        p.evaluate('''()=>{for(let btn of document.querySelectorAll('#grid button')){btn.click();if(!document.getElementById('caption').textContent.includes(btn.textContent))throw Error('selection')}}''')
        if k=='part':
            p.evaluate("""()=>{for(let btn of document.querySelectorAll('#grid button')){btn.click();for(let j=1;j<=3;j++){document.querySelectorAll('#pieces button')[j].click();if(!document.querySelector('#pieceinfo').textContent.includes('mm'))throw Error('missing piece')}}}""")
            p.click('#grid button:nth-child(5)')
            p.click('.pose[data-pos="-1"]')
            p.click('#focus')
            p.screenshot(type='jpeg',path=out/'proof-tip.jpg',quality=88)
            p.click('#iso')
        p.locator('#step').fill('36')
        assert '36 mm' in p.inner_text('#sample')
        for i in [-1,5,10,15,20,25,60,0]:p.click('.pose[data-pos="'+str(i)+'"]')
        p.screenshot(type='jpeg',path=out/('proof-'+k+'.jpg'),quality=82)
    p.set_viewport_size({'width':390,'height':844})
    p.click('#focus')
    p.screenshot(type='jpeg',path=out/'proof-phone.jpg',quality=78)
    assert not errors,errors
    b.close()
