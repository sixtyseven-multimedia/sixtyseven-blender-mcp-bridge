"""Bounded surface-pair geometry for measure and future intersection checks."""

from dataclasses import dataclass
from time import monotonic

from .protocol import BridgeError

# Configuration pending the H8.1a budget measurements. Bounded leaves keep
# candidate arrays small even when many coplanar faces overlap.
PAIR_WORK_LIMIT = 8_000_000
LEAF_SIZE = 16


@dataclass
class PairBudget:
    remaining: int = PAIR_WORK_LIMIT
    deadline: float | None = None

    def check_time(self):
        if self.deadline is not None and monotonic() >= self.deadline:
            raise BridgeError("BUDGET_EXCEEDED", "Measure request exceeds its pair time budget.", status=409)

    def consume(self, count=0):
        self.check_time()
        self.remaining -= count
        if self.remaining < 0:
            raise BridgeError("BUDGET_EXCEEDED", "Measure request exceeds its pair work budget.", status=409)


@dataclass
class _BoundsNode:
    low: object
    high: object
    indices: object = None
    children: tuple = ()


def _tree(lows, highs, budget, np):
    centers = (lows + highs) * 0.5

    def build(indices):
        budget.check_time()
        lo = lows[indices].min(axis=0)
        hi = highs[indices].max(axis=0)
        if len(indices) <= LEAF_SIZE:
            return _BoundsNode(lo, hi, indices)
        axis = int(np.argmax(np.ptp(centers[indices], axis=0)))
        ordered = indices[np.argsort(centers[indices, axis], kind="stable")]
        middle = len(ordered) // 2
        return _BoundsNode(lo, hi, children=(build(ordered[:middle]), build(ordered[middle:])))

    return build(np.arange(len(lows)))


def _box_distance_sq(a_lo, a_hi, b_lo, b_hi, np):
    delta = np.maximum(0, np.maximum(a_lo - b_hi, b_lo - a_hi))
    return np.einsum("...i,...i->...", delta, delta)


def _candidate_batches(a_lows, a_highs, b_lows, b_highs, limit_sq, budget, np):
    """Stream spatially feasible pairs without constructing an all-pairs array."""
    stack = [(_tree(a_lows, a_highs, budget, np), _tree(b_lows, b_highs, budget, np))]
    while stack:
        first, second = stack.pop()
        budget.consume(1)
        if _box_distance_sq(first.low, first.high, second.low, second.high, np) > limit_sq():
            continue
        if not first.children and not second.children:
            a = first.indices[:, None]
            b = second.indices[None, :]
            budget.consume(a.size * b.size)
            distance_sq = _box_distance_sq(a_lows[a], a_highs[a], b_lows[b], b_highs[b], np)
            i, j = np.nonzero(distance_sq <= limit_sq())
            if len(i):
                yield first.indices[i], second.indices[j]
            continue
        split_first = first.children and (
            not second.children or np.max(first.high - first.low) >= np.max(second.high - second.low)
        )
        branches = ([(child, second) for child in first.children] if split_first
                    else [(first, child) for child in second.children])
        branches.sort(key=lambda pair: _box_distance_sq(
            pair[0].low, pair[0].high, pair[1].low, pair[1].high, np), reverse=True)
        stack.extend(branches)


def _plane_distances(triangles, planes, np):
    normals = np.cross(planes[:, 1] - planes[:, 0], planes[:, 2] - planes[:, 0])
    length = np.linalg.norm(normals, axis=1)
    unit = np.divide(normals, length[:, None], out=np.zeros_like(normals), where=length[:, None] > 0)
    return np.einsum("nki,ni->nk", triangles - planes[:, :1], unit), unit


def _plane_interval(triangles, distances, line, np):
    end = np.roll(distances, -1, axis=1)
    crosses = (distances * end < 0)
    denominator = distances - end
    fraction = np.divide(distances, denominator, out=np.zeros_like(distances), where=crosses)
    points = triangles + fraction[:, :, None] * (np.roll(triangles, -1, axis=1) - triangles)
    projections = np.einsum("nki,ni->nk", points, line)
    valid = crosses | (distances == 0)
    return np.min(np.where(valid, projections, np.inf), axis=1), np.max(np.where(valid, projections, -np.inf), axis=1)


def transversal_pairs(a, b, tolerance, budget, np):
    """Yield triangle indices for real crossings beyond both plane tolerances.

    Both triangle arrays must use the same local origin. Broad phase is only an
    AABB filter. The narrow phase also checks the intersection-line intervals.
    """
    for ia, ib in _candidate_batches(a.min(axis=1), a.max(axis=1), b.min(axis=1), b.max(axis=1),
                                     lambda: 0.0, budget, np):
        first, second = a[ia], b[ib]
        da, na = _plane_distances(first, second, np)
        db, nb = _plane_distances(second, first, np)
        eligible = ((da.min(axis=1) < -tolerance) & (da.max(axis=1) > tolerance)
                    & (db.min(axis=1) < -tolerance) & (db.max(axis=1) > tolerance))
        if not np.any(eligible):
            continue
        first, second = first[eligible], second[eligible]
        line = np.cross(na[eligible], nb[eligible])
        alo, ahi = _plane_interval(first, da[eligible], line, np)
        blo, bhi = _plane_interval(second, db[eligible], line, np)
        crossing = np.minimum(ahi, bhi) > np.maximum(alo, blo)
        yield ia[eligible][crossing], ib[eligible][crossing]


def _edge_pairs(a0, a1, b0, b1, np):
    # Closest points on two finite segments, including parallel and zero-length edges.
    u, v, w = a1 - a0, b1 - b0, a0 - b0
    dot = lambda x, y: np.einsum("ij,ij->i", x, y)
    aa, bb, cc = dot(u, u), dot(u, v), dot(v, v)
    dd, ee = dot(u, w), dot(v, w)
    cross = np.cross(u, v)
    determinant = dot(cross, cross)

    def ratio(numerator, denominator):
        return np.divide(numerator, denominator, where=denominator > 0, out=np.zeros_like(numerator))

    s = np.clip(ratio(bb * ee - cc * dd, determinant), 0, 1)
    t = np.clip(ratio(bb * s + ee, cc), 0, 1)
    s = np.clip(ratio(bb * t - dd, aa), 0, 1)
    t = np.clip(ratio(bb * s + ee, cc), 0, 1)
    pa, pb = a0 + s[:, None] * u, b0 + t[:, None] * v
    return dot(pa - pb, pa - pb), pa, pb


def _nearest_on_triangle(point, triangle, np):
    """Refine the Float32 BVH witness to an actual double-precision surface point."""
    a, b, c = triangle
    u, v, delta = b - a, c - a, point - a
    normal = np.cross(u, v)
    denom = np.dot(normal, normal)
    if denom:
        s = np.dot(np.cross(delta, v), normal) / denom
        t = np.dot(np.cross(u, delta), normal) / denom
        if s >= 0 and t >= 0 and s + t <= 1:
            return a + s * u + t * v
    starts = triangle
    vectors = np.roll(triangle, -1, axis=0) - starts
    lengths = np.einsum("ij,ij->i", vectors, vectors)
    projection = np.einsum("ij,ij->i", point - starts, vectors)
    t = np.clip(np.divide(projection, lengths, out=np.zeros_like(lengths), where=lengths > 0), 0, 1)
    points = starts + t[:, None] * vectors
    return points[np.argmin(np.sum((points - point) ** 2, axis=1))]


def surface_distance(a_vertices, a_triangles, a_tree, b_vertices, b_triangles, b_tree, budget, np, tolerance):
    """Return double-precision surface witnesses via vertex/triangle and edge/edge refinement."""
    budget.check_time()
    a_points = a_vertices[np.unique(a_triangles)]
    budget.check_time()
    b_points = b_vertices[np.unique(b_triangles)]
    a_faces, b_faces = a_vertices[a_triangles], b_vertices[b_triangles]
    best_sq, pa, pb = float("inf"), None, None
    for points, faces, tree, swap in ((a_points, b_faces, b_tree, False), (b_points, a_faces, a_tree, True)):
        lows, highs = faces.min(axis=(0, 1)), faces.max(axis=(0, 1))
        lower = _box_distance_sq(points, points, lows, highs, np)
        for index in np.argsort(lower, kind="stable"):
            if float(lower[index]) >= best_sq:
                break
            budget.consume(1)
            point = points[index]
            _, _, triangle, _ = tree.find_nearest(tuple(point))
            if triangle is None:
                continue
            witness = _nearest_on_triangle(point, faces[triangle], np)
            distance_sq = float(np.dot(point - witness, point - witness))
            if distance_sq < best_sq:
                best_sq, pa, pb = distance_sq, *( (witness, point) if swap else (point, witness) )
            if best_sq == 0:
                return pa, pb

    if pa is None:
        raise BridgeError("GEOMETRY_REJECTED", "No usable triangle surfaces for distance.", status=409)

    # A surface witness at the global AABB lower bound is already optimal.
    # A positive bound also excludes crossings skipped by the plane filter.
    lower_bound = _box_distance_sq(a_faces.min(axis=(0, 1)), a_faces.max(axis=(0, 1)),
                                   b_faces.min(axis=(0, 1)), b_faces.max(axis=(0, 1)), np)
    if lower_bound > 0 and best_sq <= lower_bound:
        return pa, pb

    def edges(vertices, triangles):
        indices = np.concatenate((triangles[:, [0, 1]], triangles[:, [1, 2]], triangles[:, [2, 0]]))
        indices.sort(axis=1)
        indices = np.unique(indices, axis=0)
        return vertices[indices[:, 0]], vertices[indices[:, 1]]

    budget.check_time()
    a0, a1 = edges(a_vertices, a_triangles)
    budget.check_time()
    b0, b1 = edges(b_vertices, b_triangles)
    budget.check_time()
    for ia, ib in _candidate_batches(np.minimum(a0, a1), np.maximum(a0, a1),
                                     np.minimum(b0, b1), np.maximum(b0, b1), lambda: best_sq, budget, np):
        distances, x, y = _edge_pairs(a0[ia], a1[ia], b0[ib], b1[ib], np)
        best = int(np.argmin(distances))
        if distances[best] < best_sq:
            best_sq, pa, pb = float(distances[best]), x[best], y[best]
        if best_sq == 0:
            break

    if best_sq > tolerance * tolerance:
        # A shallow but actual crossing can fall below the reporting tolerance
        # of the plane filter. Its surface gap is still zero.
        shallow = next(transversal_pairs(a_faces, b_faces, 0, budget, np), None)
        if shallow is not None:
            ia, ib = int(shallow[0][0]), int(shallow[1][0])
            first, second = a_faces[ia:ia + 1], b_faces[ib:ib + 1]
            da, na = _plane_distances(first, second, np)
            db, nb = _plane_distances(second, first, np)
            line = np.cross(na, nb)
            low_a, high_a = _plane_interval(first, da, line, np)
            low_b, high_b = _plane_interval(second, db, line, np)
            middle = (max(low_a[0], low_b[0]) + min(high_a[0], high_b[0])) * 0.5
            direction = line[0]
            denominator = np.dot(direction, direction)
            normal_a, normal_b = na[0], nb[0]
            point = (
                np.dot(normal_a, first[0, 0]) * np.cross(normal_b, direction)
                + np.dot(normal_b, second[0, 0]) * np.cross(direction, normal_a)
                + middle * direction
            ) / denominator
            return point, point
    return pa, pb
