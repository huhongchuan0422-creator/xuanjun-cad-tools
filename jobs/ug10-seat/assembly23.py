"""R23 review overlay. Keep the fixture B-reps untouched. JT facets are
reference surfaces, never production solids or inputs to collision checks."""
import hashlib
import json
import re
import numpy as np


def components(vertices, faces, budget):
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    vertices, inverse = np.unique(vertices, axis=0, return_inverse=True)
    faces = inverse.reshape(-1)[faces]
    assert np.isfinite(vertices).all()
    a,b,c = vertices[faces].transpose(1,0,2)
    faces = faces[np.linalg.norm(np.cross(b-a,c-a),axis=1)>1e-10]
    edges = faces[:,[0,1,2,0]]
    graph = coo_matrix((np.ones(len(edges)*3),
                        (edges[:,:3].ravel(),edges[:,1:].ravel())),
                       shape=(len(vertices),)*2)
    _,labels = connected_components(graph,directed=False)
    ids = labels[faces[:,0]]
    order = ids.argsort()
    for ix in np.split(order,np.where(np.diff(ids[order]))[0]+1):
        used,ind = np.unique(faces[ix].ravel(),return_inverse=True)
        v,t = vertices[used],ind.reshape(-1,3)
        limit = max(32,int(budget*len(t)/len(faces)))
        if len(t)>limit:
            import fast_simplification
            x,y = fast_simplification.simplify(v,t.astype(np.int32),target_count=limit)
            if len(y) and np.isfinite(x).all():
                v,t = x,y
        yield v,t


def embed(out,tag,pv,pt,local,gt,zones):
    z = min(zones,key=lambda q:sum(bool(h) for h in q['hits']))
    gun = local @ np.asarray(z['matrix']).T + np.asarray(z['tip'])
    base = (out/(tag+'-REVIEW-ONLY.stp')).read_bytes().decode('latin1')
    head,tail = base.rsplit('ENDSEC;',1)
    # OCCT emits the assembly root first. Resolve its product and context
    # through the STEP graph, independently of numeric entity labels.
    def match(expr):
        return re.search(expr,head,re.S).groups()
    shape,rep = match(r"SHAPE_DEFINITION_REPRESENTATION\s*\(\s*(#\d+)\s*,\s*(#\d+)\s*\)")
    parent, = match(shape+r"\s*=\s*PRODUCT_DEFINITION_SHAPE\s*\([^;]*?,\s*(#\d+)\s*\)")
    ctx, = match(parent+r"\s*=\s*PRODUCT_DEFINITION\s*\([^;]*?,\s*(#\d+)\s*\)")
    pctx, = match(r"(#\d+)\s*=\s*PRODUCT_CONTEXT\s*\(")
    origin,geo = match(rep+r"\s*=\s*SHAPE_REPRESENTATION\s*\(\s*'[^']*'\s*,\s*\(\s*(#\d+)[^;]*?\)\s*,\s*(#\d+)\s*\)")
    assert re.search(origin+r'\s*=\s*AXIS2_PLACEMENT_3D',head)
    serial = max(map(int,re.findall(r'#(\d+)\s*=',head)))
    lines = []
    def add(body):
        nonlocal serial
        serial += 1
        key = '#'+str(serial)
        lines.append(key+' = '+body+';\n')
        return key
    def refs(items):
        return ',\n'.join(','.join(items[i:i+9]) for i in range(0,len(items),9))
    stats = {}
    # Record source area as an independent round-trip check.
    budget = min(260000,(93000000-len(head))//245)
    assert budget>1000
    for role,verts,tris,share in [('PRODUCT_JT_REFERENCE',pv,pt,.76),
                                    ('TORCH_JT_REFERENCE_'+str(z['id']),gun,gt,.24)]:
        shells = []
        count = 0
        area=0.
        for v,t in components(verts,tris,int(budget*share)):
            pts = [add("CARTESIAN_POINT('',(%.9f,%.9f,%.9f))"%tuple(row)) for row in v]
            faces = []
            edges=v[t[:,1]]-v[t[:,0]]
            normals=np.cross(edges,v[t[:,2]]-v[t[:,0]])
            area+=float(np.linalg.norm(normals,axis=1).sum()*.5)
            def unit(vec):
                return vec/np.linalg.norm(vec,axis=1)[:,None]
            for (a,b,c),n,e in zip(t,unit(normals),unit(edges)):
                if not np.isfinite(n).all():continue
                axis=add("DIRECTION('',(%.12f,%.12f,%.12f))"%tuple(n))
                ref=add("DIRECTION('',(%.12f,%.12f,%.12f))"%tuple(e))
                pos=add(f"AXIS2_PLACEMENT_3D('',{pts[a]},{axis},{ref})")
                plane=add(f"PLANE('',{pos})")
                loop = add(f"POLY_LOOP('',({pts[a]},{pts[b]},{pts[c]}))")
                bound = add(f"FACE_OUTER_BOUND('',{loop},.T.)")
                faces.append(add(f"FACE_SURFACE('',({bound}),{plane},.T.)"))
            shells.append(add(f"OPEN_SHELL('',({refs(faces)}))"))
            count += len(faces)
        assert count
        stats[role] = dict(source=len(tris),exported=count,shells=len(shells),area=area)
        model = add(f"SHELL_BASED_SURFACE_MODEL('{role}',({refs(shells)}))")
        child = add(f"MANIFOLD_SURFACE_SHAPE_REPRESENTATION('',({origin},{model}),{geo})")
        prod = add(f"PRODUCT('{role}','{role}','JT reference only',({pctx}))")
        formation = add(f"PRODUCT_DEFINITION_FORMATION('','',{prod})")
        pd = add(f"PRODUCT_DEFINITION('design','',{formation},{ctx})")
        pds = add(f"PRODUCT_DEFINITION_SHAPE('','',{pd})")
        add(f"SHAPE_DEFINITION_REPRESENTATION({pds},{child})")
        use = add(f"NEXT_ASSEMBLY_USAGE_OCCURRENCE('{role}','{role}','',{parent},{pd},$)")
        link = add(f"PRODUCT_DEFINITION_SHAPE('','',{use})")
        xf = add(f"ITEM_DEFINED_TRANSFORMATION('','',{origin},{origin})")
        rel = add(f"(REPRESENTATION_RELATIONSHIP('','',{child},{rep})\n"
                  f"REPRESENTATION_RELATIONSHIP_WITH_TRANSFORMATION({xf})\n"
                  "SHAPE_REPRESENTATION_RELATIONSHIP())")
        add(f"CONTEXT_DEPENDENT_SHAPE_REPRESENTATION({rel},{link})")
    target = out/(tag+'-R27-ASSEMBLY.stp')
    body = (head+''.join(lines)+'ENDSEC;'+tail).encode('latin1')
    assert len(body)<95000000
    target.write_bytes(body)
    digest = hashlib.sha256(body).hexdigest()
    assert hashlib.sha256(target.read_bytes()).hexdigest()==digest
    report = dict(sha256=digest,bytes=len(body),reference_facets=stats,
                  representative_zone=z['id'],tip=z['tip'],matrix=z['matrix'],
                  source='JT mesh including markings, display may be simplified',
                  native_product_solids=False,production=False)
    (out/(tag+'-R27-ASSEMBLY.json')).write_text(json.dumps(report,indent=2))
