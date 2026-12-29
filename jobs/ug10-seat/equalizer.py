"""R19 tube equalizing rocker. Model a free pivot, never a qualified safety function."""
import math,json
from pathlib import Path

def build(cq,add,heads,box,rod,foot,gap):
    y1,y2=[row[2] for row in heads]
    y=(.8*y1+y2)/1.8
    positive=(1,0,0)
    def pin(x,r,l):
        return rod(x,y,57.,r,l,positive)
    prefix='Tube_EQ_'
    foot('Tube_EQ',1516.,y,92.,68.,ears=True)
    # Shaft, shoulder and relieved end, with a socket in the flange.
    axle=pin(1479,8,74.2).fuse(pin(1472,12,7),pin(1553.2,5.513,15.8))
    key=cq.Workplane("YZ",origin=(1471,y,57.)).polygon(6,9.237604).extrude(6).val()
    add(prefix+'axle',axle.cut(key).clean())
    # Seat the washer on the cheek, clear the shoulder so clamping the nut
    # cannot preload the beam laterally. Simplified M12 pitch surface only.
    add(prefix+'washer',pin(1553,12,2.5).cut(pin(1552,6.5,4.5),pin(1552,8.25,1.6)))
    nut=cq.Workplane("YZ",origin=(1555.5,y,57.)).polygon(6,20.78461).extrude(10.).val()
    add(prefix+'nut',nut.cut(pin(1554,5.513,14)))
    beam=box(1503,(y1+y2)/2,43,22,y2-y1+26,28)
    beam=beam.fuse(box(1518.5,y1,43,53,26,28),box(1516,y,43,50,32,28),
                   box(1504,y2,43,24,26,28)).clean().cut(pin(1490,10,52))
    # Let the rocker lift past the column flanges and all four hex drives.
    for station in (252.,515.):
        beam=beam.cut(rod(1535.866,station,40,28.,34))
        for sy in (-16.5,16.5):beam=beam.cut(rod(1513.366,station+sy,40,3.6,34))
    moving={}
    def item(k,body):
        solid=body.clean()
        moving[k]=solid
        add(k,solid)
    # Replaceable flanged sleeves, nominal sliding surface in the neutral position.
    for i,(x,l) in enumerate(((1491.,1490.2),(1525.,1541.))):
        sleeve=pin(x,10,16).fuse(pin(l,12,.8)).cut(pin(1489,8,54))
        item(prefix+'bush_'+str(i+1),sleeve)
    for name,x,v,z,r in heads:
        # A single machined stud and pad, clamped by a separate jam nut.
        # Capture the top surface at the original product coordinates.
        bore=4.513
        beam=beam.cut(rod(x,v,52,bore,20),rod(x,v,49,4.25,4))
        nut=cq.Workplane("XY",origin=(x,v,71.)).polygon(6,18.47521).extrude(7.).val()
        item(name+'_lock',nut.cut(rod(x,v,70,bore,9)))
        stud=rod(x,v,54,bore,24).fuse(rod(x,v,78,6,z-82),
                                         rod(x,v,z-4,r,4-gap))
        # Opposed flats provide a counterhold above the jam nut.
        for d in (-1,1):
            stud=stud.cut(box(x+d*7,v,80,4,16,8))
        item(name+'_button',stud)
    # Integral ballast on the free side. Trim to the common-density first
    # moment of the actual moving items, then check the exported geometry.
    def first(s):
        return s.Volume()*(s.Center().y-y)
    # Extend both load-bearing webs on the low-X side away from the flange reliefs.
    beam=beam.fuse(box(1489.,252.,43.,6.,60.,28.)).clean()
    moment=first(beam)+sum(first(s) for s in moving.values())
    width=-moment/(28*106*(491-y))
    assert 0<width<80,width
    beam=beam.fuse(box(1492-width/2,491.,43,width,106,28))
    item(prefix+'beam',beam)
    add.eq_meta=dict(pivot_y=y,points=heads,ballast_width=width,moving=list(moving),
                     master_arm=y-y1,follow_arm=y2-y,nominal_ratio=(y2-y)/(y-y1))

def assess(cq,add,bodies,out):
    p=add.eq_meta;y=p['pivot_y']
    start=(0.,y,57.);end=(1.,y,57.)
    moving=[bodies[n] for n in p['moving']]
    station=[bodies[h[0]+'_foot'] for h in p['points']]
    beam=bodies['Tube_EQ_beam']
    mass=sum(s.Volume() for s in moving)*7.85e-6
    com=[sum(getattr(s.Center(),k)*s.Volume() for s in moving)*7.85e-6/mass for k in 'xyz']
    p.update(mass_kg=mass,center_xyz=com,gravity_Nmm=(com[1]-y)*mass*9.80665,
             release=False,limits='Ideal pivot axis. Uniform density 7850 kg/m3, undeformed. No positive lock of the equalizing motion. Contact stops bypass force sharing. Free travel is for the unloaded fixture only.')
    def oriented(s,ang):return s.rotate(start,end,ang)
    limits=[]
    for stop,sign in zip(station,(1,-1)):
        lo=0.;hi=.6
        assert oriented(beam,sign*hi).intersect(stop).Volume()>.001
        for _ in range(17):
            t=(lo+hi)*.5
            if oriented(beam,sign*t).distance(stop)<1.e-6:hi=t
            else:lo=t
        limits.append(sign*lo)
    p['end_angles_deg']=limits
    clearances=[]
    for sign in limits:
        for i in range(11):
            ang=sign*i/10.
            rows=[];near=999.
            for name in p['moving']:
                obj=oriented(bodies[name],ang);b=obj.BoundingBox()
                for k,other in bodies.items():
                    if k in p['moving']:continue
                    bb=other.BoundingBox()
                    if any(getattr(b,a+'min')>getattr(bb,a+'max')+.5 or getattr(b,a+'max')<getattr(bb,a+'min')-.5 for a in 'xyz'):continue
                    v=abs(obj.intersect(other).Volume())
                    if v>.001:rows.append([name,k,v])
                    if k not in ('Tube_EQ_axle','Tube_master_rest_foot','Tube_follow_rest_foot'):
                        near=min(near,obj.distance(other))
            dz=[(v-y)*math.sin(math.radians(ang))+(z-57)*(math.cos(math.radians(ang))-1) for _,x,v,z,r in p['points']]
            clearances.append(dict(angle_deg=ang,interferences=rows,other_clearance_capped_mm=min(.5,near),tip_shift_z=dz))
    p['travel']=clearances
    contact=[]
    for sign in limits:
        high=p['points'][1 if sign>0 else 0][0]+'_button'
        def gap_at(a):return add.surface_gap(oriented(bodies[high],a))
        before=gap_at(0.)
        lo=0.;hi=abs(sign)
        if before<=0:hi=0.
        elif gap_at(sign)>0:
            contact.append([high,before,None,None]);continue
        else:
            for _ in range(15):
                t=(lo+hi)*.5
                if gap_at(math.copysign(t,sign))>0:lo=t
                else:hi=t
        contact.append([high,before,math.copysign(lo,sign),math.copysign(hi,sign)])
    p['fixed_product_first_contact_brackets_deg']=contact
    p['axle_withdraw']=[]
    for d in range(0,107,2):
        tool=bodies['Tube_EQ_axle'].translate((-d,0.,0.))
        for name,obj in bodies.items():
            if name in ('Tube_EQ_nut','Tube_EQ_washer','Tube_EQ_axle'):continue
            b=obj.BoundingBox()
            if b.ymin>y+12 or b.ymax<y-12 or b.zmin>69 or b.zmax<45:continue
            v=abs(tool.intersect(obj).Volume())
            if v>.001:p['axle_withdraw'].append([d,name,v])
    service(cq,bodies,p)
    (out/'rocker.json').write_text(json.dumps(p,indent=2))

def service(cq,bodies,p):
    # Translate only the two side screws to maintenance position. No stock
    # or welding gun in place. Stop the check if an obstacle occupies the
    # vertical shadow of the rocker. XY projections are conservative.
    import numpy as np
    import shapely as sh
    def footprint(s):
        vertices,triangles=s.tessellate(.02,.07)
        v=np.array([pt.toTuple()[:2] for pt in vertices])
        polys=sh.polygons(v[np.asarray(triangles)])
        return sh.union_all(polys[sh.area(polys)>1.e-10],grid_size=.00001)
    y=p['pivot_y']
    ignore={'Tube_EQ_axle','Tube_EQ_nut','Tube_EQ_washer'}
    socket=cq.Solid.makeCylinder(13.5,75,(1555.51,y,57.),(1,0,0))
    inner=cq.Solid.makeCylinder(11,78,(1555.,y,57.),(1,0,0))
    tools={'socket_right':socket.cut(inner),'hex_left':cq.Solid.makeCylinder(5.,84,(1471.99,y,57.),(-1,0,0)),
           'remove_nut_washer':cq.Solid.makeCylinder(12.,46.,(1553.01,y,57.),(1,0,0))}
    for k,obj in bodies.items():
        if '_clamp_M6_' not in k or '_clock_' in k or '_axial_' in k:continue
        b=obj.BoundingBox()
        x=(b.xmin+b.xmax)/2;v=(b.ymin+b.ymax)/2
        if abs(x-1513.366)<.05:
            tools[k]=cq.Solid.makeCylinder(3.1,180.,(x,v,b.zmax+.01))
    p['tool_hits']={k:[n for n,s in bodies.items() if n not in ignore and s.intersect(t).Volume()>.001] for k,t in tools.items()}
    moving=p['moving']
    assembly=sh.union_all([footprint(bodies[k]) for k in moving])
    fixed={k:s for k,s in bodies.items() if k not in ignore and k not in moving and s.BoundingBox().zmax>43.0001}
    parked=[n for n in fixed if '_clock_clamp_' in n and n.endswith(('_knob','_screw','_shoe'))]
    profiles={k:footprint(v) for k,v in fixed.items()}
    from shapely.affinity import translate
    path=[]
    for retract in (0,12,25):
        gaps={n:float(assembly.distance(translate(v,xoff=-retract) if n in parked else v)) for n,v in profiles.items()}
        path.append(dict(retract_mm=retract,projection_hits=[n for n,d in gaps.items() if d<.0001],min_gap_mm=min(gaps.values())))
    p['vertical_service']=path
    # Check the extra service movement before the axle is removed.
    hits=[]
    for d in range(26):
        for k in parked:
            obj=bodies[k].translate((-d,0,0))
            a=obj.BoundingBox()
            for n,t in bodies.items():
                if n in parked:continue
                b=t.BoundingBox()
                if any(getattr(a,c+'min')>=getattr(b,c+'max') or getattr(a,c+'max')<=getattr(b,c+'min') for c in 'xyz'):continue
                v=abs(obj.intersect(t).Volume())
                if v>.001:hits.append([d,k,n,v])
    p['side_service_interference']=hits
