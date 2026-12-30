from PIL import Image,ImageDraw,ImageFont
from ezdxf import disassemble
import math
from ezdxf.path import make_path
def preview(doc,tiles,n,w,h,name):
    im=Image.new('RGB',(w*n,h*((len(tiles)+n-1)//n)),'white');d=ImageDraw.Draw(im)
    sets=[[] for _ in tiles]
    for e in disassemble.recursive_decompose(doc.modelspace()):
        if e.dxftype() not in ('CIRCLE','LINE','ARC','ELLIPSE','SPLINE','LWPOLYLINE','POLYLINE'):continue
        try:p=[(v.x,v.y) for v in make_path(e).flattening(.06)]
        except Exception:continue
        if len(p)<2:continue
        for i,(key,x,y,X,Y) in enumerate(tiles):
            if x-1<=p[0][0]<=X+1 and y-1<=p[0][1]<=Y+1:sets[i].append((e.dxf.layer,p))
    for i,((key,x,y,X,Y),s) in enumerate(zip(tiles,sets)):
        a=i%n*w;b=i//n*h
        f=min((w-8)/(X-x),(h-20)/(Y-y))
        for l,p in s:
            if l.startswith('图框'):continue
            d.line([(a+4+(u-x)*f,b+18+(Y-v)*f) for u,v in p],fill={'0':'black','HIDDEN':'#bbbbbb','CENTER':'#89bbee','DRAWING':'#1663bb'}.get(l,'#bb3333'))
        d.text((a+5,b+2),key,fill='black')
    im.save(out/(name+'.png'))
r=json.loads((out/'parts.json').read_text())
labels=r['labels']
pages=[]
for s,x,y in labels:
    if s.strip()!='件数':continue
    D=sorted((math.hypot(u-x,v-y),a,u,v) for a,u,v in labels if a.startswith('HB-'))
    if not D:continue
    dist,k,u,v=D[0]
    scale=(y-v)/27.25
    rect=[x-330*scale,y-46*scale,x+70*scale,y+244*scale]
    near=[(a,round((i-x)/scale,2),round((j-y)/scale,2)) for a,i,j in labels if abs(i-x)<80*scale and abs(j-y)<70*scale and (a.isdigit() or a.startswith('HB') or a in ('45#','40Cr','铬锆铜','镀锌板'))]
    pages.append([k.split('008-')[-1],x,y,scale,rect,near])
(out/'pages.json').write_text(json.dumps(pages))
for i in range(0,len(pages),30):preview(docs['parts'],[(p[0],*p[4]) for p in pages[i:i+30]],5,320,234,'sheet'+str(i))
b=json.loads((out/'sample.json').read_text())
rects=[o[3:7] for o in b['objects'] if o[0]=='LWPOLYLINE' and o[5]-o[3]>300]
preview(docs['sample'],[(str(i),*r) for i,r in enumerate(rects[:8])],4,330,420,'template')
exec((here/'profile.py').read_text(encoding='utf-8-sig'))

