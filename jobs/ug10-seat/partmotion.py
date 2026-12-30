"""Part 2 rigid motion screen in mm, original and as-built pneumatic layouts."""
import json
import math

import fcl
import numpy as np


def _air_travel(solids,k):
    """Recover stroke from the actual end faces and verify the sliding pair."""
    import cadquery as cq
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    def bb(s):
        b=Bnd_Box()
        BRepBndLib.AddOptimal_s(s.wrapped,b,False,False)
        return b.Get()
    def axes(s):
        for f in s.Faces():
            if f.geomType()!='CYLINDER':continue
            c=BRepAdaptor_Surface(f.wrapped).Cylinder()
            if abs(c.Axis().Direction().Y())<.999999:continue
            x,y,z=c.Location().Coord()
            box=bb(f)
            yield c.Radius(),x,z,box[1],box[4]
    lead,stop,guide,nut,jaw=[solids[k+'_'+name] for name in
                            ('CLAMP_BODY','STOP_SLEEVE','GUIDE','NUT','JAW')]
    available=bb(jaw)[1]-bb(nut)[4]
    stroke=bb(lead)[1]-bb(stop)[4]
    if not 0<stroke<500:raise ValueError((k,'invalid stop position',stroke))
    r,x,z,front,rear=max(axes(lead))
    rod_r=max(q[0] for q in axes(lead) if q[3]>=rear-1e-5)
    bore,bx,bz,lo,hi=min(q for q in axes(guide)
                         if q[0]>=r-1e-6 and q[3]<=front+1e-6 and q[4]>=rear-1e-6)
    radial=bore-r-math.hypot(bx-x,bz-z)
    def common(a,b):
        return sum(abs(s.Volume()) for s in a.intersect(b).Solids())
    def cyl(a,b,radius):
        return cq.Solid.makeCylinder(radius,b-a,(x,a,z),(0,1,0))
    # Bound every position of the piston and shank during the axial stroke.
    piston=cyl(front-stroke,rear,r)
    rod=cyl(rear-stroke,bb(lead)[4],rod_r)
    body_hits={name:sum(common(q,s) for q in (piston,rod))
               for name,s in [('guide',guide),('nut',nut),('stop',stop)]}
    endpoint=lead.translate((0,-stroke,0))
    stop_gap=endpoint.distance(stop)
    penetration=common(endpoint,stop)
    beyond=common(lead.translate((0,-stroke-.01,0)),stop)
    shoulder=available-stroke
    result=dict(stroke_mm=stroke,radial_clearance_mm=radial,
                piston_diameter_mm=2*r,bore_diameter_mm=2*bore,
                rear_room_mm=front-lo-stroke,front_room_mm=hi-rear,
                rod_diameter_mm=2*rod_r,swept_overlap_mm3=body_hits,
                stop_gap_mm=stop_gap,stop_common_mm3=penetration,
                extra_001_mm_common_mm3=beyond,
                shoulder_clearance_mm=shoulder,
                clear=bool(radial>0 and front-lo-stroke>=-1e-6 and hi-rear>=-1e-6
                           and shoulder>0 and max(body_hits.values())<1e-6
                           and stop_gap<1e-6 and penetration<1e-6 and beyond>.001))
    return available,stroke,result


def run(solids, pv, pt, out, mesh,air=False):
    keys = ('A1','A2','A3','S4')
    rigid = {k:(k+'_CLAMP_BODY', k+'_JAW') for k in keys}
    moving = {n for pair in rigid.values() for n in pair}
    zero = np.zeros(3)
    req = fcl.CollisionRequest()
    ident = np.eye(3)
    pv = np.asarray(pv,dtype=float)
    lo,hi = pv.min(0),pv.max(0)
    geom = {}
    bounds = {}
    tris = {}
    for n,s in solids.items():
        v,t = s.tessellate(.04,.1)
        v = np.array([p.toTuple() for p in v],dtype=float)
        t = np.asarray(t,dtype=np.int32)
        geom[n] = mesh(v,t)
        bounds[n] = (v.min(0),v.max(0))
        tris[n] = (v,t)
    prod = mesh(pv,pt)

    def obj(g,shift):
        return fcl.CollisionObject(g,fcl.Transform(ident,np.asarray(shift,dtype=float)))
    def hit(a,b):
        return bool(fcl.collide(a,b,req,fcl.CollisionResult()))
    def overlap(a,b,c,d):
        return bool(np.all(b+1e-6>=c) and np.all(d+1e-6>=a))
    def xyz(p):
        return [round(float(x),4) for x in p]
    def swept(n,delta):
        # Pure translation of a triangular surface: include the two end caps
        # and the swept quads of every edge. Drop zero-area parallel quads.
        v,t = tris[n]
        e = np.unique(np.sort(t[:,[0,1,1,2,2,0]].reshape(-1,2),axis=1),axis=0)
        u,w = e.T
        use = np.linalg.norm(np.cross(v[w]-v[u],delta),axis=1)>1e-10
        u,w = u[use],w[use]
        k = len(v)
        faces = np.vstack([t,t+k,np.c_[u,w,w+k],np.c_[u,w+k,u+k]])
        return mesh(np.vstack([v,v+delta]),faces)
    closed = {n:obj(g,zero) for n,g in geom.items()}
    product = obj(prod,zero)
    offsets = {n:zero for n in geom}
    actuators = {}
    pneumatic={}
    for k in keys:
        lead,jaw = rigid[k]
        nut = k+'_NUT'
        if air:
            available,travel,pneumatic[k]=_air_travel(solids,k)
        else:
            available = float(solids[jaw].BoundingBox().ymin-solids[nut].BoundingBox().ymax)
            travel = max(0.,math.floor((available-1.)*2)/2)
        delta = np.array([0.,-travel,0.])
        samples = max(1,math.ceil(travel/.5))
        # Nominal-thread diameters coincide by design. Check the one mating
        # pair for positive solid interference instead of counting its skin.
        engagement = []
        for step in (0.,.5,1.):
            shifted = solids[lead].translate(tuple(delta*step))
            engagement.append(round(float(shifted.intersect(solids[nut]).Volume()),7))
        contacts = []
        swept_hits = []
        for n in (lead,jaw):
            offsets[n]=delta
            a,b = bounds[n]
            c,d = a+np.minimum(zero,delta), b+np.maximum(zero,delta)
            pairs = [(m,ob) for m,ob in closed.items() if m not in rigid[k]
                     and not (n==lead and (m==nut or (air and m in (k+'_GUIDE',k+'_STOP_SLEEVE'))))
                     and overlap(c,d,*bounds[m])]
            pairs.append(('PRODUCT',product))
            for m,ob in pairs:
                for j in range(samples+1):
                    if hit(obj(geom[n],delta*(j/samples)),ob):
                        contacts.append([n,m,round(travel*j/samples,4)])
                        break
            if travel>0:
                shell = obj(swept(n,delta),zero)
                swept_hits.extend([[n,m] for m,ob in pairs if hit(shell,ob)])
        def dist(n,d):
            return round(float(fcl.distance(obj(geom[n],d),product,
                               fcl.DistanceRequest(),fcl.DistanceResult())),5)
        actuators[k] = dict(axis=[0,-1,0], available_mm=round(available,4),
            travel_mm=travel, shoulder_margin_mm=round(available-travel,4),
            samples=samples+1, first_hits=contacts, sweep_hits=swept_hits,
            nominal_nut_pair_overlap_mm3=engagement, closed_jaw_gap_mm=dist(jaw,zero),
            open_jaw_gap_mm=dist(jaw,delta), open_shift_mm=xyz(delta),
            clear=bool(travel>0 and not contacts and not swept_hits and max(engagement)<.001
                       and (not air or pneumatic[k]['clear'])))

    # All clamps open together. Keep locating buttons, rails, bridges, feet
    # and stops in place. Run reverse loading along the same paths by symmetry.
    op = {n:obj(g,offsets[n]) for n,g in geom.items()}
    obox = {n:(a+offsets[n],b+offsets[n]) for n,(a,b) in bounds.items()}
    from scipy.spatial.transform import Rotation
    turns={}
    for k in keys:
        pivot=np.array(solids[k+'_HINGE'].Center().toTuple())
        pin=k+'_LOCKPIN'
        pinhits=[]
        overlap_pin=0.
        overlap_hinge=0.
        end=pin+'_END'
        cheeks=(k+'_BRIDGE',) if air else (k+'_LEFT',k+'_RIGHT')
        # Check axial withdrawal at nominal thread and left cheek, followed
        # by a lateral transfer past the forward edge of the fixture.
        for mm in range(25):
            pos=np.array([-float(mm),0.,0.])
            pr=obj(geom[end],pos)
            if hit(pr,product):pinhits.append('nut vs product')
            for n,b in op.items():
                if n in (end,pin,*cheeks):continue
                if hit(pr,b):pinhits.append('nut vs '+n)
            nutbody=solids[end].translate(tuple(pos))
            for mate in (pin,*cheeks):
                overlap_pin=max(overlap_pin,abs(nutbody.intersect(solids[mate]).Volume()))
        def park(name,xout):
            extent=math.ceil(bounds[name][1][1]-min(lo[1],*(p[0][1] for p in obox.values()))+2) if air else 130
            for dy in range(extent+1):
                pr=obj(geom[name],np.array([xout,-float(dy),0.]))
                if hit(pr,product):pinhits.append(name+' vs product')
                for n,b in op.items():
                    if n!=name and hit(pr,b):pinhits.append(name+' vs '+n)
            op.pop(name);obox.pop(name)
        park(end,-24.)
        for mm in range(61):
            pr=obj(geom[pin],np.array([float(mm),0.,0.]))
            if hit(pr,product):pinhits.append('product')
            translated=solids[pin].translate((float(mm),0.,0.))
            for mate in (*cheeks,k+'_SLIDE'):
                overlap_pin=max(overlap_pin,abs(translated.intersect(solids[mate]).Volume()))
            for n,b in op.items():
                if n not in (pin,*cheeks,k+'_SLIDE') and hit(pr,b):pinhits.append(n)
        park(pin,60.)
        group=[k+'_'+s for s in ('SLIDE','GUIDE','NUT','CLAMP_BODY','JAW')]
        if air:group.append(k+'_STOP_SLEEVE')
        failures={}
        for angle in range(97):
            R=Rotation.from_euler('x',-angle,degrees=True).as_matrix()
            linked=solids[k+'_SLIDE'].rotate(tuple(pivot),tuple(pivot+[1.,0.,0.]),-angle)
            overlap_hinge=max(overlap_hinge,abs(linked.intersect(solids[k+'_HINGE']).Volume()))
            for name in group:
                d=pivot-R@pivot+R@offsets[name]
                pr=fcl.CollisionObject(geom[name],fcl.Transform(R,d))
                if hit(pr,obj(prod,zero)):failures.setdefault(name+' vs product',angle)
                for n,b in op.items():
                    if n in group or (n==k+'_HINGE' and name==k+'_SLIDE'):continue
                    if hit(pr,b):failures.setdefault(name+' vs '+n,angle)
                if angle==96:
                    op[name]=pr
                    verts=tris[name][0]@R.T+d
                    obox[name]=(verts.min(0),verts.max(0))
                    tris[name]=(verts,tris[name][1])
                    offsets[name]=np.zeros(3)
        if overlap_pin>.001:pinhits.append('pin interference')
        if overlap_hinge>.001:failures['hinge interference']=overlap_hinge
        turns[k]=dict(pin_hits=sorted(set(pinhits)),turn_contacts=failures,pin_common_mm3=overlap_pin,hinge_common_mm3=overlap_hinge)
    frame_min = np.min([a for a,b in obox.values()],axis=0)
    frame_max = np.max([b for a,b in obox.values()],axis=0)

    def path(waypoints):
        current=zero
        tested=0
        for leg,target in enumerate(waypoints,1):
            delta=target-current
            steps=max(1,int(math.ceil(np.linalg.norm(delta))))
            smin=lo+np.minimum(current,target)
            smax=hi+np.maximum(current,target)
            near=[n for n,(a,b) in obox.items() if overlap(smin,smax,a,b)]
            for j in range(steps+1):
                shift=current+delta*(j/steps)
                wp=obj(prod,shift)
                tested+=1
                hits=[n for n in near if overlap(lo+shift,hi+shift,*obox[n]) and hit(wp,op[n])]
                if hits:
                    return dict(clear=False,leg=leg,first_sample_mm=xyz(shift),
                                first_hits=hits,samples=tested)
            # Continuous surface screen for any path that survived sampling.
            # Translate each affected fixture member oppositely; this avoids
            # very large swept meshes of the whole workpiece.
            if np.linalg.norm(delta)>1e-8:
                for n in near:
                    hull = obj(swept(n,-delta),offsets[n]-current)
                    if hit(hull,product):
                        return dict(clear=False,leg=leg,first_hits=[n],
                                    sweep_only=True,samples=tested)
            current=target
        separated=not overlap(lo+current,hi+current,frame_min,frame_max)
        return dict(clear=separated,samples=tested,first_hits=[],end_separated=separated)

    candidates={}
    for i,ax in enumerate('XYZ'):
        for sign in (-1,1):
            target=zero.copy()
            target[i]=frame_max[i]-lo[i]+10 if sign>0 else frame_min[i]-hi[i]-10
            candidates[('+' if sign>0 else '-')+ax]=[target]
    # Offset away from the right stop (-X), back pads (-Y) and lower
    # supports (+Z). Headroom to the lowest bridge constrains the lift.
    headroom=min(obox[k+'_BRIDGE'][0][2] for k in keys)-hi[2]
    for d in (3.,8.,14.):
        h=min(d,float(headroom-1.))
        if h<=0: continue
        shift=np.array([-2.,-d,h])
        for ax,i in (('-X',0),('-Y',1),('-Z',2)):
            end=shift.copy()
            end[i]=candidates[ax][0][i]
            candidates['offset_'+str(int(d))+'_'+ax]=[shift,end]
    # Separate the part from its rear buttons first, then check small
    # misalignment excursions during withdrawal rather than only diagonal exits.
    for distance in (5.,15.):
        for dx,dz in [(-1.,0.),(1.,0.),(0.,1.),(0.,-1.)]:
            s0=np.array([0.,-distance,0.])
            s1=s0+np.array([dx,0.,dz])
            s2=s1.copy()
            s2[1]=candidates['-Y'][0][1]
            candidates['step_%g_%g_%g'%(distance,dx,dz)]=[s0,s1,s2]
    paths={}
    for label,pts in candidates.items():
        paths[label]=dict(waypoints_mm=[xyz(p) for p in pts],**path(pts))
    free=[name for name,x in paths.items() if x['clear']]
    clear=all(v['clear'] for v in actuators.values()) and not any(v['pin_hits'] or v['turn_contacts'] for v in turns.values())
    report=dict(units='mm',release=False,verified_for_production=False,
        scope='Closed screw to retracted and reverse; straight unloading/loading candidates; world XYZ',
        source='Part 2 JT triangle mesh; fixture CadQuery solids tessellated at 0.04 mm, 0.1 rad',
        opening=actuators,turns=turns,opening_clear=clear,rigid_egress=paths,
        clearance_candidate_paths=free if clear else [],
        max_path_step_mm=1,travel_is_estimated=True,
        limitations=['Thread pitch, rotation, access for tools, operator and clamp forces are not verified.',
          'Nominal mating thread interface checked separately at start, midpoint and end without helical geometry.',
          'Translation-only paths; no removal of bolted members, no assumed swing hinge or flexible product.',
          'Failed candidates do not exclude other paths. Loading is the reverse of rigid unloading only.',
          'No robot links, hoses, weld shrinkage, tolerances, safety margin or physical tests.'])
    if air:
        report.update(scope='Final pneumatic solids, withdrawal to hard stops, sequential pin removal, 96 degree swing and rigid egress',
                      travel_is_estimated=False, pneumatic=pneumatic,fixture_members=len(solids),
                      limitations=['Stroke from modeled stop faces. Pneumatic fittings, tubing, seals, pressure and tolerances not validated.',
                                   'Pin withdrawal at 1 mm and rigid swing at 1 degree increments. No continuous rotational sweep or parked pin storage assumed.',
                                   'Unloading paths screened by translation of the rigid JT mesh. No robot, operator, hot part or deformation envelope.'])
    (out/('part-air-motion.json' if air else 'part-motion.json')).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    print('PART_MOTION opening',clear,'candidate paths',report['clearance_candidate_paths'],flush=True)
    return report
