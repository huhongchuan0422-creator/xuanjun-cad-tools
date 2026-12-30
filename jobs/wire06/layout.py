import dims,check06,math
from collections import Counter
from ezdxf import bbox
from pathlib import Path
from PIL import Image,ImageDraw
from ezdxf.path import make_path
labels=data['labels']
anchors=[(x,y) for a,x,y in labels if a.strip()=='件数']
ids=[(s.strip(),x,y) for s,x,y in labels if re.fullmatch(r'P0[1-5]-\d\d',s.strip()) and not s.endswith('00')]
views=[];pages=[];omitted=[];lines=Counter()
for i,(x,y) in enumerate(anchors):
    codes=[s for s,u,v in ids if abs(u-x)<54 and abs(v-y+31)<10]
    if len(codes)!=1:
        omitted.append([i,x,y,[s for s,u,v in labels if -70<u-x<65 and -100<v-y<50 and re.search(r'P\d\d-|BJ-|BASE|组立|焊接|总装',s)]])
        continue
    key=codes[0]
    rect=[x-319,y-44,x+65,y+239]
    packed=[]
    for typ,layer,handle,l,b,r,t,block in data['objects']:
        if layer not in ('0','DRAWING') or typ=='INSERT' or l<x-320 or r>x+66 or b<y-44 or t>y+238:continue
        if l>x-117 and b<y+48 or l>x-5 and b>y+182:continue
        e=doc.entitydb[handle];line=e.dxf.linetype.upper()
        lines[line]+=1
        if any(z in line for z in ('HIDDEN','DASH','CENTER','PHANTOM','DOT')):continue
        if t-b+r-l<.003:continue
        box=(l,b,r,t);members=[e]
        while True:
            choice=next((j for j,(a,group) in enumerate(packed) if all(a[d]<box[d+2]+.2 and box[d]<a[d+2]+.2 for d in (0,1))),None)
            if choice is None:break
            a,g=packed.pop(choice)
            box=(min(l0:=box[0],a[0]),min(box[1],a[1]),max(box[2],a[2]),max(box[3],a[3]))
            members+=g
        packed.append((box,members))
    groups=[(p,g) for p,g in packed if min(p[2]-p[0],p[3]-p[1])>=1 and max(p[2]-p[0],p[3]-p[1])>=5]
    groups.sort(key=lambda v:(-v[0][3],v[0][0]))
    pages.append(dict(id=key,rect=rect,groups=[[round(z,3) for z in [l-x,b-y,r-l,t-b]]+[len(g)] for (l,b,r,t),g in groups]))
    if groups:views.append(dict(id=key,rect=rect,groups=[g for p,g in groups]))
(out/'views.json').write_text(json.dumps(dict(pages=pages,omitted=omitted,lines=lines),ensure_ascii=False))
for ix in range(0,len(views),24):
    im=Image.new('RGB',(1440,1584),'white');draw=ImageDraw.Draw(im)
    for j,view in enumerate(views[ix:ix+24]):
        a,b=j%4*360,j//4*264
        draw.text((a+3,b+2),view['id'],fill='black')
        for h,g in enumerate(view['groups']):
            for e in g:
                try:ps=[(a+10+.84*(v.x-view['rect'][0]),b+16+.84*(view['rect'][3]-v.y)) for v in make_path(e).flattening(.03)]
                except Exception:continue
                if len(ps)>1:draw.line(ps,fill=['#1265aa','#b63322','#15764f','#801170'][h%4])
    im.save(out/('page'+str(ix)+'.png'))
report=dims.annotate(doc,views,out)
candidate=work/'HB-Vinfast-HJGZ-06-datum-review.dxf'
doc.saveas(candidate)
dwg=convert(candidate,work/'final','DWG')
opened=ezdxf.readfile(convert(dwg,work/'check','DXF'))
qa=check06.check(doc,opened,out,views,original=ezdxf.readfile(next((work/'06').glob('*.[dD][xX][fF]'))))
assert dwg.read_bytes()[:6]==b'AC1021'
shutil.copyfile(dwg,out/dwg.name)
(out/'summary06.json').write_text(json.dumps(dict(release=False,qty=report['count'],views=len(views),issues=len(report['issues']),qa=qa['summary'],bytes=dwg.stat().st_size,sha=hashlib.sha256(dwg.read_bytes()).hexdigest())))
