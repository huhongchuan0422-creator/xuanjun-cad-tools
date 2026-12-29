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
def render(name,view,up):
    v=np.array(view,dtype=float);v/=np.linalg.norm(v)
    a=np.cross(up,v);a/=np.linalg.norm(a)
    b=np.cross(v,a)
    center=0;wids=[]
    for axis in (a,b,v):
        projected=p@axis;lo=projected.min();hi=projected.max();center=center+axis*(lo+hi)/2;wids.append(hi-lo)
    scale=max(wids[0]*1060/1560,wids[1])*.54
    if not (scale>0):return
    cam.SetFocalPoint(*center);cam.SetPosition(*(center+v*(max(wids)*3)));cam.SetViewUp(*b);cam.SetParallelScale(scale)
    ren.ResetCameraClippingRange();w.Render()
    capture=vtk.vtkWindowToImageFilter();capture.SetInput(w);capture.ReadFrontBufferOff();capture.Update()
    px=vtk_to_numpy(capture.GetOutput().GetPointData().GetScalars()).reshape(1060,1560,3)
    im=Image.fromarray(px[::-1]);im.resize((1170,795),Image.Resampling.LANCZOS).save(out/(src.stem+'-'+name+'.jpg'),quality=92)
render('ax',(0.48,-1,.68),(0,0,1))
render('front',(0,-1,0),(0,0,1))
render('top',(0,0,1),(0,1,0))
import json
from PIL import Image,ImageDraw,ImageFont
areas=json.loads((out/'zone-check.json').read_text())
if src.stem=='part-DisplayJT':
    zones=areas['zones']
    mark={i:n for n,s in enumerate(zones) for i in s['ids']}
    keep=owner!=52
    owner=owner[keep];tri=tri[keep]
    rgb=np.array([[242,101,34] if int(o) in mark else [144,170,195] if o==33 else [68,111,145] if o==54 else [59,143,140] for o in owner],dtype='uint8')
    ca=numpy_to_vtk(np.ascontiguousarray(rgb),deep=True)
    cells.SetData(3,numpy_to_vtkIdTypeArray(np.array(tri,dtype=np.int64).ravel(),deep=True))
    piece.SetPolys(cells);piece.GetCellData().SetScalars(ca);piece.Modified()
    for name,sense in [('back',1),('front',-1)]:
        cam.SetViewUp(0,0,1);cam.SetFocalPoint(1406,610,175);cam.SetPosition(1406,610+sense*2100,175)
        cam.ParallelProjectionOn();cam.SetParallelScale(201);ren.ResetCameraClippingRange();w.Render()
        cp=vtk.vtkWindowToImageFilter();cp.SetInput(w);cp.SetInputBufferTypeToRGB();cp.ReadFrontBufferOff();cp.Update()
        pix=vtk_to_numpy(cp.GetOutput().GetPointData().GetScalars()).reshape(1060,1560,3)
        im=Image.fromarray(pix[::-1]).crop((0,182,1560,870));d=ImageDraw.Draw(im)
        font=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',21)
        def project(u):
            ren.SetWorldPoint(*u,1.);ren.WorldToDisplay();x,y,_=ren.GetDisplayPoint()
            return (round(x),round(1060-y)-182)
        entries=sorted([(project(z['box_center']),z['screening_only']) for z in zones])
        for upper in [True,False]:
            rows=[(pos,txt) for pos,txt in entries if (pos[1]<345)==upper]
            last=24
            for n,((x,y),label) in enumerate(rows):
                cy=60 if upper else 625
                cx=min(max(x,75,last+84),1485-84*(len(rows)-1-n));last=cx
                d.line([(x,y),(x,(cy+y)//2),(cx,cy)],fill='#203853',width=2)
                d.ellipse((x-9,y-9,x+9,y+9),fill='#f47631',outline='#ffffff',width=2)
                d.rounded_rectangle((cx-38,cy-20,cx+38,cy+20),radius=8,fill='#173655')
                d.text((cx,cy),label,font=font,anchor='mm',fill='white')
        im.save(out/('weld-zone-'+name+'.jpg'),quality=93)

w.Finalize()
