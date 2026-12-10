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


_QUERY_TYPES = {"bounds": _bounds, "element_stats": _element_stats}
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
    if query["type"] == "bounds":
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
                with _chosen_mesh(obj, geometry_kind, view_layer) as (data, own, evaluation):
                    size = tuple(total + count for total, count in zip(used_size, _mesh_size(data)))
                    if any(count > limit for count, limit in zip(size, MESH_LIMITS)):
                        raise BridgeError("BUDGET_EXCEEDED", "Measure request exceeds its evaluated mesh budget.", status=409)
                    cache[key] = _Geometry(obj, data, dict(object_revision=own, evaluation_revision=evaluation), np)
                    used_size = size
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
