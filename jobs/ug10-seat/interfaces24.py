"""R24 conservative assembly census, in mm. This is not an approval gate."""
import itertools
import json
import math
import re
import cadquery as cq
import numpy as np
from OCP.TopAbs import TopAbs_REVERSED
from OCP.BRepAdaptor import BRepAdaptor_Surface


def _cylinders(s):
    for f in s.Faces():
        if f.geomType() != 'CYLINDER':
            continue
        c = BRepAdaptor_Surface(f.wrapped).Cylinder()
        d = np.asarray(c.Axis().Direction().Coord())
        p = np.asarray(c.Location().Coord())
        if d[np.argmax(abs(d))] < 0:
            d = -d
        origin = p - d * (d @ p)
        ends = [float(d @ np.array(v.toTuple())) for v in f.Vertices()]
        if len(ends) < 2 or max(ends)-min(ends) < .01:
            continue
        yield (f.wrapped.Orientation() == TopAbs_REVERSED, 2*c.Radius(),
               d, origin, min(ends), max(ends))


def _match(a, b):
    return (abs(a[2] @ b[2]) > 1-1.e-10 and
            np.linalg.norm(a[3]-b[3]) <= .01 and
            min(a[5], b[5])-max(a[4], b[4]) > .01)


def _adjustment(tag, solids, out):
    # Probe the actual gap at the reported datum centre, including foreign
    # bodies. A dimension on a drawing or a shim name alone is insufficient.
    path = out / (tag+'-clamp23.json')
    records = {}
    for row in (json.loads(path.read_text())['feet'] if path.exists() else []):
        k = row['foot']
        try:
            axis = row['normal'].lower()
            w = 'xyz'.index(axis)
            b = solids[k].BoundingBox()
            side = axis == 'y'
            plane = getattr(b, axis+('max' if side else 'min'))
            base = solids[row['frame']].BoundingBox()
            datum = getattr(base, axis+('max' if side else 'min'))
            gap = (datum-plane) if side else (plane-datum)
            origin = list(row['centre'])
            origin.insert(w, min(plane, datum)+.001)
            direction = [0., 0., 0.]
            direction[w] = 1.
            if gap <= .002:
                raise ValueError('no gap')
            probe = cq.Solid.makeCylinder(.25, gap-.002, tuple(origin), tuple(direction))
            blockers = []
            for n, s in solids.items():
                bb = s.BoundingBox()
                if all(getattr(bb,a+'min') <= origin[i]+direction[i]*gap+.25 and
                       getattr(bb,a+'max') >= origin[i]-.25 for i,a in enumerate('xyz')):
                    if s.intersect(probe).Solids():
                        blockers.append(n)
            shims = {n[-1]:getattr(solids[n].BoundingBox(), n[-1].lower()+'len')
                     for n in row['shim']}
            records[k] = dict(normal=axis.upper(), gap_mm=gap, shims_mm=shims,
                              probe_blocked_by=blockers,
                              nominal_dimensions_only=(not blockers and abs(gap-3)<.001
                                  and set(shims)==set('XYZ')-{axis.upper()}
                                  and all(abs(v-3)<.001 for v in shims.values())),
                              adjustment_travel_verified=False)
        except Exception as e:
            records[k] = dict(error=str(e)[:180])
    return records


def audit(tag, solids, out):
    boxes = {k:v.BoundingBox() for k,v in solids.items()}
    errors, contacts, bores, hardware = [], [], {}, {}
    adj = _adjustment(tag, solids, out)
    nuts = [k for k in solids if re.search(r'nut|螺母', k, re.I)]
    for k, s in solids.items():
        try:
            features = list(_cylinders(s))
            bores[k] = [c for c in features if c[0]]
            kind = ('bolt' if re.search(r'm8(?![0-9])|bolt|screw|螺栓', k, re.I)
                    else 'pin' if re.search(r'pin|dowel|定位销', k, re.I) else '')
            if kind:
                hardware[k] = (kind, [c for c in features if not c[0] and abs(c[1]-8)<=.05])
        except Exception as e:
            errors.append([k,str(e)[:180]])
    # The shank must overlap each bore axially. Merely sharing an axis or
    # touching the head of a screw is insufficient.
    candidates = {}
    for key, (kind, shanks) in hardware.items():
        for shaft in shanks:
            hosts = {k:[h[1] for h in holes if _match(shaft,h)]
                     for k,holes in bores.items() if k != key}
            for a,b in itertools.combinations([k for k,h in hosts.items() if h],2):
                pair = tuple(sorted((a,b)))
                pins, bolts = candidates.setdefault(pair, (set(),set()))
                if kind == 'pin':
                    if all(any(abs(d-8)<=.05 for d in hosts[k]) for k in pair):
                        pins.add(key)
                else:
                    for thru, tap in ((a,b),(b,a)):
                        if (any(8.3<=d<=10.01 for d in hosts[thru]) and
                                any(6.6<=d<=7.2 for d in hosts[tap])):
                            bolts.add((key,thru,tap))
    linked = set()
    for a,b in itertools.combinations(sorted(solids),2):
        aa,bb = boxes[a],boxes[b]
        if any(getattr(u,t+'min') > getattr(v,t+'max')+.001
               for u,v in ((aa,bb),(bb,aa)) for t in 'xyz'):
            continue
        try:
            gap = float(solids[a].distance(solids[b]))
            if not math.isfinite(gap) or gap<0:
                raise ValueError('invalid distance')
        except Exception as e:
            errors.append([a,b,str(e)[:180]])
            continue
        if gap > .001:
            continue
        linked.update((a,b))
        pins, bolts = candidates.get((a,b),(set(),set()))
        missing = ['joint_kind_and_scope','pin_fit_and_depth','M8_thread_engagement',
                   'nut_free_confirmation','independent_XYZ_setting_and_locking']
        if len(pins)!=2:
            missing.append('two_distinct_D8_pin_candidates')
        if not bolts:
            missing.append('M8_through_to_tap_pilot_candidate')
        refs = [k for k in adj if any(n==k or n.startswith(k+'_ADJ_') for n in (a,b))]
        if not any(adj[k].get('nominal_dimensions_only') for k in refs):
            missing.append('local_three_axis_3mm_evidence')
        contacts.append(dict(pair=[a,b],distance_mm=gap,D8_candidates=sorted(pins),
                             M8_candidate_bolt_through_pilot=sorted(bolts),
                             adjustment_refs=refs,unverified=missing))
    report=dict(tag=tag,release=False,parts=len(solids),pairs=len(solids)*(len(solids)-1)//2,
                contacts=contacts,contact_count=len(contacts),unverified_contacts=len(contacts),
                no_detected_contact=sorted(set(solids)-linked),errors=errors,
                nut_name_candidates=nuts,adjustment=adj,
                scope=['All nominal solid contacts within 0.001 mm, including moving pairs and hardware.',
                       'Classify each joint before applying fastener requirements. No exemptions inferred.',
                       'Cylinder sizes and names only screen candidates. Partial cylinders, pilot bores and smooth shanks cannot prove fits or threads.',
                       'Central 0.5 mm diameter probe plus two lateral shim thicknesses do not validate travel, load or retention.'])
    (out/(tag+'-r24-interfaces.json')).write_text(json.dumps(report,allow_nan=False,indent=2))
    return report
