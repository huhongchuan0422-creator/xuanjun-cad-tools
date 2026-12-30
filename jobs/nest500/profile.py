from shapely.geometry import LineString,Polygon,box
from shapely.ops import polygonize,unary_union
from shapely import affinity as af
from collections import defaultdict
from ezdxf.path import make_path
from ezdxf.math import Matrix44
d=docs['parts'];parts=defaultdict(list);audit=[];items={}
bottoms={'P03-03','P03-11','P02-02','P07-11','P01-10','P01-09','P05-04','P05-08','P05-20','P06-17','P07-06','P03-07'}
exceptions={'P04-06':115,'P06-17':89,'P02-02':108}
for k,x,y,f,rect,near in pages:
    if not re.match(r'^(P\d\d|BJ)-\d\d$',k) or k.endswith('-00') or k in ('BJ-01','BJ-02'):continue
    nums=[(int(a),i,j) for a,i,j in near if a.isdigit() and 10<i<37 and abs(j)<6]
    title=title_evidence(x,y,f)
    qty=title['quantity']
    if qty!=sum(t[0] for t in nums):title['issues'].append('quantity_window_disagreement')
    rec=dict(key=k,qty=qty,lr=nums,material=[a for a,i,j in near if a in ('45#','40Cr','铬锆铜','镀锌板')])
    audit.append(rec)
    rec['title']=title
    sides=title['quantity_cells']
    paired=sides['total'] is None and sides['L']==sides['R'] and sides['L'] is not None
    if sides['total'] is None and not paired:title['issues'].append('unresolved_source_hand')
    title['orientation']='equal_pair_source_and_reflection_not_assigned_to_hands' if paired else 'as_drawn'
    obs=[o for o in r['objects'] if o[1] in ('DRAWING','11','12','13') and o[3]>x-335*f and o[5]<x+30*f and o[4]>y-40*f and o[6]<y+228*f]
    g=[[],[],[]]
    sx,sy={'P00-01':(-140,185),'P00-02':(-150,240),'BJ-04':(-160,116),'BJ-05':(-160,136),'BJ-06':(-140,106)}.get(k,(-117*f,exceptions.get(k,76)*f))
    for o in obs:g[1 if (o[3]+o[5])/2>x+sx else 0 if (o[4]+o[6])/2>y+sy else 2].append(o)
    def bounds(gr):
        return [min(o[3] for o in gr),min(o[4] for o in gr),max(o[5] for o in gr),max(o[6] for o in gr)]
    if not all(g):rec['error']='views';continue
    B=[bounds(group) for group in g]
    sizes=[(round(X-a,3),round(Y-b,3)) for a,b,X,Y in B]
    rec['sizes']=sizes
    rec['projection_bounds']=B
    idx=2 if k in bottoms else 0
    th=round(sizes[0][1] if idx==2 else sizes[1][0],3)
    mat={'45#':'C45','镀锌板':'GI','铬锆铜':'CuCrZr','40Cr':'40Cr'}.get(next(iter(rec['material']),''),'CHECK')
    rec['measured']=th
    if mat!=title['grade']:title['issues'].append('material_window_disagreement')
    mat=title['grade']
    if abs(th-round(th))<.006:th=float(round(th))
    rec.update(th=th,view=idx,grade=mat)
    dimensions=(sizes[0][1],sizes[1][1]) if idx==2 else (sizes[1][0],sizes[2][1])
    caveats=['projection_extent_only_no_stock_specification']
    if abs(dimensions[0]-dimensions[1])>.01:caveats.append('orthographic_disagreement')
    if th!=rec['measured']:caveats.append('rounded_to_integer')
    if abs(th*2-round(th*2))>.001:caveats.append('unusual_gauge')
    rec['gauge_evidence']=dict(sources=['front_height','side_height'] if idx==2 else ['side_width','plan_height'],
                               extents_mm=dimensions,cautions=caveats,verified_stock=False)
    lines=[];circs=[]
    for o in g[idx]:
        e=d.entitydb[o[2]]
        if e.dxftype()=='CIRCLE':circs.append(e);continue
        vs=[(round(v.x,4),round(v.y,4)) for v in make_path(e).flattening(.003,8)]
        if len(vs)>1:lines.append(LineString(vs))
    nodes=[];snapped=[]
    for line in lines:
        pts=list(line.coords)
        for j in (0,-1):
            node=next((u for u in nodes if math.dist(u,pts[j])<.005),None)
            if node is None:nodes.append(pts[j])
            else:pts[j]=node
        snapped.append(LineString(pts))
    lines=snapped
    polys=list(polygonize(unary_union(lines)))
    if not polys:rec['error']='open';continue
    shape=max(unary_union(polys).geoms if unary_union(polys).geom_type=='MultiPolygon' else [unary_union(polys)],key=lambda s:s.area)
    poly=Polygon(shape.exterior)
    rec.update(area=round(poly.area,3),bbox=[round(m-n,4) for m,n in zip(poly.bounds,B[idx])],holes=len(circs))
    if max(map(abs,rec['bbox']))>.015 or not qty:rec['error']='bounds or qty';continue
    if abs(sizes[2][1]-sizes[1][0])>.01 or abs(sizes[1][1]-sizes[0][1])>.01:rec['error']='view mismatch';continue
    a,b,X,Y=poly.bounds
    for copy in range(qty):
        name=k+'_'+str(copy+1)
        mirror=paired and copy>=sides['L']
        s=af.translate(poly,-a,-b)
        if mirror:s=af.scale(s,-1,1,origin=((X-a)/2,0))
        parts[(th,mat)].append((name,s))
        items[name]=(k,th,poly,circs,mirror,g[idx])
title_report=dict(parts=len(audit),quantity=sum(row['qty'] for row in audit),
    split_pairs=[row['key'] for row in audit if row['title']['quantity_cells']['total'] is None],
    exceptions=[row['key'] for row in audit if row['title']['issues'] or row.get('error')],
    estimated_only=True,release=False,rows=audit)
(out/'title-audit.json').write_text(json.dumps(title_report,ensure_ascii=False,indent=2),encoding='utf-8')
(out/'cut.json').write_text(json.dumps(audit))
(out/'areas.json').write_text(json.dumps({str(t):[len(q),sum(s.area for _,s in q)] for t,q in parts.items()}))
import dimension_evidence
dimension_evidence.check(docs,audit,out)
import reference_gap,samplematch
ref=reference_gap.run(docs['sample'])
(out/'ref.json').write_text(json.dumps(ref,ensure_ascii=False,default=float))
(out/'matches.json').write_text(json.dumps(samplematch.run(docs['sample'],items,audit),ensure_ascii=False,default=float))
if (here/'produce.py').exists():exec((here/'produce.py').read_text(encoding='utf-8-sig'))





