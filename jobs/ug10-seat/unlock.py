"""Review clearances of removed fasteners only. All load transfer is a prerequisite, not simulated."""
import numpy as np,fcl,json
def remove(solids,pv,pt,out,mesh):
    remaining=dict(solids)
    def obj(s):
        v,t=s.tessellate(.04,.1)
        return mesh(np.array([p.toTuple() for p in v]),np.array(t))
    shapes={n:obj(s) for n,s in solids.items()}
    fixed={n:fcl.CollisionObject(g) for n,g in shapes.items()}
    fixed['product']=fcl.CollisionObject(mesh(pv,pt))
    records={}
    def withdraw(key,dy,mates):
        moving=remaining.pop(key)
        fixed.pop(key)
        problems={};peak=0.
        for pos in np.linspace(0,dy,int(abs(dy)*2)+1):
            vector=np.array([0.,pos,0.])
            item=fcl.CollisionObject(shapes[key],fcl.Transform(np.eye(3),vector))
            for other,body in fixed.items():
                if other in mates:
                    if abs(pos)>36:continue
                    common=moving.translate(tuple(vector)).intersect(solids[other]).Volume()
                    peak=max(peak,common)
                    if common>.001:problems.setdefault(other,float(pos))
                elif fcl.collide(item,body,fcl.CollisionRequest(),fcl.CollisionResult()):problems.setdefault(other,float(pos))
        records[key]=dict(clear=not problems,detached_at_mm=dy,first_hits=problems,peak_mate_overlap_mm3=peak)
    for g in ('Near','Far'):
        diag='Tube_'+g+'_diag_'
        clamp='Tube_'+g+'_clamp_'
        withdraw(diag+'keeper',-12,[diag+'lock_pin',diag+'lock_yoke'])
        withdraw(clamp+'keeper',-14,[clamp+'catch_pin',clamp+'catch_L'])
        withdraw(clamp+'catch_pin',46,[clamp+'catch_R',clamp+'catch_L',clamp+'spindle'])
    axis=np.array([np.cos(np.deg2rad(47)),0.,np.sin(np.deg2rad(47))])
    for g in ('Near','Far'):
        diag='Tube_'+g+'_diag_'
        key=diag+'lock_screw';part=remaining[key]
        problems={};peak=0.
        for mm in np.linspace(0,25,51):
            vector=mm*axis;obj1=fcl.CollisionObject(shapes[key],fcl.Transform(np.eye(3),vector))
            for k,b in fixed.items():
                if k==key:continue
                if k in (diag+'lock_yoke',diag+'rod'):
                    common=part.translate(tuple(vector)).intersect(solids[k]).Volume()
                    peak=max(peak,common)
                    if common>.001:problems.setdefault(k,float(mm))
                elif fcl.collide(obj1,b,fcl.CollisionRequest(),fcl.CollisionResult()):problems.setdefault(k,float(mm))
        records[key]=dict(clear=not problems,withdrawal_mm=25,first_hits=problems,peak_mate_overlap_mm3=peak)
        remaining[key]=part.translate(tuple(axis*25));fixed[key]=fcl.CollisionObject(obj(remaining[key]))
        withdraw(diag+'lock_pin',34,[diag+'lock_yoke',diag+'rod'])
    (out/'lock-clearance.json').write_text(json.dumps(records))
    return remaining
