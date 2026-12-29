import sys,json,numpy as np
from pathlib import Path
from scipy.spatial import cKDTree
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
tmp,out=map(Path,sys.argv[1:])
r=json.loads((out/'regions.json').read_text())
def arr(a):return np.round(a,5).tolist()
allinfo={}
for k in ['part','seat','tube']:
 d=np.load(tmp/(k+'-JT.npz'));v,t,o=d['xyz'],d['tri'],d['owner']
 p=r['parts'][k];g=p['gun_candidate']
 data={i:np.unique(v[t[o==i].ravel()],axis=0) for i in range(g+1)}
 tree=cKDTree(np.concatenate([data[i] for i in range(g)]))
 gv,ind=np.unique(v[t[o==g].ravel()],axis=0,return_inverse=True)
 edges=ind.reshape(-1,3)[:,[0,1,1,2,2,0]].reshape(-1,2)
 n,labels=connected_components(coo_matrix((np.ones(len(edges)),edges.T),shape=(len(gv),len(gv))),directed=False)
 ds=tree.query(gv)[0];start=gv[ds.argmin()]
 def stats(x):
    a,b=x.min(0),x.max(0)
    return [len(x),arr((a+b)/2),arr(b-a)]
 comp=sorted([(float(ds[labels==i].min()),i) for i in range(n)])
 sections=[]
 for a,b in [(0,2),(2,4),(4,7),(7,10),(10,14),(14,18),(18,25),(25,35)]:
    z=gv[(np.linalg.norm(gv-start,axis=1)>=a)&(np.linalg.norm(gv-start,axis=1)<b)]
    if len(z):sections.append([a,*stats(z)])
 rows=[]
 for zone in p['groups']:
    for i in zone['pieces']:
        x=data[i];rows.append([zone['id'],i,*stats(x),round(float(cKDTree(gv).query(x)[0].min()),4)])
 if k=='part':
    assert len(rows)==len(set(z[1] for z in rows))==18
    assert all(len(z['pieces'])==3 for z in p['groups'])
 allinfo[k]=dict(start=arr(start),sections=sections,components=[[round(dis,4),*stats(gv[labels==i])] for dis,i in comp[:5]],items=rows)
(out/'detail.json').write_text(json.dumps(allinfo))
