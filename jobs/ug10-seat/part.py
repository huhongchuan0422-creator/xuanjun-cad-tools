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
    # Eighteen display pieces form P01..P06. These centres are exclusions,
    # not a claim about the native layer numbers or a verified weld schedule.
    weld=np.array([(1190.12,152.23),(1196.35,165.96),(1214.32,188.55),
                   (1364.57,197.21),(1524.74,182.32),(1564.38,152.37)])
    faces=getattr(add,'product_faces',None)
    tris=None if faces is None else pts[np.asarray(faces,dtype=int)]
    def location(label,x0,z0):
        """Prefer opposed flat patches of one web; never fit across a void."""
        if tris is None:
            return x0,z0,10.
        # Intersect parallel Y rays with a local subset of the real JT mesh.
        # Evaluate the centre and rings to avoid holes, hems and flange edges.
        pos=tris[:,:,[0,2]]
        centre=np.array([x0,z0])
        T=tris[np.all(pos.max(axis=1)>=centre-25,axis=1)&
               np.all(pos.min(axis=1)<=centre+25,axis=1)]
        A=T[:,0]; B=T[:,1]-A; C=T[:,2]-A
        det=B[:,0]*C[:,2]-B[:,2]*C[:,0]
        good=np.abs(det)>1e-8
        A,B,C,det=A[good],B[good],C[good],det[good]
        if not len(det):
            raise ValueError(label+" has no projected surface")
        xlim,zlim={'A1':(10,14),'A2':(16,14),'A3':(16,16),'S4':(12,16)}[label]
        step=1 if label=="A2" else 2
        grid=np.array([(x0+u,z0+v) for u in range(-xlim,xlim+1,step)
                       for v in range(-zlim,zlim+1,step)],dtype=float)
        grid=grid[np.linalg.norm(grid[:,None,:]-weld,axis=2).min(axis=1)>32]
        grid=grid[np.argsort(np.linalg.norm(grid-centre,axis=1))]
        # Desired contact diameter falls from 12 to 8 mm on narrow webs.
        # Margin of 0.8 mm beyond each contact ring is for geometric screening.
        angles=np.arange(16)*np.pi/8
        ring=np.stack((np.cos(angles),np.sin(angles)),axis=1)
        for diameter in ((8.,6.) if label=="A2" else (12.,10.,8.)):
            samples=np.vstack((np.zeros((1,2)),ring*(diameter*.25),ring*(diameter*.5+.8)))
            for x,z in grid:
                dx=x+samples[:,0,None]-A[:,0]
                dz=z+samples[:,1,None]-A[:,2]
                u=(dx*C[:,2]-dz*C[:,0])/det
                v=(dz*B[:,0]-dx*B[:,2])/det
                mask=(u>=-1e-6)&(v>=-1e-6)&(u+v<=1.000001)
                if not mask.any(axis=1).all():continue
                y=A[:,1]+u*B[:,1]+v*C[:,1]
                lo=np.where(mask,y,np.inf).min(axis=1)
                hi=np.where(mask,y,-np.inf).max(axis=1)
                thick=hi-lo
                if thick.min()<.7 or thick.max()>3.1:continue
                if max(np.ptp(lo),np.ptp(hi))>.065:continue
                print("PART_CONTACT",label,round(x,3),round(z,3),diameter,
                      round(float(lo[0]),3),round(float(hi[0]),3),flush=True)
                return float(x),float(z),diameter
        print("PART_PENDING_PATCH",label,x0,z0,flush=True)
        return x0,z0,8.
    # A1-A3: primary backing pads. S4 is a separately adjustable rest.
    for key,x0,z0 in [('A1',1154.,186.),('A2',1300.,185.),('A3',1457.,193.),('S4',1640.,181.)]:
        x,z,d=location(key,x0,z0)
        foot(key,x,z,48)
        keep(key+"_POST",box(x,734,z,24,124,24))
        keep(key+"_BUSH",rod(x,651,z,22,21))
        keep(key+"_PAD",add.fit(lambda s:rod(x,649-s,z,d,2+s),82))
        top=281
        foot(key+"_ARM",x,top,52)
        keep(key+"_BRIDGE",box(x,660,top,26,272,24))
        keep(key+"_SLIDE",box(x,536,(top-12+z-16)/2,22,24,top-12-z+16))
        # P05 sweep on the far side calls for a flush screw head on S4.
        if key=='S4':
            keep(key+"_CLAMP_BODY",rod(x,518,z,18,6))
        else:
            keep(key+"_CLAMP_BODY",rod(x,490,z,28,34))
        keep(key+"_NUT",rod(x,548,z,20,12))
        keep(key+"_JAW",add.fit(lambda s:rod(x,560,z,d,7+s),79))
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
