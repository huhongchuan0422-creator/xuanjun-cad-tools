"""B561 cloud-only precheck. Never publishes a production part."""
import hashlib,json,os,shutil,subprocess,sys
from pathlib import Path
if not (os.getenv('GITHUB_ACTIONS')=='true' and os.getenv('RUNNER_ENVIRONMENT')=='github-hosted'):
    raise RuntimeError('This job is for GitHub-hosted CAD checks only')
out=Path('out'); out.mkdir(exist_ok=True)
root=Path(__file__).resolve().parent
def digest(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()
assert digest('inputs/frame.stp')=='b69861eae7039e0007e4ddb32b7f87750ca8f92d7e5e54f5e17e923c3cf2e9f9'
assert digest('inputs/layout.html')=='38542312dbaa985d0cd3981547fc4012b3a32632ab5faaea18b426252b60cb61'
subprocess.run(['node',str(root/'stations.cjs')],check=True)
for name in ('build.vb','reopen.vb','run-nx.ps1','NOTES.md'):
    shutil.copyfile(root/name,out/name)
subprocess.run([sys.executable,'-m','pip','install','-q','--disable-pip-version-check','cadquery==2.6.1'],check=True)
import cadquery as cq
j=json.loads((out/'review.json').read_text())
raw=cq.importers.importStep('inputs/frame.stp').solids().vals()
assert len(raw)==49 and all(s.isValid() for s in raw)
def shape(p,local=False,sweep=0,cut=True):
    c=p['center'];s=p['size'];axis=p['axis']
    if local:
        c=[2597.492+c[2],c[0]-225.146,c[1]+303.094]
        axis=axis[2:]+axis[:2]
    if p['shape']=='C':
        d,h=s
        if sweep:assert axis==[1,0,0]
        pos=[x-a*(h/2+sweep) for x,a in zip(c,axis)]
        b=cq.Solid.makeCylinder(d/2,h+sweep,tuple(pos),tuple(axis))
    else:
        if local:s=s[2:]+s[:2]
        pos=[x-r/2 for x,r in zip(c,s)]
        pos[0]-=sweep
        b=cq.Solid.makeBox(s[0]+sweep,s[1],s[2],tuple(pos))
        if local and p['rot']:
            b=b.rotate(tuple(c),(c[0]+1,c[1],c[2]),p['rot']*180/3.141592653589793)
    if cut:
        assert not local
        tools=[]
        for mid,d,h,a in p['holes']:
            base=[x-n*h/2 for x,n in zip(mid,a)]
            tools.append(cq.Solid.makeCylinder(d/2,h,tuple(base),tuple(a)))
        if tools:b=b.cut(*tools)
    return b
def edges(s):
    b=s.BoundingBox()
    return (b.xmin,b.ymin,b.zmin,b.xmax,b.ymax,b.zmax)
def overlaps(a,b,t=.004):
    return all(a[i+3]>b[i]+t and b[i+3]>a[i]+t for i in range(3))
def penetration(a,b):
    cm=a.intersect(b)
    return sum(s.Volume() for s in cm.Solids())
src=[(k+1,s,edges(s)) for k,s in enumerate(raw)]
def withdrawal(which):
    blocked=[]
    for v in j[which]:
        if not any(v['name'].endswith('_'+x) for x in ('ARM','THRUST','SCREW','LOCK','SPINDLE','CAP','JAM')):continue
        prism=shape(v,local=True,sweep=260,cut=False)
        bb=edges(prism)
        for k,solid,other in src:
            if overlaps(bb,other):
                vol=penetration(prism,solid)
                if vol>0.001:blocked.append([v['name'],k,round(vol,5)])
    return blocked
report={'sourceSolids':49,'revision':'R02','nxVerified':False,'productionRelease':False,
        'priorOpenRisks':withdrawal('priorOpen'),'openRisks':withdrawal('opened'),
        'fixtureOverlap':[],'productOverlap':[],'closures':[]}
def record():
    (out/'interference.json').write_text(json.dumps(report,indent=2))
record()
built=[]
for p in j['closed']:
    item=shape(p)
    assert item.isValid() and len(item.Solids())==1 and item.Volume()>0,p['name']
    bb=edges(item)
    for name,old,b in built:
        if overlaps(b,bb):
            x=penetration(item,old)
            if x>0.001:report['fixtureOverlap'].append([p['name'],name,round(x,4)])
    for k,solid,other in src:
        if overlaps(bb,other):
            x=penetration(item,solid)
            if x>0.001:report['productOverlap'].append([p['name'],k,round(x,4)])
    built.append((p['name'],item,bb))
report['parts']=len(built)
record()
# The vertex/face comparison is a nominal setup check, not a functional datum approval.
for n in j['nodes']:
    for field in (('CONTACT','THRUST') if n['turn'] else ('BUTTON',)):
        name=n['id']+'_'+field
        part=next(s for key,s,bb in built if key==name)
        dist=part.distance(raw[n['body']-1])
        report['closures'].append([name,n['body'],round(dist,6)])
record()
# The complete swing occurs above W=61 after the initial vertical lift. A height test proves product clearance only.
assert max(e[3] for k,s,e in src)<2597.492+61
report['fullRotationMinimumVerticalMargin']=2597.492+61-max(e[3] for k,s,e in src)
record()
if report['fixtureOverlap'] or report['productOverlap'] or report['openRisks'] or any(x[-1]>.02 for x in report['closures']):
    raise RuntimeError('Candidate requires revision. See private geometric findings.')
(out/'checks.sha256').write_text('\n'.join(digest(out/n)+'  '+n for n in ('B561_R02.csv','build.vb','reopen.vb','interference.json'))+'\n')
print('Geometry precheck complete; native NX and process acceptance outstanding.')
