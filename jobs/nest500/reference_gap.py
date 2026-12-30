"""Measure the two reference boards in the converted sample, in drawing units."""
from collections import Counter, defaultdict
from itertools import combinations

from ezdxf.path import make_path
from shapely import LineString, Polygon, box, polygonize_full, set_precision, union_all
from shapely.strtree import STRtree


FRAMES = (('85D', '85E', '85F', '860', '861'),
          ('939', '93A', '93B', '93C', '93D'))
EPS = 1.e-5
FLAT = .001


def _curve(entity):
    pts = [(p.x, p.y) for p in make_path(entity).flattening(FLAT, 12)]
    return LineString(pts) if len(pts) > 1 else None


def _mm(x):
    return round(float(x), 6)


def _hist(seq):
    return dict(sorted(Counter(f'{v:.3f}' for v in seq).items()))


def _contours(records, grid):
    # Seek closed drawing loops without manufacturing bridges. No inner
    # dimensions, title frames or common-line kerf compensation are created.
    groups = defaultdict(list)
    by_layer = Counter()
    curves = []
    collapsed = []
    for handle, layer, g in records:
        line = set_precision(g, grid)
        if line.is_empty:
            collapsed.append(handle)
            continue
        curves.append(line)
        groups[layer].append(line)
    for layer, lines in groups.items():
        rings, *_ = polygonize_full([union_all(lines)])
        by_layer[layer] = len(rings.geoms)
    if not curves:
        return [], dict(collapsed=collapsed)
    # Only join existing endpoints. Crossing linework must remain visible
    # as a conflict instead of creating extra polygons from noded fragments.
    rings, cuts, dangles, bad = polygonize_full(curves)
    shells = [Polygon(p.exterior) for p in rings.geoms]
    shells = [p for p in shells if p.is_valid and p.area > grid*grid]
    shells.sort(key=lambda p: (-p.area, p.bounds))
    outer = []
    nested = []
    for p in shells:
        if any(q.covers(p) for q in outer):
            nested.append(p)
        else:
            outer.append(p)
    return outer, dict(grid_mm=grid, closed_candidates=len(outer),
                       nested_loops=len(nested), layer_polygon_counts=dict(by_layer),
                       cuts=len(cuts.geoms), dangles=len(dangles.geoms),
                       invalid_rings=len(bad.geoms), collapsed=collapsed,
                       unresolved_length_mm=_mm(cuts.length+dangles.length+bad.length))


def _spacing(polys, records):
    # Shared geometry of two loops is not proof of intended common cutting.
    nearest = [None]*len(polys)
    nearest_positive = [None]*len(polys)
    common = []
    touches = []
    overlaps = []
    tree = STRtree([g for _, _, g in records])
    def put(dest, index, gap):
        if dest[index] is None or dest[index] > gap:
            dest[index] = gap
    for i, j in combinations(range(len(polys)), 2):
        a, b = polys[i], polys[j]
        gap = a.distance(b)
        for index in (i, j):
            put(nearest, index, gap)
        if gap > EPS:
            for index in (i, j):
                put(nearest_positive, index, gap)
            continue
        area = a.intersection(b).area
        if area > EPS*EPS:
            overlaps.append([i, j, _mm(area)])
            continue
        shared = a.boundary.intersection(b.boundary)
        if shared.length <= EPS:
            touches.append([i, j])
            continue
        source = []
        for ix in tree.query(shared):
            handle, layer, g = records[ix]
            length = g.intersection(shared).length
            if length > EPS:
                source.append([handle, layer, _mm(length)])
        common.append(dict(pair=[i,j], length_mm=_mm(shared.length),
                           coincident_source_segments=source))
    positive = [v for v in nearest_positive if v is not None]
    all_distances = [v for v in nearest if v is not None]
    return dict(minimum_positive_mm=_mm(min(positive)) if positive else None,
                minimum_mm=_mm(min(all_distances)) if all_distances else None,
                nearest_histogram_mm=_hist(all_distances),
                nearest_positive_histogram_mm=_hist(positive),
                common_edge_pairs=len(common), point_contact_pairs=len(touches),
                overlap_pairs=len(overlaps), common_edges=common,
                touch_pairs=touches, overlap_areas_mm2=overlaps)


def run(doc):
    frames = []
    for handles in FRAMES:
        outer, left, top, right, bottom = [_curve(doc.entitydb[h]) for h in handles]
        x, y, X, Y = outer.bounds
        assert outer.is_ring and abs(X-x-400)<EPS and abs(Y-y-500)<EPS
        l, b, r, t = left.bounds[0], bottom.bounds[1], right.bounds[2], top.bounds[3]
        assert left.bounds[2]-l<EPS and r-right.bounds[0]<EPS
        assert bottom.bounds[3]-b<EPS and t-top.bounds[1]<EPS and x<l<r<X and y<b<t<Y
        frames.append((handles,(x,y,X,Y),(l,b,r,t)))
    frame_ids = {h for row in FRAMES for h in row}
    counts = Counter()
    data = []
    skipped = Counter()
    for e in doc.modelspace():
        if e.dxf.handle in frame_ids:
            continue
        if e.dxf.layer.isdigit():
            counts[e.dxf.layer] += 1
        if e.dxftype() not in {'LINE','ARC','SPLINE','ELLIPSE','POLYLINE','LWPOLYLINE'}:
            skipped[e.dxftype()] += 1
            continue
        g = _curve(e)
        if g is None or g.length < EPS:
            skipped['degenerate'] += 1
            continue
        data.append((e.dxf.handle,e.dxf.layer,g))
    boards = []
    for handles,(x,y,X,Y),(l,b,r,t) in frames:
        extent = box(x-EPS,y-EPS,X+EPS,Y+EPS)
        inner = box(l-EPS,b-EPS,r+EPS,t+EPS)
        raw = [row for row in data if extent.covers(row[2])]
        # Count nonzero numeric layers separately. Layer 0 may contain
        # miscellaneous detail and is never treated as a part identifier.
        numeric = Counter(layer for _,layer,_ in raw if layer.isdigit() and int(layer))
        marks = [row for row in raw if row[1] in ('尺寸线','尺寸标注','FRAM')]
        lines = [row for row in raw if row[1] not in ('尺寸线','尺寸标注','FRAM')]
        polys, diagnostics = _contours(lines, EPS)
        _, sensitivity = _contours(lines, .001)
        outlines=[]
        for i,p in enumerate(polys):
            a,c,u,v = p.bounds
            outlines.append(dict(id=i,bounds_mm=list(map(_mm,p.bounds)),
                area_mm2=_mm(p.area), inside_guide=bool(inner.covers(p)),
                stock_margins_mm=list(map(_mm,[a-x,c-y,X-u,Y-v]))))
        boards.append(dict(frame=handles[0], guide_handles=list(handles[1:]),
            stock_bounds_mm=list(map(_mm,(x,y,X,Y))),stock_size_mm=[_mm(X-x),_mm(Y-y)],
            guide_bounds_mm=list(map(_mm,(l,b,r,t))),
            margins_mm=list(map(_mm,(l-x,b-y,X-r,Y-t))),
            working_size_mm=[_mm(r-l),_mm(t-b)],numeric_layers=dict(numeric),
            omitted_annotations=len(marks),line_entities=len(lines),
            crossing_guide_handles=[h for h,_,g in lines if not inner.covers(g)],
            contours=outlines,topology=diagnostics,sensitivity=sensitivity,
            spacing=_spacing(polys,lines)))
    return dict(boards=boards,release=False,unit_code=int(doc.units),
        numeric_layer_entity_counts=dict(counts),excluded_types=dict(skipped),
        curve_chord_mm=FLAT,margin_order=['left','bottom','right','top'],
        limits=['Guide envelope inferred from four lines, including extensions at the bottom right.',
                'Closed loop candidates may include border details. Open and crossing geometry has no assigned part identity.',
                'The nearest positive distance ignores touches and overlapping pairs. Do not use it as a cutting allowance.',
                'Coincident edges do not specify kerf compensation. Numeric layers alone do not determine thickness or quantity.'])
