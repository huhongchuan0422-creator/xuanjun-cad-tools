"""Part 2 closed-position, unit-load estimates. No material or load is specified."""
from math import pi, hypot, isfinite


def run(solids):
    """Return JSON data. Each case has ONE opposed +/-Y load pair of 100 N.

    Dimensions are measured on the current solid set, never inferred from the
    station's suggested starting location. Gross sections approximate the links.
    No strength, fatigue, stiffness or production acceptance is implied.
    """
    f = 100.0
    eref = 200000.0  # Normalization only. No material assignment.
    result = {}
    def rnd(x):
        if not isfinite(x):
            raise ValueError("non-finite part load estimate")
        return round(float(x), 8)

    def mid(b, axis):
        return (getattr(b,axis+'max') + getattr(b,axis+'min')) / 2.

    def area(d):
        return pi*d*d/4.

    def pin(d, load, span, cheek_t, link_t):
        # Round X pin. Equal reactions at cheek centroids; point load at
        # centre of pin is a simple bending screen, not a bearing solution.
        q = abs(load)
        return dict(diameter_mm=rnd(d), reaction_on_slide_y_N=rnd(load),
                    amplification=rnd(q/f), double_shear_MPa=rnd(q/(2*area(d))),
                    bearing_in_one_cheek_MPa=rnd(q/(2*cheek_t*d)),
                    bearing_in_link_MPa=rnd(q/(link_t*d)),
                    ideal_pin_bend_MPa=rnd((q*span/4.)/(pi*d**3/32.)))

    for key in ('A1','A2','A3','S4'):
        def bb(name):
            return solids[key+'_'+name].BoundingBox()
        arm,link,left,right = map(bb,('BRIDGE','SLIDE','LEFT','RIGHT'))
        h,k,j,p = map(bb,('HINGE','LOCKPIN','JAW','PAD'))
        z,zh,zk = [mid(b,'z') for b in (j,h,k)]
        ypin = mid(h,'y')
        spacing,overhang = zh-zk,zk-z
        if spacing<=0 or overhang<=0 or abs(ypin-mid(k,'y'))>1e-3:
            raise ValueError(key+" requires a revised two-pin free body")
        # Workpiece reaction -f on jaw. About hinge: R_lock*s=f*(s+a).
        rlock = f*(spacing+overhang)/spacing
        rhinge = f-rlock
        span = mid(right,'x')-mid(left,'x')
        tc,tl = min(left.xlen,right.xlen),link.xlen
        def shank(name):
            # Read the long concentric bearing surface, never the screw head.
            from OCP.BRepAdaptor import BRepAdaptor_Surface
            values=[2*BRepAdaptor_Surface(face.wrapped).Cylinder().Radius()
                    for face in solids[key+'_'+name].Faces()
                    if face.geomType()=='CYLINDER' and face.BoundingBox().xmin<=left.xmin+.001
                    and face.BoundingBox().xmax>=right.xmax-.001]
            assert len(values)==1 and abs(values[0]-10.)<.001
            return values[0]
        dh,dk=shank('HINGE'),shank('LOCKPIN')
        pins = {'hinge':pin(dh,rhinge,span,tc,tl),
                'lock':pin(dk,rlock,span,tc,tl)}
        hole_web = spacing-(dh+dk)*.5
        # Nominal bridge root is at its mounting foot, not the pin.
        L = arm.ymax-ypin
        eccentricity = mid(arm,'z')-z
        if L<=0 or eccentricity<=0:
            raise ValueError(key+" unexpected arm geometry")
        ib = arm.xlen*arm.zlen**3/12.
        il = link.xlen*link.ylen**3/12.
        moment = f*eccentricity
        bending = moment*arm.zlen/(2*ib)
        axial = f/(arm.xlen*arm.zlen)
        # Castigliano: constant eccentric moment in top beam. An overhang a
        # and the linear diagram across pin spacing s give int(M/F)^2 dz
        # = a^3/3 + a^2*s/3. No substitution of the entire plate as a beam.
        motions = {
            'bridge_bending': f*eccentricity**2*L/(eref*ib),
            'bridge_axial': f*L/(eref*arm.xlen*arm.zlen),
            'slide_bending': f*overhang**2*(overhang+spacing)/(3*eref*il)}
        for part in ('POST','BUSH','PAD'):
            b=bb(part)
            # These three solids are constant-section along Y.
            gross = solids[key+'_'+part].Volume()/b.ylen
            motions[part.lower()+'_axial'] = f*b.ylen/(eref*gross)
        d = min(j.xlen,j.zlen,p.xlen,p.zlen)
        pressure = f/area(d)
        offset = hypot(mid(p,'x')-mid(j,'x'),mid(p,'z')-z)
        # External equivalent increments in a rigid four-fastener layout.
        # Negative result denotes compression demand at the mounting face,
        # not a threaded fastener carrying compression or negative preload.
        row_z=[mid(bb('ARM_BOLT_'+str(i)),'z') for i in range(4)]
        zbar=sum(row_z)/len(row_z)
        zz=sum((v-zbar)**2 for v in row_z)
        bolt=[f/4+f*(z-zbar)*(v-zbar)/zz for v in row_z]
        stem=bb('CLAMP_BODY')
        nut=bb('NUT')
        # derive lead OD from modeled sleeve bore, nominal diameter only
        od=min(nut.xlen,nut.zlen)
        bore_area=area(od)-solids[key+'_NUT'].Volume()/nut.ylen
        if bore_area<=0 or stem.ymin>=nut.ymin or j.ymin<=nut.ymax:
            raise ValueError(key+" check nut engagement or pressure-screw geometry")
        total=sum(motions.values())
        result[key]={
            'jaw_xyz_mm':[rnd(mid(j,'x')),rnd(j.ymax),rnd(z)],
            'pad_y_mm':rnd(p.ymin),'opposed_axis_offset_mm':rnd(offset),
            'jaw_to_pad_gap_mm':rnd(p.ymin-j.ymax),
            'contact_diameter_mm':rnd(d),'nominal_full_face_mean_MPa':rnd(pressure),
            'screw_nominal_diameter_mm':rnd((4*bore_area/pi)**.5),
            'screw_gross_compression_MPa':rnd(f/bore_area),
            'screw_projection_after_nut_mm':rnd(j.ymin-nut.ymax),
            'lever_to_hinge_mm':rnd(zh-z),'pin_pitch_mm':rnd(spacing),
            'cheek_centres_mm':rnd(span),'one_cheek_thickness_mm':rnd(tc),
            'hole_edge_ligament_mm':rnd(hole_web),'pins':pins,
            'bridge_span_to_pin_mm':rnd(L),'bridge_eccentricity_mm':rnd(eccentricity),
            'bridge_width_depth_mm':[rnd(arm.xlen),rnd(arm.zlen)],
            'bridge_Ix_mm4':rnd(ib),'bridge_root_moment_Nmm':rnd(moment),
            'bridge_root_peak_gross_normal_MPa':rnd(axial+bending),
            'slide_gross_Ix_mm4':rnd(il),
            'slide_peak_gross_bend_MPa':rnd(f*overhang*link.ylen/(2*il)),
            'foot_bolt_row_spacing_mm':rnd(max(row_z)-min(row_z)),
            'mounting_force_equivalents_N':[rnd(x) for x in bolt],
            'jaw_opening_terms_mm':{n:rnd(v) for n,v in motions.items()},
            'estimated_pair_opening_mm':rnd(total),
            'estimated_pair_stiffness_N_per_mm':rnd(f/total)}
    return dict(
        label='Part 2 | closed position | per-station influence only',
        release=False, verified_for_production=False, stations=result,
        reference_force_per_pair_N=f, reference_modulus_MPa=eref,
        largest_opening_station=max(result,key=lambda x:result[x]['estimated_pair_opening_mm']),
        peak_lock_reaction_station=max(result,key=lambda x:result[x]['pins']['lock']['amplification']),
        load_path='Work to jaw (-Y), screw, nut, locked slide, cheeks, bridge, arm foot, base, post, pad (+Y).',
        model=['Independent paired force per station. External reactions at B1/B2/C1 are unspecified.',
               'Scale stress and reactions by F/100. Scale opening by (F/100)*(200000/E) for common E in MPa.',
               'Lock reaction F*(s+a)/s, hinge F-Rlock. Pin shear Q/(2A), central point-load M=Q*span/4.',
               'Bridge sigma=F/A+Fe/W; opening Fe^2 L/(EI)+FL/(EA). Slide opening Fa^2(a+s)/(3EI).',
               'Pad pressure F/(pi*d^2/4) assumes full circular contact. Local edge pressure can be higher.',
               'Foot force equivalents assume rigid symmetric bolt group; negative means interface compression.'],
        limitations=['100 N and 200000 MPa are numerical normalizations, not recommended settings or material data.',
            'No load sharing, torque, thread-root or nut capacity, weld stress, clearances or lock retention verified.',
            'Rigid mounting plane. Plate, bolts, hinge, cheek, screw, contact, workpiece and joint compliance omitted.',
            'Verify pin-hole ligament and wear, local sheet indentation, thin-web stability, pry action and fatigue.',
            'No process forces, acceleration, thermal distortion, tolerances, proof test or safety factor supplied.'])
