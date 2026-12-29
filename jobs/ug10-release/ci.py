"""Read the two designated CFB files on a GitHub hosted runner. Never execute file content."""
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
origin='https://raw.githubusercontent.com/huhongchuan0422-creator/xuanjun-cad-tools/d2b1c45b2006c52c17c0b16a178b77eacd3e4803/'
inputs={"part-REVIEW-ONLY.stp":"d813b0f9b30ecd47e463ee2937c3f4e55d114d0473e549d7a8dda77e802dd28f","part-inspection.json":"f2c2bfb10eee749ffe8c4992ae46ef6cc96434cb268ec16ab5bd2ed03e134d99","seat-REVIEW-ONLY.stp":"cd4a076158ac34b752d310644139025482a6b0500ce73f8783e4aaf668a6881b","seat-inspection.json":"41ae10080f248a7428ef1752bfdae195c6221a1c6f86da48bdda492c0a8a8608","staged-REVIEW-ONLY.stp":"1e6095e21e0a4951df24bcd994a9246906bc463f78e365adefe9fed9d3b96c1c","staged-inspection.json":"5b691ded3de89881797cb1f8945d15019dce943a609588668883820ce861eb60","tube-REVIEW-ONLY.stp":"6fa805c8a66ee11cf863c42dd2e1c5abfc1a9c43cd5d71d7c9a26b1649aacced","tube-inspection.json":"9af46a41d97bcc8c6fe00b52df395932129a39e223752aeaa8cd5b4ce3c71ea2"}
sp.run([sys.executable,'-m','pip','install','-q','cadquery==2.6.1'],check=True)
for name,digest in inputs.items():fetch(origin+name,tmp/name,digest)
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
import csv,itertools,collections,math
rows=[];summary={};pairs=[]
def kind(k):
    if re.search(r'_pack_\d+$',k):return '弹性组件包络'
    if re.search(r'(?i)(actuator|gland|barrel|housing)',k):return '驱动器或缸体待定型'
    if re.search(r'(?i)(bolt|hex|_WS|_M6_|_nut|_screw|retainer|_pin|_cap|washer|keeper)',k):return '连接件待核规格'
    if re.search(r'(?i)(jaw|pad|cradle|_stop|button|_shoe|V_saddle|_press|_rest|_tip)',k):return '定位夹紧接触件'
    return '结构或传动件待核'
def box(s):
    b=s.BoundingBox()
    return [b.xmin,b.ymin,b.zmin,b.xmax,b.ymax,b.zmax]
for tag in ['part','seat','staged','tube']:
    path=tmp/(tag+'-REVIEW-ONLY.stp')
    prior=json.loads((tmp/(tag+'-inspection.json')).read_text())
    expected=set(prior['names'])
    shapes={};boxes={};centres={};vol={};paths=[]
    for names,s in readstep(path):
        paths.append(names)
        keys=list(dict.fromkeys(n for n in names if n in expected))
        if not keys:keys=list(dict.fromkeys(n.rsplit('_part',1)[0] for n in names if n.rsplit('_part',1)[0] in expected))
        if len(keys)!=1:continue
        key=keys[0]
        assert key not in shapes and s.isValid() and len(s.Solids())==1,key
        shapes[key]=s;boxes[key]=box(s);centres[key]=s.Center().toTuple();vol[key]=s.Volume()
    print('LABELS',tag,len(expected),len(shapes),paths[:2],flush=True)
    assert set(shapes)==expected and len(paths)==len(expected)
    adj=collections.defaultdict(set);overlaps=[]
    for a,b in itertools.combinations(shapes,2):
        d=[min(boxes[a][i+3],boxes[b][i+3])-max(boxes[a][i],boxes[b][i]) for i in range(3)]
        if min(d)<-.005:continue
        u,w=shapes[a],shapes[b]
        distance=u.distance(w)
        if distance>.005:continue
        common=abs(u.intersect(w).Volume()) if min(d)>.0001 else 0.
        if common>.001:overlaps.append([a,b,common])
        adj[a].add(b);adj[b].add(a)
        pairs.append([tag,a,b,round(distance,6),round(common,6)])
    anchor={'seat':'SF_TABLE','part':'BASE','staged':'Plate','tube':'Tube_base_table'}[tag]
    assert anchor in expected
    # A graph bridge means the entire subtree relies on only one interface.
    def component(omit):
        seen={anchor};todo=[anchor]
        while todo:
            k=todo.pop()
            for v in adj[k]-seen:
                if {k,v}==omit:continue
                seen.add(v);todo.append(v)
        return seen
    all_keys=component(set())
    critical=[]
    for k in sorted(expected):
        for other in sorted(adj[k]):
            if other<=k:continue
            affected=all_keys-component({k,other})
            if not affected:continue
            v=sum(vol[x] for x in affected)
            child=k if k in affected else other
            parent=other if k==child else k
            critical.append([parent,child,len(affected),round(v,2)])
        b=boxes[k]
        rows.append([tag,k,kind(k),*[round(x,4) for x in b+list(centres[k])],round(vol[k],3),len(adj[k]),' | '.join(sorted(adj[k])), '未放行'])
    summary[tag]=dict(readback_count=len(shapes),name_matches=len(shapes),disconnected=sorted(expected-all_keys),overlaps=overlaps,types=dict(collections.Counter(map(kind,shapes))),sole_interfaces=sorted(critical,key=lambda a:-a[3]))
    (out/'interfaces.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
for file,header,records in [('components.csv',['工位','实体名','用途初筛','X最小mm','Y最小mm','Z最小mm','X最大mm','Y最大mm','Z最大mm','形心X','形心Y','形心Z','体积mm³','近邻数','几何近邻','状态'],rows),('joints.csv',['工位','成员1','成员2','距离mm','实体相交体积mm³'],pairs)]:
    with (out/file).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(header);w.writerows(records)
(out/'reference.json').write_text(json.dumps(dict(source=origin,inputs=inputs,release=False,warning='Geometric proximity within 0.005 mm is not proof of fastening or load transfer. Categories require engineering review.'),indent=2))
