import math,json
def audit(solids,out):
    results={}
    for end in ('Near','Far'):
        for group in ('diag','clamp'):
            diag=group=='diag'
            a=math.radians(47)
            axis=(math.cos(a),0.,math.sin(a)) if diag else (0.,0.,1.)
            prefix='Tube_'+end+'_'+group+'_'
            get=lambda n:solids[prefix+n]
            shoe=get('tip' if diag else 'shoe')
            piston=get('plunger');jacket=get('jacket')
            pack=get('pack_envelope');cap=get('endcap')
            extra=9*(30/13-1) if diag else 0
            assert abs(pack.Volume()-math.pi*(6.6**2-2.5**2)*(9+extra))<.001
            import cadquery as cq
            stations=[]
            for offset in [-.12,-.07,-.02,0.,.02,.07,.12,.2,.3,.4]:
                moved=piston.translate(tuple(-offset*x for x in axis))
                foot=shoe.translate(tuple(-offset*x for x in axis))
                overlap=sum(abs(item.intersect(jacket).Volume()) for item in [moved,foot])
                space=moved.distance(cap)+8.4+extra
                start=pack.Center()-cq.Vector(*axis)*((9+extra)/2+offset)
                stack=cq.Solid.makeCylinder(6.6,space,start,axis).cut(cq.Solid.makeCylinder(2.5,space+2,start-cq.Vector(*axis),axis))
                overlap+=sum(abs(stack.intersect(item).Volume()) for item in (jacket,cap,moved))
                stations.append([offset,space,overlap])
                assert abs(space-9-extra-offset)<1.e-4 and overlap<.001,(prefix,stations[-1])
            results[prefix]=stations
    (out/'cartridge-motion.json').write_text(json.dumps(results))
