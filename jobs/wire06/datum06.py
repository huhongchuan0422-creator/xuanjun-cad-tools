"""Orthographic consistency audit. Neither stock nor functional datums are inferred."""
import math
from itertools import permutations
from collections import Counter
from ezdxf import bbox


EPS = .005  # drawing-coordinate comparison only, not a manufacturing tolerance


def _bounds(group, cache):
    b = bbox.extents(group, cache=cache)
    if not b.has_data:
        raise ValueError('empty projection')
    rect = [float(b.extmin.x), float(b.extmin.y), float(b.extmax.x), float(b.extmax.y)]
    if not all(map(math.isfinite,rect)) or min(rect[2]-rect[0],rect[3]-rect[1]) <= 0:
        raise ValueError('invalid projection extent')
    return rect


def _linear(doc):
    if doc is None:
        return []
    dims=[]
    for e in doc.modelspace().query('DIMENSION[layer=="W06_BASELINE"]'):
        if e.dimtype not in (0,1):
            continue
        a,b=e.dxf.defpoint2,e.dxf.defpoint3
        if e.dimtype==0:
            ang=math.radians(e.dxf.get('angle',0))
            if min(abs(math.sin(ang)),abs(math.cos(ang)))>1.e-6:
                continue
            axis=int(abs(math.sin(ang))>abs(math.cos(ang)))
        else:
            if min(abs(a.x-b.x),abs(a.y-b.y))>EPS:
                continue
            axis=int(abs(b.y-a.y)>abs(b.x-a.x))
        dims.append((e.dxf.handle,axis,a,b))
    return dims


def _origin(dims,r,axis):
    # Direction independent. A single overall dimension cannot prove which
    # end is the intended datum. Require two distinct witness coordinates.
    def inside(p):
        return all(r[i]-EPS<=p[i]<=r[i+2]+EPS for i in (0,1))
    pairs=[(h,a[axis],b[axis]) for h,d,a,b in dims
           if d==axis and inside(a) and inside(b) and abs(a[axis]-b[axis])>EPS]
    options=[]
    for name,value in [('min',r[axis]),('max',r[axis+2])]:
        if pairs and all(min(abs(a-value),abs(b-value))<=EPS for _,a,b in pairs):
            options.append(name)
    state=options[0] if len(options)==1 else ('ambiguous' if options else 'mixed_or_internal' if pairs else 'missing')
    return dict(state=state,count=len(pairs),handles=[h for h,_,_ in pairs])


def _triples(rects):
    if len(rects) not in (3,9):
        return []
    choices=[]
    for i,j,k in permutations(range(len(rects)),3):
        f,s,p=rects[i],rects[j],rects[k]
        if s[0]<f[2]-EPS or p[3]>f[1]+EPS:
            continue
        if min(f[2],p[2])<=max(f[0],p[0])+EPS or min(f[3],s[3])<=max(f[1],s[1])+EPS:
            continue
        error=max(abs(f[0]-p[0]),abs(f[2]-p[2]),abs(f[1]-s[1]),abs(f[3]-s[3]),
                  abs((p[3]-p[1])-(s[2]-s[0])))
        choices.append((error,(i,j,k)))
    solutions=[]
    def assign(remaining,parts,error):
        if not remaining:
            solutions.append((error,parts))
            return
        first=min(remaining)
        for e,triple in choices:
            if first in triple and remaining.issuperset(triple):
                assign(remaining.difference(triple),parts+[triple],error+e)
    assign(set(range(len(rects))),[],0.)
    solutions.sort()
    if not solutions or (len(solutions)>1 and solutions[1][0]-solutions[0][0]<=EPS):
        return []
    return solutions[0][1]


def right_views(view):
    cache=bbox.Cache()
    rects=[_bounds(g,cache) for g in view['groups']]
    return {s for _,s,_ in _triples(rects)}


def _one(view,cache,dims):
    groups=view['groups']
    rects=[_bounds(group,cache) for group in groups]
    issues=[]
    rec=dict(id=str(view['id']),bounds=rects,issues=issues,stock_verified=False)
    if len(rects) not in (3,9):
        issues.append('expected_three_projections')
        return rec
    candidates=_triples(rects)
    rec['right_views']=sorted(t[1] for t in candidates)
    if not candidates:
        issues.append('ambiguous_projection_layout')
        return rec
    if len(candidates)>1:
        rec['triples']=[]
        for triple in candidates:
            item=_one(dict(id=view['id'],groups=[groups[n] for n in triple]),cache,dims)
            item['roles']=dict(zip(('front','left_view','plan'),triple))
            item['right_views']=[triple[1]]
            rec['triples'].append(item)
            issues.extend('group_%d_%s'%(triple[0],x) for x in item['issues'])
        depths=[row.get('projected_depth_mm') for row in rec['triples']]
        if None not in depths and max(depths)-min(depths)<=EPS:
            rec['projected_depth_mm']=depths[0]
        else:
            issues.append('multiple_depths_or_unverified')
        return rec
    i,j,k=candidates[0]
    f,s,p=rects[i],rects[j],rects[k]
    rec['roles']=dict(front=i,left_view=j,plan=k)
    pairs={'width':(f[2]-f[0],p[2]-p[0]),'height':(f[3]-f[1],s[3]-s[1]),
           'depth':(s[2]-s[0],p[3]-p[1])}
    rec['dimensions']={}
    for key,(a,b) in pairs.items():
        rec['dimensions'][key]=dict(first_mm=a,second_mm=b,delta_mm=a-b)
        if abs(a-b)>EPS:
            issues.append(key+'_extent_disagreement')
    rec['projection_shift_mm']=dict(width_origin=p[0]-f[0],height_origin=s[1]-f[1])
    for key,v in rec['projection_shift_mm'].items():
        if abs(v)>EPS:
            issues.append(key+'_misaligned')
    rec['projected_depth_mm']=pairs['depth'][0] if abs(pairs['depth'][0]-pairs['depth'][1])<=EPS else None
    if rec['projected_depth_mm'] is not None and rec['projected_depth_mm']>min(pairs['width'][0],pairs['height'][0])+EPS:
        issues.append('depth_not_smallest_confirm_stock_axis')
    rec['origins']={}
    for key,left,ax,right,bx in [('width',f,0,p,0),('height',f,1,s,1),('depth',s,0,p,1)]:
        a,b=_origin(dims,left,ax),_origin(dims,right,bx)
        x,y=a['state'],b['state']
        if x not in ('min','max') or y not in ('min','max'):
            verdict='unproven'
        elif (x==y)==(key!='depth'):
            verdict='consistent_for_first_angle'
        else:
            verdict='opposite_faces_for_first_angle'
        if verdict!='consistent_for_first_angle':
            issues.append(key+'_'+verdict)
        rec['origins'][key]=dict(first=a,second=b,verdict=verdict)
    return rec


def audit(views):
    cache=bbox.Cache()
    refs={}
    rows=[]
    for view in views:
        try:
            doc=next((e.doc for g in view['groups'] for e in g if e.doc is not None),None)
            if id(doc) not in refs:
                refs[id(doc)]=_linear(doc)
            rows.append(_one(view,cache,refs[id(doc)]))
        except Exception as exc:
            rows.append(dict(id=str(view['id']),issues=['unreadable_projection'],
                             detail=type(exc).__name__,stock_verified=False))
    errors=[dict(id=r['id'],issues=r['issues']) for r in rows if r['issues']]
    return dict(release=False,comparison_mm=EPS,rows=rows,exceptions=errors,
                summary=dict(sheets=len(rows),exceptions=len(errors),
                             depth_pairs_agree=sum(r.get('projected_depth_mm') is not None for r in rows),
                             issue_counts=dict(Counter(i for r in rows for i in r['issues']))),
                scope=['First-angle hypothesis: plan below front; left view to right. Confirm drawing projection symbol.',
                       'Pairs: front/plan width, front/left height, left/plan depth. Left-view X increases toward the front, opposite plan Y.',
                       'W06_BASELINE in-view linear witnesses only. Partial or external geometry must be reviewed separately.',
                       'Projection extents do not prove stock thickness, allowance, tolerances, hand or functional datum.'])
