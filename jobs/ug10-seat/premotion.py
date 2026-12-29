"""Seat swept-opening study at discrete poses, no pneumatic or robot control."""
import numpy as np, fcl, json
from scipy.spatial.transform import Rotation
def run(solids,pv,pt,out,mesh,axes):
    stock=fcl.CollisionObject(mesh(pv,pt))
    models={};pose={};trace=[]
    ident=np.eye(3);zero=np.zeros(3)
    for k,s in solids.items():
        vs,ts=s.tessellate(.04,.1)
        models[k]=mesh(np.array([v.toTuple() for v in vs]),np.array(ts))
        pose[k]=(ident,zero)
    def at(key,t):
        return fcl.CollisionObject(models[key],fcl.Transform(*t))
    def hit(a,b):return fcl.collide(a,b,fcl.CollisionRequest(),fcl.CollisionResult())>0
    def operation(name,keys,steps,axis=None,origin=None,interfaces=None):
        assert keys
        fixed={k:at(k,t) for k,t in pose.items() if k not in keys}
        clash={};last={};max_common=0.
        for step in steps:
            if origin is None:R=ident;d=step*axis
            else:
                R=Rotation.from_euler('z',step,degrees=True).as_matrix();d=origin-R@origin
            for k in keys:
                r0,d0=pose[k]
                last[k]=(R@r0,R@d0+d)
                moving=at(k,last[k])
                if hit(moving,stock):clash.setdefault(k+' vs stock',[]).append(step)
                for fk,b in fixed.items():
                    if interfaces and (k,fk) in interfaces:
                        member=solids[k].translate(tuple(d0))
                        if origin is None:member=member.translate(tuple(d))
                        else:member=member.rotate(tuple(origin),tuple(origin+[0.,0.,1.]),float(step))
                        other=solids[fk].translate(tuple(pose[fk][1]))
                        vol=abs(member.intersect(other).Volume())
                        max_common=max(max_common,vol)
                        if vol>.001:clash.setdefault(k+' vs '+fk,[]).append(step)
                        continue
                    if hit(moving,b):clash.setdefault(k+' vs '+fk,[]).append(step)
        pose.update(last)
        trace.append(dict(step=name,interface_volume_mm3=max_common,count=len(steps),contacts={k:[min(v),max(v),len(v)] for k,v in clash.items()}))
    for prefix,axis,holder in [('WideL',(-1,0,0),'WideL_tower'),('ShortL',(-1,0,0),'ShortL_tower'),('ShortR',(1,0,0),'ShortR_tower'),('SideL',(-1,0,0),'Rail1P_tower'),('SideR',(1,0,0),'SideR_tower'),('Gauge',(0,1,0),'Gauge_head')]:
        name=prefix+'_stop'
        operation(prefix+'_out',[name],range(21),np.array(axis),interfaces={(name,holder)})
    for index,y,sign in [(0,280,-1),(1,466,1)]:
        k='Rail'+str(index)
        keys=[k+'_press',k+'_screw']
        operation(k+'_lift',keys,range(1,21),np.array([0.,0.,1.]),interfaces={(k+'_screw',k+suffix) for suffix in ['_bar','_lock']})
        # Withdraw and transfer the closed-position stop only after the shoe lifts.
        pin=k+'_index'
        operation(k+'_unindex',[pin],range(41),np.array([0.,0.,1.]),
                  interfaces={(pin,k+'_bar'),(pin,k+'P_boss')})
        # Confirm the screw is completely above the stationary structure.
        assert solids[pin].BoundingBox().zmin+40>solids[k+'_bar'].BoundingBox().zmax
        operation(k+'_clear_index',[pin],range(0,201),np.array([-1.,0.,0.]))
        assert solids[pin].BoundingBox().xmax-200<min(pv[:,0].min(),solids['Plate'].BoundingBox().xmin)
        del pose[pin]
        operation(k+'_swing',keys+[k+'_bar',k+'_lock'],range(0,sign*90+sign,2*sign),origin=np.array([1158.17,y,0]),interfaces={(k+'_bar',k+suffix) for suffix in ['P_tower','P_boss','_retainer','_pivot']})
    fixed={k:at(k,t) for k,t in pose.items()}
    blocked={}
    fixture_top=max(solids[k].BoundingBox().zmax+d[2] for k,(R,d) in pose.items())
    height=max(300,int(np.ceil(fixture_top-pv[:,2].min()+25)))
    clearance=float(pv[:,2].min()+height-fixture_top)
    assert clearance>=25.
    for h in range(height+1):
        stock.setTranslation(np.array([0.,0.,float(h)]))
        for k,b in fixed.items():
            if hit(stock,b):blocked.setdefault(k,[]).append(h)
    result=dict(unload_height_mm=height,final_z_gap_mm=clearance,operations=trace,vertical_unload={k:[min(v),max(v),len(v)] for k,v in blocked.items()},assumptions='Nominal threaded and pivot interfaces excluded from mesh tests; actual tolerances and unlocking not evaluated. 1 mm lift / 2 degree rotation / at least 300 mm vertical removal. No hardware qualification.',release=False)
    (out/'staged-motion.json').write_text(json.dumps(result))
