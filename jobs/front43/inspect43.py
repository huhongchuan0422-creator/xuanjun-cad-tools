"""R43 joint, component and torch checks in the final assembly coordinates."""
import itertools
import json
import math
import re

import cadquery as cq
import fcl
import numpy as np
from scipy.optimize import linprog


def _box(v):
    return np.array([v.min(axis=0), v.max(axis=0)])


def _apart(a, b):
    return max((a[0]-b[1]).max(), (b[0]-a[1]).max())


def _overlap(a, b):
    return bool(fcl.collide(a, b, fcl.CollisionRequest(), fcl.CollisionResult()))


def _gap(a, b):
    if _overlap(a, b):
        return 0.
    d = float(fcl.distance(a, b, fcl.DistanceRequest(), fcl.DistanceResult()))
    if not 0 <= d < 1.e10:
        raise ValueError('invalid mesh distance')
    return d


def _sweep(vertices, tris, delta, mesh):
    """Boundary of each triangle prism, including interior edges of the mesh."""
    n = len(vertices)
    edges = np.unique(np.sort(tris[:, [0,1,1,2,2,0]].reshape(-1,2),axis=1),axis=0)
    i,j = edges.T
    keep = np.linalg.norm(np.cross(vertices[i]-vertices[j], delta),axis=1)>1e-12
    i,j = i[keep],j[keep]
    faces = np.vstack([tris,tris+n,np.c_[i,j,j+n],np.c_[i,j+n,i+n]])
    both = np.vstack([vertices,vertices+delta])
    return fcl.CollisionObject(mesh(both,faces)), _box(both)


def sphere_witness(tri,point,n,r):
    # Exact ball vs supplied triangles. Consider face interiors and clamped
    # edge projections, including endpoints of degenerate triangles.
    center=point+r*n
    keep=((tri.min(axis=1)<=center+r+.1)&(tri.max(axis=1)>=center-r-.1)).all(axis=1)
    t=tri[keep]-center
    if not len(t):raise ValueError('no facet near contact')
    edge=np.roll(t,-1,axis=1)-t
    length2=(edge*edge).sum(axis=2)
    u=np.clip(-(edge*t).sum(axis=2)/np.maximum(length2,1e-24),0.,1.)
    on_edge=t+edge*u[:,:,None]
    a,b,c=t.transpose(1,0,2)
    normal=np.cross(b-a,c-a)
    norm=np.linalg.norm(normal,axis=1)
    normal/=np.maximum(norm[:,None],1e-24)
    projected=normal*(normal*a).sum(axis=1)[:,None]
    area=(np.cross(edge,projected[:,None]-t)*normal[:,None]).sum(axis=2)
    inside=(norm>1e-12)&(area>=-1e-12).all(axis=1)
    candidates=np.vstack([on_edge.reshape(-1,3),projected[inside]])
    d=np.linalg.norm(candidates,axis=1)
    j=np.argmin(d)
    if d[j]<1e-9:raise ValueError('tip center on surface')
    normal=-candidates[j]/d[j]
    return dict(gap_mm=float(d[j]-r),normal=normal.tolist(),point=(center+candidates[j]).tolist(),
                axis_error_deg=float(np.degrees(np.arccos(np.clip(n@normal,-1.,1.)))))


def piston_check(name,solids,reached,p,n,ext=0.):
    """Nominal axial capture only. Retention does not prove pneumatic holding."""
    barrel=name[:-3]+'BARREL'
    stand=name[:-3]+'STAND'
    ram=solids[name]
    body=solids[barrel]
    guide=solids[stand]
    def cylinder(a,b,r):
        return cq.Solid.makeCylinder(r,b-a,tuple(p+a*n),tuple(n))
    def volume(s):
        if not s.isValid():raise ValueError('invalid piston boolean')
        v=sum(abs(o.Volume()) for o in s.Solids())
        if not math.isfinite(v):raise ValueError('piston volume')
        return v
    # Check the actual rod and piston against the expected coaxial material.
    core=cylinder(16,55+ext,8).fuse(cylinder(55+ext,62+ext,15.95))
    missing=volume(core.cut(ram))
    # Conservative union along the entire axial stroke, including the nose.
    swept=cylinder(-.01,16,4).fuse(cylinder(16,55+ext,8),cylinder(55+ext,82+ext,15.95))
    extra=volume(ram.cut(swept))
    interference=[volume(swept.intersect(s)) for s in (body,guide)]
    gaps=[swept.distance(s) for s in (body,guide)]
    def stop(t):
        return volume(ram.translate(tuple(t*n)).intersect(body))
    free=[stop(t) for t in (-4.99,28.99)]
    blocked=[stop(t) for t in (-5.01,29.01)]
    supported=barrel in reached and stand in reached
    ok=(supported and len(ram.Solids())==1 and max([missing,extra,*interference,*free])<1e-6
        and min(gaps)>.001 and min(blocked)>1.)
    return dict(axial_capture_only=bool(ok),body_supported=supported,missing_mm3=missing,
                outside_mm3=extra,stroke_interference_mm3=interference,stroke_min_gaps_mm=gaps,
                before_stop_mm3=free,beyond_stop_mm3=blocked,stop_brackets_mm=[[-5.01,-4.99],[28.99,29.01]])


def audit(tag,study,hardware,report,local,gt,mesh,out):
    table = '__BASE__'
    solids = {**hardware,table:study['table']}
    data = dict(tag=tag, release=False, fixture_count=len(hardware),
                clashes=[], contact_pairs=[], detached=[], errors=[], product_contacts=[],
                stations=[], poses=[], gun_hits=[], product_path_hits=[],
                limits=['Closed hardware and individual 20 mm nominal clamp withdrawal. No product loading test.',
                        'FCL triangle boundaries cannot certify containment or manufacturing tolerance.',
                        'The full torch includes the wire. Product contacts need process review.',
                        'Sweep covers straight nominal translations, not robot links, fittings or curved travel.',
                        'Gap checks and frictionless point-normal ranks do not establish stable holding.',
                        'A contact chain to the base is not proof of mechanical retention.'])
    def issue(stage, item, exc):
        data['errors'].append([stage,item,type(exc).__name__,str(exc)[:200]])
    def save():
        (out/(tag+'-inspect43.json')).write_text(json.dumps(data,indent=2,allow_nan=False,
            default=lambda x:x.tolist() if isinstance(x,(np.ndarray,np.generic)) else str(x)))
    boxes={}; triangles={}; fixed={}; graph={name:set() for name in solids}
    for name,s in solids.items():
        try:
            if not s.isValid() or not s.Solids() or s.Volume()<=0:
                raise ValueError('invalid or empty solid')
            b=s.BoundingBox()
            boxes[name]=np.array([[getattr(b,c+r) for c in 'xyz'] for r in ('min','max')])
            v,t=s.tessellate(.003,.035) if '_REST' in name and name.endswith('_PAD') else s.tessellate(.025,.08)
            triangles[name]=np.array([p.toTuple() for p in v]),np.asarray(t,dtype=np.int32)
            fixed[name]=fcl.CollisionObject(mesh(*triangles[name]))
        except Exception as e:
            issue('fixture',name,e)
    data['fixture_pairs']=len(solids)*(len(solids)-1)//2
    for a,b in itertools.combinations(boxes,2):
        dist=_apart(boxes[a],boxes[b])
        if dist>.001:continue
        try:
            gap=float(solids[a].distance(solids[b]))
            if not math.isfinite(gap) or gap<0:raise ValueError('invalid CAD distance')
            if dist<0:
                overlap=solids[a].intersect(solids[b])
                vol=sum(abs(q.Volume()) for q in overlap.Solids())
                if not math.isfinite(vol) or not overlap.isValid():
                    raise ValueError('invalid Boolean')
                if vol>1.e-7:
                    data['clashes'].append([a,b,vol])
                    continue
            if gap<=.001:
                graph[a].add(b);graph[b].add(a)
                data['contact_pairs'].append([a,b,gap])
        except Exception as e:
            issue('fixture_pair',[a,b],e)
    reached={table}
    todo=[table]
    while todo:
        for key in graph[todo.pop()]-reached:
            reached.add(key);todo.append(key)
    data['detached']=sorted(set(hardware)-reached)
    pv,pt,owner=map(np.asarray,(study['pv'],study['pt'],study['owner']))
    pieces=set(map(int,study['workpieces']))
    ids=set(map(int,np.unique(owner)))
    data['stock_candidates']=sorted(pieces)
    data['other_JT_owners']=sorted(ids-pieces)
    parts={}; bounds={}; proximity={}
    for i in sorted(ids):
        try:
            ix,tri=np.unique(pt[owner==i].ravel(),return_inverse=True)
            bounds[i]=_box(pv[ix])
            parts[i]=fcl.CollisionObject(mesh(pv[ix],tri.reshape(-1,3)))
        except Exception as e:
            issue('JT',i,e)
    for name,obj in fixed.items():
        for i,p in parts.items():
            if _apart(boxes[name],bounds[i])>1.:continue
            try:
                d=_gap(obj,p)
                proximity[name,i]=d
                if d<=.1:
                    data['product_contacts'].append(dict(key=name,owner=i,stock=i in pieces,
                        gap_mm=d,surface_intersection=d==0.,expected_pad_name=bool(
                            re.fullmatch('F'+str(i)+'_(SUPPORT|CLAMP|EARBACK|EARCLAMP|SIDE[0-9]+|REST[0-9]+)_PAD',name))))
            except Exception as e:
                issue('product_pair',[name,i],e)
    stations=list(report['stations'])
    for ear in report.get('ears',[]):
        stations.append({**ear,'ear':True,'clamp':ear['point'],'pad_radius_mm':ear['radius_mm']})
    data['missing_owners']=sorted(pieces-{int(s['owner']) for s in stations})
    for station in stations:
        i=int(station['owner'])
        row=dict(owner=i,contacts=[],location_verified=False,ear=station.get('ear',False))
        data['stations'].append(row)
        try:
            axis=np.asarray(station['axis'],float)
            ram=np.asarray(station.get('clamp_axis',axis),float)
            expected=[('SUPPORT',station['support'],-axis),('CLAMP',station['clamp'],ram)]
            rest_dir=-np.asarray(station.get('base_normal',axis))
            expected += [('REST'+str(j),r['point'],rest_dir) for j,r in enumerate(station.get('rests',[]))]
            expected += [('SIDE'+str(j),p['point'],p['outward'])
                         for j,p in enumerate(station.get('locators',[]))]
            center=bounds[i].mean(axis=0)
            vectors=[]
            measured=[]
            measured_names=[]
            clamp_line=None
            radii={'SUPPORT':station['pad_radius_mm'],'CLAMP':station['pad_radius_mm']}
            for prefix,rows in [('SIDE',station['locators']),('REST',station.get('rests',[]))]:
                radii.update({prefix+str(j):r['radius_mm'] for j,r in enumerate(rows)})
            facets=pv[pt[owner==i]]
            for kind,point,normal in expected:
                name='F'+str(i)+'_'+kind+'_PAD'
                if row['ear'] and kind in ('SUPPORT','CLAMP'):name='F'+str(i)+('_EARCLAMP_PAD' if kind=='CLAMP' else '_EARBACK_PAD')
                contact=dict(key=name,installed=name in fixed,anchored=name in reached)
                row['contacts'].append(contact)
                if name not in fixed:continue
                point=np.asarray(point,float)
                d=solids[name].distance(cq.Vertex.makeVertex(*point))
                if not math.isfinite(d):raise ValueError('invalid pad gap')
                gap=proximity.get((name,i))
                if gap is None:gap=_gap(parts[i],fixed[name])
                contact.update(spot_gap_mm=d,owner_gap_mm=gap,intersecting=gap==0.)
                n=np.asarray(normal,float)
                w=sphere_witness(facets,point,n,radii[kind])
                contact['sphere_to_JT']=w
                pad=mesh(*triangles[name])
                def translated(dist):
                    return fcl.CollisionObject(pad,fcl.Transform(np.eye(3),dist*n))
                contact['retreat_gap_mm']=_gap(parts[i],translated(.002))
                contact['approach_hit']=_overlap(parts[i],translated(-.002))
                contact['nominal_touch_witness']=bool(
                    d<=.001 and gap<=.001 and contact['retreat_gap_mm']>0 and contact['approach_hit'])
                if contact['nominal_touch_witness'] and name in reached:
                    vectors.append(np.r_[n,np.cross(point-center,n)])
                if (name in reached and -.000001<=w['gap_mm']<=.001 and w['axis_error_deg']<90
                        and contact['retreat_gap_mm']>0 and contact['approach_hit']):
                    direction=np.array(w['normal'])
                    measured.append(np.r_[direction,np.cross(np.array(w['point'])-center,direction)])
                    measured_names.append(kind)
                if kind=='CLAMP' and -.000001<=w['gap_mm']<=.001 and contact['approach_hit']:
                    clamp_line=np.r_[ram,np.cross(np.array(w['point'])-center,ram)]
                if kind=='CLAMP':
                    motion=dict(stroke_mm=20.,product_hits=[],fixture_hits=[],exact_overlaps=[])
                    row['withdrawal']=motion
                    motion['piston']=piston_check(name,solids,reached,point,n,station.get('extension',0.))
                    v,t=triangles[name]
                    sweep,swept=_sweep(v+.002*n,t,19.998*n,mesh)
                    for index,part in parts.items():
                        if _apart(swept,bounds[index])<=.001 and _overlap(sweep,part):
                            motion['product_hits'].append(index)
                    for other,fixture in fixed.items():
                        if other==name or _apart(swept,boxes[other])>.001:continue
                        if _overlap(sweep,fixture):
                            motion['fixture_hits'].append(other)
                        # Positive volume includes nesting, unlike a skin test.
                        for travel in np.arange(.5,20.001,.5):
                            obj=solids[name].translate(tuple(travel*n))
                            if not _overlap(translated(travel),fixture) and travel not in (.5,10.,20.):
                                continue
                            common=obj.intersect(solids[other])
                            volume=sum(abs(b.Volume()) for b in common.Solids())
                            if not common.isValid() or not math.isfinite(volume):
                                raise ValueError('invalid swept contact volume')
                            if volume>1e-7:
                                motion['exact_overlaps'].append([float(travel),other,volume])
                                break
            row['nearby_anchored_pads']=len(vectors)
            row['sphere_contact_count']=len(measured)
            if measured:
                matrix=np.array(measured)
                size=max(1.,np.linalg.norm(bounds[i][1]-bounds[i][0]))
                matrix[:,3:]/=size
                row['scaled_contact_singular_values']=np.linalg.svd(matrix,compute_uv=False).tolist()
                # One unit axial input, no gravity or friction. All reactions must push.
                # This is a load-path diagnostic, not a rated load or pressure test.
                if clamp_line is None:raise ValueError('no axial input witness')
                clamp_line[3:]/=size
                m=len(matrix)
                test=linprog(np.ones(m),A_eq=matrix.T,b_eq=-clamp_line,
                             bounds=(0,None),method='highs')
                result=dict(passive=measured_names,equilibrium=bool(test.success),status=int(test.status))
                if test.success:
                    result['reactions_per_unit']=test.x.tolist()
                    result['residual']=float(np.linalg.norm(matrix.T@test.x+clamp_line))
                row['frictionless_axial_input']=result
            row['normal_constraint_rank']=int(np.linalg.matrix_rank(vectors,tol=1.e-6)) if vectors else 0
            row['unrestrained_modes_lower_bound_for_point_normals']=6-row['normal_constraint_rank']
        except Exception as e:
            issue('station',i,e)
    save()
    local=np.asarray(local,float);gt=np.asarray(gt,np.int32)
    gun=mesh(local,gt)
    for zone in study['zones']:
        key=zone['id']
        row=dict(id=key,legs=[],hardware_hits=[],product_hits=[])
        data['poses'].append(row)
        try:
            R=np.asarray(zone['matrix'],float)
            if abs(np.linalg.det(R)-1.)>.0001 or not np.allclose(R.T@R,np.eye(3),atol=.0001):
                raise ValueError('invalid gun orientation')
            tip,axis,tan=map(lambda k:np.asarray(zone[k],float),('tip','axis','tangent'))
            lo,hi=zone['path_span']
            a,b=tip+lo*tan,tip+hi*tan
            oriented=local@R.T
            leglist=[('advance',a+60*axis,a),('weld',a,b),('withdraw',b,b+60*axis),
                     ('centre_approach',tip+60*axis,tip)]
            for label,start,end in leglist:
                delta=end-start
                span=np.linalg.norm(delta)
                if span>1.e-10:
                    prism,bb=_sweep(oriented+start,gt,delta,mesh)
                else:
                    prism=fcl.CollisionObject(gun,fcl.Transform(R,start));bb=_box(oriented+start)
                objects=[(name,o) for name,o in fixed.items() if _apart(boxes[name],bb)<=1.]
                objects.extend((i,o) for i,o in parts.items() if _apart(bounds[i],bb)<=1.)
                hits={};samples=max(1,int(math.ceil(span)))
                for name,obj in objects:
                    if _overlap(prism,obj):
                        hits[name]=dict(prism=True,samples=[])
                for j in range(samples+1):
                    tool=fcl.CollisionObject(gun,fcl.Transform(R,start+delta*(j/samples)))
                    for name,obj in objects:
                        if _overlap(tool,obj):
                            hits.setdefault(name,dict(prism=False,samples=[]))['samples'].append(j)
                row['legs'].append(dict(leg=label,steps=samples,contacts=hits))
                row['hardware_hits']=sorted(set(row['hardware_hits'])|{v for v in hits if isinstance(v,str)})
                row['product_hits']=sorted(set(row['product_hits'])|{v for v in hits if isinstance(v,int)})
            if row['hardware_hits']:data['gun_hits'].append(key)
            if row['product_hits']:data['product_path_hits'].append(key)
        except Exception as e:
            issue('trajectory',key,e)
    data['unresolved_stations']=[r['owner'] for r in data['stations']
                                 if r.get('normal_constraint_rank',0)<6]
    save()
    return data
