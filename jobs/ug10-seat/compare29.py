"""Independent R29 world-space diagnostic. Keep original JT arrays on the runner."""
from collections import defaultdict
from itertools import permutations
import json
import math
import os
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree


def _source(tag, role):
    kind = "product" if role == "PRODUCT_JT_REFERENCE" else "torch"
    return Path(os.environ["RUNNER_TEMP"]) / "weld2" / f"{tag}-{kind}-world29.npz"


def capture(tag, role, verts, tris):
    # Called before deduplication, zero-area filtering or STEP serialization.
    np.savez(_source(tag, role), role=role, xyz=np.asarray(verts, dtype=np.float64),
             tri=np.asarray(tris, dtype=np.int64))


def _areas(p):
    return np.linalg.norm(np.cross(p[:, 1]-p[:, 0], p[:, 2]-p[:, 0]), axis=1)/2


def _top(values):
    return np.argsort(-np.abs(values))[:8]


def _pair(a, b, tol):
    """Match vertex sets, independent of traversal order and preserving multiplicity."""
    if not len(a) or not len(b):
        return []
    tree = cKDTree(b.mean(axis=1))
    found = tree.query_ball_point(a.mean(axis=1), tol*1.001)
    order = np.array(list(permutations(range(3))))
    pairs = []
    occupied = set()
    # Prefer unique candidates. Ambiguous duplicates cannot inflate the match count.
    for i in sorted(range(len(a)), key=lambda x:len(found[x])):
        best = None
        for j in found[i]:
            if j in occupied:
                continue
            dif = b[j][order]-a[i]
            d = np.einsum('ijk,ijk->ij', dif, dif).max(axis=1)
            u = int(d.argmin())
            if d[u] <= tol*tol and (best is None or d[u]<best[0]):
                best = (d[u], j, u)
                if not d[u]:
                    break
        if best is not None:
            d2, j, u = best
            occupied.add(j)
            pairs.append((i, j, math.sqrt(d2), order[u].tolist()))
    return pairs


class Probe:
    def __init__(self, path, meta):
        self.path = Path(path)
        self.tag = self.path.name.split('-')[0]
        self.refs = meta["reference_facets"]
        self.faces = defaultdict(list)
        self.total = defaultdict(float)

    def add(self, role, shape):
        self.total[role] += shape.Area()
        for f in shape.Faces():
            self.faces[role].append(([v.toTuple() for v in f.Vertices()], f.Area()))

    def _compare(self, role):
        with np.load(_source(self.tag, role), allow_pickle=False) as raw:
            assert str(raw["role"]) == role
            xyz = raw["xyz"][raw["tri"]]
        a0 = _areas(xyz)
        valid = np.flatnonzero(a0>0)
        src = xyz[valid]
        sa = a0[valid]
        faces = self.faces[role]
        ids = np.array([i for i,(v,_) in enumerate(faces) if len(v)==3],dtype=int)
        other = [i for i,(v,_) in enumerate(faces) if len(v)!=3]
        dst = np.asarray([faces[i][0] for i in ids],dtype=float).reshape(-1,3,3)
        da = _areas(dst)
        fa = np.array([faces[i][1] for i in ids])
        tol = 1.e-7
        matches = _pair(src,dst,tol)
        i = np.array([m[0] for m in matches],dtype=int)
        j = np.array([m[1] for m in matches],dtype=int)
        distances = np.array([m[2] for m in matches])
        missing = np.setdiff1d(np.arange(len(src)),i)
        extra = np.setdiff1d(np.arange(len(dst)),j)
        # Area decomposition is signed. Each item is disjoint, even for missing faces.
        matched_delta = da[j]-sa[i]
        integration = fa-da
        nontri = math.fsum(faces[h][1] for h in other)
        pieces = dict(unmatched_source=-math.fsum(sa[missing]),
                      unmatched_import=math.fsum(da[extra]),
                      matched_vertex_displacement=math.fsum(matched_delta),
                      face_area_minus_vertex_area=math.fsum(integration),
                      nontriangular_import=nontri,
                      aggregate_minus_sum_faces=self.total[role]-math.fsum(f[1] for f in faces))
        delta = self.total[role]-math.fsum(sa)
        return dict(source_faces=len(xyz),zero_area_source=len(xyz)-len(src),
            imported_faces=len(faces),nontriangular=len(other),matched=len(matches),
            unmatched_source=len(missing),unmatched_import_triangles=len(extra),
            max_matched_vertex_error_mm=float(distances.max()) if len(distances) else None,
            max_matched_area_error_mm2=float(np.abs(matched_delta).max()) if len(matches) else None,
            source_area_mm2=math.fsum(sa),imported_area_mm2=self.total[role],
            area_delta_mm2=delta,area_terms_mm2=pieces,
            residual_mm2=delta-math.fsum(pieces.values()),
            face_area_error_limit_mm2=1.e-8,
            faces_above_area_error_limit=int(np.count_nonzero(np.abs(integration)>1.e-8)),
            largest_face_differences=[dict(import_id=int(ids[h]),vertices=dst[h].tolist(),
                cross_area_mm2=float(da[h]),face_area_mm2=float(fa[h])) for h in _top(integration)],
            largest_matched_displacements=[dict(source_id=int(valid[i[h]]),import_id=int(ids[j[h]]),
                source=src[i[h]].tolist(),observed=dst[j[h]][matches[h][3]].tolist(),
                error_mm=float(distances[h])) for h in _top(distances)],
            missing_examples=[dict(source_id=int(valid[h]),vertices=src[h].tolist())
                              for h in missing[_top(sa[missing])]],
            extra_examples=[dict(import_id=int(ids[h]),vertices=dst[h].tolist())
                            for h in extra[_top(da[extra])]],
            nontriangular_examples=[dict(import_id=h,vertices=faces[h][0][:8]) for h in other[:8]])

    def finish(self):
        report = dict(release=False,coordinate_tolerance_mm=1.e-7,
                      scope="Unordered world-space triangle vertices, no winding or topology test. "
                            "One-to-one greedy pairing; unmatched geometry is unverified. "
                            "Indices start at zero within each named group.",
                      roles={key:self._compare(key) for key in self.refs})
        self.path.with_suffix('.triangles.json').write_text(
            json.dumps(report,indent=2,allow_nan=False),encoding="utf-8")
        return report
