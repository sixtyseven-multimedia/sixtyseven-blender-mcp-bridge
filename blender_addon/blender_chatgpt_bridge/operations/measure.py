"""Read-only world-space measurements of scene meshes.

This module accepts validated measure queries. The MCP schemas and dispatcher
registration are separate from the geometry implementation.
"""

from contextlib import contextmanager
from functools import cached_property
import math
import re

from ..geometry_common import evaluated_mesh
from ..mesh_validation import MAX_CORNERS, MAX_EDGES, MAX_FACES, MAX_VERTICES
from ..protocol import BridgeError
from ..revision import base_geometry_revision, object_revision
from .mesh import _bpy

DECIMALS = 6
QUERY_LIMIT = 16
# Provisional BVH configuration; measured again in H8.1a step 8.
BVH_FACE_LIMIT = 250_000
MESH_LIMITS = (MAX_VERTICES, MAX_EDGES, MAX_FACES, MAX_CORNERS)
LARGE_COORDINATES = "Input mesh coordinates above 10,000 Blender units may have reduced Float32 precision."


class MeasureError(Exception):
    """A measure-specific error pending protocol registration."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def _rounded(value, decimals=DECIMALS):
    rounded = round(float(value), decimals)
    return 0.0 if rounded == 0 else rounded


def _vector(values, decimals=DECIMALS):
    return [_rounded(value, decimals) for value in values]


def _mesh_size(data):
    return len(data.vertices), len(data.edges), len(data.polygons), len(data.loops)


@contextmanager
def _chosen_mesh(obj, geometry, view_layer):
    if geometry == "base":
        try:
            revision = object_revision(obj)
        except BridgeError as error:
            if error.code != "GEOMETRY_REJECTED":
                raise
            revision = base_geometry_revision(obj)
        yield obj.data, revision, None
        return
    if obj.hide_viewport or view_layer.objects.get(obj.name) != obj:
        raise MeasureError("EVALUATION_UNAVAILABLE", "Object is unavailable for evaluation in the active view layer.")
    try:
        evaluated, data, own, revision = evaluated_mesh(obj)
    except BridgeError as error:
        if error.code == "VALIDATION_ERROR":
            raise BridgeError("GEOMETRY_REJECTED", str(error), status=409) from error
        raise
    try:
        yield data, own, revision
    finally:
        evaluated.to_mesh_clear()


class _Geometry:
    """Copied double-precision geometry, independent of Blender's temporary mesh."""

    def __init__(self, obj, data, revisions, np):
        self.name = obj.name
        self.revisions = revisions
        self.np = np
        self.matrix = np.asarray(obj.matrix_world, dtype=np.float64)
        determinant = np.linalg.det(self.matrix[:3, :3])
        if not np.isfinite(self.matrix).all() or not np.isfinite(determinant) or determinant == 0:
            raise BridgeError("GEOMETRY_REJECTED", "Object transform is singular or non-finite.", status=409)

        self.local = np.empty(len(data.vertices) * 3, dtype=np.float64)
        data.vertices.foreach_get("co", self.local)
        self.local = self.local.reshape(-1, 3)
        if not len(self.local):
            raise BridgeError("GEOMETRY_REJECTED", "Mesh has no vertices.", status=409)
        self.world = self.local @ self.matrix[:3, :3].T + self.matrix[:3, 3]
        if not np.isfinite(self.world).all():
            raise BridgeError("GEOMETRY_REJECTED", "Mesh world coordinates are not finite.", status=409)

        self.edges = np.empty(len(data.edges) * 2, dtype=np.int32)
        data.edges.foreach_get("vertices", self.edges)
        self.edges = self.edges.reshape(-1, 2)

        data.calc_loop_triangles()
        self.triangles = np.empty(len(data.loop_triangles) * 3, dtype=np.int32)
        data.loop_triangles.foreach_get("vertices", self.triangles)
        self.triangles = self.triangles.reshape(-1, 3)
        if determinant < 0:
            self.triangles = self.triangles[:, [0, 2, 1]]
        self.triangle_faces = np.empty(len(data.loop_triangles), dtype=np.int32)
        data.loop_triangles.foreach_get("polygon_index", self.triangle_faces)

        self.face_count = len(data.polygons)
        self.loop_vertices = np.empty(len(data.loops), dtype=np.int32)
        data.loops.foreach_get("vertex_index", self.loop_vertices)
        self.loop_starts = np.empty(self.face_count, dtype=np.int32)
        self.loop_sizes = np.empty(self.face_count, dtype=np.int32)
        data.polygons.foreach_get("loop_start", self.loop_starts)
        data.polygons.foreach_get("loop_total", self.loop_sizes)

    @cached_property
    def origin(self):
        return self.world.mean(axis=0)

    def _build_tree(self, origin):
        from mathutils.bvhtree import BVHTree

        if not len(self.triangles):
            return None
        return BVHTree.FromPolygons((self.world - origin).tolist(), self.triangles.tolist(), all_triangles=True)

    @cached_property
    def tree(self):
        return self._build_tree(self.origin)

    @cached_property
    def outward_solid(self):
        return self.closed_oriented and self.signed_volume > 0

    def normal(self, triangle):
        np = self.np
        a, b, c = self.world[self.triangles[triangle]]
        normal = np.cross(b - a, c - a)
        length = np.linalg.norm(normal)
        return normal / length if length else np.zeros(3)

    @cached_property
    def topology(self):
        counts = {}
        winding = {}
        for start, size in zip(self.loop_starts, self.loop_sizes):
            face = self.loop_vertices[start:start + size]
            for i, a in enumerate(face):
                b = face[(i + 1) % size]
                key = (min(a, b), max(a, b))
                counts[key] = counts.get(key, 0) + 1
                winding[key] = winding.get(key, 0) + (1 if a < b else -1)
        return {
            "boundary_edges": sum(count == 1 for count in counts.values()),
            "nonmanifold_edges": sum(count > 2 for count in counts.values()),
            "inconsistent_edges": sum(count == 2 and winding[edge] != 0 for edge, count in counts.items()),
            "wire_edges": sum((min(a, b), max(a, b)) not in counts for a, b in self.edges),
        }

    @cached_property
    def closed_oriented(self):
        return bool(self.face_count) and not any(self.topology.values())

    @cached_property
    def signed_volume(self):
        np = self.np
        a, b, c = np.moveaxis((self.world - self.origin)[self.triangles], 1, 0)
        return float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6)

    @cached_property
    def component_witnesses(self):
        # Union the Blender edges and keep one stable representative per face component.
        parent = list(range(len(self.world)))

        def root(index):
            while parent[index] != index:
                parent[index] = parent[parent[index]]
                index = parent[index]
            return index

        for a, b in self.edges:
            ia, ib = root(int(a)), root(int(b))
            if ia != ib:
                parent[max(ia, ib)] = min(ia, ib)
        witnesses = {}
        for index in self.np.unique(self.loop_vertices):
            value = int(index)
            witnesses.setdefault(root(value), value)
        return list(witnesses.values())


def _box(low, high):
    return dict(min=_vector(low), max=_vector(high), size=_vector(high - low), center=_vector((low + high) / 2))


def _bounds(query, get_geometry, np):
    frame = query.get("frame", "world")
    objects, lows, highs = [], [], []
    for name in query["targets"]:
        geometry = get_geometry(name)
        points = geometry.world
        if frame == "object_axes":
            axes = geometry.matrix[:3, :3]
            scale = np.linalg.norm(axes, axis=0)
            basis = axes / scale
            if np.max(np.abs(basis.T @ basis - np.eye(3))) > 1e-6:
                raise BridgeError("GEOMETRY_REJECTED", "Sheared world transform has no object-axes frame.", status=409)
            points = geometry.local * scale
        low, high = points.min(axis=0), points.max(axis=0)
        objects.append(dict(object=name, **_box(low, high)))
        lows.append(low)
        highs.append(high)
    result = dict(frame=frame, objects=objects)
    if frame == "world" and len(objects) > 1:
        result["union"] = _box(np.min(lows, axis=0), np.max(highs, axis=0))
    return result


def _element_stats(query, get_geometry, np):
    geometry = get_geometry(query["target"])
    edges = geometry.edges
    a, b, c = np.moveaxis(geometry.world[geometry.triangles], 1, 0)
    areas = np.linalg.norm(np.cross(b - a, c - a), axis=1) * 0.5
    lengths = np.linalg.norm(geometry.world[edges[:, 1]] - geometry.world[edges[:, 0]], axis=1)

    return dict(
        counts=dict(vertices=len(geometry.world), edges=len(edges), faces=geometry.face_count,
                    triangles=len(geometry.triangles)),
        surface_area=_rounded(areas.sum()),
        edge_length=(dict(min=_rounded(lengths.min()), max=_rounded(lengths.max()), mean=_rounded(lengths.mean()))
                     if len(lengths) else None),
        triangle_area=dict(min=_rounded(areas.min()), max=_rounded(areas.max())) if len(areas) else None,
        degenerate_triangles=int(np.count_nonzero(areas <= 1e-12)),
        zero_length_edges=int(np.count_nonzero(lengths <= 1e-9)),
        loose_parts=len(geometry.component_witnesses),
        closed_oriented=geometry.closed_oriented,
        signed_volume=_rounded(geometry.signed_volume) if geometry.closed_oriented else None,
        **geometry.topology,
    )


def _winding_number(geometry, point):
    """Generalized winding number at a world-space point, in double precision."""
    np = geometry.np
    a, b, c = np.moveaxis((geometry.world - point)[geometry.triangles], 1, 0)
    la, lb, lc = (np.linalg.norm(v, axis=1) for v in (a, b, c))
    numerator = np.einsum("ij,ij->i", a, np.cross(b, c))
    denominator = (
        la * lb * lc
        + np.einsum("ij,ij->i", a, b) * lc
        + np.einsum("ij,ij->i", b, c) * la
        + np.einsum("ij,ij->i", c, a) * lb
    )
    return float(np.arctan2(numerator, denominator).sum() / (2 * math.pi))


def _closest_point(query, get_geometry, np):
    geometry = get_geometry(query["target"])
    point = np.asarray(query["point"], dtype=np.float64)
    if not np.isfinite(point).all():
        raise MeasureError("INVALID_ARGUMENT", "Closest-point coordinates must be finite.")
    if geometry.tree is None:
        return {"found": False}
    location, _, index, _ = geometry.tree.find_nearest(tuple(point - geometry.origin))
    if location is None:
        return {"found": False}
    world = np.asarray(location, dtype=np.float64) + geometry.origin
    distance = float(np.linalg.norm(world - point))
    if distance > query.get("max_distance", math.inf):
        return {"found": False}
    side = "unknown"
    if geometry.outward_solid:
        side = "inside" if _winding_number(geometry, point) > 0.5 else "outside"
    return dict(found=True, point=_vector(world), distance=_rounded(distance),
                normal=_vector(geometry.normal(index)), face_index=int(geometry.triangle_faces[index]), side=side)


def _raycast(query, get_geometry, np):
    origin = np.asarray(query["origin"], dtype=np.float64)
    direction = np.asarray(query["direction"], dtype=np.float64)
    length = np.linalg.norm(direction)
    if not np.isfinite(origin).all() or not np.isfinite(length) or length == 0:
        raise MeasureError("INVALID_ARGUMENT", "Ray origin and direction must be finite, and direction nonzero.")
    direction /= length
    ray = tuple(direction)
    mode = query.get("mode", "first")
    cap = 1 if mode == "first" else query.get("max_hits", 16)
    maximum = query.get("max_distance", 1e30)
    hits = []
    for name in query["targets"]:
        geometry = get_geometry(name)
        if geometry.tree is None:
            continue
        start = origin - geometry.origin
        cursor, travelled = start, 0.0
        step = max(1e-6, 1e-5 * float(np.ptp(geometry.world, axis=0).max()))
        for _ in range(cap + (mode == "all")):
            remaining = maximum - travelled
            if remaining <= 0:
                break
            location, _, index, _ = geometry.tree.ray_cast(tuple(cursor), ray, remaining)
            if location is None:
                break
            centered = np.asarray(location, dtype=np.float64)
            distance = float(np.dot(centered - start, direction))
            if distance > maximum:
                break
            normal = geometry.normal(index)
            hits.append((distance, name, int(geometry.triangle_faces[index]), centered + geometry.origin, normal))
            cursor = centered + step * direction
            progressed = float(np.dot(cursor - start, direction))
            if progressed <= travelled:
                break
            travelled = progressed

    # Compare distances at the precision of the ray direction, then break ties
    # by the stable public identifiers. Keep an extra hit to prove truncation.
    hits.sort(key=lambda hit: (round(hit[0], 9), hit[1], hit[2]))
    return dict(
        direction=_vector(direction, 9),
        hits=[dict(object=name, distance=_rounded(distance), point=_vector(point), normal=_vector(normal),
                   face_index=face, side="front" if np.dot(normal, direction) < 0 else "back")
              for distance, name, face, point, normal in hits[:cap]],
        truncated=mode == "all" and len(hits) > cap,
    )


_QUERY_TYPES = {
    "bounds": _bounds, "element_stats": _element_stats,
    "raycast": _raycast, "closest_point": _closest_point,
}
_BVH_QUERIES = {"raycast", "closest_point"}
_ID = re.compile(r"[A-Za-z0-9_-]{1,32}")


def _request_queries(request):
    queries = request.get("queries")
    if not isinstance(queries, list) or not 1 <= len(queries) <= QUERY_LIMIT:
        raise MeasureError("INVALID_ARGUMENT", "Expected one to sixteen measure queries.")
    identifiers = set()
    for query in queries:
        if not isinstance(query, dict):
            raise MeasureError("INVALID_ARGUMENT", "Each measure query must be an object.")
        identifier = query.get("id")
        if not isinstance(identifier, str) or not _ID.fullmatch(identifier) or identifier in identifiers:
            raise MeasureError("INVALID_ARGUMENT", "Measure query IDs must be valid and unique.")
        identifiers.add(identifier)
        if query.get("type") not in _QUERY_TYPES:
            raise MeasureError("INVALID_ARGUMENT", "Unsupported measure query type.")
    return queries


def _query_targets(query):
    if query["type"] in {"bounds", "raycast"}:
        return query["targets"]
    return (query["target"],)


def _check_request_size(queries, scene):
    # Bound distinct source geometry before any query runs. Actual evaluated
    # snapshots are accounted for separately before copying their arrays.
    sources = {}
    for query in queries:
        for name in _query_targets(query):
            obj = scene.objects.get(name)
            if obj is not None and obj.type == "MESH":
                sources.setdefault((name, query.get("geometry", "evaluated")), _mesh_size(obj.data))
    if sources and any(sum(values) > limit for values, limit in zip(zip(*sources.values()), MESH_LIMITS)):
        raise BridgeError("BUDGET_EXCEEDED", "Measure request exceeds its total source mesh budget.", status=409)


def measure(request, _context=None):
    """Run one read-only batch, retaining snapshots only within the call."""
    import numpy as np

    queries = _request_queries(request)
    context = _bpy().context
    scene, view_layer = context.scene, context.view_layer
    _check_request_size(queries, scene)
    cache, revisions, results = {}, {}, []
    used_size = (0, 0, 0, 0)

    for query in queries:
        standard = dict(id=query["id"], type=query["type"])
        geometry_kind = query.get("geometry", "evaluated")
        needs_bvh = query["type"] in _BVH_QUERIES
        used = {}

        def get_geometry(name):
            nonlocal used_size
            key = (name, geometry_kind)
            if key not in cache:
                obj = scene.objects.get(name)
                if obj is None:
                    raise BridgeError("OBJECT_NOT_FOUND", "Measure target is absent from the scene.", status=409)
                if obj.type != "MESH":
                    raise MeasureError("UNSUPPORTED_OBJECT_TYPE", "Measure target must be a mesh.")
                if needs_bvh and len(obj.data.polygons) > BVH_FACE_LIMIT:
                    raise BridgeError("BUDGET_EXCEEDED", "Source mesh exceeds the measure BVH face budget.", status=409)
                with _chosen_mesh(obj, geometry_kind, view_layer) as (data, own, evaluation):
                    if needs_bvh and len(data.polygons) > BVH_FACE_LIMIT:
                        raise BridgeError("BUDGET_EXCEEDED", "Evaluated mesh exceeds the measure BVH face budget.", status=409)
                    size = tuple(total + count for total, count in zip(used_size, _mesh_size(data)))
                    if any(count > limit for count, limit in zip(size, MESH_LIMITS)):
                        raise BridgeError("BUDGET_EXCEEDED", "Measure request exceeds its evaluated mesh budget.", status=409)
                    cache[key] = _Geometry(obj, data, dict(object_revision=own, evaluation_revision=evaluation), np)
                    used_size = size
            if needs_bvh and cache[key].face_count > BVH_FACE_LIMIT:
                raise BridgeError("BUDGET_EXCEEDED", "Mesh exceeds the measure BVH face budget.", status=409)
            used[name] = cache[key]
            return used[name]

        try:
            view_layer.update()
            result = _QUERY_TYPES[query["type"]](query, get_geometry, np)
        except (BridgeError, MeasureError) as error:
            results.append(dict(**standard, ok=False, error=dict(code=error.code, message=str(error))))
        except Exception:
            results.append(dict(**standard, ok=False,
                                error=dict(code="INTERNAL_ERROR", message="Measurement failed.")))
        else:
            if any(np.abs(geometry.world).max() > 1e4 for geometry in used.values()):
                result.setdefault("notes", []).append(LARGE_COORDINATES)
            for name, geometry in used.items():
                if name not in revisions or geometry.revisions["evaluation_revision"] is not None:
                    revisions[name] = geometry.revisions
            results.append(dict(**standard, ok=True, result=result))

    return dict(space="world", unit_scale=float(scene.unit_settings.scale_length), decimals=DECIMALS,
                revisions=revisions, results=results)
