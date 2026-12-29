"""Per-land fit and straight withdrawal sweep."""
import numpy as np,json,math,fcl
def verify(solids,work,out,mesh):
    a=math.radians(47)
    shift=22*np.array([math.cos(a),0.,math.sin(a)])
    def tess(s):
        v,t=s.tessellate(.04,.1)
        return np.array([p.toTuple() for p in v]),np.array(t,dtype=np.int32)
    def gap(a,b):return float(fcl.distance(a,b,fcl.DistanceRequest(),fcl.DistanceResult()))
    # Only the open state permits retraction of the piston.
    solids={k:(s.translate(tuple(shift*25/22)) if k.endswith('_diag_lock_screw') else s) for k,s in solids.items() if not k.endswith(('_diag_lock_pin','_diag_keeper'))}
    fixed={k:fcl.CollisionObject(mesh(*tess(v))) for k,v in solids.items() if not ('_diag_pack_' in k or '_diag_washer_' in k) and not k.endswith(('_diag_tip','_diag_rod','_diag_plunger','_diag_pack_envelope','_diag_jacket','_diag_endcap'))}
    result={}
    for st in ['Near','Far']:
        key='Tube_'+st
        lands=[]
        for face in solids[key+'_V_saddle'].Faces():
            if face.geomType()!='PLANE':continue
            n=face.normalAt().toTuple()
            if n[2]>.1 and abs(n[0])>.1 and abs(n[1])<1e-6:
                lands.append([list(n),gap(fcl.CollisionObject(mesh(*tess(face))),work)])
        assert len(lands)==2
        report={}
        for name in ('tip','rod','jacket','endcap','plunger',*[k[len(key+'_diag_'):] for k in solids if k.startswith((key+'_diag_pack_',key+'_diag_washer_'))]):
            shift=(21.6 if name in ('tip','plunger') else 22)*np.array([math.cos(a),0.,math.sin(a)])
            v,t=tess(solids[key+'_diag_'+name])
            i,j=np.unique(np.sort(t[:,[0,1,1,2,2,0]].reshape(-1,2),axis=1),axis=0).T
            N=len(v)
            swept=fcl.CollisionObject(mesh(np.vstack((v,v+shift)),np.vstack((t,t+N,np.c_[i,j,j+N],np.c_[i,i+N,j+N]))))
            ds={k:gap(swept,other) for k,other in fixed.items() if not (name=="rod" and k==key+"_diag_housing")}
            report[name]=dict(stock=gap(swept,work),others=min(ds.values()),closest=min(ds,key=ds.get),touching=[k for k,v in ds.items() if v<=0])
        result[st]=dict(lands=lands,stroke=report)
    (out/'land-check.json').write_text(json.dumps(result))
