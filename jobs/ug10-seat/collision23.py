"""Supplemental review checks. No implicit exemption for touching hardware."""
import itertools
import json
import math

import fcl
import numpy as np


def _probe(a, b):
    hit = bool(fcl.collide(a, b, fcl.CollisionRequest(), fcl.CollisionResult()))
    if hit:
        return True, 0.
    d = float(fcl.distance(a, b, fcl.DistanceRequest(), fcl.DistanceResult()))
    if not math.isfinite(d) or d < 0 or d > 1.e9:
        raise ValueError('invalid FCL distance')
    return False, d


def _save(out, tag, kind, data):
    data.update(tag=tag, release=False)
    (out / (tag + '-r23-' + kind + '.json')).write_text(
        json.dumps(data, allow_nan=False, indent=2, sort_keys=True))


def audit(tag, solids, new_names, pv, pt, out, mesh):
    """Check modified parts against the finished assembly including each other."""
    names = set(new_names)
    if not names or names.difference(solids):
        raise ValueError((tag, 'missing modified parts', sorted(names.difference(solids))))
    boxes = {k: s.BoundingBox() for k, s in solids.items()}
    near, common, failed = [], [], []
    graph = {k: set() for k in names}
    count = exact = 0
    for a, b in itertools.combinations(solids, 2):
        if a not in names and b not in names:
            continue
        count += 1
        ab, bb = boxes[a], boxes[b]
        gap = max(max(getattr(ab, ax+'min') - getattr(bb, ax+'max'),
                      getattr(bb, ax+'min') - getattr(ab, ax+'max')) for ax in 'xyz')
        if gap > 3.01:
            continue
        exact += 1
        try:
            d = float(solids[a].distance(solids[b]))
            if not math.isfinite(d) or d < 0:
                raise ValueError('invalid OCC distance')
            if d <= 3.01:
                near.append([a, b, d])
            if d <= .001:
                if a in names:
                    graph[a].add(b)
                if b in names:
                    graph[b].add(a)
            # Fully nested solids can have nonzero boundary distance.
            if gap <= 0:
                overlap = solids[a].intersect(solids[b])
                v = sum(abs(s.Volume()) for s in overlap.Solids())
                if not math.isfinite(v) or not overlap.isValid():
                    raise ValueError('invalid OCC intersection')
                if v > 0:
                    common.append([a, b, v])
        except Exception as e:
            failed.append([a, b, str(e)[:180]])
    anchored = set(solids).difference(names)
    while True:
        more = {k for k in names - anchored if graph[k] & anchored}
        if not more:
            break
        anchored.update(more)
    product = fcl.CollisionObject(mesh(pv, pt))
    proximity = {}
    for key in sorted(names):
        s = solids[key]
        v, t = s.tessellate(.04, .1)
        obj = fcl.CollisionObject(mesh(np.array([p.toTuple() for p in v]), np.array(t)))
        hit, d = _probe(product, obj)
        proximity[key] = dict(surface_hit=hit, gap_mm=d)
    _save(out, tag, 'hardware', dict(
        changed=sorted(names), candidate_pairs=count, exact_pairs=exact,
        nearby_mm=near, common_mm3=common, unresolved=failed,
        no_contact_path_to_unchanged=sorted(names - anchored),
        product_mesh=proximity,
        limitations='Static nominal geometry only. Mesh distances cannot certify containment or tolerances. Contact paths do not establish fastening.'))


def gun(tag, fixtures, zones, local_vertices, triangles, out, mesh):
    """Check each solved reference pose separately from the existing path samples."""
    if not fixtures or not zones:
        raise ValueError((tag, 'no reference poses or hardware'))
    body = mesh(local_vertices, triangles)
    results = []
    for zone in zones:
        R, T = np.asarray(zone['matrix'], float), np.asarray(zone['tip'], float)
        if not (np.isfinite(T).all() and np.allclose(R.T @ R, np.eye(3), atol=1.e-4)
                and abs(np.linalg.det(R)-1.) < 1.e-4):
            raise ValueError((tag, zone['id'], 'invalid gun pose'))
        tool = fcl.CollisionObject(body, fcl.Transform(R, T))
        distances = {k: _probe(tool, obj) for k, obj in fixtures}
        nearest = min(distances, key=lambda k: distances[k][1])
        results.append(dict(zone=zone['id'], nearest=nearest,
                            gap_mm=distances[nearest][1],
                            surface_hits=[k for k, (hit, _) in distances.items() if hit],
                            nearby_mm={k: d for k, (_, d) in distances.items() if d <= 3.01}))
    _save(out, tag, 'gun', dict(reference_poses=results, fixture_count=len(fixtures),
                                limitations='Reference poses only. Consult separate path sample results.'))
