import cadquery as cq, numpy as np, fcl,json,itertools
def make_fixture(module,tag,pv,pt,out,mesh):
    solids={};assembly=cq.Assembly(name=tag+'_REVIEW_ONLY')
    def add(name,solid):
        if isinstance(solid,cq.Workplane):
            assert len(solid.vals())==1,name
            solid=solid.val()
        assert name not in solids and len(solid.Solids())==1 and solid.isValid() and solid.Volume()>0,name
        solids[name]=solid.Solids()[0]
        assembly.add(solids[name],name=name)
    module.build(cq,pv,add)
    def overlaps(a,b):
        return all(getattr(a,t+'max')>getattr(b,t+'min')+.0001 and getattr(b,t+'max')>getattr(a,t+'min')+.0001 for t in 'xyz')
    clashes=[]
    for (n,a),(m,b) in itertools.combinations(solids.items(),2):
        if overlaps(a.BoundingBox(),b.BoundingBox()):
            vol=a.intersect(b).Volume()
            if vol>.001:clashes.append([n,m,round(vol,4)])
    fixture=[];touch=[]
    product=fcl.CollisionObject(mesh(pv,pt))
    for key,solid in solids.items():
        vs,ts=solid.tessellate(.04,.1)
        ob=fcl.CollisionObject(mesh(np.array([v.toTuple() for v in vs]),np.array(ts)))
        if fcl.collide(ob,product,fcl.CollisionRequest(),fcl.CollisionResult()):touch.append(key)
        fixture.append((key,ob))
    path=out/(tag+'-REVIEW-ONLY.stp')
    assembly.export(str(path),exportType='STEP')
    read=cq.importers.importStep(str(path)).solids().vals()
    assert len(read)==len(solids) and all(s.isValid() for s in read),(tag,len(read),len(solids))
    delta=abs(sum(s.Volume() for s in read)-sum(s.Volume() for s in solids.values()))
    assert delta<.1,delta
    (out/(tag+'-inspection.json')).write_text(json.dumps(dict(count=len(read),volume_delta=delta,internal=clashes,product_contacts=touch,names=list(solids),release=False)))
    return fixture
