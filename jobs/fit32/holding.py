"""R32 conditional passive load path. Forces N, lengths mm. No ratings."""
from itertools import combinations
import math
import numpy as np
from scipy.optimize import linprog


def run(read):
    passive,load,blocks,old,inspection=[read(k) for k in
        ('passive','tube-loads','unbalance','R16','tube-inspection')]
    if not all(s in passive['coils'] for s in
            ('D4 wire','mean D18','eight active','56 mm free','49.6 installed','0.8 mm stroke')):
        raise ValueError('Review revised spring envelope')
    heads=sorted(passive['heads'],key=lambda h:h['y'])
    names=[h['prefix'] for h in heads]
    if len(set(names))!=4 or any(h['angle']!=58 for h in heads):
        raise ValueError('Expected four 58 degree cartridges')
    missing=[n+k for n in names for k in ('stand','piston','gland','pad','spring_envelope','sleeve','jam')
             if n+k not in inspection['names']]
    stations=('Near','Far')
    y0,y1=[load['stations'][s]['axis_y_mm'] for s in stations]
    if any(load['stations'][s]['V_included_deg']!=84 for s in stations):
        raise ValueError('Review changed V geometry')
    beta=math.radians(42)
    nx,nz=math.cos(beta),math.sin(beta)
    c,s=math.cos(math.radians(47)),math.sin(math.radians(47))
    dl=.12/(1/5000+48/(102.57*13*1.4))
    tl=.02/(1/5000+16/(102.57*13*1.4))
    data=[]; labels=[]
    for block in blocks:
        for a,b,d,e,*_ in block['rows']:
            x=np.zeros(2); j=np.zeros(2)
            for key,weight in [('master',d),('follow',e)]:
                link=load['assumed_clock_load_path'][key]
                h=weight*block['side']
                for dst,f,u in [(x,h,link['side_Y_fraction']),
                                (j,h*link['jack_to_side_ratio'],link['jack_Y_fraction'])]:
                    dst+=f*np.array([1-u,u])
            data.append([x,j,np.array([a,b])*block['top'],np.full(2,block['side'])])
            labels.append([block['top'],block['side'],a,b,d,e])
    assert len(data)==144
    X,J,P,H=np.array(data).transpose(1,0,2)
    def normal(diagonal,top):
        z=(top+s*diagonal-J)/nz
        x=(c*diagonal-X)/nx
        return np.stack((z-x,z+x),axis=2).reshape(144,4)/2
    for near,far,top,expected,bad in old['loss']:
        val=normal(np.maximum(H*[near,far]/c-dl,0),np.maximum(P*top-tl,0))
        if abs(float(val.min())-expected)>1.e-4 or int((val.min(axis=1)<=0).sum())!=bad:
            raise ValueError('Mismatch with archived R16 load path')
    # Every component is monotonically favourable on both faces for this
    # geometry. Extreme reactions therefore bound independently varied heads.
    def coefficients(angle):
        rad=math.radians(angle)
        return np.array([math.sin(rad)/nz+sign*math.cos(rad)/nx for sign in (-1,1)])/2
    t=np.array([(h['y']-y0)/(y1-y0) for h in heads])
    A=np.kron(np.vstack((1-t,t)),coefficients(58)[:,None])
    assert np.all(A>0) and np.all(coefficients(47)>0)
    bare=normal(0.,0.)
    full=normal(H/c,P)
    assert np.all(full>=bare)
    gaps=np.array([h['contact_bounds_mm'] for h in heads])
    if not np.all((gaps>=0)&(gaps<.8)) or not np.all(gaps[:,1]>=gaps[:,0]):
        raise ValueError('Contact outside captured stroke')
    # Hypothetical G only. A force-length test must supersede this model.
    G=79300.; k=G*4**4/(8*18**3*8)
    reserve=.12
    room=.8-gaps[:,1]-reserve
    assert np.all(room>0)
    low=.79*k*(56-49.6-gaps[:,1]-reserve)
    high=1.4*k*(56-49.6-gaps[:,0]+reserve)
    case_face=['near_minus','near_plus','far_minus','far_plus']
    def extreme(values,maximum=False):
        i,j=np.unravel_index(values.argmax() if maximum else values.argmin(),values.shape)
        return dict(force_N=float(values[i,j]),case=int(i)+1,
                    top_side_a_b_d_e=labels[i],face=case_face[j])
    def screen(lo,hi):
        rows=[]
        for n in (0,1,2,4):
            for lost in combinations(range(4),n):
                keep=np.ones(4);keep[list(lost)]=0.
                lower=bare+A@(lo*keep)
                upper=full+A@(hi*keep)
                rows.append(dict(lost=[names[i] for i in lost],
                    nonpositive=int((lower.min(axis=1)<=0).sum()),
                    worst=extreme(lower),peak=extreme(upper,True)))
        return rows
    # Robust force floor for each face. Peak bound is stated as the
    # capacity required, never as an available capacity.
    masks=np.vstack((np.ones(4),1-np.eye(4)))
    rows=(A[None,:,:]*masks[:,None,:]).reshape(-1,4)
    demand=np.tile(-bare.min(axis=0),len(masks))
    required=np.maximum(0,demand)/rows.sum(axis=1)
    peak=full.max(axis=0)
    # Only back off from the installed condition. Minimize peak contact
    # demand for each specified minimum reserve; zero is the lift boundary.
    def optimize(floor):
        constraints=np.vstack((np.c_[.79*k*rows,np.zeros(len(rows))],
                               np.c_[-1.4*k*A,-np.ones(4)]))
        rhs=np.r_[rows@low-demand-floor,-peak-A@high]
        res=linprog([0,0,0,0,1],A_ub=constraints,b_ub=rhs,
                    bounds=[(0,float(v)) for v in room]+[(0,None)],method='highs')
        result=dict(requested_minimum_N=floor,feasible=bool(res.success))
        if not res.success:return result
        offset=res.x[:4]
        lo=low-.79*k*offset;hi=high-1.4*k*offset
        assert np.min(rows@lo-demand)>=floor-1.e-6
        result.update(backoff_mm=offset.tolist(),stroke_remaining_mm=(room-offset).tolist(),
                      lower_N=lo.tolist(),upper_N=hi.tolist(),
                      worst_N=float(np.min(rows@lo-demand)),peak_N=float(max(peak+A@hi)))
        return result
    # Invert contact equilibrium. For every possible loss combination,
    # retain the actual four case-dependent side and top demands. Find
    # the minimum *independent* locked force at each end, with no credit
    # for compressed air. No applied preload is changed in this analysis.
    recovery=[]
    for lost_count in range(5):
        worst=[]
        for lost in combinations(range(4),lost_count):
            keep=np.ones(4);keep[list(lost)]=0.
            worst.append(bare+A@(low*keep))
        W=np.stack(worst)
        required_top=np.maximum(0,-W.min(axis=(0,1)).reshape(2,2).min(axis=1)*2*nz)
        diagonal_coeff=coefficients(47)
        required_diag=np.maximum(0,(-W.min(axis=(0,1)).reshape(2,2)/diagonal_coeff).max(axis=1))
        def section(fraction):
            support=normal(np.maximum(0,H*fraction/c-dl),np.maximum(0,P*fraction-tl))-bare
            return float((W+support).min())
        left,right=0.,1.
        if section(0.)>0:right=0.
        elif section(1.)<=0:right=None
        else:
            for _ in range(48):
                mid=(left+right)/2
                if section(mid)>0:right=mid
                else:left=mid
        recovery.append(dict(lost_count=lost_count,combinations=len(worst),
            nonpositive_cases=sum(int((w.min(axis=1)<=0).sum()) for w in worst),
            worst_N=float(W.min()),top_only_zero_contact_boundary_N=required_top.tolist(),
            diagonal_only_zero_contact_boundary_N=required_diag.tolist(),
            common_lock_fraction_boundary=right,margin_at_079_N=section(.79),
            margin_at_full_N=section(1.)))
    margin=float(min(rows@low-demand))
    return dict(release=False,stations_y_mm=[y0,y1],heads=names,missing=missing,
        lock_sensitivity=recovery,cases=len(labels),coil=passive['coils'],assumed_G_MPa=G,assumed_k_N_mm=k,
        contact_bounds_mm=gaps.tolist(),remaining_travel_after_012_mm=room.tolist(),
        response_matrix=A.tolist(),face_order=case_face,
        nominal_N=(k*(6.4-gaps.mean(axis=1))).tolist(),
        lower_N=low.tolist(),upper_N=high.tolist(),faults=screen(low,high),
        minimum_equal_head_N_lift_boundary_with_one_failed=float(required.max()),
        minimum_equal_head_N_lift_boundary_all_present=float(required[:4].max()),
        maximum_equal_head_N_given_allowable_face_force=dict(
            expression='min((allowable_face_N - primary_peak_N) / slope) over four faces',
            primary_peak_N=peak.tolist(),slope=A.sum(axis=1).tolist()),
        preload_tradeoff=[optimize(z) for z in sorted({0.,max(0.,margin*.5),max(0.,margin)})],
        limits=['Hypothetical loads from R31, not measured production data. All 144 combinations kept.',
                'Dry loss: zero top and diagonal holding, external clock and jack loads retained. Peak includes full primary holding.',
                'Independent 0.79 to 1.4 force multipliers and +/-0.12 mm displacement are stress screens only.',
                'Offsets are theoretical force tradeoffs, not settings. Pad contact before lip stop and rigid load paths assumed.',
                'No verified crush, yield, thread, spring, friction, thermal, dynamic or common-cause capacity. No certification.'])
