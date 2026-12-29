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
    cfg=json.loads((tmp/'record.json').read_text())
    fixed=(abs(np.hypot(y-cfg['pivot_y'],z-cfg['pivot_z'])-10.)<.0001) & ((x<=1507.001)|(x>=1524.999))
    F=np.zeros((len(x),3)); load=np.zeros(len(x),dtype=bool)
    pads=[]
    for i,side in enumerate(('m','f')):
        X=cfg['x'+side];Y=cfg['y'+side]
        on=(abs(np.hypot(x-X,y-Y)-4.513)<.0001)&(z>53.9999)
        assert on.sum()>4
        # Conserve force and both cross moments despite unequal mesh spacing.
        rows=np.array([np.ones(on.sum()),x[on]-X,y[on]-Y])
        weights=rows.T@np.linalg.solve(rows@rows.T,np.array([1.,0.,0.]))
        assert abs(weights.sum()-1)<1.e-7
        F[on,2]=-cfg['pads'][i]*weights
        load|=on
        pads.append((on,weights))
    span=cfg['yf']-cfg['ym']
    assert fixed.sum()>4 and not np.any(fixed&load)
    fv=F.ravel()
    D=b.nodal_dofs[:,fixed].ravel()
    u=solve(*condense(K,fv,D=D))
    reaction=(K@u-fv).reshape(-1,3)
    error=np.linalg.norm(reaction[fixed].sum(0)+F.sum(0))/float(-F[:,2].sum())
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
    responses=[float(weights@disp[active,2]) for active,weights in pads]
    return dict(h_mm=h,nodes=int(len(pts)),elements=int(len(tet)),fixed=int(fixed.sum()),loads=cfg['pads'],
        applied_N=float(-F[:,2].sum()),solver_imbalance_N=float(error*(-F[:,2].sum())),moment_error_Nmm=float(moment),
        pad_mean_z_mm=responses,relative_tip_mm=abs(responses[0]-responses[1]),
        peak_vector_deflection_mm=float(np.max(np.linalg.norm(disp,axis=1))),volume_p95_MPa=float(vm[rank]),mesh_peak_MPa=float(vm.max()))

history=[]
for h in (5.,3.75,3.,2.5):
    history.append(solve_case(tmp/'beam.step',h))
    print('Beam FEM',h,history[-1],flush=True)
gmsh.finalize()
drift=[abs(x/y-1) for x,y in zip(history[-2]['pad_mean_z_mm'],history[-1]['pad_mean_z_mm'])]
(out/'beam-estimate.json').write_text(json.dumps(dict(release=False,E_MPa=200000,nu=.3,steps=history,relative_last_step=drift,
    assumption='Single linear elastic rocker. Two sleeve bands radially and tangentially fixed. Applied axial forces at tapped holes from max neutral static reactions including eccentricity. Self weight omitted in beam solve. Not a strength decision. No fit, weld heat, nonlinear contact or pivot compliance.'),indent=2))

# Linearized compatibility of the two *trial* unloaded gaps, using the
# same axial reactions for which flexure was solved. Clearances are not
# a measured contact model. Validate each end displacement separately.
cfg=json.loads((tmp/'record.json').read_text())
a,b,u,v=[cfg[k] for k in ('a','b','u','v')]
gm,gf=cfg['gaps']
d,ff=history[-1]['pad_mean_z_mm']
results=[]
for scale in (0.,1.):
    for err in (0.,-.1,.1):
        dm=gm-scale*d+err;df=gf-scale*ff-err
        roll=(b*dm+a*df)/(b*u+a*v)
        tip=(u*df-v*dm)/(b*u+a*v)
        assert abs(roll*u-tip*a-dm)<1e-8 and abs(roll*v+tip*b-df)<1e-8
        results.append(dict(peak_load_fraction=scale,opposed_height_error_mm=err,rigid_product_roll_deg=float(np.degrees(roll)),rocker_deg=float(np.degrees(tip)),end_shifts_y_mm=[float(-cfg[k]*tip) for k in ('hm','hf')],within_free_stops=bool(cfg['limits'][1]<np.degrees(tip)<cfg['limits'][0])))
(out/'closure.json').write_text(json.dumps(dict(release=False,rows=results,assumption='Small-angle free product roll against the two buttons with no side constraint. Beam bending from the isolated fixed-journal calculation. Uses original closed-pose gaps. No actual simultaneous seating, pressure, weld quality, side-screw movement or guarding proven.'),indent=2))
