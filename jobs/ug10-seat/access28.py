"""R28. Independent, conservative last-index L-key access screen (mm)."""
import json
import math


def audit(cq,tag,solids,out,report):
    part=tag=='part'
    normal=(0,-1,0) if part else (0,0,1)
    face={'part':810.,'tube':24.,'seat':0.,'staged':0.}[tag]
    boxes={k:q.BoundingBox() for k,q in solids.items()}
    def hull(points):
        pts=sorted(set(points))
        def chain(seq):
            ans=[]
            for x,y in seq:
                while len(ans)>1:
                    (a,b),(c,d)=ans[-2:]
                    if (c-a)*(y-b)>(d-b)*(x-a):break
                    ans.pop()
                ans.append((x,y))
            return ans
        return chain(pts)[:-1]+chain(reversed(pts))[:-1]
    def hits(probe,exclude=()):
        b=probe.BoundingBox()
        result=[]
        for k,p in boxes.items():
            if k in exclude:continue
            if any(getattr(b,c+'min')>getattr(p,c+'max') or
                   getattr(b,c+'max')<getattr(p,c+'min') for c in 'xyz'):continue
            if solids[k].distance(probe)<1.e-5:result.append(k)
        return result
    # AF 5.95 has an outside radius of 3.436 mm. For non-mating objects
    # reserve 4.05 mm, including at the elbow. The ideal key centreline
    # turns at R7 from z=8.5 into a 90 mm radial handle at z=15.5.
    # Drive from one pitch-sixth above the seat to nominal closed position.
    pitch=1.25
    rise=pitch/6
    af=5.95
    reserve=4.05
    inserted=3.8
    lift=9.
    reach=90.
    data=dict(tag=tag,release=False,original_straight_result_unchanged=True,
              model=dict(af_mm=af,socket_nominal_af=6.,socket_nominal_depth=4.,
                         engaged_mm=inserted,lift_mm=lift,handle_axis_height_mm=15.5,
                         bend_radius_mm=7.,handle_radius_to_end_mm=reach,
                         obstacle_envelope_radius_mm=reserve,pitch_mm=pitch,
                         index_deg=60,axial_advance_mm=rise),
              limits=['Only the final tightening index and return to the same clock position are covered.',
                      'Assumes a key with one hex vertex parallel to its handle, and the modelled final socket phase.',
                      'Installed fixture solids only. Products, welding gun, hoses, operator hand, torque capacity, tolerance stack, initial bolt insertion and full rundown are not qualified.',
                      'The swept volumes overbound the key. A blocked envelope does not prove actual contact.'],
              checks=[])
    def inspect(item,row):
        name=item['name']
        u,v=item['uv']
        h=face-item['head_height'] if part else face+item['head_height']
        def origin(w):
            return (u,h-w,v) if part else (u,v,h+w)
        def wp(w):return cq.Workplane(cq.Plane(origin(w),xDir=(1,0,0),normal=normal))
        def cylinder(z0,z1,r):return cq.Solid.makeCylinder(r,z1-z0,origin(z0),normal)
        body=solids[name]
        # Check actual head extents and use the true socket, including its
        # orientation, not just the head bounding cylinder. A clocked key
        # must enter, touch on over-insertion and foul at half a hex index.
        key=wp(-inserted).polygon(6,af/math.cos(math.pi/6)).extrude(12.3).val()
        floor_probe=key.translate(tuple(-.3*d for d in normal))
        misclock=key.rotate(origin(0),origin(1),30.)
        shape=dict(seated_gap_mm=body.distance(key),
                   too_deep_mm3=body.intersect(floor_probe).Volume(),
                   wrong_phase_mm3=body.intersect(misclock).Volume())
        row['socket']=shape
        if not (.001<shape['seated_gap_mm']<.1 and shape['too_deep_mm3']>.01 and shape['wrong_phase_mm3']>.01):
            row['state']='socket_not_verified'
            return
        # The mating screw rotates with the engaged key. Its head exterior is
        # axisymmetric and completely enclosed by this cylinder. Start just
        # above the intended underside bearing plane to omit that contact.
        fixed={'head_motion':hits(cylinder(-8+.0001,rise,6.5),[name]),
               'stem':hits(cylinder(-inserted,8.5+lift+rise,reserve),[name]),
               'bend':hits(cylinder(8.5-reserve,15.5+reserve+lift+rise,7+reserve))}
        row['axis_hits']=fixed
        if any(fixed.values()):
            row['state']='axis_envelope_blocked'
            return
        perimeter=max(math.hypot(x-u,y-v) for b in boxes.values()
                      for x in (b.xmin,b.xmax) for y in
                      ((b.zmin,b.zmax) if part else (b.ymin,b.ymax)))+20
        def prism(points,low,high):
            poly=hull([(x+dx,y+dy) for x,y in points for dx in (-reserve,reserve)
                       for dy in (-reserve,reserve)])
            return wp(low).polyline(poly).close().extrude(high-low).val()
        def ray(angle,r):
            t=math.radians(angle)
            return (r*math.cos(t),r*math.sin(t))
        for phase in range(0,360,60):
            # Viewed along -normal, clockwise 60 deg tightening. Tangent
            # intersection at the bisector encloses every intermediate ray.
            sector=[(0.,0.),ray(phase,reach),ray(phase-30,reach/math.cos(math.pi/6)),
                    ray(phase-60,reach)]
            sweep=prism(sector,15.5-reserve,15.5+reserve+lift+rise)
            trial=dict(start_deg=phase,sweep_hits=hits(sweep))
            row['trials'].append(trial)
            if trial['sweep_hits']:continue
            # Translate the lifted wrench in from outside all XY (or XZ)
            # projections. The same path is used after lifting, then returning
            # through the sector to the start clocking.
            approach=prism([(0.,0.),ray(phase,perimeter+reach)],lift-inserted-.5,
                           15.5+reserve+lift+rise)
            trial['side_entry_hits']=hits(approach)
            if not trial['side_entry_hits']:
                row.update(state='last_index_envelope_clear',start_deg=phase,
                           side_entry_mm=perimeter)
                return
        row['state']='sweep_or_entry_blocked'
    for joint in report['joints']:
        if joint['status']!='modelled':continue
        for item in joint['M8']:
            if not item['driver_hits']:continue
            row=dict(name=item['name'],foot=joint['foot'],straight_hits=list(item['driver_hits']),trials=[])
            data['checks'].append(row)
            try:inspect(item,row)
            except Exception as exc:
                row.update(state='unverified',error=str(exc)[:280])
    data['blocked_straight']=len(data['checks'])
    data['clear_last_index']=sum(r['state']=='last_index_envelope_clear' for r in data['checks'])
    data['remaining']=data['blocked_straight']-data['clear_last_index']
    (out/(tag+'-access28.json')).write_text(json.dumps(data,indent=2,allow_nan=False))
    return data
