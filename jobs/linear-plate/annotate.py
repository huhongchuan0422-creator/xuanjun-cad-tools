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

# All geometry retained on its source layers. New dimensions are switchable.
DLY='D-PLATE-2007'
if DLY not in doc.layers:doc.layers.add(DLY,color=4)
def circles(rows,r):
    rings=defaultdict(list)
    for e in rows:
        if e.dxftype() not in ('CIRCLE','ARC') or e.dxf.layer not in ('DRAWING','HIDDEN'):continue
        a=e.dxf;p=Vec2(a.center)
        if not(r[0]-.1<=p.x<=r[2]+.1 and r[1]-.1<=p.y<=r[3]+.1):continue
        k=(round(p.x,3),round(p.y,3),round(a.radius,4))
        rings[k].append(e)
    found=[]
    for k,ee in rings.items():
        arcs=[];closed=False
        for e in ee:
            if e.dxftype()=='CIRCLE':closed=True;break
            a=e.dxf.start_angle%360;b=e.dxf.end_angle%360
            if b<a:arcs.extend([(a,360),(0,b)])
            else:arcs.append((a,b))
        last=-1;total=0
        for a,b in sorted(arcs):
            total+=max(0,b-max(last,a));last=max(last,b)
        if closed or total>359.98:
            e=ee[0];p=Vec2(e.dxf.center)
            vis=any(e.dxf.layer=='DRAWING' for e in ee)
            if e.dxf.radius>.08:found.append((p,e.dxf.radius,vis))
    return sorted(found,key=lambda a:(a[0].x,a[0].y,a[1]))
def unique(vals,eps=.035):
    a=[]
    for x in sorted(vals):
        if not a or x-a[-1]>eps:a.append(x)
    return a
def inrect(p,r,g=0):
    return r[0]-g<=p.x<=r[2]+g and r[1]-g<=p.y<=r[3]+g
def vswap(p,axis):
    return (p.x,p.y) if axis==0 else (p.y,p.x)
def vpt(x,y,axis):
    return Vec2(x,y) if axis==0 else Vec2(y,x)
def sides(r,axis):
    return (r[0],r[2],r[1],r[3]) if not axis else (r[1],r[3],r[0],r[2])
def f2(x):
    return ('%.3f'%x).rstrip('0').rstrip('.')

import itertools, math, copy, re
from ezdxf.math import Vec2
from collections import defaultdict
# Local annotation layout in sheet coordinates. Use 2.5 high text at 1:1.
TOL=.02
ov={'dimlfac':1.,'dimscale':1.,'dimdec':3,'dimtxt':2.5,'dimexo':.9,'dimexe':1.35,'dimgap':.72,'dimasz':1.85,'dimtad':1,'dimzin':8,'dimpost':'','dimtih':0,'dimtoh':0,'dimdsep':46}
def vect(v):
    return [round(v.x,5),round(v.y,5)]
def bbcent(x,y,dx,dy):
    return (x-dx/2,y-dy/2,x+dx/2,y+dy/2)
def centerof(r):
    return Vec2((r[0]+r[2])/2,(r[1]+r[3])/2)
def bbline(a,b):
    return bboxpts([a,b])
def xline(p,q,r,slack=0):
    return hit(bbline(p,q),r,slack)
def segment_cross(p,q,r,g=0):
    # Liang-Barsky against expanded label bounds
    if not hit(bbline(p,q),r,g):return False
    lo=0.;hi=1.
    for i in range(2):
        d=q[i]-p[i]
        if abs(d)<1e-9:
            if p[i]<r[i]-g or p[i]>r[i+2]+g:return False
        else:
            u,v=(r[i]-g-p[i])/d,(r[i+2]+g-p[i])/d
            lo=max(lo,min(u,v));hi=min(hi,max(u,v))
    return lo<hi
records=[];reviews=[];stats=defaultdict(Counter);details={};gaps=[];seenmarkers=[]
def labelbox(e):
    # Geometry-block text uses middle-center anchoring on the dimensions rendered here.
    a=e.dxf
    p=Vec2(a.insert)
    if e.dxftype()=='TEXT' and a.hasattr('align_point'):p=Vec2(a.align_point)
    h=a.char_height if e.dxftype()=='MTEXT' else a.height
    text=e.plain_text().replace('%%c','Ø').replace('%%C','Ø')
    w=max(h,h*sum(.35 if c in ('.',',') else .94 if c in ('Ø','⌀','Φ','∅') else .71 for c in text))
    deg=e.get_rotation() if e.dxftype()=='MTEXT' else a.rotation
    c=abs(math.cos(math.radians(deg)));s=abs(math.sin(math.radians(deg)))
    return bbcent(p.x,p.y,w*c+h*s,h*c+w*s),text
def mk_linear(p,q,axis,base):
    return M.add_linear_dim(base=base,p1=p,p2=q,angle=axis*90,dimstyle='SC-1$0',override=dict(ov),dxfattribs={'layer':DLY})
def mk_diam(c,r,base,count):
    return M.add_diameter_dim(center=c,radius=r,location=base,text=('%dx<>'%count if count>1 else '<>'),dimstyle='SC-1',override={**ov,'dimtoh':1,'dimtad':0,'dimtmove':1,'dimtofl':0,'dimcen':0.0},dxfattribs={'layer':DLY})
def dimparts(o):
    o.render()
    d=o.dimension
    g=d.get_geometry_block()
    assert g is not None
    txt=list(g.query('MTEXT TEXT'))
    assert len(txt)==1,(d.dxf.handle,len(txt))
    return d,labelbox(txt[0])
def register(d,kind,slot,p,q,ax,val,lab,txt):
    rects.append(lab)
    stats[key][kind]+=1
    records.append([key,kind,slot,d.dxf.handle,vect(p),vect(q),ax,round(val,6),txt,localbb(lab,rect)])
def anchor(gr,axis,end,sgn):
    pts=[p for e,ps in gr if e.dxftype()!='CIRCLE' for p in ps]
    pts=[p for p in pts if abs(p[axis]-end)<.001]
    if not pts:pts=[p for e,ps in gr for p in ps if abs(p[axis]-end)<.001]
    return max(pts,key=lambda p:p[1-axis]*sgn) if pts else None
def usable(box,g=.25):
    return (box[0]>page[0] and box[1]>page[1] and box[2]<page[2] and box[3]<page[3]
            and not any(hit(box,r,g) for r in obstacles))
def nearby(box,margin=.75):
    return any(hit(r,box,margin) for r in rects)
def pathscore(paths,lab):
    return sum(segment_cross(p,q,r,.4) for p,q in paths for r in rects)*38+sum(segment_cross(p,q,lab,.32) for p,q in paths_so_far)*34
def linear(slot,kind,axis,start,finish,pref,dist,replaceends=(False,False)):
    r,g=views[slot]
    a,b,y0,y1=sides(r,axis)
    val=abs(finish[axis]-start[axis])
    if val<.15:return False
    best=None
    for sign in (pref,-pref):
        p=anchor(g,axis,start[axis],sign) if replaceends[0] else start
        q=anchor(g,axis,finish[axis],sign) if replaceends[1] else finish
        if p is None or q is None:continue
        if q[axis]<p[axis]:p,q=q,p
        for i,off in enumerate(dict.fromkeys([dist,dist+7,dist+14,dist+21,dist+28,10,17,24,31,38,45,52])):
            v=(y1 if sign>0 else y0)+off*sign
            t,u=vpt(p[axis],v,axis),vpt(q[axis],v,axis)
            c=(p[axis]+q[axis])/2
            w=2.5*sum(.35 if s=='.' else .71 for s in f2(val))+.4
            # Small dimensions are offset automatically. Select an uncluttered side.
            small=val<w+2*ov['dimasz']+1.2
            neartext=3.34 if small else 1.97
            loc=vpt(c,v+(1 if axis==0 else -1)*neartext,axis)
            box=bbcent(loc.x,loc.y,3.0 if axis else w, w if axis else 3.0)
            lane=bbline(t,u)
            if not usable(box,1.1) or not usable(lane,1.1) or nearby(box,1):continue
            if any(hit(lane,bx,.3) and (abs(bx[axis]-lane[axis+2])>.12 and abs(bx[axis+2]-lane[axis])>.12) for bx in lanes):continue
            paths=[(t,u),(p,t),(q,u)]
            score=i*1.6+(13 if sign!=pref else 0)+pathscore(paths,box)
            if any(segment_cross(z,w0,rr,.35) for z,w0 in paths for rr in others[slot]):score+=100
            if best is None or score<best[0]:best=(score,p,q,t,paths,lane)
            if score==0:break
        if best is not None and best[0]==0:break
    if best is None:
        gaps.append([key,slot,kind,axis,round(val,4)])
        return False
    _,p,q,t,paths,lane=best
    d,(lab,txt)=dimparts(mk_linear(p,q,axis,t))
    register(d,kind,slot,p,q,axis,val,lab,txt)
    lanes.append(lane);paths_so_far.extend(paths)
    return True
def overall(slot,axis,sgn,dist):
    r,g=views[slot];a,b,v,w=sides(r,axis)
    linear(slot,'overall',axis,vpt(a,v,axis),vpt(b,w,axis),sgn,dist,(True,True))
def holechain(slot,axis,points,sign):
    r,g=views[slot];a,b,y0,y1=sides(r,axis)
    vv=unique(p[axis] for p in points if a+1.9<p[axis]<b-1.9)
    if not vv:return
    low=vv[0]-a;high=b-vv[-1]
    reverse=low<6 and high>=6
    vals=vv[::-1] if reverse else vv
    ref=vpt(b if reverse else a,y0,axis)
    for j,x in enumerate(vals):
        dest=max((p for p in points if abs(p[axis]-x)<.036),key=lambda p:p[1-axis]*sign)
        if abs(ref[axis]-x)<5.6 and len(vv)>1:
            # For close hole spacing place a separate ordinate from an outer edge.
            near=vpt(a if x-a>b-x else b,y0,axis)
            linear(slot,'location',axis,near,dest,sign,19,(True,False))
        else:
            linear(slot,'location',axis,ref,dest,sign,11,(j==0,False))
        ref=dest
def diameter(slot,group):
    count=len({(round(p.x,2),round(p.y,2)) for p,d,v in group})
    # One measured callout for identical circles in a projection.
    r,g=views[slot]
    best=None
    for p,rad,vis in group:
        for orient in [1,-1]:
            for sy in [1,-1]:
                for delta in [9,16,23,30]:
                    for mode in (0,1):
                        if not mode:
                            x=p.x+orient*(rad+delta*.77)
                            y=r[3]+delta if sy>0 else r[1]-delta
                        else:
                            x=r[2]+delta if orient>0 else r[0]-delta
                            y=p.y+sy*(rad+delta*.55)
                        q=Vec2(x,y);v=q-p
                        if v.magnitude<=rad+2:continue
                        tip=p+v.normalize(rad)
                        span=(len(f2(2*rad))+1+(len(str(count))+1 if count>1 else 0))*1.95+3
                        box=bbcent(x+orient*(span/2+.8),y,span+3,4.3)
                        if not usable(box,1.3) or nearby(box,1.1):continue
                        if any(segment_cross(tip,q,a,.65) for a in others[slot]):continue
                        score=pathscore([(tip,q)],box)+v.magnitude*.27+delta*.06+(4 if not vis else 0)
                        if any(hit(box,b,.8) for b in lanes):score+=30
                        for z,rr in allrings[slot]:
                            if z.distance(p)<.03:continue
                            if segment_cross(tip,q,bbcent(z.x,z.y,2*rr,2*rr),.2):score+=18
                        if best is None or score<best[0]:best=(score,p,q,rad,tip)
    if best is None:
        gaps.append([key,slot,'diameter',2,round(group[0][1]*2,4)])
        return
    _,p,q,rad,tip=best
    d,(lab,txt)=dimparts(mk_diam(p,rad,q,count))
    register(d,'diameter',slot,p,q,2,rad*2,lab,txt)
    paths_so_far.append((tip,q))

for key,(rect,vs,ms,rs) in sheets.items():
    assert len(vs)==3
    s=sorted(vs,key=lambda z:centerof(z[0]).x)
    front,lower=sorted(s[:2],key=lambda z:-centerof(z[0]).y)
    views=[front,lower,s[2]]
    rects=[];paths_so_far=[];lanes=[]
    page=(rect[0]+27,rect[1]+7,rect[2]-7,rect[3]-7)
    obstacles=[a for a,g in views]+[(rect[0]+233,rect[1],rect[2],rect[1]+70)]
    others=[[a for j,(a,g) in enumerate(views) if j!=k]+[obstacles[-1]] for k in range(3)]
    allrings=[];todos=[];extra=[]
    for slot,(r,group) in enumerate(views):
        rings=circles(rs,r)
        allrings.append([(p,d) for p,d,v in rings])
        holelist=[];diams=defaultdict(list)
        for p,d,vis in rings:
            if not (r[0]-.01<=p.x-d and r[1]-.01<=p.y-d and r[2]+.01>=p.x+d and r[3]+.01>=p.y+d):continue
            holelist.append(p)
            diams[round(2*d,3)].append((p,d,vis))
        for pos,mark in ms:
            if inrect(pos,r,.1):
                hitmark=any(pos.distance(z)<.03 for z in holelist)
                seenmarkers.append([key,'背面' in mark,hitmark])
                if not hitmark:holelist.append(pos)
        if holelist:
            todos.append((slot,holelist,diams))
        for ax in (0,1):
            a,b,y0,y1=sides(r,ax)
            if slot==1 and ax==0 or slot==2 and ax==1:continue
            for e,pts in group:
                if e.dxftype()!='LINE':continue
                p,q=pts
                if abs(p[ax]-q[ax])>.002 or min(p[ax]-a,b-p[ax])<2.9:continue
                length=p.distance(q)
                if length<4:continue
                gaplow=min(p[1-ax],q[1-ax])-y0
                gaphigh=y1-max(p[1-ax],q[1-ax])
                if min(gaplow,gaphigh)>.15 and length<.32*(y1-y0):continue
                sign=1 if gaphigh<gaplow else -1
                point=max(pts,key=lambda p:sign*p[1-ax])
                extra.append((slot,ax,point,sign,length))
    # Overall projection sizes are stated only once.
    overall(0,0,1,23)
    overall(0,1,-1,23)
    overall(2,0,1,22)
    for slot,points,diams in todos:
        holechain(slot,0,points,-1 if slot in (0,1) else 1)
        holechain(slot,1,points,1 if slot!=1 else -1)
    used=set()
    for slot,ax,point,sign,length in sorted(extra,key=lambda item:-item[-1]):
        r,g=views[slot];a,b,y0,y1=sides(r,ax)
        target=a if point[ax]-a<b-point[ax] else b
        tag=(slot,ax,round(point[ax],2))
        if tag in used or sum(t[:2]==tag[:2] for t in used)>=3:continue
        if min(point[ax]-a,b-point[ax])<2.95:continue
        if any(abs(point[ax]-p[ax])<.03 for p,_ in allrings[slot]):continue
        if linear(slot,'step',ax,vpt(target,y0,ax),point,sign,10,(True,False)):used.add(tag)
    for slot,points,diams in todos:
        for d,group in sorted(diams.items(),reverse=True):diameter(slot,group)
    for n,bb in enumerate(rects):
        if not usable(bb,-.2):reviews.append([key,n,'zone'])
        for k,other in enumerate(rects[:n]):
            if hit(bb,other,.08):reviews.append([key,k,n,'overlap'])
    details[key]=[localbb(r,rect) for r,g in views]
(out/'newdims.json').write_text(json.dumps(records,ensure_ascii=False,separators=(',',':')))
(out/'check.json').write_text(json.dumps({'counts':stats,'unplaced':gaps,'check':reviews,'marks':len(seenmarkers),'reverse':sum(v[1] for v in seenmarkers),'missing':[z for z in seenmarkers if not z[2]]},ensure_ascii=False))
print('Dimensioned',len(records),'missing',len(gaps),'review',len(reviews),'markers',len(seenmarkers))

candidate=work/'HB-V27-7S-5S-HJGZ-011_023-DIM-R01.dxf'
doc.saveas(candidate)
dwg=convert(candidate,work/'final','DWG')
assert dwg.read_bytes()[:6]==b'AC1021'
opened=ezdxf.readfile(convert(dwg,work/'check','DXF'))
print('Readback',len(opened.modelspace()),len(opened.blocks))
(out/'roundtrip.json').write_text(json.dumps([summary(M),summary(opened.modelspace())]))

def backcheck():
    old=Counter(e.dxftype() for e in M if e.dxf.layer!=DLY)
    ret=opened.modelspace()
    newd=[e for e in ret if e.dxf.layer==DLY]
    assert all(e.dxftype()=='DIMENSION' for e in newd)
    assert Counter(e.dxftype() for e in ret if e.dxf.layer!=DLY)==old
    assert len(newd)==len(records)
    assert len(opened.layouts)==len(doc.layouts)
    assert {b.name for b in doc.blocks if not b.name.upper().startswith('*D')}=={b.name for b in opened.blocks if not b.name.upper().startswith('*D')}
    assert opened.dxfversion=='AC1021'
    def pt(p):
        return tuple(round(q,4) for q in list(p)[:2])
    def dimsignature(d):
        a=d.dxf
        return ((a.dimtype&15),a.dimstyle,a.text,pt(a.defpoint),pt(a.text_midpoint) if a.hasattr('text_midpoint') else ())
    def oldkeep(entities):
        items=Counter()
        for e in entities:
            a=e.dxf;t=e.dxftype()
            if a.layer==DLY:continue
            detail=()
            if t=='INSERT':detail=(pt(a.insert),a.name,round(a.rotation,5),round(a.xscale,5),round(a.yscale,5),round(a.zscale,5))
            elif t=='SPLINE':detail=(a.degree,tuple(pt(p) for p in e.control_points),tuple(pt(p) for p in e.fit_points),tuple(round(v,5) for v in e.knots),tuple(round(v,5) for v in e.weights))
            elif t=='ELLIPSE':detail=(pt(a.center),pt(a.major_axis),round(a.ratio,6),round(a.start_param,6),round(a.end_param,6))
            elif t=='LWPOLYLINE':detail=tuple(tuple(round(w,5) for w in p) for p in e.get_points('xyseb'))
            elif t=='POLYLINE':detail=tuple(pt(v.dxf.location) for v in e.vertices)
            elif t=='LEADER':detail=tuple(pt(p) for p in e.vertices)
            elif t=='POINT':detail=pt(a.location)
            elif t=='LINE':detail=(pt(a.start),pt(a.end))
            elif t in ('TEXT','MTEXT'):detail=(pt(a.insert),e.plain_text().strip())
            elif t=='CIRCLE':detail=(pt(a.center),round(a.radius,5))
            elif t=='ARC':detail=(pt(a.center),round(a.radius,5),round(a.start_angle%360,4)%360,round(a.end_angle%360,4)%360)
            elif t=='DIMENSION':detail=dimsignature(e)
            items[t,a.layer,detail]+=1
        return items
    before,after=oldkeep(M),oldkeep(ret)
    differences=Counter(q[0] for q in (before-after).elements())
    def signature(e):
        a=e.dxf;k=a.dimtype&15
        if k==0:
            p,q=Vec2(a.defpoint2),Vec2(a.defpoint3)
            axis=round((a.angle%180)/90)%2
        else:
            assert k==3
            p,q=Vec2(a.defpoint),Vec2(a.defpoint4)
            p=p.lerp(q);q=p;axis=2
        g=e.get_geometry_block()
        label=''.join(m.plain_text() for m in g.query('TEXT MTEXT')).replace('%%c','Ø').replace('%%C','Ø').replace(' ','').replace(',','.')
        return axis,tuple(sorted((pt(p),pt(q)))),a.dimstyle,round(e.get_measurement(),5),round(a.angle%180,6) if k==0 else 0,label
    a=Counter(signature(e) for e in M if e.dxf.layer==DLY)
    b=Counter(signature(e) for e in newd)
    bad=Counter()
    for e in newd:
        g=e.get_geometry_block()
        if g is None:bad['no block']+=1;continue
        ts=list(g.query('TEXT MTEXT'))
        if len(ts)!=1:bad['text count']+=1;continue
        t=ts[0].plain_text().replace('%%c','').replace('%%C','')
        nums=re.findall(r'\d+(?:[.,]\d+)?',t)
        measure=e.get_measurement()
        if (e.dxf.dimtype&15)==3:
            if not any(s in ts[0].plain_text() for s in ('%%c','%%C','Ø','⌀')):bad['diameter sign']+=1
            if len(g.query('LINE'))<2:bad['leader']+=1
        elif abs((e.dxf.angle+45)%90-45)>.0001:bad['angle']+=1
        if not nums or abs(float(nums[-1].replace(',','.'))-measure)>.0006:bad['display']+=1
        if abs(e.override().get('dimlfac',1.)-1.)>1e-7:bad['scale']+=1
        if e.dxf.dimstyle not in ('SC-1','SC-1$0'):bad['style']+=1
    info={'original_change_candidates':dict(differences),'new_mismatch':sum((a-b).values()),'invalid':dict(bad),'original':sum(old.values()),'existing':old['DIMENSION'],'returned':len(ret),'new':len(newd),'sheets':len(stats),'types':dict(Counter(z[1] for z in records)),'output_sha256':hashlib.sha256(dwg.read_bytes()).hexdigest(),'bytes':dwg.stat().st_size,'format':opened.dxfversion}
    (out/'qa.json').write_text(json.dumps(info))
    print('QA',len(newd),dict(differences),sum((a-b).values()),dict(bad))
    return info
qa=backcheck()

import matplotlib as mpl
mpl.use('Agg')
import matplotlib.pyplot as plt
from ezdxf.addons.drawing import RenderContext,Frontend
from ezdxf.addons.drawing.matplotlib import MatplotlibBackend
from ezdxf.addons.drawing.config import Configuration,BackgroundPolicy,ColorPolicy
def render_detail(key):
    i,j=map(int,key.split('-'))
    x,y,xr,yr=a3(i,j)
    plot=[]
    for e in opened.modelspace():
        a=e.dxf
        if a.layer not in ['DRAWING','CENTER','HIDDEN',DLY,'0']:continue
        t=e.dxftype()
        pos=None
        if t=='LINE':pos=a.start
        elif t in ('ARC','CIRCLE','ELLIPSE'):pos=a.center
        elif t=='INSERT':pos=a.insert
        elif t=='DIMENSION':pos=a.defpoint
        elif t=='SPLINE' and len(e.control_points):pos=e.control_points[0]
        if pos is None or not (x+22<pos[0]<xr-3 and y+5<pos[1]<yr-3):continue
        plot.append(e)
    fig=plt.figure(figsize=(12,8.3),dpi=110,facecolor='white')
    ax=fig.add_axes([0,0,1,1]);ax.set_axis_off()
    ctx=RenderContext(opened)
    ctx.set_current_layout(opened.modelspace())
    ctx.current_layout_properties.set_colors('#ffffff')
    backend=MatplotlibBackend(ax,adjust_figure=False)
    cfg=Configuration(background_policy=BackgroundPolicy.WHITE,color_policy=ColorPolicy.BLACK,min_lineweight=0.18)
    frontend=Frontend(ctx,backend,config=cfg)
    frontend.draw_entities(plot)
    ax.set_aspect('equal');ax.set_xlim(x+22,xr);ax.set_ylim(y+8,yr)
    ax.plot([x+235,x+235,x+415],[y+5,y+68,y+68],color='#7388a0',lw=.6)
    fig.savefig(str(out/('proof-'+key+'.png')),dpi=110)
    plt.close(fig)
for sample in ('01-01','01-03','03-09','07-03','02-12','09-01'):
    try:render_detail(sample)
    except Exception as e: print('Rendering error',str(e)[:160]);raise

# Publish the single exchange file after the geometry and text checks.
assert qa['existing']==419 and qa['original']==104546
assert not qa['invalid'] and qa['new_mismatch']==0
assert not qa['original_change_candidates']
assert len(stats)==167 and all(s['overall']==3 for s in stats.values())
assert len(seenmarkers)==418 and sum(x[1] for x in seenmarkers)==20 and all(x[2] for x in seenmarkers)
assert not gaps and not reviews
shutil.copy2(dwg,out/dwg.name)
print('PASS',dwg.name,qa['output_sha256'],qa['bytes'])
