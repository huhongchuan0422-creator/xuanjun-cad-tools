"""R09 analytical sensitivity screen for the tube layout, not a force setting.
No geometry, material or force result here is a measured production value.
"""
import math


def run(solids):
    def box(k):
        return solids["Tube_"+k].BoundingBox()

    def mid(b):
        return [(b.xmin+b.xmax)/2,(b.ymin+b.ymax)/2,(b.zmin+b.zmax)/2]

    def rounded(v):
        if isinstance(v,float):
            return round(v,7)
        if isinstance(v,dict):
            return {k:rounded(x) for k,x in v.items()}
        if isinstance(v,(tuple,list)):
            return [rounded(x) for x in v]
        return v

    # Arbitrary independent static scenarios, NOT recommended process settings.
    moduli = (190000.,210000.)
    top_loads = (100.,250.,500.)
    side_loads = (50.,100.,200.)
    axial_loads = (50.,100.,200.)
    stations = {}
    for g in ("Near","Far"):
        k = g+"_clamp_"
        arm, stem, shoe = box(k+"arm"), box(k+"spindle"), box(k+"shoe")
        x, y, _ = mid(shoe)
        length = abs(x-mid(stem)[0])
        width, height = arm.ylen, arm.zlen
        # The arm has a circular through-bore at either end. Use real edge
        # radii instead of assuming that the spindle OD is the hole diameter.
        holes = [2*float(e.radius()) for e in solids["Tube_"+k+"arm"].Edges()
                 if e.geomType()=="CIRCLE"]
        if not holes or min(width-max(holes),height,length)<=0:
            raise ValueError("Reassess tube arm and pivot section after design change")
        pivot = max(holes)
        sname = g+"_V_saddle"
        sbox = box(sname)
        cx, cy, _ = mid(sbox)
        lands = []
        for face in solids["Tube_"+sname].Faces():
            if face.geomType()!="PLANE":
                continue
            nx,ny,nz = face.normalAt().toTuple()
            if nz>0.1 and abs(nx)>.1 and abs(ny)<1.e-6:
                px,py,pz = face.Center().toTuple()
                # Z where this plane intersects the vertical symmetry line.
                lands.append((nx,nz,pz+nx*(px-cx)/nz))
        lands.sort(reverse=True)
        if len(lands)!=2 or lands[0][0]*lands[1][0]>=0:
            raise ValueError("Expected two opposed V support faces")
        if abs(lands[0][1]-lands[1][1])>.0001 or abs(lands[0][2]-lands[1][2])>.4:
            raise ValueError("Asymmetric V needs a different equilibrium model")
        s,c = lands[0][:2]
        apex = sum(l[2] for l in lands)/2
        # Tangency to the two faces and the closed upper pad defines the
        # fixture's equivalent cylinder. This is not a tube wall measurement.
        # Keep the part axis as the equilibrium reference. V correction is
        # geometric compensation on the lands, not relocation of the tube.
        cz = 168.945
        rad = shoe.zmin-cz
        if rad<=0:
            raise ValueError("Inverted cross-tube rest")
        gross_i = width*height**3/12
        net_i = (width-pivot)*height**3/12
        load_cases = []
        for P in top_loads:
            moment = P*length
            load_cases.append(dict(
                P_N=P, pivot_moment_Nmm=moment,
                pad_full_area_average_MPa=4*P/(math.pi*shoe.xlen**2),
                gross_flexure_MPa=moment*height/(2*gross_i),
                pivot_two_ligament_nominal_MPa=moment*height/(2*net_i),
                gross_arm_tip_deflection_mm=[P*length**3/(3*E*gross_i) for E in moduli],
                equal_V_normals_without_side_N=[P/(2*c)]*2))
        stations[g] = dict(axis_x_mm=cx,axis_y_mm=cy,axis_z_mm=cz,
            equivalent_tangent_radius_mm=rad,apex_z_mm=apex,
            groove_offset_mm=(lands[0][2]-lands[1][2])*c/(2*s),
            V_included_deg=180.-2*math.degrees(math.atan2(s,c)),
            V_bearing_length_mm=sbox.ylen,land_normal_xz=[list(l[:2]) for l in lands],
            clamp_minus_support_xy_mm=[x-cx,y-cy],
            arm_L_b_h_mm=[length,width,height],pivot_bore_mm=pivot,
            remaining_web_per_side_mm=(width-pivot)/2,
            pad_diameter_mm=shoe.xlen,gross_I_mm4=gross_i,net_I_mm4=net_i,
            gross_tip_stiffness_N_per_mm=[3*E*gross_i/length**3 for E in moduli],
            clamp_cases=load_cases)

    near,far = stations["Near"],stations["Far"]
    y0,y1 = near["axis_y_mm"],far["axis_y_mm"]
    distance = y1-y0
    if distance<=0:
        raise ValueError("Unexpected support ordering")
    def interpolate(q,key):
        return near[key]*(1-q)+far[key]*q

    # Axial thrust reactions are shown as a coaxial pair, not as shear in
    # the V blocks. Side screws push in +X and the two jacks react in +Z.
    rods = {}
    for key,axial,direction in (("axial_stop",True,1),("axial_clamp",True,-1),
                                ("master_clock_clamp",False,1),("follow_clock_clamp",False,1)):
        a = key+"_"
        shaft = box(a+("stem" if axial else "screw"))
        pad = box(a+("button" if axial else "shoe"))
        post = box(a+"post")
        x,y,z = mid(shaft)
        d = shaft.xlen if axial else shaft.ylen
        dp = pad.xlen if axial else pad.ylen
        # Only the exposed shaft is represented for axial compression.
        # The actual threaded support, post flexure and foot joint are separate.
        if axial:
            free = pad.ymin-post.ymax if direction>0 else post.ymin-pad.ymax
            b,h = post.xlen,post.ylen
        else:
            free = pad.xmin-post.xmax
            b,h = post.ylen,post.xlen
        postL = z-post.zmin
        if min(postL,free,d,dp)<=0:
            raise ValueError("Check screw and post geometry")
        I = b*h**3/12
        A = math.pi*d*d/4
        cases = []
        for F in (axial_loads if axial else side_loads):
            cases.append(dict(force_N=F,shaft_gross_compression_MPa=F/A,
                pad_full_area_average_MPa=4*F/(math.pi*dp*dp),
                shaft_shortening_mm=[F*free/(A*E) for E in moduli],
                post_base_moment_Nmm=F*postL,
                post_gross_flexure_MPa=F*postL*h/(2*I),
                post_tip_deflection_mm=[F*postL**3/(3*E*I) for E in moduli]))
        rods[key] = dict(axis_point_mm=[x,y,z],axis="Y" if axial else "X",
            force_sign_on_part=direction,shaft_diameter_mm=d,pad_diameter_mm=dp,
            exposed_length_mm=free,post_L_b_h_mm=[postL,b,h],cases=cases)

    # A mean rigid tube axis is used for moment equilibrium about Y.
    # Each local side force and its nearby jack are assumed to cancel roll
    # as a pair. This load split is one assumption, not a unique solution.
    links = {}
    for side in ("master","follow"):
        _,ys,zs = rods[side+"_clock_clamp"]["axis_point_mm"]
        rest = box(side+"_rest_button")
        xr,yr,_ = mid(rest)
        qs,qr = (ys-y0)/distance,(yr-y0)/distance
        dz = interpolate(qs,"axis_z_mm")-zs
        dx = interpolate(qr,"axis_x_mm")-xr
        if dx<=0:
            raise ValueError("Unexpected clock support position")
        links[side] = dict(jack_center_xy_mm=[xr,yr],jack_diameter_mm=rest.xlen,
            side_Y_fraction=qs,jack_Y_fraction=qr,
            roll_lever_Z_mm=dz,roll_lever_X_mm=dx,jack_to_side_ratio=dz/dx)
    combos = []
    for P in top_loads:
        for H in side_loads:
            rx,rz = [0.,0.],[P,P]
            jacks = {}
            for side,lk in links.items():
                q1,q2 = lk["side_Y_fraction"],lk["jack_Y_fraction"]
                J = H*lk["jack_to_side_ratio"]
                jacks[side] = J
                for i in (0,1):
                    rx[i] -= H*(q1 if i else 1-q1)
                    rz[i] -= J*(q2 if i else 1-q2)
            normals,threshold = {},{}
            for i,g in enumerate(("Near","Far")):
                s,c = stations[g]["land_normal_xz"][0]
                normals[g] = [(rz[i]/c+rx[i]/s)/2,(rz[i]/c-rx[i]/s)/2]
                threshold[g] = P-rz[i]+abs(rx[i])*c/s
            combos.append(dict(P_each_N=P,H_each_N=H,side_jacks_N=jacks,
                V_resultant_XZ_N=[[rx[i],rz[i]] for i in (0,1)],
                V_normal_minusX_plusX_N=normals,
                incipient_lift_P_each_N=max(threshold.values()),
                negative_or_zero_reaction=any(v<=0 for v in
                    [*normals["Near"],*normals["Far"],*jacks.values()])))
    a,b = (rods[k]["axis_point_mm"] for k in ("axial_stop","axial_clamp"))
    return rounded(dict(
        release=False,measured_test=False,
        scope="Parametric static sensitivity only, no validated settings or allowable forces.",
        E_MPa_in_result_order=moduli,
        cases_N=dict(top_per_station=top_loads,clock_per_side=side_loads,
                     axial_opposed_pair= axial_loads),
        V_span_mm=distance,stations=stations,rods=rods,
        axial_pair_XZ_offset_mm=[b[0]-a[0],b[2]-a[2]],
        assumed_clock_load_path=links,combined_scenarios=combos,
        cases_with_nonpositive_contact=sum(row["negative_or_zero_reaction"] for row in combos),
        formulas=["I=b*h^3/12, M=F*L, stress=M*h/(2*I), tip=F*L^3/(3*E*I).",
            "P acts down, H along +X. Jack J=H*dz/dx, reactions use Y lever arms.",
            "Each V has normals (+s,c),(-s,c) in XZ; N_left/right=(Rz/c +/- Rx/s)/2.",
            "Nonpositive unilateral reaction means this assumed contact set cannot maintain positive preload."],
        limits=["All forces and E are hypothetical screening inputs. No gravity, friction, welding loads, thermal distortion or dynamics.",
            "Gross fixed-end beam estimates ignore compliance at the actuator, post, fasteners and base. Pivot net stress excludes local stress concentration.",
            "Shaft section uses the modeled gross diameter, not thread root. Bearing averages are not Hertz pressure or a tube crush limit.",
            "Thin pivot webs, tip contact, offsets, preload distribution and possible V lift require review. No strength or safety factor is established.",
            "Requires actual tube wall, material, weld sequence, contact locations, actuator ratings, measured clamp loads, joint and base stiffness, trials."]))
