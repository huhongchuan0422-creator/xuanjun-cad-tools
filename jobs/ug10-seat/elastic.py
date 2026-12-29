"""Elastic component screens. These are unit load studies, not machine settings."""
import numpy as np, gmsh,sys,json
from pathlib import Path
from skfem import MeshTet, Basis,ElementVector,ElementTetP1,asm,condense,solve
from skfem.models.elasticity import linear_elasticity,lame_parameters
tmp,out=map(Path,sys.argv[1:])
gmsh.initialize()
gmsh.option.setNumber("General.Terminal",0)
gmsh.option.setNumber("General.NumThreads",2)
def solve_case(path,h):
    gmsh.clear()
    gmsh.model.occ.importShapes(str(path));gmsh.model.occ.synchronize()
    assert len(gmsh.model.getEntities(3))==1
    for k in ['Mesh.MeshSizeMin','Mesh.MeshSizeMax']:gmsh.option.setNumber(k,h)
    gmsh.model.mesh.generate(3)
    tags,coords,_=gmsh.model.mesh.getNodes()
    order=tags.argsort()
    idx=order[np.searchsorted(tags[order],gmsh.model.mesh.getElementsByType(4)[1])].reshape(-1,4)
    points=coords.reshape(-1,3)
    used,indices=np.unique(idx.ravel(),return_inverse=True)
    pts=points[used];tet=indices.reshape(-1,4)
    m=MeshTet(pts.T.copy(),tet.T.copy())
    b=Basis(m,ElementVector(ElementTetP1()))
    K=asm(linear_elasticity(*lame_parameters(200000.,.3)),b)
    x,y,z=pts.T
    xm,ym,zm=np.ptp(pts,axis=0)/2+pts.min(axis=0)
    tag=path.stem
    if tag.startswith('part'):
        fixed=y>y.max()-.001
        load=(y<y.min()+23.99999)&(z<z.min()+.001)
        if np.sum(load)<5:load=(y<=y.min()+24.001)&(z<z.min()+.001)
        # Actual line of action at elevation of workpiece below the bracket;
        # equivalent eccentric force and moment are applied to the bridge.
        zc=float((tmp/('load-s4.txt' if tag=='part-s4' else 'load-z.txt')).read_text())
        F=np.zeros((len(x),3));F[load,1]=-1000/load.sum()
        dy=y[load]-np.mean(y[load])
        F[load,2]=(zc-np.mean(z[load]))*1000*dy/(dy@dy)
        span=np.ptp(y);width=np.ptp(x);height=np.ptp(z)
    else:
        l,r=x.min(),x.max()
        pivot,tip,rad,ring={'seat-long':(l+14,r-14,9,5.5),'seat-near':(r-14,l+14,9,5.5),'tube-arm':(l+12,r-12,8.1,5.1),'staged-arm':(l+12,r-12,6.1,5)}[tag]
        fixed=np.abs(np.hypot(x-pivot,y-ym)-rad)<.001
        load=np.abs(np.hypot(x-tip,y-ym)-ring)<.001
        F=np.zeros((len(x),3));F[load,2]=1000/load.sum()
        span=abs(pivot-tip);width=np.ptp(y);height=np.ptp(z)
    assert fixed.sum()>4 and load.sum()>4 and not np.any(fixed&load),(tag,fixed.sum(),load.sum())
    fv=F.ravel()
    D=b.nodal_dofs[:,fixed].ravel()
    u=solve(*condense(K,fv,D=D))
    reaction=(K@u-fv).reshape(-1,3)
    error=np.linalg.norm(reaction[fixed].sum(0)+F.sum(0))/1000
    moment=np.linalg.norm(np.cross(pts[fixed]-pts.mean(0),reaction[fixed]).sum(0)+np.cross(pts-pts.mean(0),F).sum(0))
    assert error<1e-6 and moment<.05,(error,moment)
    # Element-constant equivalent stress; volume percentile avoids singular point ranking.
    A=pts[tet[:,1:]]-pts[tet[:,0,None]]
    disp=u.reshape(-1,3);G=np.linalg.solve(A,disp[tet[:,1:]]-disp[tet[:,0,None]])
    strain=(G+G.transpose(0,2,1))*.5
    dev=strain-np.trace(strain,axis1=1,axis2=2)[:,None,None]*np.eye(3)/3
    vm=np.sqrt(1.5*(dev*dev).sum((1,2)))*200000/1.3
    weight=np.abs(np.linalg.det(A));ix=vm.argsort()
    rank=ix[np.searchsorted(np.cumsum(weight[ix]),.95*weight.sum())]
    result=dict(h_mm=h,nodes=len(pts),elements=len(tet),load_nodes=int(load.sum()),fixed_nodes=int(fixed.sum()),span_mm=span,force_relative_error=error,moment_error_Nmm=moment,compliance_mm_per_kN=float(fv@u/1000),peak_displacement_mm=float(np.linalg.norm(disp,axis=1).max()),volume_p95_mpa=float(vm[rank]),raw_peak_mpa=float(vm.max()))
    assert result['compliance_mm_per_kN']>0
    return result
results={}
for path in sorted((tmp/'members').glob('*.step')):
    records=[solve_case(path,h) for h in ((5.,3.5,2.8,2.2) if not path.stem.startswith("part-") else (5.,3.5,2.8))]
    change=abs(records[-2]['compliance_mm_per_kN']/records[-1]['compliance_mm_per_kN']-1)
    results[path.stem]=dict(meshes=records,relative_compliance_change=change)
    print('FEM',path.stem,change,flush=True)
    (out/'elastic.json').write_text(json.dumps(dict(release=False,E_MPa=200000.,nu=.3,load_N=1000,scope='Isolated linear tetrahedra. Fixed bore or fixed bridge rear face. No joint, contact, yield or strength certification.',members=results),indent=2))
gmsh.finalize()
assert len(results)==6
