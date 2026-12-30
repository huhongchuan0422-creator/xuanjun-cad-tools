"""Single-sheet orthogonal compaction. All transforms use original polygons."""
import random
import time

import numpy as np
from shapely.affinity import rotate, translate

from pack import _lowest, _poses


_remaining = 54.0


def compact(q, group, margin, gap):
    """Keep sheet identity and stock dimensions. Share a time budget across calls."""
    global _remaining
    if not group or _remaining <= .05:
        return dict(group)
    started = time.monotonic()
    n = len(group)
    deadline = started + min(_remaining, 34. if n>40 else min(5.,.12+.22*n))
    try:
        return _search(dict(q),group,margin,gap,deadline)
    finally:
        _remaining -= time.monotonic()-started


def _search(source, group, m, g, deadline):
    W,H = 400.-2*m,500.-2*m
    rng = random.Random(1279+len(group))
    shapes = {}
    options = {}
    cache = {}
    # Entries store angle, left, bottom, right, top and translated envelope.
    def entry(k,a,x,y):
        w,h,r = options[k][a]
        return a,x,y,x+w,y+h,r+(x,y,x,y)

    best = {}
    for k,(a,x,y) in group.items():
        p = source[k]
        p = translate(p,-p.bounds[0],-p.bounds[1])
        key = p.wkb
        if key not in cache:
            forms = {angle:(w,h,r) for angle,w,h,r in _poses(p)}
            cache[key] = forms
        options[k] = cache[key].copy()
        if a not in options[k]:
            # Equivalent rotations may have been deduplicated by the packer.
            # Recover their exact orientation rather than reorienting a cut.
            rotated = rotate(p,a,origin=(0,0))
            rotated = translate(rotated,-rotated.bounds[0],-rotated.bounds[1])
            _,w,h,r = next(_poses(rotated))
            options[k][a] = w,h,r
        for angle in options[k]:
            s = rotate(p,angle,origin=(0,0))
            shapes[k,angle] = translate(s,-s.bounds[0],-s.bounds[1])
        best[k] = entry(k,a,x-m,y-m)

    def score(state):
        return (max(v[4] for v in state.values()),max(v[3] for v in state.values()),
                sum(v[4] for v in state.values()),sum(v[3] for v in state.values()))

    def poly(k,v):
        return translate(shapes[k,v[0]],v[1],v[2])

    def valid(state):
        if state.keys()!=group.keys():
            return False
        placed = []
        for k,v in state.items():
            p = poly(k,v)
            x,y,r,t = p.bounds
            if min(x,y,W-r,H-t)<-1.e-8:
                return False
            for other,bounds in placed:
                l,b,u,h = bounds
                if max(l-r,x-u,b-t,y-h)>g:
                    continue
                if p.distance(other)<g-1.e-8 or (g<=1.e-8 and p.intersection(other).area>1.e-10):
                    return False
            placed.append((p,(x,y,r,t)))
        return True

    def relax(state,until):
        # Exact contour search. Binary subdivision only retains explicitly
        # feasible poses; it does not assume a connected feasible region.
        bodies = {k:poly(k,v) for k,v in state.items()}
        for axis in (2,1,2,1,2):
            for k in sorted(state,key=lambda k:state[k][axis]):
                if time.monotonic()>=until:
                    return
                a,x,y,r,t,_ = state[k]
                upper = state[k][axis]
                if upper<1.e-5:
                    continue
                near = []
                for j,v in state.items():
                    if j==k:
                        continue
                    if (max(v[1]-r,v[2]-t,(x if axis==2 else 0)-v[3],
                            (y if axis==1 else 0)-v[4])<=g+1.e-8):
                        near.append((bodies[j],v))
                lo,hi = 0.,upper
                for step in range(26):
                    if hi-lo<1.e-5:
                        break
                    z = 0. if step==0 else .5*(lo+hi)
                    u,v = (x,z) if axis==2 else (z,y)
                    cand = entry(k,a,u,v)
                    s = poly(k,cand)
                    blocked = False
                    for other,o in near:
                        if max(o[1]-cand[3],o[2]-cand[4],u-o[3],v-o[4])>g+1.e-8:
                            continue
                        if s.distance(other)<g+1.e-7:
                            blocked = True
                            break
                    if blocked:
                        lo = z
                    else:
                        hi = z
                        state[k],bodies[k] = cand,s

    original = score(best)
    if len(group)==1:
        k = next(iter(group))
        for a,(w,h,_) in options[k].items():
            if w<=W and h<=H and (h,w)<score(best)[:2]:
                best = {k:entry(k,a,0.,0.)}
    else:
        relax(best,time.monotonic()+max(0.,deadline-time.monotonic())*.18)
        pool = [(score(best),best)]
        trial = 0
        while time.monotonic()<deadline-.08:
            trial += 1
            _,parent = rng.choice(pool)
            high = sorted(parent,key=lambda k:parent[k][4],reverse=True)
            count = rng.randint(1,min(17,len(high)))
            removed = high[:count] if trial%3==1 else [high[0]]+rng.sample(high[1:],count-1)
            if trial%2:
                rng.shuffle(removed)
            else:
                removed.sort(key=lambda k:source[k].area,reverse=True)
            state = {k:v for k,v in parent.items() if k not in removed}
            roof = min(H,score(best)[0]+(0 if trial%3==0 else 5.))
            weight = rng.choice((0.,.25,1.))
            for k in removed:
                if time.monotonic()>=deadline:
                    break
                fixed = np.vstack([v[5] for v in state.values()]) if state else np.empty((0,4))
                choices = []
                for a,(w,h,rects) in options[k].items():
                    point = _lowest(fixed,rects,W-w,roof-h,g+1.e-7)
                    if point is not None:
                        x,y = point
                        choices.append((y+weight*h,x+w,x,a,y))
                if not choices:
                    break
                _,_,x,a,y = min(choices)
                state[k] = entry(k,a,x,y)
            if len(state)!=len(group):
                continue
            value = score(state)
            if value<score(best):
                if not valid(state):
                    continue
                best = state
            if all(value!=s for s,_ in pool):
                pool.append((value,state))
                pool.sort(key=lambda row:row[0])
                del pool[6:]
            if trial>=1800:
                break
        relax(best,deadline)
    if score(best)[:2]>=original[:2] or not valid(best):
        return dict(group)
    return {k:(best[k][0],best[k][1]+m,best[k][2]+m) for k in group}
