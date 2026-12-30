"""Candidate contacts on unscaled R42 JT facets. Geometry screen, not a datum approval."""
import json
from collections import Counter
from itertools import product
import numpy as np
from scipy.spatial import ConvexHull
import fcl


def _sweeps(local,gt,zones):
    # The hull of the union of both end positions bounds the entire
    # fixed-attitude straight translation, including all gun facets.
    verts=local[np.unique(gt)]
    verts=verts[ConvexHull(verts).vertices]
    for z in zones:
        a,b=z['path_span']
        at=np.asarray(z['tip'])
        gun=verts@np.asarray(z['matrix']).T+at
        rail=np.asarray(z['tangent'])
        retreat=60*np.asarray(z['axis'])
        for h,k in [(a*rail,b*rail)]+[(j*rail,j*rail+retreat) for j in (a,0.,b)]:
            cloud=np.vstack((gun+h,gun+k))
            yield cloud.min(0),cloud.max(0),ConvexHull(cloud).equations


def _gun_exclusion(sweeps,p,q,r):
    lo=np.minimum(p,q)-r
    hi=np.maximum(p,q)+r
    for a,b,planes in sweeps:
        if (lo>b).any() or (hi<a).any():continue
        # Clip the segment against the outward-offset hull halfspaces.
        u=planes[:,:3]@p+planes[:,3]-r
        v=planes[:,:3]@q+planes[:,3]-r
        if np.any((u>0)&(v>0)):continue
        start=u>0
        stop=v>0
        first=np.max(u[start]/(u[start]-v[start]),initial=0.)
        last=np.min(u[stop]/(u[stop]-v[stop]),initial=1.)
        if first<=last:return True
    return False


def _raycast(tri,axis):
    i,j=(axis+1)%3,(axis+2)%3
    a,b,c=tri.transpose(1,0,2)
    e,f=b-a,c-a
    det=e[:,i]*f[:,j]-e[:,j]*f[:,i]
    lo=tri.min(1)-1.e-7;hi=tri.max(1)+1.e-7
    keep=np.abs(det)>1.e-10
    def cast(point):
        x,y=point[i],point[j]
        idx,=np.where(keep&(lo[:,i]<=x)&(hi[:,i]>=x)&(lo[:,j]<=y)&(hi[:,j]>=y))
        dx,dy=x-a[idx,i],y-a[idx,j]
        l=(dx*f[idx,j]-dy*f[idx,i])/det[idx]
        m=(dy*e[idx,i]-dx*e[idx,j])/det[idx]
        inside=(l>=-1.e-8)&(m>=-1.e-8)&(l+m<=1.00000001)
        z=a[idx,axis]+l*e[idx,axis]+m*f[idx,axis]
        z=z[inside]
        if not len(z):return None
        return float(z.min()),float(z.max())
    return cast


def _points(v,tri,axis):
    # Include the centre and axes of narrow cylindrical pieces as well as
    # large flat triangles, their in-centres, and a bounded in-plane grid.
    lo,hi=v.min(0),v.max(0)
    i,j=(axis+1)%3,(axis+2)%3
    edges=tri[:,1:]-tri[:,0,None]
    areas=np.abs(np.cross(edges[:,0],edges[:,1])[:,axis])
    top=np.argsort(-areas,kind='stable')[:36]
    samples=tri[top].mean(1)
    w=np.linalg.norm(tri[top][:,[1,2,0]]-tri[top][:,[2,0,1]],axis=2)
    inc=(w[:,:,None]*tri[top]).sum(1)/np.maximum(w.sum(1)[:,None],1.e-15)
    center=(lo+hi)/2
    ranges=[np.linspace(lo[d],hi[d],min(17,3+int((hi[d]-lo[d])/8)))[1:-1] for d in (i,j)]
    grid=[]
    for x,y in product(*ranges):
        p=center.copy();p[i]=x;p[j]=y;grid.append(p)
    grid.sort(key=lambda p:np.linalg.norm(p-center))
    seen=set()
    for p in [center,*inc[:10],*samples[:10],*grid,*inc[10:],*samples[10:]]:
        key=round(p[i],4),round(p[j],4)
        if key not in seen:
            seen.add(key)
            yield p.copy()


def run(out,tag,study,local,gt,mesh):
    pv,pt,owner=[np.asarray(study[k]) for k in ('pv','pt','owner')]
    assert len(pt)==len(owner)
    axis=1 if tag=='part' else 2
    n=np.eye(3)[axis]*(-1 if axis==1 else 1)
    u,v=np.eye(3)[0],np.cross(n,np.eye(3)[0])
    table=study['table']
    vertices,faces=table.tessellate(.04,.1)
    tv=np.asarray([a.toTuple() for a in vertices])
    plane=float(np.max(tv@n))
    plate_cast=_raycast(tv[np.asarray(faces)],axis)
    def plate_point(p):return p+n*(plane-p@n)
    def landing(p):
        for i,j in product((-21,0,21),(-20,0,20)):
            hit=plate_cast(p+i*u+j*v)
            if hit is None or abs(hit[1 if axis==2 else 0]*n[axis]-plane)>.001:return False
        return True
    sweeps=list(_sweeps(local,gt,study['zones']))
    stock=fcl.CollisionObject(mesh(pv,pt))
    def touches(a,b):
        return bool(fcl.collide(a,b,fcl.CollisionRequest(),fcl.CollisionResult()))
    def cylinder(p,q,r):
        delta=q-p
        length=np.linalg.norm(delta)
        assert length>0
        z=delta/length
        x=np.eye(3)[np.argmin(np.abs(z))]
        y=np.cross(z,x);y/=np.linalg.norm(y)
        R=np.column_stack((np.cross(y,z),y,z))
        return fcl.CollisionObject(fcl.Cylinder(r,float(length)),fcl.Transform(R,(p+q)/2))
    feet=[];hardware=[];stations=[];missing=[];records=[]
    def separated(p,extras=()):
        for q in [*feet,*extras]:
            d=p-q
            if d@d<44**2 or (abs(d@u)<=43.01 and abs(d@v)<=41.01):return False
        return True
    def clear(obj):
        return not touches(obj,stock) and not any(touches(obj,h) for h in hardware)
    def post(base,h):
        # Bounding cylinder around an 18 x 20 mm section.
        if h<=30 or _gun_exclusion(sweeps,base,base+h*n,14.):return None
        obj=cylinder(base,base+h*n,13.46)
        if not clear(obj):return None
        return obj
    def tip(p,outward,length,r,body):
        if length<=.002 or _gun_exclusion(sweeps,p,p+outward*length,r+1.):return None
        obj=cylinder(p+.001*outward,p+length*outward,r)
        if not clear(obj):return None
        # Require the opposing side of the same face to intersect the
        # intended owner, not an adjacent part or a gap in the mesh.
        if not touches(cylinder(p-.002*outward,p+.002*outward,r),body):return None
        return obj
    def lateral(tri,vertices,body):
        result=[]
        for j in (0,3-axis):
            cast=_raycast(tri,j)
            choices=[]
            for p in _points(vertices,tri,j):
                if p@n-plane<30:continue
                limits=cast(p)
                if limits is None:continue
                for sign,value in zip((-1,1),limits):
                    p[j]=value
                    direction=np.eye(3)[j]*sign
                    for offset in (40.,52.):
                        center=p+offset*direction
                        base=plate_point(center)
                        if not separated(base) or not landing(base):continue
                        pad=tip(p,direction,offset,2.,body)
                        if pad is None:continue
                        support=post(base,float(center@n-plane)+3)
                        if support is None:continue
                        choices.append((dict(point=p.tolist(),outward=direction.tolist(),
                            radius_mm=2.,base=base.tolist(),offset_mm=offset),pad,support))
                        break
                if choices:break
            if choices:
                opt,pad,support=choices[0]
                result.append(opt);hardware.extend([pad,support]);feet.append(np.array(opt['base']))
        return result
    owners=[int(i) for i in study['workpieces']]
    groups={i:pv[pt[owner==i]] for i in owners}
    # Allocate one opposed pair per accessible owner before optional side stops.
    for i in sorted(owners,key=lambda i:(-np.ptp(groups[i].reshape(-1,3),axis=0).max(),i)):
        tri=groups[i]
        vertices=np.unique(tri.reshape(-1,3),axis=0)
        idx,faces=np.unique(pt[owner==i].ravel(),return_inverse=True)
        body=fcl.CollisionObject(mesh(pv[idx],faces.reshape(-1,3)))
        cast=_raycast(tri,axis)
        why=Counter()
        record=dict(owner=i,extent_mm=np.ptp(vertices,axis=0).tolist(),candidates=0,rejections=why)
        records.append(record)
        selected=None
        for p in _points(vertices,tri,axis):
            record['candidates']+=1
            limits=cast(p)
            if limits is None or limits[1]-limits[0]<.05:
                why['no_opposed_surface']+=1;continue
            support=p.copy();clamp=p.copy()
            support[axis],clamp[axis]=limits[::int(n[axis])]
            base=plate_point(support)
            height=float((support-base)@n)
            if height<30 or not separated(base) or not landing(base):
                why['base_height_edge_or_spacing']+=1;continue
            for radius in (3.,2.):
                foot=tip(support,-n,height,radius,body)
                if foot is None:continue
                head=tip(clamp,n,30.,radius,body)
                if head is not None:break
            else:
                why['contact_occlusion_or_gun']+=1;continue
            for direction in (u,-u,v,-v):
                rear=base+52*direction
                if not separated(rear,[base]) or not landing(rear):continue
                h=float((clamp-base)@n)+30
                riser=post(rear,h)
                if riser is None:continue
                end=clamp+30*n
                if _gun_exclusion(sweeps,end,end+52*direction,14):continue
                arm=cylinder(end,end+52*direction,13.46)
                if not clear(arm):continue
                selected=dict(owner=i,support=support.tolist(),clamp=clamp.tolist(),
                        axis=n.tolist(),base=base.tolist(),pad_radius_mm=radius,
                        arm_direction=direction.tolist(),arm_base=rear.tolist(),locators=[],pin=None,
                        support_height_mm=height,span_mm=float((clamp-support)@n))
                stations.append(selected)
                hardware.extend([foot,head,riser,arm]);feet.extend([base,rear])
                break
            if selected:break
            why['no_clear_arm']+=1
        if selected is None:
            missing.append(dict(owner=i,needs=['support','clamp','location','XYZ adjustment'],
                                reason='no tested compatible paired station',counts=why))
    for station in stations:
        i=station['owner']
        tri=groups[i]
        idx,faces=np.unique(pt[owner==i].ravel(),return_inverse=True)
        body=fcl.CollisionObject(mesh(pv[idx],faces.reshape(-1,3)))
        station['locators']=lateral(tri,np.unique(tri.reshape(-1,3),axis=0),body)
        missing.append(dict(owner=i,needs=['datum and hole fit','restraint rank','individual XYZ adjustment'],
                            side_contact_count=len(station['locators']),reason='nominal contact witnesses only'))
    report=dict(tag=tag,release=False,owner_count=len(owners),station_count=len(stations),
                stations=stations,missing=missing,records=records,
                assumptions=['JT owner numbers only; not confirmed part numbers or manufacturing datums.',
                'Exact centre-ray anchors on opposed owner facets; 0.001 mm retreat and +/-0.002 mm local witness.',
                'One contact pair alone cannot establish six-axis restraint. No inferred bore is promoted to a locating pin.',
                'Nine-point base test for 42x40 feet. Verify solid seats, dowels and bore walls on the final CAD.',
                'Tool excluded by conservative hulls on straight approach, weld and retreat. No robot or hoses.',
                'No pressure, tolerances, continuous motion, compliance, clamp force or safety approval.'])
    assert {r['owner'] for r in missing}==set(owners)
    (out/(tag+'-locator43.json')).write_text(json.dumps(report,indent=2,allow_nan=False))
    return report
