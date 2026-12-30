"""Conditional swing screen for ACQS size only. No assertion of vendor fit."""
import numpy as np
import fcl,json
from scipy.spatial.transform import Rotation

def run(solids,pv,pt,mesh,out):
    keys=('A1','A2','A3','S4')
    model={}
    def obj(v,t):return fcl.CollisionObject(mesh(np.asarray(v,float),np.asarray(t,np.int32)))
    for n,s in solids.items():
        v,t=s.tessellate(.04,.1)
        model[n]=obj([p.toTuple() for p in v],t)
    model['workpiece']=obj(pv,pt)
    data={}
    for width in (64,71):
        poses={};rows={}
        for key in keys:
            hinge=np.array(solids[key+'_HINGE'].Center().toTuple())
            jaw=np.array(solids[key+'_JAW'].Center().toTuple())
            center=np.array([jaw[0],524-90.5/2,jaw[2]])
            poses[key]=(hinge,center)
        for key in keys:
            pivot,center=poses[key]
            fixed={k:v for k,v in model.items() if k not in {key+'_'+s for s in ('SLIDE','GUIDE','NUT','CLAMP_BODY','JAW','STOP_SLEEVE','LOCKPIN','LOCKPIN_END')}}
            collisions={}
            for deg in range(97):
                R=Rotation.from_euler('x',-deg,degrees=True).as_matrix()
                probe=fcl.CollisionObject(fcl.Box(width,90.5,width),fcl.Transform(R,pivot+R@(center-pivot)))
                for n,other in fixed.items():
                    if fcl.collide(probe,other,fcl.CollisionRequest(),fcl.CollisionResult()):
                        collisions.setdefault(n,[]).append(deg)
            rows[key]={n:[min(v),max(v),len(v)] for n,v in collisions.items()}
        data[width]=rows
    (out/'part-envelope41.json').write_text(json.dumps(dict(approval=False,angles=data,
        limits='Independent swing with other clamps closed. First and last contact and sample count at 1 degree steps. Includes boundary contact. Box 90.5 mm long. Rod, joints, adapters and hoses omitted.')))
