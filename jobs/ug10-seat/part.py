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
    def hex_bar(x,y,z,af,length):
        # XZ has its normal in -Y. All fastener dimensions use +Y stationing.
        return (cq.Workplane("XZ",origin=(x,y,z))
                .polygon(6,2*af/np.sqrt(3.)).extrude(-length).val())
    def sleeve(x,y,z,od,bore,length):
        return rod(x,y,z,od,length).cut(rod(x,y-1,z,bore,length+2))
    plate=box(1405,821,186,700,22,300)
    for x in (1075,1405,1735):
        for z in (55,317):
            plate=plate.cut(rod(x,807,z,15,30))
            # Rear mounting plane Y852. The longest M6 tail reaches Y841.
            keep("BASE_STAND_%d_%d"%(x,z),sleeve(x,832,z,32,15,20))
    def foot(name,x,z,size):
        nonlocal plate
        block=box(x,803,z,size,14,size)
        for i,(u,v) in enumerate([(-1,-1),(-1,1),(1,-1),(1,1)]):
            a,b=x+u*(size/2-7),z+v*(size/2-7)
            block=block.cut(rod(a,794,b,7,20))
            plate=plate.cut(rod(a,808,b,7,26))
            # 36 mm grip, rear washer + AF10 nut, nominal M6 x 45.
            # Thread engagement is represented by coincident diameters.
            bolt=rod(a,796,b,6,45).fuse(rod(a,790,b,10,6))
            keep(name+"_BOLT_"+str(i),bolt.cut(hex_bar(a,789,b,5,4)))
            keep(name+"_WS_"+str(i),sleeve(a,832,b,12,6.4,1.6))
            nut=hex_bar(a,833.6,b,10,5.2).cut(rod(a,833,b,6,7))
            keep(name+"_HEX_"+str(i),nut)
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
        # Preserve the 96-degree exit pose and lift only the bridge and its seat.
        top=304
        foot(key+"_ARM",x,top,52)
        keep(key+"_BRIDGE",box(x,660,top,34,272,24))
        # Through guide and flanged lead nut. The spindle withdraws toward -Y.
        def axle(x0,y0,z0,d,l):return rod(x0,y0,z0,d,l,(1,0,0))
        holes=[axle(x-24,536,271,10,48),axle(x-24,536,257,10,48)]
        for direction in (-1,1):
            cheek=box(x+direction*16,540,270,9,32,44)
            keep(key+("_LEFT" if direction<0 else "_RIGHT"),cheek.cut(*holes))
        for kind,h in (("HINGE",271.),("LOCKPIN",257.)):
            # The 10 mm bearing surface spans both cheeks. Shoulder ends are
            # outside the loaded span; the reduced M6 tail is a pitch proxy.
            # The end nut seats on the projecting pin shoulder rather than
            # squeezing the cheeks. Diametral fits still require tolerances.
            pin=axle(x-20.7,536,h,10,41.2).fuse(axle(x-30.2,536,h,5.35,9.5),
                                              axle(x+20.5,536,h,12,5))
            keyway=cq.Workplane('YZ',origin=(x+22,536,h)).polygon(6,5.7735).extrude(5).val()
            keep(key+"_"+kind,pin.cut(keyway).clean())
            nut=cq.Workplane('YZ',origin=(x-26.7,536,h)).polygon(6,11.547).extrude(6).val()
            keep(key+"_"+kind+"_END",nut.cut(axle(x-28,536,h,5.35,10)).clean())
        slide=box(x,536,(271+z-16)/2,22,24,271-z+16).fuse(axle(x-11,536,271,11*2,22)).clean()
        keep(key+"_SLIDE",slide.cut(rod(x,523,z,14,26),*holes))
        keep(key+"_GUIDE",sleeve(x,524,z,14,10.4,24))
        keep(key+"_NUT",sleeve(x,548,z,20,10,12))
        # Fit the original cylinder first, preserving the exact contact plane.
        env=add.fit(lambda s:rod(x,560,z,d,7+s),79)
        end=float(env.BoundingBox().ymax)
        joint=end-6.
        if joint<=560.: raise ValueError(key+" short pressure screw")
        # Narrow socket cap keeps the P05 torch approach clear on S4.
        # Detachable threaded tip mounts from the workpiece side after assembly.
        head=rod(x,518,z,16,5).cut(hex_bar(x,517,z,6,4))
        lead=rod(x,523,z,10,joint-523)
        stud=rod(x,joint,z,5,4)
        keep(key+"_CLAMP_BODY",head.fuse(lead,stud).clean())
        keep(key+"_JAW",rod(x,joint,z,d,6).cut(rod(x,joint-1,z,5,5.5)))
        print("PART_SCREW",key,"closed_Y",round(end,4),
              "axial_room_mm",round(joint-560.,4),flush=True)
    # Two lower stops on the bent wire rail, one end stop on the far right web.
    for key,x in [('B1',1280.),('B2',1490.)]:
        sample=pts[(pts[:,0]>1190)&(pts[:,0]<1540)&(pts[:,2]<zmin+9)]
        y=float(np.median(sample[:,1]))
        foot(key,x,70,46)  # corner radius clearance for M8 head at paired stops
        keep(key+"_REST",box(x,(796+y-10)/2,70,19,796-y+10,19))
        keep(key+"_STOP",add.fit(lambda s:rod(x,y,79.5,16,13+s,(0,0,1)),65))
    end=pts[pts[:,0]>xmax-2]
    y=float(np.median(end[:,1]))
    z=float(np.median(end[:,2]))
    foot("C1",1703,z,44)
    keep("C1_REST",box(1703,(796+y-12)/2,z,18,796-y+12,22))
    keep("C1_STOP",add.fit(lambda s:rod(1694,y,z,12,12+s,(-1,0,0)),26))
    keep("BASE",plate)
