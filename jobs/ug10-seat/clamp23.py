"""R23 nominal adjustable feet and double acting review actuators. Millimetres.
Original motion group IDs are retained; consult actuator map for changed roles.
"""
import json

def upgrade(cq,tag,solids,out):
    S=solids
    report=dict(tag=tag,feet=[],cylinders=[],release=False,
        limits=['Nominal shim stack, 3 mm central opening, not +/-3 mm travel.',
                'XY (XZ for part) setting by selective packing and bolt clearance; secure before use.',
                'Independent adjustment of shared heads, packing retention, dowelling, bolt preload and allowable range require qualification.',
                'Air ports are pilot holes only. Seals, fittings, fastener threads, swing drive, forces and fail-safe operation not qualified.'])
    def one(s):
        bodies=s.Solids()
        if len(bodies)!=1 or not bodies[0].isValid() or bodies[0].Volume()<=0:
            raise ValueError('invalid component')
        return bodies[0]
    def mid(b):return [(getattr(b,d+'min')+getattr(b,d+'max'))/2 for d in 'xyz']
    def box(lo,hi):return cq.Solid.makeBox(*(h-l for l,h in zip(lo,hi)),tuple(lo))
    # A post and its shoe may already have been machined as one blank.
    # Use the original stock provenance, then isolate the actual table face.
    lineage={k:k for k in S if k.lower().endswith('_foot') or k=='SF_GB_SHOULDER'}
    if tag=='tube':
        lineage.update({f'Tube_R{i}_stand':f'Tube_R{i}_base_foot' for i in range(1,5)})
    path=out/(tag+'-blanks.json')
    if path.exists():
        for row in json.loads(path.read_text())['blanks']:
            for name in row['segments']:
                if name.lower().endswith('_foot'):
                    lineage[row['item']]=name
    from OCP.BRepBndLib import BRepBndLib
    from OCP.Bnd import Bnd_Box
    for k,original in lineage.items():
        p=S[k]
        gb=k=='SF_GB_SHOULDER'
        side=tag=='part'
        w=1 if side else 2
        uv=[0,2 if side else 1]
        datum={'part':810.,'seat':0.,'staged':0.,'tube':24.}[tag]
        faces=[f for f in p.Faces() if f.geomType()=='PLANE'
               and abs(f.Center().toTuple()[w]-datum)<1e-5
               and abs(f.normalAt().toTuple()[w])>.999999]
        if not faces:raise ValueError('missing mounting plane '+k)
        bounds=Bnd_Box()
        BRepBndLib.AddOptimal_s(max(faces,key=lambda f:f.Area()).wrapped,bounds,False,False)
        coords=bounds.Get()
        start,end=coords[:3],coords[3:]
        def cutbox(a,b,c,d,h0,h1):
            if side:return box([a,datum-h1,c],[b,datum-h0,d])
            return box([a,c,datum+h0],[b,d,datum+h1])
        x,y=[(start[i]+end[i])/2 for i in uv]
        # The S13 bay ends at X=1464. Centre the relief between the two
        # gauge dowels on supported stock, clear of the slot and M8 bores.
        if gb:x=1493.
        # Lower datum frame. The open window leaves the 3 mm separation
        # directly visible under the load block; bolt lands remain intact.
        frame=cutbox(start[0]-1,end[0]+1,start[uv[1]]-1,end[uv[1]]+1,-1,3)
        lower=one(p.intersect(frame).cut(cutbox(x-6,x+6,y-6,y+6,-1,4)))
        upper=one(p.cut(frame))
        inserts={}
        for i in uv:
            # Integrated datum lugs rise 4 mm above the base frame.
            def strip(a,b,z1=7):
                a+=start[i];b+=start[i]
                return cutbox(a,b,y-4,y+4,3,z1) if i==0 else cutbox(x-4,x+4,a,b,3,z1)
            lower=one(lower.fuse(strip(0,4)).clean())
            upper=one(upper.cut(strip(-1,7)))
            inserts[k+'_ADJ_'+'XYZ'[i]]=one(strip(4,7))
        if gb:
            # Original locating pins remain in the lower frame. Clear them
            # through the adjustable upper shoulder only.
            for a in (1478.,1508.):
                upper=one(upper.cut(cq.Solid.makeCylinder(4.5,16,(a,310.,2.99))))
        key=k+'_ADJ_BASE'
        S[k]=upper;S[key]=lower;S.update(inserts)
        measurement=Bnd_Box()
        BRepBndLib.AddOptimal_s(upper.wrapped,measurement,False,False)
        report['feet'].append(dict(foot=k,original=original,frame=key,shim=list(inserts),normal='XYZ'[w],
            centre=[x,y],gap_mm=abs(measurement.Get()[4 if side else 2]-datum),
            lateral_mm=[getattr(v.BoundingBox(),n[-1].lower()+'len') for n,v in inserts.items()]))
    def actuator(body,rod,base,direction,r,shaft,stroke,join,opening=0,piston=None,existing=None):
        # Distance t increases from the front mounting face toward the rear.
        # join specifies extension to the moving member at t <= 0.
        def at(t):return tuple(v+t*d for v,d in zip(base,direction))
        def cyl(a,b,radius):return cq.Solid.makeCylinder(radius,b-a,at(a),direction)
        a=11. if piston is None else piston
        bore=r-3.
        limit=a+7+stroke+5
        shell=cyl(0,limit+5,r) if existing is None else S[body]
        shell=shell.cut(cyl(-1,a+1,shaft+.15),cyl(a-5,limit,bore))
        ports=[]
        normal=(0.,1.,0.) if direction[0] else (1.,0.,0.)
        for t in (a-2.5,limit-2.5):
            ports.append(at(t))
            shell=shell.cut(cq.Solid.makeCylinder(1.25,r+1,at(t),normal))
        if opening:shell=shell.fuse(opening)
        S[body]=one(shell.clean())
        ram=cyl(join,a,shaft).fuse(cyl(a,a+7,bore-.05))
        S[rod]=one(ram.fuse(S[rod]).clean())
        report['cylinders'].append(dict(barrel=body,ram=rod,bore_mm=2*bore,rod_mm=2*shaft,
           retract_axis=direction,design_stroke_mm=stroke,port_axes=[ports,normal]))
    for k in list(S):
        b=S[k].BoundingBox()
        x,y,z=mid(b)
        if tag=='part' and k.endswith('_CLAMP_BODY'):
            pre=k[:-10]
            # Replace former screw head with a piston. Retain the stepped end.
            S[k]=one(S[k].cut(box([x-15,517,z-15],[x+15,523,z+15])))
            guide=pre+'GUIDE'
            actuator(guide,k,(x,524,z),(0,-1,0),16,5,50,1,opening=S[guide])
            S[pre+'NUT']=one(S[pre+'NUT'].cut(cq.Solid.makeCylinder(5.15,14,(x,547,z),(0,1,0))))
        if tag=='staged' and k.endswith('_screw'):
            S[k]=cq.Solid.makeCylinder(5,37,(x,y,250))
            key=k[:-5]
            S[key+'bar']=one(S[key+'bar'].cut(cq.Solid.makeCylinder(5.15,18,(x,y,270))))
            actuator(key+'lock',k,(x,y,287),(0,0,1),14,5,22,0)
        if tag=='tube' and k.endswith('_clamp_knob'):
            pre=k[:-4];ax='axial' in k
            # Locate from the two actual mating planes. Mesh bounds include
            # deflection and move both faces into their neighbours.
            from OCP.BRepBndLib import BRepBndLib
            from OCP.Bnd import Bnd_Box
            def exact(key):
                box=Bnd_Box()
                BRepBndLib.AddOptimal_s(S[pre+key].wrapped,box,False,False)
                return box.Get()
            post=exact('post')
            stem=exact('stem' if ax else 'screw')
            offset=post[4] if ax else post[0]
            face=stem[4] if ax else stem[0]
            x,y,z=[(a+b)/2 for a,b in zip(stem[:3],stem[3:])]
            # Use the old knob ID for the piston in the retract group.
            S[k]=cq.Solid.makeCylinder(6 if ax else 5,1,(x,face,z) if ax else (face-1,y,z),(0,1,0) if ax else (1,0,0))
            actuator(pre+('nut' if ax else 'lock'),k,
                (x,offset,z) if ax else (offset,y,z),(0,1,0) if ax else (-1,0,0),
                14,6 if ax else 5,14,abs(face-offset),piston=18)
        if (tag=='seat' and k.endswith('_BARREL')) or (tag=='tube' and k.endswith('_actuator')):
            seat=tag=='seat'
            pre=k.rsplit('_',1)[0]+'_'
            shaft=11 if seat else 10
            gland=pre+('GLAND' if seat else 'gland')
            S[gland]=one(S[gland].cut(cq.Solid.makeCylinder(shaft+.15,18,(x,y,b.zmax-1))))
            ram=pre+'AIR_PISTON'
            end=230 if seat else 196
            S[ram]=cq.Solid.makeCylinder(shaft,end-b.zmax,(x,y,b.zmax))
            # Pull-down cylinders: lift the arm by extending the rod.
            actuator(k,ram,(x,y,b.zmax),(0,0,-1),22 if seat else 20,shaft,10,0,
                     piston=58 if seat else 43,existing=True)
            report['cylinders'][-1].update(lift_by_extension=True,linked_output=pre+('ROD' if seat else 'spindle'))
        if tag=='tube' and k.endswith('_diag_housing'):
            report['cylinders'].append(dict(barrel=k,ram=k[:-7]+'rod',inherited_diagonal=True))
    (out/(tag+'-clamp23.json')).write_text(json.dumps(report,indent=2))
    return report
