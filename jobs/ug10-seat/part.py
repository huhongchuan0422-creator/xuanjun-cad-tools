"""Part 2: world-millimetre review fixture, positive Y backing plate."""
def build(cq, points, add):
    import numpy as np
    pts=np.asarray(points,float)
    xmin,ymin,zmin=pts.min(axis=0)
    xmax,ymax,zmax=pts.max(axis=0)
    if not (1136<xmin<1139 and 1674<xmax<1677 and zmax<250):
        raise ValueError("Unexpected product frame / torch included")
    def box(x,y,z,a,b,c):
        return cq.Solid.makeBox(a,b,c,cq.Vector(x-a/2,y-b/2,z-c/2))
    def rod(x,y,z,d,h,n=(0,1,0)):
        return cq.Solid.makeCylinder(d/2,h,cq.Vector(x,y,z),cq.Vector(*n))
    def keep(name,obj):
        if len(obj.Solids())!=1: raise ValueError(name)
        add(name,obj.Solids()[0])
    plate=box(1405,821,186,700,22,300)
    for x in (1075,1405,1735):
        for z in (55,317):
            plate=plate.cut(rod(x,807,z,15,30))
    def foot(name,x,z,size):
        nonlocal plate
        block=box(x,803,z,size,14,size)
        for i,(u,v) in enumerate([(-1,-1),(-1,1),(1,-1),(1,1)]):
            a,b=x+u*(size/2-7),z+v*(size/2-7)
            block=block.cut(rod(a,794,b,7,20))
            plate=plate.cut(rod(a,808,b,7,26))
            keep(name+"_BOLT_"+str(i),rod(a,796,b,6,35).fuse(rod(a,791,b,10,5)))
        keep(name+"_FOOT",block)
    # Stations clear the six candidate weld groups around X1190,1196,1214,1365,1525,1564.
    # A1-A3: backing pads on pressed web; S4: adjustable outboard rest.
    for key,x,z in [('A1',1157.,181.),('A2',1300.,163.),('A3',1457.,202.),('S4',1626.,191.)]:
        foot(key,x,z,48)
        keep(key+"_POST",box(x,734,z,24,124,24))
        keep(key+"_BUSH",rod(x,651,z,22,21))
        keep(key+"_PAD",add.fit(lambda s:rod(x,649-s,z,13,2+s),82))
        top=281
        foot(key+"_ARM",x,top,52)
        keep(key+"_BRIDGE",box(x,660,top,26,272,24))
        keep(key+"_SLIDE",box(x,536,(top-12+z-16)/2,22,24,top-12-z+16))
        keep(key+"_CLAMP_BODY",rod(x,490,z,28,34))
        keep(key+"_NUT",rod(x,548,z,20,12))
        keep(key+"_JAW",add.fit(lambda s:rod(x,560,z,12,7+s),79))
    # Two lower stops on the bent wire rail, one end stop on the far right web.
    for key,x in [('B1',1280.),('B2',1490.)]:
        sample=pts[(pts[:,0]>1190)&(pts[:,0]<1540)&(pts[:,2]<zmin+9)]
        y=float(np.median(sample[:,1]))
        foot(key,x,70,42)
        keep(key+"_REST",box(x,(796+y-10)/2,70,19,796-y+10,19))
        keep(key+"_STOP",add.fit(lambda s:rod(x,y,79.5,16,13+s,(0,0,1)),65))
    end=pts[pts[:,0]>xmax-2]
    y=float(np.median(end[:,1]))
    z=float(np.median(end[:,2]))
    foot("C1",1703,z,44)
    keep("C1_REST",box(1703,(796+y-12)/2,z,18,796-y+12,22))
    keep("C1_STOP",add.fit(lambda s:rod(1694,y,z,12,12+s,(-1,0,0)),26))
    keep("BASE",plate)
