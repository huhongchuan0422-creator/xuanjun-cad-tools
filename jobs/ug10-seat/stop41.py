"""Custom nominal 50 mm actuators. Local rearward travel t = 524 - Y (mm)."""
import json
import math


def upgrade(cq, solids, out, report):
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib

    def limits(s):
        box = Bnd_Box()
        BRepBndLib.AddOptimal_s(s.wrapped, box, False, False)
        return box.Get()

    def one(shape):
        bodies = shape.clean().Solids()
        if len(bodies) != 1 or not bodies[0].isValid():
            raise ValueError("invalid stop or cap")
        return bodies[0]

    def overlap(a, b):
        return sum(abs(s.Volume()) for s in a.intersect(b).Solids())

    table = dict(A1=32.5, A2=18.5, A3=19.5, S4=30.5)
    rows = {}
    for row in report['cylinders']:
        name = row['barrel']
        key = name.removesuffix('_GUIDE')
        stroke = table[key]
        if (row['design_stroke_mm'], row['bore_mm'], row['rod_mm']) != (50,26,10):
            raise ValueError('unexpected actuator layout: '+name)
        (front, rear), direction = row['port_axes']
        x, y, z = front
        if direction[0] != 1 or abs(y-515.5)>1.e-6 or math.dist(rear,(x,453.5,z))>1.e-6:
            raise ValueError('inconsistent air feed: '+name)

        def axial(t0, t1, radius):
            return cq.Solid.makeCylinder(radius,t1-t0,(x,524-t0,z),(0,-1,0))

        def port(center, start, end, radius):
            return cq.Solid.makeCylinder(radius,end-start,(x+start,center[1],z),(1,0,0))

        barrel = solids[name]
        ram = solids[row['ram']]
        piston = one(ram.intersect(axial(10,19,14)).cut(axial(9,20,5.01)))
        pb = limits(piston)
        tail = 524-pb[1]
        head = 524-pb[4]
        radius = (pb[3]-pb[0])/2
        if max(abs(head-11),abs(tail-18),abs(radius-12.95))>1.e-5:
            raise ValueError('piston range changed: '+key)
        stop = tail+stroke
        # End-cap seat t=73, outside face t=78. The simplified pitch
        # cylinders represent a blind M20x1 spigot, not tapped geometry.
        pitch = (20-.649519)/2
        barrel = one(barrel.cut(axial(72.9,77,pitch)))
        sleeve = axial(stop,73,11).fuse(axial(73,76.5,pitch))
        # Outer annulus connects the rear port to the cross-drill even
        # when it is not clocked. The open centre feeds the piston at stop.
        sleeve = one(sleeve.cut(axial(stop-.1,73.1,7),port(rear,-12,12,1.75)))
        sleeve_key = key+'_STOP_SLEEVE'
        end_ram = ram.translate((0,-stroke,0))
        extra_ram = ram.translate((0,-stroke-.05,0))
        # Two continuous gas probes, rod-side and rear, are checked
        # against the full volume occupied by the translating piston.
        piston_sweep = axial(head,stop,radius)
        probes = [port(front,6,17,1.2499),port(rear,0,17,1.2499),
                  axial(stop+.001,70.5,1.25)]
        plugs = [sum(overlap(g,s) for s in (barrel,sleeve,piston_sweep)) for g in probes]
        sleeve_end = limits(sleeve)[4]
        gap = limits(ram)[1]-sleeve_end
        end_gap = end_ram.distance(sleeve)
        buried = overlap(end_ram,sleeve)
        witness = overlap(extra_ram,sleeve)
        shoulder = sleeve.distance(barrel)
        blocked = overlap(sleeve,barrel)
        port_clearances = [head-(524-front[1]+1.25),524-rear[1]-1.25-stop]
        if (max(plugs)>1.e-5 or min(port_clearances)<=0 or abs(gap-stroke)>1.e-5
                or max(end_gap,shoulder)>1.e-5 or max(buried,blocked)>1.e-5
                or witness<1 or 13-radius<=0):
            raise ValueError(('stop audit',key,plugs,gap,end_gap,shoulder,buried,blocked,witness))
        solids[name] = barrel
        solids[sleeve_key] = sleeve
        row.update(effective_stroke_mm=stroke, stop=sleeve_key)
        rows[key]=dict(nominal_mm=50,usable_mm=gap,stop_seat_length_mm=73-stop,
                       register_extension_mm=3.5,register_end_gap_mm=.5,
                       piston_radial_clearance_mm=13-radius,air_path_obstruction_mm3=plugs,
                       port_to_swept_piston_margin_mm=port_clearances,
                       open_stop_gap_mm=end_gap,open_penetration_mm3=buried,
                       extra_005_penetration_mm3=witness,annular_contact_mm2=math.pi*(121-49))
    if set(rows)!=set(table):
        raise ValueError('expected four part clamps')
    result=dict(release=False,stops=rows,
                limits=['Custom geometric study only. No manufacturer substitution or cylinder modification authorized.',
                        'No seal, rear cover assembly, thread retention, strength, impact or flow qualification.',
                        'The stop fixes nominal opening only. No tolerance, cushioning or pressure-loss allowance.'])
    (out/'part-stop41.json').write_text(json.dumps(result,indent=2,allow_nan=False))
    (out/'part-clamp23.json').write_text(json.dumps(report,indent=2,allow_nan=False))
    return result
