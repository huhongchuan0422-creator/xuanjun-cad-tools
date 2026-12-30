from pathlib import Path
import json,hashlib,os,subprocess
assert os.environ['RUNNER_ENVIRONMENT']=='github-hosted'
source='15a241485307280c6b2a2488c360f77d50463510'
base='https://raw.githubusercontent.com/huhongchuan0422-creator/xuanjun-cad-tools/'+source+'/'
tmp=Path(os.environ['RUNNER_TEMP'])/'r31'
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
assert fetch('SOURCE').read_text().split()[0]=='c58ca16b6339bb2816d78ee7937af9c54278228f'
def read(name):
    return json.loads(fetch(name if name.endswith('.json') else name+'.json').read_text())
def save(name,d):
    (out/(name+'.json')).write_text(json.dumps(d,ensure_ascii=False,indent=2,allow_nan=False))
import sys
sys.path.append(str(Path(__file__).resolve().parents[1]/'verify30'))
import geometry,holding,diagonal,airfit
import cadquery as cq
solids={}
names=set(read('tube-inspection')['names'])
for aliases,shape in geometry.readstep(fetch('tube-REVIEW-ONLY.stp')):
    key=next(n for n in reversed(aliases) if n in names)
    assert key not in solids
    solids[key]=shape
assert set(solids)==names
save('holding',holding.run(read))
save('diagonal',diagonal.run(cq,dict(solids),read,out))
save('airfit',airfit.run(cq,dict(solids),read,out))
save('inventory',{p.name:[p.stat().st_size,hashlib.sha256(p.read_bytes()).hexdigest()] for p in out.iterdir() if p.is_file()})
