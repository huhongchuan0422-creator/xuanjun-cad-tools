"""Compare closed positive numeric reference layers with selected EDM profiles."""
import math
from collections import defaultdict
from ezdxf.path import make_path
from shapely import affinity, hausdorff_distance
from shapely.geometry import LineString, Polygon
from shapely.ops import polygonize_full, unary_union


def _profiles(entities):
    lines, endpoints, skipped = [], [], []
    for entity in entities:
        if entity.dxftype() not in ('LINE', 'ARC', 'LWPOLYLINE', 'POLYLINE', 'SPLINE', 'ELLIPSE'):
            skipped.append(entity.dxf.handle)
            continue
        vs = [(p.x, p.y) for p in make_path(entity).flattening(.003, 8)]
        if len(vs) < 2:
            skipped.append(entity.dxf.handle)
            continue
        for i in (0, -1):
            node = next((a for a in endpoints if math.dist(vs[i], a) < .005), None)
            if node is None:
                endpoints.append(vs[i])
            else:
                vs[i] = node
        if len(set(vs)) >= 2:
            lines.append(LineString(vs))
    faces, cuts, dangling, invalid = polygonize_full([unary_union(lines)])
    shells = [Polygon(p.exterior) for p in faces.geoms if p.area > 1.e-4]
    outer = [p for p in shells if not any(q.area > p.area and q.covers(p) for q in shells)]
    return outer, dict(skipped=skipped, cuts=len(cuts.geoms), dangling=len(dangling.geoms),
                       invalid=len(invalid.geoms), inner=len(shells)-len(outer))


def _pose(p):
    center = p.centroid
    poly = affinity.translate(p, -center.x, -center.y)
    box = list(poly.minimum_rotated_rectangle.exterior.coords)
    sides = [(math.dist(a, b), math.degrees(math.atan2(b[1]-a[1], b[0]-a[0])))
             for a, b in zip(box, box[1:])]
    length, theta = max(sides)
    return poly, length, min(sides)[0], theta


def _fit(ref, part):
    target, length, width, theta = ref
    source, l, w, angle = part
    if max(abs(length-l), abs(width-w)) > .04:
        return None
    candidates = []
    for n in range(4):
        deg = (theta - angle + 90*n) % 360
        turned = affinity.rotate(source, deg, origin=(0, 0))
        delta = hausdorff_distance(target.exterior, turned.exterior, densify=.125)
        if delta > .02:
            continue
        mismatch = target.symmetric_difference(turned).area
        if mismatch <= .01 * max(source.length, target.length):
            candidates.append((delta, mismatch, deg))
    return min(candidates, default=None)


def run(doc, items, audit=None):
    details = {r['key']:r for r in audit or []}
    layers = defaultdict(list)
    for entity in doc.modelspace():
        layer = entity.dxf.layer
        if layer.isdecimal() and int(layer) > 0:
            layers[layer].append(entity)
    parts = {}
    for key, th, shape, circles, mirror, obs in items.values():
        if (key, mirror) in parts:
            continue
        if mirror:
            shape = affinity.scale(shape, -1, 1, origin='centroid')
        parts[key, mirror] = th, _pose(shape)
    rows, evidence = [], {}
    hits, unique = set(), set()
    for layer, entities in sorted(layers.items(), key=lambda t:int(t[0])):
        rings, diagnostics = _profiles(entities)
        evidence[layer] = dict(outlines=len(rings), **diagnostics)
        for i, ring in enumerate(rings):
            pose = _pose(ring)
            matches = []
            for (key, mirror), (th, candidate) in parts.items():
                fit = _fit(pose, candidate)
                if fit is None:
                    continue
                gap, area, angle = fit
                record = details.get(key, {})
                hits.add(key)
                matches.append(dict(key=key, mirrored_instance=mirror, projected_gauge_mm=th,
                                    grade=record.get('grade'), view=record.get('view'),
                                    rotation_deg=angle, boundary_error_mm=gap, xor_mm2=area))
            keys = sorted({m['key'] for m in matches})
            shared = any(ring.boundary.intersection(q.boundary).length > .01
                         for q in rings if q is not ring)
            isolated = not shared and not any(diagnostics[n] for n in ('cuts','dangling','invalid'))
            if len(keys)==1 and isolated:
                unique.add(keys[0])
            rows.append(dict(layer=layer, index=i, bounds_mm=ring.bounds, isolated=isolated,
                             candidate_keys=keys, candidates=matches))
    return dict(release=False, positive_numeric_layers=evidence, contours=len(rows),
                contours_with_match=sum(bool(r['candidates']) for r in rows),
                selected_profiles=len({k for k,m in parts}), matching_keys=sorted(hits),
                unique_isolated_keys=sorted(unique), unmatched_keys=sorted({k for k,m in parts}-hits),
                independently_verified_gauges=0, rows=rows,
                limits=['Only positive numeric layers. No inference from layer name or plate number.',
                        'Rotation and translation only, no scaling. Reflections only for assigned mirrored copies.',
                        '0.005 mm endpoint merge, 0.003 mm curve flattening, 0.02 mm sampled boundary screen.',
                        'Exterior agreement alone does not prove thickness, side, holes, grade or process tolerances.'])
