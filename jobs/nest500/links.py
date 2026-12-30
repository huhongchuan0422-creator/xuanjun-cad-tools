"""EDM reference layout, mm. Join exteriors with two parallel rails per link."""
import math
from collections import Counter
from itertools import combinations

import numpy as np
import shapely as sh
from shapely.geometry import LineString, Polygon


def _probes(poly, width):
    # Sample straight faces near their ends and in the interior. A nearest
    # vertex-to-vertex bridge alone often creates a pointed or split seam.
    xy = np.asarray(poly.exterior.coords)[:, :2]
    a, delta = xy[:-1], np.diff(xy, axis=0)
    length = np.linalg.norm(delta, axis=1)
    keep = length > width
    mid = a + delta / 2
    s, d = a[keep], delta[keep]
    inset = np.minimum(.44, .8 * width / length[keep])[:, None] * d
    return sh.points(np.vstack((mid, s + inset, s + d - inset,
                                s + .25*d, s + .75*d)))


def _options(a, b, pa, pb):
    # Shortest line from each face probe to the other exterior. Searching
    # both ways also finds paths where only one face is short.
    lines = np.concatenate(([sh.shortest_line(a, b)],
                            sh.shortest_line(pa, b), sh.shortest_line(a, pb)))
    lengths = sh.length(lines)
    seen = set()
    for i in np.argsort(lengths, kind="stable"):
        v, w = np.asarray(lines[i].coords)[:, :2]
        token = tuple(np.round(np.r_[v, w], 7))
        if token not in seen:
            seen.add(token)
            yield v, w, float(lengths[i])


def _try_link(a, b, source, target, v, w, span, width, index, bridges, reasons):
    unit = (w - v) / span
    normal = np.array([-unit[1], unit[0]]) * width / 2
    # Each end cap must lie wholly inside its parent, so its transverse
    # closing edge vanishes on union. Never bridge across an unrelated part.
    caps = []
    for piece, pt, direction in ((a, v, -unit), (b, w, unit)):
        for scale in (.75, 1.5, 3., 6., 12.):
            p = pt + direction * width * scale
            cap = LineString([p - normal, p + normal])
            if piece.contains_properly(cap):
                caps.append(p)
                break
        else:
            reasons["cap_outside_parent"] += 1
            return
    p, q = caps
    band = Polygon([p-normal, q-normal, q+normal, p+normal])
    if any(i not in (source, target) for i in index.query(band, predicate="intersects")):
        reasons["third_part"] += 1
        return
    if any(band.intersects(other) for other in bridges):
        reasons["previous_link"] += 1
        return
    rails = []
    for side in (-normal, normal):
        line = LineString([p + side, q + side]).difference(a).difference(b)
        if line.geom_type != "LineString" or line.length < 1e-6:
            reasons["split_rail"] += 1
            return
        ends = np.asarray(line.coords)[[0, -1]]
        if (a.boundary.distance(sh.Point(ends[0])) > 1e-6 or
                b.boundary.distance(sh.Point(ends[1])) > 1e-6):
            reasons["bad_terminal"] += 1
            return
        rails.append(ends.tolist())
    joint = a.union(band).union(b)
    if joint.geom_type != "Polygon" or joint.interiors or not joint.is_valid:
        reasons["invalid_union"] += 1
        return
    if joint.difference(a).difference(b).area < 1e-7:
        reasons["empty_link"] += 1
        return
    return band, rails


def connect(shapes, gap=.2):
    """Use sheet coordinates. Return one closed Polygon and a JSON-safe report.

    gap is the connecting strip width, independent of placement clearance.
    Source holes are deliberately removed. Failure does not emit a partial path.
    """
    width = float(gap)
    if not shapes or not math.isfinite(width) or width <= 0:
        raise ValueError("A nonempty sheet and positive bridge width are required")
    ids = list(shapes)
    parts = []
    for name in ids:
        part = Polygon(shapes[name].exterior)
        if not part.is_valid or part.area <= 0:
            raise ValueError(f"Invalid exterior {name}")
        parts.append(part)
    n = len(parts)
    index = sh.STRtree(parts)
    probes = [_probes(part, width) for part in parts]
    pairs = sorted((parts[i].distance(parts[j]), i, j)
                   for i, j in combinations(range(n), 2))
    if pairs and pairs[0][0] < 1e-7:
        _, i, j = pairs[0]
        raise ValueError(f"Touching or overlapping exteriors {ids[i]} and {ids[j]}")
    parent = list(range(n))
    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    bridges, links, reasons = [], [], Counter()
    # A tree avoids loops enclosing unwanted scrap pockets. Try close
    # neighbours first, then expand the span for occluded/oblique pairs.
    for factor in (1.0, math.inf):
        for length, i, j in pairs:
            if root(i) == root(j):
                continue
            a, b = parts[i], parts[j]
            for v, w, span in _options(a, b, probes[i], probes[j]):
                if span > factor * (length + width * 2):
                    break
                result = _try_link(a, b, i, j, v, w, span, width, index, bridges, reasons)
                if result is None:
                    continue
                band, rails = result
                bridges.append(band)
                links.append(dict(source=str(ids[i]), target=str(ids[j]),
                                  center_span_mm=span, rails=rails))
                parent[root(j)] = root(i)
                break
            if len(links) == n - 1:
                break
        if len(links) == n - 1:
            break
    if len(links) != n - 1:
        groups = {}
        for i, uid in enumerate(ids):
            groups.setdefault(root(i), []).append(str(uid))
        raise ValueError(f"Disconnected sheet: {list(groups.values())}, {dict(reasons)}")
    merged = sh.union_all(parts + bridges)
    if (merged.geom_type != "Polygon" or not merged.is_valid or merged.interiors
            or not merged.exterior.is_simple or not merged.exterior.is_ring):
        raise ValueError("Combined perimeter is not one simple closed exterior")
    lost = sum(p.difference(merged).area for p in parts)
    if lost > 1e-6:
        raise ValueError(f"Source material lost: {lost} mm2")
    # Check both rail endpoints and interior stations on the final boundary.
    # A single STRtree keeps this affordable on densely tessellated arcs.
    edge_points = np.asarray(merged.exterior.coords)
    edges = sh.linestrings(np.stack((edge_points[:-1], edge_points[1:]), axis=1))
    edge_tree = sh.STRtree(edges)
    for item in links:
        for pts in item["rails"]:
            on_rail = sh.points(np.linspace(pts[0], pts[1], 9))
            if sh.distance(on_rail, edges[edge_tree.nearest(on_rail)]).max() > 1e-6:
                raise ValueError(f"Missing rail: {item['source']} to {item['target']}")
    report = dict(source_count=n, link_count=len(links), width_mm=width,
                  minimum_part_gap_mm=pairs[0][0] if pairs else None,
                  added_area_mm2=merged.area-sum(p.area for p in parts),
                  lost_area_mm2=lost, links=links, closed=True,
                  release=False, scope="Geometry only. No kerf compensation or entry cut.")
    return merged, report
