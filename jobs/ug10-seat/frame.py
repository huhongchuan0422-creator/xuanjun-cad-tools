"""Seat, closed position. Source JT world axes and millimetres throughout.

Review geometry for a preassembled frame. Small clearances separate the
nominal contact envelopes from the triangulated work. Threads, swing-drive
internals, hoses, and interface details are not manufacturing definitions.
"""
import numpy as np


def build(cq, points, add):
    p = np.asarray(points, dtype=float)
    if p.ndim != 2 or p.shape[1] != 3 or not np.isfinite(p).all():
        raise ValueError("Seat product vertices required in world coordinates")

    def box(x, y, low, high, sx, sy):
        return cq.Solid.makeBox(sx, sy, high-low, (x-sx/2, y-sy/2, low))

    def post(x, y, low, high, diameter):
        return cq.Solid.makeCylinder(diameter/2, high-low, (x, y, low))

    def cross(x, y, z, length, diameter, axis):
        return cq.Solid.makeCylinder(diameter/2, length, (x, y, z), axis)

    def store(name, item):
        bodies = item.Solids()
        if len(bodies) != 1:
            raise ValueError("Disconnected seat item " + name)
        add("SF_" + name, bodies[0])

    def ring(name, x, y, low, high, od, bore):
        store(name, post(x,y,low,high,od).cut(post(x,y,low-1,high+1,bore)))

    # #27 is the long transverse tube. The skin of the faceted cylinder
    # spans X1595.145..1632.592, Z150.221..187.668. Use the common centre
    # for upper and lower contoured shoes, not a bounding-box corner.
    tx, tz = 1613.868, 168.944
    lx, ly = 1254.17, 487.0
    # A front-facing limit against the #194 side pressing, between S23
    # and S26. Choose the exposed front patch from actual product vertices.
    band = p[(p[:,0] > 1468) & (p[:,0] < 1545) &
             (p[:,1] < 181) & (p[:,2] > 150) & (p[:,2] < 208)]
    if not len(band):
        raise ValueError("Missing seat front rail in the original coordinate frame")
    front = band[band[:,1] <= band[:,1].min()+0.4]
    hit = front[np.argmin((front[:,0]-1506)**2 + (front[:,2]-180)**2)]
    sx, sz = float(hit[0]), float(hit[2])
    # Keep the shoulder clear of protrusions within the full contact width.
    near = p[(np.abs(p[:,0]-sx)<14) & (np.abs(p[:,2]-sz)<14) & (p[:,1]<181)]
    stop_y = float(near[:,1].min())-0.5

    # A through-opening, open at the left edge, under the S13 approach.
    # Nominal TCP near (1263.25,423.55,210). No crossbar below this point.
    base = box(1440,380,-24,0,800,700)
    opening = box(1248,372,-26,2,432,256)
    base = base.cut(opening)
    # Mounting holes around the perimeter, outside the open bay.
    mounts = [(x,y) for x in (1070,1360,1660,1810) for y in (60,700)]
    mounts += [(1810,262),(1810,498)]
    holes = [(x,y,20) for x,y in mounts]
    # Common machine datum Z=-48. The lowest anchor tips end at -36,
    # giving 12 mm free below the fasteners. Each through spacer seats
    # under a mounting hole, clear of the open S13 bay and anchor nuts.
    for i,(x,y) in enumerate(mounts,1):
        ring("TABLE_SPACER_%02d" % i,x,y,-48,-24,52,22)

    def anchor(key,x,y):
        shoe = box(x,y,0,14,62,58)
        for i,(dx,dy) in enumerate(((-22,-20),(-22,20),(22,-20),(22,20)),1):
            a,b=x+dx,y+dy
            holes.append((a,b,9))
            shoe=shoe.cut(post(a,b,-1,15,9))
            k=key+"_B"+str(i)
            # Insert from above, before fitting the press barrel.
            shank=post(a,b,-36,-24,7.188).fuse(post(a,b,-24,14,8),post(a,b,14,22,13))
            wrench=cq.Workplane("XY",origin=(a,b,17)).polygon(6,6.928203).extrude(6).val()
            store(k+"_PIN",shank.cut(wrench).clean())
            ring(k+"_WS",a,b,-25.6,-24,16,8.4)
            nut=cq.Workplane("XY",origin=(a,b,-32.4)).polygon(6,15.0111).extrude(6.8).val()
            store(k+"_NUT",nut.cut(post(a,b,-33,-25,7.188)).clean())
        store(key+"_FOOT",shoe)

    def press(key, x, y, tip, pad_top):
        # Lift clear before rotating. The two right drives open away
        # from one another. The left drive opens toward increasing Y.
        store(key+"_FLANGE",post(x,y,102,110,54))
        store(key+"_BARREL",post(x,y,110,216,44))
        store(key+"_GLAND",post(x,y,216,230,34))
        store(key+"_ROD",post(x,y,230,264,22))
        arm=box((x+tip)/2,y,264,282,abs(x-tip)+28,36 if key=='A3P' else 32)
        # The shoulder and D spigot are manufactured as part of the rod.
        # D profile for assembly; matched cross-taper for angular registration.
        bore=post(x,y,263,283,18).cut(box(x,y+12.6,262,284,24,10))
        arm=arm.cut(bore).cut(post(tip,y,263,283,11))
        half=18. if key=='A3P' else 16.
        # 1:50 diameter taper, threaded tail outside both bearing lands.
        taper=cq.Solid.makeCone(3.4,3.4-.02*half,2*half,(x,y-half,273),(0,1,0))
        # Extend the large end and recess the small end. The conical land
        # cannot bottom against the thrust washer at nominal insertion.
        body=cq.Solid.makeCone(3.41,3.4-.02*half+.008,2*half+.2,(x,y-half-1.,273),(0,1,0))
        thread=cross(x,y+half-.8,273,11.,4.48,(0,1,0))
        store(key+"_INDEX",body.fuse(thread).clean())
        nut=cq.Workplane('XZ',origin=(x,y+half+7.5,273)).polygon(6,9.2376).extrude(5).val()
        store(key+"_INDEX_NUT",nut.cut(thread).clean())
        washer=cross(x,y+half,273,2.5,12,(0,1,0)).cut(
            cross(x,y+half-.1,273,3.,5.4,(0,1,0)),cross(x,y+half-.1,273,1.1,6.8,(0,1,0)))
        store(key+"_INDEX_WASHER",washer.clean())
        store(key+"_ARM",arm.cut(taper).clean())
        axle=post(x,y,264,281.5,17.8).cut(box(x,y+12.5,263,283,24,10))
        axle=axle.cut(taper).fuse(post(x,y,281.5,297,11.026))
        store(key+"_AXLE",axle.clean())
        cap=cq.Workplane('XY',origin=(x,y,284.5)).polygon(6,20.78461).extrude(10).val()
        cap=cap.fuse(post(x,y,282,284.5,24))
        store(key+"_RETAINER",cap.cut(post(x,y,281,296,11.026)).clean())
        shaft=post(tip,y,pad_top,293,10)
        tool=cq.Workplane('XY',origin=(tip,y,288)).polygon(6,5.7735).extrude(6).val()
        store(key+"_ADJUSTER",shaft.cut(tool).clean())
        for suffix,level in [("_JAM",256),("_LOCK",282)]:
            nut=cq.Workplane("XY",origin=(tip,y,level)).polygon(6,18.4752).extrude(8).val()
            store(key+suffix,nut.cut(post(tip,y,level-1,level+9,10)).clean())

    # Two cradles on #27. The first section is between the end bracket
    # (Y <= 230) and the ancillary rod (#140 starts at Y=262.916).
    # The second avoids the opposite end fitting starting at Y=530.3.
    for index,y in enumerate((246.,470.),1):
        a="A"+str(index)
        anchor(a,tx,y)
        store(a+"_COLUMN",post(tx,y,14,118,36))
        store(a+"_TOP",box(tx,y,118,130,58,24))
        def shoe(s):
            return box(tx,y,130,154.5,58,22).cut(cross(tx,y-18,tz,36,38.3-2*s,(0,1,0)))
        seat=add.fit(shoe,6)
        store(a+"_CRADLE",seat)
        # #140 projects to X>=1608.22. Put the upper shoe on the
        # inboard arc only, below the swing arm, clear of that bracket.
        tip=1601.5
        jaw=add.fit(lambda s:box(tip,y,173,205,10,16).cut(cross(tx,y-18,tz,36,38.3-2*s,(0,1,0))),8)
        store(a+"_JAW",jaw)
        pivot=tx+100
        anchor(a+"P",pivot,y)
        store(a+"P_RISER",post(pivot,y,14,102,42))
        press(a+"P",pivot,y,tip,205)
        # Inboard radial stops, ground independently of the two cradles.
        b="B"+str(index)
        px=tx-73
        anchor(b,px,y)
        store(b+"_COLUMN",box(px,y,14,154,28,24))
        store(b+"_HEAD",box(px,y,154,184,28,24))
        store(b+"_STEM",cross(px+14,y,tz,30,14,(1,0,0)))
        store(b+"_BUTTON",add.fit(lambda s:cross(px+44,y,tz,9.85+s,7,(1,0,0)),6))

    # The left transverse member #158 is exposed between Y=426.55 and
    # 497.5. Offset both feet behind the opening so no pedestal stands
    # below S13. The arm can rise above all product vertices.
    for key,x,width in (("A3",lx,36),("A3P",lx-160,56)):
        anchor(key,x,548.)
        store(key+"_TOWER",box(x,548,14,80,32,32))
        low=ly-(16 if key=="A3" else 12)
        store(key+"_BRIDGE",box(x,(low+566)/2,80,102,width,566-low))
    store("A3_COLUMN",post(lx,ly,102,181,26))
    store("A3_STEM",post(lx,ly,181,194,16))
    # Opposing planar lands and retractable side gauge. Use the same section
    # basis as the rail B-rep and fit to the trial pose, not a global Z extreme.
    import math
    theta=math.atan2(.22848761445,.97354681965)
    co,si=math.cos(theta),math.sin(theta)
    # Section centre at Y487 from native wall offsets and the trial transform.
    cx,cz=add.rail_center(ly)
    def local(u,h,du,dh,depth=14):
        return box(u,0,h,h+dh,du,depth).rotate((0,0,0),(0,1,0),math.degrees(theta)).translate((cx,ly,cz))
    store("A3_PAD",add.fit(lambda s:local(0,-31,13,18+s).intersect(box(cx,ly,194,212,38,20)),1))
    store("A3_JAW",add.fit(lambda s:local(0,13-s,13,20).intersect(box(cx,ly,225,242,38,20)),1))
    # Lateral body on the existing bridge. The stem moves along the section U axis.
    tail=box(lx+17,ly,160,172,49,18).cut(post(lx,ly,159,173,26))
    store("A3_LINK",tail)
    upright=box(cx+34,ly,172,222,14,18)
    # Keep the lower bearing face. Opposite and lateral relief are
    # modelling allowances only, pending the selected guide fit.
    bore=local(34,-5,39,10.06,10.06)
    add.slide_axis=(co,0.,-si)
    store("A3_GUIDE",upright.cut(bore))
    store("A3_SIDE",add.fit(lambda s:local(31-s/2,-5,41+s,10,10),1))
    press("A3P",lx-160,ly,lx,242)

    # One longitudinal limit. No reliance on weld models for locating.
    anchor("C1",sx,85)
    store("C1_COLUMN",box(sx,85,14,sz-15,30,28))
    store("C1_HEAD",box(sx,85,sz-15,sz+15,30,28))
    store("C1_PLUNGER",cross(sx,99,sz,stop_y-107,14,(0,1,0)))
    store("C1_STOP",add.fit(lambda s:cross(sx,stop_y-8,sz,8+s,12,(0,1,0)),2))

    from guide import MOUNTS,LOCATORS
    holes.extend((x,y,9) for x,y in MOUNTS)
    holes.extend((x,y,8) for x,y in LOCATORS)
    bores=[post(x,y,-25,1,d) for x,y,d in holes]
    store("TABLE",base.cut(*bores))
