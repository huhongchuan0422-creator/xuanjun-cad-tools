from pathlib import Path
import json,hashlib,os,subprocess,functools,concurrent.futures
assert os.environ['RUNNER_ENVIRONMENT']=='github-hosted'
source='5791d1428dcbac6f07431b14ac4657ed60b206f2'
base='https://raw.githubusercontent.com/huhongchuan0422-creator/xuanjun-cad-tools/'+source+'/'
tmp=Path(os.environ['RUNNER_TEMP'])/'r29'
tmp.mkdir(exist_ok=True)
out=Path('out')
out.mkdir(exist_ok=True)
def fetch(file):
    path=tmp/file
    if not path.exists():
        subprocess.run(['curl','-fsSL','--retry','3','--max-time','80',base+file,'-o',path],check=True)
    if file!='SHA256SUMS':
        assert hashlib.sha256(path.read_bytes()).hexdigest()==sums[file],file
    return path
sums={line.split('  ./')[1]:line[:64] for line in fetch('SHA256SUMS').read_text().splitlines()}
assert fetch('SOURCE').read_text().split()[0]=='4c750ac7597a58ec5c1da03de02004ee2434c7c6'
def read(name):
    return json.loads(fetch(name if name.endswith('.json') else name+'.json').read_text())
def save(name,d):
    (out/(name+'.json')).write_text(json.dumps(d,ensure_ascii=False,indent=2,allow_nan=False))
import geometry,bolts,air,retention
tags=['part','seat','staged','tube']
def check(tag):
    return geometry.check(tag,fetch(tag+'-REVIEW-ONLY.stp'),read)
result={'archive':source,'release':False}
for mod in [bolts,air,retention]:
    name=mod.__name__
    d=mod.run(read)
    save(name,d)
for tag in tags:
    d=check(tag)
    save(tag+'-verification',d)
    result[tag]=d['summary']
save('R30',result)
