"""Radial cross-section audit of original display JT shell #3. No reconstruction."""
from pathlib import Path
import json,numpy as np,sys,csv
tmp,out=map(Path,sys.argv[1:])
model=np.load(tmp/'tube-JT.npz')
v=model['xyz'];faces=model['tri'][model['owner']==3]
p=v[faces]-np.array([1613.866,0,168.945])
a,b=np.min(p[:,:,1],axis=1),np.max(p[:,:,1],axis=1)
theta=(np.arange(360)+.017)*np.pi/180
d=np.c_[np.cos(theta),np.sin(theta)]
def cross(a,b):return a[...,0]*b[...,1]-a[...,1]*b[...,0]
def section(y):
    # Coherent half-open lines cut every intersecting triangle twice.
    t=p[(a<=y)&(b>y)];q=np.roll(t,1,axis=1)
    mask=(t[:,:,1]>y)!=(q[:,:,1]>y)
    assert len(t)>0 and np.all(mask.sum(axis=1)==2)
    x0=t[mask];delta=(q-t)[mask]
    hits=x0+delta*((y-x0[:,1])/delta[:,1])[:,None]
    e=hits[:,[0,2]].reshape(-1,2,2)
    v0=e[:,0,:];w=e[:,1,:]-v0
    denom=cross(d[:,None,:],w)
    with np.errstate(divide='ignore',invalid='ignore'):
        r=cross(v0,w)/denom;u=cross(v0,d[:,None,:])/denom
    r=np.where((u>=0)&(u<1)&(r>1.)&(r<23.),r,np.inf)
    rays=[]
    for row in r:
        raw=np.sort(row[np.isfinite(row)])
        rays.append(raw[np.r_[True,np.diff(raw)>.0001]] if raw.size else raw)
    return rays
def data(ys):
    valid=[];counts={};rads=[];tangents=[]
    for y in ys:
        rr=section(float(y)+.000131)
        counts[y]=[len(q) for q in rr]
        for i,q in enumerate(rr):
            if q.size:rads.append(float(q[-1]))
            if q.size==2:valid.append([y,i,q[0],q[1],q[1]-q[0]])
        tangents.append([y]+[float(rr[i][-1]) if rr[i].size else None for i in (47,58,90,222,318)])
    def spread(v):return np.percentile(v,[0,5,50,95,100]).tolist() if len(v) else []
    n=np.array(list(counts.values())).ravel()
    result=dict(rays=len(n),two=len(valid),radii=spread(rads),by_hit_count={int(k):int((n==k).sum()) for k in np.unique(n)})
    if valid:
        vv=np.array(valid)
        result.update(inner=spread(vv[:,2]),wall=spread(vv[:,4]))
    return result,tangents
stations={}
with (out/'tube-wall-cuts.csv').open('w',newline='') as f:
    w=csv.writer(f);w.writerow(['y_mm','radius_47','radius_58','radius_90','radius_222','radius_318'])
    for y in (252,307,357,410,460,515):
        m=12 if y in (252,515) else 8
        row,arr=data(list(range(y-m,y+m+1)))
        stations[y]=row;w.writerows(arr)
all_span,cut=data(list(range(240,528)))
summary=dict(owner=3,stations=stations,span=all_span,release=False,scope='Original tube display JT, candidate axis. mm. One degree radial sampling, Y pitch 1 mm. Exactly two positive crossings are a wall indicator only. Distribution fields show min,p05,median,p95,max. Facet chords cannot establish a machining tolerance or material condition.')
(out/'tube-wall.json').write_text(json.dumps(summary,indent=2))
