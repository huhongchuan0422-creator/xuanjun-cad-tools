"""R29 reverse M8 fasteners. Independent dimensional reconciliation only."""
from math import pi, isclose


def _engagement(reach, stock, entry, exit_loss, male_tip, male_length):
    # Common axial coordinates measured from the foot's tapped entrance.
    start = max(entry, reach - male_length)
    end = min(stock - exit_loss, reach - male_tip)
    return max(0., end - start)


def run(read):
    pitch, length, packing = 1.25, 25., 3.
    base_thickness, pocket_depth, head_height = 24., 11.5, 8.
    floor = base_thickness - pocket_depth
    grip = floor + packing
    reach = length - grip
    results = {}
    for tag, expected, face_z, foot_end in [('seat', 8, 0., 14.), ('tube', 20, 24., 15.)]:
        source = read(tag + '-access29')
        stock = foot_end - packing
        check = dict(underside_z=face_z-base_thickness, threaded_stroke_mm=reach,
                     turns=reach/pitch, nominal_overlap_mm=min(stock, reach),
                     tapped_stock_mm=stock, tip_to_foot_end_mm=stock-reach,
                     counterbore_floor_mm=floor, head_recess_mm=pocket_depth-head_height)
        rows, names, holes = [], set(), set()
        for bolt in source['checks']:
            errors = [k for k,v in check.items() if bolt.get(k) is None or
                      not isclose(bolt[k], v, rel_tol=0., abs_tol=1.e-6)]
            if not bolt['converted'] or bolt.get('obstacles') != []:
                errors.append('incomplete_conversion')
            uv = tuple(bolt['uv'])
            if bolt['name'] in names or uv in holes:
                errors.append('duplicate')
            names.add(bolt['name'])
            holes.add(uv)
            rows.append(dict(name=bolt['name'], foot=bolt['foot'], xy_mm=uv,
                             archived_tip_margin_mm=bolt.get('tip_to_foot_end_mm'),
                             differences=errors))
        scenarios = []
        # No actual screw drawing, tolerance, or chamfer depth was supplied.
        # Sweep independent illustrative dimensions, never a pass threshold.
        for delta in (-.5, 0., .5):
            for loss in (0., .5, 1.):
                for threaded in (length, 8.):
                    penetration = reach + delta
                    full = _engagement(penetration, stock, loss, loss, loss, threaded)
                    scenarios.append(dict(reach_delta_mm=delta,
                        loss_each_female_end_and_male_tip_mm=loss,
                        male_thread_zone_from_tip_mm=threaded,
                        axial_overlap_full_profile_mm=full,
                        pitch_equivalents=round(full/pitch, 5),
                        tip_to_foot_end_mm=stock-penetration,
                        shank_intrusion_beyond_entry_relief_mm=max(0., penetration-threaded-loss)))
        results[tag] = dict(expected=expected, observed=len(rows), bolts=rows,
            reconstructed_mm_except_turns=check,
            dimension_match=source['tag']==tag and source['converted']==len(rows)==expected
                and source['remaining']==0 and not any(row['differences'] for row in rows),
            sensitivity_only=scenarios)
    return dict(release=False, source='R29 access29.py and archived access29 reports',
        stations=results, geometry=dict(pitch_mm=pitch, underhead_length_mm=length,
            through_grip_mm=grip, head_radial_clearance_mm=(14.-13.)/2,
            shank_radial_clearance_mm=(9.-8.)/2,
            ideal_flat_bearing_area_mm2=round(pi*(13.**2-9.**2)/4, 6)),
        interpretation=[
            'Positive tip margin means below the nominal through-tapped foot exit, not blind-hole depth.',
            'Reach delta equals length delta minus floor and packing deltas. Signs include adjustment.',
            'Thread losses are axial, not radial. Pitch equivalents are not verified loaded turns.',
            'A short thread zone can leave the plain shank in the tapped bore and prevent seating.',
            'Nominal pitch cylinders only. No allowable load, clamp force or installation torque inferred.',
            'Verify actual screw length and thread runout, stock grade, fit, joint preload, support and tool access.'])
