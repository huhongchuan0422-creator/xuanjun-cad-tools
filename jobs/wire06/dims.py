"""Direct projected dimensions. Source entities and styles are left intact."""
import math
import json
import re
import datum06
from collections import Counter, defaultdict
from pathlib import Path
from ezdxf import bbox
from ezdxf.math import Vec2


LAYER = "W06_BASELINE"


def _hit(a,b,g=0.):
    return all(a[i]<b[i+2]+g and b[i]<a[i+2]+g for i in (0,1))


def _inside(r,b):
    return all(r[i]<=b[i] and b[i+2]<=r[i+2] for i in (0,1))


def _bounds(entities):
    b=bbox.extents(entities)
    if not b.has_data:return None
    return b.extmin.x,b.extmin.y,b.extmax.x,b.extmax.y


def _text_box(e):
    # Rendered middle-centre label estimate from the linear-plate adapter.
    a=e.dxf
    p=Vec2(a.insert)
    if e.dxftype()=='TEXT' and a.hasattr('align_point'):p=Vec2(a.align_point)
    h=a.char_height if e.dxftype()=='MTEXT' else a.height
    text=e.plain_text().replace('%%c','Ø').replace('%%C','Ø')
    w=max(h,h*sum(.35 if c in ('.',',') else .94 if c in ('Ø','⌀','Φ','∅') else .74 for c in text))
    deg=e.get_rotation() if e.dxftype()=='MTEXT' else a.rotation
    c=abs(math.cos(math.radians(deg)));s=abs(math.sin(math.radians(deg)))
    u,v=(w*c+h*s)/2,(h*c+w*s)/2
    rect=[p.x-u,p.y-v,p.x+u,p.y+v]
    # Include the actual DXF font metrics and the line-height allowance
    # used by the independent checker, including rotated extension labels.
    real=_bounds([e])
    if real:
        rect=[min(x,y) if i<2 else max(x,y) for i,(x,y) in enumerate(zip(real,rect))]
    return rect,text


def _features(group):
    points=[]
    radial=defaultdict(list)
    unresolved=[]
    ellipses=[]
    def xy(v):return float(v[0]),float(v[1])
    def collect(e):
        typ=e.dxftype()
        d=e.dxf
        if typ=='LINE':points.extend((xy(d.start),xy(d.end)))
        elif typ in ('ARC','CIRCLE'):
            center=xy(e.ocs().to_wcs(d.center))
            points.append(center)
            if typ=='ARC':points.extend([xy(e.start_point),xy(e.end_point)])
            if d.radius>0:
                radial[typ,round(d.radius,6)].append((center,e))
        elif typ in ('LWPOLYLINE','POLYLINE','INSERT'):
            for part in e.virtual_entities():collect(part)
        elif typ in ('ELLIPSE','SPLINE'):
            p=e.construction_tool()
            if typ=='ELLIPSE':
                # A clipped elliptical arc still uses its parent ellipse's
                # true projected axes. Do not replace it with a circular arc.
                poles=[xy(p.center+v*sign) for v in (p.major_axis,p.minor_axis)
                       for sign in (-1.,1.)]
                pts=[xy(p.center),*poles,xy(p.start_point),xy(p.end_point)]
                points.extend(pts)
                ellipses.append(dict(handle=d.handle,center=pts[0],poles=poles,
                    endpoints=pts[-2:],major=2*p.major_axis.magnitude,
                    minor=2*p.minor_axis.magnitude,
                    angle_deg=math.degrees(math.atan2(p.major_axis.y,p.major_axis.x))))
            else:
                points.extend([xy(p.point(0)),xy(p.point(p.max_t))])
                unresolved.append([typ,d.get('handle'),'profile requires engineering definition'])
    for e in group:
        try:collect(e)
        except Exception as exc:unresolved.append([e.dxftype(),e.dxf.handle,type(exc).__name__])
    return points,radial,unresolved,ellipses


def annotate(doc,views,out):
    m=doc.modelspace()
    if LAYER not in doc.layers:doc.layers.add(LAYER,color=2)
    # In ezdxf 1.4.3 format_text calls xround(value, dimrnd) even when
    # dimrnd is 0.0. xround treats 0.0 as integer rounding, before DIMDEC.
    # Use a positive 1-micron step on both the table and entity overrides.
    numeric=dict(dimlfac=1.,dimscale=1.,dimlunit=2,dimdec=3,dimrnd=.001,
                 dimzin=8,dimdsep=46,dimalt=0,dimtol=0,dimlim=0,dimpost='')
    style='W06_BASE_MM3'
    suffix=0
    while style in doc.dimstyles:
        suffix+=1
        style=f'W06_BASE_MM3_{suffix}'
    doc.dimstyles.new(style,dxfattribs=dict(numeric))
    records=[];issues=[];projected=[];labels=[];notes=[]
    existing=[]
    for e in m.query("TEXT MTEXT DIMENSION"):
        try:
            b=_bounds([e])
            if b:existing.append(b)
        except Exception:issues.append(dict(source=e.dxf.handle,reason='original_extent_unavailable'))
    for sheet in views:
        key=sheet['id'];r=tuple(sheet['rect'])
        right_views=set(datum06.right_views(sheet))
        groups=[list(g) for g in sheet['groups']]
        boxes=[_bounds(g) for g in groups]
        features=[_features(g) for g in groups]
        density=max((len(set(round(p[i],5) for p in pts)) for pts,_,_,_ in features for i in (0,1)),default=0)
        h=min(2.5,max(1.6,min(r[2]-r[0],r[3]-r[1])/130.))
        if density>=40:h=1.65
        pitch=2.15*h
        occupied=[b for b in existing if _hit(b,r)]+[b for b in boxes if b]
        occupied.extend(b for b in labels if _hit(b,r))
        ov=dict(numeric,dimtxt=h,dimexo=.32*h,dimexe=.5*h,dimgap=.26*h,
                dimasz=.72*h,dimtad=1,dimtih=0,dimtoh=0)
        attr=dict(layer=LAYER)
        count=0
        for idx,(group,b) in enumerate(zip(groups,boxes)):
            context=dict(id=key,view=idx)
            if not b:
                issues.append(dict(**context,reason='empty_projection'))
                continue
            pts,radial,missing,ellipses=features[idx]
            datum=(b[2] if idx in right_views else b[0], b[1])
            projected.append(dict(**context,datum=datum,extent=b,entities=len(group),ellipses=ellipses,
                                  x_direction=-1 if idx in right_views else 1))
            if missing:issues.append(dict(**context,reason='profile_definition',details=missing))
            def draw(kind,value,options,details):
                nonlocal count
                errors=[]
                for factory in options:
                    o=None
                    try:
                        o=factory()
                        o.render()
                        d=o.dimension
                        block=d.get_geometry_block()
                        txt=list(block.query('MTEXT TEXT'))
                        if len(txt)!=1:raise ValueError('label count')
                        rect,text=_text_box(txt[0])
                        # Verify the visible block itself. A correct geometric
                        # measurement cannot rule out a rounded display label.
                        digits=re.findall(r'\d+(?:[.,]\d+)?',text)
                        shown=float(digits[-1].replace(',','.')) if digits else None
                        measured=abs(float(d.get_measurement()))
                        if shown is None or shown<=0 or abs(shown-measured)>.00050001:
                            raise ValueError(f'bad display {text!r} for {measured:.8f}')
                        if not _inside(r,rect):errors.append('outside')
                        elif any(_hit(rect,e,h*.12) for e in occupied):errors.append('overlap')
                        elif abs(abs(float(d.get_measurement()))-value)>.001:errors.append('measurement')
                        else:
                            rec=dict(**context,kind=kind,value=value,handle=d.dxf.handle,
                                     label=text,display_mm=shown,measured_mm=measured,box=rect,**details)
                            if kind=='linear':
                                rec.update(witness1=list(d.dxf.defpoint2)[:2],
                                           witness2=list(d.dxf.defpoint3)[:2],
                                           lane=float(d.dxf.defpoint[1-details['axis']]))
                            records.append(rec)
                            labels.append(rect);occupied.append(rect);count+=1
                            return True
                    except Exception as exc:
                        errors.append(type(exc).__name__+':'+str(exc)[:100])
                    if o is not None:
                        d=o.dimension
                        name=d.dxf.get('geometry')
                        m.delete_entity(d)
                        if name and name.startswith('*D') and name in doc.blocks:
                            doc.blocks.delete_block(name,safe=False)
                issues.append(dict(**context,kind=kind,value=value,reason='unplaced',
                                   attempts=dict(Counter(errors)),**details))
                return False

            for axis in (0,1):
                cross=1-axis
                def pair(u,v):return (u,v) if not axis else (v,u)
                # In first-angle projections, the right-hand view projects
                # depth towards the left from the shared lower plan datum.
                lo=datum[axis]
                hi=b[axis] if axis==0 and idx in right_views else b[axis+2]
                # Datum coordinates are fixed. Only the witness position on
                # the datum edge changes when a label is moved across the view.
                coords=defaultdict(list)
                for p in pts:
                    coords[round(p[axis],5)].append(p)
                # Arc centres and ellipse poles may be outside the material.
                # Keep the material datum; start every measurement there.
                # Cluster only coincident projected coordinates (strictly
                # under .005 mm). Keep a real witness as representative,
                # preserving both datum and far limit. No chained merges.
                buckets=defaultdict(list)
                for u in sorted(coords,key=lambda u:abs(u-hi)):
                    if abs(u-lo)<.00499:continue
                    if abs(u-hi)<.00499:
                        buckets[hi].append(u)
                    elif buckets and abs(u-next(reversed(buckets)))<.00499:
                        buckets[next(reversed(buckets))].append(u)
                    else:
                        buckets[u].append(u)
                if abs(hi-lo)>=.00499 and hi not in buckets:buckets[hi].append(hi)
                levels=sorted(buckets,key=lambda u:abs(u-lo))
                # Reserve two distinct lanes for the two limits of each
                # projection. For dense profiles stagger text across columns.
                step=min(pitch,(r[cross+2]-r[cross]-b[cross+2]+b[cross]-6*h)/(len(levels)+4))
                step=max(.96*h,step)
                lanes=[]
                for sign in (-1,1):
                    edge=b[cross if sign==-1 else cross+2]
                    end=r[cross if sign==-1 else cross+2]
                    for j in range(int(abs(end-edge)/step)):
                        base=edge+sign*(j+1)*step
                        if base<r[cross]+h or base>r[cross+2]-h:continue
                        lanes.append((sign,edge,base))
                for u in levels:
                    def choices():
                        order=sorted(lanes,key=lambda a:abs(a[2]-a[1]))
                        def make(p,q,base,location=None):
                            obj=m.add_linear_dim(base=pair(lo,base),p1=p,p2=q,angle=90*axis,
                                                 dimstyle=style,override=dict(ov),dxfattribs=attr.copy())
                            if location is not None:
                                obj.set_location(location,leader=True,relative=False)
                            return obj
                        for lane in order:
                            sign,edge,base=lane
                            p=min(coords.get(round(lo,5),[pair(lo,edge)]),key=lambda p:abs(p[cross]-edge))
                            q=min(coords.get(round(u,5),[pair(u,edge)]),key=lambda p:abs(p[cross]-edge))
                            yield lambda:make(p,q,base)
                        # A dimension whose midpoint falls inside a neighbouring
                        # projection gets a leader. Move the label, never its
                        # datum or measured witness. Screen possible positions
                        # before asking ezdxf to generate the anonymous block.
                        length=h*(len(f"{abs(u-lo):.3f}")*.85+1.1)
                        for sign,edge,base in order:
                            p=min(coords.get(round(lo,5),[pair(lo,edge)]),key=lambda p:abs(p[cross]-edge))
                            q=min(coords.get(round(u,5),[pair(u,edge)]),key=lambda p:abs(p[cross]-edge))
                            for n in range(12):
                                direction=1 if u>=lo else -1
                                for center in (u+direction*(n+.72)*length,lo-direction*(n+.72)*length):
                                    tx,ty=pair(center,base+sign*h*.9)
                                    dx,dy=pair(length*.5,h*.65)
                                    test=(tx-dx,ty-dy,tx+dx,ty+dy)
                                    if _inside(r,test) and not any(_hit(test,z,h*.23) for z in occupied):
                                        yield lambda:make(p,q,base,(tx,ty))
                    if draw('linear',abs(u-lo),choices(),dict(axis=axis,datum=lo,target=u,
                            represented=buckets[u])):
                        base=doc.entitydb[records[-1]['handle']].dxf.defpoint[cross]
                        lanes[:]=[a for a in lanes if abs(a[2]-base)>.01]
            for (typ,radius),entries in radial.items():
                centres=defaultdict(list)
                for c,e in entries:
                    centres[tuple(round(x,5) for x in c)].append(e.dxf.handle)
                qty=len(centres)
                if typ=='ARC':
                    # Anchor a grouped callout on the longest visible segment.
                    entries.sort(key=lambda item:(item[1].dxf.end_angle-item[1].dxf.start_angle)%360,
                                 reverse=True)
                def choices():
                    for center,e in entries:
                        if typ=='ARC':
                            start=e.dxf.start_angle
                            span=(e.dxf.end_angle-start)%360.
                            angles=[start+span*v for v in (.5,.25,.75,.1,.9)]
                            if e.dxf.extrusion.z<0:angles=[180-a for a in angles]
                        else:angles=[45,135,225,315,30,150,210,330,60,120,240,300]
                        for a in angles:
                            dx,dy=math.cos(math.radians(a)),math.sin(math.radians(a))
                            edge=min(((b[i+2] if d>0 else b[i])-center[i])/d
                                     for i,d in enumerate((dx,dy)) if abs(d)>1.e-8)
                            for lane in range(1,8):
                                length=max(radius,edge)+pitch*lane
                                loc=center[0]+dx*length,center[1]+dy*length
                                if not _inside(r,(*loc,*loc)):break
                                if any(_hit((*loc,*loc),z,h*.3) for z in occupied):continue
                                factory=m.add_diameter_dim if typ=='CIRCLE' else m.add_radius_dim
                                yield lambda:factory(center=center,radius=radius,location=loc,
                                    text=('%dx<>'%qty if qty>1 else '<>'),
                                    dimstyle=style,override=dict(ov,dimtoh=1,dimtad=0,dimtmove=1,dimtofl=0,dimcen=0.),
                                    dxfattribs=attr.copy())
                draw('diameter' if typ=='CIRCLE' else 'radius',radius*(2 if typ=='CIRCLE' else 1),
                     choices(),dict(centers=list(centres),radius=radius,member_groups=list(centres.values()),
                                    quantity=qty,members=[e.dxf.handle for c,e in entries]))
        def callout(text,point,idx,leader=True):
            th=max(h,2.)
            width=th*(len(text)*.97+2)
            choices=[]
            for row in range(2,int((r[3]-r[1])/(2*th))):
                for col in range(2,int((r[2]-r[0]-width)/(2*th))):
                    x,y=r[0]+col*2*th,r[3]-row*2*th
                    box=(x-th,y-th,x+width,y+th*1.6)
                    if any(_hit(box,e,.3*th) for e in occupied):continue
                    choices.append((math.hypot(x-point[0],y-point[1]),x,y,box))
            if not choices:
                issues.append(dict(id=key,view=idx,reason='unplaced_annotation',text=text))
                return
            _,x,y,box=min(choices)
            e=m.add_text(text,dxfattribs=dict(layer=LAYER,height=th,insert=(x,y),color=4))
            if leader:m.add_leader([point,(x-2*th,y+.4*th),(x-.4*th,y+.4*th)],dimstyle=style,dxfattribs=dict(layer=LAYER,color=4))
            notes.append(dict(id=key,view=idx,handle=e.dxf.handle,text=text))
            occupied.append(box)
        seen=set()
        for idx,(_,_,_,ellipses) in enumerate(features):
            for e in ellipses:
                if e['minor']<.01*e['major']:continue
                sig=(idx,*(round(t,3) for t in e['center']),round(e['major'],3),round(e['minor'],3))
                if sig in seen:continue
                seen.add(sig)
                a,b=sig[-2:]
                label='ELL %.3f x %.3f'%(a,b)
                if a!=b:label+=' / %.3f deg'%(e['angle_deg']%180)
                callout(label,e['endpoints'][0],idx)
        if key.startswith('BJ-01_'):
            callout('BJ-01  H 32.507 / 32.500 mm  (SOURCE VIEWS)',(r[0]+20,r[3]-12),0,False)
        if not count:issues.append(dict(id=key,reason='no_dimensions_added'))
    overlaps=[[a['handle'],b['handle']] for i,a in enumerate(records) for b in records[:i]
              if _hit(a['box'],b['box'])]
    report=dict(layer=LAYER,style=style,precision_mm=.001,release=False,records=records,issues=issues,projections=projected,notes=notes,
                overlaps=overlaps,count=len(records),types=dict(Counter(x['kind'] for x in records)),
                method='First-angle baseline from left/bottom except depth X from right on linked side views. One count per projected centre and radius. Check visibility, machining tolerances and unplaced features before manufacture.')
    (Path(out)/'dims.json').write_text(json.dumps(report,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
    return report
