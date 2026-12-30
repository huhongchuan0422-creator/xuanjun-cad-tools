"""Cloud-only orthogonal packing in the measured reference stock window."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import math
import subprocess

from shapely import box
from shapely.affinity import rotate, translate
from pack import _poses


def solve(q,work,here,marginbox,gap):
    """Return placements relative to stock's lower left, or None if unresolved."""
    left,bottom,right,top=marginbox
    w,h=400-left-right,500-bottom-top
    if min(marginbox)<0 or min(w,h)<=0 or gap<0:
        raise ValueError('invalid edge or clearance')
    if not q:return {}
    ids=[k for k,_ in q]
    if len(set(ids))!=len(ids):raise ValueError('duplicate part')
    window=box(left,bottom,400-right,500-top)
    corner=box(384,10,390,26)
    if sum(s.area for k,s in q)>window.difference(corner).area+1e-7:return None
    original=dict(q)
    binary=Path(work)/'dense_ref'
    if not binary.is_file():
        subprocess.run(['g++','-O3','-std=c++17',str(Path(here)/'ref_dense.cpp'),
                        '-o',str(binary)],check=True,timeout=45)
    # The 0.0001 mm event grid is finer than the imported drawings.
    scale=10000
    def tick(x):return int(round(x*scale))
    lines=[]
    for key,p in q:
        if not p.is_valid or p.area<=0:raise ValueError(key)
        poses=list(_poses(p))
        lines.append(f'{len(poses)} {p.area}')
        for angle,dx,dy,cover in poses:
            lines.append(f'{angle} {tick(dx)} {tick(dy)} {len(cover)}')
            lines.extend(' '.join(str(tick(z)) for z in r) for r in cover)
    data='\n'.join(lines)+'\n'
    def candidate(swap):
        W,H=(h,w) if swap else (w,h)
        l,b,r,t=corner.bounds
        hole=(b-bottom,400-right-r,t-bottom,400-right-l) if swap else (
            l-left,b-bottom,r-left,t-bottom)
        head=[len(q),tick(W),tick(H),math.ceil(gap*scale)+2,*map(tick,hole)]
        message=' '.join(map(str,head))+'\n'+data
        try:
            proc=subprocess.run([str(binary),'47' if swap else '762','98'],
                                input=message,text=True,capture_output=True,timeout=110)
        except subprocess.TimeoutExpired:return None
        if proc.returncode==2:return None
        proc.check_returncode()
        rows=proc.stdout.splitlines()
        roof,trials=map(int,rows[0].split())
        print('Reference packing',W,H,'used',roof/scale,'trials',trials,flush=True)
        if roof>tick(H):return None
        result={};placed=[]
        for line in rows[1:]:
            i,a,tx,ty=map(int,line.split())
            k=ids[i]
            angle=(a+90*int(swap))%360
            p=rotate(original[k],angle,origin=(0,0))
            x0,y0,x1,y1=p.bounds
            x,y=tx/scale,ty/scale
            if swap:x,y=w-y-(x1-x0),x
            x+=left;y+=bottom
            piece=translate(p,x-x0,y-y0)
            if not window.buffer(1e-7).covers(piece):return None
            for obstacle in [corner,*placed]:
                if piece.distance(obstacle)<gap-1e-7:return None
                if gap==0 and piece.intersection(obstacle).area>1e-8:return None
            result[k]=(angle,x,y);placed.append(piece)
        if set(result)!=set(ids):return None
        return max(p.bounds[3] for p in placed),max(p.bounds[2] for p in placed),result
    with ThreadPoolExecutor(max_workers=2) as pool:
        choices=[v for v in pool.map(candidate,[False,True]) if v is not None]
    return min(choices,key=lambda c:c[:2])[2] if choices else None

