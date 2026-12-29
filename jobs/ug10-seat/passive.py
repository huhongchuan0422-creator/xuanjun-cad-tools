"""Independently supported passive cartridges for the cross-tube design study.
All threads shown with coincident pitch cylinders. Coil geometry is an installed
space claim only. No operating instructions or load ratings are implied.
"""
import math,json,itertools
import numpy as np

ANGLE=58.
STATIONS=(307.,357.,410.,460.)
AXIS=np.array([math.cos(math.radians(ANGLE)),0.,math.sin(math.radians(ANGLE))])
STROKE=32.
TAKEUP=.8
def build(cq,add,cx,cz,box,rod,cutters):
    p=15.3505 # M32x2 basic pitch radius
    details=[]
    for i,y in enumerate(STATIONS,1):
        start=np.array((cx,y,cz))
        def point(s):return tuple(start+s*AXIS)
        def ring(a,b,r):return cq.Solid.makeCylinder(r,b-a,point(a),tuple(AXIS))
        def plane(a):return cq.Workplane(cq.Plane(origin=point(a),xDir=(0,1,0),normal=tuple(AXIS)))
        key=f'Tube_R{i}_'
        x=cx+41
        # All four base screws enter from below, none hidden by the cartridge.
        base=box(x,y,24,42,38,16)
        stem=box(x,y,40,22,24,cz+74-40)
        tower=base.fuse(stem,ring(72,120,21)).cut(ring(5,162,p))
        taps=[]
        for j,(u,v) in enumerate(itertools.product([x-13,x+13],[y-11,y+11]),1):
            cutters.extend((rod(u,v,-1,5.8,8),rod(u,v,6,3.4,19)))
            taps.append(rod(u,v,23,2.675,13).fuse(rod(u,v,35,2.5,3)).clean())
            bolt=rod(u,v,7,3,17).fuse(rod(u,v,1,5,6),rod(u,v,24,2.675,11))
            recess=cq.Workplane("XY",origin=(u,v,0)).polygon(6,5.774).extrude(5).val()
            add(key+'base_M6_'+str(j),bolt.cut(recess).clean())
        add(key+'stand',tower.cut(*taps).clean())
        # Front gland, 0.8 captive travel, self-contained compression stack.
        # The external travel thread extends past the entire support after opening.
        case=ring(34,139,p).cut(ring(33,46.5,12.513),ring(46.5,102.9,12))
        drive=plane(139).polygon(6,27.7128).extrude(12).val()
        add(key+'sleeve',case.fuse(drive).clean())
        gland=ring(34,46.5,12.513).cut(ring(33,47,6.1))
        for v in (-9,9):
            gland=gland.cut(cq.Solid.makeCylinder(1.5,6,tuple(start+33*AXIS+(0,v,0)),tuple(AXIS)))
        add(key+'gland',gland.clean())
        # D22 guided plunger and annular spring envelope D22/D14.
        # Insert piston through the gland before fitting the pad. Blind M6
        # thread with a matched 2 mm transverse retaining pin. Pilot dimensions
        # are separate from the nominal pitch-diameter solid.
        piston=ring(22,47.3,6).fuse(ring(47.3,53.3,11))
        cross=rod(*tuple(start+27.*AXIS+(0,-8.,0)),1.,16.,(0,1,0))
        piston=piston.cut(ring(21,34,2.675),ring(33,36,2.5),cross)
        add(key+'piston',piston.clean())
        add(key+'retainer',rod(*tuple(start+27.*AXIS+(0,-5.5,0)),1.,11.,(0,1,0)))
        add(key+'spring_envelope',ring(53.3,102.9,11).cut(ring(53,103,7)))
        nut=plane(120).polygon(6,43.87862).extrude(13).val().cut(ring(119,134,p))
        add(key+'jam',nut.clean())
        # Contact face fitted against original display triangles, not the bounding tube.
        pad=add.fit(lambda dz:ring(18-dz,22,8),5.)
        # Bracket the first display-surface contact along the actual feed
        # axis. Do not credit any force when a shoe hits its lip first.
        low=0.;high=TAKEUP
        def distance(x):return add.surface_gap(pad.translate(tuple(-x*AXIS)))
        if distance(low)<=0 or distance(high)>0:
            raise ValueError('No usable axial contact interval '+key)
        for _ in range(20):
            mid=(low+high)*.5
            if distance(mid)>0:low=mid
            else:high=mid
        # The neutral STEP retains the small review clearance. Motion starts
        # on the free side of the detected contact, with actual residual stroke.
        add(key+'pad',pad.fuse(ring(22,32,2.675)).cut(cross).clean())
        details.append(dict(prefix=key,y=y,angle=ANGLE,center=start.tolist(),stroke=STROKE,
                       contact_bounds_mm=[low,high],contact_approach_mm=max(0.,low-.000002),face_s=float(22-pad.Volume()/(64*math.pi)),initial_gap=add.surface_gap(pad)))
    add.passive=details

def release(cq,parts,add,out):
    # Model the cartridge before original fasteners are extracted. No claim
    # that unloading is permitted or that an actuator is supporting the part.
    opened=dict(parts);summary=[]
    def possible(a,b):
        return all(getattr(a,i+'min')<=getattr(b,i+'max') and getattr(a,i+'max')>=getattr(b,i+'min') for i in 'xyz')
    for q in add.passive:
        key=q['prefix']
        def at(s):return tuple(np.array(q['center'])+s*AXIS)
        group=['pad','piston','retainer','spring_envelope','sleeve','gland','jam']
        moving={key+k for k in group}
        fixed={n:(p,p.BoundingBox()) for n,p in opened.items() if n not in moving}
        results=[];min_gap=1.e9;checks=0;states=[];self_hits=[];total=0
        # The freed nut stays on the body. A round outer envelope bounds all
        # rotations of both hexagons during release. Tool access is separate.
        nut_swept=cq.Solid.makeCylinder(21.95,46,at(120),tuple(AXIS))
        key_swept=cq.Solid.makeCylinder(14,44,at(139),tuple(AXIS))
        clearance_tools=[]
        for label,obj in [('nut_rotation',nut_swept),('hex_rotation',key_swept),
                          ('socket',cq.Solid.makeCylinder(16,118,at(139),tuple(AXIS))),
                          ('jam_access',cq.Solid.makeCylinder(24,125,at(120.01),tuple(AXIS)))]:
            b=obj.BoundingBox()
            hits=[n for n,(s,bb) in fixed.items() if possible(b,bb) and abs(obj.intersect(s).Volume())>.001]
            clearance_tools.append([label,hits,add.surface_gap(obj)])
        # Distinct fixed/moving faces checked using exact solid volume.
        pickup=TAKEUP-q['contact_approach_mm']
        for step in [-1.,0.,.1,.4,pickup,.8]+list(np.arange(1.,STROKE+1.,1.)):
            d=max(0.,step);lag=min(d+q['contact_approach_mm'],TAKEUP)
            for k in group:
                shift=d if k not in ('piston','pad','retainer','spring_envelope') else d-lag
                if k=='jam':shift=d+(0. if step<0 else 1.)
                obj=parts[key+k].translate(tuple(shift*AXIS))
                if k=='spring_envelope':
                    h=49.6+lag
                    start=at(53.3+shift)
                    obj=cq.Solid.makeCylinder(11,h,start,tuple(AXIS)).cut(cq.Solid.makeCylinder(7,h+2,at(52.3+shift),tuple(AXIS)))
                b=obj.BoundingBox()
                for n,(s,bb) in fixed.items():
                    if not possible(b,bb):continue
                    vol=abs(obj.intersect(s).Volume());checks+=1
                    if vol>.001:results.append([float(step),k,n,vol])
                clear=add.surface_gap(obj)
                min_gap=min(min_gap,clear)
                if clear<=0:results.append([float(step),k,'tube',clear])
                opened[key+k]=obj
            # The front seat follows the plunger and the rear follows the shell.
            # Check all inner pairs at every pose; also reject a floating spring.
            for first,second in itertools.combinations(sorted(moving),2):
                total+=1
                left,right=opened[first],opened[second]
                if not possible(left.BoundingBox(),right.BoundingBox()): continue
                vol=abs(left.intersect(right).Volume())
                if vol>.001:self_hits.append([float(step),first,second,vol])
            spring=opened[key+'spring_envelope']
            nose=opened[key+'piston'];shell=opened[key+'sleeve']
            length=spring.Volume()/(math.pi*72.)
            front=nose.distance(spring);rear=shell.distance(spring)
            lip=nose.distance(opened[key+'gland'])
            assert max(front,rear)<.0001 and abs(length-49.6-lag)<.0001
            states.append([float(step),float(lag),float(length),float(front),float(rear),float(lip)])
        # Validate moved piston, lip and spring contacts at the end of the stroke.
        internal=[]
        for n,m in itertools.combinations(sorted(moving),2):
            vol=abs(opened[n].intersect(opened[m]).Volume())
            if vol>.001:internal.append([n,m,vol])
        # Static geometric retention test. The nominal pitch cylinders
        # slide in isolation; an engaged pin must obstruct axial separation.
        pin=parts[key+'retainer'];pad=parts[key+'pad'];nose=parts[key+'piston']
        pin_block=[];thread_release=[]
        for delta in (.1,.5,1.,2.):
            if_pulled=pad.translate(tuple(-delta*AXIS))
            pin_block.append([delta,abs(if_pulled.intersect(pin).Volume()),abs(nose.translate(tuple(delta*AXIS)).intersect(pin).Volume())])
        for delta in range(12):
            thread_release.append(abs(pad.translate(tuple(-float(delta)*AXIS)).intersect(nose).Volume()))
        # Pin and thread engagement are independent geometric checks only.
        under=[]
        for j in range(1,5):
            b=parts[key+'base_M6_'+str(j)].BoundingBox()
            tool=cq.Solid.makeCylinder(3.,80,((b.xmin+b.xmax)/2,(b.ymin+b.ymax)/2,-79.01))
            under.append([n for n,(s,bb) in fixed.items() if possible(tool.BoundingBox(),bb) and abs(tool.intersect(s).Volume())>.001])
        summary.append(dict(**q,states=states,pin_block=pin_block,pad_without_pin=thread_release,internal_checks=total,internal_hits=self_hits,pair_checks=checks,motion_hits=results,opened_intersections=internal,
             tools=clearance_tools,lower_access=under,minimum_mesh_gap=min_gap))
    (out/'passive.json').write_text(json.dumps(dict(release=False,heads=summary,coils='D4 wire, mean D18, assumed eight active turns, 56 mm free, 49.6 installed, preload captured with 0.8 mm stroke. Envelope only.',scope='Central neutral model. Sequential discrete withdrawal before removal of original locks. Threads, pad contact pressure, tooling, spring life, locking and load transfer are not certified.'),indent=2))
    return opened
