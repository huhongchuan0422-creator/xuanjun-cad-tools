"""R24 adjustable-foot joint redesign for NEW stock. Dimensions in mm.
No field repair is implied by reconstruction of old clearance bores.
"""
import json
import math
import re

def upgrade(cq,tag,solids,out):
    s=solids
    part=tag=='part'
    tube=tag=='tube'
    table,thick,face,stack={'part':('BASE',22,810,14),'tube':('Tube_base_table',24,24,15),
        'seat':('SF_TABLE',24,0,14),'staged':('Plate',20,0,12)}[tag]
    direction=(0,-1,0) if part else (0,0,1)
    def point(a,b,h):
        return (a,face-h,b) if part else (a,b,face+h)
    def rod(a,b,l,h,r):
        return cq.Solid.makeCylinder(r,h-l,point(a,b,l),direction)
    def one(q):
        q=q.clean()
        v=q.Solids()
        if len(v)!=1 or not v[0].isValid() or v[0].Volume()<=0:
            raise ValueError('invalid or disconnected solid')
        return v[0]
    def axis(q):
        # Analytic extents ignore mesh deflection cached by the driver test.
        from OCP.BRepBndLib import BRepBndLib
        from OCP.Bnd import Bnd_Box
        bounds=Bnd_Box()
        BRepBndLib.AddOptimal_s(q.wrapped,bounds,False,False)
        lo=bounds.Get()
        return tuple(round((lo[i]+lo[i+3])/2,8) for i in (0,2 if part else 1))
    def bolt(a,b,top):
        # M8x1.25 basic pitch diameter 7.188 shown in threaded region.
        barrel=rod(a,b,-12,0,3.594).fuse(rod(a,b,0,top,4),rod(a,b,top,top+8,6.5))
        socket=cq.Workplane('XZ' if part else 'XY',origin=point(a,b,top+4)).polygon(6,6/math.cos(math.pi/6)).extrude(5).val()
        return one(barrel.cut(socket))
    def check_land(q,a,b,l,h,r,R,label):
        ring=rod(a,b,l,h,R).cut(rod(a,b,l-1,h+1,r))
        missing=sum(v.Volume() for v in ring.cut(q).Solids())
        if missing>.01:raise ValueError('%s at %s: annular land missing %.3f mm3'%(label,(a,b),missing))
    def nearby(tool,bodies,ignore):
        box=tool.BoundingBox()
        for k,v in bodies.items():
            if k in ignore:continue
            b=boxes[k] if k in boxes else v.BoundingBox()
            if any(getattr(box,c+'min')>=getattr(b,c+'max')-.00001 or
                   getattr(box,c+'max')<=getattr(b,c+'min')+.00001 for c in 'xyz'):continue
            if tool.intersect(v).Volume()>.001:yield k
    report={'release':False,'unit':'mm','fixture':tag,'joints':[],
        'spec':{'thread':'M8x1.25 tapped base; mating pitch cylinders D7.188, engagement 12; through tap drill D6.8',
                'moving_side':'D9 through, including the adjustable frame',
                'pins':'2 x D8 per converted foot. Clamp adjusted foot, match drill and ream assembled, then insert pins. Remove pins and requalify for any adjustment.',
                'screw':'D13 x 8 head AF6. Grip and under-head length vary; select length before release.',
                'tool':'D10 straight shaft, 120 mm above installed head; assembled tooling only, no product or operator',
                'scope':'New stock only. Former D9 table clearance holes cannot be retapped M8. Existing oversized holes and locator slots require replacement parts.',
                'limits':'Nominal dimensions only; minimum wall checks are geometric screening. No strength, fit, torque, spacing, fatigue or assembly approval.'}}
    boxes={k:v.BoundingBox() for k,v in s.items()}
    stock={r['frame']:r.get('original',r['foot']) for r in
           json.loads((out/(tag+'-clamp23.json')).read_text())['feet']}
    for frame in sorted(n for n in s if n.endswith('_ADJ_BASE')):
        key=frame[:-9]
        gb=key=='SF_GB_SHOULDER'
        prefix='SF_GB' if gb else stock[frame][:-5]
        cartridge=tube and key.endswith('_stand') and key.startswith('Tube_R')
        height=18 if gb else 16 if cartridge else stack
        record={'foot':key,'status':'unchanged','issues':[],'M8':[],'D8':[]}
        report['joints'].append(record)
        try:
            if cartridge:
                src=old=[]
            elif gb:
                src=[prefix+'_BOLT'+str(i) for i in range(1,5)]
                old=src+[prefix+'_'+suffix+str(i) for suffix in ('WASHER','NUT') for i in range(1,5)]
                oldpins=sorted(n for n in s if re.fullmatch(re.escape(prefix)+r'_DOWEL\d+',n))
                if len(oldpins)!=2:raise ValueError('expected two original shoulder pins')
                old+=oldpins
            elif part:
                src=[prefix+'_BOLT_'+str(i) for i in range(4)]
                old=src+[k.replace('_BOLT_',suf) for k in src for suf in ('_HEX_','_WS_')]
            elif tube:
                src=[prefix+'_M6_'+str(i) for i in range(1,5)]
                old=src
            elif tag=='seat':
                src=[prefix+'_B'+str(i)+'_PIN' for i in range(1,5)]
                old=src+[k[:-4]+suf for k in src for suf in ('_WS','_NUT')]
            else:
                src=[k for k in s if re.fullmatch(re.escape(prefix)+r'_\d+_\d+_bolt',k)]
                old=src+[k[:-4]+'nut' for k in src]
            if cartridge:
                cx,cy=axis(s[frame])
                pattern=[(cx+i,cy+j) for i in (-13.,13.) for j in (-12.,12.)]
            else:
                if len(src)!=4 or not all(n in s for n in old):raise ValueError('legacy bolt pattern not identified')
                pattern=sorted(axis(s[k]) for k in src)
            pins=[axis(s[k]) for k in oldpins] if gb else pattern[1:3]
            bolts=pattern if gb else [pattern[0],pattern[-1]]
            record.update(former_pattern=pattern,proposed_M8=bolts,proposed_D8=pins)
            base,shim,shoe=s[table],s[frame],s[key]
            # Reconstruct a new unperforated local blank only where legacy
            # clearance bores exceed the required thread or pin diameter.
            if tag=='seat':
                plugs=[rod(a,b,-thick,0,4.6) for a,b in pattern]
                base=one(base.fuse(*plugs))
                if gb:
                    shoe=one(shoe.fuse(*(rod(a,b,3,height,5.1) for a,b in pins)))
                    shim=one(shim.fuse(*(rod(a,b,0,3,5.1) for a,b in pins)))
                else:
                    shoe=one(shoe.fuse(*(rod(a,b,3,height,4.6) for a,b in pins)))
                    shim=one(shim.fuse(*(rod(a,b,0,3,4.6) for a,b in pins)))
                record['new_blank_required']=True
            top=height-8.2 if tube else height
            pin_end=height-7.5 if tube else height-1.
            fresh={}
            for a,b in pins+bolts:
                pin=(a,b) in pins
                r=4 if pin else 4.5
                check_land(base,a,b,-thick,0,4 if pin else 3.594,6.5,'base edge/hole')
                check_land(shim,a,b,0,3,r,5.5,'frame edge/window')
                check_land(shoe,a,b,3,top,r,6.,'foot edge/pocket')
                if tube and not pin:
                    check_land(shoe,a,b,top,height,6.8,7.45,'counterbore wall')
                if not tube and not pin:
                    check_land(shoe,a,b,height-1,height,4.5,6.5,'head bearing face')
            def cut_stack(piece,lo,hi):
                return one(piece.cut(*(rod(a,b,lo,hi,4 if (a,b) in pins else 4.5) for a,b in pins+bolts)))
            base=one(base.cut(*(rod(a,b,-thick-1,1,4 if (a,b) in pins else 3.594) for a,b in pins+bolts)))
            shim=cut_stack(shim,-1,4)
            shoe=cut_stack(shoe,2,height+1)
            if tube:shoe=one(shoe.cut(*(rod(a,b,top,height+1,6.8) for a,b in bolts)))
            for i,(a,b) in enumerate(pins,1):
                name=prefix+'_D8_MATCH_'+str(i)
                fresh[name]=rod(a,b,-12,pin_end,4)
                record['D8'].append(dict(name=name,uv=[a,b],length=pin_end+12))
            for i,(a,b) in enumerate(bolts,1):
                name=prefix+'_M8_'+str(i)
                fresh[name]=bolt(a,b,top)
                record['M8'].append(dict(name=name,uv=[a,b],under_head=top+12,head_height=top+8))
            for name,v in fresh.items():
                hits=list(nearby(v,s,set(old+[table,frame,key])))
                for other,mate in [(key,shoe),(table,base),(frame,shim)]:
                    if mate.intersect(v).Volume()>.001:hits.append(other)
                if hits:raise ValueError(name+' intersects '+str(hits))
            for n in old:del s[n]
            s.update(fresh);s.update({key:shoe,frame:shim,table:base})
            record['status']='modelled'
        except Exception as err:
            record['issues'].append(str(err)[:360])
    boxes={k:v.BoundingBox() for k,v in s.items()}
    for row in report['joints']:
        if row['status']!='modelled':continue
        for item in row['M8']:
            h=item['head_height']
            item['driver_hits']=list(nearby(rod(*item['uv'],h+.01,h+120.01,5),s,{item['name']}))
            if item['driver_hits']:row['issues'].append(item['name']+' blocked tool path')
    report['unchanged']=[r['foot'] for r in report['joints'] if r['status']!='modelled']
    report['outside_scope']=[k for k in s if '_base_M6_' in k and not k.split('_M6_')[0]+'_foot' in s]
    report['modelled']=len(report['joints'])-len(report['unchanged'])
    (out/(tag+'-joint24.json')).write_text(json.dumps(report,indent=2))
    return report
