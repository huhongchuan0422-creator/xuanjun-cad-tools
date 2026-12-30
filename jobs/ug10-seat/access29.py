"""R29 reverse installation on new blanks, before machine mounting."""
import json


def upgrade(cq,tag,solids,out,report):
    result=dict(tag=tag,release=False,checks=[],original_reports=['joint24','access28'],
                specification='M8x1.25x25 AF6 from underside, D14 x 11.5 counterbore, D9 through base and packing. D6.8 drill and tap foot before installation. D7.188 pitch-cylinder representation.',
                sequence='Support clear of underside tool axes, adjust feet, drive from below, match drill and install dowels, then mount table.',
                limits=['New machined parts only. Old counterbores cannot be reused.',
                        'Nominal geometry only. Thread runout, chamfers, effective engagement, preload, stripping and counterbore seat strength unverified.',
                        'Verify underside space on real supports, driver, attachment to machine and service access. No in-machine access claim.'])
    def one(q):
        items=q.clean().Solids()
        if len(items)!=1 or not items[0].isValid():raise ValueError('invalid solid')
        return items[0]
    def fit(item,foot,row):
        base,table,height={'seat':(0.,'SF_TABLE',14.),'tube':(24.,'Tube_base_table',15.)}[tag]
        a,b=item['uv']
        if tag=='tube' and foot.startswith('Tube_R') and foot.endswith('_stand'):height=16.
        name=item['name']
        def cyl(r,lo,hi):
            return cq.Solid.makeCylinder(r,hi-lo,(a,b,base+lo))
        def land(s,r,R,lo,hi,key):
            ring=cyl(R,lo,hi).cut(cyl(r,lo-1,hi+1))
            missing=sum(x.Volume() for x in ring.cut(s).Solids())
            if missing>.001:raise ValueError('%s lost %.5f mm3'%(key,missing))
        old=solids[table]
        # Require a complete sleeve around the existing tapped bore, including
        # the D14 recess and an additional 1 mm radial web for adjacent holes.
        land(old,3.60,8.,-24.,0.,'table stock')
        new=one(old.cut(cyl(4.5,-25,1),cyl(7,-25,-12.5)))
        land(new,4.5,7.,-12.5,0.,'under-head bearing')
        prior=solids[foot]
        land(prior,6.81 if tag=='tube' else 4.51,7.25,3,height,'foot stock')
        # Only the previous screw bore and recess are removed from the
        # manufacturing definition. Preserve all other shoe features.
        blank=prior.fuse(cyl(6.9 if tag=='tube' else 4.6,3,height))
        shoe=one(blank.cut(cyl(3.594,2,height+.1)))
        land(shoe,3.595,7.25,3,height,'tapped boss')
        body=cyl(6.5,-20.5,-12.5).fuse(cyl(4,-12.5,3),cyl(3.594,3,12.5))
        def hexagon(af,lo,hi):
            return cq.Workplane('XY',origin=(a,b,base+lo)).polygon(6,af/0.8660254037844386).extrude(hi-lo).val()
        bolt=one(body.cut(hexagon(6,-21,-16.5)))
        tip=hexagon(5.95,-25,-16.7)
        gap=tip.distance(bolt)
        if not .001<gap<.1:raise ValueError('socket seating')
        # Continuous coaxial motion from below the complete fixture. The D13
        # circular head and D10 extension envelopes include every clock angle.
        # The tip and socket rotate together; the pitch cylinders are coaxial.
        depth=min(-180.,min(bb.zmin for bb in bounds.values())-base-50)
        probes=[('head',cyl(6.5,depth,-12.5001)),('extension',cyl(5,depth-120,-20.5001)),
                ('shank',cyl(4,depth,2.9999)),('thread',cyl(3.594,depth,12.5))]
        row.update(underside_z=base-24,driver_start_z=base+depth,threaded_stroke_mm=9.5,
                   turns=9.5/1.25,nominal_overlap_mm=9.5,tapped_stock_mm=height-3,
                   tip_to_foot_end_mm=height-12.5,counterbore_floor_mm=12.5,
                   head_recess_mm=3.5,socket_gap_mm=gap,obstacles=[])
        for n,q in solids.items():
            if n==name:continue
            bb=bounds[n]
            if bb.xmin>a+7 or bb.xmax<a-7 or bb.ymin>b+7 or bb.ymax<b-7:continue
            if n==table:q=new
            elif n==foot:q=shoe
            if q.intersect(bolt).Volume()>.001:row['obstacles'].append([n,'installed'])
            for label,tool in probes:
                if label=='thread' and n==foot:
                    # Intended coincident pitch surfaces were checked above by
                    # the full tapped sleeve and installed volume tests.
                    if q.intersect(tool).Volume()>.001:row['obstacles'].append([n,label])
                elif q.distance(tool)<1e-5:row['obstacles'].append([n,label])
        if row['obstacles']:return
        solids.update({name:bolt,foot:shoe,table:new})
        bounds[name]=bolt.BoundingBox()
        row['converted']=True
    bounds={n:v.BoundingBox() for n,v in solids.items()}
    for joint in report['joints']:
        if joint['status']!='modelled':continue
        for item in joint['M8']:
            if not item['driver_hits'] and not (tag=='tube' and joint['foot'].endswith('_stand')):continue
            row=dict(name=item['name'],uv=item['uv'],foot=joint['foot'],
                     original_hits=item['driver_hits'],converted=False)
            result['checks'].append(row)
            try:fit(item,joint['foot'],row)
            except Exception as exc:row['error']=str(exc)[:280]
    result['converted']=sum(int(x['converted']) for x in result['checks'])
    result['remaining']=len(result['checks'])-result['converted']
    (out/(tag+'-access29.json')).write_text(json.dumps(result,indent=2))
    return result
