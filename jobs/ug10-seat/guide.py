"""Second section for the seat rail. Dimensions in mm, world coordinates.

The fixed setup section is the existing A3 at Y487. This section at Y310
has two independently sliding, manually set stops. The part is not forced
to the nominal line. Set from measurements, back the screws off before
motion, and hold the head clear for removal. Screw threads are envelopes.
"""
import math


FIXED_Y = 487.0
FLOAT_Y = 310.0
PIVOT = (1163.0, FLOAT_Y, 151.0)
OPEN_DEG = 90.0
RETRACT = 16.0
SETTING = (-1.0, 1.0)  # free adjustment, not guaranteed part correction
MOUNTS = [(x, FLOAT_Y+d) for x in (1478.,1508.) for d in (-19.,19.)]
LOCATORS = [(1478.,FLOAT_Y),(1508.,FLOAT_Y)]


def build(cq, points, add):
    cx, cz = add.rail_center(FLOAT_Y)
    theta = math.atan2(.22848761445, .97354681965)
    c, s = math.cos(theta), math.sin(theta)
    px, y, shoulder = PIVOT
    # +U points right and slightly down. Both vectors below point OUT.
    add.guide_axes = {"SF_G2_U_SLIDE": (-c, 0., s),
                      "SF_G2_W_SLIDE": (s, 0., c)}
    add.guide_pivot = PIVOT
    add.guide_open_deg = OPEN_DEG
    add.guide_retract = RETRACT

    def save(key, obj):
        bodies = obj.Solids()
        if len(bodies) != 1:
            raise ValueError("Guide item is not one connected solid: " + key)
        add("SF_" + key, bodies[0])

    def block(a,b,lo,hi,width):
        return cq.Solid.makeBox(b-a,width,hi-lo,(a,y-width/2,lo))

    def pin(x,yy,lo,hi,d):
        return cq.Solid.makeCylinder(d/2,hi-lo,(x,yy,lo))

    def bolt(x,z,lo,hi,d):
        return cq.Solid.makeCylinder(d/2,hi-lo,(x,lo,z),(0,1,0))

    def local(a,b,lo,hi,width):
        return (block(a,b,lo,hi,width)
                .rotate((0,0,0),(0,1,0),math.degrees(theta))
                .translate((cx,0,cz)))

    # Continuous fixed bracket, through-fastened to the fixture only.
    # At the B1 side Y=275 is occupied by the support foot.
    saddle=block(1430,1522,0,18,64)
    for i,(x,yy) in enumerate(MOUNTS,1):
        saddle=saddle.cut(pin(x,yy,-1,19,9))
        body=pin(x,yy,-37,18,8).fuse(pin(x,yy,18,26,13))
        socket=cq.Workplane("XY",origin=(x,yy,21)).polygon(6,6.9282).extrude(6).val()
        save("GB_BOLT%d"%i,body.cut(socket).clean())
        save("GB_WASHER%d"%i,pin(x,yy,-25.6,-24,16).cut(pin(x,yy,-26,-23,8.4)))
        nut=cq.Workplane("XY",origin=(x,yy,-32.1)).polygon(6,15.0111).extrude(6.5).val()
        save("GB_NUT%d"%i,nut.cut(pin(x,yy,-33,-25,8)))
    for i,(x,yy) in enumerate(LOCATORS):
        bore=pin(x,yy,-1,19,8)
        if i:
            bore=cq.Workplane('XY',origin=(x,yy,-1)).slot2D(10,8).extrude(20).val()
        saddle=saddle.cut(bore)
        save("GB_DOWEL%d"%i,pin(x,yy,-20,15,8))
    fixed=saddle.fuse(block(1431,1461,18,76,34),block(1144,1462,76,105,36),
                      pin(px,y,105,shoulder,32),pin(px,y,shoulder,207,16)).clean()
    save("GB_SHOULDER",fixed)

    # Everything named SF_G2_ travels with the removable swing head.
    # Release U/W locks, withdraw both 16, release pivot clamp, rotate
    # +90 about world Z through PIVOT. A further +Z lift removes the
    # head from the 56 long post. Do not lift the seat with the head in.
    # The blind socket and load-bearing annular face are separate from
    # the U slide, whose centre at this column is around Z239.
    tower = block(px-16,px+16,shoulder,252,32).cut(pin(px,y,149,208,16.2))
    beam = block(px-16,1287,252,271,24)
    # One bearing land on each slide is nominally seated, with relief
    # on the opposite side. Neither slider locks the longitudinal Y axis.
    tower = tower.cut(local(-128,-60,-2.5,2.56,8.12))
    beam = beam.cut(local(-3.5,3.56,20,69,8.12))
    uz = cz + (cx-px)*s/c
    wx = cx + (262.-cz)*s/c
    # Released set screws stop at the bore, outside the sliding solids.
    for axis,xx,zz,front,back,diam in (
            ("P",px,182.,y-16,y-8.1,6.),
            ("U",px,uz,y-16,y-4.06,4.),
            ("W",wx,262.,y-12,y-4.06,5.)):
        pitch_d={6.:5.350,4.:3.545,5.:4.480}[diam]
        # Clear the curved pivot socket to its centreline. On a tangent
        # cut the edges of the shank would still foul the socket wall.
        hole = bolt(xx,zz,front-1,y,pitch_d)
        if axis == "W":
            beam = beam.cut(hole)
        else:
            tower = tower.cut(hole)
        # Hold the head off the carrier even after taking up the radial gap.
        face=back-(14. if axis=="U" else 10.)
        screw=bolt(xx,zz,face,back,pitch_d).fuse(bolt(xx,zz,face-5,face,diam+4))
        recess=cq.Workplane("XZ",origin=(xx,face-2,zz)).polygon(6,.866*diam).extrude(4).val()
        save("G2_"+axis+"_LOCK",screw.cut(recess).clean())
    save("G2_CARRIER",tower.fuse(beam).clean())

    # Fitting is on the real trial geometry. Both stops approach their
    # own wall; no preload, forced deformation or clearance is inferred.
    # U contacts the -U wall above the bracket, W the upper flat.
    def u_slide(infeed):
        return local(-124,-10.5+infeed,-2.5,2.5,8)

    def w_slide(infeed):
        return local(-3.5,3.5,13.-infeed,77.,8)

    save("G2_U_SLIDE",add.fit(u_slide,1.))
    save("G2_W_SLIDE",add.fit(w_slide,1.))
