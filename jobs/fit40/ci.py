from pathlib import Path
import json,hashlib,os,subprocess
assert os.environ['RUNNER_ENVIRONMENT']=='github-hosted'
source='ec71f6a1970a1c0b2bf0c5e713f26c713ae0670b'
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
assert fetch('SOURCE').read_text().split()[0]=='21d28c88f8918f375ff40600e0d63597fd335e5a'
def read(name):
    return json.loads(fetch(name if name.endswith('.json') else name+'.json').read_text())
def save(name,d):
    (out/(name+'.json')).write_text(json.dumps(d,ensure_ascii=False,indent=2,allow_nan=False))
import sys
sys.path.append(str(Path(__file__).resolve().parents[1]/'verify30'))
import geometry
from cadquery import Solid
import math
# Cross-sample designation only. No assignment to individual stations inferred.
catalog='https://airtac-samux.com/wp-content/uploads/2024/05/JIS-Cylinder-ACQ-Series-202402270321500666.pdf#page=3'
result=dict(release=False,catalog=catalog,study='ACQS-50X50',stations={},
    scope='Two body boxes at the archived mounting face. No change to contact or clamp force. Port, fitting, mounting clearance, rod coupling and hose space require real vendor geometry.',
    dimensions_mm=dict(bore=50,stroke=50,rod=20,body_length=90.5,total_length=98.5,B=64,BA=71))
for tag in ['part','seat','staged','tube']:
    names=set(read(tag+'-inspection')['names'])
    solids={}
    for aliases,shape in geometry.readstep(fetch(tag+'-REVIEW-ONLY.stp')):
        key=next(n for n in reversed(aliases) if n in names)
        assert key not in solids
        solids[key]=shape
    assert set(solids)==names
    boxes={n:s.BoundingBox() for n,s in solids.items()}
    results=[]
    result['stations'][tag]=results
    proposed={}
    for row in read(tag+'-airtac24')['cylinders']:
        old=row['source']
        name=old['barrel']
        rec=dict(name=name)
        results.append(rec)
        if not row.get('candidate'):
            rec.update(unclassified='No coaxial mount defined. Check the independent diagonal mechanism.')
            continue
        x=row['front_assumption_mm']
        a=old['retract_axis']
        i=next(i for i,v in enumerate(a) if v)
        rec.update(stroke_delta=50-old['design_stroke_mm'],rod_delta=20-old['rod_mm'],
                   bore_delta=50-old['bore_mm'],front=x,axis=a,boxes=[])
        for size in [64.,71.]:
            dims=[size]*3
            dims[i]=90.5
            lo=[u-v/2 for u,v in zip(x,dims)]
            lo[i]=x[i]+min(0,90.5*a[i])
            body=Solid.makeBox(*dims,tuple(lo))
            hits={}
            for n,bb in boxes.items():
                if n in (name,old['ram']):continue
                if any(getattr(bb,d+'min')>lo[j]+dims[j] or getattr(bb,d+'max')<lo[j] for j,d in enumerate('xyz')):continue
                v=sum(abs(z.Volume()) for z in body.intersect(solids[n]).Solids())
                assert math.isfinite(v)
                if v>.001:hits[n]=round(v,5)
            rec['boxes'].append(dict(width=size,overlap=hits))
            if size==71:proposed[name]=body
        rec['installation_verified']=False
    from itertools import combinations
    pairs=[]
    for (n,s),(k,q) in combinations(proposed.items(),2):
        v=sum(abs(z.Volume()) for z in s.intersect(q).Solids())
        if v>.001:pairs.append([n,k,v])
    result.setdefault('pair_overlap',{})[tag]=pairs
    save('ACQS-study',result)
save('index',dict(source=source,bytes=(out/'ACQS-study.json').stat().st_size,sha256=hashlib.sha256((out/'ACQS-study.json').read_bytes()).hexdigest()))
