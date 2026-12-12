"""Position-only mesh edits against a detached H8 transaction variant."""
from collections import deque
from time import monotonic

from ..mesh_transaction import build_mesh_variant
from ..protocol import BridgeError
from ..revision import object_revision, tag_revision
from ..selection import resolve_selection
from . import mesh


def _fail(message, code="GEOMETRY_REJECTED", **details):
    raise BridgeError(code, message, status=409, details=details or None)


class _WorkingObject:
    def __init__(self, source, data):
        self.source, self.data = source, data

    def __getattr__(self, name):
        return getattr(self.source, name)


def _adjacency(data):
    adjacent = [[] for _ in data.vertices]
    for edge in data.edges:
        a, b = edge.vertices
        adjacent[a].append(b)
        adjacent[b].append(a)
    return adjacent


def _connected(seed, indexes, adjacency):
    found, pending = {seed}, deque([seed])
    while pending:
        for neighbor in adjacency[pending.popleft()]:
            if neighbor in indexes and neighbor not in found:
                found.add(neighbor)
                pending.append(neighbor)
    return found


def _pivot(step, selection, origin, np):
    mode = step["pivot"]
    if mode == "origin":
        return origin
    if mode == "point":
        return np.asarray(step["pivot_point"])
    if mode == "selection_center":
        return selection.mean(axis=0)
    return (selection.min(axis=0) + selection.max(axis=0)) / 2


def _axis(step, np):
    vector = np.asarray(step["axis"])
    norm = np.linalg.norm(vector)
    if norm <= 1e-8:
        _fail("Deformation axis must be nonzero.", "VALIDATION_ERROR")
    return vector / norm


def _smooth(points, ids, adjacency, strength, normals, tangent_only, np):
    changed = points[ids].copy()
    for index, vertex in enumerate(ids):
        neighbors = adjacency[vertex]
        if not neighbors:
            continue
        delta = points[neighbors].mean(axis=0) - points[vertex]
        if tangent_only:
            delta -= normals[vertex] * np.dot(delta, normals[vertex])
        changed[index] += delta * strength
    return changed


def _even(points, ids, adjacency, np):
    selected = set(ids)
    linked = {index: sorted(selected.intersection(adjacency[index])) for index in ids}
    endpoints = [index for index in ids if len(linked[index]) == 1]
    if len(ids) < 3 or any(len(edges) not in {1, 2} for edges in linked.values()) or len(endpoints) not in {0, 2}:
        _fail("Even spacing requires one connected chain or loop.")
    start = min(endpoints or ids)
    order, seen = [start], {start}
    while True:
        possible = [index for index in linked[order[-1]] if index not in seen]
        if not possible:
            break
        next_index = possible[0]
        order.append(next_index)
        seen.add(next_index)
    if len(order) != len(ids):
        _fail("Even spacing requires a single connected chain or loop.")
    closed = not endpoints
    curve = points[order + ([start] if closed else [])]
    sizes = np.linalg.norm(np.diff(curve, axis=0), axis=1)
    if np.any(sizes <= 1e-8):
        _fail("Even spacing cannot interpolate coincident positions.")
    lengths = np.concatenate(([0.0], np.cumsum(sizes)))
    stations = np.linspace(0, lengths[-1], len(ids), endpoint=not closed)
    evenly = np.column_stack([np.interp(stations, lengths, curve[:, i]) for i in range(3)])
    ordered = dict(zip(order, evenly))
    return np.asarray([ordered[index] for index in ids])


def _proposal(step, points, ids, adjacency, normals, origin, np):
    subset = points[ids]
    type_ = step["type"]
    if type_ == "translate":
        return subset + step["delta"]
    pivot = _pivot(step, subset, origin, np)
    local = subset - pivot
    if type_ == "scale":
        return pivot + local * step["factor"]
    if type_ == "shrink_fatten":
        return subset + step["distance"] * normals[ids]
    if type_ in {"smooth", "relax"}:
        return _smooth(points, ids, adjacency, step["strength"], normals, type_ == "relax", np)
    if type_ == "space_evenly":
        return _even(points, ids, adjacency, np)
    axis = _axis(step, np)
    projection = (local @ axis)[:, None] * axis
    planar = local - projection
    if type_ == "flatten":
        return pivot + planar
    if type_ == "snap_to":
        if "spacing" not in step:
            return pivot + planar
        spacing = step["spacing"]
        return pivot + np.rint(local / spacing) * spacing
    if type_ == "rotate":
        angle = np.deg2rad(step["angle_deg"])
        return pivot + projection + planar * np.cos(angle) + np.cross(axis, planar) * np.sin(angle)
    if type_ == "circularize":
        lengths = np.linalg.norm(planar, axis=1)
        if np.any(lengths <= 1e-8):
            _fail("Circularize requires all selected vertices to be away from the axis.")
        return pivot + projection + planar * (step.get("radius", lengths.mean()) / lengths)[:, None]
    changed = subset.copy()
    for i, index in enumerate(ids):
        candidates = sorted(adjacency[index])
        if not candidates:
            continue
        delta = points[candidates] - points[index]
        norms = np.linalg.norm(delta, axis=1)
        dot = np.divide(delta @ axis, norms, out=np.zeros(len(delta)), where=norms > 0)
        best = int(np.argmax(dot * np.sign(step["factor"])))
        if dot[best] * step["factor"] > 0:
            changed[i] += delta[best] * abs(step["factor"])
    return changed


def _guard_selection(source, args):
    criteria = [criterion for step in args["steps"] for criterion in step["selection"]["criteria"]]
    uses_tags = any(row["by"] == "tag" or row.get("of", {}).get("by") == "tag" for row in criteria)
    world = any("world" in {step["space"], step["selection"]["space"]} for step in args["steps"])
    if (uses_tags and args.get("expected_tag_revision") is None) or (world and args.get("expected_object_revision") is None):
        _fail("Selection requires the matching tag or object revision.", "VALIDATION_ERROR")
    if "expected_tag_revision" in args and tag_revision(source.data) != args["expected_tag_revision"]:
        _fail("The tag revision changed.", "REVISION_CONFLICT")


def mesh_deform(args, _context):
    import numpy as np

    bpy = mesh._bpy()
    source = mesh._source(args["name"])
    bpy.context.view_layer.update()
    _guard_selection(source, args)
    object_revision(source)
    deadline = monotonic() + 9
    if len(source.data.vertices) > 100_000:
        _fail("Deformation exceeds the vertex budget.", "BUDGET_EXCEEDED")
    changes_by_step = []
    planarity = {}

    def edit(data):
        target = _WorkingObject(source, data)
        adjacent = _adjacency(data)
        roles = {}
        frame = np.asarray(source.matrix_world)
        linear, offset = frame[:3, :3], frame[:3, 3]
        for i, step in enumerate(args["steps"]):
            try:
                if monotonic() >= deadline:
                    _fail("Deformation exceeds its time budget.", "BUDGET_EXCEEDED")
                _apply_step(data, target, step, adjacent, roles, linear, offset,
                            args.get("expected_selection_digest") if i == 0 else None, np, changes_by_step)
            except BridgeError as error:
                error.details = {**(error.details or {}), "failed_step": i, "step_id": step["step_id"],
                                 "reason": error.code}
                raise

        from .geometry_checks import _Budget, _Snapshot, _planarity
        budget = _Budget()
        budget.deadline = deadline
        try:
            budget.check_time()
            bad, metrics = _planarity(_Snapshot(data, np), {}, 1e-5, budget)
        except BridgeError as error:
            if error.code != "BUDGET_EXCEEDED":
                raise
            return  # Advisory only. The transaction still runs mandatory geometry checks.
        except np.linalg.LinAlgError:
            return
        planarity.update(count=len(bad), tolerance=1e-5, space="object_local", **metrics)

    result, revision, changes = build_mesh_variant(bpy, source, args["expected_mesh_revision"], edit,
        mesh._check_geometry, new_name=args.get("new_name"), retire_source=args["retire_source"],
        expected_object_revision=args.get("expected_object_revision"))
    return {"name": result.name, "mesh_revision": revision, "object_revision": object_revision(result),
            "changes": changes, "steps": changes_by_step, **({"planarity": planarity} if planarity else {}),
            "warnings": (["PLANARITY_SKIPPED"] if not planarity else
                         ["NON_PLANAR_FACES"] if planarity["count"] else [])}


def _apply_step(data, target, step, adjacency, roles, linear, offset, expected_digest, np, reports):
    selection = step["selection"]
    resolved = resolve_selection(target, selection, limit=len(data.vertices), roles=roles)
    if expected_digest is not None and expected_digest != resolved["digest"]:
        _fail("The selected element set changed.", "REVISION_CONFLICT")
    ids = resolved["indices"]
    points = np.empty((len(data.vertices), 3), dtype=np.float32)
    normals = np.empty_like(points)
    data.vertices.foreach_get("co", points.ravel())
    data.vertices.foreach_get("normal", normals.ravel())
    points = points.astype(float)
    world = step["space"] == "world"
    if world:
        try:
            inverse = np.linalg.inv(linear)
        except np.linalg.LinAlgError as error:
            raise BridgeError("GEOMETRY_REJECTED", "World deformation requires an invertible transform.",
                              status=409) from error
        points = points @ linear.T + offset
        normals = normals @ inverse
    norm = np.linalg.norm(normals, axis=1)[:, None]
    normals = np.divide(normals, norm, out=np.zeros_like(normals), where=norm > 0)
    original = points[ids]
    changed = _proposal(step, points, ids, adjacency, normals, offset if world else np.zeros(3), np)
    weights = np.ones(len(ids))
    if "falloff" in step:
        f = step["falloff"]
        distances = np.linalg.norm(original - f["center"], axis=1)
        weights = np.clip(1 - distances / f["radius"], 0, 1)
        if f["curve"] == "smooth":
            weights = weights * weights * (3 - 2 * weights)
        elif f["curve"] == "constant":
            weights = (weights > 0).astype(float)
        if f["connected_only"]:
            enabled = {index for index, weight in zip(ids, weights) if weight > 0}
            found = _connected(ids[int(np.argmin(distances))], enabled, adjacency) if enabled else set()
            weights = np.asarray([weight if index in found else 0 for index, weight in zip(ids, weights)])
    targets = original + (changed - original) * weights[:, None]
    if world:
        targets = (targets - offset) @ inverse.T
    if not np.isfinite(targets).all() or np.max(np.abs(targets)) > 1_000_000:
        _fail("Deformation would produce invalid positions.")
    affected = []
    for vertex, position, weight in zip(ids, targets, weights):
        if weight and not np.array_equal(np.asarray(data.vertices[vertex].co, dtype=np.float32), position.astype(np.float32)):
            data.vertices[vertex].co = position
            affected.append(vertex)
    if affected:
        roles[(step["step_id"], "affected", "vertices")] = affected
    data.update()
    reports.append({"step_id": step["step_id"], "selected": len(ids), "affected": len(affected)})
