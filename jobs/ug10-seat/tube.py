"""Fixture layout for the cross tube. All coordinates in drawing millimetres.

The orientation and the six exclusion bands refer to the archived source
tube.prt (1dd61ff5...). JT vertices supply layout datums, not machining
dimensions. Axial and clock stops are shown deployed. No gun is duplicated.
"""
import math
import numpy as np


def build(cq, points, add):
    p = np.asarray(points, dtype=float)
    if p.ndim != 2 or p.shape[1] != 3 or not np.isfinite(p).all():
        raise ValueError("Expected finite N x 3 cross-tube points")
    # Mesh 3 end flanges define the approximate common Y axis. Its end
    # shoulders are wider than the shaft. Do not size the V to the flange.
    cx, cz = 1613.866, 168.945
    ymin, ymax = float(p[:, 1].min()), float(p[:, 1].max())
    if max(abs(ymin - 156.1), abs(ymax - 603.9)) > .2:
        raise ValueError("Unexpected cross-tube envelope or tool included")
    core = p[(p[:, 1] > 231) & (p[:, 1] < 529)]
    radii = np.hypot(core[:, 0] - cx, core[:, 2] - cz)
    # Straight stretch can have no tessellation nodes except at the formed
    # grooves. The two circumferential weld candidates give an independent
    # provisional nominal if the outer skin cannot be recovered here.
    r_hint = math.hypot(1608.00707 - cx, 183.29369 - cz)
    r = float(radii.max()) if len(radii) else r_hint
    if not (13.0 <= r <= 17.0):
        r = r_hint
        method = "zone_hint"
    else:
        method = "span_envelope" if len(radii) else "zone_hint"
    # Keep a small display-fit allowance for polygonal source references.
    # This is not a fabrication tolerance, stop clearance or force setting.
    gap = .015
    fit = getattr(add, 'fit', None)
    print("Cross tube review: XZ", cx, cz, "R", round(r, 4), method,
          "span vertices", len(core), "shaft Y", ymin, ymax)
    Z, X = (0, 0, 1), (1, 0, 0)
    z0 = 24.0
    feet = []
    # Section convention for the review solids: male and female threads
    # share their basic pitch cylinder (no helix and no volumetric overlap).
    # The pitch cylinder is NOT a drill diameter. The two drill callouts
    # below are for cut taps, not forming taps.
    pitch6, pitch5 = 5.350 / 2, 4.480 / 2
    print("Tube feet: M6x1, tap drill D5.0 depth 18, full thread 15, "
          "engagement 12; foot clearance D6.8, counterbore D11.6 x 7.")
    print("Tube V retainers: M5x0.8, tap drill D4.2 through 12 mm head, "
          "tap through, engagement 10; shim and saddle clearance D5.5. "
          "Mating solids show pitch cylinders only; sizes in mm.")

    def box(x, y, z, dx, dy, h):
        return cq.Solid.makeBox(dx, dy, h, (x - dx/2, y - dy/2, z))

    def rod(x, y, z, radius, length, axis=Z):
        return cq.Solid.makeCylinder(radius, length, (x, y, z), axis)

    def drill(body, cutters):
        return body.cut(*cutters).clean() if cutters else body

    def foot(name, x, y, dx, dy,stop=None,ears=False):
        # M6x1, 20 under the head: 8 plain through the foot, 12 engaged
        # in the table. The screw does not bottom in the blind tap.
        top = z0 + 15
        holes = []
        for i, (sx, sy) in enumerate(((-1,-1),(-1,1),(1,-1),(1,1)), 1):
            u = x + sx * (dx/2 - 7.5)
            v = y + sy * (dy/2 - 7.5)
            feet.append((u, v))
            holes.extend((rod(u,v,z0-1,3.4,17),rod(u,v,top-7,5.8,8)))
            stud = rod(u,v,z0-12,pitch6,12).fuse(
                rod(u,v,z0,3,8), rod(u,v,top-7,5,6))
            hexkey = (cq.Workplane("XY", origin=(u,v,top-4))
                      .polygon(6, 5.774).extrude(4).val())
            add(name + "_M6_" + str(i), stud.cut(hexkey).clean())
        casting=box(x,y,z0,dx,dy,15)
        if stop is not None:
            casting=casting.fuse(rod(x,y,top,8,stop-top))
        if ears:
            casting=casting.fuse(box(1484.5,y,top,11,28,33),
                                 box(1547.5,y,top,11,28,33))
            holes.append(rod(1477,y,57,8,78,X))
        add(name + "_foot", drill(casting,holes))
        return top

    def socket(name, x, y, z, rad, h, bore):
        annulus = rod(x,y,z,rad,h).cut(rod(x,y,z-1,bore,h+2))
        add(name, annulus.clean())

    # Both station centre lines lie on straight sections, between the
    # lateral formed reliefs and the weld packs. The pressure stroke is +Z
    # when opening, then the arm is free to swing about its post.
    stations=(("Near",252.),("Far",515.))
    for ident, y in stations:
        a = "Tube_" + ident + "_V"
        level = foot(a, cx, y, 66, 40)
        add(a + "_pedestal", box(cx,y,level,40,24,112-level))
        head = box(cx,y,112,64,24,12)
        shim = box(cx,y,124,64,24,2)
        tapped, clearance = [], []
        half_angle=math.radians(42.)
        valley = cz - (r+gap)/math.sin(half_angle)
        crest = cz - 2.
        half = (crest - valley)*math.tan(half_angle)
        def saddle(delta,offset=0.):
            top = crest + delta
            profile = [(-32,126),(32,126),(32,top),(half+offset,top),
                       (offset,valley+delta),(-half+offset,top),(-32,top)]
            return (cq.Workplane("XZ", origin=(cx,y+12,0))
                    .polyline(profile).close().extrude(24).val())
        # Translate only the V lands. The base interface remains fixed.
        block = fit(lambda s: saddle(s-6),12) if fit else saddle(0.)
        # Fit the two contact lands separately. Keep the foot and screws fixed.
        if hasattr(add,'surface_gap'):
            distances={}
            for face in block.Faces():
                nx,ny,nz=face.normalAt().toTuple()
                if nz>.1 and abs(nx)>.1 and abs(ny)<1.e-6:
                    distances[1 if nx>0 else -1]=add.surface_gap(face)
            assert len(distances)==2 and min(distances.values())>0
            dx=(distances[1]-distances[-1])/(2*math.cos(half_angle))
            dz=(distances[1]+distances[-1]-.030)/(2*math.sin(half_angle))
            assert abs(dx)<.2 and abs(dz)<.2
            block=saddle(block.BoundingBox().zmax-crest+dz,dx)
        crest = float(block.BoundingBox().zmax)
        holes = []
        for k, sign in enumerate((-1, 1), 1):
            # Keep the R15 bolt line independent of the changed flank angle.
            u = cx + sign*(math.sqrt(2)*(r+gap)-2.+32)*.5
            holes.append(rod(u,y,125,2.75,crest-124))
            holes.append(rod(u,y,crest-6,4.5,7))
            # Tap the head through (Z112..124). The two-mm shim remains
            # removable. M5 threads terminate 2 mm above the head bottom.
            tapped.append(rod(u,y,111,pitch5,14))
            clearance.append(rod(u,y,123,2.75,4))
            screw = rod(u,y,114,pitch5,10).fuse(
                rod(u,y,124,2.5,crest-130), rod(u,y,crest-6,4,5))
            keyway = (cq.Workplane("XY", origin=(u,y,crest-3.5))
                      .polygon(6, 4.619).extrude(3.5).val())
            add(a + "_retainer_" + str(k), screw.cut(keyway).clean())
        add(a + "_head",drill(head,tapped))
        add(a + "_shim",drill(shim,clearance))
        add(a + "_saddle",drill(block,holes))

        a = "Tube_" + ident + "_clamp"
        x = cx-78
        level = foot(a,x,y,60,48)
        add(a+"_column", box(x,y,level,34,32,99-level))
        add(a+"_flange", rod(x,y,99,24,9))
        add(a+"_actuator", rod(x,y,108,20,80))
        add(a+"_gland", rod(x,y,188,16,8))
        # One-piece stepped spindle passes through the pivot end of the arm.
        stem = rod(x,y,196,10,19).fuse(rod(x,y,215,8,16))
        # The upper shoulder keys the arm. Retain the round gland below it.
        stem=stem.cut(box(x-11.5,y,215,10,24,17)).clean()
        # Exposed rod only: transverse backup does not cross the seal
        # during the modelled upward stroke. Positive pin, no pneumatic hold credit.
        def cross_top(y0,diam,length):
            return rod(x,y+y0,205.,diam/2,length,(0,1,0))
        # Draw taper on the exposed stem, small end secured by a removable nut.
        # Conical seat is ideal, not evidence of achieved preload.
        taper=cq.Solid.makeCone(3.20,3.86,33,(x,y-16.5,205.),(0,1,0))
        add(a+"_spindle",stem.cut(taper,rod(x,y,218,pitch6,14)).clean())
        for label,sgn in (("L",-1),("R",1)):
            ear=box(x,y+sgn*13.5,196,13,6,17)
            add(a+"_catch_"+label,ear.cut(taper).clean())
        add(a+"_catch_pin",taper.fuse(cross_top(-25.5,5.35,9),cross_top(16.5,11,4)).clean())
        add(a+"_keeper",cq.Workplane("XZ",origin=(x,y-16.5,205.)).polygon(6,11.54).extrude(5).val().cut(cross_top(-23,5.35,8)).clean())
        arm = box((x+cx)/2,y,215,cx-x+24,30,16)
        bore=rod(x,y,214,8.1,18).cut(box(x-11.6,y,213,10,24,20))
        add(a+"_arm",drill(arm,[bore,rod(cx,y,214,5.1,18)]))
        add(a+"_cap",rod(x,y,231,10,5).cut(rod(x,y,230,3.3,7)))
        bolt=rod(x,y,220,pitch6,11).fuse(rod(x,y,231,3,5),rod(x,y,236,5,6))
        keyway=cq.Workplane("XY",origin=(x,y,238)).polygon(6,5.774).extrude(5).val()
        add(a+"_cap_bolt",bolt.cut(keyway).clean())
        shoe = (fit(lambda s: rod(cx,y,cz+r+6-s,7,5),12)
                if fit else rod(cx,y,cz+r+gap,7,5))
        seat = float(shoe.BoundingBox().zmin)
        add(a+"_shoe",shoe)
        # R13 captured compliance unit, closed position. Annulus describes
        # the spring pack keep-out only, not a selected production spring.
        b=seat+5
        def vertical(offset,radius,height):
            return rod(cx,y,b+offset,radius,height)
        cartridge(add,a+"_",vertical,2)
        tip_end=b+18+stack_extra(2)
        add(a+"_adjuster",rod(cx,y,tip_end,5,242-tip_end))
        socket(a+"_lower_nut",cx,y,tip_end,8.5,215-tip_end,5)
        socket(a+"_lock",cx,y,231,8.5,8,5)

    # End abutments approach the annular wall from outside the assembly,
    # on its +X side. The curved T01/T06 zones lie on the opposite side.
    # Only the low-Y shoe is a fixed axial datum. The other shoe advances.
    for side, end, label in ((-1, ymin, "axial_stop"), (1, ymax, "axial_clamp")):
        a = "Tube_" + label
        x, y = cx + r - 1.5, end + side*43.
        axis = (0,side,0)
        h = foot(a,x,y,44,42)
        post = box(x,y,h,25,22,cz+15-h)
        add(a+"_post", post.cut(rod(x,y-13,cz,6.1,26,(0,1,0))).clean())
        add(a+"_button",rod(x,end+side*gap,cz,8,6,axis))
        add(a+"_stem",rod(x,end+side*(6+gap),cz,6,57-gap,axis))
        add(a+"_knob",rod(x,end+side*63,cz,11,8,axis))
        ring = rod(x,end+side*54,cz,9,8,axis)
        add(a+"_nut",ring.cut(rod(x,end+side*53,cz,6,10,axis)).clean())

    # Two distinct side plates are not assumed to have the same outline.
    # The first is the clocking master; the second rest follows the far arm.
    # No positioning pin is inferred from the unresolved rings 18 and 22.
    heads=[]
    for name,ylo,yhi in (("master",180.,230.5), ("follow",529.5,580.)):
        edge = p[(p[:,1]>=ylo)&(p[:,1]<=yhi)&(p[:,0]<1575)]
        if len(edge)<3:
            raise ValueError("Missing bracket vertices: "+name)
        xmin = float(edge[:,0].min())
        zmin = float(edge[:,2].min())
        # On a planar extremal edge use a measured vertex near the middle,
        # never an interpolated point in a possible void between lobes.
        def land(k, val):
            band = edge[edge[:,k]<=val+.005]
            mid = np.median(band,axis=0)
            return band[np.argmin(np.linalg.norm(band-mid,axis=1))]
        u,v,_ = map(float,land(2,zmin))
        _,w,z = map(float,land(0,xmin))
        a = "Tube_" + name + "_rest"
        foot(a,u,v,40,40,stop=43-(.8 if name=='master' else .64))
        # Keep this pad fully behind the X-facing pressure shoe.
        pad_r = max(3.,min(8.,u-xmin-1.))
        heads.append((a,u,v,zmin,pad_r))
        a = "Tube_" + name + "_clock_clamp"
        x = xmin - 54
        h = foot(a,x,w,42,42)
        post = box(x,w,h,22,24,z+14-h)
        bore = rod(x-12,w,z,5.1,24,X)
        add(a+"_post",post.cut(bore).clean())
        add(a+"_screw",rod(x-22,w,z,5,70-gap,X))
        add(a+"_shoe",rod(xmin-6-gap,w,z,5.5,6,X))
        add(a+"_knob",rod(x-30,w,z,10,8,X))
        nut = rod(x-19,w,z,9,8,X).cut(rod(x-20,w,z,5,10,X))
        add(a+"_lock",nut.clean())
        print("Clock rest and side shoe",name,(u,v,zmin),(xmin,w,z))

    import equalizer
    equalizer.build(cq,add,heads,box,rod,foot,gap)

    # R12. One independent screw-backed, cross-pinned lock at each V.
    # s increases from the tube centre towards the rear of the actuator.
    # No assumption of equal load sharing between the screw and safety pin.
    # First seat the tube under monitored thrust. Advance the M12 stop to
    # contact, fit the pin and progressively transfer the load to the screw.
    # Before opening, positively support the thrust again. Verify zero load
    # on BOTH locks, back off 25 turns, extract the pin +Y by 30, then move
    # rod and tip together +22 along the existing axis. Pin is removable.
    # Commanded strokes are review envelopes, not proven actuator strokes.
    # No pressure is needed for the engaged positive stop. Preload loss,
    # thread backdrive, pin retention, interlocks and strength require tests.
    ca=math.cos(math.radians(47));sa=math.sin(math.radians(47))
    axis=(ca,0,sa)
    # R14: retain per-disc installed deflection. All actuator dimensions
    # after the nose use a station origin shifted by the stack increment.
    extension=stack_extra(6)
    for g,yy in stations:
        k="Tube_"+g+"_diag_"
        def along(start,radius,length):
            return rod(cx+ca*(start+extension),yy,cz+sa*(start+extension),radius,length,axis)
        def crosspin(start,radius,length):
            return rod(cx+ca*(129.+extension),yy+start,cz+sa*(129.+extension),radius,length,(0,1,0))
        def station(s):
            return cq.Workplane(cq.Plane(origin=(cx+ca*(s+extension),yy,cz+sa*(s+extension)),
                                        xDir=(0,1,0),normal=axis))
        h=foot(k+"base",cx+56+ca*extension-8,yy,42,66)
        clevis=box(cx+56+ca*extension,yy,h,24,30,cz+86+sa*extension-h)
        # A front counterbore stops the housing at s=81. The 28/24 mm
        # shoulder bears on the stand in +s, independent of bore friction.
        bore=along(25,12,120).fuse(along(24,14.15,57)).clean()
        add(k+"stand",clevis.cut(bore).clean())
        # Rigid cartridge envelope. An M14x1 spigot (8 mm engagement)
        # couples the yoke to the cap. Threads here and on the M12x1
        # stop are represented by nominal pitch cylinders, not helical
        # flanks. Cutting tap drills D13 / D11 respectively.
        housing=along(66,12,49).fuse(along(74,14,7),along(115,6.675,8))
        # Removable front gland with simplified M20x1 seat. Insert rod
        # before fitting gland and attaching cartridge. Seal details pending.
        housing=housing.cut(along(52,4.15,72),along(70,9.05,42),along(65,9.675,6)).clean()
        add(k+"gland",along(66,9.675,5).cut(along(65,4.15,7)).clean())
        add(k+"housing",housing)
        nose=add.fit(lambda d:along(18-d-extension,2.6,6+d),6.)
        add(k+"tip",nose)
        # The cross-hole is in the tail, never in the original seal land.
        # The piston ends at 108 when retracted, 4 short of the rear cap.
        cartridge(add,k,lambda s,r,h:along(24+s-extension,r,h),6)
        piston=along(42,4,38).fuse(along(80,9,6),along(86,4,59))
        add(k+"rod",piston.cut(crosspin(-6,2.02,12)).clean())
        # 22 wide by 18 high fork, open between s=141 and 171. Side
        # webs are each 4 mm. The rear bridge has 20 mm of M12x1 thread.
        fork=station(115).rect(22,18).extrude(76).val()
        window=station(141).rect(14,22).extrude(30).val()
        guide=along(114,4.15,28).fuse(along(114,6.675,9)).clean()
        yoke=fork.cut(window,guide,crosspin(-12,2,24),
                      along(170,5.675,22)).clean()
        add(k+"lock_yoke",yoke)
        # Screw nose s=145, flush against the tail end D8 at full extension.
        # Nominal screw-to-tail gap 0. Bearing area pi*4^2, full-face ideal.
        # After unloading and back-off: s=170 vs tail end s=167, gap 3.
        stop=along(145,5.675,56).fuse(along(201,9,8))
        drive=station(203).polygon(6,8./math.cos(math.pi/6)).extrude(7).val()
        add(k+"lock_screw",stop.cut(drive).clean())
        # Double shear at the two sides of the D8 tail. Nominal D4 in D4
        # guide bores, D4.04 tail hole. Ideal centered catch 0.02 mm,
        # full diametral take-up 0.04 mm before tolerances and wear.
        pin=crosspin(-11,2,22).fuse(crosspin(11,5,5),crosspin(-18,1.32,7)).clean()
        add(k+"lock_pin",pin)
        keeper=cq.Workplane("XZ",origin=(cx+ca*(129+extension),yy-11,cz+sa*(129+extension))).polygon(6,6.35).extrude(3).val()
        add(k+"keeper",keeper.cut(crosspin(-15,1.32,5)).clean())

    # Table top Z24: tapped M6x1 down to Z9, D5.0 tap-drill relief down
    # to Z6. Machine mounting and registration bores are independent.
    table = box(1550,380,0,320,640,z0)
    cutters = [rod(u,v,z0-15,pitch6,16).fuse(rod(u,v,z0-18,2.5,4)).clean()
               for u,v in feet]
    for u in (1410,1690):
        for v in (80,380,680):
            cutters.extend((rod(u,v,-1,7,26),rod(u,v,11,11,14)))
    for u,v in ((1445,80),(1655,680)):
        cutters.append(rod(u,v,-1,5,26))
    import passive
    passive.build(cq,add,cx,cz,box,rod,cutters)
    add("Tube_base_table",drill(table,cutters))


def stack_extra(groups):
    return groups*8*9/13+(groups-1)-9

def cartridge(add,key,cylinder,groups):
    extra=stack_extra(groups)
    # Nominal installed travel to the captive lip = 0.4 mm.
    # A removable cap and retainer require supplier joint specifications.
    plunger=cylinder(0,3.25,4.4).fuse(cylinder(4.4,6.8,2.6)).clean()
    jacket=cylinder(2,9,14+extra).cut(cylinder(1,3.4,4),cylinder(4,7.1,13+extra),
            cylinder(12+extra,7.675,5)).clean()
    h=8*9/13
    for i in range(groups):
        z0=7+i*(h+1)
        add(key+"pack_"+str(i),cylinder(z0,6,h).cut(cylinder(z0-1,2.6,h+2)))
        if i<groups-1:
            add(key+"washer_"+str(i),cylinder(z0+h,6.6,1).cut(cylinder(z0+h-1,2.6,3)))
    add(key+"plunger",plunger)
    add(key+"jacket",jacket)
    # Pilot runs inside the spring pack; verify remaining axial space.
    skirt=cylinder(12+extra,7.675,4).cut(cylinder(11+extra,7.1,6))
    add(key+"endcap",cylinder(16+extra,9,2).fuse(cylinder(7.6,2.5,8.4+extra),skirt).clean())
