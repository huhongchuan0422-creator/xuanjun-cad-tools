"""Candidate contacts on unscaled R42 JT facets. Geometry screen, not a datum approval."""
import json
from collections import Counter
from itertools import product
import numpy as np
import cadquery as cq
from inspect43 import _sweep, sphere_witness
import fcl


def _sweeps(local,gt,zones,mesh):
    # Preserve all open spaces in the original torch. Each individual
    # triangle is translated to make a prism for a constant attitude leg.
    for z in zones:
        a,b=z['path_span']
        at=np.asarray(z['tip'])
        gun=local@np.asarray(z['matrix']).T+at
        rail=np.asarray(z['tangent'])
        retreat=60*np.asarray(z['axis'])
        for h,k in [(a*rail,b*rail)]+[(j*rail,j*rail+retreat) for j in (a,0.,b)]:
            yield _sweep(gun+h,gt,k-h,mesh)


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
    cast.facets=tri
    return cast


def _points(v,tri,axis):
    # Include the centre and axes of narrow cylindrical pieces as well as
    # large flat triangles, their in-centres, and a bounded in-plane grid.
    lo,hi=v.min(0),v.max(0)
    i,j=(axis+1)%3,(axis+2)%3
    edges=tri[:,1:]-tri[:,0,None]
    areas=np.abs(np.cross(edges[:,0],edges[:,1])[:,axis])
    top=np.argsort(-areas,kind='stable')[:120]
    samples=tri[top].mean(1)
    w=np.linalg.norm(tri[top][:,[1,2,0]]-tri[top][:,[2,0,1]],axis=2)
    inc=(w[:,:,None]*tri[top]).sum(1)/np.maximum(w.sum(1)[:,None],1.e-15)
    center=(lo+hi)/2
    ranges=[np.linspace(lo[d],hi[d],min(49,5+int((hi[d]-lo[d])/3)))[1:-1] for d in (i,j)]
    grid=[]
    for x,y in product(*ranges):
        p=center.copy();p[i]=x;p[j]=y;grid.append(p)
    grid.sort(key=lambda p:np.linalg.norm(p-center))
    seen=set()
    # Include the exact transverse extremal generators of faceted tubes.
    ridge=[]
    for extreme in (lo[axis],hi[axis]):
        edge=v[abs(v[:,axis]-extreme)<1.e-4]
        if len(edge)>1:
            d=int(np.ptp(edge,axis=0).argmax())
            ridge.extend(np.linspace(edge[np.argmin(edge[:,d])],edge[np.argmax(edge[:,d])],31))
    for p in [center,*inc[:18],*samples[:18],*ridge,*grid,*inc[18:],*samples[18:]]:
        key=round(p[i],4),round(p[j],4)
        if key not in seen:
            seen.add(key)
            yield p.copy()


def _end_ring(tri):
    # A projection of the transverse shaft can pick a recessed shoulder and
    # leave the larger shank intersecting the flange. Start on the two
    # extremal end faces. Normalised barycentric samples stay in that face.
    y=tri[:,:,1]
    for sign,bound in ((-1,y.min()),(1,y.max())):
        band=tri[np.max(abs(y-bound),axis=1)<.01]
        if not len(band):continue
        areas=np.abs(np.cross(band[:,1]-band[:,0],band[:,2]-band[:,0])[:,1])
        band=band[np.argsort(-areas,kind='stable')]
        for weights in ((1/3,1/3,1/3),(.5,.25,.25),(.25,.5,.25),(.25,.25,.5)):
            for p in np.einsum('ijk,j->ik',band,weights):
                yield p,sign


def run(out,tag,study,local,gt,mesh):
    pv,pt,owner=[np.asarray(study[k]) for k in ('pv','pt','owner')]
    assert len(pt)==len(owner)
    axis=1 if tag=='part' else 2
    n=np.eye(3)[axis]*(-1 if axis==1 else 1)
    u,v=np.eye(3)[0],np.cross(n,np.eye(3)[0])
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    bb=Bnd_Box()
    BRepBndLib.AddOptimal_s(study['table'].wrapped,bb,False,False)
    bounds=np.asarray(bb.Get()).reshape(2,3)
    plane=float(np.max(bounds@n))
    # New unbored blank, same mounting datum. Allow space for rear towers.
    for j in (0,3-axis):
        bounds[0,j]=min(bounds[0,j],np.floor(pv[:,j].min()-76))
        bounds[1,j]=max(bounds[1,j],np.ceil(pv[:,j].max()+76))
    study['table']=cq.Solid.makeBox(*(bounds[1]-bounds[0]),tuple(bounds[0]))
    def plate_point(p):return p+n*(plane-p@n)
    def landing(p):
        return all(bounds[0,j]+r<=p[j]<=bounds[1,j]-r for j,r in ((0,21),(3-axis,20)))
    sweeps=list(_sweeps(local,gt,study['zones'],mesh))
    boxes=np.asarray([x[1] for x in sweeps])
    # Independently reproduce sub-millimetre static poses along the two
    # paths with confirmed prior hardware conflicts. Prisms can miss a
    # probe which is wholly enclosed within a swept triangle volume.
    gun=mesh(local,gt)
    witnesses=[]
    for zone in study['zones']:
        if zone['id'] not in ('S04','S14'):continue
        R=np.asarray(zone['matrix'])
        t=np.asarray(zone['tangent'])
        a,b=[np.asarray(zone['tip'])+d*t for d in zone['path_span']]
        up=60*np.asarray(zone['axis'])
        tip0=np.asarray(zone['tip'])
        for first,last in ((a+up,a),(a,b),(b,b+up),(tip0+up,tip0)):
            for x in np.linspace(first,last,max(2,int(np.ceil(np.linalg.norm(last-first)))+1)):
                witnesses.append(fcl.CollisionObject(gun,fcl.Transform(R,x)))
    stock=fcl.CollisionObject(mesh(pv,pt))
    def touches(a,b):
        return bool(fcl.collide(a,b,fcl.CollisionRequest(),fcl.CollisionResult()))
    def blocked(obj,p,q,r):
        lo=np.minimum(p,q)-r;hi=np.maximum(p,q)+r
        near=np.flatnonzero(np.all((boxes[:,0]<=hi)&(boxes[:,1]>=lo),axis=1))
        return any(touches(obj,sweeps[i][0]) for i in near)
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
    def conflict(parts):
        return any(touches(obj,g) for obj in parts for g in witnesses)
    def box_between(p,q,dims):
        mid=(p+q)/2
        return fcl.CollisionObject(fcl.Box(*map(float,dims)),fcl.Transform(np.eye(3),mid))
    def box_probe(mid,dims):
        return box_between(mid,mid,dims),mid-dims/2,mid+dims/2,0.
    def cyl_probe(p,d,a,b,r):
        x,y=p+a*d,p+b*d
        return cylinder(x,y,r),x,y,r
    def mount_probe(base):
        return box_probe(base+8*n,42*u+40*v+16*abs(n))
    def admit(probes):
        result=[]
        for obj,p,q,r in probes:
            if not clear(obj) or blocked(obj,p,q,r):return None
            result.append(obj)
        return result
    upright_probes={}
    def passive_post(base,p,d,r,side=False):
        h=float((p-base)@n)
        if h<30:return None
        probes=[mount_probe(base),cyl_probe(p,d,13,14,4.5),cyl_probe(p,d,14,23,2.675)]
        if side:
            offset=float((base-p)@d)
            probes.extend([cyl_probe(base,n,15,h,8),cyl_probe(p,d,14,offset+6,6)])
        else:
            probes.append(cyl_probe(p,d,14,h-14,8))
        result=admit(probes)
        if side and result:upright_probes.setdefault(tuple(np.round(base,5)),[]).append(result[3])
        return result
    def clamp_post(base,p,d):
        h=float((p-base)@n)
        if h<30:return None
        length=float((base-p)@d)
        def block(a,b,c,e,f,g):
            y=np.cross(n,d)
            mid=p+d*((a+b)/2)+y*((c+e)/2)+n*((f+g)/2)
            return box_probe(mid,abs(d)*(b-a)+abs(y)*(e-c)+abs(n)*(g-f))
        # Bounding material of the actual bridge, 20 mm ram withdrawal,
        # square barrel and the two projecting socket heads under its flange.
        probes=[mount_probe(base),cyl_probe(p,n,16,55+20,8),
                cyl_probe(p,n,55,62+20,15.95),
                block(length-9,length+9,-10,10,15-h,40),
                block(0,length+9,-10,10,30,44),
                block(-22.5,22.5,-22.5,22.5,30,97)]
        for s in (-15.5,15.5):
            probes.append(cyl_probe(p+s*(d+np.cross(n,d)),n,22,30,6.5))
        return admit(probes)
    def tip(p,outward,length,r,body,cast,end_ring=False,limit_deg=None,narrow=False):
        if length<=.002:return None
        # Ball end allows local draft on the product. Find first contact
        # on the requested owner before checking every other component.
        j=int(np.argmax(np.abs(outward)))
        side=int(outward[j]>0)
        # The end ring can be narrower than the full ball diameter.
        # Verify the local bearing patch plus the complete ball and stem.
        # Do not allow an off-axis contact to masquerade as an axial stop.
        for fraction in ((.35,) if end_ring or narrow else (.8,)):
            depths=[]
            for angle in np.arange(8)*np.pi/4:
                pt=p.copy()
                pt[(j+1)%3]+=fraction*r*np.cos(angle)
                pt[(j+2)%3]+=fraction*r*np.sin(angle)
                ray=cast(pt)
                if ray is None:return None
                depths.append((p[j]-ray[side])*outward[j])
            if max(map(abs,depths))>(.01 if end_ring else (.1 if narrow else .55)*r):return None
        def sphere(s):
            return fcl.CollisionObject(fcl.Sphere(r),fcl.Transform(np.eye(3),p+(r+s)*outward))
        if not touches(sphere(-.002),body) or touches(sphere(.6*r),body):return None
        low,high=-.002,.6*r
        for _ in range(21):
            mid=(low+high)*.5
            if touches(sphere(mid),body):low=mid
            else:high=mid
        bead=sphere(high+.0001)
        end=p+outward*(length+high)
        start=p+(high+r)*outward
        obj=cylinder(start,end,r)
        if not clear(obj) or not clear(bead):return None
        if blocked(obj,start,end,r) or blocked(bead,start,start,r):return None
        if limit_deg is not None:
            w=sphere_witness(cast.facets,p+high*outward,outward,r)
            if w['axis_error_deg']>limit_deg:return None
        p+=high*outward
        return [obj,bead]
    def tube_stops(tri,vertices,body):
        chosen=[]
        rows=[]
        center=(vertices.min(0)+vertices.max(0))/2
        traces={j:_raycast(tri,j) for j in (0,1)}
        def attempt(p,j,sign,end_ring=False,limit=None):
            limits=traces[j](p)
            if limits is None:return False
            pole=p.copy()
            pole[j]=limits[int(sign>0)]
            if end_ring and abs(p[j]-pole[j])>.01:return False
            d=np.eye(3)[j]*sign
            for radius in ((1.5,2.) if end_ring else (2.,1.5)):
                q=pole.copy()
                pad=tip(q,d,13.,radius,body,traces[j],end_ring,limit_deg=limit)
                if pad is None:continue
                # A nominally identical normal adds yaw restraint only with
                # a lever arm. Explicitly require a gain in planar rank.
                jac=[d[0],d[1],np.cross(q-center,d)[2]/100.]
                if np.linalg.matrix_rank(rows+[jac],tol=1.e-6)!=len(rows)+1:continue
                for offset in (40.,52.,34.,46.,58.):
                    base=plate_point(q+offset*d)
                    if not separated(base) or not landing(base):continue
                    post=passive_post(base,q,d,radius,True)
                    if post is None or conflict(pad+post):continue
                    chosen.append(dict(point=q.tolist(),outward=d.tolist(),base=base.tolist(),
                            offset_mm=offset,radius_mm=radius,
                            witness='end_ring' if end_ring else 'side',screen_angle_deg=limit,
                            planar_row=jac,planar_rank_after=len(rows)+1))
                    rows.append(jac);hardware.extend(pad+post);feet.append(base)
                    return True
            return False
        # First reserve a genuine axial datum rather than using two parallel
        # radial normals as evidence for both X and Y.
        for limit in (12.,20.,None):
            for trial,(p,s) in enumerate(_end_ring(tri)):
                if limit is not None and trial>=64:break
                if attempt(p,1,s,True,limit):break
            if chosen:break
        if not chosen:
            for p in _points(vertices,tri,1):
                if any(attempt(p,1,s) for s in (-1,1)):break
        # Spread radial stops along the shaft. Try the longest usable
        # baseline first to protect yaw conditioning. If one side is blocked
        # retain the proven central contact as a fallback.
        candidates=list(_points(vertices,tri,0))
        candidates.extend(center+v*dy for dy in np.arange(-160.,161.,4.))
        candidates.sort(key=lambda p:abs(abs(p[1]-center[1])-90.))
        first_y=None
        for limit in (12.,20.,None):
            for trial,p in enumerate(candidates):
                if limit is not None and trial>=120:break
                if first_y is not None and abs(p[1]-first_y)<70.:continue
                if any(attempt(p,0,s,limit=limit) for s in (-1,1)):
                    if first_y is not None:return chosen
                    first_y=p[1]
        return chosen
    def lateral(tri,vertices,body,existing=None,late=False):
        if late:
            # The existing pair and all of the support hardware remain fixed.
            result=list(existing or [])
            if tag!='part' or len(result)!=2:return result
            st=next((s for s in stations if s.get('locators') is existing),None)
            owner_id=st['owner'] if st else next((k for k,g in groups.items() if g is tri),None)
            if owner_id!=57:return result
            rec=next(r for r in records if r['owner']==owner_id)
            diag=rec['third_side_search']=dict(status='no_direct_solution',directions={})
            center=(vertices.min(0)+vertices.max(0))/2
            def row(q,d):
                return np.array([d@u,d@v,np.cross(q-center,d)@n/100.])
            def witness(loc):
                w=sphere_witness(tri,np.asarray(loc['point']),np.asarray(loc['outward']),loc['radius_mm'])
                return row(np.asarray(w['point']),np.asarray(w['normal']))
            prior=[witness(r) for r in result]
            diag['original_rank']=int(np.linalg.matrix_rank(prior,tol=1e-6))
            if diag['original_rank']<2:return result
            tangents=tri[:,1:]-tri[:,0,None]
            normals=np.cross(tangents[:,0],tangents[:,1])
            weights=np.linalg.norm(normals,axis=1)
            winners=[]
            for j in (2,0):
                across=2-j
                cast=_raycast(tri,j)
                old=next((r for r in result if abs(r['outward'][j])>.99),None)
                if old is None:continue
                anchor=old['point'][across]
                idx=np.flatnonzero((weights>1e-6)&(np.abs(normals[:,j])>.93*weights))
                idx=idx[np.argsort(-weights[idx],kind='stable')[:200]]
                seeds=list(_points(vertices,tri,j))
                # Thin stamped edges: interpolate in the actual triangular
                # faces, with near-midline samples on each of the long edges.
                for a in (.1,.25,.4,.5,.6,.75,.9):
                    for shift in range(3):
                        bary=np.roll([a,(1-a)/2,(1-a)/2],shift)
                        seeds.extend(np.einsum('ijk,j->ik',tri[idx],bary))
                seeds.sort(key=lambda p:-abs(p[across]-anchor))
                for sign in (-1,1):
                    stats=Counter()
                    diag['directions'][('+' if sign>0 else '-')+'XYZ'[j]]=stats
                    d=np.eye(3)[j]*sign
                    seen=set()
                    for p in seeds:
                        lever=abs(p[across]-anchor)
                        if lever<12.:break
                        k=tuple(np.round([p[axis],p[across]],2))
                        if k in seen:continue
                        seen.add(k);stats['samples']+=1
                        limits=cast(p)
                        if limits is None:continue
                        stats['on_surface']+=1
                        pole=p.copy();pole[j]=limits[int(sign>0)]
                        if pole@n-plane<30:continue
                        # Full offset range of existing straight posts; a
                        # longer side post would need new strength evidence.
                        offsets=[]
                        for s in range(26,95,2):
                            b=plate_point(pole+s*d)
                            if landing(b) and separated(b):offsets.append(float(s))
                        if not offsets:continue
                        stats['has_foot_space']+=1
                        for flat in (True,False):
                            q=pole.copy()
                            pad=tip(q,d,13.,1.5,body,cast,flat,limit_deg=20.)
                            if pad is not None:break
                        if pad is None or conflict(pad):continue
                        stats['tip_clear']+=1
                        w=sphere_witness(tri,q,d,1.5)
                        if not -.000001<=w['gap_mm']<=.001:continue
                        contact=row(np.asarray(w['point']),np.asarray(w['normal']))
                        volume=float(abs(np.linalg.det(prior+[contact])))
                        if volume<.1:continue
                        stats['independent']+=1
                        for s in offsets:
                            base=plate_point(q+s*d)
                            if not landing(base) or not separated(base):continue
                            post=passive_post(base,q,d,1.5,True)
                            if post is None or conflict(post):continue
                            stats['post_clear']+=1
                            loc=dict(point=q.tolist(),outward=d.tolist(),base=base.tolist(),radius_mm=1.5,
                                offset_mm=s,screen_angle_deg=20.,flat_patch=flat,supplemental=True,
                                opposite=bool(sign*old['outward'][j]<0),lever_mm=float(lever),
                                planar_rank_after=3,normal_det=volume,witness_error_deg=w['axis_error_deg'])
                            winners.append((volume,-w['axis_error_deg'],-s,loc,pad+post))
                            break
                        if stats['post_clear']>=6:break
            if winners:
                _,_,_,loc,parts=max(winners,key=lambda c:c[:3])
                hardware.extend(parts);feet.append(np.array(loc['base']))
                result.append(loc)
                diag.update(status='candidate',accepted=loc)
            return result
        if tag=='tube' and np.ptp(vertices[:,1])>400:
            return tube_stops(tri,vertices,body)
        result=[] if existing is None else list(existing)
        extra=existing is not None
        owner_id=next((k for k,chunk in groups.items() if chunk is tri),None)
        # Preserve all original candidates, including the existing two
        # opposed stop normals. Only fill remaining gaps on the three
        # under-constrained brackets, after the distributed rest pass.
        supplement=extra and (tag,owner_id) in {('part',57),('seat',118),('seat',121)}
        axes=(0,3-axis)
        if extra:
            # Prefer a missing translation before a second yaw stop.
            axes=tuple(sorted(axes,key=lambda j:sum(abs(r['outward'][j])>.99 for r in result)))
            if not result:axes+=axes
        for j in axes:
            if extra and len(result)>=3:break
            across=3-axis-j
            old=[row for row in result if abs(row['outward'][j])>.99]
            if len(old)>=2:continue
            cast=_raycast(tri,j)
            choices=[]
            pts=list(_points(vertices,tri,j))
            if old:
                anchor=old[0]['point'][across]
                pts=sorted(pts,key=lambda p:abs(p[across]-anchor),reverse=True)
            def trials():
                if j==1 and not old and np.ptp(vertices[:,j])>400:
                    # Both ends of the rail. Sample both even when the end
                    # nearest to another installed member cannot be reached.
                    for k,(p,sign) in enumerate(_end_ring(tri)):
                        if k>=320:break
                        yield p,sign,True,12.,1.5
                for limit in (12.,20.,None):
                    for k,p in enumerate(pts):
                        if old and abs(p[across]-anchor)<25:break
                        if limit is not None and k>=96:break
                        yield p,0,False,limit,1.5 if extra else 2.
                # Thin stamped ends and narrow flat lands may not host a
                # full D4 pad. Screen a D3 ball on a local planar patch.
                if not old:
                    f=tri[:,1:]-tri[:,0,None]
                    normals=np.cross(f[:,0],f[:,1])
                    weight=abs(normals[:,j])
                    flat=(weight>1.e-4)&(weight>=.99999*np.linalg.norm(normals,axis=1))
                    idx=np.flatnonzero(flat)
                    ordered=idx[np.argsort(-weight[idx],kind='stable')[:96]]
                    for coeff in ((1/3,)*3,(.5,.25,.25),(.25,.5,.25),(.25,.25,.5)):
                        for p in np.einsum('ijk,j->ik',tri[ordered],coeff):
                            yield p,0,True,12.,1.5
            # Staged 158 has three downward contacts tilted toward -X.
            # Prefer a +X stop to oppose the lateral component of their reactions.
            reverse=tag=='staged' and owner_id==158 and j==0
            def ranked_trials():
                if reverse:
                    for pt0,requested,ring,limit,radius in trials():
                        yield pt0,1,ring,limit,radius
                yield from trials()
            for pt0,requested,ring,limit,radius in ranked_trials():
                p=pt0.copy()
                if p@n-plane<30:continue
                limits=cast(p)
                if limits is None:continue
                for sign,value in ([(1,limits[1]),(-1,limits[0])] if reverse else zip((-1,1),limits)):
                    if requested and requested!=sign:continue
                    if ring and abs(pt0[j]-value)>.01:continue
                    p[j]=value
                    direction=np.eye(3)[j]*sign
                    if old and old[0]['outward'][j]*sign<0:continue
                    offsets=(30.,40.,52.,64.) if extra else (40.,52.)
                    if ring or extra or reverse:offsets+=(26.,34.,46.,58.,70.,76.)
                    if not any(separated(q) and landing(q) for q in
                               (plate_point(p+o*direction) for o in offsets)):continue
                    point=p.copy()
                    pad=tip(point,direction,13.,radius,body,cast,ring,limit_deg=limit)
                    if pad is None:continue
                    for offset in offsets:
                        base=plate_point(point+offset*direction)
                        if not separated(base) or not landing(base):continue
                        support=passive_post(base,point,direction,radius,True)
                        if support is None:continue
                        if conflict(pad+support):continue
                        choices.append((dict(point=point.tolist(),outward=direction.tolist(),
                            radius_mm=radius,base=base.tolist(),offset_mm=offset,
                            screen_angle_deg=limit,flat_patch=ring),pad,support))
                        break
                if choices:break
            if choices:
                opt,pad,support=choices[0]
                result.append(opt);hardware.extend(pad+support);feet.append(np.array(opt['base']))
        if supplement and len(result)<3:
            # Correct a yaw deficit with a spread on the same side first.
            # Prefer the Y datum on 118 where the old single Y pad had no
            # useful yaw lever. Never add a coaxial opposite duplicate.
            cross=3-axis
            order=(cross,0,cross,0) if owner_id==118 else (0,cross,0,cross)
            face_edges=tri[:,1:]-tri[:,0,None]
            normals=np.cross(face_edges[:,0],face_edges[:,1])
            weights=np.linalg.norm(normals,axis=1)
            center=(vertices.min(0)+vertices.max(0))*.5
            traces={j:_raycast(tri,j) for j in (0,cross)}
            def constraint(point,d):
                return [d[0],d[cross],np.cross(point-center,d)@n/100.]
            prior=[constraint(np.asarray(a['point']),np.asarray(a['outward'])) for a in result]
            def fill(j):
                across=cross-j
                old=[a for a in result if abs(a['outward'][j])>.99]
                if len(old)>=2:return False
                anchor=old[0]['point'][across] if old else None
                cast=traces[j]
                # Local face samples include short returns that disappear
                # from the coarse grid. Never extend a ray past the first
                # visible face on the approached side.
                eligible=np.flatnonzero((weights>1e-5)&(abs(normals[:,j])>.94*weights))
                seq=eligible[np.argsort(-weights[eligible],kind='stable')[:160]]
                candidates=[]
                for bary in ((1/3,)*3,(.5,.25,.25),(.25,.5,.25),(.25,.25,.5),
                             (.45,.45,.1),(.45,.1,.45),(.1,.45,.45)):
                    candidates.extend(np.einsum('ijk,j->ik',tri[seq],bary))
                candidates.extend(_points(vertices,tri,j))
                if old:candidates.sort(key=lambda p:-abs(p[across]-anchor))
                seen=set()
                for p in candidates:
                    if old and abs(p[across]-anchor)<20.:break
                    if p@n-plane<30:continue
                    key=(round(p[across],3),round(p[axis],3))
                    if key in seen:continue
                    seen.add(key)
                    limits=cast(p)
                    if limits is None:continue
                    for sign,value in zip((-1,1),limits):
                        if old and old[0]['outward'][j]*sign<0:continue
                        d=np.eye(3)[j]*sign
                        pole=p.copy();pole[j]=value
                        distances=(44.,48.,56.,60.,66.,72.,78.,82.,86.,90.,94.,28.,32.,36.,38.,
                                   40.,52.,64.,30.,34.,58.,70.,76.,26.)
                        offsets=[s for s in distances if separated(plate_point(pole+s*d))
                                 and landing(plate_point(pole+s*d))]
                        if not offsets:continue
                        for flat in (True,False):
                            q=pole.copy()
                            pad=tip(q,d,13.,1.5,body,cast,flat,limit_deg=20.)
                            if pad is not None:break
                        if pad is None or conflict(pad):continue
                        row=constraint(q,d)
                        if np.linalg.matrix_rank(prior+[row],tol=1e-6)<=len(prior):continue
                        for s in offsets:
                            base=plate_point(q+s*d)
                            if not separated(base) or not landing(base):continue
                            post=passive_post(base,q,d,1.5,True)
                            if post is None or conflict(post):continue
                            result.append(dict(point=q.tolist(),outward=d.tolist(),radius_mm=1.5,
                                base=base.tolist(),offset_mm=s,screen_angle_deg=20.,flat_patch=flat,
                                supplemental=True,planar_row=row,lever_mm=abs(q[across]-anchor) if old else None))
                            prior.append(row);feet.append(base);hardware.extend(pad+post)
                            return True
                return False
            exhausted=set()
            for j in order:
                if len(result)>=3:break
                if j not in exhausted and not fill(j):exhausted.add(j)
        return result
    owners=[int(i) for i in study['workpieces']]
    groups={i:pv[pt[owner==i]] for i in owners}
    def align_head(lower,upper,r,body,cast):
        # Match the projected sphere contact points, not the two pole coordinates.
        target=np.asarray(sphere_witness(cast.facets,lower,-n,r)['point'])
        q=upper.copy()
        for iteration in range(9):
            w=sphere_witness(cast.facets,q,n,r)
            delta=target-np.array(w['point'])
            delta[axis]=0
            if np.linalg.norm(delta)<1.e-8:
                return (q,probe) if iteration else None
            q+=delta
            if np.linalg.norm(plate_point(q)-plate_point(lower))>3.2:return None
            lim=cast(q)
            if lim is None:return None
            q[axis]=lim[int(n[axis]>0)]
            if (q-lower)@n<.05:return None
            probe=tip(q,n,36.,r,body,cast,limit_deg=32.)
            if probe is None:return None
        return None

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
        samples=list(_points(vertices,tri,axis))
        deeper=tag=='seat' and i in (118,121)
        for limit,p in ((lim,q) for lim,count in [(10.,100),(20.,len(samples) if deeper else 160),(None,len(samples))]
                        for q in samples[:count]):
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
            for radius in (3.,2.,1.5):
                support[axis],clamp[axis]=limits[::int(n[axis])]
                foot=tip(support,-n,13.,radius,body,cast,limit_deg=limit)
                if foot is None:continue
                head=tip(clamp,n,36.,radius,body,cast,limit_deg=limit)
                if head is not None:break
            else:
                why['contact_occlusion_or_gun']+=1;continue
            support_body=passive_post(base,support,-n,radius)
            if support_body is None:
                why['support_stem_or_base']+=1;continue
            if conflict(foot+head+support_body):
                why['S04_or_S14_sample']+=1;continue
            adjusted=align_head(support,clamp,radius,body,cast)
            options=[(clamp,head)]
            if adjusted is not None and not conflict(adjusted[1]):options.insert(0,adjusted)
            for (upper,probe),direction in product(options,(u,-u,v,-v)):
                rear=plate_point(upper)+52*direction
                if not separated(rear,[base]) or not landing(rear):continue
                clamp_body=clamp_post(rear,upper,direction)
                if clamp_body is None:continue
                if conflict(clamp_body):continue
                selected=dict(owner=i,support=support.tolist(),clamp=upper.tolist(),
                        head_shift_mm=float(np.linalg.norm(plate_point(upper)-base)),
                        axis=n.tolist(),base=base.tolist(),pad_radius_mm=radius,
                        arm_direction=direction.tolist(),arm_base=rear.tolist(),locators=[],pin=None,
                        support_height_mm=height,span_mm=float((upper-support)@n))
                stations.append(selected)
                hardware.extend(foot+probe+support_body+clamp_body);feet.extend([base,rear])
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
        if tag=='tube':
            normals=[r['outward'][:2] for r in station['locators']]
            station['side_translation_rank']=int(np.linalg.matrix_rank(normals)) if normals else 0
            station['axial_stop_present']=any(abs(d[1])>.99 for d in normals)
        missing.append(dict(owner=i,needs=['datum and hole fit','restraint rank','individual XYZ adjustment'],
                            side_contact_count=len(station['locators']),reason='nominal contact witnesses only'))
    # Preserve the opposed stations and side stops first. Spread two remaining
    # primary rests by baseline length, then height above that line in plan.
    for st in stations:
        i=st['owner']
        tri=groups[i]
        idx,faces=np.unique(pt[owner==i].ravel(),return_inverse=True)
        body=fcl.CollisionObject(mesh(pv[idx],faces.reshape(-1,3)))
        cast=_raycast(tri,axis)
        rests=st['rests']=[]
        origin=np.array(st['base'])
        candidates=[plate_point(p) for p in _points(pv[idx],tri,axis)]
        for j in range(2):
            if j:
                baseline=np.array(rests[0]['base'])-origin
                transverse=np.cross(n,baseline)/np.linalg.norm(baseline)
            def score(q):
                return abs((q-origin)@transverse) if j else np.linalg.norm(q-origin)
            ordered=sorted(candidates,key=score,reverse=True)
            for limit,base in ((lim,q) for lim,count in [(10.,200),(20.,300),(None,len(ordered))]
                               for q in ordered[:count]):
                if score(base)<5 or not separated(base):continue
                limits=cast(base)
                if limits is None:continue
                p=base.copy()
                p[axis]=limits[::int(n[axis])][0]
                if (p-base)@n<30 or not landing(base):continue
                for r in (3.,2.,1.5):
                    q=p.copy()
                    pad=tip(q,-n,13.,r,body,cast,limit_deg=limit)
                    if pad is None:continue
                    post=passive_post(base,q,-n,r)
                    if post is None or conflict(pad+post):continue
                    rests.append(dict(point=q.tolist(),base=base.tolist(),radius_mm=r,
                                      spread_mm=float(score(base))))
                    hardware.extend(pad+post)
                    feet.append(base)
                    break
                if len(rests)>j:break
            if len(rests)==j:break
    for st in stations:
        if tag=='tube' or len(st['locators'])>=3:continue
        i=st['owner']
        idx,faces=np.unique(pt[owner==i].ravel(),return_inverse=True)
        body=fcl.CollisionObject(mesh(pv[idx],faces.reshape(-1,3)))
        st['locators']=lateral(groups[i],pv[idx],body,st['locators'])
        for row in missing:
            if row['owner']==i:row['side_contact_count']=len(st['locators'])
    # An offset foot can reach a third datum without displacing the two existing
    # supports. Keep a solid elbow below the tapped tip and above the bolt heads.
    for st in stations:
        if len(st['rests'])!=1:continue
        i=st['owner']
        tri=groups[i]
        idx,faces=np.unique(pt[owner==i].ravel(),return_inverse=True)
        body=fcl.CollisionObject(mesh(pv[idx],faces.reshape(-1,3)))
        cast=_raycast(tri,axis)
        origin=np.array(st['support'])
        lateral_axis=np.cross(n,np.array(st['rests'][0]['point'])-origin)
        lateral_axis/=np.linalg.norm(lateral_axis)
        def lever(q):return abs((q-origin)@lateral_axis)
        samples=list(_points(pv[idx],tri,axis))
        if tag=='seat':
            edges=tri[:,1:]-tri[:,0,None]
            normal=np.cross(edges[:,0],edges[:,1])
            area=np.abs(normal[:,axis])
            land=np.flatnonzero((area>.01)&(area>.9*np.linalg.norm(normal,axis=1)))
            faceset=tri[land[np.argsort(-area[land])[:120]]]
            for weights in ((.1,.45,.45),(.45,.1,.45),(.45,.45,.1),(.6,.2,.2),(.2,.6,.2),(.2,.2,.6)):
                samples.extend(np.einsum('ijk,j->ik',faceset,weights))
        samples.sort(key=lever,reverse=True)
        stats=st['rest_search']=Counter()
        tight=tag=='seat' and i in (0,121)
        directions=[u,-u,v,-v]
        if tight:
            directions.extend(np.cos(a)*u+np.sin(a)*v for a in np.arange(1,24)*np.pi/12
                              if abs(np.sin(2*a))>1.e-6)
        seen=set()
        for p in samples:
            if lever(p)<4:break
            stats['offset_samples']+=1
            lim=cast(p)
            if lim is None:continue
            p[axis]=lim[int(n[axis]<0)]
            h=float(p@n-plane)
            if h<68:continue
            stats['accessible_height']+=1
            for r,flat in ((2.,False),(1.5,False),(1.5,True)):
                q=p.copy()
                pad=tip(q,-n,13.,r,body,cast,end_ring=flat,limit_deg=25.)
                if pad is not None:break
            if pad is None and tight:
                q=p.copy()
                pad=tip(q,-n,13.,r,body,cast,narrow=True,limit_deg=15.)
            if pad is None or conflict(pad):continue
            stats['clear_tip']+=1
            found=False
            for depth in ((36.,42.,50.,60.,68.,78.,88.,108.,130.) if tight else (36.,50.,68.,88.,108.,130.)):
                mid=q-depth*n
                if mid@n-plane<32:break
                stem=admit([cyl_probe(q,-n,13,14,4.5),cyl_probe(q,-n,14,depth+4,8)])
                if stem is None:break
                stats['clear_stem']+=1
                key=tuple(np.round(mid/2))
                if tight and key in seen:continue
                seen.add(key)
                for dist,d in product((30.,42.,54.,66.,78.),directions):
                    base=plate_point(mid+dist*d)
                    if not separated(base) or not landing(base):continue
                    stats['free_foot']+=1
                    post=admit([mount_probe(base),cyl_probe(base,n,15,mid@n-plane+4,8),
                                cyl_probe(mid,d,-6,dist+6,8)])
                    if post is None or conflict(stem+post):continue
                    st['rests'].append(dict(point=q.tolist(),base=base.tolist(),radius_mm=r,
                        spread_mm=float(lever(q)),elbow_depth_mm=depth,reach_mm=dist))
                    hardware.extend(pad+stem+post)
                    feet.append(base)
                    found=True
                    stats['installed_candidate']+=1
                    break
                if found:break
            if found:break
    for st in stations:
        i=st['owner']
        if tag!='part' or i!=57 or len(st['locators'])>=3:continue
        idx,faces=np.unique(pt[owner==i].ravel(),return_inverse=True)
        body=fcl.CollisionObject(mesh(pv[idx],faces.reshape(-1,3)))
        st['locators']=lateral(groups[i],pv[idx],body,existing=st['locators'],late=True)
        for row in missing:
            if row['owner']==i:row['side_contact_count']=len(st['locators'])
    for st in stations:
        i=st['owner']
        if (tag,i) not in [('part',57),('seat',0)]:continue
        idx,faces=np.unique(pt[owner==i].ravel(),return_inverse=True)
        body=fcl.CollisionObject(mesh(pv[idx],faces.reshape(-1,3)))
        tri=groups[i]
        center=np.array(st['support'])
        def constraint(q,d):
            return np.r_[d,np.cross(q-center,d)/100]
        prior=[constraint(center,-n)]+[constraint(np.array(r['point']),-n) for r in st['rests']]
        prior.extend(constraint(np.array(r['point']),np.array(r['outward'])) for r in st['locators'])
        if len(prior)!=5:continue
        _,_,vh=np.linalg.svd(prior,full_matrices=True)
        free=vh[-1]
        stats=st['dogleg_search']=Counter()
        edges=tri[:,1:]-tri[:,0,None]
        normals=np.cross(edges[:,0],edges[:,1])
        sizes=np.linalg.norm(normals,axis=1)
        found=False
        for j in (3-axis,0):
            cast=_raycast(tri,j)
            k=3-axis-j
            candidates=list(_points(pv[idx],tri,j))
            flat=np.flatnonzero((sizes>.001)&(abs(normals[:,j])>.93*sizes))
            used=tri[flat[np.argsort(-sizes[flat])[:250]]]
            for a in (.1,.25,.4,.5,.6,.75,.9):
                for shift in range(3):
                    candidates.extend(np.einsum('ijk,j->ik',used,np.roll([a,(1-a)/2,(1-a)/2],shift)))
            def leverage(p):return abs(constraint(p,np.eye(3)[j])@free)
            candidates.sort(key=leverage,reverse=True)
            seen=set()
            for p in candidates:
                if leverage(p)<.07:break
                key=tuple(np.round(p[[k,axis]],2))
                if key in seen:continue
                seen.add(key)
                limits=cast(p)
                if limits is None:continue
                for sign in (1,-1):
                    d=np.eye(3)[j]*sign
                    pole=p.copy();pole[j]=limits[int(sign>0)]
                    stats['samples']+=1
                    for flat_patch in (False,True):
                        q=pole.copy()
                        pad=tip(q,d,13.,1.5,body,cast,end_ring=flat_patch,limit_deg=20.)
                        if pad is not None:break
                    if pad is None or conflict(pad):continue
                    stats['tip']+=1
                    h=float(q@n-plane)
                    side=np.cross(n,d)
                    for reach in (26.,34.,44.,54.,66.,78.):
                        nose=admit([cyl_probe(q,d,13,14,4.5),cyl_probe(q,d,14,reach+4,6)])
                        if nose is None:break
                        stats['nose']+=1
                        joint=q+reach*d
                        for delta in (0.,24.,-24.,36.,-36.,48.,-48.,60.,-60.,72.,-72.):
                            base=plate_point(joint+delta*side)
                            if not separated(base) or not landing(base):continue
                            probes=[mount_probe(base),cyl_probe(base,n,15,h+3,8)]
                            if delta:
                                probes.append(cyl_probe(joint,np.sign(delta)*side,-5,abs(delta)+5,7))
                            post=admit(probes)
                            if post is None or conflict(nose+post):continue
                            upright_probes.setdefault(tuple(np.round(base,5)),[]).append(post[1])
                            st['locators'].append(dict(point=q.tolist(),outward=d.tolist(),base=base.tolist(),
                                radius_mm=1.5,offset_mm=reach,dogleg_mm=delta,lever_ratio=float(leverage(q))))
                            hardware.extend(nose+post+pad);feet.append(base)
                            stats['accepted']+=1
                            found=True
                            break
                        if found:break
                    if found:break
                if found:break
            if found:break
        for row in missing:
            if row['owner']==i:row['side_contact_count']=len(st['locators'])
    for st in stations:
        for loc in st['locators']:
            base=np.array(loc['base'])
            h=float(np.array(loc['point'])@n-plane)
            if h<60:continue
            own=upright_probes.get(tuple(np.round(base,5)),[])
            # Shorter collars can clear near-head obstructions. Compare
            # bending and eccentric torsion using the actual remaining neck.
            options=[]
            length=h-16
            shift=loc.get('dogleg_mm',0.)
            for rad,neck in product((12.5,12.,11.,10.,9.),(18.,28.,40.,56.,72.,88.,104.,120.)):
                if neck>length-15:continue
                benefit=(1-(8/rad)**4)*((length**3-neck**3)/3+1.3*shift**2*(length-neck))
                options.append((benefit,rad,neck))
            for _,rad,neck in sorted(options,reverse=True):
                sleeve,a,b,r=cyl_probe(base,n,16.01,h-neck,rad)
                envelope=cylinder(a-.35*n,b+.35*n,rad+.35)
                if touches(envelope,stock) or blocked(envelope,a-.35*n,b+.35*n,r+.35) or conflict([envelope]):continue
                if any(touches(sleeve,obj) for obj in hardware if obj not in own):continue
                loc['collar_radius_mm']=rad
                loc['neck_mm']=neck
                hardware.append(sleeve)
                break
    for st in stations:
        slopes={0:(.095,-.08),118:(-.19,-.07),121:(-.158,.01)}
        if tag!='seat' or st['owner'] not in slopes:continue
        ram=np.array([*slopes[st['owner']],1.])
        ram/=np.linalg.norm(ram)
        st['clamp_axis']=ram.tolist()
        st['original_pole']=st['clamp']
        st['clamp']=(np.asarray(st['clamp'])+st['pad_radius_mm']*(n-ram)).tolist()
    ears=[]
    ear_search={}
    if tag in ('tube','staged','seat'):
        def side_station(i,j):
            tri=groups[i]
            idx,faces=np.unique(pt[owner==i].ravel(),return_inverse=True)
            body=fcl.CollisionObject(mesh(pv[idx],faces.reshape(-1,3)))
            vertices=pv[idx]
            cast=_raycast(tri,j)
            stats=ear_search[str(i)]=Counter()
            lo,hi=vertices.min(0),vertices.max(0)
            center=(lo+hi)*.5
            # Both clocking plates lie to opposite sides of the tube centre.
            # First approach from between the plates, leaving the outer
            # shoulders and the axial ends accessible where possible.
            preferred=1. if center[j]<np.mean(pv[:,j]) else -1.
            candidates=list(_points(vertices,tri,j))
            # Include face centroids on thin vertical returns and narrow lands.
            edges=tri[:,1:]-tri[:,0,None]
            norms=np.cross(edges[:,0],edges[:,1])
            area=np.linalg.norm(norms,axis=1)
            eligible=np.flatnonzero((area>1e-5)&(abs(norms[:,j])>.965*area))
            chosen=eligible[np.argsort(-area[eligible],kind='stable')[:120]]
            for w in ((.5,.25,.25),(.25,.5,.25),(.25,.25,.5)):
                candidates.extend(np.einsum('ijk,j->ik',tri[chosen],w))
            candidates.sort(key=lambda p:(p[2]>center[2]+10.,abs(p[2]-center[2]),-p[0]))
            sites=[];seen=set()
            for seed in candidates:
                key=tuple(np.round(seed[[1-j,2]],3))
                if key in seen:continue
                seen.add(key)
                if seed@n-plane<45.:continue
                span=cast(seed)
                if span is None or span[1]-span[0]<.2:continue
                sites.append((seed,span))
            stats['opposed_rays']=len(sites)
            extensions=(2.,4.,8.,16.,32.,48.) if tag=='tube' and i==13 else (0.,16.,32.,48.)
            for extension,sign in product(extensions,(preferred,-preferred)):
                d=np.eye(3)[j]*sign
                width=np.eye(3)[1-j]
                for seed,span in sites:
                    pressure=seed.copy();support=seed.copy()
                    pressure[j]=span[int(sign>0)]
                    support[j]=span[int(sign<0)]
                    arm_base=plate_point(pressure+(37+extension)*d)
                    if not separated(arm_base) or not landing(arm_base):continue
                    stats['arm_foot_room']+=1
                    for radius,narrow,limit in ((3.,False,12.),(2.,False,20.),(1.5,True,15.)):
                        p=pressure.copy();q=support.copy()
                        back=tip(q,-d,13.,radius,body,cast,limit_deg=limit,narrow=narrow)
                        if back is None:continue
                        pad=tip(p,d,36.,radius,body,cast,limit_deg=limit,narrow=narrow)
                        if pad is None or conflict(back+pad):continue
                        break
                    else:continue
                    stats['both_tips_clear']+=1
                    arm_base=plate_point(p+(37+extension)*d)
                    if not separated(arm_base) or not landing(arm_base):continue
                    h=float((p-arm_base)@n)
                    # Keep the support column below the shaft. The nominal
                    # swept piston is internal to the 45 mm square envelope.
                    probes=[mount_probe(arm_base),
                            box_probe(arm_base+n*((15+h-22.5)/2),18*width+20*abs(d)+(h-37.5)*n),
                            box_probe(arm_base+n*(h-20.25),18*width+12*abs(d)+4.5*n),
                            box_probe(p+(63.5+extension)*d,45.4*(width+n)+67.4*abs(d)),
                            cyl_probe(p,d,16.,75.+extension,8.),cyl_probe(p,d,55.+extension,82.+extension,15.95)]
                    for sx in (-15.5,15.5):
                        probes.append(cyl_probe(p+sx*(width+np.cross(d,width)),d,22.+extension,30.+extension,6.5))
                    drive=admit(probes)
                    if drive is None or conflict(drive):continue
                    stats['drive_clear']+=1
                    for offset in (40.,52.,58.,34.,46.,64.,70.,76.):
                        base=plate_point(q-offset*d)
                        if not separated(base,[arm_base]) or not landing(base):continue
                        stats['reaction_foot_room']+=1
                        post=passive_post(base,q,-d,radius,True)
                        if post is None or conflict(post):continue
                        if any(touches(x,y) for x in post+back for y in drive+pad):continue
                        ears.append(dict(owner=i,point=p.tolist(),support=q.tolist(),
                            axis=d.tolist(),radius_mm=radius,base=base.tolist(),arm_base=arm_base.tolist(),
                            offset_mm=offset,arm_offset_mm=37.+extension,extension=extension,span_mm=float((p-q)@d),
                            screen_angle_deg=limit,narrow=narrow,release=False))
                        hardware.extend(back+pad+post+drive);feet.extend([base,arm_base])
                        stats['accepted']=1
                        return
        targets={'tube':[13,14],'staged':[127],'seat':[37,158,41,124,135,125]}[tag]
        for i in targets:
            if i not in groups or any(s['owner']==i for s in stations):continue
            for j in (1,0):
                side_station(i,j)
                if any(e['owner']==i for e in ears):break
    def supplement(st):
        i=st['owner']
        tri=groups[i]
        idx,faces=np.unique(pt[owner==i].ravel(),return_inverse=True)
        body=fcl.CollisionObject(mesh(pv[idx],faces.reshape(-1,3)))
        origin=np.asarray(st['support'])
        st['base_normal']=n.tolist()
        def wrench(p,d):return np.r_[d,np.cross(p-origin,d)/100]
        prior=[wrench(origin,-np.array(st['axis']))]
        for r in st.setdefault('locators',[]):prior.append(wrench(np.array(r['point']),np.array(r['outward'])))
        for r in st.setdefault('rests',[]):prior.append(wrench(np.array(r['point']),-n))
        for j in (2,0,1,2,0,1,2):
            if len(prior)>=6:return
            cast=_raycast(tri,j)
            basis=np.eye(3)[j]
            free=np.linalg.svd(prior,full_matrices=True)[2][len(prior):]
            def gain(p):return np.linalg.norm(free@wrench(p,basis))
            done=False
            for p in sorted(_points(pv[idx],tri,j),key=gain,reverse=True)[:480]:
                if gain(p)<.035:break
                limits=cast(p)
                if limits is None:continue
                for sign in ((-1,) if j==2 else (-1,1)):
                    d=sign*basis
                    if d@np.array(st['axis'])>.99:continue
                    q=p.copy();q[j]=limits[int(sign>0)]
                    if q@n-plane<48:continue
                    for narrow in (False,True):
                        a=q.copy()
                        pad=tip(a,d,13.,1.5,body,cast,narrow=narrow,limit_deg=18.)
                        if pad is not None:break
                    if pad is None or conflict(pad):continue
                    if j==2:
                        for depth,reach,t in [(0.,0.,0.)]+list(product((36.,56.,80.),(34.,52.,72.),np.arange(12)*np.pi/6)):
                            arm=np.cos(t)*u+np.sin(t)*v
                            base=plate_point(a+reach*arm)
                            if not landing(base) or not separated(base):continue
                            mid=a-depth*n
                            if mid@n-plane<32:continue
                            if depth:
                                post=admit([mount_probe(base),cyl_probe(a,-n,13,14,4.5),
                                    cyl_probe(a,-n,14,depth+4,8),cyl_probe(base,n,15,mid@n-plane+4,8),
                                    cyl_probe(mid,arm,-6,reach+6,8)])
                            else:post=passive_post(base,a,-n,1.5)
                            if post is None or conflict(post):continue
                            entry=dict(point=a.tolist(),base=base.tolist(),radius_mm=1.5)
                            if depth:entry.update(elbow_depth_mm=depth,reach_mm=reach)
                            st['rests'].append(entry)
                            done=True
                            break
                    else:
                        for offset in (30.,40.,52.,66.,78.):
                            base=plate_point(a+offset*d)
                            if not separated(base) or not landing(base):continue
                            post=passive_post(base,a,d,1.5,True)
                            if post and tag=='tube' and i==13:
                                axis_end=a+offset*d
                                if touches(cylinder(a+13.65*d,axis_end+6.35*d,6.35),stock):continue
                                if touches(cylinder(base+14.65*n,axis_end+.35*n,8.35),stock):continue
                            if post is None or conflict(post):continue
                            st['locators'].append(dict(point=a.tolist(),base=base.tolist(),radius_mm=1.5,
                                outward=d.tolist(),offset_mm=offset))
                            done=True
                            break
                    if done:
                        hardware.extend(pad+post);feet.append(base)
                        prior.append(wrench(a,d))
                        break
                if done:break
    for st in ears:supplement(st)
    for st in stations:
        if tag=='staged' and st['owner']==125:supplement(st)
    def independent(st):
        i=st['owner']
        tri=groups[i]
        idx,faces=np.unique(pt[owner==i].ravel(),return_inverse=True)
        body=fcl.CollisionObject(mesh(pv[idx],faces.reshape(-1,3)))
        origin=np.asarray(st['support'])
        axis=np.asarray(st['axis'])
        def row(p,d):return np.r_[d,np.cross(np.asarray(p)-origin,d)/100.]
        rows=[row(origin,-axis),row(st.get('clamp',st.get('point')),st.get('clamp_axis',axis))]
        rows.extend(row(r['point'],r['outward']) for r in st['locators'])
        rows.extend(row(r['point'],-n) for r in st.get('rests',[]))
        stats=st['supplement65']=Counter()
        normals=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])
        area=np.linalg.norm(normals,axis=1)
        for j in (0,1,2,0,1,2):
            rank=int(np.linalg.matrix_rank(rows,tol=1.e-6))
            stats.setdefault('before',rank)
            if rank==6:break
            free=np.linalg.svd(rows,full_matrices=True)[2][rank:]
            basis=np.eye(3)[j]
            cast=_raycast(tri,j)
            sel=np.flatnonzero(abs(normals[:,j])>.94*area)
            ends=tri[sel[np.argsort(-area[sel])[:100]]]
            points=list(_points(pv[idx],tri,j))
            for weights in ((1/3,)*3,(.5,.25,.25),(.25,.5,.25),(.25,.25,.5)):
                points.extend(np.einsum('ijk,j->ik',ends,weights))
            if not points:continue
            P=np.asarray(points)
            gain=np.linalg.norm(np.cross(P-origin,basis)@free[:,3:].T/100.+free[:,j],axis=1)
            seen=set()
            found=False
            attempts=0
            for k in np.argsort(-gain):
                if gain[k]<.018 or len(seen)>=360 or attempts>=32:break
                p=P[k]
                key=tuple(np.round(np.cross(p,basis)*4))
                if key in seen:continue
                seen.add(key)
                limits=cast(p)
                if limits is None:continue
                for sign in ((-1,) if j==2 else (-1,1)):
                    d=sign*basis
                    a=p.copy();a[j]=limits[int(sign>0)]
                    if a@n-plane<30:continue
                    pad=tip(a,d,13.,1.5,body,cast,narrow=True,limit_deg=18.)
                    if pad is None or conflict(pad):continue
                    attempts+=1
                    stats['tips']+=1
                    h=float(a@n-plane)
                    if j!=2:
                        tangent=np.cross(n,d)
                        for reach in (26.,34.,44.,54.,66.,78.):
                            joint=a+reach*d
                            nose=admit([cyl_probe(a,d,13,14,4.5),cyl_probe(a,d,14,reach+4,6)])
                            if nose is None or conflict(nose):break
                            for shift in (24.,-24.,36.,-36.,48.,-48.,60.,-60.,72.,-72.,0.):
                                base=plate_point(joint+shift*tangent)
                                if not separated(base) or not landing(base):continue
                                probes=[mount_probe(base),cyl_probe(base,n,15,h+3,8)]
                                if shift:probes.append(cyl_probe(joint,np.sign(shift)*tangent,-5,abs(shift)+5,7))
                                else:probes.append(cyl_probe(a,d,14,reach+6,6))
                                post=admit(probes)
                                if post is None or conflict(post):continue
                                post+=nose
                                st['locators'].append(dict(point=a.tolist(),base=base.tolist(),outward=d.tolist(),
                                    radius_mm=1.5,offset_mm=reach,dogleg_mm=shift))
                                found=True
                                break
                            if found:break
                    else:
                        for depth,reach,t in product((36.,46.,66.,90.),(30.,46.,64.,84.),np.arange(12)*np.pi/6):
                            if h-depth<32:continue
                            arm=np.cos(t)*u+np.sin(t)*v
                            base=plate_point(a+reach*arm)
                            if not separated(base) or not landing(base):continue
                            mid=a-depth*n
                            post=admit([mount_probe(base),cyl_probe(a,-n,13,14,4.5),
                                cyl_probe(a,-n,14,depth+4,8),cyl_probe(base,n,15,h-depth+4,8),
                                cyl_probe(mid,arm,-6,reach+6,8)])
                            if post is None or conflict(post):continue
                            st.setdefault('rests',[]).append(dict(point=a.tolist(),base=base.tolist(),
                                radius_mm=1.5,elbow_depth_mm=depth,reach_mm=reach))
                            found=True
                            break
                    if found:
                        hardware.extend(pad+post);feet.append(base)
                        rows.append(row(a,d))
                        break
                if found:break
        # Preserve the original placements. Try raised/dropped transverse bridges
        # only for remaining modes, sampling distinct strips across the face.
        stats['before_bridge']=int(np.linalg.matrix_rank(rows,tol=1.e-6))
        def bridge(a,d,pad):
            h=float(a@n-plane)
            tangent=np.cross(n,d)
            for reach in (25.,32.,42.,54.,68.,86.,104.):
                joint=a+reach*d
                nose=admit([cyl_probe(a,d,13,14,4.5),cyl_probe(a,d,14,reach+4,6)])
                if nose is None or conflict(nose):break
                stats['nose_clear']+=1
                sites=[]
                for shift in (26.,-26.,42.,-42.,56.,-56.,72.,-72.,92.,-92.,112.,-112.):
                    base=plate_point(joint+shift*tangent)
                    if not separated(base) or not landing(base):continue
                    mount=admit([mount_probe(base)])
                    if mount is not None and not conflict(mount):sites.append((shift,base,mount))
                if not sites:continue
                stats['sites']+=len(sites)
                for rise in (-22.,22.,-36.,36.,-52.,52.,-72.,72.,-94.,94.):
                    if h+rise<32:continue
                    bend=admit([cyl_probe(joint,np.sign(rise)*n,-4,abs(rise)+4,7)])
                    if bend is None or conflict(bend):continue
                    stats['bend_clear']+=1
                    for shift,base,mount in sites:
                        parts=admit([cyl_probe(joint+rise*n,np.sign(shift)*tangent,-5,abs(shift)+5,7),
                                     cyl_probe(base,n,15,h+rise,8)])
                        if parts is None or conflict(parts):continue
                        st['locators'].append(dict(point=a.tolist(),base=base.tolist(),outward=d.tolist(),
                            radius_mm=1.5,offset_mm=reach,dogleg_mm=shift,rise_mm=rise))
                        hardware.extend(pad+nose+bend+mount+parts)
                        feet.append(base)
                        rows.append(row(a,d))
                        stats['bridges']+=1
                        return True
            return False
        for j in (0,1,0,1):
            rank=int(np.linalg.matrix_rank(rows,tol=1.e-6))
            if rank==6:break
            basis=np.eye(3)[j]
            free=np.linalg.svd(rows,full_matrices=True)[2][rank:]
            cast=_raycast(tri,j)
            P=np.asarray(list(_points(pv[idx],tri,j)))
            if not len(P):continue
            gain=np.linalg.norm(np.cross(P-origin,basis)@free[:,3:].T/100.+free[:,j],axis=1)
            seen=set()
            count=Counter()
            found=False
            for k in np.argsort(-gain):
                if gain[k]<.018 or len(seen)>=320 or min(count[-1],count[1])>=24:break
                p=P[k]
                key=tuple(np.round(np.cross(p,basis)/1.5))
                if key in seen:continue
                seen.add(key)
                limits=cast(p)
                if limits is None:continue
                for sign in (-1,1):
                    if count[sign]>=24:continue
                    d=sign*basis
                    a=p.copy();a[j]=limits[int(sign>0)]
                    if a@n-plane<30:continue
                    pad=tip(a,d,13.,1.5,body,cast,narrow=True,limit_deg=18.)
                    if pad is None or conflict(pad):continue
                    count[sign]+=1
                    stats['bridge_tips']+=1
                    if bridge(a,d,pad):
                        found=True
                        break
                if found:break
        stats['after']=int(np.linalg.matrix_rank(rows,tol=1.e-6))
    for st in ears+stations:
        if st['owner'] in {'seat':(37,124),'staged':(125,127),'tube':(13,14)}.get(tag,()):
            independent(st)
    report=dict(tag=tag,release=False,owner_count=len(owners),station_count=len(stations),
                ears=ears,ear_search=ear_search,
                new_blank_bounds_mm=bounds.tolist(),new_blank_required=True,
                stations=stations,missing=missing,records=records,
                assumptions=['JT owner numbers only; not confirmed part numbers or manufacturing datums.',
                'Ball-end axial approach; tip coordinates are axial poles. Verify point loading separately.',
                'One eight-point ring at 80% radius screens holes and slopes. Ball and shank clearances screened separately.',
                'One contact pair alone cannot establish six-axis restraint. No inferred bore is promoted to a locating pin.',
                '42x40 seats on enlarged rectangular plate. Old bores and openings not retained. Verify base access.',
                'Full JT facet prism boundaries on straight approach, weld and retreat. No robot or hoses.',
                'No pressure, tolerances, continuous motion, compliance, clamp force or safety approval.'])
    assert {r['owner'] for r in missing}==set(owners)
    (out/(tag+'-locator43.json')).write_text(json.dumps(report,indent=2,allow_nan=False))
    return report

