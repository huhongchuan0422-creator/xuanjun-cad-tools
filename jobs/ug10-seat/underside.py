"""Use the proven underside route in the main review and recheck the entire path."""
import json,math
import numpy as np
import fcl

def check(tmp,out,tool,mesh,collide,fixed,combined,vertices,tri,tip,axis,wall,lo,hi,working,angle,table):
    chosen=json.loads((tmp/'s13-path.json').read_text())['best']
    A=np.array(chosen['axis']);R=np.array(chosen['matrix'])
    assert abs(np.linalg.det(R)-1)<1e-6 and np.linalg.norm(R@axis-A)<.00001
    assert np.linalg.norm(A-working)<.00001
    assert abs(angle-45.)<.001
    path=np.array(chosen['path'])
    relative=vertices@R.T
    assert (path[-1]+relative)[:,2].max()<-79.
    assert (path[-2]+relative)[:,1].min()>table
    ends=[tip+lo*wall,tip,tip+hi*wall]
    legs=[(p,path[0]) for p in ends]+[(ends[0],ends[2])]+list(zip(path,path[1:]))
    def shell(e):
        i,j=np.unique(np.sort(e[:,[0,1,1,2,2,0]].reshape(-1,2),axis=1),axis=0).T
        n=len(vertices)
        return np.vstack([e,e+n,np.c_[i,j,j+n],np.c_[i,i+n,j+n]])
    along=vertices@axis
    wire=(np.linalg.norm(vertices-np.outer(along,axis),axis=1)<.85)&(along<17)&(along>-.01)
    both=[shell(tri),shell(tri[~wire[tri].all(1)])]
    reports=[];hits=[];shifts=[];masks=[]
    for j,(p,q) in enumerate(legs):
        V=np.vstack([relative+p,relative+q])
        bodies=[fcl.CollisionObject(mesh(V,b)) for b in both]
        bit=collide(bodies[0])
        distance=[[float(fcl.distance(b,o,fcl.DistanceRequest(),fcl.DistanceResult())) for o in (fixed,combined)] for b in bodies]
        sample=[]
        for pt in np.linspace(p,q,int(math.ceil(np.linalg.norm(q-p)))+1):
            sample.append(collide(fcl.CollisionObject(tool,fcl.Transform(R,pt))))
            shifts.append(pt-tip)
        hits.extend(sample);masks.append(bit)
        reports.append(dict(begin=p.tolist(),end=q.tolist(),swept=bit,sample_count=len(sample),sample_hits=sum(bool(v) for v in sample),gap_mm=distance))
    common=masks[4]|masks[5]|masks[6]
    folded=[v|common for v in masks[:3]]+[masks[3]]
    approach=dict(verified_mesh=not any(masks) and not any(hits),release=False,segments=len(legs),samples=len(hits),legs=reports,roll_change_deg=chosen['spin'],reference='6c89988a5a55698a185edfa8d0b6d85bae7cbf64',gap_order='Rows full tool and wire-excluded. Columns stock and complete fixture.',limits='Fixed orientation, straight translations with no corner rounding, no wrist, hoses or workstation table.')
    (out/'S13-full.json').write_text(json.dumps(approach,indent=2))
    return R,A,chosen['spin'],hits,shifts,folded,approach
