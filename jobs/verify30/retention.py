"""Conditional static fault replay. Does not infer actual forces from part names."""
import math


def run(read):
    loads, groups, old = (read(k) for k in ('tube-loads', 'unbalance', 'R16'))
    evidence = {}
    for tag in ('part','seat','staged','tube'):
        names = set(read(tag+'-inspection')['names'])
        evidence[tag] = []
        for cylinder in read(tag+'-clamp23')['cylinders']:
            barrel = cylinder['barrel']
            prefix = barrel.rsplit('_',1)[0]+'_'
            features = []
            if tag=='tube' and barrel.endswith('_diag_housing'):
                features = ['lock_yoke','lock_screw','lock_pin','keeper','pack_1']
            elif tag=='tube' and barrel.endswith('_clamp_actuator'):
                features = ['catch_pin','keeper','pack_1']
            evidence[tag].append(dict(barrel=barrel, in_export=barrel in names,
                ram=cylinder['ram'],ram_in_export=cylinder['ram'] in names,
                retained_parts=[prefix+s for s in features if prefix+s in names],
                missing_parts=[prefix+s for s in features if prefix+s not in names],
                path='R16 tube contact model only' if features else 'no independent retention credit',
                verified=False))

    stations = ('Near','Far')
    span=loads['V_span_mm']
    y0,y1=[loads['stations'][k]['axis_y_mm'] for k in stations]
    angles=[loads['stations'][k]['V_included_deg'] for k in stations]
    if not (math.isclose(y1-y0,span,abs_tol=1e-4) and all(math.isclose(a,84,abs_tol=1e-4) for a in angles)):
        raise ValueError('R16 support geometry mismatch')
    ca,sa=math.cos(math.radians(47)),math.sin(math.radians(47))
    nx,nz=math.cos(math.radians(42)),math.sin(math.radians(42))
    # Reproduce station16.py exactly. Loss terms are based on a conditional
    # series compliance, not a supplier spring curve or measured assembly.
    dl=.12/(1/5000+48/(102.57*13*1.4))
    tl=.02/(1/5000+16/(102.57*13*1.4))
    cases=[]
    for block in groups:
        for a,b,d,e,*_ in block['rows']:
            x=[0.,0.]
            j=[0.,0.]
            for label,weight in [('master',d),('follow',e)]:
                link=loads['assumed_clock_load_path'][label]
                f=weight*block['side']
                for target,force,key in [(x,f,'side_Y_fraction'),(j,f*link['jack_to_side_ratio'],'jack_Y_fraction')]:
                    t=link[key]
                    target[0]+=force*(1-t)
                    target[1]+=force*t
            cases.append((x,j,[a*block['top'],b*block['top']],block['side']))
    if len(cases)!=144:
        raise ValueError('R16 load cases incomplete')

    def assess(factors):
        values=[]
        for x,j,p,h in cases:
            pair=[]
            for i in (0,1):
                diagonal=max(0.,factors[i]*h/ca-dl)
                top=max(0.,p[i]*factors[2+i]-tl)
                pair.append(((top+sa*diagonal-j[i])/nz-abs(ca*diagonal-x[i])/nx)/2)
            values.append(pair)
        low=[min(v) for v in values]
        return dict(factors=factors,minimum_N=min(low),worst_case=low.index(min(low))+1,
                    at_risk=sum(v<=0 for v in low),
                    station_nonpositive={name:sum(row[i]<=0 for row in values)
                                         for i,name in enumerate(stations)})
    replay=[]
    for near,far,top,expected,fail in old['loss']:
        row=assess([near,far,top,top])
        if abs(row['minimum_N']-expected)>1e-4 or row['at_risk']!=fail:
            raise ValueError(('R16 loss replay mismatch',row,expected,fail))
        replay.append(row)
    factors=['near_diagonal','far_diagonal','near_top','far_top']
    reference=[.79,.79,1.,1.]
    single={}
    for i,label in enumerate(factors):
        probe=reference.copy()
        probe[i]=0.
        loss=assess(probe.copy())
        lo,hi=0.,reference[i]
        if loss['at_risk'] and not assess(reference)['at_risk']:
            for _ in range(30):
                probe[i]=(lo+hi)/2
                if assess(probe)['at_risk']:lo=probe[i]
                else:hi=probe[i]
            loss['conditional_zero_contact_bracket']=[lo,hi]
        single[label]=loss
    return dict(release=False,actuators=evidence,case_count=len(cases),factor_order=factors,
        assumptions=dict(support_y_mm=[y0,y1],included_deg=angles,diagonal_deg=47,
                         retreat_mm=.02,gap_mm=.10,stiffness_multiplier=1.4,
                         stiffness_N_per_mm=5000,diagonal_loss_N=dl,top_loss_N=tl),
        replay=replay,single_channel_loss=single,all_retention_lost=assess([0.]*4),
        limits=['checks.py generates tube-loads before clamp23, joint24 and access29. '
                'The R16 load path is conditional and does not validate the final mounting.',
                'Part names confirm inventory only. No retention credit for friction, residual pressure or operating logic.',
                'External side and jack demands remain applied during loss. Static contact margins are not allowable loads.',
                'Actual spring travel, pressure decay, preload, pin strength and controlled release remain unverified.'])
