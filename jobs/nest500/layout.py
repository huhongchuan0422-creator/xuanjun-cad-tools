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
grades={'45#':'C45','镀锌板':'GI','铬锆铜':'CuCrZr','40Cr':'40Cr'}
def title_evidence(x,y,scale):
    # Use the adjacent L/R row anchors rather than DXF entity order.
    cells=[(s.strip(),(u-x)/scale,(v-y)/scale) for s,u,v in labels
           if abs(u-x)<35*scale and abs(v-y)<14*scale and s.strip()]
    marks={a:[(i,j) for s,i,j in cells if s==a and 9<i<13 and abs(j)<4] for a in ('L','R')}
    numbers=[(s,i,j) for s,i,j in cells if s.isdigit() and 10<i<33 and abs(j)<6]
    problems=[]
    values={'L':None,'R':None,'total':None}
    if all(len(row)==1 for row in marks.values()):
        lx,ly=marks['L'][0];rx,ry=marks['R'][0]
        for s,i,j in numbers:
            matches=[a for a,((u,v),) in marks.items() if 3<i-u<7 and abs(j-v)<.7]
            if 7.5<i-(lx+rx)/2<12 and abs(j-(ly+ry)/2)<.8:matches.append('total')
            if len(matches)!=1 or values[matches[0]] is not None:
                problems.append('ambiguous_quantity_cell')
            else:values[matches[0]]=int(s)
    else:problems.append('missing_or_duplicate_LR_mark')
    if values['total'] is None:
        if None in (values['L'],values['R']):problems.append('missing_quantity_cell')
    elif values['L'] is not None or values['R'] is not None:
        problems.append('mixed_total_and_split')
    count=values['total'] if values['total'] is not None else (values['L'] or 0)+(values['R'] or 0)
    headings=[(i,j) for s,i,j in cells if s=='材料' and abs(i)<2 and 5<j<9]
    materials=[(s,i,j) for s,i,j in cells if s in grades and any(9<i-u<20 and abs(j-v)<2 for u,v in headings)]
    if len(headings)!=1 or len(materials)!=1:problems.append('material_cell_not_unique')
    return dict(anchor=[x,y],scale=scale,marks=marks,numbers=numbers,quantity_cells=values,
                quantity=count,material_heading=headings,material_cells=materials,
                grade=grades[materials[0][0]] if len(materials)==1 else 'CHECK',issues=problems)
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

