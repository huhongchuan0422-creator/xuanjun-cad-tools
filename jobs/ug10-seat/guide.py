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

    # SF_GB stays below the part. The saddle uses the existing X1464
    # edge of the table opening without machining a new hole. Its bottom
    # at -38 clears the common machine datum -48. S13 remains open.
    saddle = block(1430,1510,-38,26,48).cut(block(1464,1512,-24,10,52))
    for i, yy in enumerate((y-12,y+12),1):
        saddle = saddle.cut(pin(1488,yy,8,28,11.2))
        save("GB_CLAMP%d" % i, pin(1488,yy,0,34,11))
        save("GB_CAP%d" % i, pin(1488,yy,34,42,18))
    save("GB_SADDLE",saddle)
    save("GB_TOWER",block(1431,1461,26,76,34))
    save("GB_BEAM",block(1144,1462,76,105,36))
    save("GB_SHOULDER",pin(px,y,105,shoulder,32))
    save("GB_PIVOT",pin(px,y,shoulder,207,16))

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
        hole = bolt(xx,zz,front-1,back+.1,diam+.12)
        if axis == "W":
            beam = beam.cut(hole)
        else:
            tower = tower.cut(hole)
        save("G2_"+axis+"_LOCK",bolt(xx,zz,front,back,diam))
        save("G2_"+axis+"_CAP",bolt(xx,zz,front-5,front,diam+4))
    save("G2_CARRIER",tower)
    save("G2_BRIDGE",beam)

    # Fitting is on the real trial geometry. Both stops approach their
    # own wall; no preload, forced deformation or clearance is inferred.
    # U contacts the -U wall above the bracket, W the upper flat.
    def u_slide(infeed):
        return local(-124,-10.5+infeed,-2.5,2.5,8)

    def w_slide(infeed):
        return local(-3.5,3.5,13.-infeed,77.,8)

    save("G2_U_SLIDE",add.fit(u_slide,1.))
    save("G2_W_SLIDE",add.fit(w_slide,1.))
