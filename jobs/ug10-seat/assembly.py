# Evaluation only. Mesh proximity/pose screening; do not use to run equipment.
import sys, json, base64, csv
from pathlib import Path
import numpy as np
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation
import fcl
tmp,out=map(Path,sys.argv[1:])
r=json.loads((out/'regions.json').read_text())
def norm(v):return v/np.linalg.norm(v)
def mesh(v,t):
    b=fcl.BVHModel();b.beginModel(len(t),len(v));b.addSubModel(np.ascontiguousarray(v,dtype='float64'),np.ascontiguousarray(t,dtype='int32'));b.endModel()
    return b
def obj(buf):return fcl.CollisionObject(buf)
def arr(v):return np.round(v,6).tolist()
def pack(a,typ):return base64.b64encode(np.ascontiguousarray(a,dtype=typ).tobytes()).decode()
result={};diagnostics={};rows=[]
for tag in ('part','seat','tube'):
    data=np.load(tmp/(tag+'-JT.npz'));v=data['xyz'];tri=data['tri'];owner=data['owner']
    q=r['parts'][tag];zones=q['groups'];gun=q['gun_candidate']
    prior={a['seat'] for m in r['links'].values() for a in m} if tag=='seat' else set()
    keys={i:j+1 for j,g in enumerate(zones) for i in g['pieces']}
    def subset(mask):
        ids,ix=np.unique(tri[mask].ravel(),return_inverse=True)
        return v[ids],ix.reshape(-1,3)
    gv,gt=subset(owner==gun)
    pv,pt=subset(owner!=gun)
    anchor=(pv.min(axis=0)+pv.max(axis=0))/2
    raw=cKDTree(pv)
    nearest=raw.query(gv)[0]
    start=gv[nearest.argmin()]
    local=np.unique(gv[np.linalg.norm(gv-start,axis=1)<2],axis=0)
    assert len(local)==17
    start=local.mean(axis=0)
    basis=np.linalg.svd(local-start,full_matrices=False)[2]
    axis=basis[-1]
    if axis@(gv.mean(axis=0)-start)<0:axis=-axis
    radii=np.linalg.norm(local-start,axis=1)
    plane=float(np.abs((local-start)@axis).max())
    print('END',tag,plane,radii.min(),radii.max(),np.degrees(np.arccos(abs(axis))),flush=True)
    assert plane<.01 and .7<radii.max()<.8
    source_angles=np.degrees(np.arccos(np.abs(axis)))
    fixed=obj(mesh(pv,pt))
    tool=mesh(gv-start,gt)
    axial=(gv-start)@axis
    wire_vertex=(np.linalg.norm(gv-start-np.outer(axial,axis),axis=1)<.85)&(axial<17)&(axial>-.01)
    removed=wire_vertex[gt].all(axis=1)
    assert 0<removed.sum()<len(gt)
    nozzle=mesh(gv-start,gt[~removed])
    world=anchor
    nearpts=np.unique(pv,axis=0)
    parts=tri[owner!=gun];ids=owner[owner!=gun]
    normals=np.cross(v[parts[:,1]]-v[parts[:,0]],v[parts[:,2]]-v[parts[:,0]])
    centers=v[parts].mean(axis=1)
    areas=np.linalg.norm(normals,axis=1)
    valid=(areas>1e-7)&~np.isin(ids,list(keys))
    radius=0.5*np.linalg.norm(np.ptp(pv,axis=0))
    product={'vertices':pack(pv-anchor,'<f4'),'index':pack(pt,'<u4'),
      'groups':pack([keys.get(int(i),251 if i in q['circular_candidates_pending'] else 252 if i in prior else 0) for i in ids],'u1'),
      'gun':pack(gv-start,'<f4'),'gunIndex':pack(gt,'<u4'),'orig':arr(start-anchor),'axis':arr(axis),'radius':float(radius),'zones':[],
      'rings':[arr(np.array(p)-anchor) for p in q['candidate_ring_centers']]}
    product['angles']=arr(source_angles)
    if tag=='part':
        product['details']=json.loads((out/'detail.json').read_text())[tag]['items']
        subs={i:j for z in zones for j,i in enumerate(z['pieces'])}
        product['pieceIndex']=pack([subs.get(int(i),255) for i in ids],'u1')
    import importlib, cadquery as cq,traceback
    from checks import make_fixture
    name={'part':'part','seat':'frame','tube':'tube'}[tag]
    fixtures=[]
    if name=='part' and not Path(__file__).with_name(name+'.py').exists():name='trial_part'
    if Path(__file__).with_name(name+'.py').is_file():
        try:
            fixtures=make_fixture(importlib.import_module(name),tag,pv,pt,out,mesh)
        except Exception as e:
            traceback.print_exc()
            diagnostics[tag]={'build_error':str(e)}
            continue
    if fixtures:
        whole=np.load(tmp/(tag+'-layout.npz'))
        combined=obj(mesh(whole['xyz'][len(pv):],whole['tri'][len(pt):]-len(pv)))
    approach={}
    for zone in zones:
        pts=v[np.unique(tri[np.isin(owner,zone['pieces'])])]
        c=np.array(zone['center'])
        tangent=np.linalg.svd(pts-pts.mean(axis=0),full_matrices=False)[2][0]
        # Use a nearby large face only as a surrogate. It is not the certified parent face.
        rr=np.linalg.norm(centers-c,axis=1)
        weights=np.where(valid,np.minimum(areas,70.)/(2+rr)**2,0)
        pick=weights.argmax()
        normal=norm(normals[pick])
        n=normal-(normal@tangent)*tangent
        if np.linalg.norm(n)<1.e-5:raise RuntimeError('No transverse plane')
        n=norm(n)
        if (c-centers[pick])@n<0:n=-n
        transverse=norm(np.cross(tangent,n))
        best=None; lower=zone['id']=='S13'
        tricky=zone['id'] in ['P01','P02','P05','S01','S04','S05','S06','S08','S09','S13','S14','S15','S27']
        for side in ([-1,1,-2,2] if lower else [1,-1,2,-2]):
          for angle in ([45,40,50,42.5,47.5] if tag=='seat' or tricky else [45]):
           for tilt in ([0,10,-10,20,-20,30,-30] if tricky else [0]):
            if best is not None and best[0][:3]==(False,0,0):break
            target=norm((1 if abs(side)==1 else -1)*n+np.sign(side)*transverse*np.tan(np.deg2rad(angle)))
            target=norm(target+tangent*np.tan(np.deg2rad(tilt)))
            if abs(target@n)<.64278 or abs(target@n)>.76605:continue
            ang=np.arccos(np.clip(axis@target,-1,1))
            rotation=Rotation.from_rotvec(norm(np.cross(axis,target))*ang)
            tip=c+target*(max((pts-c)@target)+.3)
            label=str(side)+'_'+str(angle)+'_'+str(tilt)
            if lower:approach[label]={'axis':arr(target),'clear':0,'best_hits':9999}
            for roll in [0]+[i for i in range(-165,181,15) if i]:
                mat=(Rotation.from_rotvec(target*np.deg2rad(roll))*rotation).as_matrix()
                hits=[];onparts=set()
                trace=(pts-c)@tangent
                lo,hi=trace.min(),trace.max()
                travel=np.linspace(lo,hi,int(np.ceil(hi-lo))+1)
                shifts=[lift*target for lift in range(61)]
                shifts.extend(v*tangent for v in travel)
                shifts.extend(v*tangent+lift*target for v in (lo,hi) for lift in range(1,61))
                for ix,shift in enumerate(shifts):
                    probe=fcl.CollisionObject(tool,fcl.Transform(mat,tip+shift))
                    h=int(fcl.collide(fixed,probe,fcl.CollisionRequest(),fcl.CollisionResult())>0)
                    if ix==0 and h and best and not best[0][0]:break
                    if fixtures and fcl.collide(combined,probe,fcl.CollisionRequest(),fcl.CollisionResult()):h|=2
                    hits.append(h)
                    if best and h and (bool(hits[0]),np.count_nonzero(hits))>best[0][:2]:break
                if len(hits)!=len(shifts):continue
                count=np.count_nonzero(hits)
                if lower:
                    entry=approach[label]
                    entry['best_hits']=min(int(count),entry['best_hits'])
                    entry['clear']+=int(count==0)
                score=(bool(hits[0]),count,0 if not lower or target[2]<-.3 or target[1]<-.2 else 1,abs(angle-45),abs(roll))
                if best is None or score<best[0]:best=(score,tip,target,mat,hits,roll,sorted(onparts),angle,tilt)
                if count==0:break
          if not lower and best[0][1]==0 and best[0][3]==0:break
        _,tip,target,mat,hits,roll,touched,angle,tilt=best
        collision_ids={};touched=set();body_hits=[];depths=[]
        shifts=[lift*target for lift in range(61)]+[v*tangent for v in travel]+[v*tangent+lift*target for v in (lo,hi) for lift in range(1,61)]
        for sample,(shift,h) in enumerate(zip(shifts,hits)):
            if h&1:
                pr=fcl.CollisionObject(tool,fcl.Transform(mat,tip+shift))
                rigid=fcl.CollisionObject(nozzle,fcl.Transform(mat,tip+shift))
                if fcl.collide(fixed,rigid,fcl.CollisionRequest(),fcl.CollisionResult()):body_hits.append(sample)
                res=fcl.CollisionResult()
                fcl.collide(fixed,pr,fcl.CollisionRequest(num_max_contacts=10,enable_contact=True),res)
                for cp in res.contacts:
                    component=int(ids[cp.b1])
                    dist=float(np.linalg.norm(np.array(cp.pos)-tip-shift))
                    depths.append(round(dist,3))
                    collision_ids[component]=min(collision_ids.get(component,10000),round(dist,3))
            if h&2:
                probe=fcl.CollisionObject(tool,fcl.Transform(mat,tip+shift))
                for key,ob in fixtures:
                    if fcl.collide(ob,probe,fcl.CollisionRequest(),fcl.CollisionResult()):touched.add(key)
        touched=sorted(touched)
        print('ZONE',zone['id'],len(hits),sum(h>0 for h in hits),touched,flush=True)
        product['zones'].append(dict(id=zone['id'],tip=arr(tip),axis=arr(target),matrix=arr(mat),non_wire_samples=body_hits,far_contact=max(depths,default=0),hit_ids=collision_ids,hits=hits,travel_samples=len(travel),path_span=arr([lo,hi]),tangent=arr(tangent),fixture=touched,roll=roll,assumed_angle=angle,tilt=tilt,angle_to_proxy_normal=float(np.degrees(np.arccos(abs(target@n))))))
    diagnostics[tag]=dict(fixture_solids=len(fixtures),S13=approach,poses=product['zones'],pending_rings=len(product['rings']))
    (out/'evaluation.json').write_text(json.dumps(diagnostics))
(out/'evaluation.json').write_text(json.dumps(diagnostics))
assert len(diagnostics)==3 and all(v.get('fixture_solids',0)>0 for v in diagnostics.values()),'incomplete fixture set'
