import sys, numpy as np, vtk
from pathlib import Path
from vtk.util.numpy_support import numpy_to_vtk,numpy_to_vtkIdTypeArray,vtk_to_numpy
from PIL import Image
src=Path(sys.argv[1]);out=Path(sys.argv[2]);data=np.load(src)
p=np.asarray(data['xyz'],dtype='f8')
tri=data['tri'];owner=data['owner']
palette=np.array([[103,152,185],[88,112,149],[175,188,200],[175,122,83],[110,168,156],[213,162,76],[136,145,170],[116,146,177],[84,124,154]],dtype='uint8')
piece=vtk.vtkPolyData();pts=vtk.vtkPoints();pts.SetData(numpy_to_vtk(p,deep=True));piece.SetPoints(pts)
cells=vtk.vtkCellArray()
cells.SetData(3,numpy_to_vtkIdTypeArray(np.array(tri,dtype=np.int64).ravel(),deep=True))
piece.SetPolys(cells)
c=numpy_to_vtk(np.ascontiguousarray(palette[(owner*7)%len(palette)]),deep=True);c.SetName('part');piece.GetCellData().SetScalars(c)
norm=vtk.vtkPolyDataNormals();norm.SetInputData(piece);norm.ComputeCellNormalsOn();norm.ComputePointNormalsOff();norm.ConsistencyOff()
mapper=vtk.vtkPolyDataMapper();mapper.SetInputConnection(norm.GetOutputPort());mapper.SetScalarModeToUseCellData();mapper.SetColorModeToDirectScalars()
actor=vtk.vtkActor();actor.SetMapper(mapper);actor.GetProperty().SetInterpolationToFlat();actor.GetProperty().SetAmbient(.32);actor.GetProperty().SetDiffuse(.77);actor.GetProperty().SetSpecular(.14)
ren=vtk.vtkRenderer();ren.AddActor(actor);ren.SetBackground(.96,.974,.985);ren.TwoSidedLightingOn()
w=vtk.vtkRenderWindow();w.SetOffScreenRendering(1);w.SetSize(1560,1060);w.AddRenderer(ren)
cam=ren.GetActiveCamera();cam.ParallelProjectionOn()

import json
from PIL import ImageDraw,ImageFont
tag=src.stem.split('-')[0]
report=json.loads((out/'regions.json').read_text())
regions=report['parts'][tag]
keep=owner!=regions['gun_candidate'];owner=owner[keep];tri=tri[keep]
active={i for g in regions['groups'] for i in g['pieces']};rings=regions['circular_candidates_pending']
prev={g['seat'] for rows in report['links'].values() for g in rows} if tag=='seat' else set()
colors=np.array([[240,98,20] if i in active else [164,65,161] if i in rings else [135,149,163] if i in prev else [78,129,172] for i in owner],dtype='uint8')
ce=numpy_to_vtk(np.ascontiguousarray(colors),deep=True);cells.SetData(3,numpy_to_vtkIdTypeArray(np.array(tri,dtype='int64').ravel(),deep=True))
piece.SetPolys(cells);piece.GetCellData().SetScalars(ce);piece.Modified()
used=p[np.unique(tri)];low=used.min(axis=0);high=used.max(axis=0);mid=(low+high)/2
w.SetSize(1800,1200)
def make(label,direction,up):
    di=np.array(direction,dtype=float);di/=np.linalg.norm(di)
    x=np.cross(up,di);x/=np.linalg.norm(x);y=np.cross(di,x)
    dx=used@x;dy=used@y
    center=mid+x*((dx.max()+dx.min())/2-mid@x)+y*((dy.max()+dy.min())/2-mid@y)
    cam.SetFocalPoint(*center);cam.SetPosition(*(center+di*3000));cam.SetViewUp(*y)
    cam.SetParallelScale(max(np.ptp(dx)/1.5,np.ptp(dy))*.63)
    ren.ResetCameraClippingRange();w.Render()
    capture=vtk.vtkWindowToImageFilter();capture.SetInput(w);capture.SetInputBufferTypeToRGB();capture.ReadFrontBufferOff();capture.Update()
    px=vtk_to_numpy(capture.GetOutput().GetPointData().GetScalars()).reshape(1200,1800,3)
    im=Image.fromarray(px[::-1])
    draw=ImageDraw.Draw(im)
    ff='/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc'
    if not Path(ff).exists():ff='/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
    f=ImageFont.truetype(ff,24)
    title=ImageFont.truetype(ff,34)
    def proj(xyz):
        ren.SetWorldPoint(*xyz,1.);ren.WorldToDisplay();xx,yy,_=ren.GetDisplayPoint()
        return (int(xx),int(1200-yy))
    marks=[(proj(g['center']),g['id'],False) for g in regions['groups']]
    marks+=[(proj(c),'R%02d'%(i+1),True) for i,c in enumerate(regions['candidate_ring_centers'])]
    if tag=='seat':
        for left in (True,False):
            v=sorted([m for m in marks if (m[0][0]<900)==left],key=lambda q:q[0][1])
            for i,((xx,yy),nm,isring) in enumerate(v):
                cy=round(120+940*(i+.5)/len(v));cx=140 if left else 1660
                color='#942881' if isring else '#bb460c'
                draw.line([(xx,yy),(cx+(150 if left else -150),cy),(cx,cy)],fill=color,width=2)
                draw.ellipse((xx-8,yy-8,xx+8,yy+8),fill=color,outline='white',width=2)
                draw.rounded_rectangle((cx-42,cy-18,cx+42,cy+18),radius=6,fill=color)
                draw.text((cx,cy),nm,font=f,anchor='mm',fill='white')
    else:
        for top in (True,False):
            v=sorted([m for m in marks if (m[0][1]<600)==top],key=lambda q:q[0][0])
            last=12
            for i,((xx,yy),nm,isring) in enumerate(v):
                cx=min(max(xx,last+110,140),1660-110*(len(v)-1-i));last=cx
                cy=168 if top else 1025;color='#942881' if isring else '#bb460c'
                draw.line([(xx,yy),(xx,(cy+yy)//2),(cx,cy)],fill=color,width=2)
                draw.ellipse((xx-9,yy-9,xx+9,yy+9),fill=color,outline='white',width=2)
                draw.rounded_rectangle((cx-43,cy-21,cx+43,cy+21),radius=7,fill=color)
                draw.text((cx,cy),nm,font=f,anchor='mm',fill='white')
    captions={'part':'2 号产品','seat':'座框分总成','tube':'衡管'}
    if 'noto' in ff:
        draw.text((65,35),captions[tag]+'　焊接区域核对图',font=title,fill='#173451')
        draw.text((1735,49),'几何初筛　·　待核 UG 原始图层',font=f,anchor='ra',fill='#345068')
        draw.text((65,1115),'橙色为候选短焊区　　紫色为待判环形结构　　编号仅指示位置，不代表焊接顺序或枪尖点。',font=f,fill='#173451')
        if tag=='seat':draw.text((65,1150),'灰色为与前序件外包络相符的几何，未计入新增短焊区。',font=f,fill='#345068')
    im.resize((1440,960),Image.Resampling.LANCZOS).save(out/(tag+'-'+label+'.jpg'),quality=92)
if tag=='seat':make('map',(0,0,1),(0,1,0));make('reverse',(0,0,-1),(0,1,0))
elif tag=='tube':make('map',(0,0,1),(-1,0,0));make('reverse',(0,0,-1),(-1,0,0))
else:make('map',(0,-1,0),(0,0,1));make('reverse',(0,1,0),(0,0,1))
w.Finalize()
