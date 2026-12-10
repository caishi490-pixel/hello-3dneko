# SPDX-License-Identifier: Apache-2.0
"""Virtual boundary-edge pairing and eyelid relaxation in calibrated 3-D coordinates."""
from dataclasses import dataclass
from itertools import product

import numpy as np
from .pose_settings import signed_distance


def _boundary_matches(xyz, halfedges, counts, normals, tolerance):
    """Count all geometrical competitors before checking winding or normals."""
    boundary = np.flatnonzero(counts == 1)
    matches = np.full(len(counts), -1, dtype=int)
    hits = np.zeros(len(counts), dtype=int)
    reverse_only = np.zeros(len(counts), dtype=bool)
    blocked_interiors = np.zeros(len(counts), dtype=bool)
    if not len(boundary):
        return matches, hits, blocked_interiors
    a, b = xyz[halfedges[:, 0]], xyz[halfedges[:, 1]]
    # Matching endpoints imply matching midpoints within tolerance. Search adjacent
    # cells too; the hash only narrows the search, actual 3-D distances decide.
    cell_size = max(tolerance, np.ptp(xyz, axis=0).max()*np.finfo(float).eps*8)
    cells = np.floor(((a+b)*.5 - xyz.min(axis=0))/cell_size).astype(np.int64)
    primes = np.array([73856093, 19349663, 83492791], dtype=np.int64)
    keys = cells @ primes
    order = keys.argsort()
    sorted_keys = keys[order]
    tol2 = tolerance*tolerance

    def close(points, other_points):
        diff = points-other_points
        return np.einsum("ij,ij->i", diff, diff) <= tol2

    # Process candidate pairs in batches so UV islands can have many split edges.
    for shift in product((-1, 0, 1), repeat=3):
        search = keys[boundary] + np.dot(shift, primes)
        lo = np.searchsorted(sorted_keys, search)
        hi = np.searchsorted(sorted_keys, search, side="right")
        occupied = np.flatnonzero(hi > lo)
        sizes = (hi-lo)[occupied]
        chunks = np.flatnonzero(np.diff(np.cumsum(sizes)//65536)) + 1
        for batch in np.split(occupied, chunks):
            if not len(batch):
                continue
            sizes = (hi-lo)[batch]
            query = np.repeat(batch, sizes)
            # Expand each query's [lo, hi) slice of the spatially sorted edge IDs.
            first = np.repeat(np.cumsum(sizes)-sizes, sizes)
            others = order[lo[query]+np.arange(len(query))-first]
            owners = boundary[query]
            forward = close(a[owners], a[others]) & close(b[owners], b[others])
            reverse = close(a[owners], b[others]) & close(b[owners], a[others])
            found = (owners != others) & (forward | reverse)
            src, dst = owners[found], others[found]
            np.add.at(hits, src, 1)
            blocked_interiors[dst[counts[dst] > 1]] = True
            # Entries with multiple hits are discarded below regardless of order.
            matches[src] = dst
            reverse_only[src] = (reverse & ~forward)[found]
    candidate = boundary[(hits[boundary] == 1) & reverse_only[boundary]]
    other = matches[candidate]
    valid = ((counts[other] == 1) & (hits[other] == 1) & (matches[other] == candidate)
             & reverse_only[other] & (np.einsum("ij,ij->i", normals[candidate], normals[other]) >= -.5)
             & (np.linalg.norm(normals[candidate], axis=1) > 0)
             & (np.linalg.norm(normals[other], axis=1) > 0))
    result = np.full_like(matches, -1)
    result[candidate[valid]] = other[valid]
    return result, hits, blocked_interiors


@dataclass
class LidSurface:
    points: np.ndarray      # one neutral position per virtual vertex
    group: np.ndarray       # original vertex -> virtual vertex
    group_size: np.ndarray
    neighbors: np.ndarray   # deduplicated undirected edges on the virtual surface
    locked: np.ndarray      # skip relaxation on unresolved/open boundaries
    edges: np.ndarray       # original mesh edges for independent boundary measurements
    pairs: np.ndarray       # original vertex pairs corresponding to accepted seams
    stats: dict

    @classmethod
    def from_loops(cls, xyz, loop_vertices, face_starts, tolerance):
        """Build once per object; polygon loops supply oriented halfedges even on n-gons."""
        if not np.isfinite(tolerance) or tolerance <= 0:
            raise ValueError("lid seam tolerance must be finite and positive")
        xyz = np.asarray(xyz, dtype=float)
        verts = np.asarray(loop_vertices, dtype=int)
        starts = np.asarray(face_starts, dtype=int)
        if not len(starts):
            empty = np.empty((0,2), dtype=int)
            return cls(xyz, np.arange(len(xyz)), np.ones(len(xyz), dtype=int), empty,
                       np.ones(len(xyz), bool), empty, empty, {"boundary_edges":0, "paired_edges":0,
                       "ambiguous_edges":0, "locked_boundary_edges":0})
        lengths = np.diff(np.r_[starts, len(verts)])
        ends = np.roll(verts, -1)
        ends[starts+lengths-1] = verts[starts]
        directed = np.column_stack((verts, ends))
        edges, first, counts = np.unique(np.sort(directed, axis=1), axis=0, return_index=True, return_counts=True)
        oriented = directed[first]
        face_id = np.repeat(np.arange(len(starts)), lengths)
        origin = xyz[verts[starts]][face_id]
        normals = np.add.reduceat(np.cross(xyz[verts]-origin, xyz[ends]-origin), starts, axis=0)
        norms = np.linalg.norm(normals, axis=1)
        normals /= np.where(norms > 0, norms, 1)[:, None]
        match, hits, blocked_interiors = _boundary_matches(xyz, oriented, counts, normals[face_id[first]], tolerance)
        source = np.flatnonzero(match > np.arange(len(match)))
        other = match[source]
        pairs = np.column_stack((oriented[source].ravel(), oriented[other, ::-1].ravel()))
        pairs = np.unique(np.sort(pairs[pairs[:,0] != pairs[:,1]], axis=1), axis=0)
        parent = np.arange(len(xyz))
        def root(v):
            while parent[v] != v:
                parent[v] = parent[parent[v]]
                v = parent[v]
            return v
        for i,j in pairs:
            ri, rj = root(i), root(j)
            parent[max(ri,rj)] = min(ri,rj)
        for i in np.flatnonzero(parent != np.arange(len(parent))):
            parent[i] = root(i)
        _, group, size = np.unique(parent, return_inverse=True, return_counts=True)
        points = np.column_stack([np.bincount(group, weights=v)/size for v in xyz.T])
        unresolved = blocked_interiors | (counts > 2) | ((counts == 1) & (match < 0))
        locked = np.zeros(len(size), dtype=bool)
        locked[group[edges[unresolved].ravel()]] = True
        neighbors = np.unique(np.sort(group[edges], axis=1), axis=0)
        neighbors = neighbors[neighbors[:,0] != neighbors[:,1]]
        stats = dict(boundary_edges=int((counts == 1).sum()), paired_edges=len(source),
                     ambiguous_edges=int(((counts == 1) & (hits > 1)).sum()),
                     locked_boundary_edges=int(unresolved.sum()))
        return cls(points, group, size, neighbors, locked, edges, pairs, stats)

    def blink_delta(self, weight, depth_offset, lid_drop, width, rig):
        """Compute all three components on the virtual graph and scatter one delta per group."""
        w = np.ones(len(self.points))
        np.minimum.at(w, self.group, weight)  # an invisible or frozen twin pins its group
        delta = np.zeros_like(self.points)
        delta[:,2] = w * np.bincount(self.group, weights=depth_offset)/self.group_size
        iterations = rig.get("lid_smoothing_iterations", 16)
        movable = (w > 0) & ~self.locked
        if iterations and movable.any():
            a, b = self.neighbors.T
            starts, ends = np.r_[a,b], np.r_[b,a]
            use = movable[starts]
            moved = np.flatnonzero(movable)
            indices, ends = np.searchsorted(moved, starts[use]), ends[use]
            degree = np.bincount(indices, minlength=len(moved))
            relax = (.45*w[moved]*(degree > 0))[:,None]
            current = self.points + delta
            for _ in range(iterations):
                mean = np.column_stack([np.bincount(indices, weights=v[ends], minlength=len(moved))
                                        for v in current.T]) / np.maximum(degree[:,None], 1)
                current[moved] += relax*(mean-current[moved])
            delta[moved] = current[moved] - self.points[moved]
        lateral = width*rig.get("lid_smoothing_xy_eye_width", .0075)
        depth = width*rig["flatten_eye_depth_limit"]
        delta[:,:2] = np.clip(delta[:,:2], -lateral, lateral)
        delta[:,2] = np.clip(delta[:,2], -depth, depth)
        delta[:,1] += w*lid_drop
        return delta[self.group]


def seam_measurement(xyz, delta, pairs):
    if not len(pairs):
        return {"vertex_pairs":0, "max_delta_difference":None, "max_added_gap":None}
    a,b = pairs.T
    before = xyz[a]-xyz[b]
    diff = delta[a]-delta[b]
    growth = np.linalg.norm(before+diff, axis=1)-np.linalg.norm(before, axis=1)
    return dict(vertex_pairs=len(a), max_delta_difference=float(np.linalg.norm(diff, axis=1).max()),
                max_added_gap=max(0., float(growth.max())))


def boundary_probes(xyz, edges, visible, doc, object_name):
    """Original vertices inside each region and visible mesh edges crossing its outline."""
    regions = [(item["name"], item["geometry"], None, item["polygon"]) for item in doc["protected"]
               if "objects" not in item or object_name in item["objects"]]
    for side, eye in doc["eyes"].items():
        for i, ring in enumerate(eye.get("geometry", {}).get("fixed_regions", [])):
            regions.append((f"{side}.fixed_regions[{i}]", "freeze", "Blink"+side, ring))
    probes = []
    for name, role, key, ring in regions:
        inside = signed_distance(xyz[:,0], xyz[:,1], ring) >= 0
        a,b = edges.T
        crossing = edges[(inside[a] != inside[b]) & visible[a] & visible[b]]
        members = np.flatnonzero(inside & visible)
        probes.append((key, members, crossing,
                       dict(name=name, geometry=role, visible_vertices=len(members),
                            crossing_edges=len(crossing), poses={})))
    return probes


def audit_shape_geometry(name, xyz, delta, pairs, probes, span, precision):
    errors = []
    seam = None
    if name.startswith("Blink"):
        seam = seam_measurement(xyz, delta, pairs)
        if seam["vertex_pairs"] and seam["max_delta_difference"] > precision:
            errors.append(name + " splits a paired seam")
    for key, members, crossing, report in probes:
        if key is not None and key != name:
            continue
        a,b = crossing.T
        jump = float(np.max(np.linalg.norm(delta[a]-delta[b], axis=1))/span) if len(a) else None
        inside = float(np.max(np.linalg.norm(delta[members], axis=1))) if len(members) else None
        report["poses"][name] = dict(max_boundary_delta_eye_width=jump, max_inside_delta_chart=inside)
        if report["geometry"] == "freeze" and inside is not None and inside > precision:
            errors.append(name + " moves frozen region " + report["name"])
    return seam, errors
