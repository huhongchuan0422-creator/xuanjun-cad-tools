from pathlib import Path
import sys,subprocess,hashlib,json,urllib.request,os
subprocess.run([sys.executable,'-m','pip','install','-q','cadquery==2.6.1','python-fcl==0.7.0.10','pillow'],check=True)
exec(Path('jobs/ug10-seat/reopen23.py').read_text().split('import sys,json')[0])
import vtk,numpy as np
from vtk.util.numpy_support import numpy_to_vtk,numpy_to_vtkIdTypeArray,vtk_to_numpy
from PIL import Image,ImageDraw,ImageFont
rev='e187fef94518176ea99204188b3f09bac29f195f'
url='https://raw.githubusercontent.com/huhongchuan0422-creator/xuanjun-cad-tools/'+rev+'/'
def raw(k):
    with urllib.request.urlopen(url+k,timeout=120) as r:return r.read()
data=json.loads(raw('inventory43.json'))
def get(k):
    b=raw(k)
    assert [len(b),hashlib.sha256(b).hexdigest()]==data[k]
    return b
def model(v,t,color):
    points=vtk.vtkPoints();points.SetData(numpy_to_vtk(np.ascontiguousarray(v,dtype=float),deep=1))
    cells=vtk.vtkCellArray()
    cells.SetCells(len(t),numpy_to_vtkIdTypeArray(np.column_stack((np.full(len(t),3),t)).astype(np.int64).ravel(),deep=1))
    p=vtk.vtkPolyData();p.SetPoints(points);p.SetPolys(cells)
    m=vtk.vtkPolyDataMapper();m.SetInputData(p)
    actor=vtk.vtkActor();actor.SetMapper(m)
    prop=actor.GetProperty();prop.SetColor(*(int(color[j:j+2],16)/255 for j in (0,2,4)))
    prop.SetAmbient(.32);prop.SetDiffuse(.68);prop.SetSpecular(.15)
    renderer.AddActor(actor)
    return actor
font=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',26)
renderer=vtk.vtkRenderer();renderer.SetBackground(.95,.97,1.)
window=vtk.vtkRenderWindow();window.SetOffScreenRendering(1);window.AddRenderer(renderer)
window.SetSize(1200,800);window.SetMultiSamples(4)
summary={}
for tag in ['tube','staged','part','seat']:
    renderer.RemoveAllViewProps()
    name=next(k for k in data if k.startswith(tag+'-') and k.endswith('ASSEMBLY.stp'))
    path=Path(os.environ['RUNNER_TEMP'])/name
    path.write_bytes(get(name))
    meta=json.loads(get(name[:-4]+'.json'))
    frame=json.loads(get(tag+'-face42.json'))
    groups={}
    for names,s in readstep(path):
        n=' '.join(names)
        key=next((k for k in ['TORCH_JT','PRODUCT_JT','CLAMP','SUPPORT','SIDE','REST','EARBACK','BASE_'] if k in n),'OTHER')
        v,t=s.tessellate(.08,.2)
        if not t:continue
        groups.setdefault(key,[]).append((np.array([p.toTuple() for p in v]),np.array(t)))
    for key,items in groups.items():
        offset=np.cumsum([0]+[len(v) for v,t in items])
        v=np.vstack([v for v,t in items]);t=np.vstack([x[1]+offset[i] for i,x in enumerate(items)])
        if key=='TORCH_JT':
            local=(v-np.array(meta['tip']))@np.array(meta['matrix'])
            gun_t=t
        else:
            model(v,t,dict(PRODUCT_JT='F4B946',CLAMP='286AC0',BASE_='B2BCCB',OTHER='6B7891').get(key,'138477'))
    assert {'TORCH_JT','PRODUCT_JT','CLAMP'}<=groups.keys()
    poses=frame['all_poses']
    sheet=Image.new('RGB',(1800,450*((len(poses)+1)//2)),'white')
    summary[tag]=[]
    for i,pose in enumerate(poses):
        actor=model(local@np.array(pose['matrix']).T+np.array(pose['tip']),gun_t,'DD3926')
        cam=renderer.GetActiveCamera()
        cam.SetFocalPoint(0,0,0)
        cam.SetPosition(*((.26,-1,.52) if tag=='part' else (.38,-.9,.65)))
        cam.SetViewUp(*((0,0,1) if tag=='part' else (0,0,1)))
        cam.ParallelProjectionOn();renderer.ResetCamera()
        window.Render()
        capture=vtk.vtkWindowToImageFilter();capture.SetInput(window);capture.ReadFrontBufferOff();capture.Update()
        img=Image.fromarray(vtk_to_numpy(capture.GetOutput().GetPointData().GetScalars()).reshape(800,1200,3)[::-1])
        assert np.std(np.asarray(img))>8
        draw=ImageDraw.Draw(img);draw.text((22,16),tag.upper()+'   /   '+pose['id']+'   |   REVIEW',font=font,fill='#183657')
        img.save('out/'+tag+'-'+pose['id']+'.png')
        sheet.paste(img.resize((675,450)),(900*(i%2)+112,450*(i//2)))
        summary[tag].append(pose['id'])
        renderer.RemoveActor(actor)
    sheet.save('out/'+tag+'-all.jpg',quality=94)
assert sum(map(len,summary.values()))==40
Path('out/index.json').write_text(json.dumps(dict(source=rev,views=summary,release=False)))
