"""Read-only, object-local mesh diagnostics for Analyze Geometry."""
from collections import defaultdict
from functools import cached_property
from time import monotonic

from ..geometry_pairs import PairBudget, transversal_pairs
from ..protocol import BridgeError
from .measure import BVH_FACE_LIMIT, BVH_TRIANGLE_LIMIT

INDEX_LIMIT = 128
CHECK_SECONDS = 10


class _Budget(PairBudget):
    def __init__(self):
        super().__init__()
        self.deadline = monotonic() + CHECK_SECONDS

    def consume(self, count=0):
        if monotonic() >= self.deadline:
            raise BridgeError("BUDGET_EXCEEDED", "Geometry checks exceeded their time budget.", status=409)
        super().consume(count)


class _Snapshot:
    def __init__(self, data, np):
        self.data = data
        self.np = np
        xyz = np.empty(len(data.vertices) * 3, dtype=np.float32)
        data.vertices.foreach_get("co", xyz)
        self.xyz = xyz.reshape(-1, 3).astype(np.float64)
        if not np.isfinite(self.xyz).all():
            raise BridgeError("GEOMETRY_REJECTED", "Geometry checks require finite coordinates.", status=409)
        self.origin = self.xyz.mean(axis=0) if len(self.xyz) else np.zeros(3)
        self.span = float(np.linalg.norm(np.ptp(self.xyz, axis=0))) if len(self.xyz) else 0.0

    @cached_property
    def faces(self):
        return [tuple(face.vertices) for face in self.data.polygons]

    @cached_property
    def triangles(self):
        self.data.calc_loop_triangles()
        if len(self.data.loop_triangles) > BVH_TRIANGLE_LIMIT:
            raise BridgeError("BUDGET_EXCEEDED", "Geometry checks exceeded their triangle budget.", status=409)
        return self.np.array([tuple(t.vertices) for t in self.data.loop_triangles], dtype=int).reshape(-1, 3)

    @cached_property
    def owners(self):
        return self.np.array([t.polygon_index for t in self.data.loop_triangles], dtype=int)

    @cached_property
    def tree(self):
        from mathutils.bvhtree import BVHTree
        if not len(self.triangles):
            raise BridgeError("GEOMETRY_REJECTED", "A surface is required for this geometry check.", status=409)
        return BVHTree.FromPolygons((self.xyz - self.origin).tolist(), self.triangles.tolist(), all_triangles=True)

    @cached_property
    def edge_uses(self):
        edges = defaultdict(list)
        for i, face in enumerate(self.faces):
            for a, b in zip(face, face[1:] + face[:1]):
                edges[min(a, b), max(a, b)].append((i, a < b))
        return edges


def _duplicates(s, _q, tolerance, budget):
    from mathutils.kdtree import KDTree
    if not len(s.xyz):
        return set(), dict(pair_count=0)
    points = s.xyz - s.origin
    # KDTree uses Float32; widen its candidate radius before the Float64 test.
    radius = tolerance + 4 * s.np.finfo(s.np.float32).eps * max(s.span, tolerance)
    tree = KDTree(len(points))
    for i, point in enumerate(points):
        budget.consume()
        tree.insert(point, i)
    tree.balance()
    involved = set()
    count = 0
    for i, point in enumerate(points):
        budget.consume()
        neighbors = tree.find_range(point, radius)
        budget.consume(len(neighbors))
        for _, j, _ in neighbors:
            if j > i and s.np.linalg.norm(s.xyz[j] - s.xyz[i]) <= tolerance:
                count += 1
                involved.update((i, j))
    return involved, dict(pair_count=count)


def _planarity(s, _q, tolerance, budget):
    bad = set()
    worst = 0.0
    for i, face in enumerate(s.faces):
        if len(face) <= 3:
            continue
        budget.consume()
        points = s.xyz[list(face)]
        centered = points - points.mean(axis=0)
        _, _, axes = s.np.linalg.svd(centered, full_matrices=False)
        deviation = float(s.np.abs(centered @ axes[-1]).max())
        worst = max(worst, deviation)
        if deviation > tolerance:
            bad.add(i)
    return bad, dict(max_deviation=worst)


def _poles(s, _q, _tolerance, budget):
    valence = defaultdict(int)
    eligible = set()
    excluded = set()
    for face in s.faces:
        budget.consume()
        (eligible if len(face) == 4 else excluded).update(face)
    for edge in s.data.edges:
        budget.consume()
        for vertex in edge.vertices:
            valence[vertex] += 1
    return {i for i in eligible - excluded if valence[i] != 4}, {}


def _orientation(s, _q, _tolerance, budget):
    links = defaultdict(list)
    bad = set()
    open_faces = set()
    for uses in s.edge_uses.values():
        budget.consume()
        if len(uses) != 2:
            open_faces.update(i for i, _ in uses)
            continue
        (a, forward_a), (b, forward_b) = uses
        links[a].append(b)
        links[b].append(a)
        if forward_a == forward_b:
            bad.update((a, b))
    remaining = set(range(len(s.faces)))
    # Triangulated signed contributions are accumulated by polygon.
    a, b, c = s.np.moveaxis((s.xyz - s.origin)[s.triangles], 1, 0)
    contributions = s.np.bincount(s.owners, weights=s.np.einsum("ij,ij->i", a, s.np.cross(b, c)) / 6,
                                  minlength=len(s.faces))
    signed = 0.0
    unknown = not remaining
    inverted = set()
    uncertain = open_faces | bad
    outward = False
    for seed in range(len(s.faces)):
        if seed not in remaining:
            continue
        remaining.remove(seed)
        pending = [seed]
        component = {seed}
        while pending:
            budget.consume()
            for neighbor in links[pending.pop()]:
                if neighbor in remaining:
                    remaining.remove(neighbor)
                    component.add(neighbor)
                    pending.append(neighbor)
        if component & uncertain:
            unknown = True
            continue
        volume = float(contributions[sorted(component)].sum())
        signed += volume
        if volume < 0:
            inverted.update(component)
        elif volume > 0:
            outward = True
        else:
            unknown = True
    orientation = "mixed" if inverted and outward else ("inward" if inverted else "outward")
    return bad | inverted, dict(orientation="unknown" if unknown else orientation,
                                signed_volume=None if unknown else signed,
                                inconsistent_faces=len(bad), inward_faces=len(inverted))


def _self_intersections(s, _q, tolerance, budget):
    if not len(s.triangles):
        return set(), dict(pair_count=0)
    triangles = (s.xyz - s.origin)[s.triangles]
    owners = s.owners
    faces = set()
    count = 0
    for first, second in transversal_pairs(triangles, triangles, tolerance, budget, s.np):
        for a, b in zip(first, second):
            if a < b and owners[a] != owners[b]:
                count += 1
                faces.update((int(owners[a]), int(owners[b])))
    return faces, dict(pair_count=count)


def _mirror(s, q, tolerance, budget):
    np = s.np
    if "plane" in q:
        normal = np.array(q["plane"]["normal"], dtype=float)
        point = np.array(q["plane"]["point"], dtype=float) - s.origin
    else:
        normal = np.eye(3)["xyz".index(q.get("axis", "x"))]
        point = -s.origin
    normal /= np.abs(normal).max()
    normal /= np.linalg.norm(normal)
    points = s.xyz - s.origin
    reflected = points - 2 * ((points - point) @ normal)[:, None] * normal
    missing = set()
    worst = 0.0
    tree = s.tree
    for i, vertex in enumerate(reflected):
        budget.consume()
        _, _, _, distance = tree.find_nearest(vertex)
        if distance is None:
            missing.add(i)
            continue
        worst = max(worst, distance)
        if distance > tolerance:
            missing.add(i)
    return missing, dict(space="object", max_deviation=worst, unmatched_vertices=len(missing))


def _thickness(s, q, _tolerance, budget):
    np = s.np
    if not len(s.faces):
        return set(), dict(samples=0, measured_samples=0, min=None, p01=None, median=None)
    tree = s.tree
    count = min(q.get("samples", 128), len(s.faces))
    epsilon = max(1e-8, s.span * 2e-7)
    bad, distances = set(), []
    for i in np.linspace(0, len(s.faces) - 1, count, dtype=int):
        budget.consume()
        face = s.data.polygons[int(i)]
        direction = -np.asarray(face.normal, dtype=float)
        if not np.any(direction):
            continue
        start = np.asarray(face.center, dtype=float) - s.origin
        _, _, hit, length = tree.ray_cast(start + direction * epsilon, direction)
        if hit is None or s.owners[hit] == i:
            continue
        distance = float(length + epsilon)
        distances.append(distance)
        if distance < q["min_thickness"]:
            bad.add(int(i))
    return bad, dict(samples=count, measured_samples=len(distances),
                     min=min(distances, default=None), p01=float(np.percentile(distances, 1)) if distances else None,
                     median=float(np.median(distances)) if distances else None)


_CHECKS = {
    "duplicate_vertices": (_duplicates, "vertices", "toleranced", "warn"),
    "planarity": (_planarity, "faces", "toleranced", "warn"),
    "poles": (_poles, "vertices", "exact", "info"),
    "normal_orientation": (_orientation, "faces", "exact", "warn"),
    "self_intersections": (_self_intersections, "faces", "exact", "error"),
    "mirror_symmetry": (_mirror, "vertices", "toleranced", "warn"),
    "thickness": (_thickness, "faces", "heuristic", "warn"),
}


def check_mesh_budget(data):
    if len(data.polygons) > BVH_FACE_LIMIT or sum(max(0, face.loop_total - 2) for face in data.polygons) > BVH_TRIANGLE_LIMIT:
        raise BridgeError("BUDGET_EXCEEDED", "Geometry checks exceeded their face or triangle budget.", status=409)


def analyze_checks(data, checks, revision):
    import numpy as np
    budget = _Budget()
    snapshot = _Snapshot(data, np)
    findings = []
    for query in checks:
        kind = query["type"]
        check, domain, classification, severity = _CHECKS[kind]
        tolerance = query.get("tolerance", query.get("tolerance_rel", 0.0) * snapshot.span)
        if "tolerance" not in query and "tolerance_rel" not in query:
            tolerance = 1e-5
        elements, metrics = check(snapshot, query, tolerance, budget)
        budget.consume()
        indices = sorted(elements)[:INDEX_LIMIT]
        findings.append(dict(code=kind, severity=severity if elements else "info", count=len(elements),
                             indices=indices, truncated=len(elements) > INDEX_LIMIT,
                             selection_hint=dict(domain=domain, space="object",
                                                 criteria=[dict(by="indices", indices=indices, mesh_revision=revision)])
                             if indices else None, **{"class": classification}, **metrics))
    return findings
