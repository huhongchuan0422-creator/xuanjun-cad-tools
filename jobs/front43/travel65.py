"""One mounting station at a time, other tooling at the nominal setting."""
from itertools import product
import json
import re
import fcl
import numpy as np
from inspect43 import _overlap, _gap


def run(tag, study, hardware, report, mesh, out, local_gun, gt):
    z = np.array([0., -1., 0.] if tag == 'part' else [0., 0., 1.])
    x = np.array([1., 0., 0.])
    axes = np.stack([x, np.cross(z, x), z])
    settings = list(product((-.2, 0., .2), repeat=3))
    moves = np.asarray(settings) @ axes
    transforms = [fcl.Transform(np.eye(3), d) for d in moves]
    screw_moves = moves - np.outer(moves @ z, z)
    screw_transforms = [fcl.Transform(np.eye(3), d) for d in screw_moves]
    groups, models, fixed, bounds, parents = {}, {}, {}, {}, {}

    def index(key, vertices, faces, parent):
        models[key] = mesh(vertices, faces)
        fixed[key] = fcl.CollisionObject(models[key])
        bounds[key] = np.stack([vertices.min(0), vertices.max(0)])
        parents[key] = parent

    # The plate is not a moving fixture. External obstructions include other
    # fixtures' stationary pins and nominal shims, but never our own hardware.
    for name, shape in hardware.items():
        match = re.fullmatch(r'(F\d+_(?:SUPPORT|CLAMP|EARBACK|EARCLAMP|SIDE\d+|REST\d+))_(.+)', name)
        if not match:
            raise ValueError('unassigned hardware: ' + name)
        prefix, suffix = match.groups()
        vertices, faces = shape.tessellate(.003, .035) if suffix == 'PAD' else shape.tessellate(.025, .08)
        index(name, np.array([p.toTuple() for p in vertices]), np.asarray(faces), prefix)
        if not suffix.startswith(('PIN', 'SHIM_')):
            groups.setdefault(prefix, []).append((name, suffix.startswith('M8_')))

    pv, pt, owner = (np.asarray(study[k]) for k in ('pv', 'pt', 'owner'))
    for i in np.unique(owner):
        ids, local = np.unique(pt[owner == i].ravel(), return_inverse=True)
        index(int(i), pv[ids], local.reshape(-1, 3), None)

    from locator43 import _sweeps
    paths=[]
    for zone in study['zones']:
        for leg,(swept,box) in enumerate(_sweeps(local_gun,gt,[zone],mesh)):
            key='GUN_'+zone['id']+'_'+str(leg)
            fixed[key]=swept
            bounds[key]=box
            parents[key]=None
            paths.append(key)
    keys = list(bounds)
    boxes = np.array(list(bounds.values()))
    checks = 0
    rows = []
    expected_groups = sum(2 + len(s.get('locators', [])) + len(s.get('rests', []))
                          for s in report['stations'] + report.get('ears', []))
    if len(groups) != expected_groups:
        raise ValueError(('mount coverage', len(groups), expected_groups))
    for prefix, members in groups.items():
        own = int(prefix.split('_')[0][1:])
        pad = prefix + '_PAD'
        if own not in fixed or pad not in fixed:
            raise ValueError(('missing pad or JT target', prefix))
        events = [[] for _ in settings]
        gaps = []
        for name, screw in members:
            lo, hi = bounds[name]
            near = np.flatnonzero(np.all((boxes[:, 1] >= lo - .201) &
                                         (boxes[:, 0] <= hi + .201), axis=1))
            near = [keys[i] for i in near if parents[keys[i]] != prefix and
                    not (name == pad and keys[i] == own)]
            if not near and name != pad:
                continue
            for j, tr in enumerate(screw_transforms if screw else transforms):
                moved = fcl.CollisionObject(models[name], tr)
                delta = screw_moves[j] if screw else moves[j]
                if name == pad:
                    gaps.append(_gap(moved, fixed[own]))
                for other in near:
                    a, b = bounds[other]
                    if np.any(hi + delta < a) or np.any(lo + delta > b):
                        continue
                    checks += 1
                    if _overlap(moved, fixed[other]):
                        events[j].append([name, other])
        assert len(gaps) == len(settings)
        rows.append(dict(mount=prefix, pad_target=own, pad_gap_mm=gaps,
                         pad_surface_intersection=[j for j, g in enumerate(gaps) if g == 0],
                         pad_gap_above_001mm=[j for j, g in enumerate(gaps) if g > .001],
                         unexpected=[dict(setting=j, pairs=e) for j, e in enumerate(events) if e]))
    result = dict(tag=tag, release=False, axes=axes.tolist(), local_mm=settings,
                  nominal=settings.index((0., 0., 0.)), mounts=len(rows), cases=len(rows)*len(settings),
                  gun_paths=paths,external_tests=checks, unexpected_cases=sum(len(r['unexpected']) for r in rows),
                  unexpected_mounts=[r['mount'] for r in rows if r['unexpected']], rows=rows,
                  limits=['Discrete settings, one closed mounting unit at a time. Not simultaneous or swept travel.',
                          'Triangle surfaces and straight torch prism boundaries only. No containment, robot or loading test.',
                          'Pad vs intended owner kept separate. Zero gap may mean penetration. Opening is not seating.',
                          'Fixed pins and nominal spacer envelope. M8 heads follow in-plane shift. Liner outer envelope translates.',
                          'Plate and own internal joints excluded. See the separate mounting interface audit.'])
    (out / (tag + '-travel65.json')).write_text(json.dumps(result, allow_nan=False))
    return result
