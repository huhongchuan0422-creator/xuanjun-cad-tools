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
import base64
page=tmp/'review.html'
fetch('https://raw.githubusercontent.com/huhongchuan0422-creator/xuanjun-cad-tools/a62845079ed4df24bf8db7647e92e6574af4dcb1/UG10-weld-review.html',page,'cecaa679e4641605824a32adf4ee2bcb34fb1e3ba7343125d24aa359191c9cb2')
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
    for i in (1,2):
        pair=p.evaluate(P(__file__).with_name('phone.js').read_text(),i==2)
        for suffix,s in zip(['','-preview'],pair):
            dest=out/f'S13-0{i}{suffix}.jpg'
            dest.write_bytes(base64.b64decode(s))
            print(dest,dest.stat().st_size,sha(dest))
    assert not errors,errors
    b.close()
