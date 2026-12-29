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
        clash={};last={}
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
                    if interfaces and (k,fk) in interfaces:continue
                    if hit(moving,b):clash.setdefault(k+' vs '+fk,[]).append(step)
        pose.update(last)
        trace.append(dict(step=name,count=len(steps),contacts={k:[min(v),max(v),len(v)] for k,v in clash.items()}))
    for k,a in axes.items():
        # Sliding pairs are checked independently with exact volume intersections.
        pose[k]=(ident,np.array(a)*16.)
    guide=[k for k in pose if k.startswith('SF_G2_')]
    if guide:
        bearing={('SF_G2_CARRIER','SF_GB_SHOULDER')}
        vols=[solids['SF_G2_CARRIER'].rotate((1163,310,0),(1163,310,1),i).intersect(solids['SF_GB_SHOULDER']).Volume() for i in range(0,91,2)]
        trace.append(dict(step='bearing',count=len(vols),peak_mm3=max(vols),contacts={} if max(vols)<.001 else {'bearing':max(vols)}))
        operation('gage_turn_deg',guide,range(0,91,2),origin=np.array([1163.,310.,0.]),interfaces=bearing)
        operation('guide_lift_off',guide,range(0,321),axis=np.array([0.,0.,1.]),interfaces=bearing)
        for key in guide:del pose[key]
    options={}
    def spin_clearance(keys,origin,angle,lift):
        def combine(selected,offset):
            pts=[];faces=[];num=0
            for k in selected:
                vs,ts=solids[k].tessellate(.04,.1)
                R,d=pose[k]
                verts=np.array([v.toTuple() for v in vs])@R.T+d+offset
                pts.append(verts);faces.append(np.array(ts)+num);num+=len(verts)
            return np.vstack(pts),np.vstack(faces)
        moving,t=combine(keys,np.array([0.,0.,float(lift)]))
        other=fcl.CollisionObject(mesh(*combine([k for k in pose if k not in keys],zero)))
        model=mesh(moving,t)
        radius=np.linalg.norm((moving-origin)[:,:2],axis=1).max()
        distances=[]
        for a in np.linspace(0,angle,91):
            R=Rotation.from_euler('z',a,degrees=True).as_matrix()
            probe=fcl.CollisionObject(model,fcl.Transform(R,origin-R@origin))
            distances.append(min(float(fcl.distance(probe,b,fcl.DistanceRequest(),fcl.DistanceResult())) for b in (stock,other)))
            if distances[-1]<=0:break
        return dict(lift=lift,checked=len(distances),min_sample=min(distances),bound=min(distances)-2*radius*np.sin(np.deg2rad(.25)))
    for n,x,y,angle,lift in [(1,1713.868,246,90,78),(2,1713.868,470,-90,78),(3,1094.17,487,90,32)]:
        prefix='SF_A'+str(n)+'P_'
        group=[prefix+s for s in ['ARM','AXLE','RETAINER','ADJUSTER','JAM','LOCK','INDEX','INDEX_NUT','INDEX_WASHER']]+['SF_A'+str(n)+'_JAW']
        trials=[]
        for h in ([16,24,32,40,48,56,64,72,78] if n<3 else [8,12,16,20,24,28,32]):
            trials.append(spin_clearance(group,np.array([x,y,0.]),angle,h))
        usable=[s for s in trials if s['bound']>=3 and s['checked']==91]
        if not usable:raise RuntimeError('No qualified lift for '+prefix)
        lift=usable[0]['lift']
        options[prefix]=dict(chosen=lift,tests=trials)
        touch={(prefix+k,prefix+'ROD') for k in ('ARM','AXLE')}
        operation(prefix+'lift_mm',group,range(lift+1),np.array([0.,0.,1.]),interfaces=touch)
        # Include the full extending cylinder for all subsequent poses.
        # During lift this is the union of the added occupied volumes.
        import cadquery as cq
        name=prefix+'EXTENSION'
        b=solids[prefix+'ROD'].BoundingBox()
        ext=cq.Solid.makeCylinder(b.xlen/2,lift,(x,y,b.zmax))
        vertices,faces=ext.tessellate(.04,.1)
        models[name]=mesh(np.array([v.toTuple() for v in vertices]),np.array(faces))
        solids=dict(solids);solids[name]=ext;pose[name]=(ident,zero)
        body=at(name,pose[name]);obstacles={}
        if hit(body,stock):obstacles['product']=True
        for j,t0 in pose.items():
            if j in (name,prefix+'ROD') or j in group:continue
            if hit(body,at(j,t0)):obstacles[j]=True
        trace.append(dict(step=name,count=1,contacts=obstacles))
        pivot_pairs={(prefix+s,name) for s in ('ARM','AXLE')}
        operation(prefix+'turn_deg',group,range(0,angle+(1 if angle>0 else -1),2 if angle>0 else -2),origin=np.array([x,y,0.]),interfaces=pivot_pairs)
    (out/'lift-study.json').write_text(json.dumps(options))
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
    result=dict(unload_height_mm=height,final_z_gap_mm=clearance,operations=trace,vertical_unload={k:[min(v),max(v),len(v)] for k,v in blocked.items()},assumptions='Added coaxial extension envelope; piston internals unverified; fixed guide bearing contacts need volume review. Retraction independently checked. 1 mm lift / 2 degree rotation / at least 300 mm vertical removal. No hardware qualification.',release=False)
    (out/'seat-motion.json').write_text(json.dumps(result))
