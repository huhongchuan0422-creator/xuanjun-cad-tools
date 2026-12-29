import math,json,numpy as np
def audit(solids,out):
    import cadquery as cq
    results={};assembly={}
    for end in ('Near','Far'):
        for group in ('diag','clamp'):
            diag=group=='diag';g=6 if diag else 2
            a=math.radians(47)
            axis=(math.cos(a),0.,math.sin(a)) if diag else (0.,0.,1.)
            prefix='Tube_'+end+'_'+group+'_'
            get=lambda n:solids[prefix+n]
            shoe=get('tip' if diag else 'shoe')
            piston=get('plunger');jacket=get('jacket');cap=get('endcap')
            extra=g*8*9/13+g-1-9
            H=8*9/13
            for i in range(g):
                assert abs(get('pack_'+str(i)).Volume()-math.pi*(6**2-2.6**2)*H)<.001
            stations=[]
            for offset in [-.12,-.07,-.02,0.,.02,.07,.12,.2,.3,.4]:
                moved=piston.translate(tuple(-offset*x for x in axis))
                foot=shoe.translate(tuple(-offset*x for x in axis))
                overlap=sum(abs(item.intersect(jacket).Volume()) for item in [moved,foot])
                space=moved.distance(cap)+8.4+extra
                start=get('pack_0').Center()-cq.Vector(*axis)*(H/2+offset)
                # Common envelope encloses all 8-disc packs and separators through travel.
                stack=cq.Solid.makeCylinder(6.6,space,start,axis).cut(cq.Solid.makeCylinder(2.6,space+2,start-cq.Vector(*axis),axis))
                overlap+=sum(abs(stack.intersect(item).Volume()) for item in (jacket,cap,moved))
                stations.append([offset,space,overlap])
                assert abs(space-9-extra-offset)<1.e-4 and overlap<.001,(prefix,stations[-1])
            results[prefix]=stations
            if diag:
                housing=get('housing');rod=get('rod');gland=get('gland')
                def check(moving,mates,positions):
                    peak=0.;min_distance=1e6
                    for d in positions:
                        m=moving.translate(tuple(-d*x for x in axis))
                        for fixed in mates:
                            peak=max(peak,abs(m.intersect(fixed).Volume()))
                            min_distance=min(min_distance,m.distance(fixed))
                    return [peak,min_distance]
                # Bench subassembly only. Insert from open cylinder front,
                # then slide gland over free stem. Nominal threads simplified.
                assembly[end]={'rod_in':check(rod,[housing],range(81,-1,-1)),
                   'gland_in':check(gland,[housing,rod],range(31,-1,-1)),
                   'foot_edge':solids['Tube_base_table'].BoundingBox().xmax-get('base_foot').BoundingBox().xmax}
    (out/'cartridge-motion.json').write_text(json.dumps(results))
    (out/'bench-fit.json').write_text(json.dumps(assembly))
