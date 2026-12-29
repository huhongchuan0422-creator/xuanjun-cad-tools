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
origin='https://raw.githubusercontent.com/huhongchuan0422-creator/xuanjun-cad-tools/41ffd1305ca8e10e0f654426a10697c01d6b7666/'
inputs={"R16-compare.csv":"d13c243f81b3dea9538d0b15a44568838d56116af7b2684a747ffe863a101f61","S13-full.json":"c12b09f3bae0525d5abab397ab5bbb9e8dc6692b2ce2dfa4526a6e7365a59408","evaluation.json":"3322c4c9248622e9c65b6232e60ffc6c318298c1c8b89ac5220e04762b3a2e2f","part-REVIEW-ONLY.stp":"72fe7d61f6eb92283cb3482ddbd7b5438b6543ec3d79beb7c2a3f29b07bee133","part-inspection.json":"c3592eaae1a05c872a1f5cafe3f442c330962cdadd1c258bff9c0d7877949eba","passive.json":"dbc29f8e403b77136bcb93c4bc72bf2c1d50c6f511f10d257e9978624227e462","regions.json":"1900d282598911f35ffc2efa38d61093f8529eb99948e6f97fd4fe6b375b2dc5","rocker.json":"66dd90a2ec950c2eabeff7eb35cd3f714b60b162c83fd1bed5b16f98cecaec5b","seat-REVIEW-ONLY.stp":"fb748df12345ab940d35ae8dcd4c45fcec8c08b67b68ea5eee84a69abc255265","seat-inspection.json":"eac5a9bcbc61d6d4fcbada679b98420e8bbeeb43cbadbb2d11c1203e12802266","sequence.json":"afb411fc4420078034c6ed6426bf56e828e4d6e032513b24850a808661a25caf","stage-evaluation.json":"9105fbfcbcad2136884c45c5c7b72884a53d41222f726aad41db1060b2955873","staged-REVIEW-ONLY.stp":"c11bd8de83ee827c17fac8654bca1519db40508b55f64d432dbbf4aa19ec3208","staged-inspection.json":"177d45e4e0302d922a173770b4c7e5077d5f42cf9e39d6576dd397e53cbaf70c","trial-datum.json":"32063157f8c9f12942d7933af19e3aa5a9014c7520e2c3841d49dea224e983a8","tube-REVIEW-ONLY.stp":"796f73f7a0704baf9ebcf828db32f3a643d0745880097263531578acb6b7e401","tube-inspection.json":"713ad361b568a335fa1c5d6c8a156c37c49a4c74794b6c01be0b78b23dc090a2","tube-loads.json":"4c8a0fb9600a768c16896e25964768f45eff784d5db11423f93bf8934a198d61"}
sp.run([sys.executable,'-m','pip','install','-q','cadquery==2.6.1','shapely==2.1.2'],check=True)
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
(out/'equilibrium.json').write_text(json.dumps(dict(release=False,excludes_passive_bank=True,nominal=describe(R),max_difference_N=float(diff.max()),offset_cases=grid,scope='Four independent contact reactions in two directions and two normalized moments. Assumes clocking jack moment split, co-moving heads and seats, no axial offset moment, rigid supports. Onset is loss of contact in this model only, not an acceptance threshold or operating instruction.'),indent=2))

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
# Independent force-ratio variation for a candidate equalizer. Compare with the free rocker.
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
opt={'nominal':robust([(0,0,1.)]),'combined':robust(list(itertools.product([-1.,1.],[-1.,1.],[.9,1.]))),'release':False,'warning':'Concept study. Master/follow force ratio, not moment ratio. Joint compliance, stroke, friction, material, other loads and measured sharing still unknown. Compare against the independently measured ideal pivot in balance19.json.'}
(out/'force-sharing.json').write_text(json.dumps(opt,indent=2))

# Read the two contact centres and pivot from the archived STEP, not a second layout.
def spring_bank(cqparts,solve6,loads_data,kmatrix):
    import itertools,csv
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    def axis(k):
        result=[]
        for f in cqparts[k].Faces():
            if f.geomType()!='CYLINDER':continue
            surf=BRepAdaptor_Surface(f.wrapped)
            cy=surf.Cylinder()
            result.append((cy.Radius(),tuple(cy.Axis().Direction().Coord()),tuple(cy.Location().Coord())))
        r,v,x=max(result)
        return r,np.array(v)*np.sign(v[2]),np.array(x)
    # Read as-built nominal fixture dimensions from imported STEP analytic faces.
    locations=[];dimensions=[]
    specs=json.loads((tmp/'passive.json').read_text())
    assert len(specs['heads'])==4
    tube_axis=loads_data['stations']['Near']
    for j in range(1,5):
        name=f'Tube_R{j}_';key=name+'pad';pr,vec,pt=axis(key)
        sr,sv,spoint=axis(name+'spring_envelope')
        center=np.array([tube_axis['axis_x_mm'],pt[1],tube_axis['axis_z_mm']])
        err=float(np.linalg.norm(np.cross(pt-center,vec)))
        ang=math.atan2(vec[2],vec[0])
        assert err<.001 and np.linalg.norm(vec-sv)<1.e-6 and abs(vec[1])<1.e-6
        assert abs(pr-8)<1.e-5 and abs(sr-11)<1.e-5
        assert abs(pt[1]-specs['heads'][j-1]['y'])<.001
        installed=cqparts[name+'spring_envelope'].Volume()/(math.pi*(11**2-7**2))
        assert abs(installed-49.6)<.0001
        dimensions.append(dict(position=float(pt[1]),angle=math.degrees(ang),radial_error=err,installed_length=installed,pad_diameter=pr*2))
        locations.append((float(pt[1]),ang))
    assert [round(y) for y,ang in locations]==[307,357,410,460]
    # Recheck assembly at the exposed plunger end. Nominal pitches have
    # no helical flanks, so withdrawal without the pin is a geometry check only.
    pin_checks=[]
    for j in range(1,5):
        key=f'Tube_R{j}_'
        pin=cqparts[key+'retainer'];nose=cqparts[key+'piston'];pad=cqparts[key+'pad']
        _,line,_=axis(key+'pad')
        step=np.array([0.,1.,0.])
        def plane_coords(item):
            return [float(np.dot(f.Center().toTuple(),line)) for f in item.Faces() if f.geomType()=='PLANE' and abs(np.dot(line,f.normalAt().toTuple()))>.999999]
        edge=max(plane_coords(cqparts[key+'gland']))
        shoulder=min(t for t in plane_coords(nose) if t>edge+.001)
        assert abs(shoulder-edge-.8)<.0001
        # Separate bench assembly check. No instruction to dismantle a loaded head.
        pull=[]
        for mm in (.1,.5,1.,2.):
            pull.append([mm,abs(pad.translate(tuple(-line*mm)).intersect(pin).Volume()),abs(nose.translate(tuple(line*mm)).intersect(pin).Volume())])
        transverse=[]
        for h in (-13.,-9.,-6.,-3.,0.,3.,6.,9.,13.):
            test=pin.translate(tuple(step*h))
            transverse.append([h,abs(test.intersect(pad).Volume()),abs(test.intersect(nose).Volume())])
        front=cqparts[key+'gland'];mmmax=0.
        # Slide the gland from in front over the bare stem, pad not yet present.
        for h in range(27):
            mmmax=max(mmmax,abs(front.translate(tuple(-line*h)).intersect(nose).Volume()))
        pin_checks.append(dict(label=key,axial_clearance=shoulder-edge,withdrawal=pull,insertion=transverse,gland_pass_volume=mmmax,
            pass_geometry=bool(min(min(t[1:]) for t in pull)>.001 and max(max(t[1:]) for t in transverse)<.001 and mmmax<.001)))
    (out/'pin-test.json').write_text(json.dumps(dict(release=False,parts=pin_checks,
        scope='Ideal coincident bores only. A positive overlap in blocked separation is intended. Strength, transverse retention, mating fits, thread flank loads and backdrive require validation.'),indent=2))
    # Independent linear coil approximation, not a purchased part specification.
    G=78500.;wire=4.;D=18.;n=8;C=D/wire
    k=G*wire**4/(8*D**3*n)
    Kw=(4*C-1)/(4*C-4)+.615/C
    fmid=k*6.4;flo=.80*k*(6.1-.35);fhi=1.20*k*6.7
    coil=dict(rate=k,low=flo,mid=fmid,high=fhi,shear_MPa_estimate=8*Kw*fhi*D/(math.pi*wire**3),
        closed_energy_J=.5*k*6.4**2/1000,open_energy_J=.5*k*5.6**2/1000,nominal_solid_length=40,
        trial='G=78500 MPa, wire 4, mean D18, 8 active + 2 end turns. Rate factors 0.8 to 1.2 and assembled compression 6.1 to 6.7 plus a separate 0.35 mm reduction of minimum working compression including initial gap, stand compliance and tube bending. No spring data verified.')
    def F(y,alpha):
        t=(y-Y[0])/span
        return np.array([math.cos(alpha),math.sin(alpha),math.cos(alpha)*t,math.sin(alpha)*t,0.,0.])
    # Each added force is central. Jack balance is unchanged. Use the full matrix
    # for the transfer coefficients, including the two independent moment rows.
    def coeff(s1,s2):
        K=kmatrix(s1,s2)
        v=np.array([[np.linalg.solve(K,F(y+dy,angle)) for dy in (-1.,0.,1.)] for y,angle in locations])
        assert v[:,:,0:4].min()>0 and abs(v[:,:,4:]).max()<1.e-10
        return v[:,:,:4]
    healthy,der=solve6(0.,0.,1.)
    oldfault={}
    for nm,keep in [('near',(0,1)),('far',(1,0))]:
        req,_=solve6(0.,0.,1.,keep=keep)
        oldfault[nm]=int((req.min(axis=0)<=0).sum())
    assert oldfault==dict(near=728,far=704)
    masks=np.array(list(itertools.product([0,1],repeat=4)))
    nomC=coeff(0,0)[:,1,:]
    # Enumerate all 16 original-channel masks against all 16 independent cartridges.
    rows=[];nominal=[]
    for oldmask in masks:
        refs,_=solve6(0.,0.,1.,keep=oldmask[:2],tops=oldmask[2:])
        for mask in masks:
            vals=refs.copy();vals[:4]+=(mask@nomC*fmid)[:,None]
            flags=vals.min(axis=0)<=0
            row=[''.join(map(str,oldmask)),''.join(map(str,mask)),int(flags.sum()),len(set(col('case')[flags])),float(vals[:4].min()),float(vals[:4].max()),float(vals[4:].min())]
            rows.append(row)
            if mask.sum()==4 and row[0] in ('1111','0111','1011','0000','0011','1100'):nominal.append(row)
    with (out/'R20-states.csv').open('w',newline='') as of:
        w=csv.writer(of);w.writerow(['near_far_diagonal_then_near_far_top','mechanical_A_B_C_D','nonpositive','distinct_ids','minimum_V','maximum_V','minimum_jack']);w.writerows(rows)
    assert len(rows)==256
    assert rows[0][2]>0 and rows[-1][2]==0
    def positions(s1,s2):
        L=Y[0]+s1;h=Y[1]+s2
        return L,h
    def stats(v):
        i,j=np.unravel_index(v.argmin(),v.shape)
        return dict(min_N=float(v.min()),failed=int((v.min(axis=0)<=0).sum()),face=int(i),case=cases[j]['case'])
    scenarios=[]
    # For this geometry loss of any main clamping force only decreases V reaction.
    # Thus the zero-primary and full-primary corners bound every intermediate state.
    for s1,s2 in itertools.product([-1.,1.],repeat=2):
        K=kmatrix(s1,s2)
        for i in range(2):
            t=[s1/span,1+s2/span][i]
            for c0,s0 in [(0.,1.),(math.cos(math.radians(47)),math.sin(math.radians(47)))]:
                f=np.linalg.solve(K,[c0,s0,c0*t,s0*t,0.,0.])
                assert f[:4].min()>=-1e-10 and abs(f[4:]).max()<1.e-10
        b,d=solve6(s1,s2,1.,keep=(0,0),tops=(0,0))
        full,_=solve6(s1,s2,1.)
        lower=coeff(s1,s2).min(axis=1)
        upper=coeff(s1,s2).max(axis=1)
        for torque in (0.,2.,5.,6.):
            for mask in masks:
                losses=b-abs(d[:,None])*torque
                inc=mask@lower
                req=None if mask.sum()==0 else float((-losses[:4]/inc[:,None]).max())
                losses[:4]+=inc[:,None]*flo
                peak=full+abs(d[:,None])*torque
                peak[:4]+=(mask@upper)[:,None]*fhi
                scenarios.append(dict(s1=s1,s2=s2,moment=torque,remaining=int(mask.sum()),bits=''.join(map(str,mask)),low_required_N=req,
                    minV=float(losses[:4].min()),min_jack=float(losses[4:].min()),peakV=float(peak[:4].max()),**stats(losses)))
    with (out/'R20-envelope.csv').open('w',newline='') as of:
        w=csv.DictWriter(of,fieldnames=list(scenarios[0]));w.writeheader();w.writerows(scenarios)
    bound=[]
    for moment,num in itertools.product([0,2,5,6],range(5)):
        z=[r for r in scenarios if r['moment']==moment and r['remaining']==num]
        bad=min(z,key=lambda x:x['min_N'])
        bound.append(dict(moment=moment,alive=num,worst_mask=bad['bits'],worst_case=bad['case'],min_V=min(t['minV'] for t in z),min_jack=min(t['min_jack'] for t in z),
                          peak_V=max(t['peakV'] for t in z),min_force_per_head=max(t['low_required_N'] or 0 for t in z) if num else None,
                          risk_vertices=sum(t['failed']>0 for t in z),vertices=len(z)))
    # Expose the penalty of multiple always-loaded supports. Basic incremental
    # simply supported beam calculation only, ignoring other applied forces.
    x=np.linspace(0,span,451)
    span_pressure=[]
    for force in (flo,fmid,fhi):
        distances=[y-Y[0] for y,_ in locations]
        Mx=sum(force*np.where(x<=a,x*(span-a)/span,a*(span-x)/span) for a in distances)
        for t in (1.,1.2,1.5,2.):
            radius=tube_axis['equivalent_tangent_radius_mm']
            I=math.pi/4*(radius**4-(radius-t)**4)
            w=sum(force*np.where(x<=a,(span-a)*x*(span**2-(span-a)**2-x**2),a*(span-x)*(span**2-a*a-(span-x)**2))/(6*200000.*I*span) for a in distances)
            span_pressure.append(dict(force_N=force,wall_mm=t,incremental_stress_MPa=float(Mx.max()*radius/I),deflection_mm=float(w.max())))
    # Bound a possible eccentric contact line instead of assuming every pad
    # resultant passes through the shaft. Eccentricity e produces +/-e*sum(F)
    # on the roll equation. Bias signs independent of journal friction.
    offsets=[]
    for active in (3,4):
        for ecc in (.25,.5,1.,1.5,2.,3.):
            minima=[];peaks=[];jacks=[]
            for s1,s2 in itertools.product((-1.,1.),repeat=2):
                K=kmatrix(s1,s2)
                c0=coeff(s1,s2)
                rs,d=solve6(s1,s2,1.,keep=(0,0),tops=(0,0))
                rs_high,_=solve6(s1,s2,1.)
                twist=np.linalg.solve(K,np.array([0.,0.,0.,0.,1.,0.]))
                # For each support face take the least beneficial point on each
                # force interval. Influence is affine in station and pad thrust.
                impacts=np.pad(c0.min(axis=1),((0,0),(0,2)))-ecc*np.abs(twist)
                max_impacts=np.pad(c0.max(axis=1),((0,0),(0,2)))+ecc*np.abs(twist)
                for mask in masks:
                    if mask.sum()!=active:continue
                    mn=rs-np.abs(d[:,None])*2.+(mask@np.minimum(impacts*flo,impacts*fhi))[:,None]
                    mx=rs_high+np.abs(d[:,None])*2.+(mask@np.maximum(max_impacts*flo,max_impacts*fhi))[:,None]
                    minima.append(mn[:4].min());jacks.append(mn[4:].min());peaks.append(mx[:4].max())
            offsets.append(dict(alive=active,offset_mm=ecc,torque_Nm=2.,minV=float(min(minima)),min_jack=float(min(jacks)),maxV=float(max(peaks))))
    result=dict(eccentricity=offsets,release=False,pads=dimensions,coil=coil,without_backup=oldfault,primary_bit_order='near diag, far diag, near top, far top',backup_bit_order='ascending Y',nominal=nominal,
        rows=len(cases),masks=len(rows),nominal_combinations=len(cases)*len(rows),simple_support=span_pressure,bounds=bound,
        assumptions='Cold elastic geometric screen. +/-1 mm shifts of support lines and passive head locations. Independent low and high extrema, signed pivot torque. Both equalizer contacts assumed maintained. No dynamics, tube indentation, real preload, wear, broken component containment or verification of welded product dimensions.')
    (out/'R20.json').write_text(json.dumps(result,indent=2))

def equalizer_audit(parts, boxes):
    c,s=math.cos(math.radians(47)),math.sin(math.radians(47))
    b=boxes['Tube_EQ_axle'];pivot=(b[1]+b[4])/2;z=(b[2]+b[5])/2
    ref=json.loads((tmp/'rocker.json').read_text())
    assert abs(pivot-ref['pivot_y'])<.0001
    def contact(id):
        p=boxes['Tube_'+id+'_rest_button']
        return (p[0]+p[3])/2,(p[1]+p[4])/2,p[5]-z
    xm,ym,hm=contact('master');xf,yf,hf=contact('follow')
    a=pivot-ym;b=yf-pivot
    assert abs(b/a-.8)<1e-6
    um=l1['roll_lever_X_mm'];uf=l2['roll_lever_X_mm']
    assert abs(xm+um-xf-uf)<1.e-4
    g=9.80665
    def weight(key):return parts[key].Volume()*7.85e-6*g
    W=sum(weight(k) for k in ref['moving'])
    gravity=sum(weight(k)*(parts[k].Center().y-pivot) for k in ref['moving'])
    assert abs(W-ref['mass_kg']*g)<.01 and abs(gravity-ref['gravity_Nmm'])<.02
    # A frictionless free pivot supplies the sixth equation. The four V normals,
    # two jack reactions, horizontal and vertical force, two lever projections,
    # roll balance on the part, then torque balance on the transverse rocker.
    def kmatrix(s1,s2):
        J=np.array([[0.,0.],[1.,1.],[0.,0.],[(ym-Y[0])/span,(yf-Y[0])/span]])
        S=np.vstack((N,N*np.repeat([s1/span,1+s2/span],2)))
        return np.block([[S,J],[np.zeros((2,4)),np.array([[um,uf],[a,-b]])]])
    def solve6(s1,s2,top,keep=(1,1),tops=(1,1)):
        K=kmatrix(s1,s2)
        rhs=np.vstack((np.array([-H*(col('h1')+col('h2')),np.zeros_like(H),-H*(col('h1')*l1['side_Y_fraction']+col('h2')*l2['side_Y_fraction']),np.zeros_like(H)]),M,np.zeros_like(H)+gravity))
        D=np.maximum(0.,.79*H/c-.12/(1/kd+48/(102.57*13*1.4)))
        for j,t in enumerate([s1/span,1.+s2/span]):
            T=np.maximum(0.,P*col('p'+str(j+1))*top*tops[j]-.02/(1/kt+16/(102.57*13*1.4)))
            rhs[:4]+=baseline(keep[j]*D*c,T+keep[j]*D*s,t)
        r=np.linalg.solve(K,rhs)
        de=np.linalg.solve(K,np.array([0.,0.,0.,0.,0.,1000.]))
        assert abs(K@r-rhs).max()<1.e-6
        return r,de
    eqstands=[parts[f'Tube_R{i}_stand'] for i in range(1,5)]
    assert max(s.Volume() for s in eqstands)-min(s.Volume() for s in eqstands)<.01
    cq.exporters.export(eqstands[0],str(tmp/'stand.step'))
    spring_bank(parts,solve6,data,kmatrix)
    base,der=solve6(0,0,1.)
    assert abs(der).min()>1.e-10
    d0=base[:4]-R0-gradient*(base[4]*um/M)
    assert np.max(abs(d0))<.001
    combos=list(itertools.product((-1.,1.),(-1.,1.),(.9,1.)))
    Rall,Dall=zip(*(solve6(*point) for point in combos))
    nominal=np.array(Rall);delta=np.array(Dall)[:,:,None]
    root=-nominal/delta
    lo=np.where(delta>0.,root,-np.inf).max(axis=(0,1));hi=np.where(delta<0.,root,np.inf).min(axis=(0,1))
    def assess(moment):
        v=np.minimum(nominal+delta*moment,nominal-delta*moment)
        n=np.any(v<=0,axis=(0,1))
        idx=np.unravel_index(v.argmin(),v.shape)
        return dict(minimum_V_N=float(v[:,:4].min()),minimum_pad_N=float(v[:,4:].min()),worst_case=cases[idx[-1]]['case'],fails=int(n.sum()),loads=sorted({int(cases[i]['case']) for i in np.flatnonzero(n)}))
    checks=[dict(Nm=m,**assess(m)) for m in (0.,1.,2.,3.,4.,5.,6.,8.,10.,12.)]
    # Journal friction estimate only; pressure distribution, contact slip
    # and static drag are not known. Use the maximum of two affine endpoints.
    # Independent tangential forces would also affect the part directly.
    # Do not misrepresent this as a coupled frictional contact analysis.
    friction=[]
    for mu in (.05,.1,.2,.3):
        coeff=mu*8.*abs(der[4]+der[5])/1000.
        envelope=mu*8.*(W+base[4]+base[5])/1000./(1-coeff)
        friction.append(dict(mu=mu,max_Nm=float(envelope.max()),**assess(envelope)))
    # Two bearings at 1499, 1533 mm and two ears at 1484.5, 1547.5.
    WX=sum(weight(k)*parts[k].Center().x for k in ref['moving'])
    resultant=base[4]+base[5]+W;mx=base[4]*xm+base[5]*xf+WX
    left=(1533.*resultant-mx)/34.;right=resultant-left
    e1=(1547.5*resultant-mx)/63.;e2=resultant-e1
    bending=np.maximum(abs(e1),abs(e2))*14.5
    pin=dict(max_bending_Nmm=float(bending.max()),gross_bending_MPa=float(bending.max()*32/math.pi/16**3),
             ear_avg_MPa=float(max(e1.max(),e2.max())/(11*16)),bearing_avg_MPa=float(max(left.max(),right.max())/(16*16)),
             min_bearing_N=float(min(left.min(),right.min())),min_ear_N=float(min(e1.min(),e2.min())),max_vertical_N=float(resultant.max()))
    limit=dict(lower_Nm=float(lo.max()),upper_Nm=float(hi.min()),lower_case=cases[lo.argmax()]['case'],upper_case=cases[hi.argmin()]['case'])
    fault=[]
    for label,k,t in [('near_off',(0,1),(1,1)),('far_off',(1,0),(1,1)),('both_off',(0,0),(1,1)),('near_top_off',(1,1),(0,1)),('far_top_off',(1,1),(1,0)),('tops_off',(1,1),(0,0))]:
        rs,dd=solve6(0,0,1.,keep=k,tops=t)
        fault.append(dict(fault=label,total=len(cases),failed=int((rs.min(axis=0)<=0).sum()),worst_N=float(rs.min()),distinct_loads=len({cases[j]['case'] for j in np.flatnonzero(rs.min(axis=0)<=0)})))
    # Quantify the deficiency without assuming that a larger cylinder will fix it.
    required=[]
    for j in (0,1):
        def threshold(which):
            ll=np.zeros(len(cases));hh=np.ones(len(cases))
            for _ in range(22):
                t=(ll+hh)/2
                pair=[1,1];pair[j]=t
                rr,_=solve6(0,0,1.,**{which:pair})
                ok=rr.min(axis=0)>0.
                hh=np.where(ok,t,hh);ll=np.where(ok,ll,t)
            return dict(maximum=float(hh.max()),case=cases[hh.argmax()]['case'])
        required.append(dict(j=j,diagonal_post_transfer=threshold('keep'),top_pre_transfer=threshold('tops')))
    info=dict(excludes_passive_bank=True,faults=fault,requirements=required,master_arm=a,follow_arm=b,ratio=b/a,weight_N=W,gravity_Nmm=gravity,loads=len(cases),
              nominal_min_V=float(base[:4].min()),min_pad_N=float(base[4:].min()),max_pad_N=base[4:].max(axis=1).tolist(),
              independent_max_error_N=float(abs(d0).max()),nominal_failures=int((base.min(axis=0)<=0).sum()),
              extremes=combos,torque_limit=limit,torque_cases=checks,pin=pin,journal_only=friction,release=False,
              limits='Neutral orientation. Nominal component dimensions and centre lines. Free pivot with both buttons touching and no stop load. Excludes axial friction, pad slip, dynamics, lost preload, elastic redistribution, heat and wear. No production ratings.')
    (out/'balance19.json').write_text(json.dumps(info,indent=2))
    with (out/'balance19.csv').open('w',newline='') as file:
        w=csv.writer(file);w.writerow(['load','kd','kt','near_pos','near_neg','far_pos','far_neg','master_N','follow_N','lower_Nm','upper_Nm'])
        for i,line in enumerate(cases):w.writerow([line['case'],line['kd'],line['kt'],*base[:,i],lo[i],hi[i]])
    # Height-aware vertical separation proof. Only matter above the lowest
    # moving point can block vertical egress. Keep both protruding fork ears.
    import shapely as sh
    from shapely.affinity import translate
    def shadow(solid):
        vs,tr=solid.tessellate(.01,.06)
        xy=np.array([v.toTuple()[:2] for v in vs])
        poly=sh.polygons(xy[np.array(tr)])
        return sh.union_all(poly[sh.area(poly)>1e-10],grid_size=.000001)
    moving=ref['moving']
    floor=min(boxes[k][2] for k in moving)
    above=cq.Solid.makeBox(1600.,1600.,900.,(800.,-300.,floor-.001))
    outline=sh.union_all([shadow(parts[n]) for n in moving])
    stationary={};unclipped={}
    for n,item in parts.items():
        if n in moving or n in ('Tube_EQ_axle','Tube_EQ_nut','Tube_EQ_washer') or boxes[n][5]<floor-.001:continue
        part=item if boxes[n][2]>=floor-.001 else item.intersect(above)
        if not part.Solids():continue
        stationary[n]=shadow(part)
        if n=='Tube_EQ_foot':
            unclipped[n]=dict(full_distance=float(outline.distance(shadow(item))),high_distance=float(outline.distance(stationary[n])),pieces=len(part.Solids()))
    steps=[]
    for r in [0.,12.,20.,22.,25.]:
        gaps=[]
        for k,f in stationary.items():
            if '_clock_clamp_' in k and k.endswith(('_screw','_shoe','_knob')):f=translate(f,xoff=-r)
            gaps.append((float(outline.distance(f)),k))
        steps.append(dict(shift=r,closest=sorted(gaps)[:5],shadow_contacts=[k for g,k in gaps if g<=.00001]))
    fixed_foot=parts['Tube_EQ_foot']
    brief=[]
    for h in range(31):
        parts_up=[parts[n].translate((0,0,h)) for n in moving if boxes[n][2]+h<=boxes['Tube_EQ_foot'][5]]
        brief.append([h,sum(abs(item.intersect(fixed_foot).Volume()) for item in parts_up),min((item.distance(fixed_foot) for item in parts_up),default=None)])
    (out/'service-height.json').write_text(json.dumps(dict(release=False,lowest_z=floor,raw_and_clipped=unclipped,steps=steps,peak_overlap=max(x[1] for x in brief),exact_steps=brief,limits='Maintenance only, empty fixture with nut, washer and pivot pin removed and rocker supported. Assumes 25 mm lateral maintenance travel in addition to checking 12 mm operating release. Face projection is tessellated. No tool mass, human access, guarding or tolerance proof.'),indent=2))
    cq.exporters.export(parts['Tube_EQ_beam'],str(tmp/'beam.step'))
    (tmp/'record.json').write_text(json.dumps(dict(xm=xm,ym=ym,xf=xf,yf=yf,pivot_y=pivot,pivot_z=z,pads=info['max_pad_N'],u=um,v=uf,a=a,b=b,hm=hm,hf=hf,limits=ref['end_angles_deg'],gaps=[t[1] for t in reversed(ref['fixed_product_first_contact_brackets_deg'])])))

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
def retentions(tag,parts,boxes):
    if tag=='tube':return
    def mid(n):
        b=boxes[n];return [(a+c)*.5 for a,c in zip(b[:3],b[3:])]
    def vol(a,b):return abs(a.intersect(b).Volume())
    def tool(s,excludes):
        b=box(s);hits=[]
        for k,t in parts.items():
            if k in excludes:continue
            bb=boxes[k]
            if min(min(b[i+3],bb[i+3])-max(b[i],bb[i]) for i in range(3))<=.00001:continue
            if vol(s,t)>.001:hits.append(k)
        return hits
    def bar(point,vector,r,length):
        return cq.Solid.makeCylinder(r,length,tuple(point),tuple(vector))
    evidence=dict(release=False,tag=tag,notes='Nominal pitch interfaces only. Hex tool envelopes represent straight access, not torque or manual handspace. Pull-through probes test geometric obstacles only, not strengths or actual fit.')
    if tag=='part':
        res=[]
        for k in ('A1','A2','A3','S4'):
            support=parts[k+'_BRIDGE']
            x,_,_=mid(k+'_SLIDE')
            for p in ['HINGE','LOCKPIN']:
                pin=k+'_'+p;cap=pin+'_END';body=parts[pin];nut=parts[cap]
                _,y,z=mid(pin)
                assert abs(y-536)<.01 and abs(z-(271 if p=='HINGE' else 257))<.01
                # Axial pull without first releasing either end should be blocked in each direction.
                positive=vol(nut.translate((1.,0.,0.)),support)
                negative=vol(body.translate((-1.,0.,0.)),support)
                left=bar((x-20.51,y,z),(-1,0,0),7.25,60)
                right=bar((x+25.51,y,z),(1,0,0),3.,60)
                res.append(dict(pin=pin,positive_block=positive,negative_block=negative,
                     left_access=tool(left,{pin,cap}),right_access=tool(right,{pin})))
        evidence['pin_stops']=res
    if tag=='seat':
        res=[];fast=[]
        for i in '123':
            k='SF_A'+i+'P_'
            arm=parts[k+'ARM'];rod=parts[k+'ROD'];cap=parts[k+'RETAINER']
            x,y,_=mid(k+'ROD');u,v,_=mid(k+'ADJUSTER');L=math.hypot(u-x,v-y)
            # Rotate about the measured spindle until the D face bears on the bore.
            def penetration(deg):return vol(arm.rotate((x,y,0),(x,y,1),deg),rod)
            turns=[]
            for sign in (-1.,1.):
                lo=0.;hi=6.
                for _ in range(15):
                    m=(lo+hi)*.5
                    if penetration(sign*m)>.00001:hi=m
                    else:lo=m
                turns.append(dict(contact_deg=sign*hi,station_displacement=2*L*math.sin(math.radians(hi/2)),blocked_mm3_at_6deg=penetration(sign*6)))
            lift=vol(arm.translate((0,0,1)),cap)
            res.append(dict(stem=k,radius=L,nominal_turn=turns,capture_mm3=lift,
                socket_hits=tool(bar((x,y,290.01),(0,0,1),4,70),{k+'RETAINER'})))
        evidence['spindles']=res
        for name,bolt in parts.items():
            if not re.match(r'^SF_(?:A[123]P?|B[12]|C1)_B[1-4]_PIN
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
    if tag=='tube':equalizer_audit(shapes,boxes)
    plate[tag]=pattern(tag,anchor,shapes)
    retentions(tag,shapes,boxes)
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

# Verify the corrected kinematic run on exactly the bound source hashes.
motion=json.loads((tmp/'passive.json').read_text())
checks=[]
for q in motion['heads']:
    key=q['prefix']
    samples=q['states']
    growth=max(abs(t[2]-49.6-t[1]) for t in samples)
    max_gap=max(max(t[3:5]) for t in samples)
    lip=max(abs(min(.1,.8-t[1])-t[5]) for t in samples)
    issues=len(q['internal_hits'])+len(q['opened_intersections'])+len(q['motion_hits'])+sum(len(x) for x in q['lower_access'])+sum(len(t[1])+(t[2]<=0) for t in q['tools'])
    bounds=q['contact_bounds_mm']
    travel=q['contact_approach_mm']
    blocked=min(min(t[1:]) for t in q['pin_block'])
    freed=max(q['pad_without_pin'])
    if not (0.<travel<=bounds[0]<=bounds[1]<.8 and bounds[1]-bounds[0]<.000002 and blocked>.001 and freed<.001):issues+=1
    checks.append(dict(key=key,bracket=bounds,pin_min_block_mm3=blocked,pad_slide_without_pin_mm3=freed,samples=len(samples),issues=issues,internal=q['internal_checks'],external=q['pair_checks'],
                       length_error=growth,max_spring_gap=max_gap,lip_error=lip))
summary_motion=dict(steps=checks,release=False,kinematic_ok=all(r['samples']==38 and not r['issues'] and max(r['length_error'],r['max_spring_gap'],r['lip_error'])<.0001 for r in checks))
with (out/'R20-states.csv').open() as f:
    allm=list(csv.reader(f))[1:]
assert len(allm)==256 and len(set((r[0],r[1]) for r in allm))==256
aggregates=[]
for n in range(5):
    selected=[r for r in allm if r[1].count('1')==n]
    aggregates.append(dict(passive_count=n,states=len(selected),nominal_risk_rows=sum(int(r[2]) for r in selected),rows=len(selected)*2304,
        combinations_at_risk=sum(int(r[2])>0 for r in selected)))
summary_motion.update(states=aggregates,readback_ok=all(not info['overlaps'] and not info['disconnected'] for info in summary.values()))
(out/'kinematics.json').write_text(json.dumps(summary_motion,indent=2))
sp.run(['sudo','apt-get','install','-y','libglu1-mesa'],check=True)
sp.run([sys.executable,'-m','pip','install','-q','gmsh==4.13.1','scikit-fem==11.0.0'],check=True)
sp.run([sys.executable,str(__import__('pathlib').Path(__file__).with_name('beam.py')),tmp,out.resolve()],check=True,env=dict(os.environ,OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1'))

fetch('https://raw.githubusercontent.com/huhongchuan0422-creator/xuanjun-cad-tools/8cf8f48fb0d0c6512cff9bcf6cb7431ff235bcd5/section-inertia.csv',tmp/'section-inertia.csv','f06c6c954f67a8979bc9d92930cfd13d24afb87422efb445d97865f95dd584a7')
sp.run([sys.executable,str(__import__('pathlib').Path(__file__).with_name('support.py')),tmp,out.resolve()],check=True,env=dict(os.environ,OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1'))

flex=json.loads((out/'support-flex.json').read_text())
bound=json.loads((out/'R20.json').read_text())['coil']
assert min(v['min_force_N'] for v in flex['conditions'])>=bound['low']
assert max(v['max_force_N'] for v in flex['conditions'])<=bound['high']
,name):continue
            x,y,_=mid(name);root=name[:-3]
            assert abs(boxes[name][2]+36.)<.001 and abs(boxes[name][5]-22.)<.001
            top=bar((x,y,22.01),(0,0,1),3.5,125.)
            short=bar((x,y,22.01),(0,0,1),3.5,32.)
            back=bar((x,y,-90),(0,0,1),9.5,64.39)
            right=name.split('_B')[-1][0] in ('3','4')
            # Laterally insert into a complete fixed blank at +52, then seat.
            support=name.rsplit('_B',1)[0]
            candidates=[support+t for t in ('_BRIDGE','_COLUMN','_RISER')]
            mate=parts[next(z for z in candidates if z in parts)]
            samples=[(0.,0.,float(t)) for t in range(53)]+[((1 if right else -1)*float(w),0.,52.) for w in range(1,23)]
            clash=max(vol(bolt.translate(offset),mate) for offset in samples)
            fast.append(dict(fastener=name,above=tool(top,{name}),short_bit=tool(short,{name}),
                 below=tool(back,{name,root+'WS',root+'NUT'}),insertion_overlap=clash))
        evidence['base_fasteners']=fast
    if tag=='staged':
        pins=[]
        for name in ('Rail0','Rail1'):
            stop=parts[name+'_index'];beam=parts[name+'_bar'];x,y,z=mid(name+'_pivot')
            pin=vol(beam.rotate((x,y,0),(x,y,1),4),stop)
            keyx,keyy,_=mid(name+'_index')
            pins.append(dict(stop=name,block_4deg_mm3=pin,
                hex_access=tool(bar((keyx,keyy,294.01),(0,0,1),3.,65),{name+'_index'})))
        evidence['positions']=pins
    (out/(tag+'-retention.json')).write_text(json.dumps(evidence,indent=2))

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
    if tag=='tube':equalizer_audit(shapes,boxes)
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

# Verify the corrected kinematic run on exactly the bound source hashes.
motion=json.loads((tmp/'passive.json').read_text())
checks=[]
for q in motion['heads']:
    key=q['prefix']
    samples=q['states']
    growth=max(abs(t[2]-49.6-t[1]) for t in samples)
    max_gap=max(max(t[3:5]) for t in samples)
    lip=max(abs(min(.1,.8-t[1])-t[5]) for t in samples)
    issues=len(q['internal_hits'])+len(q['opened_intersections'])+len(q['motion_hits'])+sum(len(x) for x in q['lower_access'])+sum(len(t[1])+(t[2]<=0) for t in q['tools'])
    bounds=q['contact_bounds_mm']
    travel=q['contact_approach_mm']
    blocked=min(min(t[1:]) for t in q['pin_block'])
    freed=max(q['pad_without_pin'])
    if not (0.<travel<=bounds[0]<=bounds[1]<.8 and bounds[1]-bounds[0]<.000002 and blocked>.001 and freed<.001):issues+=1
    checks.append(dict(key=key,bracket=bounds,pin_min_block_mm3=blocked,pad_slide_without_pin_mm3=freed,samples=len(samples),issues=issues,internal=q['internal_checks'],external=q['pair_checks'],
                       length_error=growth,max_spring_gap=max_gap,lip_error=lip))
summary_motion=dict(steps=checks,release=False,kinematic_ok=all(r['samples']==38 and not r['issues'] and max(r['length_error'],r['max_spring_gap'],r['lip_error'])<.0001 for r in checks))
with (out/'R20-states.csv').open() as f:
    allm=list(csv.reader(f))[1:]
assert len(allm)==256 and len(set((r[0],r[1]) for r in allm))==256
aggregates=[]
for n in range(5):
    selected=[r for r in allm if r[1].count('1')==n]
    aggregates.append(dict(passive_count=n,states=len(selected),nominal_risk_rows=sum(int(r[2]) for r in selected),rows=len(selected)*2304,
        combinations_at_risk=sum(int(r[2])>0 for r in selected)))
summary_motion.update(states=aggregates,readback_ok=all(not info['overlaps'] and not info['disconnected'] for info in summary.values()))
(out/'kinematics.json').write_text(json.dumps(summary_motion,indent=2))
sp.run(['sudo','apt-get','install','-y','libglu1-mesa'],check=True)
sp.run([sys.executable,'-m','pip','install','-q','gmsh==4.13.1','scikit-fem==11.0.0'],check=True)
sp.run([sys.executable,str(__import__('pathlib').Path(__file__).with_name('beam.py')),tmp,out.resolve()],check=True,env=dict(os.environ,OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1'))

fetch('https://raw.githubusercontent.com/huhongchuan0422-creator/xuanjun-cad-tools/8cf8f48fb0d0c6512cff9bcf6cb7431ff235bcd5/section-inertia.csv',tmp/'section-inertia.csv','f06c6c954f67a8979bc9d92930cfd13d24afb87422efb445d97865f95dd584a7')
sp.run([sys.executable,str(__import__('pathlib').Path(__file__).with_name('support.py')),tmp,out.resolve()],check=True,env=dict(os.environ,OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1'))

flex=json.loads((out/'support-flex.json').read_text())
bound=json.loads((out/'R20.json').read_text())['coil']
assert min(v['min_force_N'] for v in flex['conditions'])>=bound['low']
assert max(v['max_force_N'] for v in flex['conditions'])<=bound['high']
