"""Independent read-back checks for single-datum production drawing review."""
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

from ezdxf import bbox
from shapely.geometry import box
from shapely.strtree import STRtree

LAYER = 'W06_BASELINE'
EPS = 0.005


def _pt(p):
    return tuple(round(float(x), 5) for x in p)


def _dim(e):
    d = e.dxf
    fields = ('defpoint', 'defpoint2', 'defpoint3', 'defpoint4', 'defpoint5')
    refs = tuple((k, _pt(d.get(k))) for k in fields if d.hasattr(k))
    return (e.dimtype, refs, round(float(d.get('angle', 0)) % 360, 5),
            str(d.get('text', '')).strip() or '<>')


def _geom(e):
    t, d = e.dxftype(), e.dxf
    if t == 'DIMENSION':
        return _dim(e)
    if t == 'LINE':
        return _pt(d.start), _pt(d.end)
    if t in ('CIRCLE', 'ARC'):
        return (_pt(d.center), round(d.radius, 5), _pt(d.extrusion),
                tuple(round(d.get(k, 0) % 360, 5) for k in ('start_angle','end_angle')) if t=='ARC' else ())
    if t == 'ELLIPSE':
        return _pt(d.center), _pt(d.major_axis), _pt((d.ratio,d.start_param,d.end_param))
    if t == 'LWPOLYLINE':
        return e.closed, tuple(map(_pt, e.get_points('xyseb'))), round(d.elevation, 5)
    if t == 'POLYLINE':
        return e.is_closed, tuple((_pt(v.dxf.location), round(v.dxf.bulge,5)) for v in e.vertices)
    if t == 'SPLINE':
        return (d.degree, tuple(map(_pt,e.control_points)),tuple(map(_pt,e.fit_points)),
                _pt(e.knots), _pt(e.weights))
    if t == 'INSERT':
        return (d.name,_pt(d.insert),_pt((d.rotation,d.xscale,d.yscale,d.zscale)),
                tuple((a.dxf.tag, a.dxf.text) for a in e.attribs))
    if t == 'POINT':
        return _pt(d.location)
    if t in ('TEXT','MTEXT','ATTDEF'):
        return _pt(d.insert), e.plain_text()
    if t == 'LEADER':
        return tuple(map(_pt,e.vertices))
    return None


def _snapshot(doc):
    counts, unsupported, errors = Counter(), Counter(), []
    for e in doc.modelspace():
        if e.dxf.layer == LAYER:
            continue
        try:
            sig = _geom(e)
            if sig is None:
                unsupported[e.dxftype()] += 1
            else:
                counts[(e.dxftype(),e.dxf.layer,sig)] += 1
        except Exception as err:
            errors.append([e.dxf.handle,e.dxftype(),type(err).__name__])
    return counts, unsupported, errors


def _changes(a,b):
    def delta(counter):
        return dict(count=sum(counter.values()),types=Counter(k[0] for k in counter.elements()),
                    examples=[str(k)[:190] for k in list(counter)[:10]])
    return dict(missing=delta(a-b),extra=delta(b-a))


def _facts(e):
    d, t = e.dxf, e.dimtype
    if t in (0,1):
        a,b = d.defpoint2,d.defpoint3
        axis = int(abs(a.y-b.y)>abs(a.x-b.x))
        if t == 0:
            angle = math.radians(d.get('angle',0))
            axis = int(abs(math.sin(angle)) > abs(math.cos(angle)))
            if min(abs(math.cos(angle)),abs(math.sin(angle))) > 1e-6:
                return None
        elif min(abs(a.y-b.y),abs(a.x-b.x))>EPS:
            return None
        return axis, min(a[axis],b[axis]), max(a[axis],b[axis]), a,b
    if t in (3,4):
        a,b = d.defpoint,d.defpoint4
        center = (a+b)*.5 if t==3 else a
        text=str(d.get('text','')).strip()
        token=re.fullmatch(r'([1-9][0-9]*)\s*[xX×]\s*<>',text)
        quantity=int(token.group(1)) if token else (1 if text in ('','<>') else None)
        return t,center,(a-b).magnitude/(2 if t==3 else 1),quantity
    return None


def _check_group(group, dim_index, cache, right):
    extent = bbox.extents(group, cache=cache)
    if not extent.has_data:
        return {'error':'empty projection'}
    lo,hi = extent.extmin,extent.extmax
    datum=(hi.x if right else lo.x,lo.y)
    def inside(p):
        return all(lo[j]-EPS<=p[j]<=hi[j]+EPS for j in (0,1))
    coords = [set([lo[i],hi[i]]) for i in (0,1)]
    centers, circles, unresolved, external = [], [], [], []
    for e in group:
        t,d = e.dxftype(),e.dxf
        pts = []
        if t=='LINE':
            pts=[d.start,d.end]
        elif t in ('ARC','CIRCLE'):
            c=e.ocs().to_wcs(d.center)
            centers.append((d.handle,c))
            circles.append((d.handle,c,d.radius,3 if t=='CIRCLE' else 4))
            pts=[c]
            if t=='ARC':
                pts.extend((e.start_point,e.end_point))
        elif t=='ELLIPSE':
            curve=e.construction_tool()
            pts=[curve.center,curve.start_point,curve.end_point]
            pts.extend(curve.center+axis*sign for axis in (curve.major_axis,curve.minor_axis)
                       for sign in (-1.,1.))
            centers.append((d.handle,curve.center))
        elif t in ('POLYLINE','LWPOLYLINE'):
            pts=list(e.points_in_wcs() if t=='POLYLINE' else e.vertices_in_wcs())
            if e.has_arc:
                unresolved.append([d.handle,'bulge_radius'])
        else:
            unresolved.append([d.handle,t])
        for p in pts:
            if not inside(p):
                external.append(p)
            for i in (0,1):
                coords[i].add(p[i])
    # External centres/poles can have a negative ordinate. Only accept
    # actual source witnesses there, not an expanded rectangular search.
    def witness(p):
        return inside(p) or any(math.hypot(q.x-p.x,q.y-p.y)<=1e-5 for q in external)
    refs=[[],[]]
    radius=[]
    for h,f in dim_index:
        i=f[0]
        if i in (0,1):
            if witness(f[3]) and witness(f[4]):
                a,b=f[1:3]
                if abs(b-datum[i])<abs(a-datum[i]):a,b=b,a
                refs[i].append((h,a,b))
        elif witness(f[1]):
            radius.append((h,*f))
    def covered(i,value):
        return abs(value-datum[i])<=EPS or any(abs(v-datum[i])<=EPS and abs(w-value)<=EPS for _,v,w in refs[i])
    missing={name:sorted(set(round(v,4) for v in coords[i] if not covered(i,v))) for i,name in enumerate('XY')}
    wrong=[h for i in (0,1) for h,v,w in refs[i] if abs(v-datum[i])>EPS]
    holes=[dict(handle=h,axes=[name for i,name in enumerate('XY') if not covered(i,c[i])])
           for h,c in centers if not all(covered(i,c[i]) for i in (0,1))]
    # Only an exact count for a single same-kind, same-radius set in this
    # projection can cover unlabelled peers. Datum coordinates remain individual.
    proven=set()
    grouped=[]
    uncertain=[]
    for dim,k,p,u,qty in radius:
        # The renderer groups by the original radius rounded to 6 decimals.
        # Do not pool different radii inside the much larger baseline EPS:
        # concentric fragments can have different dimension groups.
        nearby=[(h,c,r) for h,c,r,t in circles if t==k and abs(r-u)<=EPS and (c-p).magnitude<=EPS]
        if not nearby:continue
        bucket=round(u,6)
        peers=[(h,c,r) for h,c,r,t in circles if t==k and round(r,6)==bucket]
        anchors=[h for h,c,r in peers if math.hypot(c.x-p.x,c.y-p.y)<=1e-5 and abs(c.z-p.z)<=0.0001]
        for h,c,r in peers:
            if h in anchors and abs(c.z-p.z)>1e-5:
                grouped.append(dict(projected_anchor=h,z_offset_mm=c.z-p.z,dimension=dim))
        if not anchors:
            uncertain.append(dict(dimension=dim,quantity=qty,radius=u,reason='no_exact_radius_and_center_anchor'))
            continue
        unique_centers={(round(c.x,5),round(c.y,5)) for _,c,_ in peers}
        if qty and qty==len(unique_centers):
            ids=[h for h,c,r in peers]
            proven.update(ids)
            grouped.append(dict(dimension=dim,kind=k,quantity=qty,members=ids))
        else:
            uncertain.append(dict(dimension=dim,quantity=qty,matching_features=len(peers),anchors=anchors))
    absent=[dict(handle=h,center=_pt(c),radius=r,kind=t)
            for h,c,r,t in circles if h not in proven]
    return dict(datum_xy=datum,missing=missing,missing_center=holes,missing_radius_or_diameter=absent,
                other_datum=wrong,manual_review=unresolved,
                grouped_dimensions=grouped,unverified_counts=uncertain,
                unresolved=bool(any(missing.values()) or holes or absent or wrong or unresolved or uncertain))


def _texts(doc):
    extents, ids, unreadable = [], [], []
    for e in doc.modelspace():
        t=e.dxftype()
        if t not in ('TEXT','MTEXT','DIMENSION'):continue
        new=e.dxf.layer==LAYER
        try:
            text = [p for p in e.virtual_entities() if p.dxftype() in ('TEXT','MTEXT')] if t=='DIMENSION' else [e]
            bb=bbox.extents(text)
            if not bb.has_data:
                if new:unreadable.append(e.dxf.handle)
                continue
            extents.append(box(bb.extmin.x,bb.extmin.y,bb.extmax.x,bb.extmax.y))
            ids.append((e.dxf.handle,new))
        except Exception:
            if new:unreadable.append(e.dxf.handle)
    overlaps=[]
    if extents:
        tree=STRtree(extents)
        for i,(h,new) in enumerate(ids):
            if not new:continue
            for j in tree.query(extents[i]):
                if j==i or (ids[j][1] and j<i):continue
                area=extents[i].intersection(extents[j]).area
                if area>1e-5:overlaps.append([h,ids[j][0],round(area,5)])
    return overlaps,unreadable


def check(doc,opened,out,views,original=None):
    src,unknown0,err0=_snapshot(doc if original is None else original)
    dst,unknown1,err1=_snapshot(opened)
    changes=_changes(src,dst)
    refs=[]
    invalid=[]
    counters=[]
    for stage,model in [('before',doc),('after',opened)]:
        dims=Counter()
        for e in model.modelspace().query('DIMENSION'):
            if e.dxf.layer!=LAYER:continue
            try:
                f=_facts(e)
                dims[('DIMENSION',LAYER,_dim(e))]+=1
                if f is None or abs(float(e.get_measurement()))<1e-8:
                    invalid.append([stage,e.dxf.handle,'unsupported or zero'])
                elif stage=='after':
                    refs.append((e.dxf.handle,f))
            except Exception as exc:
                invalid.append([stage,e.dxf.handle,type(exc).__name__])
        counters.append(dims)
    dims_delta=_changes(*counters)
    overlaps,unreadable=_texts(opened)
    display_errors=[]
    displayed=0
    for e in opened.modelspace().query('DIMENSION[layer=="W06_BASELINE"]'):
        label='';value=None
        try:
            value=abs(float(e.get_measurement()))
            words=[a.plain_text() for a in e.virtual_entities() if a.dxftype() in ('TEXT','MTEXT')]
            label=''.join(words).strip().replace('%%c','Ø').replace('%%C','Ø')
            number=float(re.findall(r'\d*\.?\d+',label.replace(',','.'))[-1])
            displayed+=1
            if len(words)==1 and number>0 and abs(number-value)<=.000501:continue
        except Exception:pass
        display_errors.append([e.dxf.handle,label,value])
    cache=bbox.Cache()
    rows=[]
    import datum06
    for view in views:
        right=datum06.right_views(view)
        for i,g in enumerate(view['groups']):
            try:
                r=_check_group(list(g),refs,cache,i in right)
            except Exception as exc:
                r=dict(error=type(exc).__name__)
            rows.append(dict(sheet=str(view['id']),projection=i,**r))
    summary=dict(original_supplied=original is not None,geometry_signature_equal=src==dst and not(err0 or err1 or unknown0 or unknown1),
                 dimensions_before=sum(counters[0].values()),dimensions_after=sum(counters[1].values()),
                 dimension_signature_equal=bool(counters[0]) and counters[0]==counters[1] and not invalid,
                 suspect_text_pairs=len(overlaps),unreadable_text=len(unreadable),
                 projections=len(rows),unresolved_projections=sum(bool(r.get('unresolved') or r.get('error')) for r in rows))
    summary.update(displayed_labels=displayed,display_errors=len(display_errors))
    result=dict(release=False,summary=summary,display_errors=display_errors,geometry_changes=changes,unsupported=[unknown0,unknown1],
                geometry_errors=err0+err1,dimension_changes=dims_delta,invalid_dimensions=invalid,
                text_overlaps=overlaps,unreadable=unreadable,projections=rows,
                scope='Modelspace only. First-angle front/bottom left origin, right-side projection right origin. Text extents approximate. Verify manufacturing tolerances separately.')
    (Path(out)/'check06.json').write_text(json.dumps(result,ensure_ascii=False,indent=2,default=str),encoding='utf8')
    return result
