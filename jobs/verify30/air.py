"""Compare R29 proxy cylinders with the archived AirTAC TACQ envelope study."""
from collections import Counter
from math import pi


def _compare(row):
    old = row["source"]
    result = dict(body=old["barrel"], output=old["ram"], candidate=row.get("candidate"),
                  direct_replacement_verified=False)
    if not result["candidate"]:
        result.update(status="specification_missing", reason=row["reason"])
        return result
    catalog = row["catalog"]
    bore, rod = old["bore_mm"], old["rod_mm"]
    alternative, trial_rod = row["bore_mm"], catalog["D"]
    stroke = old["design_stroke_mm"]
    excess = row["stroke_mm"] - stroke
    axis = next(i for i, x in enumerate(old["retract_axis"]) if x)
    low, high = row["trial_box_mm"]
    lengths = [round(b-a, 6) for a, b in zip(low, high)]
    bounds = row["original_body_with_mount_bounds_mm"]
    beyond = [[round(max(a-l, 0), 6), round(max(h-b, 0), 6)]
              for (a, b), l, h in zip(bounds, low, high)]
    hits = row["box_overlap_mm3"]
    obstacles = {k: v for k, v in hits.items() if isinstance(v, (float, int)) and v > 0}
    errors = {k: v for k, v in hits.items() if not isinstance(v, (float, int))}
    actions = ["Confirm OEM guide plate, coupling, port and fastener pattern",
               "Verify loaded stroke, moments, mechanical retention and pressure limits"]
    if excess > 0:
        actions.append("Limit excess stroke or recheck the complete motion with stops")
    elif excess < 0:
        actions.append("Insufficient travel")
    if any(max(side) > 0 for side in beyond):
        actions.append("New envelope extends beyond existing body bounds")
    if obstacles or errors:
        actions.append("Resolve envelope conflicts against actual OEM solids")
    if trial_rod != rod:
        actions.append("Confirm D and redesign rod interface if applicable")
    if abs(lengths[axis] - catalog["A"] - row["stroke_mm"]) > 1e-5:
        raise ValueError("Inconsistent archived envelope for " + old["barrel"])
    # Pressure is normalized, not a setting. A single piston face is pressurized.
    forces = {}
    for direction, old_d, new_d in (("extend", 0, 0), ("retract_if_D_is_rod", rod, trial_rod)):
        p = pi * (bore*bore - old_d*old_d) / 4
        q = pi * (alternative*alternative - new_d*new_d) / 4
        if min(p, q) <= 0:
            raise ValueError("Invalid area for " + old["barrel"])
        forces[direction] = dict(original_N_per_MPa=round(p, 4), candidate_N_per_MPa=round(q, 4),
                                 difference_N_per_MPa=round(q-p, 4), change_percent=round(100*(q/p-1), 3))
    result.update(status="engineering_review_required", required_stroke_mm=stroke,
                  candidate_stroke_mm=row["stroke_mm"], stroke_delta_mm=excess,
                  original_bore_mm=bore, candidate_bore_mm=alternative,
                  original_rod_mm=rod, candidate_D_mm=trial_rod,
                  mounting_table=catalog, nominal_front_mm=row["front_assumption_mm"],
                  axis=old["retract_axis"], envelope_xyz_mm=lengths,
                  extension_beyond_original_min_max_xyz_mm=beyond,
                  envelope_intersections_mm3=obstacles, unresolved_booleans=errors,
                  proxy_clamp_direction="retract" if old.get("lift_by_extension") else "extend",
                  ideal_single_piston=forces, actions=actions)
    return result


def run(read):
    stations = {}
    sources = set()
    for tag in ("part", "seat", "staged", "tube"):
        report = read(tag + "-airtac24")
        if report["tag"] != tag or report["manufacturer"] != "AirTAC":
            raise ValueError("Unexpected archive for " + tag)
        sources.add(report["source"])
        rows = [_compare(r) for r in report["cylinders"]]
        if not rows or len({r["body"] for r in rows}) != len(rows):
            raise ValueError("Empty or duplicate cylinder set for " + tag)
        stations[tag] = rows
    rows = [r for group in stations.values() for r in group]
    return dict(release=False, sources=sorted(sources), stations=stations,
                count=len(rows), candidate_counts=dict(Counter(r["candidate"] for r in rows if r["candidate"])),
                unspecified=sum(not r["candidate"] for r in rows),
                excess_stroke=sum(r.get("stroke_delta_mm", 0) > 0 for r in rows),
                envelope_conflicts=sum(bool(r.get("envelope_intersections_mm3")) for r in rows),
                unresolved_boolean_count=sum(len(r.get("unresolved_booleans", {})) for r in rows),
                verified_direct_replacements=sum(r["direct_replacement_verified"] for r in rows),
                limits=["Archive-only comparison. Table D as rod diameter is provisional.",
                        "Box overlaps are not proven solid collisions. Includes no hoses, guide extension or workpiece.",
                        "Ideal force per MPa excludes friction, opposing pressure and linkage. No applied loads were measured.",
                        "Zero pressure gives zero pneumatic holding force in this model. Retention needs independent verification."])
