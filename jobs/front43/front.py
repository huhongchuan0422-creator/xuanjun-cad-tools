from pathlib import Path as P
import json,os,sys,subprocess,shutil
import numpy as np
import fcl,cadquery as cq
from scipy.spatial import cKDTree
sys.path.extend(['jobs/ug10-seat','jobs/verify30'])
import geometry,face42,assembly23,locator43,fixture43,inspect43
tag=sys.argv[1]
project='seat' if tag=='staged' else tag
tmp=P(os.environ['RUNNER_TEMP'])/'weld2'
out=P('out')
def read(n):return json.loads((tmp/(n+'.json')).read_text())
def mesh(v,t):
    b=fcl.BVHModel();b.beginModel(len(t),len(v));b.addSubModel(np.ascontiguousarray(v,dtype='float64'),np.ascontiguousarray(t,dtype='int32'));b.endModel();return b
data=np.load(tmp/(project+'-JT.npz'));v=data['xyz'];tri=data['tri'];owner=data['owner']
def subset(mask):
    ids,ix=np.unique(tri[mask].ravel(),return_inverse=True)
    return v[ids],ix.reshape(-1,3)
reg=read('regions')['parts'][project]
keys={i:j+1 for j,g in enumerate(reg['groups']) for i in g['pieces']}
gun=reg['gun_candidate']
gv,gt=subset(owner==gun)
p0,t0=subset(owner!=gun)
nearest=cKDTree(p0).query(gv)[0];start=gv[nearest.argmin()]
circle=np.unique(gv[np.linalg.norm(gv-start,axis=1)<2],axis=0)
assert len(circle)==17
local=gv-circle.mean(axis=0)
stock=np.isin(owner,read('sequence')['retained']) if tag=='staged' else owner!=gun
pv,pt=subset(stock)
poses=read('stage-evaluation' if tag=='staged' else 'evaluation')[project]['poses']
names=set(read(tag+'-inspection')['names'])
solids={}
for aliases,shape in geometry.readstep(tmp/(tag+'-REVIEW-ONLY.stp')):
    solids[next(n for n in reversed(aliases) if n in names)]=shape
assert set(solids)==names
face42.capture(tag,solids)
face42._export=lambda *args:dict(replaced_by='R66 assembly including new hardware')
study=face42.run(out,tag,pv,pt,owner[stock],keys,local,gt,poses,mesh,seam_first=True)
report=locator43.run(out,tag,study,local,gt,mesh)
hardware=fixture43.build(cq,tag,study,report,out)
inspection=inspect43.audit(tag,study,hardware,report,local,gt,mesh,out)
import travel65
travel65.run(tag,study,hardware,report,mesh,out,local,gt)
assembly=cq.Assembly(name=tag+'_R66_STUDY')
assembly.add(study['table'],name='BASE_R66')
for n,s in hardware.items():assembly.add(s,name=n)
work=tmp/('new_'+tag);work.mkdir(exist_ok=True)
assembly.export(str(work/(tag+'-REVIEW-ONLY.stp')),exportType='STEP')
count=sum(len(s.Solids()) for s in [study['table'],*hardware.values()])
(work/(tag+'-inspection.json')).write_text(json.dumps(dict(count=count)))
assembly23.embed(work,tag,study['pv'],study['pt'],local,gt,[study['zones'][0]],compact=True)
old=next(work.glob('*-ASSEMBLY.stp'))
new=out/(tag+'-R66-ASSEMBLY.stp')
shutil.copyfile(old,new);shutil.copyfile(old.with_suffix('.json'),new.with_suffix('.json'))
shutil.copyfile(work/(tag+'-inspection.json'),out/(tag+'-inspection.json'))
subprocess.run([sys.executable,'jobs/ug10-seat/reopen23.py',new],check=True)

