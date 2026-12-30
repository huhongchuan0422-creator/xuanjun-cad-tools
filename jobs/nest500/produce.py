from tighten import tighten
from shapely.geometry import Point
import csv
import itertools
outdoc=ezdxf.new('R2007',setup=True);outdoc.units=4;ms=outdoc.modelspace()
for name,color in [('STOCK',1),('CUT',7),('ID_REF',3),('STATUS',2)]:
    outdoc.layers.add(name,color=color)
for name in ['ID_REF']:outdoc.layers.get(name).dxf.plot=0
boards=[];layout=[];failed=[]
def label(text,x,y,h=4,layer='STATUS'):
    ms.add_text(text,dxfattribs={'height':h,'layer':layer}).set_placement((x,y))
def place(s,ang,x,y):
    s=af.rotate(s,ang,origin=(0,0))
    return af.translate(s,x-s.bounds[0],y-s.bounds[1])
def loop(s,layer):
    ms.add_lwpolyline(list(s.exterior.coords)[:-1],close=True,dxfattribs={'layer':layer})
from links import connect
import io
seed=work/'seed.csv'
run(['curl','--retry','3','-fsSL','https://raw.githubusercontent.com/huhongchuan0422-creator/xuanjun-cad-tools/b7fedd31d0fcac324c22774f3e37677258dafc0d/Nesting.csv','-o',seed],180)
assert hashlib.sha256(seed.read_bytes()).hexdigest()=='e155c1a1e4b6f2cc5770156f8944844cbb17c0ce73d3b942227b119a58796e1e'
prior={row['ID']:row for row in csv.DictReader(io.StringIO(seed.read_text(encoding='utf-8-sig')))}
paths=[];connections=[]
margins=(14,10,10,14)
assert len(ref['boards'])==2
for b in ref['boards']:
    assert all(abs(a-v)<.001 for a,v in zip(b['margins_mm'],margins))
outdoc.layers.add('GUIDE_REF',color=8)
outdoc.layers.get('GUIDE_REF').dxf.plot=0
targets=[];hole_targets=[]
assert len(audit)==107 and len(items)==170
for (t,mat),q in sorted(parts.items()):
    margin=10
    def height(placements):
        return max(place(dict(q)[k],*pos).bounds[3] for k,pos in placements.items())
    gap=.2
    old={k:(int(float(prior[k]['ANGLE'])),float(prior[k]['X']),float(prior[k]['Y'])) for k,p in q}
    groups=[tighten(q,old.copy(),gap)]
    before=height(old)
    for num,group in enumerate(groups,1):
        bi=len(boards);x0=460*(bi%4);y0=-588*(bi//4)
        loop(box(x0,y0,x0+400,y0+500),'STOCK')
        loop(box(x0+14,y0+10,x0+390,y0+486),'GUIDE_REF')
        loop(box(x0+384,y0+10,x0+390,y0+26),'GUIDE_REF')
        label(mat+'   T=%g mm   500 x 400   %02d/%02d   QTY %d'%(t,num,len(groups),len(group)),x0,y0+516,7)
        label(('GAP %g    L14 B10 R10 T14    '%gap)+'REVIEW ONLY   /   1:1 mm   /   CHECK THICKNESS & KERF',x0,y0-16,5)
        done=[];area=0
        for uid,(ang,x,y) in group.items():
            x+=x0;y+=y0
            key,_,orig,cs,mir,obs=items[uid]
            s=place(dict(q)[uid],ang,x,y)
            assert box(x0+13.999,y0+9.999,x0+390.001,y0+486.001).covers(s)
            assert s.distance(box(x0+384,y0+10,x0+390,y0+26))>=gap-.0001
            assert all(s.distance(o)>=gap-.0001 for o in done)
            done.append(s);targets.append((uid,s,bi));area+=s.area

            p=s.representative_point()
            label(uid,p.x-6,p.y-.75,1.45,'ID_REF')
            layout.append([uid,mat,t,bi+1,ang,mir,round(x-x0,4),round(y-y0,4),0])
        try:
            perimeter,details=connect(dict(zip(group,done)),gap)
            assert details['link_count']==len(done)-1
            assert perimeter.distance(box(x0+384,y0+10,x0+390,y0+26))>=gap-.0001
            paths.append(perimeter);connections.append(details)
            loop(perimeter,'CUT')
        except Exception as error:
            failed.append([bi+1,t,str(error)])
        boards.append(dict(before=round(before,4),after=round(height(group),4),margin=margin,gap=gap,grade=mat,thickness=t,index=num,pieces=len(group),area=round(area,2),utilization=round(area/2000,3),x=x0,y=y0))
    (out/'layout-progress.json').write_text(json.dumps(dict(boards=boards,failed=failed)))
(out/'connections.json').write_text(json.dumps(connections,default=float))
assert not failed,failed
with (out/'Nesting.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.writer(f);w.writerow(['ID','GRADE','T','BOARD','ANGLE','MIRROR','X','Y','REFERENCE_CIRCLES']);w.writerows(layout)
source=work/'EDM-500x400-R5-review.dxf';outdoc.saveas(source)
dwg=convert(source,work/'final','DWG')
assert dwg.read_bytes()[:6]==b'AC1021'
opened=ezdxf.readfile(convert(dwg,work/'check','DXF'))
check=opened.modelspace()
cuts=[Polygon(list(e.get_points('xy'))) for e in check.query('LWPOLYLINE[layer=="CUT"]')]
assert len(cuts)==len(boards) and all(s.is_valid for s in cuts)
assert all(s.distance(o)>=min(b["gap"] for b in boards)-.001 for s,o in itertools.combinations(cuts,2))
assert {row[0] for row in layout}==set(items) and len(layout)==len(items)
from shapely.strtree import STRtree
tree=STRtree(cuts)
seen=set()
for uid,expected in enumerate(paths):
    matches=[i for i in tree.query(expected) if expected.hausdorff_distance(cuts[i])<.001 and abs(expected.area-cuts[i].area)<.001]
    assert len(matches)==1 and matches[0] not in seen,uid
    seen.add(matches[0])
assert len(seen)==len(cuts)==25
assert len(boards)==len(parts)==25
from shapely.geometry import LineString


assert not list(check.query('CIRCLE ARC')) and all(e.closed for e in check.query('LWPOLYLINE[layer=="CUT"]'))
assert all(len(row['title']['numbers']) for row in audit)
for i,b in enumerate(boards):
    batch=[s for _,s,bi in targets if bi==i]
    assert all(s.difference(cuts[tree.nearest(paths[i])]).area<1e-5 for s in batch)
    ids=[uid for uid,_,bi in targets if bi==i]
    b['nearest_mm']={k:min((x.distance(y) for j,y in enumerate(batch) if idx!=j),default=None) for idx,(k,x) in enumerate(zip(ids,batch))}
    b['apart']=[k for k,z in b['nearest_mm'].items() if z is not None and abs(z-.2)>.0001]
    shell=cuts[tree.nearest(paths[i])].boundary.buffer(.00001)
    for link in connections[i]['links']:
        for rail in link['rails']:
            assert LineString(rail).difference(shell).length<.00001
    b['minimum_gap']=min((a.distance(c) for a,c in itertools.combinations(batch,2)),default=None)
    u,v=b['x'],b['y']
    b['margins']=[min(s.bounds[0]-u for s in batch),min(s.bounds[1]-v for s in batch),min(u+400-s.bounds[2] for s in batch),min(v+500-s.bounds[3] for s in batch)]
    assert all(d>=l-.0001 for d,l in zip(b['margins'],margins))
    assert all(s.distance(box(u+384,v+10,u+390,v+26))>=b['gap']-.0001 for s in batch)
    b['edge']=min(min(a.bounds[0]-b['x'],a.bounds[1]-b['y'],400+b['x']-a.bounds[2],500+b['y']-a.bounds[3]) for a in batch)
    assert b['minimum_gap'] is None or b['minimum_gap']>=b['gap']-.0001
    assert b['edge']>=b['margin']-.0001
(out/'distance.json').write_text(json.dumps(boards))
report=dict(holes=len(hole_targets),title_exceptions=title_report['exceptions'],release=False,boards=boards,qty=len(layout),failed=failed,sha256=hashlib.sha256(dwg.read_bytes()).hexdigest(),bytes=dwg.stat().st_size)
(out/'checked.json').write_text(json.dumps(report))
shutil.copy2(dwg,out/dwg.name)
preview(opened,[(str(i+1)+' T='+str(b['thickness']),b['x'],b['y'],b['x']+400,b['y']+500) for i,b in enumerate(boards)],4,360,460,'nest')




exec((here/'overview.py').read_text(encoding='utf-8-sig'))





