"""R32 tube air-cylinder installation study. Dimensions in mm."""
import itertools
import math


def run(cq, solids, read, out):
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib

    def bounds(s):
        b = Bnd_Box()
        BRepBndLib.AddOptimal_s(s.wrapped, b, False, False)
        return b.Get()

    def meet(a, b):
        return all(a[i] < b[i+3]-1e-7 and b[i] < a[i+3]-1e-7 for i in range(3))

    archive = read('tube-airtac24')
    candidates = [r for r in archive['cylinders'] if r.get('candidate')]
    assert len(candidates) == 5
    replaced = {r['source'][k] for r in candidates for k in ('barrel', 'ram')}
    assert len(replaced) == 10 and replaced.issubset(solids)
    fixed = {k: s for k, s in solids.items() if k not in replaced}
    bb = {k: bounds(s) for k, s in fixed.items()}
    result = dict(release=False, catalog=archive['source'], removed=sorted(replaced),
                  preserved=len(fixed), rows=[], cross_hits=[],
                  assumptions=[
                      'Positive displacement follows original retract axis. Input front planes inferred from R31.',
                      'Envelope uses published trial box, not a pneumatic solid. All non-replaced fixture members retained.',
                      '3 mm minimum spacer and residual coupling reserve are layout assumptions. Actual coupler and mount not selected.',
                      'Full catalog stroke reserved at the coaxial interface. Product, gun, hoses, guide plate and downstream moving members need separate motion checks.',
                      'Adapter lands are geometric loads paths only. Fastening, tolerances, sealing, structural and anti-drop performance unverified.',
                      'Fixture must be rebuilt. Do not purchase or manufacture from this study.'])
    installed = {}

    def hits(s, others, boxes):
        box = bounds(s)
        found = {}
        for k, other in others.items():
            if not meet(box, boxes[k]):
                continue
            vol = sum(abs(p.Volume()) for p in s.intersect(other).Solids())
            if not math.isfinite(vol):
                raise ValueError('nonfinite common volume')
            if vol > 1e-6:
                found[k] = vol
        return found

    def plan(c, row):
        old = c['source']
        name = old['barrel']
        stem = name.rsplit('_', 1)[0] + '_'
        axis = tuple(old['retract_axis'])
        i = next(n for n, d in enumerate(axis) if d)
        sign = axis[i]
        assert abs(sign) == 1 and sum(map(abs, axis)) == 1
        base = c['front_assumption_mm']
        vertical = bool(old.get('lift_by_extension'))
        land = stem + ('gland' if vertical else 'post')
        output = old.get('linked_output') or stem + ('stem' if i == 1 else 'screw')
        flange = stem + 'flange' if vertical else None
        lo, hi = c['trial_box_mm']
        dims = [b-a for a, b in zip(lo, hi)]
        length = dims[i]

        def pt(t):
            return tuple(x+d*t for x, d in zip(base, axis))

        def span(box):
            return sorted(sign*(v-base[i]) for v in (box[i], box[i+3]))

        def body(t, extra=0.):
            origin = [v+d*t for v, d in zip(lo, axis)]
            size = dims[:]
            size[i] += extra
            if sign < 0:
                origin[i] -= extra
            return cq.Solid.makeBox(*size, tuple(origin))

        def rod(a, b, radius):
            return cq.Solid.makeCylinder(radius, b-a, pt(a), axis)

        def sleeve(a, b, outer, inner):
            return rod(a,b,outer).cut(rod(a-.1,b+.1,inner))

        face = span(bb[land])[1]
        end = span(bb[output])[1]
        stroke = float(c['stroke_mm'])
        retract = 0 if vertical else stroke
        linkage = max(old['rod_mm'], c['catalog']['D']) / 2
        support_radius = 15 if vertical else 10
        start = max(0., face+3., end+retract+3.)
        limit = 65.
        if vertical:
            rear = span(bb[flange])[0]
            limit = rear-length-3.
        row.update(land=land, retained_output=output, support_face=face, rod_end=end,
                   axis=axis, trial_start=start, trial_limit=limit, full_stroke=stroke,
                   original_overlap=hits(body(0.),fixed,bb))
        if start >= limit:
            row['failure'] = 'insufficient axial room for supported installation'
            return

        # Subtract the projections of connected obstacle volumes inside the
        # swept prism. A complete connected volume projects to an interval.
        free = [(start, limit)]
        sweep = body(start, limit-start)
        sb = bounds(sweep)
        forbidden = []
        for k, s in fixed.items():
            if not meet(sb, bb[k]):
                continue
            for piece in sweep.intersect(s).Solids():
                a, b = span(bounds(piece))
                a -= length+.001
                b += .001
                forbidden.append([k,a,b])
                free = [(l,h) for x,y in free for l,h in ((x,min(y,a)),(max(x,b),y)) if l<h]
        row.update(blocked=forbidden, body_intervals=free)
        row['rejected'] = []
        for a,b in free:
            # Bound the whole interval. Forward sleeve and rod have maximum
            # length at b, rear sleeve at a. No sampling of intermediate poses.
            volumes = {'BOX': body(a,b-a),
                       'SPACER': sleeve(face,b,support_radius,linkage+.5),
                       'ROD': rod(end,b,linkage)}
            if vertical:
                volumes['PEDESTAL'] = rod(a+length,rear,18.)
            collisions = {k:h for k,v in volumes.items() if (h:=hits(v,fixed,bb))}
            if collisions:
                row['rejected'].append(dict(interval=[a,b],hits=collisions))
                continue
            d = math.ceil(a*2)/2
            if d>b:
                d = (a+b)/2
            pieces = {'BOX':body(d),'SPACER':sleeve(face,d,support_radius,linkage+.5),
                      'ROD':rod(end,d,linkage)}
            if vertical:
                pieces['PEDESTAL'] = rod(d+length,rear,18.)
            touches = {'front':pieces['SPACER'].distance(fixed[land]),
                       'rod':pieces['ROD'].distance(fixed[output]),
                       'spacer_to_box':pieces['BOX'].distance(pieces['SPACER']),
                       'rod_to_box':pieces['ROD'].distance(pieces['BOX'])}
            if vertical:
                touches.update(rear=pieces['PEDESTAL'].distance(fixed[flange]),
                               pedestal_to_box=pieces['PEDESTAL'].distance(pieces['BOX']))
            conflicts = {k:h for k,v in pieces.items() if (h:=hits(v,fixed,bb))}
            for (n,s),(m,t) in itertools.combinations(pieces.items(),2):
                if hits(s,{m:t},{m:bounds(t)}):
                    conflicts[n+'/'+m]='self intersection'
            if max(touches.values())>1e-5 or conflicts or not all(q.isValid() for q in pieces.values()):
                row['rejected'].append(dict(interval=[a,b],touches=touches,conflicts=conflicts))
                continue
            row.update(checked_interval=[a,b],offset=d,front=pt(d),rod_extension=d-end,
                       shortest_link=d-end-retract,longest_link=d-end+(stroke if vertical else 0.),
                       spacer=d-face, pedestal=rear-length-d if vertical else None,
                       contacts_mm=touches,nominal_hits=conflicts)
            installed[name]={name+'_R32_'+key:val for key,val in pieces.items()}
            return
        row['failure']='no entire supported interval certified within search range'

    for c in candidates:
        row=dict(barrel=c['source']['barrel'],candidate=c['candidate'])
        result['rows'].append(row)
        try:
            plan(c,row)
        except Exception as exc:
            row['failure']=type(exc).__name__+': '+str(exc)[:180]
    for first, second in itertools.combinations(installed.values(), 2):
        boxes={n:bounds(v) for n,v in second.items()}
        for key,s in first.items():
            collisions=hits(s,second,boxes)
            if collisions:
                result['cross_hits'].append([key,collisions])
    result.update(fitted=len(installed),pair_checks=math.comb(len(installed),2))
    if len(installed)==5 and not result['cross_hits']:
        path=out/'tube-R36-AIRTAC-SPACE-ONLY.stp'
        study=cq.Assembly(name='FIXTURE_WITH_TRIAL_ENVELOPES_NOT_OEM')
        for key,q in fixed.items():
            study.add(q,name=key)
        for group in installed.values():
            for key,q in group.items():
                study.add(q,name=key,color=cq.Color(1.,.55,.15))
        study.export(str(path),exportType='STEP')
        imported=cq.importers.importStep(str(path)).solids().vals()
        expected=list(fixed.values())+[q for group in installed.values() for q in group.values()]
        result['reimport'] = dict(count=len(imported),expected=len(expected),
            valid=len(imported)==len(expected) and all(q.isValid() for q in imported),
            volume_delta=abs(sum(q.Volume() for q in imported)-sum(q.Volume() for q in expected)))
    return result
