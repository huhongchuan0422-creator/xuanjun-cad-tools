"""Orthogonal nesting by continuous no-fit rectangles and multi-start search."""
import random
import time
import math
import numpy as np
from shapely import box
from shapely.affinity import rotate, translate

_E = 1e-8


def _cover(p):
    # Pick a strip cut that preserves the largest recess. Each rectangle
    # bounds the entire clipped geometry, including arcs in the input polygon.
    w,h = p.bounds[2:]
    best = [(0.,0.,w,h)]
    best_area = w*h
    if p.area >= .995*best_area:
        return best
    xy = np.asarray(p.exterior.coords)[:,:2]
    for i,size in enumerate((w,h)):
        weights = {}
        for a,b in zip(xy,xy[1:]):
            weights[a[i]] = weights.get(a[i],0.) + abs(a[1-i]-b[1-i])
            weights[b[i]] = weights.get(b[i],0.) + abs(a[1-i]-b[1-i])
        cuts = sorted((x for x in weights if _E<x<size-_E),
                      key=weights.get,reverse=True)[:14]
        for x in cuts:
            # A shared vertical edge on the split can otherwise obscure the
            # entire missing corner. Ignore zero-area components of each half.
            boxes = []
            for lo,hi in ((0,x),(x,size)):
                mask = box(lo,0,hi,h) if i==0 else box(0,lo,w,hi)
                clipped = p.intersection(mask)
                parts = [g.bounds for g in getattr(clipped,'geoms',[clipped]) if g.area>0]
                if parts:
                    boxes.append((min(t[0] for t in parts),min(t[1] for t in parts),
                                  max(t[2] for t in parts),max(t[3] for t in parts)))
            area = sum((r-l)*(t-b) for l,b,r,t in boxes)
            if len(boxes)==2 and area<best_area-.001*w*h:
                best, best_area = boxes, area
    return best


def _poses(p):
    rects = _cover(p)
    def area(b):return (b[2]-b[0])*(b[3]-b[1])
    if sum(map(area,rects))>p.area*1.045:
        for _ in range(6):
            gain=22;best=None
            for index,bounds in enumerate(rects):
                s=p.intersection(box(*bounds))
                if area(bounds)-s.area<gain:continue
                for axis in (0,1):
                    u,v=bounds[axis],bounds[axis+2]
                    events={u+(v-u)*r/4 for r in (1,2,3)}
                    events.update(x[axis] for x in p.simplify(.5).exterior.coords if u+1<x[axis]<v-1)
                    for z in events:
                        a,b=list(bounds),list(bounds)
                        a[axis+2]=z;b[axis]=z
                        children=[]
                        for clip in (a,b):
                            geom=s.intersection(box(*clip))
                            chunks=[g for g in getattr(geom,'geoms',[geom]) if g.area>1.e-9]
                            if not chunks:continue
                            children.append((min(c.bounds[0] for c in chunks),min(c.bounds[1] for c in chunks),max(c.bounds[2] for c in chunks),max(c.bounds[3] for c in chunks)))
                        diff=area(bounds)-sum(map(area,children))
                        if diff>gain and len(children)==2:
                            gain=diff;best=index,children
            if best is None:break
            i,children=best
            rects[i:i+1]=children
    w,h = p.bounds[2:]
    seen = set()
    for a in range(0,360,90):
        key = tuple(sorted(tuple(round(f,7) for f in b) for b in rects))
        if key not in seen:
            seen.add(key)
            yield a,w,h,np.array(rects)
        rects = [(h-t,l,h-b,r) for l,b,r,t in rects]
        w,h = h,w


def _lowest(fixed,moving,xmax,ymax,gap):
    # Open forbidden intervals permit touching the specified clearance bound.
    if xmax < -_E or ymax < -_E:
        return None
    if not len(fixed):
        return 0.,0.
    nofit = (fixed[:,None,:]-moving[:,[2,3,0,1]][None,:,:]).reshape(-1,4)
    nofit += (-gap,-gap,gap,gap)
    l,b,r,t = nofit.T
    active = (r>_E)&(t>_E)&(l<xmax-_E)&(b<ymax-_E)
    if not active.any():
        return 0.,0.
    obs = nofit[active]
    obs = obs[obs[:,1].argsort()]
    l,b,r,t = obs.T
    xs = np.unique(np.r_[0.,r[r<=xmax+_E]])
    # For each x event, extend the contiguous blocked band from y=0.
    # The first disjoint interval above it starts after a usable gap.
    blocked = (xs[:,None]>l+_E)&(xs[:,None]<r-_E)
    top = np.maximum.accumulate(np.where(blocked,t,0.),axis=1)
    first = np.argmax(np.column_stack((top[:,:-1]<b[1:]-_E,
                                      np.ones(len(xs),bool))),axis=1)
    ys = top[np.arange(len(xs)),first]
    if b[0]>_E:
        return 0.,0.
    j = ys.argmin()
    if ys[j] <= ymax+_E:
        return float(xs[j]),float(ys[j])
    return None


def _layout(order,poses,W,H,gap,style,limit):
    boards = []
    for key in order:
        for idx in range(len(boards)+1):
            if idx==len(boards):
                if idx>=limit:
                    return None
                boards.append([{},np.empty((0,4)),0.])
            board,fixed,roof = boards[idx]
            choice = None
            for angle,w,h,rects in poses[key]:
                point = _lowest(fixed,rects,W-w,H-h,gap)
                if point is None:
                    continue
                x,y = point
                z = y+h
                score = ((max(roof,z),y,x,z),(y,x,z),(z,y,x),
                         (y+.22*h,x,z),(max(roof,z),x,y,z),
                         (y+.08*x,z,x))[style]
                if choice is None or score<choice[0]:
                    choice = score,angle,x,y,z,rects
            if choice is not None:
                _,angle,x,y,z,rects = choice
                board[key] = angle,x,y
                boards[idx][1] = np.vstack((fixed,rects+(x,y,x,y)))
                boards[idx][2] = max(z,roof)
                break
        else:
            raise ValueError('No orientation fits stock: '+str(key))
    return boards


def pack(items,width=400,height=500,margin=10,gap=1):
    started = time.monotonic()
    W,H = width-2*margin,height-2*margin
    if min(W,H)<=0 or min(margin,gap)<0 or not all(map(math.isfinite,(W,H,margin,gap))):
        raise ValueError('invalid stock or gap')
    poses,metrics,original = {},{},{}
    for k,p in items:
        if k in poses or p.is_empty or not p.is_valid or p.area<=0:
            raise ValueError('invalid polygon or duplicate: '+str(k))
        p = translate(p,-p.bounds[0],-p.bounds[1])
        original[k] = p
        poses[k] = list(_poses(p))
        w,h = p.bounds[2:]
        metrics[k] = (max(w,h),p.area,w*h,min(w,h),w+h,w,h,p.length)
    if not poses:
        return []
    rng = random.Random(52440417577)
    best = (len(poses)+1,float('inf'),float('inf'))
    chosen = None
    elite = []
    for i in range(1600 if len(items)>40 else 160):
        if chosen is not None and time.monotonic()-started>min(62,2+len(items)*1.6):
            break
        if i<36 or not elite or i%4==0:
            col = (i//6 if i<36 else rng.randrange(8))
            noise = 0 if i<36 else rng.uniform(.02,.42)
            order = sorted(poses,key=lambda k:metrics[k][col]*(1+noise*rng.random()),reverse=True)
            style = i%6 if i<36 else rng.randrange(6)
        else:
            _,prior,style = rng.choice(elite)
            order = prior.copy()
            for _ in range(rng.randint(1,5)):
                order.insert(rng.randrange(len(order)),order.pop(rng.randrange(len(order))))
        boards = _layout(order,poses,W,H,gap,style,best[0])
        if boards is None:
            continue
        score = len(boards),sum(s[2] for s in boards),max(s[2] for s in boards)
        if score<best:
            best,chosen = score,boards
        if len(elite)<8 or score<elite[-1][0]:
            elite.append((score,order,style))
            elite.sort(key=lambda e:e[0])
            del elite[8:]
    result = []
    for board,_,_ in chosen:
        placed = []
        sheet = {}
        for k,(a,x,y) in board.items():
            p = rotate(original[k],a,origin=(0,0))
            p = translate(p,x-p.bounds[0],y-p.bounds[1])
            l,b,r,t = p.bounds
            if min(l,b,W-r,H-t)<-1e-7:
                raise ValueError('outside stock: '+str(k))
            for other,q in placed:
                if p.distance(q)<gap-1e-7 or (gap<=1e-7 and p.intersection(q).area>1e-9):
                    raise ValueError('clearance violation: '+str((k,other)))
            placed.append((k,p))
            sheet[k] = (a,x+margin,y+margin)
        result.append(sheet)
    if sum(map(len,result))!=len(original):
        raise ValueError('lost part')
    return result



