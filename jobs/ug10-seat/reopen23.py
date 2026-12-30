import cadquery as cq,fcl,csv,math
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

import sys,json
from pathlib import Path
path=Path(sys.argv[1])
meta=json.loads(path.with_suffix('.json').read_text())
tag=path.name.split('-')[0]
inspection=json.loads((path.parent/(tag+'-inspection.json')).read_text())
refs=meta['reference_facets']
actual={}
areas={}
solids=0
for names,shape in readstep(path):
    for key in refs:
        if key in names:
            actual[key]=len(shape.Faces())
            areas[key]=[shape.Area(),refs[key]['area']]
            break
    else:
        solids+=len(shape.Solids())
ok=solids==inspection['count'] and all(actual.get(k)==v['exported'] for k,v in refs.items())
path.with_suffix('.reopen.json').write_text(json.dumps(dict(occt=ok,solids=solids,facets=actual,areas=areas,nx=False,release=False)))
assert ok,(actual,solids)
