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
    # The common stand is fixed on its base. Load arrows on the female
    # feed thread follow the cartridge axis and conserve both moments.
    direction=np.array([np.cos(np.radians(58.)),0.,np.sin(np.radians(58.))])
    local=pts-[1613.866,307.,168.945]
    s=local@direction
    transverse=np.c_[local[:,1],local[:,2]*direction[0]-local[:,0]*direction[2]]
    fixed=z<24.00001
    on=(abs(np.linalg.norm(transverse,axis=1)-15.3505)<.0001)&(s>72-.001)&(s<=120.001)
    rows=np.vstack((np.ones(on.sum()),transverse[on].T))
    weights=rows.T@np.linalg.solve(rows@rows.T,np.array([1.,0.,0.]))
    assert on.sum()>10 and fixed.sum()>5 and min(weights)>0
    F=np.zeros((len(x),3));F[on,:]=1000.*weights[:,None]*direction[None,:]
    fv=F.ravel()
    D=b.nodal_dofs[:,fixed].ravel()
    u=solve(*condense(K,fv,D=D))
    reaction=(K@u-fv).reshape(-1,3)
    error=np.linalg.norm(reaction[fixed].sum(0)+F.sum(0))/1000.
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
    arm=float(weights@(disp[on]@direction))
    assert arm>0
    return dict(h_mm=h,elements=len(tet),mm_per_kN=arm,p95_MPa_per_kN=float(vm[rank]),max_MPa_per_kN=float(vm.max()),force_error_N=float(error*1.e3),moment_error_Nmm=float(moment))
history=[]
for h in (5.,3.7,3.,2.4):
    history.append(solve_case(tmp/'stand.step',h))
    print('Stand FEM',history[-1],flush=True)
gmsh.finalize()
import itertools,csv
with (tmp/'section-inertia.csv').open() as f: rows=list(csv.DictReader(f))
Y=np.array([float(r['y']) for r in rows])
assert (Y[0],Y[-1],len(Y))==(252,515,264)
section=np.array([float(r['curvature_along_per_M_over_E']) for r in rows])
stress=np.array([float(r['stress_per_M']) for r in rows])
S=np.array([307.,357.,410.,460.])
ix=np.searchsorted(Y,S)
arm=history[-1]['mm_per_kN']/1000.
# Unit load curvature for each actual station. Virtual work integrates the
# flexibility matrix and gives force-to-displacement influence at any Y.
def moment(y):
    x=Y-Y[0];a=y-Y[0];L=Y[-1]-Y[0]
    return np.where(x<=a,x*(L-a)/L,a*(L-x)/L)
influence=np.array([moment(y) for y in Y])
basis=influence[ix]
weights=section/200000.;weights[[0,-1]]*=.5
deflection=(influence*weights)@basis.T
C=deflection[ix]+arm*np.eye(4)
assert np.linalg.eigvalsh(C).min()>0
audit=json.loads((out/'R20.json').read_text())
gap=np.array([q['contact_approach_mm'] for q in json.loads((tmp/'passive.json').read_text())['heads']])
k=audit['coil']['rate']
states=[]
for mask in itertools.product((0,1),repeat=4):
    if sum(mask)<1:continue
    for rate in itertools.product((.8,1.2),repeat=4):
        for compression in itertools.product((6.1,6.7),repeat=4):
            active=np.array(mask)==1
            stiffness=np.array(rate)*k*active
            F=np.linalg.solve(np.eye(4)+stiffness[:,None]*C,stiffness*(np.array(compression)-gap))
            loss=C@F+gap
            states.append(dict(remaining=sum(mask),mask=''.join(map(str,mask)),F=F.tolist(),
             force_min=float(F[active].min()),force_max=float(F.max()),to_lip_mm=float(.8-loss[active].max()),
             beam_max_mm=float((deflection@F).max()),tube_stress_MPa=float((basis.T@F*stress).max()),support_flex_mm=float(arm*F.max())))
report=[]
for n in range(1,5):
    group=[s for s in states if s['remaining']==n]
    report.append(dict(active=n,rows=len(group),min_force_N=min(v['force_min'] for v in group),max_force_N=max(v['force_max'] for v in group),
              worst=min(group,key=lambda q:q['to_lip_mm']),max_sag_mm=max(q['beam_max_mm'] for q in group),stop_count=sum(q['to_lip_mm']<=0 for q in group)))
(out/'support-flex.json').write_text(json.dumps(dict(release=False,mesh=history,C_mm_per_N=C.tolist(),conditions=report,total=len(states),
    limits='Incremental normal forces only on tube sections sampled from display mesh. Assumes common linear material E=200 GPa and rigid table underside. No thread compliance, bolt stretch, contact crushing, gravity, heat or base distortion. Rate and compression corners only. Stop engagement invalidates the free spring solution.'),indent=2))
