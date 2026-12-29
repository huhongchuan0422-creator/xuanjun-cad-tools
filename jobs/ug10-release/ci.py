"""Check archived fixture files on a GitHub hosted runner. Never execute file content."""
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
origin='https://raw.githubusercontent.com/huhongchuan0422-creator/xuanjun-cad-tools/ce15caef6bfb8a5ec59af904f125d7ff3457a423/'
inputs={"R16-compare.csv":"d13c243f81b3dea9538d0b15a44568838d56116af7b2684a747ffe863a101f61","part-REVIEW-ONLY.stp":"1baebecc35d8e57cb3d39382636ac5619953d7716c2063c471a5f7da672954c4","part-inspection.json":"f2c2bfb10eee749ffe8c4992ae46ef6cc96434cb268ec16ab5bd2ed03e134d99","seat-REVIEW-ONLY.stp":"87df54491d81cc2366e5904ab46f05017c1c3a81fe911587ac9449e95db7ffd3","seat-inspection.json":"175d1048e6c3399231c89f7fd08061c900d9c6641c4a203b5f9fa9ca40f09d23","staged-REVIEW-ONLY.stp":"9354e4678e9799f69e0a6146f589afc9c5513f752174e823f19f33a2ed5269bf","staged-inspection.json":"5b691ded3de89881797cb1f8945d15019dce943a609588668883820ce861eb60","tube-REVIEW-ONLY.stp":"945c0fcd52aa441e89c90a2dec3c5e3a7cc3f1baf0d96f2e29e01e5998a4ecc5","tube-inspection.json":"9af46a41d97bcc8c6fe00b52df395932129a39e223752aeaa8cd5b4ce3c71ea2","tube-loads.json":"2f71d990d3c79db5b27329baaa94f97a5a40fdb1d66f0bc9c8b676e6426f108a"}
sp.run([sys.executable,'-m','pip','install','-q','cadquery==2.6.1'],check=True)
for name,digest in inputs.items():fetch(origin+name,tmp/name,digest)
import cadquery as cq
import csv,itertools,math

# Direct 4x4 static equilibrium from the exported reaction directions.
# Independent of the two-station force split in station16.
import numpy as np
data=json.loads((tmp/'tube-loads.json').read_text())
with (tmp/'R16-compare.csv').open() as f: cases=list(csv.DictReader(f))
assert len(cases)==2304
stations=[data['stations'][k] for k in ('Near','Far')]
Y=[s['axis_y_mm'] for s in stations]
span=Y[1]-Y[0]
N=np.array([n for s in stations for n in s['land_normal_xz']]).T
assert N.shape==(2,4)
c=math.cos(math.radians(47));s=math.sin(math.radians(47))
def col(k):return np.array([float(q[k]) for q in cases])
P,H,kd,kt=map(col,['P','H','kd','kt'])
def baseline(x,z,y):return np.array([x,z,x*y,z*y])
external=np.zeros((4,len(cases)))
for label,k in [('master','h1'),('follow','h2')]:
    link=data['assumed_clock_load_path'][label]
    X=col(k)*H;J=X*link['jack_to_side_ratio']
    external+=np.array([-X,-J,-X*link['side_Y_fraction'],-J*link['jack_Y_fraction']])
def matrix(near=0.,far=0.,ratio=.79,top=1.):
    # Arms, clamp axes and support lines co-move. Clocking hardware stays fixed.
    t=[near/span,1.+far/span]
    A=np.vstack((N,N*np.repeat(t,2)))
    rhs=external.copy()
    D=np.maximum(0.,ratio*H/c-.12/(1/kd+48/(102.57*13*1.4)))
    for i,pk in enumerate(['p1','p2']):
        T=np.maximum(0.,P*col(pk)*top-.02/(1/kt+16/(102.57*13*1.4)))
        rhs+=baseline(D*c,T+D*s,t[i])
    R=np.linalg.solve(A,rhs)
    assert np.max(abs(A@R-rhs))<1e-7
    horizontal=H*(col("h1")+col("h2"))-2*D*c+N[0]@R
    yaw=H*(col("h1")*data['assumed_clock_load_path']['master']['side_Y_fraction']+col("h2")*data['assumed_clock_load_path']['follow']['side_Y_fraction'])-sum(t)*D*c+A[2]@R
    assert max(abs(horizontal).max(),abs(yaw).max())<1e-7
    return R
R=matrix()
diff=abs(R.min(axis=0)-col('new_N'))
assert diff.max()<.001,diff.max()
def describe(a):
    face,j=np.unravel_index(a.argmin(),a.shape)
    return dict(min_N=float(a.min()),peak_N=float(a.max()),worst_case=int(cases[j]['case']),worst_land=['near+','near-','far+','far-'][face],nonpositive=int((a.min(axis=0)<=0).sum()),cases=len(cases))
grid=[]
for a,b in itertools.product([-1.,0.,1.],repeat=2):
    for top in [1.,.9]:
        def check(r):return matrix(a,b,r,top)
        row=describe(check(.79))
        lo=0.;hi=.79
        if row['min_N']<=0:hi=1.
        if check(hi).min()>0:
            for _ in range(23):
                mid=(lo+hi)/2
                if check(mid).min()>0:hi=mid
                else:lo=mid
            row.update(onset_ratio=hi)
        grid.append(dict(near_shift_mm=a,far_shift_mm=b,top_fraction=top,**row))
with (out/'contact-recheck.csv').open('w',newline='') as f:
    w=csv.writer(f);w.writerow(['case','kd','kt','near_plus_N','near_minus_N','far_plus_N','far_minus_N','min_delta_N'])
    for j,q in enumerate(cases):w.writerow([q['case'],q['kd'],q['kt'],*R[:,j],diff[j]])
(out/'equilibrium.json').write_text(json.dumps(dict(release=False,nominal=describe(R),max_difference_N=float(diff.max()),offset_cases=grid,scope='Four independent contact reactions in two directions and two normalized moments. Assumes clocking jack moment split, co-moving heads and seats, no axial offset moment, rigid supports. Onset is loss of contact in this model only, not an acceptance threshold or operating instruction.'),indent=2))

# Both adjustable jacks oppose a common roll moment. Equilibrium by itself
# cannot determine the split. Solve its admissible interval via affine bounds.
l1,l2=[data['assumed_clock_load_path'][k] for k in ('master','follow')]
m1=H*col('h1')*l1['roll_lever_Z_mm']
m2=H*col('h2')*l2['roll_lever_Z_mm']
M=m1+m2
f0=m1/M
A=np.vstack((N,N*np.repeat([0.,1.],2)))
q1=M/l1['roll_lever_X_mm'];q2=M/l2['roll_lever_X_mm']
gradient=np.linalg.solve(A,np.array([0.*M,q2-q1,0.*M,q2*l2['jack_Y_fraction']-q1*l1['jack_Y_fraction']]))
assert np.allclose(q1*f0,H*col('h1')*l1['jack_to_side_ratio'],atol=.0001)
# f0 is defined by moment, whereas station16 uses rounded arm ratios.
# Correct this rounding before computing reactions at f=0 and f=1.
x1=H*col('h1')*l1['jack_to_side_ratio']
x2=H*col('h2')*l2['jack_to_side_ratio']-q2
R0=R+np.linalg.solve(A,np.array([0.*M,x1+x2,0.*M,x1*l1['jack_Y_fraction']+x2*l2['jack_Y_fraction']]))
assert abs(R0+f0*gradient-R).max()<.001
limit=-R0/gradient
lo=np.maximum(0.,np.max(np.where(gradient>0,limit,-np.inf),axis=0))
hi=np.minimum(1.,np.min(np.where(gradient<0,limit,np.inf),axis=0))
assert np.all(lo<f0) and np.all(f0<hi)
margin=np.minimum(f0-lo,hi-f0)
j=int(np.argmin(margin))
splits=[]
for d in [0.,.01,.025,.05,.10,.15,.2]:
    m=np.minimum(R0+gradient*np.clip(f0-d,0,1),R0+gradient*np.clip(f0+d,0,1))
    report=describe(m);report["peak_N"]=float(np.maximum(R0+gradient*np.clip(f0-d,0,1),R0+gradient*np.clip(f0+d,0,1)).max())
    splits.append(dict(delta=d,distinct_loads=len({q['case'] for q,u in zip(cases,m.min(axis=0)) if u<=0}),**report))
with (out/'roll-share.csv').open('w',newline='') as f:
    w=csv.writer(f);w.writerow(['case','kd','kt','nominal_master_moment_share','lower_zero_contact','upper_zero_contact','nearest_delta_share','master_N','follow_N'])
    for i,q in enumerate(cases):w.writerow([q['case'],q['kd'],q['kt'],f0[i],lo[i],hi[i],margin[i],f0[i]*q1[i],(1-f0[i])*q2[i]])
(out/'roll-share.json').write_text(json.dumps(dict(release=False,critical=dict(load=cases[j],nominal=f0[j],lower=lo[j],upper=hi[j],margin=margin[j]),common_interval=[float(lo.max()),float(hi.min())] if lo.max()<hi.min() else None,equal_moment=describe(R0+.5*gradient),sensitivity=splits,limits='Master fraction of total roll moment, not a pressure or a force ratio. Split is indeterminate without compliance or test data. Strict contact only, zero safety margin. Nominal station axes and initial 79% transfer.'),indent=2))

# Robust roll-sharing study, bounded using affine reactions. For a fixed
# sharing fraction the station split is linear-fractional with positive
# denominator. Its extrema occur at the interval vertices.
def shifted(a,b,top):
    A=np.vstack((N,N*np.repeat([a/span,1.+b/span],2)))
    r=matrix(a,b,top=top)
    u=r+np.linalg.solve(A,np.array([0.*M,x1+x2,0.*M,x1*l1['jack_Y_fraction']+x2*l2['jack_Y_fraction']]))
    v=np.linalg.solve(A,np.array([0.*M,q2-q1,0.*M,q2*l2['jack_Y_fraction']-q1*l1['jack_Y_fraction']]))
    return u,v
# Independent force-ratio variation for a candidate equalizer. This is
# an extra concept; no equalizer is installed in the reference STEP.
def robust(points):
    uv=[shifted(*p) for p in points]
    u,v=[np.array(k) for k in zip(*uv)]
    assert np.min(abs(v))>1.e-8
    cut=-u/v
    l=max(0.,float(np.max(cut[v>0])));h=min(1.,float(np.min(cut[v<0])))
    k=l1['roll_lever_X_mm']/l2['roll_lever_X_mm']
    def fraction(r):return r*k/(1+r*k)
    def ratio(f):return f/(k*(1.-f)) if f<1 else None
    def bounds(r,tol):
        fl=fraction(r*(1-tol)/(1+tol))
        fh=fraction(r*(1+tol)/(1-tol))
        return fl,fh
    def reserve(r,tol):
        fl,fh=bounds(r,tol)
        return min(float((u+fl*v).min()),float((u+fh*v).min()))
    def summary(r,tol):
        fl,fh=bounds(r,tol)
        left=u+fl*v;right=u+fh*v
        worst=np.minimum(left,right)
        p,i,j=np.unravel_index(worst.argmin(),worst.shape)
        failed=(worst.min(axis=(0,1))<=0.)
        return dict(force_ratio=r,relative_each=tol,moment_interval=[fl,fh],min_N=float(worst.min()),max_N=float(np.maximum(left,right).max()),critical=cases[j]['case'],station=points[p],face=['near+','near-','far+','far-'][i],fails_any_vertex=int(failed.sum()),distinct_loads=sorted({int(q['case']) for q,t in zip(cases,failed) if t}))
    def optimize(tol):
        # Maximize the concave lower envelope vs share with monotone
        # endpoint mappings. Limit search to force ratios 0.1 through 3.
        left=.1;right=3.
        for i in range(42):
            m=(2*left+right)/3;n=(left+2*right)/3
            if reserve(m,tol)<reserve(n,tol):left=m
            else:right=n
        return summary((left+right)/2,tol)
    return dict(points=points,share_bounds=[l,h],ratio_bounds=[ratio(l),ratio(h)],feasible=l<h,equal_force=summary(1.,0.),best=[optimize(t) for t in (0.,.05,.1)],fixed=[summary(r,t) for r in (1.,.8,.75,.7,.65,.6) for t in (0.,.05,.10)])
opt={'nominal':robust([(0,0,1.)]),'combined':robust(list(itertools.product([-1.,1.],[-1.,1.],[.9,1.]))),'release':False,'warning':'Concept study. Master/follow force ratio, not moment ratio. Joint compliance, stroke, friction, material, other loads and measured sharing still unknown. Candidate equalizing hardware not contained in the fixture.'}
(out/'force-sharing.json').write_text(json.dumps(opt,indent=2))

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
from OCP.BRepAdaptor import BRepAdaptor_Surface
def pattern(tag,key,shapes):
    main=shapes[key];axis=1 if tag=='part' else 2
    uv=[i for i in range(3) if i!=axis]
    def bores(s):
        for face in s.Faces():
            if face.geomType()!='CYLINDER':continue
            cyl=BRepAdaptor_Surface(face.wrapped).Cylinder()
            if abs(cyl.Axis().Direction().Coord(axis+1))<.99999:continue
            x,y=[round(cyl.Location().Coord(i+1),4) for i in uv]
            b=box(face)
            if b[axis+3]-b[axis]<.001:continue
            yield (x,y),(round(cyl.Radius()*2,4),round(b[axis],4),round(b[axis+3],4))
    groups=collections.defaultdict(set)
    for xy,band in bores(main):groups[xy].add(band)
    allbores=collections.defaultdict(set)
    for name,solid in shapes.items():
        if name==key:continue
        for xy,band in bores(solid):
            allbores[xy].add(name)
    sizes=collections.Counter()
    for index,(xy,bands) in enumerate(sorted(groups.items()),1):
        bands=sorted(bands,key=lambda a:a[1]);d=max(t[0] for t in bands)
        sizes[tuple(b[0] for b in bands)]+=1
        others=allbores[xy]
        notes='核对安装界面' if not others else '同轴不等于已紧固'
        if tag=='tube' and abs(d-5.35)<.001:notes='M6×1 螺纹简化中径，不可按此钻孔'
        if tag=='seat' and xy in [(1478.,310.),(1508.,310.)]:notes='导向座定位销，孔配合待定'
        holes.append([tag,index,key,'XYZ'[axis],''.join('XYZ'[x] for x in uv),*xy,' | '.join(f'D{diam} [{q0},{q1}]' for diam,q0,q1 in bands),' | '.join(sorted(others)),notes])
    spacing=[]
    for (p,h),(q,t) in itertools.combinations(groups.items(),2):
        spacing.append((math.dist(p,q)-.5*(max(b[0] for b in h)+max(b[0] for b in t)),p,q))
    return dict(count=len(groups),diameters={str(k):n for k,n in sizes.items()},minimum_projected_web=min(spacing,default=None),names_unmatched=sum(not allbores[x] for x in groups))
holes=[];plate={}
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
    if tag=='seat':
        locks={}
        for axis,target in [('P','SF_GB_SHOULDER'),('U','SF_G2_U_SLIDE'),('W','SF_G2_W_SLIDE')]:
            screw=shapes['SF_G2_'+axis+'_LOCK'];carrier=shapes['SF_G2_CARRIER']
            gap=screw.distance(shapes[target])
            locked=screw.translate((0,gap,0))
            locks[axis]=dict(released_gap_mm=gap,closing_interference_mm3=abs(locked.intersect(carrier).Volume()),closed_gap_mm=locked.distance(shapes[target]))
        a=math.atan2(.22848761445,.97354681965)
        u=(-math.cos(a),0.,math.sin(a));w=(math.sin(a),0.,math.cos(a))
        pose={k:np.zeros(3) for k in shapes if k.startswith('SF_G2_')}
        checks=[];pairs18=[]
        def both(dx,dz):
            return [dx,0,dz]
        def record(title):
            trial={k:shapes[k].translate(tuple(v)) for k,v in pose.items()}
            conflicts=[]
            for k,p in trial.items():
                b=box(p)
                for n,part in shapes.items():
                    if n in trial and n<=k:continue
                    t=trial.get(n,part)
                    bb=box(t) if n in trial else boxes[n]
                    if min(min(b[i+3],bb[i+3])-max(b[i],bb[i]) for i in range(3))<.00001:continue
                    common=abs(p.intersect(t).Volume())
                    if common>.001:conflicts.append([k,n,common])
            gaps={}
            for axis,target in [('P','SF_GB_SHOULDER'),('U','SF_G2_U_SLIDE'),('W','SF_G2_W_SLIDE')]:
                gaps[axis]=trial['SF_G2_'+axis+'_LOCK'].distance(trial.get(target,shapes[target]))
            checks.append(dict(state=title,conflicts=conflicts,tip_clearance=gaps))
        ey=np.array([0.,1.,0.])
        def pivot(on):
            for k in pose:pose[k]+=(-.10 if on else .10)*ey
            pose['SF_G2_P_LOCK']+=(.20 if on else -.20)*ey
        def hold(k,on):
            pose['SF_G2_'+k+'_SLIDE']+=(.06 if on else -.06)*ey
            pose['SF_G2_'+k+'_LOCK']+=(.12 if on else -.12)*ey
        pivot(True)
        for key in 'UW':hold(key,True)
        record('edge_contact')
        for key,direction in [('U',u),('W',w)]:
            hold(key,False);record(key+'_released')
            for step in range(16):
                pose['SF_G2_'+key+'_SLIDE']+=np.array(direction)
                record(key+'_withdraw_'+str(step+1))
            hold(key,True);record(key+'_held_back')
        pivot(False);record('pivot_centered')
        rotated={}
        for k,t in pose.items():
            p=shapes[k].translate(tuple(t))
            rotated[k]=p.rotate((1163,310,0),(1163,310,1),90)
        shaft=shapes['SF_GB_SHOULDER'];head=rotated['SF_G2_CARRIER']
        lift=[abs(head.translate((0,0,i)).intersect(shaft).Volume()) for i in range(58)]
        high=max(b[5] for k,b in boxes.items() if k not in pose)
        low=min(box(p)[2] for p in rotated.values())+320
        (out/'release-path.json').write_text(json.dumps(dict(poses=checks,peak_lift_mm3=max(lift),lift_to_fixed_mm=low-high,release=False,limits='Fixture only. Discrete sliding states with manual support and deliberate re-centering before turn. Post-lift parking, gravity, tip force, thread engagement, angular registration, product and robot are not proven.'),indent=2))
        (out/'guide-locks.json').write_text(json.dumps(locks))
    plate[tag]=pattern(tag,anchor,shapes)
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
(out/'plate-summary.json').write_text(json.dumps(plate))
for file,header,records in [('mounting-review.csv',['工位','顺序','底板','孔轴','坐标系投影','坐标1毫米','坐标2毫米','柱面直径和轴向区间(绝对值mm)','同轴柱面零件','仅供复核'],holes),('components.csv',['工位','实体名','用途初筛','X最小mm','Y最小mm','Z最小mm','X最大mm','Y最大mm','Z最大mm','形心X','形心Y','形心Z','体积mm³','近邻数','几何近邻','状态'],rows),('joints.csv',['工位','成员1','成员2','距离mm','实体相交体积mm³'],pairs)]:
    with (out/file).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(header);w.writerows(records)
(out/'reference.json').write_text(json.dumps(dict(source=origin,inputs=inputs,release=False,warning='Geometric proximity within 0.005 mm is not proof of fastening or load transfer. Categories require engineering review.'),indent=2))
