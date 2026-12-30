import cadquery as cq
from OCP.STEPCAFControl import STEPCAFControl_Reader
from OCP.TDocStd import TDocStd_Document
from OCP.TCollection import TCollection_ExtendedString
from OCP.XCAFDoc import XCAFDoc_DocumentTool
from OCP.TDF import TDF_LabelSequence,TDF_Label
from OCP.TDataStd import TDataStd_Name
from OCP.IFSelect import IFSelect_RetDone
from OCP.TopLoc import TopLoc_Location
def readstep(path):
    doc=TDocStd_Document(TCollection_ExtendedString("MDTV-XCAF"))
    r=STEPCAFControl_Reader();r.SetNameMode(True)
    assert r.ReadFile(str(path))==IFSelect_RetDone and r.Transfer(doc)
    st=XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    seq=TDF_LabelSequence();st.GetFreeShapes(seq)
    def name(l):
        a=TDataStd_Name()
        if l.FindAttribute(TDataStd_Name.GetID_s(),a):return a.Get().ToExtString()
        return ''
    def walk(l,loc,parents):
        if st.IsReference_s(l):
            ref=TDF_Label();assert st.GetReferredShape_s(l,ref)
            yield from walk(ref,loc.Multiplied(st.GetLocation_s(l)),parents+[name(l)])
        elif st.IsAssembly_s(l):
            sub=TDF_LabelSequence();st.GetComponents_s(l,sub,False)
            for n in range(1,sub.Length()+1):yield from walk(sub.Value(n),loc,parents+[name(l)])
        else:
            s=cq.Shape.cast(st.GetShape_s(l).Moved(loc))
            yield parents+[name(l)],s
    for i in range(1,seq.Length()+1):yield from walk(seq.Value(i),TopLoc_Location(),[])

def check(tag,path,read):
    import math
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    table,face={'part':('BASE',810.),'tube':('Tube_base_table',24.),'seat':('SF_TABLE',0.),'staged':('Plate',0.)}[tag]
    side=tag=='part'
    normal=(0,-1,0) if side else (0,0,1)
    def point(a,b,h):return (a,face-h,b) if side else (a,b,face+h)
    assembly={}
    wanted=set(read(tag+'-inspection')['names'])
    for names,s in readstep(path):
        for name in reversed(names):
            if name in wanted:
                assert name not in assembly,name
                assembly[name]=s
                break
    assert set(assembly)==wanted,(len(assembly),len(wanted),names[:4])
    cache={}
    def diameters(key,uv):
        if key not in cache:
            data=[]
            for f in assembly[key].Faces():
                if f.geomType()!='CYLINDER':continue
                c=BRepAdaptor_Surface(f.wrapped).Cylinder()
                ax=c.Axis()
                if abs(sum(x*y for x,y in zip(ax.Direction().Coord(),normal)))<.999999:continue
                x,y,z=ax.Location().Coord()
                data.append(((x,z if side else y),round(c.Radius()*2,5)))
            cache[key]=data
        return sorted(set(d for p,d in cache[key] if math.dist(p,uv)<.001))
    joints=read(tag+'-joint24')['joints']
    reverse={r['name'] for r in read(tag+'-access29')['checks'] if r['converted']}
    feet={r['foot']:r for r in read(tag+'-clamp23')['feet']}
    rows=[]
    for j in joints:
        key=j['foot']
        foot=feet[key]
        a,b=foot['centre']
        def probe(h1,h2):
            return cq.Solid.makeCylinder(.25,h2-h1,point(a,b,h1),normal)
        aperture=probe(.00001,2.99999)
        free=sum(s.intersect(aperture).Volume() for s in [assembly[key],assembly[foot['frame']]]+[assembly[n] for n in foot['shim']])
        lower=probe(-.2,0); upper=probe(3,3.2)
        supported=assembly[table].intersect(lower).Volume()/lower.Volume()
        upper_ratio=assembly[key].intersect(upper).Volume()/upper.Volume()
        gap=free<1e-6 and min(supported,upper_ratio)>.999
        pins=[];bolts=[]
        for pin in j['D8']:
            ds=[diameters(k,pin['uv']) for k in [pin['name'],table,foot['frame'],key]]
            pins.append(dict(name=pin['name'],sizes=ds,ok=all(8. in d for d in ds)))
        for bolt in j['M8']:
            n=bolt['name'];rev=n in reverse
            tapped,through=(key,table) if rev else (table,key)
            ds=[diameters(k,bolt['uv']) for k in [n,tapped,through,foot['frame']]]
            good=7.188 in ds[1] and all(9. in d for d in ds[2:]) and 13. in ds[0]
            bolts.append(dict(name=n,back=rev,tapped=tapped,through=through,sizes=ds,ok=good))
        rows.append(dict(foot=key,gap=gap,obstruction_mm3=free,end_support=[supported,upper_ratio],pins=pins,bolts=bolts))
    def total(field):return sum(len(r[field]) for r in rows)
    def passed(field):return sum(int(v['ok']) for r in rows for v in r[field])
    summary=dict(feet=len(rows),gaps=sum(r['gap'] for r in rows),pins=total('pins'),pin_matches=passed('pins'),
                 bolts=total('bolts'),bolt_matches=passed('bolts'),back=len(reverse),two_pins=sum(len(r['pins'])==2 for r in rows))
    return dict(summary=summary,rows=rows,release=False,limits='Nominal coaxial cylinder diameters and a 0.5mm centre probe only. No thread, fit, locking, torque or adjustability certification.')
