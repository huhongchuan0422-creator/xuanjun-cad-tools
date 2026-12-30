"""Read the two diagonal cross-tube mechanisms directly from the R31 STEP."""
from math import atan2, degrees, hypot, pi


def run(cq, solids, read, out):
    from OCP.BRepAdaptor import BRepAdaptor_Surface

    def dot(v, w):
        return sum(x*y for x, y in zip(v, w))

    def limits(shape, axis):
        values = [dot(vertex.toTuple(), axis) for vertex in shape.Vertices()]
        return min(values), max(values)

    def cylinders(shape, axis=None):
        for face in shape.Faces():
            if face.geomType() != 'CYLINDER':
                continue
            cyl = BRepAdaptor_Surface(face.wrapped).Cylinder()
            d = cyl.Axis().Direction().Coord()
            if axis is not None and abs(dot(d, axis)) < .999999:
                continue
            if d[0] < 0:
                d = tuple(-x for x in d)
            yield cyl.Radius(), d, face, cyl.Axis().Location().Coord()

    def volume(a, b):
        return sum(abs(s.Volume()) for s in a.intersect(b).Solids())

    def inspect(prefix):
        pieces = {n[len(prefix):]: s for n, s in solids.items() if n.startswith(prefix)}
        rod = pieces['rod']
        piston, axis, face, origin = max(cylinders(rod), key=lambda c:c[0])
        shaft = min(r for r, *_ in cylinders(rod, axis))
        start, end = limits(face, axis)
        cavity, _, bore, center = min(
            (c for c in cylinders(pieces['housing'], axis) if c[0] > piston),
            key=lambda c:c[0])
        offset = [x-y for x,y in zip(origin, center)]
        eccentricity = hypot(*(x-dot(offset,axis)*d for x,d in zip(offset,axis)))
        front, rear = limits(bore, axis)
        front = max(front,limits(pieces['gland'],axis)[1])
        rod_end = limits(rod, axis)[1]
        screw_gap = limits(pieces['lock_screw'],axis)[0]-rod_end
        pin_axis = (0.,1.,0.)
        hole, _, _, hole_c = max(cylinders(rod,pin_axis),key=lambda c:c[0])
        pin, _, _, pin_c = max(cylinders(pieces['lock_pin'],pin_axis),key=lambda c:
            limits(c[2],pin_axis)[1]-limits(c[2],pin_axis)[0])
        guide = min(r for r,*_ in cylinders(pieces['lock_yoke'],pin_axis))
        cross_offset = hypot(pin_c[0]-hole_c[0], pin_c[2]-hole_c[2])
        # The rigid rod test retains both locks. Report actual volumetric
        # intersections on either side of the nominal pin take-up.
        tests = []
        for travel in (0., .01, .02, .03, .04, .10):
            moved = rod.translate(tuple(x*travel for x in axis))
            tests.append(dict(travel_mm=travel, pin_overlap_mm3=volume(moved,pieces['lock_pin']),
                              stop_overlap_mm3=volume(moved,pieces['lock_screw'])))
        path = ['tip','plunger']
        for i in range(6):
            path.append('pack_'+str(i))
            if i<5:
                path.append('washer_'+str(i))
        path += ['endcap','rod','lock_screw','lock_yoke','housing','stand','base_foot']
        contacts=[]
        for a,b in zip(path,path[1:]):
            nominal_thread=(a,b) in [('lock_screw','lock_yoke'),('lock_yoke','housing')]
            contacts.append(dict(pair=[a,b],gap_mm=pieces[a].distance(pieces[b]),
                                 pitch_cylinders_only=nominal_thread))
        # R31 commands an unloaded displacement of 22 mm. Check its endpoint
        # separately with pin absent and the backing screw shifted 25 mm.
        def shift(s,travel):
            return s.translate(tuple(x*travel for x in axis))
        retracted=shift(rod,22)
        endpoint={k:volume(retracted,shift(pieces[k],25 if k=='lock_screw' else 0))
                  for k in ['housing','gland','lock_yoke','lock_screw']}
        return dict(id=prefix,axis=axis,elevation_deg=degrees(atan2(axis[2],hypot(*axis[:2]))),
                    nominal_piston_diameter_mm=2*piston,bore_diameter_mm=2*cavity,
                    shaft_diameter_mm=2*shaft,bore_eccentricity_mm=eccentricity,
                    radial_clearance_mm=cavity-piston-eccentricity,
                    annular_piston_area_mm2=pi*(piston*piston-shaft*shaft),
                    installed_front_margin_mm=start-front,installed_rear_margin_mm=rear-end,
                    model_retraction_mm=22.,rear_margin_at_retraction_mm=rear-end-22.,
                    released_endpoint_overlaps_mm3=endpoint,
                    screw_gap_mm=screw_gap, released_tail_margin_mm=screw_gap+25-22,
                    lock_pin_diameter_mm=2*pin, tail_hole_diameter_mm=2*hole,
                    yoke_hole_diameter_mm=2*guide, pin_axis_offset_mm=cross_offset,
                    centered_pin_takeup_mm=hole-pin,locked_probe=tests,
                    contact_chain=contacts,chain_touch_only=all(r['gap_mm']<1e-5 for r in contacts),
                    verified_mechanical_retention=False)

    records=[inspect('Tube_'+label+'_diag_') for label in ('Near','Far')]
    return dict(release=False, stations=records,
                limits=['Custom R31 shapes. No manufacturer bore, rated stroke, seals or pneumatic ports inferred.',
                        'Contact distances are nominal, not force transmission. No credit for preload or thread friction.',
                        'Probe overlaps indicate rigid constraints only, not lock strength or residual seating force.',
                        'Released endpoint excludes extracted pin and checks only rod against named local parts.'])
