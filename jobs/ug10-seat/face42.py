"""Fixture-relative front-side orientation study, millimetres. No production release."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import cadquery as cq
import fcl
import numpy as np
from scipy.spatial.transform import Rotation


_frames = {}
_tables = dict(part='BASE', seat='SF_TABLE', staged='Plate', tube='Tube_base_table')


def capture(tag, solids):
    _frames[tag] = dict(solids)


def _bounds(v):
    return np.array([v.min(axis=0), v.max(axis=0)])


def _part_roles(regions, tag, owner, keys):
    data = regions['parts']['seat' if tag == 'staged' else tag]
    marks = set(keys)
    rings = set(data['circular_candidates_pending'])
    if tag in ('seat', 'staged'):
        for source, links in regions['links'].items():
            old = regions['parts'][source]
            marked = {i for g in old['groups'] for i in g['pieces']}
            for match in links:
                if match['from'] in marked:
                    marks.add(match['seat'])
                if match['from'] in old['circular_candidates_pending']:
                    rings.add(match['seat'])
    return {int(i): 'candidate_weld' if i in marks else
            'unresolved_ring' if i in rings else 'stock_candidate'
            for i in np.unique(owner)}


def _distance(a, b):
    if fcl.collide(a, b, fcl.CollisionRequest(), fcl.CollisionResult()):
        return 0.
    d = float(fcl.distance(a, b, fcl.DistanceRequest(), fcl.DistanceResult()))
    if not (0 <= d < 1.e10):
        raise ValueError('unresolved distance')
    return d


def _legacy_audit(solids, table, new, faces, owner, roles, mesh):
    """Nearby historical geometry is only a conflict witness, never restraint proof."""
    old = {}
    for name, shape in solids.items():
        if name == table:
            continue
        v, t = shape.tessellate(.04, .1)
        v = np.asarray([p.toTuple() for p in v])
        old[name] = (_bounds(v), fcl.CollisionObject(mesh(v, np.asarray(t))))
    rows = []
    for i, role in sorted(roles.items()):
        idx, tri = np.unique(faces[owner == i].ravel(), return_inverse=True)
        v = new[idx]
        lo, hi = _bounds(v)
        body = fcl.CollisionObject(mesh(v, tri.reshape(-1, 3)))
        near = {}
        for name, ((a, b), obj) in old.items():
            if np.any(b < lo-1.) or np.any(a > hi+1.):
                continue
            d = _distance(body, obj)
            if d <= 1.:
                near[name] = d
        rows.append(dict(jt_owner=i, role=role, extent=[lo.tolist(),hi.tolist()],
                         old_hardware_within_1_mm=near,
                         must_resolve=['support','product_location','clamp','individual_XYZ_adjustment']
                         if role=='stock_candidate' else ['identify_on_original_layer'],
                         physical_part_confirmed=False))
    return rows


def _export(out, tag, table, v, t, local, gt, zones):
    import assembly23
    # A different name also keeps compare29's original-source arrays separate.
    name = tag+'_front42'
    work = Path(os.environ['RUNNER_TEMP'])/'face42'/name
    work.mkdir(exist_ok=True, parents=True)
    model = cq.Assembly(name='REFERENCE_ONLY_NO_UPPER_TOOLING')
    model.add(table, name='FIXED_BASE_REFERENCE')
    model.export(str(work/(name+'-REVIEW-ONLY.stp')), exportType='STEP')
    (work/(name+'-inspection.json')).write_text(json.dumps(dict(count=len(table.Solids()))))
    assembly23.embed(work,name,v,t,local,gt,zones)
    files = list(work.glob(name+'-R*-ASSEMBLY.stp'))
    if len(files)!=1:
        raise RuntimeError('study STEP not unique')
    step = files[0]
    meta = json.loads(step.with_suffix('.json').read_text())
    result = subprocess.run([sys.executable, Path(__file__).with_name('reopen23.py'), step],
                            check=False, timeout=480)
    report = dict(meta, reopen_exit=result.returncode)
    for suffix in ('.reopen.json','.triangles.json'):
        detail = step.with_suffix(suffix)
        if detail.exists():
            report[suffix[1:-5]] = json.loads(detail.read_text())
    verified = (result.returncode==0 and report.get('reopen',{}).get('occt')
                and len(report.get('triangles',{}).get('roles',{}))==2
                and all(not (r['unmatched_source'] or r['unmatched_import_triangles'])
                        for r in report['triangles']['roles'].values()))
    report['readback_match'] = bool(verified)
    if verified:
        dest = out/(tag+'-R42-FACE-STUDY.stp')
        shutil.copyfile(step,dest)
        report['file'] = dest.name
    return report


def run(out, tag, pv, pt, owner, keys, local, gt, zones, mesh, seam_first=False):
    solids = _frames.pop(tag)
    table_name = _tables[tag]
    table = solids[table_name]
    regions = json.loads((out/'regions.json').read_text())
    assert len(owner)==len(pt) and len(zones)
    roles = _part_roles(regions,tag,owner,keys)
    bodies = [i for i,v in roles.items() if v=='stock_candidate']
    stock = pv[np.unique(pt[np.isin(owner,bodies)])]
    center = _bounds(stock).mean(axis=0)
    normal = np.array([0.,-1.,0.] if tag=='part' else [0.,0.,1.])
    v,t = table.tessellate(.04,.1)
    plate = np.asarray([p.toTuple() for p in v])
    platemesh = fcl.CollisionObject(mesh(plate,np.asarray(t)))
    top = float((plate@normal).max())
    min_height = float((pv@normal).min())
    # Preserve the product's original nearest approach to the fixed plate.
    # Do not slide the workpiece away to hide a gun conflict.
    long_axis = int(np.argmax(np.ptp(stock,axis=0)*(1.-np.abs(normal))))
    axis = np.eye(3)[long_axis]
    skip = {'S05','S08','S14'} if tag=='seat' else set()
    active = [z for z in zones if z['id'] not in skip]
    assert len(active)
    gunmesh = mesh(local,gt)
    table_poses = []
    for deg in (0,180,90,-90):
        R = np.rint(Rotation.from_rotvec(np.radians(deg)*axis).as_matrix())
        assert np.linalg.det(R)==1 and np.array_equal(R.T@R,np.eye(3))
        d = center-R@center
        d += normal*(min_height-((pv@R.T+d)@normal).min())
        projected = (stock-center)@R.T@normal
        half = max(abs(projected.min()),abs(projected.max()),1.e-9)
        approach = []
        for z in active:
            tip=R@z['tip']+d
            direction=R@z['axis']
            gun=fcl.CollisionObject(gunmesh,fcl.Transform(R@z['matrix'],tip))
            gap=_distance(gun,platemesh)
            # A positive direction puts the shank outboard of the tip.
            approach.append(dict(id=z['id'],shank_projection=float(direction@normal),
                                 seam_side=float((tip-(R@center+d))@normal/half),
                                 plate_gap_mm=gap))
        score=(sum(x['plate_gap_mm']>0 for x in approach),
               sum(x['shank_projection']>0 for x in approach),
               sum(x['seam_side']>0 for x in approach),
               sum(x['shank_projection']+x['seam_side'] for x in approach))
        table_poses.append(dict(angle_deg=deg,rotation=R.tolist(),translation=d.tolist(),
                                rank=score,zones=approach))
    def priority(a):
        clear,forward,front,score=a['rank']
        return (clear,front,forward,score) if seam_first else a['rank']
    best=max(table_poses,key=priority)
    R,d=np.asarray(best['rotation']),np.asarray(best['translation'])
    new=pv@R.T+d
    assert np.max(np.abs((new-d)@R-pv))<1.e-7
    shifted=[]
    # Transform only pose data. Old fixture collision flags are not reusable.
    for z in active:
        shifted.append(dict(id=z['id'],tip=(R@z['tip']+d).tolist(),
                            axis=(R@z['axis']).tolist(),matrix=(R@z['matrix']).tolist(),
                            tangent=(R@z['tangent']).tolist(),path_span=z['path_span'],
                            hits=[int(h)&1 for h in z['hits']]))
    # Show a front approach if possible, keeping selection explicit.
    by_id={r['id']:r for r in best['zones']}
    shifted.sort(key=lambda z:(by_id[z['id']]['plate_gap_mm']<=0,
                               by_id[z['id']]['shank_projection']<=0,
                               sum(z['hits']),-by_id[z['id']]['shank_projection']))
    plate_hits={}
    for z in shifted:
        offsets=[np.zeros(3)]
        for end in z['path_span']:
            offsets.extend(end*np.array(z['tangent'])+lift*np.array(z['axis'])
                           for lift in range(0,61,2))
        offsets.extend(t*np.array(z['tangent']) for t in np.linspace(*z['path_span'],
                       int(np.ceil(abs(np.diff(z['path_span'])[0])))+1))
        distances=[_distance(platemesh,fcl.CollisionObject(gunmesh,
                    fcl.Transform(np.asarray(z['matrix']),np.asarray(z['tip'])+v)))
                   for v in offsets]
        plate_hits[z['id']]=dict(samples=len(offsets),minimum_mm=min(distances),
                                 intersections=distances.count(0.))
    rows=_legacy_audit(solids,table_name,new,pt,owner,roles,mesh)
    report=dict(tag=tag,release=False,fixed_table=table_name,front_normal=normal.tolist(),
        axis=axis.tolist(),origin=center.tolist(),minimum_height_mm=min_height-top,
        plate_product_distance_mm=_distance(platemesh,fcl.CollisionObject(mesh(new,pt))),
        choices=table_poses,selected_deg=best['angle_deg'],rotation=R.tolist(),translation=d.tolist(),
        changed=bool(best['angle_deg']),omitted_preweld_poses=sorted(skip),
        all_poses=shifted,base_clearance=plate_hits,stock_candidates=bodies,owners=rows,
        exclusions=['Plate remains fixed. Positive normal away from the mounting plane is a hypothesis requiring confirmation.',
            'Original upper tooling is excluded. No support, clamping, location or adjustment qualification.',
            'JT owners are not confirmed part IDs. Candidate weld marks rotate with the product.',
            'One representative torch in STEP. hits contains only inherited tool/product flags.',
            'Straight plate clearance sampled at weld and two end approaches. No robot or complete path certification.'])
    dest=out/(tag+'-face42.json')
    dest.write_text(json.dumps(report,indent=2,allow_nan=False))
    report['step']=_export(out,tag,table,new,pt,local,gt,[shifted[0]])
    dest.write_text(json.dumps(report,indent=2,allow_nan=False))
    return dict(pv=new,pt=pt,zones=shifted,table=table,owner=owner,workpieces=bodies)
