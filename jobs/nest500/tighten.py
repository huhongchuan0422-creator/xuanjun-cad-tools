"""Close inter-part gaps by rigid translations in stock coordinates (mm)."""
from itertools import combinations
from math import hypot, isfinite

from shapely.affinity import rotate, translate
from shapely.geometry import box
from shapely.ops import nearest_points


def tighten(q, group, gap=.2):
    """Keep the original pieces, orientations and sheet. Merge close clusters.

    A cluster moves as a unit so no previously established short connection
    can be lost. Residual separated clusters require explicit connecting lines.
    """
    if not isfinite(gap) or gap <= 0:
        raise ValueError("positive clearance required")
    if not group:
        return {}
    eps = 1.e-7
    join_tol = 1.e-8
    corner = box(384., 10., 390., 26.)
    base = dict(q)
    ids = tuple(group)

    def place(key, entry):
        a, x, y = entry
        p = rotate(base[key], a, origin=(0, 0))
        return translate(p, x-p.bounds[0], y-p.bounds[1])

    pieces = {k: place(k, group[k]) for k in ids}
    right = min(390., max(p.bounds[2] for p in pieces.values()))
    top = min(486., max(p.bounds[3] for p in pieces.values()))
    limits = box(14.-eps, 10.-eps, right+eps, top+eps)

    def validate(shapes):
        for k, p in shapes.items():
            if not p.is_valid or p.is_empty or not limits.covers(p):
                raise ValueError(f"{k}: invalid contour or outside reference guides")
            if p.distance(corner) < gap-eps:
                raise ValueError(f"{k}: lower right exclusion")
        for i, j in combinations(ids, 2):
            if shapes[i].distance(shapes[j]) < gap-eps:
                raise ValueError(f"{i}, {j}: insufficient clearance")

    validate(pieces)
    distances = {(i, j): pieces[i].distance(pieces[j])
                 for i, j in combinations(ids, 2)}
    clusters = {k: frozenset([k]) for k in ids}
    offsets = {k: (0., 0.) for k in ids}

    def union_neighbours():
        for (i, j), d in distances.items():
            if d <= gap+join_tol and clusters[i] != clusters[j]:
                combined = clusters[i] | clusters[j]
                for k in combined:
                    clusters[k] = combined

    def capacity(keys, ux, uy):
        """Maximum displacement inside the original usable rectangle."""
        cap = float("inf")
        for k in keys:
            x, y, r, t = pieces[k].bounds
            if abs(ux) > 1.e-12:
                cap = min(cap, ((right-r) if ux > 0 else (14.-x))/ux)
            if abs(uy) > 1.e-12:
                cap = min(cap, ((top-t) if uy > 0 else (10.-y))/uy)
        return max(cap, 0.)

    def trial(left, other, ux, uy, travel, left_share):
        """Join at the target or the first intervening feasible neighbour."""
        moving = {}
        if left_share > 0:
            moving.update(dict.fromkeys(left, left_share))
        if left_share < 1:
            moving.update(dict.fromkeys(other, left_share-1))
        # Relative speed never exceeds one. More distant pairs cannot bind.
        pairs = [(i, j) for (i, j), d in distances.items()
                 if moving.get(i, 0.) != moving.get(j, 0.)
                 and d <= travel+gap+join_tol]
        if not pairs:
            return False

        def evaluate(length):
            shifted = {k: translate(pieces[k], ux*f*length, uy*f*length)
                       for k, f in moving.items()}
            d = min(shifted.get(i, pieces[i]).distance(shifted.get(j, pieces[j]))
                    for i, j in pairs)
            blocked = any(s.distance(corner) < gap-1.e-10 for s in shifted.values())
            return shifted, d, blocked

        shifted, d, blocked = evaluate(travel)
        if d < gap-1.e-10 or blocked:
            lo, hi = 0., travel
            while hi-lo > 1.e-9:
                mid = (lo+hi)/2
                _, md, obstruction = evaluate(mid)
                if md < gap-1.e-10 or obstruction:
                    hi = mid
                else:
                    lo = mid
            travel = lo
            shifted, d, blocked = evaluate(travel)
        if blocked or not gap-eps <= d <= gap+join_tol:
            return False
        if any(not limits.covers(s) for s in shifted.values()):
            return False
        pieces.update(shifted)
        for k, f in moving.items():
            dx, dy = offsets[k]
            offsets[k] = dx+ux*f*travel, dy+uy*f*travel
        for i, j in distances:
            if moving.get(i, 0.) != moving.get(j, 0.):
                distances[i, j] = pieces[i].distance(pieces[j])
        return True

    union_neighbours()
    for _ in range(len(ids)-1):
        candidates = sorted((d, i, j) for (i, j), d in distances.items()
                            if clusters[i] != clusters[j])
        if not candidates:
            break
        joined = False
        for d, i, j in candidates:
            a, b = nearest_points(pieces[i], pieces[j])
            ux, uy = (b.x-a.x)/d, (b.y-a.y)/d
            travel = d-gap
            left, other = clusters[i], clusters[j]
            low = max(0., 1.-capacity(other, -ux, -uy)/travel)
            high = min(1., capacity(left, ux, uy)/travel)
            if low > high:
                continue
            # Prefer keeping the bottom-left datum, then try sharing the move.
            preferred = (high, low) if uy+.1*ux < 0 else (low, high)
            for f in dict.fromkeys((*preferred, (high+low)/2)):
                if trial(left, other, ux, uy, travel, f):
                    joined = True
                    break
            if joined:
                break
        if not joined:
            # A closest-point normal may be constrained by a guide. Try
            # the remaining tangential movements before leaving a long link.
            for i in dict.fromkeys(clusters.values()):
                for x, y in ((-1,0),(0,-1),(1,0),(0,1),(-1,-1),(1,-1),(-1,1),(1,1)):
                    ux, uy = x/hypot(x,y), y/hypot(x,y)
                    step = capacity(i, ux, uy)
                    if step > join_tol and trial(i, (), ux, uy, step, 1.):
                        joined = True
                        break
                if joined:
                    break
        if not joined:
            break
        union_neighbours()

    result = {k: (a, x+offsets[k][0], y+offsets[k][1])
              for k, (a, x, y) in group.items()}
    validate({k: place(k, result[k]) for k in ids})
    return result
