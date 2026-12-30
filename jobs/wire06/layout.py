import dims,check06,math
from collections import Counter
from ezdxf import bbox
from pathlib import Path
from PIL import Image,ImageDraw
from ezdxf.path import make_path
labels=data['labels']
anchors=[(x,y) for a,x,y in labels if a.strip()=='件数']
ids=[(s.strip(),x,y) for s,x,y in labels if re.fullmatch(r'(?:P0[0-5]|BJ)-\d\d',s.strip()) and not s.endswith('00')]
views=[];pages=[];omitted=[];lines=Counter()
for i,(x,y) in enumerate(anchors):
    bases=[o for o in data['objects'] if o[1]=='图框粗实线' and o[5]-o[3]>380 and o[3]<x<o[5] and y-500<o[4]<y and abs(o[6]-o[4])<.01]
    scale=1.
    if bases:
        basis=max(bases,key=lambda o:o[4])
        scale=round((basis[5]-basis[3])/389.954,2)
    codes=[s for s,u,v in ids if abs(u-x)<54*scale and abs(v-y+31*scale)<10*scale]
    if len(codes)!=1:
        omitted.append([i,x,y,[s for s,u,v in labels if -70<u-x<65 and -100<v-y<50 and re.search(r'P\d\d-|BJ-|BASE|组立|焊接|总装',s)]])
        continue
    key=codes[0]+'_'+str(i)
    rect=[x-319*scale,y-44*scale,x+65*scale,y+239*scale]
    packed=[]
    for typ,layer,handle,l,b,r,t,block in data['objects']:
        if layer not in ('0','DRAWING','12','13','1') or typ=='INSERT' or l<x-320*scale or r>x+66*scale or b<y-44*scale or t>y+238*scale:continue
    # Frame entities are excluded by layer. A rectangular title-block mask
    # also clipped the end radius and second bore on P04-10.
        e=doc.entitydb[handle];line=e.dxf.linetype.upper()
        lines[line]+=1
        if any(z in line for z in ('CENTER','PHANTOM','DOT')):continue
        if ('HIDDEN' in line or 'DASH' in line) and typ not in ('CIRCLE','ARC','ELLIPSE'):continue
        if t-b+r-l<.003:continue
        box=(l,b,r,t);members=[e]
        while True:
            choice=next((j for j,(a,group) in enumerate(packed) if all(a[d]<box[d+2]+.2 and box[d]<a[d+2]+.2 for d in (0,1))),None)
            if choice is None:break
            a,g=packed.pop(choice)
            box=(min(box[0],a[0]),min(box[1],a[1]),max(box[2],a[2]),max(box[3],a[3]))
            members+=g
        packed.append((box,members))
    groups=[(p,g) for p,g in packed if min(p[2]-p[0],p[3]-p[1])>=1 and max(p[2]-p[0],p[3]-p[1])>=5]
    groups.sort(key=lambda v:(-v[0][3],v[0][0]))
    pages.append(dict(id=key,scale=scale,rect=rect,groups=[[round(z,3) for z in [l-x,b-y,r-l,t-b]]+[len(g)] for (l,b,r,t),g in groups]))
    if groups:views.append(dict(id=key,rect=rect,groups=[g for p,g in groups]))
(out/'views.json').write_text(json.dumps(dict(pages=pages,omitted=omitted,lines=lines),ensure_ascii=False))
for ix in range(0,len(views),24):
    im=Image.new('RGB',(1440,1584),'white');draw=ImageDraw.Draw(im)
    for j,view in enumerate(views[ix:ix+24]):
        a,b=j%4*360,j//4*264
        draw.text((a+3,b+2),view['id'],fill='black')
        scale=312/(view['rect'][2]-view['rect'][0])
        for h,g in enumerate(view['groups']):
            for e in g:
                try:ps=[(a+10+scale*(v.x-view['rect'][0]),b+16+scale*(view['rect'][3]-v.y)) for v in make_path(e).flattening(.03)]
                except Exception:continue
                if len(ps)>1:draw.line(ps,fill=['#1265aa','#b63322','#15764f','#801170'][h%4])
    im.save(out/('page'+str(ix)+'.png'))
report=dims.annotate(doc,views,out)
candidate=work/'HB-Vinfast-HJGZ-06-R07-review.dxf'
doc.saveas(candidate)
dwg=convert(candidate,work/'final','DWG')
opened=ezdxf.readfile(convert(dwg,work/'check','DXF'))
qa=check06.check(doc,opened,out,views,original=ezdxf.readfile(next((work/'06').glob('*.[dD][xX][fF]'))))
assert dwg.read_bytes()[:6]==b'AC1021'
shutil.copyfile(dwg,out/dwg.name)
import datum06
reloaded=[]
for source in views:
    grouped=[[opened.entitydb.get(e.dxf.handle) for e in group] for group in source['groups']]
    assert all(e is not None for g in grouped for e in g)
    reloaded.append(dict(source,groups=grouped))
cross=datum06.audit(reloaded,views)
(out/'datum06.json').write_text(json.dumps(cross,ensure_ascii=False,indent=2,default=str))
qa['summary']['cross_view']=cross['summary']
notes=[e for e in opened.modelspace() if e.dxf.layer==dims.LAYER and e.dxftype() in ('TEXT','LEADER')]
qa['summary']['note_count']=len(notes)
qa['summary']['notes_match']=sorted(e.plain_text() for e in notes if e.dxftype()=='TEXT')==sorted(n['text'] for n in report['notes'])
(out/'summary06.json').write_text(json.dumps(dict(release=False,qty=report['count'],views=len(views),issues=len(report['issues']),qa=qa['summary'],bytes=dwg.stat().st_size,sha=hashlib.sha256(dwg.read_bytes()).hexdigest())))


from ezdxf.addons.drawing import Frontend,RenderContext
from ezdxf.addons.drawing.matplotlib import MatplotlibBackend
from ezdxf.addons.drawing.config import Configuration,BackgroundPolicy
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ctx=RenderContext(opened)
ctx.set_current_layout(opened.modelspace())
cache=bbox.Cache()
bounds=[]
for e in opened.modelspace():
    if e.dxftype() in ('DIMENSION','TEXT','LEADER') and e.dxf.layer==dims.LAYER:
        b=bbox.extents([e],cache=cache)
        if b.has_data:bounds.append((b.center.x,b.center.y,e))
for view in views:
    key=view['id']
    if key.split('_')[0] not in ('P01-01','P04-03','P04-10','P04-11','P02-22','BJ-01','BJ-05','P00-02'):continue
    l,b,r,t=view['rect']
    fig=plt.figure(figsize=(16,11.5))
    ax=fig.add_axes([0,0,1,1])
    backend=MatplotlibBackend(ax,adjust_figure=False)
    engine=Frontend(ctx,backend,config=Configuration(background_policy=BackgroundPolicy.BLACK))
    subset=[opened.entitydb.get(e.dxf.handle) for g in view['groups'] for e in g]
    subset=[e for e in subset if e is not None]
    subset.extend(e for x,y,e in bounds if l<=x<=r and b<=y<=t)
    engine.draw_entities(subset)
    backend.finalize()
    ax.set_xlim(l,r);ax.set_ylim(b,t);ax.set_aspect('equal');ax.axis('off')
    fig.savefig(out/(key+'.png'),dpi=100,facecolor='black')
    plt.close(fig)
