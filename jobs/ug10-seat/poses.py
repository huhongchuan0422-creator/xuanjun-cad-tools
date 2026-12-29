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
        best=None
        for side in [1,-1,2,-2]:
            target=norm((1 if abs(side)==1 else -1)*n+np.sign(side)*transverse)
            ang=np.arccos(np.clip(axis@target,-1,1))
            rotation=Rotation.from_rotvec(norm(np.cross(axis,target))*ang)
            for roll in range(-165,181,15):
                mat=(Rotation.from_rotvec(target*np.deg2rad(roll))*rotation).as_matrix()
                # Simplified end of wire: project from geometric centre to nearest visible envelope.
                tip=c+target*(max((pts-c)@target)+.3)
                hits=[]
                for lift in range(61):
                    probe=fcl.CollisionObject(tool,fcl.Transform(mat,tip+lift*target))
                    hits.append(int(fcl.collide(fixed,probe,fcl.CollisionRequest(num_max_contacts=1),fcl.CollisionResult())>0))
                score=(hits[0],sum(hits),abs(roll),abs(side),-side)
                if best is None or score<best[0]:best=(score,tip,target,mat,hits,roll)
        _,tip,target,mat,hits,roll=best
        full=hits;hits=[full[j] for j in (0,5,10,15,20,25,60)]
        product['zones'].append({'id':zone['id'],'center':arr(c-anchor),'tip':arr(tip-anchor),'axis':arr(target),'matrix':arr(mat),'full':full,'hits':hits,'roll':roll,'face':int(ids[pick]),'fit':round(float(rr[pick]),3)})
        rows.append([tag,zone['id'],*arr(c),*arr(tip),*arr(target),roll,*full,'NOT_VERIFIED'])
    diagnostics[tag]={'screened':len(zones),'possible_hits':[e['id'] for e in product['zones'] if any(e['full'])],'rings':len(product['rings']),'origin':arr(anchor),'source_tip_estimate':arr(start),'source_axis_estimate':arr(axis),'tip_vertices':len(local),'angle_to_global_axes':arr(source_angles),'plane_residual':plane,'source_angular_approval':False}
    result[tag]=product
(out/'pose-screen.json').write_text(json.dumps(diagnostics,indent=2))
with (out/'poses.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.writer(f);w.writerow(['model','zone','box_x','box_y','box_z','tip_x_est','tip_y_est','tip_z_est','axis_x','axis_y','axis_z','roll',*['mm'+str(i) for i in range(61)],'actual_work_angle']);w.writerows(rows)
(tmp/'data.js').write_text(json.dumps(result,separators=(',',':')))
view=Path(__file__).with_name('review.html')
if view.exists():(out/'UG10-weld-review.html').write_text(view.read_text().replace('/*MODEL*/{}',(tmp/'data.js').read_text()))
