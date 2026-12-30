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
for tag in ('seat',):
    data=np.load(tmp/(tag+'-JT.npz'));v=data['xyz'];tri=data['tri'];owner=data['owner']
    q=r['parts'][tag];zones=q['groups'];gun=q['gun_candidate']
    prior={a['seat'] for m in r['links'].values() for a in m} if tag=='seat' else set()
    keys={i:j+1 for j,g in enumerate(zones) for i in g['pieces']}
    def subset(mask):
        ids,ix=np.unique(tri[mask].ravel(),return_inverse=True)
        return v[ids],ix.reshape(-1,3)
    gv,gt=subset(owner==gun)
    all_stock=owner!=gun
    # Two brackets on the left rail, with their bracket hardware and all markings at that joint.
    joint_ids=['S03','S04','S05','S08','S09','S13','S14','S15','S16','S19','S20']
    retained={10,35,57,74,98,125,127,134,145,147,158,173}
    retained.update(i for zone in zones if zone['id'] in joint_ids for i in zone['pieces'])
    stock=np.isin(owner,list(retained))
    pv,pt=subset(stock)
    ap,at=subset(all_stock)
    zones=[z for z in zones if z['id'] in ('S05','S08','S14')]
    (out/'sequence.json').write_text(json.dumps(dict(retained=sorted(retained),absent=sorted(set(map(int,owner[all_stock]))-retained),marks=joint_ids)))
    anchor=(pv.min(axis=0)+pv.max(axis=0))/2
    raw=cKDTree(ap)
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
    parts=tri[stock];ids=owner[stock]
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
    name={'part':'part','seat':'preop','tube':'tube'}[tag]
    fixtures=[]
    if name=='part' and not Path(__file__).with_name(name+'.py').exists():name='trial_part'
    if Path(__file__).with_name(name+'.py').is_file():
        try:
            fixtures=make_fixture(importlib.import_module(name),'staged',pv,pt,out,mesh)
        except Exception as e:
            traceback.print_exc()
            diagnostics[tag]={'build_error':str(e),'frames':[(f.name,f.lineno) for f in traceback.extract_tb(e.__traceback__)]}
            continue
    if fixtures:
        whole=np.load(tmp/('staged-layout.npz'))
        combined=obj(mesh(whole['xyz'][len(pv):],whole['tri'][len(pt):]-len(pv)))
    # With the rail released from its first station, test closing the two ends along Y. Keep the entire subassembly and omit only final-operation weld beads from the insertion probe.
    insertion={};detail={}
    block_models={i:obj(mesh(*subset(owner==i))) for i in retained}
    earlier={i['seat'] for i in r['links']['part']}
    for side,direction,extra in [('low',-1,[124,194,6,142]),('high',1,[41,37,13,66,180])]:
        comps=set(extra)|{i for i in earlier if (v[tri[owner==i].ravel(),1].mean()-380)*direction>0}
        result=[]
        for i in sorted(comps-retained):
            xyz,tt=subset(owner==i)
            carrier=mesh(xyz,tt)
            blocked=[]
            for travel_y in [100,60,40,30,20,15,12,10,8,6,4,3,2,1,.5,.1,0]:
                part=fcl.CollisionObject(carrier,fcl.Transform(np.eye(3),np.array([0.,direction*travel_y,0.])))
                if fcl.collide(fixed,part,fcl.CollisionRequest(),fcl.CollisionResult()):blocked.append(travel_y)
            if blocked:
                result.append([i,blocked])
                detail[i]={}
                for travel_y in [12,8,4,1,0]:
                    moving=fcl.CollisionObject(carrier,fcl.Transform(np.eye(3),np.array([0.,direction*travel_y,0.])))
                    for piece,test in block_models.items():
                        report=fcl.CollisionResult()
                        if fcl.collide(test,moving,fcl.CollisionRequest(num_max_contacts=60,enable_contact=True),report):
                            xyz=np.array([c.pos for c in report.contacts])
                            detail[i].setdefault(piece,[]).append([travel_y,arr(xyz.min(0)),arr(xyz.max(0))])
    
        insertion[side]=dict(count=len(comps-retained),blocked=result)
    # Independently intersect the original triangle sets at nominal placement.
    import vtk
    from vtk.util.numpy_support import numpy_to_vtk,numpy_to_vtkIdTypeArray,vtk_to_numpy
    def surface(i):
        vv,tt=subset(owner==i)
        p=vtk.vtkPolyData();node=vtk.vtkPoints();node.SetData(numpy_to_vtk(vv,deep=True));p.SetPoints(node)
        cells=vtk.vtkCellArray();cells.SetData(3,numpy_to_vtkIdTypeArray(tt.astype(np.int64).ravel(),deep=True));p.SetPolys(cells)
        return p
    validation={}
    for i in [37,194]:
        test=vtk.vtkCollisionDetectionFilter()
        for j,code in enumerate([158,i]):
            test.SetInputData(j,surface(code))
            transform=vtk.vtkTransform();transform.Identity();test.SetTransform(j,transform)
        test.SetBoxTolerance(0);test.SetCellTolerance(0);test.SetCollisionModeToAllContacts();test.Update()
        count=test.GetNumberOfContacts()
        coords=vtk_to_numpy(test.GetContactsOutput().GetPoints().GetData()) if count else None
        validation[i]=dict(contact_pairs=count,limits=[arr(coords.min(0)),arr(coords.max(0))] if count else [])
    (out/'independent.json').write_text(json.dumps(validation))
    (out/'contact_detail.json').write_text(json.dumps(detail))
    (out/'insertion.json').write_text(json.dumps(insertion))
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
        old=next(z for z in json.loads((tmp/'prior.json').read_text())[tag]['poses'] if z['id']==zone['id'])
        t0=np.array(old['tangent']);assert np.dot(tangent,t0)>.99999
        trace=(pts-c)@tangent
        lo,hi=trace.min(),trace.max()
        travel=np.linspace(lo,hi,int(np.ceil(hi-lo))+1)
        def collide(body):
            return int(fcl.collide(fixed,body,fcl.CollisionRequest(),fcl.CollisionResult())>0)+2*int(fcl.collide(combined,body,fcl.CollisionRequest(),fcl.CollisionResult())>0)
        def shifts_for(direction):
            return [lift*direction for lift in range(61)]+[v*tangent for v in travel]+[v*tangent+lift*direction for v in (lo,hi) for lift in range(1,61)]
        def sweep(mat,tip,target):
            v0=(gv-start)@mat.T+tip
            edges=np.unique(np.sort(gt[:,[0,1,1,2,2,0]].reshape(-1,2),axis=1),axis=0)
            i,j=edges.T;nn=len(v0)
            shell=np.vstack([gt,gt+nn,np.c_[i,j,j+nn],np.c_[i,i+nn,j+nn]])
            def extrude(base,delta):
                return mesh(np.vstack([base,base+delta]),shell)
            retreat=extrude(v0,60*target)
            checks=[collide(fcl.CollisionObject(retreat,fcl.Transform(np.eye(3),d*tangent))) for d in (lo,0,hi)]
            checks.append(collide(obj(extrude(v0+lo*tangent,(hi-lo)*tangent))))
            return checks
        def check(mat,tip,target):
            return [collide(fcl.CollisionObject(tool,fcl.Transform(mat,tip+d))) for d in shifts_for(target)]
        tip,target,mat=map(np.array,[old['tip'],old['axis'],old['matrix']])
        angle,tilt,roll=old['assumed_angle'],old['tilt'],old['roll']
        hits=check(mat,tip,target);swept=sweep(mat,tip,target)
        before=dict(count=sum(bool(h) for h in hits),sweep=swept,prior=sum(bool(h) for h in old['hits']))
        # Recreate the rigid pose from full-precision vectors. Register the complete segment with zero tangential shift.
        target=norm(target)
        mat=Rotation.from_matrix(mat).as_matrix()
        along=norm(target-(target@tangent)*tangent)
        lift_gap=.3;attempts=0
        tip=c+along*(max((pts-c)@along)+lift_gap)
        hits=check(mat,tip,target);swept=sweep(mat,tip,target)
        before['reregistered']=sum(bool(h) for h in hits)
        blocker={}
        if True:
            def find():
                preferred={'S05':[0,-1,-1],'S08':[0,1,-1],'S14':[1,-1,0]}.get(zone['id'],old['axis'])
                for gap in (.3,.75,1.25,2.,3.):
                    for lean in (0,10,-10,20,-20,30,-30,35,-35,40,-40,45,-45):
                        for deg in (45,42.5,47.5,40,50):
                            axial_component=np.sin(np.deg2rad(lean))
                            normal_component=np.sin(np.deg2rad(deg))*np.cos(np.deg2rad(lean))
                            remainder=1-axial_component**2-normal_component**2
                            if remainder<.04:continue
                            dirs=[norm(s*normal_component*n+h*np.sqrt(remainder)*transverse+axial_component*tangent) for s in (1,-1) for h in (1,-1)]
                            for direction in sorted(dirs,key=lambda x:-x@preferred):
                                along=norm(direction-direction@tangent*tangent)
                                # Preserve original full travel. Offset perpendicular to the seam rather than shifting off its ends when tilted.
                                tip0=c+along*(max((pts-c)@along)+gap)
                                rot=Rotation.from_rotvec(norm(np.cross(axis,direction))*np.arccos(np.clip(axis@direction,-1,1)))
                                for spin in (0,90,-90,180,45,-45,135,-135,15,-15,30,-30,60,-60,75,-75,105,-105,120,-120,150,-150,165,-165):
                                    matrix=(Rotation.from_rotvec(direction*np.deg2rad(spin))*rot).as_matrix()
                                    counter[0]+=1
                                    block=False
                                    for offset in (0*tangent,lo*tangent,hi*tangent,60*direction,lo*tangent+60*direction,hi*tangent+60*direction):
                                        pr=fcl.CollisionObject(tool,fcl.Transform(matrix,tip0+offset))
                                        res=fcl.CollisionResult()
                                        if fcl.collide(fixed,pr,fcl.CollisionRequest(enable_contact=True),res):
                                            key=str(int(ids[res.contacts[0].b1]))
                                            blocker[key]=blocker.get(key,0)+1;block=True;break
                                        if fcl.collide(combined,pr,fcl.CollisionRequest(),fcl.CollisionResult()):
                                            blocker['fixture']=blocker.get('fixture',0)+1;block=True;break
                                    if block:continue
                                    mask=sweep(matrix,tip0,direction)
                                    if any(mask):continue
                                    sampled=check(matrix,tip0,direction)
                                    if not any(sampled):return tip0,direction,matrix,deg,lean,spin,gap,sampled,mask
                return None
            counter=[0];found=find();attempts=counter[0]
            if found:tip,target,mat,angle,tilt,roll,lift_gap,hits,swept=found
        work_angle=float(np.degrees(np.arcsin(abs(norm(target-target.dot(tangent)*tangent)@n))))
        assert 39.9998<=work_angle<=50.0002
        assert abs(np.linalg.det(mat)-1)<1e-6 and np.linalg.norm(mat@axis-target)<.00001
        assert abs((tip-c)@tangent)<.0001
        fixed_all=obj(mesh(ap,at))
        staged_obj=fixed
        fixed=fixed_all
        full_check=sweep(mat,tip,target)
        fixed=staged_obj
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
        product['zones'].append(dict(id=zone['id'],full_check=full_check,before=before,blockers=blocker,work_angle=work_angle,reference_mesh=int(ids[pick]),swept=swept,search_count=attempts,projection_gap=lift_gap,tip=arr(tip),axis=arr(target),matrix=arr(mat),non_wire_samples=body_hits,far_contact=max(depths,default=0),hit_ids=collision_ids,hits=hits,travel_samples=len(travel),path_span=arr([lo,hi]),tangent=arr(tangent),fixture=touched,roll=roll,assumed_angle=angle,tilt=tilt,angle_to_proxy_normal=float(np.degrees(np.arccos(abs(target@n))))))
    import collision23, assembly23
    collision23.gun('staged',fixtures,product['zones'],gv-start,gt,out,mesh)
    assembly23.embed(out,'staged',pv,pt,gv-start,gt,product['zones'])
    import face42
    face42.run(out,'staged',pv,pt,owner[stock],keys,gv-start,gt,product['zones'],mesh)
    diagnostics[tag]=dict(fixture_solids=len(fixtures),S13=approach,poses=product['zones'],pending_rings=len(product['rings']))
    (out/'stage-evaluation.json').write_text(json.dumps(diagnostics))
(out/'stage-evaluation.json').write_text(json.dumps(diagnostics))
assert len(diagnostics)==1 and all(v.get('fixture_solids',0)>0 for v in diagnostics.values()),'incomplete fixture set'
