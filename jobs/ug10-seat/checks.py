import cadquery as cq, numpy as np, fcl,json,itertools
def make_fixture(module,tag,pv,pt,out,mesh):
    solids={};assembly=cq.Assembly(name=tag+'_REVIEW_ONLY')
    def add(name,solid):
        if isinstance(solid,cq.Workplane):
            assert len(solid.vals())==1,name
            solid=solid.val()
        assert name not in solids and len(solid.Solids())==1 and solid.isValid() and solid.Volume()>0,name
        solids[name]=solid.Solids()[0]
    work=fcl.CollisionObject(mesh(pv,pt))
    def fit(factory,limit):
        def contact(s):
            a=factory(s);vs,ts=a.tessellate(.04,.1)
            ob=fcl.CollisionObject(mesh(np.array([v.toTuple() for v in vs]),np.array(ts)))
            return fcl.collide(ob,work,fcl.CollisionRequest(),fcl.CollisionResult())
        lo=0.;hi=limit
        if contact(lo) or not contact(hi):return factory(lo)
        for _ in range(14):
            mid=(lo+hi)/2
            if contact(mid):hi=mid
            else:lo=mid
        return factory(max(0.,lo-.015))
    if tag=='seat':
        basis=json.loads((out/'rail-basis.json').read_text())
        def center_at(y):
            p=np.array(basis['origin'])+(np.array(basis['end'])-np.array(basis['origin']))*(y/600.)
            return float(p[0]),float(p[2])
        add.rail_center=center_at
    def surface_gap(face):
        vs,ts=face.tessellate(.04,.1)
        probe=fcl.CollisionObject(mesh(np.array([v.toTuple() for v in vs]),np.array(ts)))
        return float(fcl.distance(work,probe,fcl.DistanceRequest(),fcl.DistanceResult()))
    add.surface_gap=surface_gap
    add.product_faces=pt
    add.fit=fit
    module.build(cq,pv,add)
    if tag=='seat':
        import guide
        guide.build(cq,pv,add)
        locks={}
        for axis,target in [('P','SF_GB_SHOULDER'),('U','SF_G2_U_SLIDE'),('W','SF_G2_W_SLIDE')]:
            key='SF_G2_'+axis+'_LOCK'
            screw=solids[key];carrier=solids['SF_G2_CARRIER'];mate=solids[target]
            gap=screw.distance(mate)
            b=screw.BoundingBox()
            driver=cq.Solid.makeCylinder(3.,70,((b.xmin+b.xmax)/2,b.ymin-70,(b.zmin+b.zmax)/2),(0,1,0))
            hits=[k for k,v in solids.items() if k!=key and v.intersect(driver).Volume()>.001]
            if surface_gap(driver)<.001:hits.append('product')
            trial=[]
            for j in range(5):
                moved=screw.translate((0,gap*j/4,0))
                trial.append([gap*j/4,moved.distance(mate),abs(moved.intersect(carrier).Volume()),abs(moved.intersect(mate).Volume())])
            locks[axis]=dict(travel_mm=gap,driver_hits=hits,step_gap_carrierVol_mateVol=trial)
        (out/'locks18.json').write_text(json.dumps(locks))
        access=[]
        for x,y in guide.MOUNTS:
            for side,tool in [('top',cq.Solid.makeCylinder(5.,310,(x,y,26.01))),
                              ('underside',cq.Solid.makeCylinder(10.,60,(x,y,-85.61)).cut(cq.Solid.makeCylinder(8.,62,(x,y,-86))))]:
                hits=[k for k,v in solids.items() if v.intersect(tool).Volume()>.001]
                access.append([x,y,side,hits])
        (out/'bracket-fit.json').write_text(json.dumps(dict(mounts=guide.MOUNTS,pins=guide.LOCATORS,access=access,nominal_base_clearance_mm=11,approval=False)))
    if tag=='tube':
        import equalizer
        equalizer.assess(cq,add,solids,out)
        from landcheck import verify
        access=[]
        for name,bolt in solids.items():
            if '_diag_base_M6_' not in name:continue
            b=bolt.BoundingBox()
            tool=cq.Solid.makeCylinder(5.5,330,((b.xmin+b.xmax)/2,(b.ymin+b.ymax)/2,b.zmax+.01))
            blocked=[k for k,part in solids.items() if k!=name and part.intersect(tool).Volume()>.001]
            access.append([name,blocked])
        assert len(access)==8
        (out/'driver-access.json').write_text(json.dumps(access))
        verify(solids,work,out,mesh)
        import cartridges
        cartridges.audit(solids,out)
    import sys, importlib
    from pathlib import Path
    temp=Path(sys.argv[1])
    dest=temp/'members';dest.mkdir(exist_ok=True)
    picks={'part':{'A1_BRIDGE':'part-bridge','S4_BRIDGE':'part-s4'},'tube':{'Tube_Near_clamp_arm':'tube-arm'},'seat':{'SF_A3P_ARM':'seat-long','SF_A1P_ARM':'seat-near'},'staged':{'Rail0_bar':'staged-arm'}}
    for key,leaf in picks[tag].items():
        solids[key].exportStep(str(dest/(leaf+'.step')))
    if tag=='part':(temp/'load-z.txt').write_text(str(solids['A1_JAW'].Center().z))
    if tag=='part':(temp/'load-s4.txt').write_text(str(solids['S4_JAW'].Center().z))
    module_name=('seat' if tag=='staged' else tag)+'loads'
    if Path(__file__).with_name(module_name+'.py').exists():
        fn=importlib.import_module(module_name).run
        data=fn(solids,tag) if tag in ('seat','staged') else fn(solids)
        (out/(tag+'-loads.json')).write_text(json.dumps(data,default=str,indent=2,ensure_ascii=False))
    (out/(tag+'-material-volume.json')).write_text(json.dumps(dict(volume_mm3=sum(s.Volume() for s in solids.values()),parts={k:s.Volume() for k,s in solids.items()})))
    (out/(tag+'-metal.json')).write_text(json.dumps({key:solids[key].Volume() for key in picks[tag]}))
    # Keep the original section boundaries for contact exemptions, opening
    # and local section calculations; export only the actual union geometry.
    import fabrication
    sections=solids
    solids=fabrication.finish(tag,sections,out)
    import clamp23,collision23
    original=dict(solids)
    report23=clamp23.upgrade(cq,tag,solids,out)
    if tag=='part':
        import stop41
        stop41.upgrade(cq,solids,out,report23)
    import joint24,interfaces24
    connections=joint24.upgrade(cq,tag,solids,out)
    import access28
    access28.audit(cq,tag,solids,out,connections)
    import access29
    access29.upgrade(cq,tag,solids,out,connections)
    import airtac24
    airtac24.audit(cq,tag,solids,out,report23)
    interfaces24.audit(tag,solids,out)
    changed={k for k,v in solids.items() if original.get(k) is not v}
    assert changed,tag
    collision23.audit(tag,solids,changed,pv,pt,out,mesh)
    for key,body in solids.items():assembly.add(body,name=key)
    def overlaps(a,b):
        return all(getattr(a,t+'max')>getattr(b,t+'min')+.0001 and getattr(b,t+'max')>getattr(a,t+'min')+.0001 for t in 'xyz')
    clashes=[];links={k:set() for k in solids}
    for (n,a),(m,b) in itertools.combinations(solids.items(),2):
        ab=a.BoundingBox();bb=b.BoundingBox()
        if all(getattr(ab,t+'max')>=getattr(bb,t+'min')-.001 and getattr(bb,t+'max')>=getattr(ab,t+'min')-.001 for t in 'xyz'):
            if a.distance(b)<.001:
                links[n].add(m);links[m].add(n)
        if overlaps(ab,bb):
            vol=a.intersect(b).Volume()
            if vol>.001:clashes.append([n,m,round(vol,4)])
    free=set(solids);clusters=[]
    while free:
        group={free.pop()};pending=list(group)
        while pending:
            for node in links[pending.pop()]&free:
                group.add(node);pending.append(node);free.remove(node)
        clusters.append(sorted(group))
    clusters.sort(key=len,reverse=True)
    motion={}
    if tag=='seat':
        axis=np.array(add.slide_axis)
        assert abs(np.linalg.norm(axis)-1)<1e-9
        # Physical guide shares nominal surfaces with the slider. Use a direct
        # volumetric intersection check on the guide, too.
        axes=dict(SF_A3_SIDE=axis,**add.guide_axes)
        for name,direction in axes.items():
            direction=np.array(direction);limit=16
            s=solids[name]
            records=[]
            for mm in range(limit+1):
                moved=s.translate(tuple(mm*direction))
                box=moved.BoundingBox()
                pairs={}
                for key,other in solids.items():
                    if key==name or not overlaps(box,other.BoundingBox()):continue
                    common=moved.intersect(other).Volume()
                    if common>.001:pairs[key]=round(common,6)
                vs,ts=moved.tessellate(.04,.1)
                tool=fcl.CollisionObject(mesh(np.array([a.toTuple() for a in vs]),np.array(ts)))
                records.append([mm,pairs,float(fcl.distance(work,tool,fcl.DistanceRequest(),fcl.DistanceResult()))])
            motion[name]=records
        (out/'slide.json').write_text(json.dumps(motion))
        assert len(motion)==3
    fixture=[];touch=[]
    product=fcl.CollisionObject(mesh(pv,pt))
    allv=[pv];allt=[pt];labels=[np.full(len(pt),6)];total=len(pv);intrusions={}
    gaps={}
    for key,solid in solids.items():
        vs,ts=solid.tessellate(.04,.1)
        vv=np.array([v.toTuple() for v in vs]);tt=np.array(ts)
        allv.append(vv);allt.append(tt+total);total+=len(vv)
        labels.append(np.full(len(tt),5 if 'base' in key.lower() else (3 if 'arm' in key.lower() or 'clamp' in key.lower() else 1)))
        ob=fcl.CollisionObject(mesh(vv,tt))
        candidates=pv[np.all((pv>=vv.min(0))&(pv<=vv.max(0)),axis=1)]
        if len(candidates):
            import vtk
            from vtk.util.numpy_support import numpy_to_vtk,numpy_to_vtkIdTypeArray
            body=vtk.vtkPolyData();pts=vtk.vtkPoints();pts.SetData(numpy_to_vtk(vv,deep=True));body.SetPoints(pts)
            cells=vtk.vtkCellArray();cells.SetData(3,numpy_to_vtkIdTypeArray(tt.astype(np.int64).ravel(),deep=True));body.SetPolys(cells)
            sd=vtk.vtkImplicitPolyDataDistance();sd.SetInput(body)
            distances=np.array([sd.EvaluateFunction(point) for point in np.unique(candidates,axis=0)])
            if distances.min()<-.005:intrusions[key]=round(float(-distances.min()),5)
        if fcl.collide(ob,product,fcl.CollisionRequest(),fcl.CollisionResult()):touch.append(key)
        gaps[key]=round(float(fcl.distance(ob,product,fcl.DistanceRequest(),fcl.DistanceResult())),4)
        fixture.append((key,ob))
    import subprocess,sys
    scene=__import__('pathlib').Path(sys.argv[1])/(tag+'-layout.npz')
    np.savez(scene,xyz=np.vstack(allv),tri=np.vstack(allt),owner=np.concatenate(labels))
    subprocess.run(["xvfb-run","-a",sys.executable,__import__('pathlib').Path(__file__).with_name('views.py'),scene,out],check=False)
    path=out/(tag+'-REVIEW-ONLY.stp')
    assembly.export(str(path),exportType='STEP')
    read=cq.importers.importStep(str(path)).solids().vals()
    assert len(read)==len(solids) and all(s.isValid() for s in read),(tag,len(read),len(solids))
    delta=abs(sum(s.Volume() for s in read)-sum(s.Volume() for s in solids.values()))
    assert delta<.1,delta
    from scipy.optimize import linear_sum_assignment
    from scipy.spatial.distance import cdist
    def descriptor(s):
        box=s.BoundingBox()
        return [*s.Center().toTuple(),*[getattr(box,i+j) for i in 'xyz' for j in ('min','max')],s.Volume()**(1/3)]
    diffs=cdist([descriptor(s) for s in solids.values()],[descriptor(s) for s in read],metric='chebyshev')
    ix,iy=linear_sum_assignment(diffs)
    max_shift=float(diffs[ix,iy].max())
    print('ROUNDTRIP',tag,max_shift,flush=True)
    assert max_shift<.01,max_shift
    (out/(tag+'-inspection.json')).write_text(json.dumps(dict(count=len(read),max_descriptor_delta_mm=max_shift,volume_delta=delta,detached=clusters[1:],gap_mm=gaps,vertex_depth=intrusions,internal=clashes,product_contacts=touch,names=list(solids),release=False)))
    if tag=='seat':
        test=np.load(__import__('pathlib').Path(sys.argv[1])/'alignment.npz')
        rail_model=mesh(test['vv'],test['tt'])
        combined=fcl.CollisionObject(mesh(np.vstack(allv)[len(pv):],np.vstack(allt)[len(pt):]-len(pv)))
        contacts={}
        for ii,(R,T) in enumerate(zip(test['R'],test['T'])):
            body=fcl.CollisionObject(rail_model,fcl.Transform(R,T))
            if fcl.collide(combined,body,fcl.CollisionRequest(),fcl.CollisionResult()):
                contacts[ii]=[name for name,fixture_obj in fixture if fcl.collide(fixture_obj,body,fcl.CollisionRequest(),fcl.CollisionResult())]
        (out/'closed-fit.json').write_text(json.dumps(dict(total=len(test['R']),collisions=contacts)))
        errors=np.load(__import__('pathlib').Path(sys.argv[1])/'errors.npy')
        stats={}
        for row in errors:
            key=str(row[0])+'/'+str(row[1])
            entry=stats.setdefault(key,dict(n=0,contact=0,affected=set(),bound_mm=1))
            entry['n']+=1;entry['bound_mm']=min(entry['bound_mm'],float(row[-1]))
            body=fcl.CollisionObject(rail_model,fcl.Transform(row[3:12].reshape(3,3),row[12:15]))
            if fcl.collide(combined,body,fcl.CollisionRequest(),fcl.CollisionResult()):
                entry['contact']+=1;entry['affected'].add(int(row[2]))
        for e in stats.values():e['affected']=len(e['affected'])
        (out/'readout-study.json').write_text(json.dumps(stats))
        import seatmotion
        seatmotion.run(sections,pv,pt,out,mesh,axes)
    elif tag=='staged':
        import premotion
        premotion.run(sections,pv,pt,out,mesh,{})
    elif tag=='tube':
        import unlock,tubemotion
        import passive
        released=passive.release(cq,solids,add,out)
        available=unlock.remove(released,pv,pt,out,mesh)
        tubemotion.run(available,pv,pt,out,mesh)
    elif tag=='part':
        import importlib
        importlib.import_module(tag+'motion').run(sections,pv,pt,out,mesh)
        importlib.import_module(tag+'motion').run(solids,pv,pt,out,mesh,air=True)
        import envelope41
        envelope41.run(solids,pv,pt,mesh,out)
    import face42
    face42.capture(tag,solids)
    return fixture
