"""AirTAC TACQ non-magnetic double acting guided candidate screening only.
No purchase release. Dimensions in mm. Do not substitute a proxy for OEM CAD.
"""
import json
from pathlib import Path

CATALOG = "https://eu-de.airtac.com/upload/JIS-F%C3%BChrungszylinder-TACQ-Serie-202403120522380066.PDF"
# AirTAC EU TACQ p.3, table symbols in original order as indicated here.
# A (up to 50), A (75+), B, BA, D, KB, ZA, port P. K is common to these rows.
ROWS = {25:(35.5,None,41,None,12,28,40,'M5x0.8'),
        32:(40,50,45,49.5,16,34,43,'1/8'),
        40:(46.5,56.5,53,57,16,40,51,'1/8')}
STROKES = (5,10,15,20,25,30,35,40,45,50,75,100)


def audit(cq,tag,solids,out,report23):
    rows=[]
    boxes={k:s.BoundingBox() for k,s in solids.items()}
    for old in report23['cylinders']:
        name=old['barrel']
        row=dict(source=old,unresolved=True)
        rows.append(row)
        if old.get('inherited_diagonal'):
            row.update(reason='Inherited diagonal mechanism lacks explicit pneumatic specifications')
            continue
        required=old['design_stroke_mm']
        select=next(((b,t) for b in sorted(ROWS) if b>=old['bore_mm']
                     for t in STROKES if t>=required and t<=(30 if b==25 else 100)),None)
        if select is None:
            row.update(reason='No candidate in screened rows')
            continue
        bore,stroke=select
        short,long,B,BA,D,KB,ZA,P=ROWS[bore]
        A=short if stroke<=50 else long
        direction=old['retract_axis']
        axis=next(i for i,d in enumerate(direction) if d)
        sign=direction[axis]
        assert abs(sign)==1 and sum(map(abs,direction))==1
        # Invert clamp23.actuator port construction:
        # t1 = piston-2.5, t2 = piston+7+stroke+5-2.5.
        p1,p2=old['port_axes'][0]
        assert abs((p2[axis]-p1[axis])*sign-required-12)<1e-6
        piston=18 if tag=='tube' and not old.get('lift_by_extension') else (
            (58 if tag=='seat' else 43) if old.get('lift_by_extension') else 11)
        base=[x-(piston-2.5)*d for x,d in zip(p1,direction)]
        dims=[max(B,BA or B)]*3
        dims[axis]=A+stroke
        lo=[x-w/2 for x,w in zip(base,dims)]
        lo[axis]=base[axis]+min(0,sign*dims[axis])
        hi=[x+w for x,w in zip(lo,dims)]
        probe=cq.Solid.makeBox(*dims,tuple(lo))
        hits={}
        ends=[]
        for i,d in enumerate('xyz'):
            ends.append([getattr(boxes[name],d+'min'),getattr(boxes[name],d+'max')])
        for key,b in boxes.items():
            if key in (name,old['ram']):
                continue
            if any(getattr(b,d+'min')>=hi[i] or getattr(b,d+'max')<=lo[i]
                   for i,d in enumerate('xyz')):
                continue
            try:
                vol=sum(abs(s.Volume()) for s in probe.intersect(solids[key]).Solids())
                if vol>1e-5:
                    hits[key]=round(vol,6)
            except Exception as exc:
                hits[key]='unresolved '+type(exc).__name__
        row.update(candidate=f'TACQ{bore}x{stroke}',bore_mm=bore,stroke_mm=stroke,
                   catalog=dict(A=A,B=B,BA=BA,D=D,KB=KB,ZA=ZA,P=P,
                                K='M6x1.0 through 5.2',J=9,JA=5.5),
                   bore_delta_mm=bore-old['bore_mm'],stroke_surplus_mm=stroke-required,
                   rod_delta_if_D_is_rod_mm=D-old['rod_mm'],
                   original_body_with_mount_bounds_mm=ends,front_assumption_mm=base,
                   trial_box_mm=[lo,hi],box_overlap_mm3=hits,
                   exceeds_existing_bounds_mm=[[max(0,a-l),max(0,h-b)]
                                               for (a,b),l,h in zip(ends,lo,hi)])
    result=dict(tag=tag,manufacturer='AirTAC',source=CATALOG,pages=[1,3],
                configuration='TACQ no magnet, standard stroke, closest bore and stroke at least nominal',
                limits=['Nominal front plane assumed unchanged. Trial rectangular space uses max(B,BA) square by A+stroke.',
                        'Check D against OEM rod drawing. Verify KB hole pattern, threads and front guide plate. No adapter assumed.',
                        'Envelope overlap flags possible redesign, not confirmed solid interference. No clearance certification.',
                        'Existing barrel/ram excluded. Fittings, tubing, guide extension, robot and workpiece outside this static check.',
                        'Check excess travel, coupling, pressure, clamp force and retention separately before selection.'],
                cylinders=rows,production=False)
    (Path(out)/(tag+'-airtac24.json')).write_text(json.dumps(result,indent=2))
    return result
