from pathlib import Path
import os
assert os.getenv('RUNNER_ENVIRONMENT')=='github-hosted'
src=Path('jobs/linear-plate/ci.py').read_text(encoding='utf-8-sig')
exec(src[:src.index("f=P('inputs")]+src[src.index('here=P('):src.index('def fallback')])
exe,env=fetch()
run([sys.executable,'-m','pip','install','-q','ezdxf==1.4.3','shapely==2.1.2','rectpack==0.2.2','pillow==11.3.0'],140)
import ezdxf
from ezdxf import bbox
docs={}
for name,digest in [('sample','e76fdcfae602ecae0b9d7d580391d69a172584ceee120491e610cb0ab230d9bb'),('parts','993d63891aaa6e51eff510663e0f8e7b3ff6ab52f35ca8558e8eb68914cf68bd')]:
    file=here/(name+'.dwg')
    assert hashlib.sha256(file.read_bytes()).hexdigest()==digest
    doc=docs[name]=ezdxf.readfile(convert(file,work/name,'DXF'))
    m=doc.modelspace()
    data=dict(types=Counter(e.dxftype() for e in m),layers=Counter(e.dxf.layer for e in m),units=doc.units)
    data['labels']=[]
    data['objects']=[]
    cache=bbox.Cache()
    for e in m:
        t=e.dxftype()
        if t in ('TEXT','MTEXT','ATTDEF'):
            data['labels'].append([e.plain_text() if t=='MTEXT' else e.dxf.text,*list(e.dxf.insert)[:2]])
        if t in ('LINE','CIRCLE','ARC','INSERT','SPLINE','LWPOLYLINE','POLYLINE','ELLIPSE'):
            b=bbox.extents([e],cache=cache)
            if b.has_data:data['objects'].append([t,e.dxf.layer,e.dxf.handle,*[round(x,4) for x in (b.extmin.x,b.extmin.y,b.extmax.x,b.extmax.y)],e.dxf.get('name') if t=='INSERT' else ''])
    (out/(name+'.json')).write_text(json.dumps(data,ensure_ascii=False))
if (here/'layout.py').exists():exec((here/'layout.py').read_text(encoding='utf-8-sig'))

