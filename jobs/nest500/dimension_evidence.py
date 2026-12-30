"""Compare extension-line origins with the actual orthographic extents."""
import math,json,re

def check(docs,audit,out):
    matches=[]
    histogram={}
    scopes={}
    notes={}
    for role,doc in docs.items():
        dims=list(doc.modelspace().query('DIMENSION'))
        histogram[role]=len(dims)
        details=[]
        for e in dims:
            if e.dimtype not in (0,1):continue
            a,b=e.dxf.defpoint2,e.dxf.defpoint3
            axis=0 if abs(a.x-b.x)>abs(a.y-b.y) else 1
            if e.dimtype==0:
                ang=math.radians(e.dxf.get('angle',0))
                axis=int(abs(math.sin(ang))>abs(math.cos(ang)))
            va,vb=sorted([a[axis],b[axis]])
            raw=e.dxf.get('text','').strip()
            value=float(e.get_measurement())
            details.append(dict(handle=e.dxf.handle,value=value,override=raw not in ('','<>')))
            if role!='parts':continue
            for row in audit:
                for view,direction in ([(0,1),(1,1)] if row['view']==2 else [(1,0),(2,1)]):
                    if direction!=axis:continue
                    bounds=row['projection_bounds'][view]
                    if max(abs(va-bounds[axis]),abs(vb-bounds[axis+2]))>.03:continue
                    if not all(bounds[1-axis]-.1<=p[1-axis]<=bounds[3-axis]+.1 for p in (a,b)):continue
                    matches.append(dict(key=row['key'],view=view,handle=e.dxf.handle,
                        estimate=row['th'],measurement=value,override=raw not in ('','<>'),
                        compatible=abs(value-row['th'])<.01 and raw in ('','<>')))
        scopes[role]=dict(linear=len(details),overridden=sum(r['override'] for r in details),
            sample_dimensions=details if role=='sample' else [])
        pattern=re.compile(r'(?:板厚|料厚|厚度|厚|毛坯|下料|THK|THICKNESS|T\s*=)\s*[:：=]?\s*\d+(?:\.\d+)?',re.I)
        hits=[]
        for space in doc.blocks:
            for e in space:
                if e.dxftype() not in ('TEXT','MTEXT','ATTRIB','ATTDEF','INSERT'):continue
                for q in (e.attribs if e.dxftype()=='INSERT' else [e]):
                    for token in pattern.findall(q.plain_text() if q.dxftype()=='MTEXT' else q.dxf.text):
                        hits.append([q.dxf.handle,token])
        notes[role]=hits
    supported=sorted(set(r['key'] for r in matches if r['compatible']))
    result=dict(dimensions=histogram,linear=scopes,notes=notes,records=matches,supported=supported,
        remaining=sorted(set(r['key'] for r in audit)-set(supported)),release=False,
        scope='Aligned extension limits only. A finished projection or a matching measurement does not specify rough stock allowance.')
    (out/'dimensions-evidence.json').write_text(json.dumps(result,ensure_ascii=False))
