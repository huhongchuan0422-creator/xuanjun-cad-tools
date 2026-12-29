"""Inventory of source stream topology, no inferred mapping of display order to UG layers."""
import sys, json, collections, math, gc
from pathlib import Path
import xtopen as xt
from xtopen.prt import extract_prt
p=Path(sys.argv[1])
o=Path(sys.argv[2])
archive=extract_prt(p.read_bytes())
results={'format':archive.container,'stream_count':len(archive.streams),'contains_preview':bool(archive.preview),'stream_roles':dict(collections.Counter(s.kind for s in archive.streams)),'items':[]}
def dump():
    o.write_text(json.dumps(results,separators=(',',':'),default=str))
dump()
def padcheck(parsed,row):
    nodes=parsed.by_index()
    stats=collections.Counter()
    for n in parsed.nodes:
        for k,m in [('knots','knot_mult'),('u_knots','u_knot_mult'),('v_knots','v_knot_mult')]:
            ki=n.get(k);mi=n.get(m)
            if not isinstance(ki,int) or ki not in nodes or not isinstance(mi,int) or mi not in nodes:continue
            x=nodes[ki];y=nodes[mi]
            a=x.get_list('knots');b=y.get_list('mult')
            if not a or None not in a:continue
            if len(a)!=len(b):
                stats['unpaired']+=1;continue
            for value,mult in zip(a,b):
                if value is None:stats['null_mult_'+str(mult)]+=1
            if not all((v is not None or mult==0) for v,mult in zip(a,b)):continue
            # xtopen prunes zero-multiplicity entries after casting to float; filter that padding first.
            active=[(v,mult) for v,mult in zip(a,b) if mult!=0]
            if not active:continue
            x.fields=[(key,[v for v,_ in active] if key=='knots' else old) for key,old in x.fields]
            y.fields=[(key,[z for _,z in active] if key=='mult' else old) for key,old in y.fields]
            stats['filtered_pairs']+=1
    if stats:row['knots']=dict(stats)
    row['raw_types']=dict(collections.Counter(n.name for n in parsed.nodes if n.name in ('BODY','FACE','VERTEX','SHELL')))
    row['record_layer_keys']=list({k for n in parsed.nodes for k,v in n.fields if 'layer' in k.lower()})
def desc(m):
    topo={'bodies':len(m.bodies),'faces':len(m.faces),'curves':len(m.curves),'edges':len(m.edges),'vertices':len(m.vertices),'instances':len(m.instances),'assemblies':len(m.assemblies),'bbox':m.bbox()}
    attrs=collections.Counter(a.name for a in m.attributes if 'LAYER' in a.name.upper() or 'TYSA' in a.name.upper())
    topo['attr_count']=len(m.attributes)
    topo['attr_types']=dict(attrs.most_common(12))
    topo['body_layers']=dict(collections.Counter(str(b["appearance"].layer) for b in m.bodies))
    topo['face_layers']=dict(collections.Counter(str(f.appearance.layer) for f in m.faces.values()))
    topo['body_topology']=dict(collections.Counter(str(b.get('body_type')) for b in m.bodies))
    topo['surf_kinds']=dict(collections.Counter(f.surface_type for f in m.faces.values()))
    topo['color']=[b['appearance'].color_rgb for b in m.bodies[:3]]
    topo['named_bodies']=sum(1 for b in m.bodies if b.get('name'))
    try:
        v=xt.validate(m)
        topo['validation']={k:len(x) if isinstance(x,(list,dict)) else x for k,x in vars(v).items() if isinstance(x,(list,dict,int,float,bool))}
    except Exception as ex:topo['validation_error']=type(ex).__name__
    return topo
for i,s in enumerate(archive.streams):
    diag={'id':s.index,'type':s.kind,'bytes':len(s.raw_xb),'reported_bodies':s.body_count,'reported_faces':s.face_count}
    results['items'].append(diag)
    if s.kind not in ('delta','deltas') and len(s.raw_xb)>64:
        try:
            t=xt.parse_xb(s.raw_xb)
            padcheck(t,diag)
            m=xt.extract_brep(t)
            diag.update(desc(m))
            del m,t
        except Exception as e:
            diag['parse_error']=type(e).__name__
        gc.collect()
    if i%10==0:dump()
dump()
