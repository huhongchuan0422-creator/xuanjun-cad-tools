"""Elastic load-path estimates for the two seat operations, using the built solids.

Unit load cases, not clamp setpoints. No production checks are inferred.
References: https://mechanicalc.com/reference/beam-deflection-tables
https://engineeringlibrary.org/reference/beam-torsion-air-force-stress-manual
"""
import math


def run(solids, tag):
    if tag not in ("seat", "staged"):
        raise ValueError("Expected seat or staged")
    # Chosen reference values, not measured material or process data.
    F, E, nu = 100., 200000., .30
    G = E / (2.*(1.+nu))
    pi = math.pi
    memo = {}

    def dims(key):
        if key not in memo:
            b = solids[key].BoundingBox()
            memo[key] = ((b.xmin+b.xmax)/2., (b.ymin+b.ymax)/2.,
                         (b.zmin+b.zmax)/2., b.xlen, b.ylen, b.zlen)
        return memo[key]

    def post(key, dx, dy=0., round_bar=True):
        _, _, _, w, b, h = dims(key)
        if round_bar:
            if abs(w-b) > .02:
                raise ValueError("Expected circular post " + key)
            area = pi*w*w/4.
            ix = iy = pi*w**4/64.
            bend = F*math.hypot(dx,dy)*w/(2.*iy)
        else:
            area = b*w
            ix, iy = w*b**3/12., b*w**3/12.
            bend = F*(abs(dx)*w/(2.*iy)+abs(dy)*b/(2.*ix))
        return dict(name=key,section_mm=[w,b],height_mm=h,eccentricity_xy_mm=[dx,dy],
                    axial_MPa=F/area, nominal_peak_MPa=bend+F/area,
                    axial_mm=F*h/(E*area), rotation_at_load_mm=F*h*(dx*dx/iy+dy*dy/ix)/E)

    def bridge(key, arm, distance):
        # Load applied on Y cantilever with eccentricity along X. Rotation
        # of its outboard face also moves the clamp tip. Solid rectangular J.
        _, _, _, w, _, h = dims(key)
        a,b = max(w,h),min(w,h)
        J = a*b**3*(1./3.-.21*b/a*(1.-(b/a)**4/12.))
        I = w*h**3/12.
        return dict(name=key,section_mm=[w,h],length_mm=distance,
                    bending_MPa=F*distance*h/(2.*I), torsion_Nmm=F*arm,
                    bend_mm=F*distance**3/(3.*E*I),
                    torsion_at_load_mm=F*arm**2*distance/(G*J))

    def vertical(prefix, staged):
        if staged:
            a,p,q,r = (prefix+t for t in ("_bar","_pivot","_screw","_rest"))
            tower = prefix+"P_tower"
            nose = prefix+"_press"
            support = prefix+"_tower"
        else:
            a,p,q = (prefix+"P_"+t for t in ("ARM","AXLE","ADJUSTER"))
            tower = prefix+"P_"+("TOWER" if prefix=="SF_A3" else "RISER")
            nose = prefix+"_JAW"
            support = prefix+"_TOWER" if prefix=="SF_A3" else prefix+"_COLUMN"
            r = prefix+"_PAD" if prefix=="SF_A3" else prefix+"_CRADLE"
        x,y,_,pin,_,_ = dims(p)
        if not staged:
            # The D flat offsets the boss bounding box, not its axis.
            x,y=dims(prefix+'P_ROD')[:2]
        tx,ty,_,d,_,_ = dims(q)
        L = abs(tx-x)
        _,_,_,length,w,h = dims(a)
        if abs(y-ty)>.01 or not 0 < L < length:
            raise ValueError("Non-axial station " + a)
        # Both holes are normal to the rectangular arm. Measure diameters
        # from circular B-rep edges. Cross-check removed cylindrical volume.
        holes = [[],[]]
        for edge in solids[a].Edges():
            if edge.geomType() != "CIRCLE":
                continue
            pt = edge.arcCenter()
            for j,center in enumerate((x,tx)):
                if abs(pt.x-center)<.02 and abs(pt.y-y)<.02:
                    holes[j].append(2.*edge.radius())
        if not all(holes):
            raise ValueError("Cannot identify both holes in " + a)
        bore, tip = [max(group) for group in holes]
        expected = length*w*h - pi*(bore**2+tip**2)*h/4.
        if staged:
            idx=[e for e in solids[a].Edges() if e.geomType()=='CIRCLE'
                 and abs(e.arcCenter().x-x-18.)<.001 and abs(e.arcCenter().y-y)<.001]
            assert idx and abs(idx[0].radius()-4.1)<.001
            expected-=pi*4.1**2*h
        else:
            radius=bore/2
            expected+=h*(radius**2*math.acos(7.6/radius)-7.6*math.sqrt(radius**2-7.6**2))
            import cadquery as cq
            oldhole=cq.Solid.makeCylinder(9.,20.,(x,y,263)).cut(cq.Solid.makeBox(24.,10.,22.,(x-12.,y+7.6,262.)))
            ref=cq.Solid.makeBox(length,w,h,(min(x,tx)-14.,y-w/2,264.)).cut(oldhole)
            # The tapered head is recessed at the small end. Material removed
            # depends on the full matched bore, not on the seated pin length.
            bore_tool=cq.Solid.makeCone(3.4,3.4-.01*w,w,(x,y-w/2,273.),(0,1,0))
            removed=ref.intersect(bore_tool).Volume()
            assert removed>100.
            expected-=removed
        if abs(expected-solids[a].Volume())>.1 or min(w-bore,w-tip)<=0:
            raise ValueError("New arm profile needs separate analysis " + a)
        gross = w*h**3/12.
        net = (w-bore)*h**3/12.
        # Castigliano integral for the two perforations on the load span.
        # This is a beam section comparison, not a notch peak calculation.
        ds = L/1024.
        def chord(diameter,pos):
            return math.sqrt(max(0.,diameter**2-4.*pos**2))
        bend = 0.
        for i in range(1024):
            pos = (i+.5)*ds
            remain = w-chord(bore,pos)-chord(tip,L-pos)
            if staged:remain-=chord(8.2,pos-18.)
            # Bound the material removed by a transverse bore centred at mid-depth.
            if not staged and pos<3.4:remain*=1.-(6.8/h)**3
            bend += F*(L-pos)**2*ds/(E*remain*h**3/12.)
        ax,ay = dims(tower)[:2]
        sx,sy = dims(support)[:2]
        left = prefix=="SF_A3"
        posts = [post(tower,tx-ax,ty-ay,not(left or staged)),
                 post(support,tx-sx,ty-sy,not(left or staged))]
        beams = []
        if staged:
            posts.append(post(r,0.))
        else:
            posts.append(post(prefix+"P_ROD",L))
        if left:
            posts += [post(prefix+"_COLUMN",0.),post(prefix+"_STEM",0.)]
            beams = [bridge(prefix+"P_BRIDGE",L,abs(ty-ay)),
                     bridge(prefix+"_BRIDGE",0.,abs(ty-sy))]
        drive = sum(v["axial_mm"]+v["rotation_at_load_mm"] for v in posts)
        overhang = sum(v["bend_mm"]+v["torsion_at_load_mm"] for v in beams)
        # This uses a projected footprint only. Real area is smaller for
        # curved contacts, and the nominal JT fit still has a clearance.
        nx,ny = dims(nose)[3:5]
        footprint = pi*nx*ny/4. if staged else nx*ny
        return dict(station=prefix,load_xy_mm=[tx,ty],input_force_N=F,
                    path=[nose,q,a,p,tower,"Plate" if staged else "SF_TABLE",support,r],
                    pivot_offset_mm=L, required_root_moment_Nm=F*L/1000.,
                    arm_size_mm=[length,w,h],bore_mm=[bore,tip],pin_mm=pin,
                    diametral_play_mm=bore-pin,root_ligament_each_mm=(w-bore)/2.,
                    gross_bend_MPa=F*L*h/(2.*gross),net_bend_MPa=F*L*h/(2.*net),
                    gross_arm_mm=F*L**3/(3.*E*gross),perforated_arm_mm=bend,
                    screw_gross_axial_MPa=4.*F/(pi*d*d),
                    projected_pressure_lower_bound_MPa=F/footprint,
                    posts=posts,bridges=beams,posts_at_load_mm=drive,
                    bridges_at_load_mm=overhang,partial_tip_compliance_mm_per_100N=bend+drive+overhang,
                    reference_stiffness_N_per_mm=F/(bend+drive+overhang))

    staged = tag=="staged"
    keys = ("Rail0","Rail1") if staged else ("SF_A1","SF_A2","SF_A3")
    stations = [vertical(k,staged) for k in keys]
    priority = max(stations,key=lambda t:t["partial_tip_compliance_mm_per_100N"])
    weakest = max(stations,key=lambda t:t["net_bend_MPa"])
    notes = [
        "One stationary vertical tip load per station. Nominal linear elastic comparison only.",
        "Gross post and rod sections, ideal fixed roots. Root-hole stress ignores notch and bearing concentration.",
        "The projected pressure bound assumes the whole projected footprint carries load. Actual pressure is unknown.",
        "Actuator internals, preload, joint slip, fastener prying, base flex, thermal distortion and contact compliance are excluded.",
        "No measured force, yield, permitted deflection, weld load or thin-wall denting data. No operating pressure is specified."
    ]
    if staged:
        notes += [
            "Rail1P_tower has a transverse bore for SideL. Gross bending values omit this local weakness and lateral preload.",
            "Rail0 may load an intermediate stamping above the fitted rest. Verify that the load closes through the intended parts.",
            "Hold-down pivots require positive torque restraint. A plain pivot and top cap do not prove moment transfer."
        ]
    else:
        notes += [
            "A1 and A2 clamp on eccentric arc shoes. Verify horizontal reaction, restraint and local tube ovalisation.",
            "A3 adds a long arm and two offset bridges. Prove the swing bearing and the cantilever corner joints separately.",
            "G2 is an adjustable temporary guide and is not counted as a seat load-bearing support."
        ]
    return dict(tag=tag,model="linear elastic screening",release=False,
                units={"length":"mm","load":"N","stress":"MPa","moment":"N mm unless marked Nm"},
                assumed_E_MPa=E,assumed_Poisson=nu,reference_N=F,
                scaling="For another assumed tip force multiply stress, moment and travel by force_N / 100. This is not a rated load.",
                stations=stations,highest_compliance=priority["station"],highest_net_arm_bending=weakest["station"],
                limitations=notes)
