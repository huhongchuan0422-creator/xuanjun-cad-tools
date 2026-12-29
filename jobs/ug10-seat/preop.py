"""Reversible left rail operation, pending process signoff. Millimetres."""
def build(cq,points,add):
    def box(x,y,z,l,b,h):return cq.Solid.makeBox(l,b,h,(x-l/2,y-b/2,z))
    def cyl(x,y,z,r,h,axis=(0,0,1)):return cq.Solid.makeCylinder(r,h,(x,y,z),axis)
    bores=[]
    def mount(k,x,y,z):
        holes=[]
        for dx in ([-12,12] if k=="Gauge" else [-17,17]):
            for dy in ([-18,18] if k=="Gauge" else [-13,13]):
                a,b=x+dx,y+dy
                holes.append(cyl(a,b,-1,3.4,14))
                bores.append(cyl(a,b,-21,3.4,23))
                name=k+'_'+str(dx+20)+'_'+str(dy+20)
                head=cyl(a,b,-28,3,40).fuse(cyl(a,b,12,5,6))
                socket=cq.Workplane('XY',origin=(a,b,14)).polygon(6,5.7735).extrude(5).val()
                add(name+'_bolt',head.cut(socket).clean())
                add(name+'_nut',cq.Workplane('XY',origin=(a,b,-26)).polygon(6,11.54).extrude(6).val().cut(cyl(a,b,-27,3,8)))
        add(k+'_foot',box(x,y,0,40 if k=='Gauge' else 50,52 if k=='Gauge' else 42,12).cut(*holes))
        pillar=box(x,y,12,21,22,z-12)
        if k in ('ShortL','ShortR','WideL','SideR','Rail1P'):
            h=217 if k=='Rail1P' else z-12
            pillar=pillar.cut(cyl(x-12,y,h,5,24,(1,0,0)))
        if k in ('Rail0P','Rail1P'):
            # M10x1.5 pivot thread; shank below the arm seats into this blind bore.
            pillar=pillar.cut(cyl(x,y,255,4.513,17),cyl(x,y,252,4.25,5))
            # Additional threaded boss is connected to the upper pillar as one blank.
            boss=box(x+20.5,y,255,20,22,16)
            add(k+'_boss',boss.cut(cyl(x+18,y,257,2.675,15),cyl(x+18,y,256,2.5,2)).clean())
        add(k+'_tower',pillar)
    # Suspended pressure head, contact envelope fitted to as-supplied display stock.
    for i,y in enumerate([280,466]):
        k='Rail'+str(i)
        x=1254.17
        level=112 if i==0 else 172
        mount(k,x,y,level)
        add(k+'_rest',add.fit(lambda d:cyl(x,y,level,8,12+d),100))
        mount(k+'P',x-96,y,271)
        add(k+'_bar',box(x-48,y,271,120,28,16).cut(cyl(x,y,270,5,19),cyl(x-96,y,270,6.1,19),cyl(x-78,y,270,4.1,19)))
        # A separate removable shoulder screw indexes the closed arm.
        # M6 nominal pitch thread and Ø8 shank in a clearance bore.
        idx=cyl(x-78,y,259,2.675,12).fuse(cyl(x-78,y,271,4,16),cyl(x-78,y,287,6,7))
        recess=cq.Workplane('XY',origin=(x-78,y,289.5)).polygon(6,5.7735).extrude(6).val()
        add(k+'_index',idx.cut(recess).clean())
        # Shoulder taken against the top of the tower. No credit for the
        # 0.1 mm nominal axial running clearance as a confirmed fit.
        add(k+'_pivot',cyl(x-96,y,271,6,16.1).fuse(cyl(x-96,y,257,4.513,14)).clean())
        tool=cq.Workplane('XY',origin=(x-96,y,289)).polygon(6,6.9282).extrude(5).val()
        add(k+'_retainer',cyl(x-96,y,287.1,8,5).cut(tool).clean())
        screw=cyl(x,y,250,5,51).cut(cq.Workplane('XY',origin=(x,y,296)).polygon(6,5.7735).extrude(6).val())
        add(k+'_screw',screw.clean())
        add(k+'_lock',cq.Workplane('XY',origin=(x,y,287)).polygon(6,18.4752).extrude(6).val().cut(cyl(x,y,286,5,8)))
        add(k+'_press',add.fit(lambda d:cyl(x,y,240-d,7,10+d),43))
    # Positive and negative X opposing support pairs for separate bracket webs.
    for key,y,x1,x2,z,lo,hi in [('Wide',342,1132,1400,183,1180,1360),('Short',540,1175,1350,176,1225,1284),('Side',466,1178,1340,217,1237,1272)]:
        for x,sgn,edge in [(x1,1,lo),(x2,-1,hi)]:
            k=key+('L' if sgn>0 else 'R')
            if key=='Wide' and sgn<0:
                mount(k,1292,y,111)
                add(k+'_rest',add.fit(lambda d:cyl(1292,y,111,7,18+d),83))
                continue
            if key=='Side' and sgn>0:
                # Share the left pressure tower.
                x=1158.17
            else:mount(k,x,y,z+12)
            start=x+sgn*10.5
            length=abs(start-edge)
            shoe=add.fit(lambda d:cyl(start,y,z,5,length+d,(sgn,0,0)),(hi-lo)*.84)
            add(k+'_stop',shoe.fuse(cyl(start-sgn*31,y,z,5,31,(sgn,0,0))).clean())
    # Removable end gauge for the longitudinal edge of the wide bracket.
    zone=points[(points[:,0]>=1211)&(points[:,0]<=1223)&(points[:,1]>345)&(points[:,1]<=423)&(points[:,2]>160)]
    assert len(zone)
    gx,gy,gz=map(float,zone[zone[:,1].argmax()])
    mx=1206.17
    mount('Gauge',mx,455,gz-11)
    add('Gauge_head',box((mx+gx)/2,455,gz-11,gx-mx+20,22,22).cut(cyl(gx,443,gz,5,24,(0,1,0))))
    add('Gauge_stop',add.fit(lambda d:cyl(gx,444,gz,5,10+d,(0,-1,0)),100).fuse(cyl(gx,444,gz,5,31,(0,1,0))).clean())
    for x in [1110,1420]:
        for y in [259,566]:
            bores.append(cyl(x,y,-21,8,22))
            add('Foot'+str(x)+str(y),cyl(x,y,-40,15,20).cut(cyl(x,y,-41,8,22)))
    add('Plate',box(1265,412,-20,354,360,20).cut(*bores))
