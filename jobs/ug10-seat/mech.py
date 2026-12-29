from pathlib import Path
import sys, json, importlib, numpy as np, cadquery as cq, fcl
from checks import make_fixture
tmp,out=map(Path,sys.argv[1:])
def mesh(v,t):
    b=fcl.BVHModel();b.beginModel(len(t),len(v));b.addSubModel(np.ascontiguousarray(v,dtype='float64'),np.ascontiguousarray(t,dtype='int32'));b.endModel()
    return b
r=json.loads((out/'regions.json').read_text())
for tag,k in [('part','part'),('seat','frame'),('tube','tube'),('staged','preop')]:
    name='seat' if tag=='staged' else tag
    d=np.load(tmp/(name+'-JT.npz'));v,tri,o=d['xyz'],d['tri'],d['owner']
    keep=o!=r['parts'][name]['gun_candidate']
    if tag=='staged':
        rail={10,35,57,74,98,125,127,134,145,147,158,173}
        rail.update(i for z in r['parts']['seat']['groups'] if z['id'] in ['S03','S04','S05','S08','S09','S13','S14','S15','S16','S19','S20'] for i in z['pieces'])
        keep=np.isin(o,list(rail))
    used,ix=np.unique(tri[keep].ravel(),return_inverse=True)
    make_fixture(importlib.import_module(k),tag,v[used],ix.reshape(-1,3),out,mesh)
