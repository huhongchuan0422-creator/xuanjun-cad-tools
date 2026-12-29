import numpy as np
def build_common(cq,p,add,tube):
    def box(x,y,z,w,d,h):
        assert h>0
        return cq.Solid.makeBox(w,d,h,(x-w/2,y-d/2,z))
    def pin(x,y,z,r,h):
        return cq.Solid.makeCylinder(r,h,(x,y,z))
    def foot(name,x,y):
        a=box(x,y,0,56,52,12)
        for i in (-19,19):
            for j in (-17,17):
                a=a.cut(pin(x+i,y+j,-1,4.5,14))
                bores.append((x+i,y+j,4.5))
                add(name+'_bolt_'+str(i+20)+'_'+str(j+18),pin(x+i,y+j,-19,4,31).fuse(pin(x+i,y+j,12,6.5,7)))
        add(name+'_foot',a)
    bores=[]
    if tube:
        x,y,w,d=1560,380,410,660
        clamps=[(1613.868,252,1),(1613.868,508,1)]
        feet=[(1530,202),(1530,558)]
    else:
        x,y,w,d=1410,610,760,420
        clamps=[(1218,608,1),(1390,593,1),(1560,605,1)]
        feet=[]
    for i,(u,v,side) in enumerate(clamps):
        k='C'+str(i)
        foot(k,u,v)
        add(k+'pillar',pin(u,v,12,14,54))
        if tube:
            pad=box(u,v,66,54,24,65)
            add(k+'riser',pad)
            def rest(s):
                return box(u,v,131,52,22,36).cut(cq.Solid.makeCylinder(23-s,30,(u,v-15,168.944),(0,1,0)))
            add(k+'saddle',add.fit(rest,12))
        else:
            add(k+'pad',add.fit(lambda s:pin(u,v,66,9,15+s),130))
        a,b=(u+94,v) if tube else (u,v+105)
        foot(k+'p',a,b)
        add(k+'barrel',pin(a,b,12,16,215))
        add(k+'spindle',pin(a,b,227,10,48))
        arm=box((u+a)/2,(v+b)/2,275,abs(a-u)+28,abs(b-v)+28,18)
        add(k+'arm',arm.cut(pin(u,v,274,6.25,20)))
        add(k+'adjust',pin(u,v,257,6,48))
        add(k+'lock',pin(u,v,293,10,8).cut(pin(u,v,292,6,10)))
        add(k+'jaw',add.fit(lambda s:pin(u,v,250-s,8,7+s),158))
    for i,(u,v) in enumerate(feet):
        k='R'+str(i)
        foot(k,u,v)
        add(k+'support',add.fit(lambda s:pin(u,v,12,9,63+s),90))
    def stop(k,u,v,z,direction,L):
        foot(k,u,v)
        add(k+'column',box(u,v,12,26,26,z))
        def end(s):
            return cq.Solid.makeCylinder(6,L+s,(u+13*direction[0],v+13*direction[1],z),direction)
        add(k+'side',add.fit(end,95))
    if tube:
        stop('axial',1613.868,99,183,(0,1,0),32)
        stop('angular',1420,205,143,(1,0,0),60)
    else:
        stop('end',1084,606,160,(1,0,0),34)
        stop('side1',1275,477,162,(0,1,0),72)
        stop('side2',1482,477,148,(0,1,0),72)
    for i in (-1,1):
        for j in (-1,1):
            bores.append((x+i*(w/2-20)+(195 if not tube and i<0 and j>0 else 0),y+j*(d/2-20),9))
    plate=box(x,y,-20,w,d,20).cut(*[pin(u,v,-21,r,22) for u,v,r in bores])
    if not tube:plate=plate.cut(box(1100,746,-21,178,170,22))
    add('base',plate)
