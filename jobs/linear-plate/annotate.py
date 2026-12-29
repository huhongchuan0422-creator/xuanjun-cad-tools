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
def window(rect):
    l,b,r,t=rect
    return [entities[i] for i in np.flatnonzero((bounds[:,0]>=l)&(bounds[:,1]>=b)&(bounds[:,0]<=r)&(bounds[:,1]<=t))]
def keydata(e):
    a=e.dxf;typ=e.dxftype()
    if typ in ('TEXT','MTEXT'):return e.plain_text().strip().replace('\n',' ')
    if typ=='INSERT':return a.name
    if typ in ('ARC','CIRCLE'):return round(a.radius,5)
    if typ=='DIMENSION':return [a.text,a.dimstyle]
    return ''
def snapshot(rect,name,w=1280):
    l,b,r,t=rect;scale=w/(r-l);height=round((t-b)*scale)
    if height>1900:return
    im=Image.new('RGB',(w,height),'white');draw=ImageDraw.Draw(im)
    def pt(x,y):return (round((x-l)*scale),round((t-y)*scale))
    for e,x,y,u,v in window(rect):
        a=e.dxf;typ=e.dxftype();clr='#192942'
        if typ=='LINE':draw.line((pt(x,y),pt(u,v)),fill=clr)
        elif typ in ('ARC','CIRCLE'):
            d=a.radius
            if d*scale>10000:continue
            xy=[pt(x-d,y+d),pt(x+d,y-d)]
            if typ=='CIRCLE':draw.ellipse(xy,outline='#007c7c')
            else:draw.arc(xy,-a.end_angle,-a.start_angle,fill=clr)
        elif typ in ('SPLINE','ELLIPSE','LWPOLYLINE'):
            try:draw.line([pt(p.x,p.y) for p in ezdxf.path.make_path(e).flattening(0.2)],fill='#9c4321')
            except Exception:pass
        elif typ in ('DIMENSION','INSERT','TEXT','MTEXT'):
            s,d=pt(x,y);k=3 if typ in ('DIMENSION','INSERT') else 1
            draw.ellipse((s-k,d-k,s+k,d+k),fill={'DIMENSION':'red','INSERT':'#7024b0'}.get(typ,'#5993df'))
    im.save(out/(name+'.png'))
def dump(rect,name,limit=10000):
    recs=[]
    for e,x,y,u,v in window(rect):
        recs.append(json.dumps([e.dxf.handle,e.dxftype(),e.dxf.layer,*[round(q,4) for q in (x,y,u,v)],keydata(e)],ensure_ascii=False))
    (out/(name+'.txt')).write_text('\n'.join(recs[:limit]))
import ezdxf.path
tech=[];titles=[]
for e,x,y,u,v in entities:
    if e.dxftype() not in ('TEXT','MTEXT'):continue
    a=keydata(e)
    if re.search(r'要求|示例|此图|公差|基准|标注|线割|线切|快丝|中丝|慢丝|尺寸|割孔|加工|图样|图纸|孔位|销孔|未注|漏标|标准件|漏注|注意',a):tech.append([round(x,1),round(y,1),a[:450]])
    if re.search(r'(?:HB[-_]?V27|HJGZ|011[-_]|023[-_])',a,re.I):titles.append([round(x,1),round(y,1),a[:100]])
for k,a in [('tech',tech),('titles',titles)]:
    (out/(k+'.txt')).write_text('\n'.join(json.dumps(c,ensure_ascii=False) for c in a))
l,b,r,t=np.percentile(bounds,[1,99],axis=0)[[0,0,1,1],[0,1,0,1]]
snapshot([l-400,b-400,r+400,t+400],'overview',1450)
(out/'scope.json').write_text(json.dumps([list(q) for q in np.percentile(bounds,[0,1,5,50,95,99,100],axis=0)]))

# Model-space A3 sheet register, coordinates local to each border
def sheetbox(i,j):
    l,b=44893.58284624174+470*(j-1),26875.600160227337-2000*i
    return (l,b,l+420,b+297)
def sheetgeo(i,j):
    l,b,r,t=sheetbox(i,j)
    a=[]
    for e,x,y,u,v in window((l-.001,b-.001,r+.001,t+.001)):
        d=e.dxf;k=e.dxftype()
        if d.layer.startswith('图框'):continue
        item=[k,d.layer,round(x-l,4),round(y-b,4),round(u-l,4),round(v-b,4),keydata(e),d.handle]
        if k=='ARC':item.extend([round(d.start_angle,2),round(d.end_angle,2)])
        if k=='DIMENSION':
            item.extend([[round(q[0]-l,3),round(q[1]-b,3)] for q in [d.defpoint,d.get('defpoint2',None),d.get('defpoint3',None)] if q is not None])
        a.append(item)
    return a
def inspectsource():
    index={}
    for i in range(1,11):
        for j in range(1,33):
            rows=sheetgeo(i,j)
            if len(rows)<5:continue
            key='%02d-%02d'%(i,j)
            data=[a for a in rows if a[3]>70 or (a[2]<260 and a[3]>29)]
            index[key]={'n':dict(Counter(a[0] for a in data)),'layers':dict(Counter(a[1] for a in data)),
             'name':[a[6] for a in rows if a[0] in ('MTEXT','TEXT') and ((300<a[2]<349 and 16<a[3]<30) or (a[2]>345 and 60<a[3]<67))],
             'texts':[a[6] for a in data if a[0] in ('TEXT','MTEXT') and a[1]!='文字'][:12]}
            (out/(key+'.json')).write_text(json.dumps(data,ensure_ascii=False,separators=(',',':')))
    (out/'index.json').write_text(json.dumps(index,ensure_ascii=False,separators=(',',':')))
    settings={s.dxf.name:{k:s.dxf.get(k) for k in ['dimlfac','dimscale','dimtxt','dimdec','dimexe','dimexo','dimasz','dimgap','dimtad','dimdle','dimzin','dimtxsty'] if s.dxf.hasattr(k)} for s in doc.dimstyles}
    (out/'styles.json').write_text(json.dumps(settings))
    for i,j in [(1,1),(1,2),(1,3),(1,4),(2,15),(3,6),(7,2),(8,1),(9,1),(10,1)]:
        snapshot(sheetbox(i,j),'p%02d-%02d'%(i,j),840)
inspectsource()
