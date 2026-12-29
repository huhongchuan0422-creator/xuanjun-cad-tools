"""Screen complete JT patches. These are geometric hypotheses; only NX can settle layer assignment."""
from pathlib import Path
import sys,json,itertools,math,collections
import numpy as np
from scipy.spatial import cKDTree
from scipy.sparse.csgraph import connected_components
from scipy.spatial.distance import cdist
base=Path(sys.argv[1]);out=Path(sys.argv[2])
def load(name):
    d=np.load(base/(name+'.npz'))
    return d['xyz'],d['tri'],d['owner']
p,tri,owner=load('part-DisplayJT')
def subset(i):
    return p[np.unique(tri[owner==i])]
ids=list(map(int,np.unique(owner)))
xyz={i:subset(i) for i in ids}
# The sets below were identified on the supplied file only. This is not a rule based on node order.
large={'rail':[33],'gun':[52],'lower':[25],'bracket':[54]}
candidates=[4,5,6,13,14,15,22,23,32,34,41,42,43,50,51,60,61,63]
other=sorted(set(ids)-set(sum(large.values(),[]))-set(candidates))
assert len(other)==44 and len(ids)==66
def cgroups(values,tol):
    distances=np.array([[np.min(cdist(xyz[i],xyz[j])) for i in values] for j in values])
    count,labels=connected_components(distances<=tol,directed=False)
    return [[values[i] for i in np.flatnonzero(labels==l)] for l in range(count)]
def envelope(ix):
    pts=np.concatenate([xyz[i] for i in ix]);mn=pts.min(axis=0);mx=pts.max(axis=0)
    return np.round(np.r_[mn,mx],4).tolist()
otherSets=cgroups(other,.10)
weldsets=sorted(cgroups(candidates,.10),key=lambda ids:envelope(ids)[0])
def vertex_sets(group):
    return p[tri[np.isin(owner,group)]]
def fc(group):
    return {c:len(cgroups(group,c)) for c in (.001,.01,.05,.1,.25,.5)}
facts={'source':'saved DisplayJT','layerVerification':False,'candidates':fc(candidates),'remaining':fc(other),
 'remaining_groups':[{'ids':a,'bounds':envelope(a)} for a in otherSets],
 'large_items':{k:envelope(g) for k,g in large.items()},'zones':[]}
from vtkmodules.vtkCommonCore import vtkPoints,reference
from vtkmodules.vtkCommonDataModel import vtkCellArray,vtkPolyData,vtkStaticCellLocator
from vtk.util.numpy_support import numpy_to_vtk,numpy_to_vtkIdTypeArray
def make(group):
    points=vtkPoints();points.SetData(numpy_to_vtk(p,deep=True))
    faces=vtkCellArray();faces.SetData(3,numpy_to_vtkIdTypeArray(np.ascontiguousarray(tri[np.isin(owner,group)],dtype='int64').ravel(),deep=True))
    surf=vtkPolyData();surf.SetPoints(points);surf.SetPolys(faces)
    loc=vtkStaticCellLocator();loc.SetDataSet(surf);loc.BuildLocator()
    return loc
def dist(loc,p):
    cp=[0.,0.,0.];cell=reference(0);sub=reference(0);d=reference(0.)
    loc.FindClosestPoint(p,cp,cell,sub,d)
    return math.sqrt(float(d))
def axial(i):
    a=xyz[i]
    mean=a.mean(axis=0)
    shape=np.linalg.svd(a-mean,full_matrices=False)
    return np.round(np.r_[mean,shape[2][0]],4).tolist()
parts=dict(large)
for i,a in enumerate(otherSets):parts['wire_group_'+str(i+1)]=a
locators={k:make(v) for k,v in parts.items()}
for i,a in enumerate(weldsets):
    verts=np.vstack([xyz[k] for k in a])
    vv=np.unique(np.round(verts,5),axis=0)
    mn=vv.min(axis=0);mx=vv.max(axis=0)
    dists={k:min(dist(l,v) for v in vv) for k,l in locators.items()}
    facts['zones'].append({'screening_only':'W%02d'%(i+1),'ids':a,'bounds':envelope(a),'external_span':np.round(mx-mn,3).tolist(),'box_center':np.round((mn+mx)/2,4).tolist(),
       'mesh_proximity':[[k,round(d,5)] for k,d in sorted(dists.items(),key=lambda kv:kv[1])[:4]],'principal_axis_hints':[axial(j) for j in a]})
assert sorted(sum(weldsets,[])+sum(parts.values(),[]))==ids
facts['assignedMeshCount']=len(ids)
facts['gun_to_candidates_mm']=[next((x[1] for x in s['mesh_proximity'] if x[0]=='gun'),None) for s in facts['zones']]
(out/'zone-check.json').write_text(json.dumps(facts,ensure_ascii=False,indent=1))
print('Screening',len(ids),len(weldsets),len(otherSets))
