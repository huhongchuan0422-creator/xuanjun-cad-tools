from pack import pack
from shapely.geometry import Point
import csv
import itertools
outdoc=ezdxf.new('R2007',setup=True);outdoc.units=4;ms=outdoc.modelspace()
for name,color in [('STOCK',1),('CUT',7),('HOLE_REF',4),('ID_REF',3),('STATUS',2)]:
    outdoc.layers.add(name,color=color)
for name in ['ID_REF','HOLE_REF']:outdoc.layers.get(name).dxf.plot=0
boards=[];layout=[];failed=[]
def label(text,x,y,h=4,layer='STATUS'):
    ms.add_text(text,dxfattribs={'height':h,'layer':layer}).set_placement((x,y))
def place(s,ang,x,y):
    s=af.rotate(s,ang,origin=(0,0))
    return af.translate(s,x-s.bounds[0],y-s.bounds[1])
def loop(s,layer):
    ms.add_lwpolyline(list(s.exterior.coords)[:-1],close=True,dxfattribs={'layer':layer})
from compact import compact
import urllib.request,io
url='https://raw.githubusercontent.com/huhongchuan0422-creator/xuanjun-cad-tools/0b8ada9b63b41225f0a9c7dcc0e1579172c2b225/Nesting.csv'
seed=urllib.request.urlopen(url,timeout=45).read()
assert hashlib.sha256(seed).hexdigest()=='ee435cf6e52a88e5c0bc971a1ed884f863a9a19c26c78d1ab06b0d89babe2d78'
prior={row['ID']:row for row in csv.DictReader(io.StringIO(seed.decode('utf-8-sig')))}
assert set(prior)==set(items) and len(audit)==107 and len(items)==170
targets=[];hole_targets=[]
for (t,mat),q in sorted(parts.items()):
    margin,gap=(6,.805) if len(q)==59 else (10,1)
    start={k:(int(float(prior[k]['ANGLE'])),float(prior[k]['X']),float(prior[k]['Y'])) for k,p in q}
    assert all(prior[k]['GRADE']==mat and float(prior[k]['T'])==t for k,p in q)
    def height(placements):
        return max(place(dict(q)[k],*pos).bounds[3] for k,pos in placements.items())
    before=height(start)
    candidate=compact(q,dict(start),margin,gap)
    assert set(candidate)==set(start)
    choices=[start,candidate]
    if len(q)<40:
        fresh=pack(q,margin=margin,gap=gap)
        if len(fresh)==1:choices+=fresh
    groups=[min(choices,key=height)]
    for num,group in enumerate(groups,1):
        bi=len(boards);x0=460*(bi%4);y0=-588*(bi//4)
        loop(box(x0,y0,x0+400,y0+500),'STOCK')
        label(mat+'   T=%g mm   500 x 400   %02d/%02d   QTY %d'%(t,num,len(groups),len(group)),x0,y0+516,7)
        label(('GAP %g   EDGE %g    '%(gap,margin))+'REVIEW ONLY   /   1:1 mm   /   CHECK THICKNESS & KERF',x0,y0-16,5)
        done=[];area=0
        for uid,(ang,x,y) in group.items():
            x+=x0;y+=y0
            key,_,orig,cs,mir,obs=items[uid]
            s=place(dict(q)[uid],ang,x,y)
            assert box(x0+margin-.001,y0+margin-.001,x0+400-margin+.001,y0+500-margin+.001).covers(s)
            assert all(s.distance(o)>=gap-.0001 for o in done)
            done.append(s);targets.append((uid,s,bi));area+=s.area
            loop(s,'CUT')
            p=s.representative_point()
            label(uid,p.x-6,p.y-.75,1.45,'ID_REF')
            src=af.rotate(af.scale(orig,-1 if mir else 1,1,origin=(0,0)),ang,origin=(0,0))
            holes=set()
            for e in cs:
                u,v,*_=e.ocs().to_wcs(e.dxf.center)
                z=af.rotate(Point(-u if mir else u,v),ang,origin=(0,0))
                center=(z.x+x-src.bounds[0],z.y+y-src.bounds[1])
                if s.contains(Point(center)):holes.add((*center,e.dxf.radius))
            for u,v,rad in holes:hole_targets.append((u,v,rad));ms.add_circle((u,v),rad,dxfattribs={'layer':'HOLE_REF'})
            layout.append([uid,mat,t,bi+1,ang,mir,round(x-x0,4),round(y-y0,4),len(holes)])
        boards.append(dict(before=round(before,4),after=round(height(group),4),margin=margin,gap=gap,grade=mat,thickness=t,index=num,pieces=len(group),area=round(area,2),utilization=round(area/2000,3),x=x0,y=y0))
    (out/'layout-progress.json').write_text(json.dumps(dict(boards=boards,failed=failed)))
with (out/'Nesting.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.writer(f);w.writerow(['ID','GRADE','T','BOARD','ANGLE','MIRROR','X','Y','REFERENCE_CIRCLES']);w.writerows(layout)
source=work/'EDM-500x400-R3-review.dxf';outdoc.saveas(source)
dwg=convert(source,work/'final','DWG')
assert dwg.read_bytes()[:6]==b'AC1021'
opened=ezdxf.readfile(convert(dwg,work/'check','DXF'))
check=opened.modelspace()
cuts=[Polygon(list(e.get_points('xy'))) for e in check.query('LWPOLYLINE[layer=="CUT"]')]
assert len(cuts)==len(layout) and all(s.is_valid for s in cuts)
assert all(s.distance(o)>=min(b["gap"] for b in boards)-.001 for s,o in itertools.combinations(cuts,2))
assert {row[0] for row in layout}==set(items) and len(layout)==len(items)
from shapely.strtree import STRtree
tree=STRtree(cuts)
seen=set()
for uid,expected,bi in targets:
    matches=[i for i in tree.query(expected) if expected.hausdorff_distance(cuts[i])<.001 and abs(expected.area-cuts[i].area)<.001]
    assert len(matches)==1 and matches[0] not in seen,uid
    seen.add(matches[0])
assert len(seen)==len(cuts)==170
assert len(boards)==len(parts)==25
from collections import Counter
def circle_id(x,y,r):return tuple(round(float(v),5) for v in (x,y,r))
actual_holes=Counter(circle_id(*list(e.dxf.center)[:2],e.dxf.radius) for e in check.query('CIRCLE[layer=="HOLE_REF"]'))
assert actual_holes==Counter(circle_id(*pt) for pt in hole_targets)
assert all(len(row['title']['numbers']) for row in audit)
for i,b in enumerate(boards):
    batch=[cuts[tree.nearest(expected)] for _,expected,bi in targets if bi==i]
    b['minimum_gap']=min((a.distance(c) for a,c in itertools.combinations(batch,2)),default=None)
    b['edge']=min(min(a.bounds[0]-b['x'],a.bounds[1]-b['y'],400+b['x']-a.bounds[2],500+b['y']-a.bounds[3]) for a in batch)
    assert b['minimum_gap'] is None or b['minimum_gap']>=b['gap']-.0001
    assert b['edge']>=b['margin']-.0001
report=dict(holes=len(hole_targets),title_exceptions=title_report['exceptions'],release=False,boards=boards,qty=len(layout),failed=failed,sha256=hashlib.sha256(dwg.read_bytes()).hexdigest(),bytes=dwg.stat().st_size)
(out/'checked.json').write_text(json.dumps(report))
shutil.copy2(dwg,out/dwg.name)
preview(opened,[(str(i+1)+' T='+str(b['thickness']),b['x'],b['y'],b['x']+400,b['y']+500) for i,b in enumerate(boards)],4,360,460,'nest')




exec((here/'overview.py').read_text(encoding='utf-8-sig'))

