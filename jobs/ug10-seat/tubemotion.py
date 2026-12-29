"""R08 cross-tube fixture, discrete geometry screen only (XYZ, mm, degrees)."""
import json
import math
from pathlib import Path

import cadquery as cq
import fcl
import numpy as np


def run(solids, pv, pt, out, mesh):
    """Screen an assumed reversible cycle. No individual-part loading claim."""
    target = Path(out) / "tube-motion.json"
    arms = ("Near", "Far")
    screws = ("axial", "master", "follow")
    lift, turn, retract = 10., 90., 12.
    wp = "assembled_product"
    groups = {}
    mates = {}
    pivots = {}
    reserves = {}
    parts = dict(solids)
    # The CAD spindle ends at the top of the gland in the clamped state.
    # Retain its lower cylinder as a conservative envelope through the lift,
    # instead of treating the newly exposed length as empty space.
    for g in arms:
        a = "Tube_" + g + "_clamp_"
        groups[g] = [a + k for k in
                     ("arm", "cap", "cap_bolt", "spindle", "shoe", "adjuster", "lock",
                      "plunger","jacket","endcap","lower_nut")]
        groups[g].extend(n for n in solids if n.startswith((a+"pack_",a+"washer_")))
        box = solids[a + "spindle"].BoundingBox()
        x, y = (box.xmin + box.xmax)/2, (box.ymin + box.ymax)/2
        pivots[g] = np.array([x, y, 0.])
        parts[a + "stroke_envelope"] = cq.Solid.makeCylinder(
            max(box.xlen, box.ylen)/2, lift, (x, y, box.zmin))
        mates[a + "spindle"] = a + "gland"
    for g in screws:
        axial = g == "axial"
        a = "Tube_" + g + ("_clamp_" if axial else "_clock_clamp_")
        stem, pad, nut = (("stem", "button", "nut") if axial
                          else ("screw", "shoe", "lock"))
        groups[g] = [a + k for k in (stem, pad, "knob")]
        mates[a + stem] = a + nut
        b, c = solids[a + pad].BoundingBox(), solids[a + "post"].BoundingBox()
        reserves[g] = (c.ymin-b.ymax if axial else b.xmin-c.xmax) - retract
    if not pivots["Near"][1] < pivots["Far"][1]:
        raise ValueError("Tube station axes do not match the inward swing")
    diagonal=("Near_diag","Far_diag")
    for g in diagonal:
        groups[g]=["Tube_"+g+"_"+suffix for suffix in ("tip","rod","plunger","jacket","endcap")]
        groups[g].extend(n for n in solids if n.startswith(("Tube_"+g+"_pack_","Tube_"+g+"_washer_")))
        reserves[g]=66-42-22
        mates["Tube_"+g+"_rod"]="Tube_"+g+"_housing"
    name_group = {n:g for g,ns in groups.items() for n in ns}
    missing = sorted(set(name_group).union(mates.values()) - set(solids))
    if missing:
        raise ValueError("Missing tube components: " + repr(missing))

    # Broad phase uses exact solid AABBs; narrow phase uses the original
    # product triangles and a single tessellation per CadQuery part.
    names = list(parts) + [wp]
    name_group[wp] = wp
    models, boxes, objects = {}, [], {}
    for name in names:
        if name == wp:
            model = mesh(pv, pt)
            boxes.append([np.min(pv,axis=0),np.max(pv,axis=0)])
        else:
            s = parts[name]
            verts, faces = s.tessellate(.04,.1)
            model = mesh(np.asarray([v.toTuple() for v in verts]),np.asarray(faces))
            b = s.BoundingBox()
            boxes.append([[b.xmin,b.ymin,b.zmin],[b.xmax,b.ymax,b.zmax]])
        models[name] = model
        objects[name] = fcl.CollisionObject(model)
    boxes = np.array(boxes, dtype=float)
    lo, hi = boxes[:,0].copy(), boxes[:,1].copy()
    centers, radii = (lo+hi)/2, (hi-lo)/2
    groups[wp] = [wp]
    indices = {g:np.array([names.index(n) for n in ns]) for g,ns in groups.items()}
    group_of = [name_group.get(n, "fixed") for n in names]
    ident = np.eye(3)

    def move(g, rot, pos):
        ix = indices[g]
        m = centers[ix] @ rot.T + pos
        r = radii[ix] @ np.abs(rot.T)
        lo[ix], hi[ix] = m-r, m+r
        tf = fcl.Transform(rot, pos)
        for name in groups[g]:
            objects[name] = fcl.CollisionObject(models[name],tf)

    diag_stroke=0.
    def follower(g,R,translation,direction,stroke):
        # Rod/arm rises first. The seated nose follows after the captive lip
        # takes up 0.4 mm. The full pack is inside the moving jacket bore.
        lag=min(stroke,.4)
        move(g,R,translation)
        for key in ("plunger","tip" if g in diagonal else "shoe"):
            name="Tube_"+g+("_" if g in diagonal else "_clamp_")+key
            i=names.index(name)
            d=translation-lag*direction
            loc=centers[i]@R.T+d;rad=radii[i]@np.abs(R.T)
            lo[i]=loc-rad;hi[i]=loc+rad
            objects[name]=fcl.CollisionObject(models[name],fcl.Transform(R,d))
    def set_pose(z, a, d, height):
        for g in diagonal:
            direction=np.array([math.cos(math.radians(47)),0.,math.sin(math.radians(47))])
            follower(g,ident,diag_stroke*direction,direction,diag_stroke)
        for g, deg in (("Near", a), ("Far", -a)):
            t = math.radians(deg)
            c, s = math.cos(t), math.sin(t)
            R = np.array([[c,-s,0.],[s,c,0.],[0.,0.,1.]])
            follower(g,R,pivots[g]-R@pivots[g]+[0.,0.,z],np.array([0.,0.,1.]),z)
        move("axial",ident,np.array([0.,d,0.]))
        for g in ("master","follow"):
            move(g,ident,np.array([-d,0.,0.]))
        move(wp,ident,np.array([0.,0.,height]))

    def pairs_for(active):
        pairs = []
        for i,n in enumerate(names):
            for j in range(i+1,len(names)):
                m = names[j]
                if group_of[i]==group_of[j]: continue
                if group_of[i] not in active and group_of[j] not in active:continue
                # Same spindle's artificial extension occupies its own volume.
                if n.endswith("_stroke_envelope") and m==n.removesuffix("stroke_envelope")+"spindle":continue
                if m.endswith("_stroke_envelope") and n==m.removesuffix("stroke_envelope")+"spindle":continue
                pairs.append((i,j))
        return np.asarray(pairs,dtype=int).T

    # The nominal screw/nut pitch cylinders coincide by design and triangle
    # phases can produce spurious FCL intersections. Verify their physical
    # overlap by OCC at every distinct translation. Shafts are axisymmetric.
    common = {}
    def check_mates(z,d):
        for k,m in mates.items():
            if k.endswith("_diag_rod"):
                shift=(diag_stroke*math.cos(math.radians(47)),0.,diag_stroke*math.sin(math.radians(47)))
            elif k.endswith("_spindle"):
                shift = (0.,0.,z)
            elif k.endswith("_stem"):
                shift = (0.,d,0.)
            else:
                shift = (-d,0.,0.)
            key = k, shift
            if key not in common:
                solid = solids[k].translate(shift) if any(shift) else solids[k]
                common[key] = float(solid.intersect(solids[m]).Volume())

    phases = {}
    hits = []
    def stage(label,active,steps,pose):
        nonlocal diag_stroke
        ii,jj = pairs_for(active)
        closest = {}
        checked = 0
        report = dict(samples=len(steps), parameter=[float(steps[0]),float(steps[-1])],
                      active=list(active),minimum_mm=closest,contacts=[])
        phases[label] = report
        for step in steps:
            if label=="unload_diagonal_mm":diag_stroke=float(step)
            z,a,d,h = pose(float(step))
            set_pose(z,a,d,h)
            check_mates(z,d)
            # Sort by the AABB lower bound to prune distance calls, but
            # always process every potentially colliding pair (bound = 0).
            diff = np.maximum(0.,np.maximum(lo[ii]-hi[jj],lo[jj]-hi[ii]))
            lower = np.linalg.norm(diff,axis=1)
            for ix in np.argsort(lower):
                i,j = int(ii[ix]),int(jj[ix])
                n,m = names[i],names[j]
                if mates.get(n)==m or mates.get(m)==n:continue
                if ((n.endswith("_stroke_envelope") and m==n.removesuffix("stroke_envelope")+"gland")
                    or (m.endswith("_stroke_envelope") and n==m.removesuffix("stroke_envelope")+"gland")):continue
                cat = "product" if wp in (n,m) else "fixture"
                if lower[ix]>1.e-7 and lower[ix]>=closest.get(cat,{}).get("value",math.inf):
                    continue
                ob1, ob2 = objects[n], objects[m]
                checked += 1
                clash = lower[ix]<1.e-7 and fcl.collide(
                    ob1,ob2,fcl.CollisionRequest(),fcl.CollisionResult())>0
                if clash:
                    val = 0.
                    report["contacts"].append([float(step),n,m])
                    hits.append([label,float(step),n,m])
                else:
                    val = float(fcl.distance(ob1,ob2,fcl.DistanceRequest(),fcl.DistanceResult()))
                    if val<0 or not math.isfinite(val):
                        raise RuntimeError("Undefined FCL distance for "+n+" / "+m)
                if val<closest.get(cat,{}).get("value",math.inf):
                    closest[cat] = dict(value=val,step=float(step),pair=[n,m])
        for item in closest.values():item["value"] = round(item["value"],6)
        report["narrow_pairs"] = checked
        report["sample_contacts"] = len(report["contacts"])

    def stroke(n):
        return [0.,.05,.1,.25,.5]+list(range(1,int(n)+1))

    stage("closed",list(groups),[0],lambda s:(0.,0.,0.,0.))
    stage("release_screws_mm",screws,stroke(retract),lambda s:(0.,0.,s,0.))
    stage("unload_diagonal_mm",diagonal,stroke(22),lambda s:(0.,0.,retract,0.))
    stage("raise_clamps_mm",arms,stroke(lift),lambda s:(s,0.,retract,0.))
    stage("swing_inward_deg",arms,list(range(91)),lambda s:(lift,s,retract,0.))
    # Check the entire opened machine at the first extraction sample.
    # The terminal gap is a review target, not a specified safety allowance.
    set_pose(lift,turn,retract,0.)
    height = max(1,math.ceil(float(hi[:-1,2].max()-lo[-1,2])+25.))
    stage("remove_vertical_mm",[wp],stroke(height),lambda s:(lift,turn,retract,s))
    bad_mates = [[k,list(shift),v] for (k,shift),v in common.items() if v>.001]
    result = {
        "status":"review_interference" if hits or bad_mates or min(reserves.values())<=0
                 else "no_intersection_at_sampled_poses",
        "release":False,
        "units":"mm, deg",
        "order":list(phases),"phases":phases,
        "clamped_fixture_solid_count":len(solids),
        "moving_solids":groups,
        "assumed_motion":{"pivot_xy":{g:p[:2].tolist() for g,p in pivots.items()},
          "arm_lift":lift,"near_far_deg":[turn,-turn],"axial_plus_y":retract,
          "clock_minus_x":retract,"fixed_low_y_stop":True,"product_plus_z":height,
          "final_vertical_gap_mm":round(float(lo[-1,2]-hi[:-1,2].max()),5)},
        "nominal_mates":mates,"occ_mate_checks":len(common),
        "max_mate_overlap_mm3":round(max(common.values()),8),
        "mate_intrusions_above_0_001_mm3":bad_mates,
        "button_to_post_travel_remaining_mm":reserves,
        "contact_pair_samples":len(hits),
        "assumptions":[
            "Closed CAD B-reps tessellated at 0.04 / 0.1. Product is the JT mesh.",
            "A cylinder continuing each raised spindle is included as an envelope.",
            "Screw pairs translate through nominal pitch bores. Nuts stay fixed.",
            "The workpiece is one rigid assembly. Loading and closing retrace the same static samples."
        ],
        "not_verified":[
            "Discrete samples only, not continuous sweep or a safety clearance certification.",
            "No actual actuator specification, attachment strength, thread rotation, locking or synchronization verified.",
            "No loose-part loading, weld distortion, torch, robot, gripper, hose or personnel envelope tested.",
            "No application-specific gap tolerance, UG10 editability or physical trial verified."
        ]
    }
    target.write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding="utf-8")
    print("TUBE MOTION",result["status"],len(hits),len(bad_mates),height,flush=True)
    return result
