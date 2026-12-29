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

# Integrate polygonal shell material by signed radial intervals. Work in
# coordinates along the radial force and perpendicular to that force.
stations=np.array([307.,357.,410.,460.])
phi=np.radians(58.)
e=np.array([np.cos(phi),np.sin(phi)])
normal=np.array([-e[1],e[0]])
dirs=np.stack([d@e,d@normal],axis=1)
ys=np.arange(252,516)
ds=2*np.pi/len(theta)
contacts={int(j):[] for j in stations}
cuts=[]
for yy in ys:
    rays=section(yy+.000131)
    assert all(len(q) in (2,4) for q in rays)
    def moment(power):
        return ds*np.array([np.sum(q[1::2]**power-q[0::2]**power) for q in rays])/power
    area=moment(2).sum();cent=dirs.T@moment(3)/area
    inertia=dirs.T@(moment(4)[:,None]*dirs)-area*np.outer(cent,cent)
    assert np.linalg.eigvalsh(inertia).min()>0
    outer=np.array([q[-1] for q in rays])
    points=dirs*outer[:,None]
    coeff=np.linalg.solve(inertia,np.array([1.,0.]))
    cuts.append([yy,area,*cent,*inertia.ravel(),*coeff,np.max(abs((points-cent)@coeff))])
    for j in stations:
        if abs(yy-j)>8:continue
        selected=points[(yy-j)**2+points[:,1]**2<=8**2]
        for radial,tangent in selected:
            contacts[int(j)].append((yy,radial,tangent))
cuts=np.array(cuts)
footprints={}
for j,items in contacts.items():
    items=np.array(items);top=items[:,1].max()
    ranges=[]
    for band in (.01,.05,.1):
        subset=items[items[:,1]>=top-band]
        ranges.append(dict(depth_mm=band,transverse_mm=[float(subset[:,2].min()),float(subset[:,2].max())],Y_mm=[int(subset[:,0].min()),int(subset[:,0].max())]))
    footprints[j]=dict(first_radius_mm=top,edge_sensitivity=ranges,first_sample=items[items[:,1].argmax()].tolist())
def displace(kappa):
    step=np.cumsum((kappa[:-1]+kappa[1:])/2)
    angle=np.r_[0.,step]
    disp=np.r_[0.,np.cumsum((angle[:-1]+angle[1:])/2)]
    return disp-np.linspace(0.,disp[-1],len(ys))
rate=78500*4**4/(8*18**3*8)
hist=[]
for count in (4,3):
    for missing in ([0] if count==4 else stations.tolist()):
        for force in (rate*.8*6.1,rate*6.4,rate*1.2*6.7):
            x=ys-ys[0];L=x[-1]
            M=sum(force*np.where(x<=a,x*(L-a)/L,a*(L-x)/L) for a in stations[stations!=missing]-ys[0])
            stress=M*cuts[:,-1]
            along=displace(M*cuts[:,-3]/200000)
            perp=displace(M*cuts[:,-2]/200000)
            total=np.hypot(along,perp)
            hist.append(dict(missing=missing,each_N=force,stress_MPa=float(stress.max()),stress_y=int(ys[stress.argmax()]),max_deflection_mm=float(total.max()),deflect_y=int(ys[total.argmax()]),perp_mm=float(abs(perp).max()),head_mm=[float(along[int(u)-252]) for u in stations]))
with (out/'section-inertia.csv').open('w',newline='') as f:
    w=csv.writer(f);w.writerow(['y','area','centroid_force','centroid_perp','S11','S12','S21','S22','curvature_along_per_M_over_E','curvature_cross_per_M_over_E','stress_per_M']);w.writerows(cuts)
(out/'section-bending.json').write_text(json.dumps(dict(release=False,stations=footprints,span_mm=[252,515],area_limits_mm2=[float(cuts[:,1].min()),float(cuts[:,1].max())],steps=hist,
    limits='Conditional incremental load of the four new heads only. Kinematic simple supports, variable gross section sampled from raw JT skin with even radial crossings. Uniform E=200000 MPa, linear bending; no ovalization, contact collapse, local buckling, heat or spring coupling. Surface bands indicate discretization sensitivity and are not contact pressure footprints.'),indent=2))
