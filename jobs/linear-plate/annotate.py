import numpy as np
from PIL import Image,ImageDraw
# Only geometry and technical instructions, no title block attribution.
entities=[]
def index_entities():
    for e in M:
        a=e.dxf
        t=e.dxftype()
        if t=='LINE':
            x,y=a.start.x,a.start.y
            u,v=a.end.x,a.end.y
        elif t in ('CIRCLE','ARC','ELLIPSE'):
            x,y=a.center.x,a.center.y
            u=x;v=y
        elif t in ('TEXT','MTEXT','INSERT'):
            x,y=a.insert.x,a.insert.y
            u=x;v=y
        elif t=='DIMENSION' and a.hasattr('text_midpoint'):
            x,y=a.text_midpoint.x,a.text_midpoint.y
            u=x;v=y
        elif t=='LWPOLYLINE' and len(e):
            ps=e.get_points('xy')
            x,y=ps[0];u,v=ps[-1]
        elif t=='SPLINE' and len(e.control_points):
            x,y=e.control_points[0][:2];u,v=e.control_points[-1][:2]
        else: continue
        entities.append((e,float(x),float(y),float(u),float(v)))
index_entities()
bounds=np.array([[x,y,u,v] for _,x,y,u,v in entities])

from collections import defaultdict
from ezdxf.math import Vec2
def a3(i,j):
    l,b=44893.58284624174+470*(j-1),26875.600160227337-2000*i
    return (l,b,l+420,b+297)
def pick(rect):
    l,b,r,t=rect
    return [entities[i][0] for i in np.flatnonzero((bounds[:,0]>=l-.001)&(bounds[:,1]>=b-.001)&(bounds[:,0]<=r+.001)&(bounds[:,1]<=t+.001))]
def geo(e):
    t=e.dxftype();a=e.dxf
    if t=='LINE':return [Vec2(a.start),Vec2(a.end)]
    if t=='CIRCLE':
        c=Vec2(a.center)
        return [c+Vec2(p)*a.radius for p in [(1,0),(-1,0),(0,1),(0,-1)]]
    if t=='ARC':return [Vec2(v) for v in e.vertices([a.start_angle,a.end_angle]+list(e.angles(41)))]
    if t in ('ELLIPSE','SPLINE','LWPOLYLINE'):
        import ezdxf.path
        return [Vec2(p) for p in ezdxf.path.make_path(e).flattening(.01)]
    return []
def bboxpts(ps):
    return (min(p.x for p in ps),min(p.y for p in ps),max(p.x for p in ps),max(p.y for p in ps))
def hit(a,b,g=0):
    return a[0]<=b[2]+g and a[1]<=b[3]+g and b[0]<=a[2]+g and b[1]<=a[3]+g
def mix(a,b):
    return min(a[0],b[0]),min(a[1],b[1]),max(a[2],b[2]),max(a[3],b[3])
def collect(rows):
    views=[];markers=[]
    for e in rows:
        if e.dxftype()=='INSERT' and 'CadAider' in e.dxf.name: markers.append((Vec2(e.dxf.insert),e.dxf.name))
        if e.dxf.layer!='DRAWING':continue
        points=geo(e)
        if not points:continue
        r=bboxpts(points);group=[(e,points)]
        while True:
            near=next((v for v in views if hit(v[0],r,.25)),None)
            if not near: break
            views.remove(near);r=mix(r,near[0]);group+=near[1]
        views.append((r,group))
    return sorted(views,key=lambda e:(e[0][0],e[0][1])),markers
def localbb(a,rect):return [round(v-rect[k%2],3) for k,v in enumerate(a)]
sheets={}
for i in range(1,11):
    for j in range(1,33):
        rect=a3(i,j);rows=pick(rect)
        if not rows:continue
        nums=[e.plain_text().strip() for e in rows if e.dxftype() in ('TEXT','MTEXT') and 'HJGZ' in e.plain_text()]
        if not nums:continue
        if any(e.dxftype()=='DIMENSION' for e in rows):continue
        key='%02d-%02d'%(i,j);views,markers=collect(rows)
        scales=[e.plain_text().strip() for e in rows if e.dxftype() in ('TEXT','MTEXT') and re.fullmatch(r'\d+:\d+',e.plain_text().strip())]
        assert '1:1' in scales,key
        sheets[key]=(rect,views,markers,rows)
assert len(sheets)==167,len(sheets)
diag={}
for key,(rect,vs,ms,rs) in sheets.items():
    diag[key]=[localbb(r,rect)+[dict(Counter(e.dxftype() for e,_ in g))] for r,g in vs]
(out/'groups.json').write_text(json.dumps(diag,separators=(',',':')))

probe=work/'preserve.dxf'
doc.saveas(probe)
dwg=convert(probe,work/'copy','DWG')
assert dwg.read_bytes()[:6]==b'AC1021'
reopened=ezdxf.readfile(convert(dwg,work/'round','DXF'))
print('Unedited roundtrip',len(reopened.modelspace()),len(reopened.blocks))
(out/'roundtrip.json').write_text(json.dumps([summary(M),summary(reopened.modelspace())]))
