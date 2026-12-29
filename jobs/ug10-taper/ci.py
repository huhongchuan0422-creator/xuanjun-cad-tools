"""Independently check tapered pin engagement on a GitHub hosted runner. Never execute file content."""
import hashlib,os,json,sys,subprocess as sp,shutil,tarfile,re,resource
from pathlib import Path as P
if os.getenv("RUNNER_ENVIRONMENT")!="github-hosted":raise RuntimeError("hosted jobs only")
out=P("out");out.mkdir(exist_ok=True)
tmp=P(os.environ['RUNNER_TEMP'])/"weld2"
tmp.mkdir(exist_ok=True)
def sha(f):
    with open(f,'rb') as fd:return hashlib.file_digest(fd,'sha256').hexdigest()
def fetch(url,where,checksum):
    sp.run(['curl','-fsSL','--proto','=https','--proto-redir','=https','--retry','1','--max-time','95',url,'-o',where],check=True)
    if sha(where)!=checksum:raise ValueError('invalid source hash')
origin='https://raw.githubusercontent.com/huhongchuan0422-creator/xuanjun-cad-tools/4d604332c1bfae6f14b0eeedb3630e6584a35d22/'
inputs={"seat-REVIEW-ONLY.stp":"822b5816fe72dc0b3108bee1529d65f33cd926407addd8bc6a077d8d553b1ee1","seat-inspection.json":"b2a964a8a82aec2917421a369126c4722b7e88e60dda967e1ab488d1046df203"}
sp.run([sys.executable,'-m','pip','install','-q','cadquery==2.6.1'],check=True)
for name,digest in inputs.items():fetch(origin+name,tmp/name,digest)
import cadquery as cq
import math,numpy as np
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

from OCP.BRepAdaptor import BRepAdaptor_Surface
expected=set(json.loads((tmp/'seat-inspection.json').read_text())['names'])
parts={}
for labels,s in readstep(tmp/'seat-REVIEW-ONLY.stp'):
    name=next(n for n in labels if n in expected)
    parts[name]=s
assert set(parts)==expected
outcome=[]
for k in ['SF_A1P_','SF_A2P_','SF_A3P_']:
    pin=parts[k+'INDEX'];rod=parts[k+'ROD'];arm=parts[k+'ARM'];head=parts[k+'ADJUSTER']
    b=rod.BoundingBox();x=(b.xmin+b.xmax)/2;y=(b.ymin+b.ymax)/2
    L=abs(x-head.Center().x)
    b=arm.BoundingBox()
    half=b.ylen/2
    cone=next(BRepAdaptor_Surface(f.wrapped).Cone() for f in pin.Faces() if f.geomType()=='CONE')
    slope=math.tan(abs(cone.SemiAngle()))
    assert abs(slope-.01)<1e-7
    # The nominal bore is checked against an independent point classifier.
    # Strict interior witnesses avoid common-volume booleans on coincident cones.
    for drop in [0.,.1,.5,1.]:
        shifted=pin.translate((0.,-drop,0.))
        for sign in (1.,-1.):
            witnesses=[]
            for name,part,direction,dy in [('arm',arm,sign,half-2.),('rod',rod,-sign,5.7)]:
                attempts=[]
                for deg in [.005,.01,.02,.05,.1,.15,.2,.3,.5,1.,2.]:
                    beta=math.radians(direction*deg)
                    for dist in [dy,-dy]:
                        # Point 0.0002 mm inside the actual nominal taper.
                        r=3.4-slope*(dist+half+drop)
                        u=math.copysign(r-.0002,dist*direction)
                        probe=(x+u,y+dist,273.)
                        unrot=(x+u*math.cos(beta)+dist*math.sin(beta),y-u*math.sin(beta)+dist*math.cos(beta),273.)
                        ok=shifted.isInside(probe,1.e-7) and not part.isInside(probe,1.e-7) and part.isInside(unrot,1.e-7)
                        if ok:
                            attempts.append(dict(test_deg=direction*deg,probe=probe,inverse=unrot))
                    if attempts:break
                assert attempts,(k,drop,name,direction)
                witnesses.append(dict(member=name,**attempts[0]))
            limit=sum(abs(w['test_deg']) for w in witnesses)
            outcome.append(dict(location=k,drop=drop,sign=sign,blocked_by_deg=limit,witnesses=witnesses,tip_displacement_mm=2*L*math.sin(math.radians(limit)/2)))
(out/'taper.json').write_text(json.dumps(dict(release=False,archive=origin,inputs=inputs,checks=outcome,limits='Geometric blocking witnesses for ideal matched cone surfaces at fixed coaxial centres with no lateral or axial freedom except the stated withdrawal. A tested bound, not angular accuracy or a torque qualification. Replaces unreliable common-volume turn estimates for overlapping cone surfaces.'),indent=2))
