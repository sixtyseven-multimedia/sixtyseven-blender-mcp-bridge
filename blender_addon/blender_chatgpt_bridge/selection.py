"""Resolve deterministic element sets from local mesh topology."""
from collections import defaultdict, deque
from functools import cached_property
from hashlib import sha256
import json
import math
from time import monotonic

from .protocol import BridgeError
from .revision import mesh_revision, object_revision, tag_revision

MAX_SELECTION_ELEMENTS = 400_000
SELECTION_SECONDS = 9


def _invalid(message):
    raise BridgeError("VALIDATION_ERROR", message)


def _bounds(points):
    return {"min": [round(float(x), 6) for x in points.min(axis=0)],
            "max": [round(float(x), 6) for x in points.max(axis=0)]}


class SelectionMesh:
    def __init__(self, obj, space, np):
        self.obj, self.data, self.space, self.np = obj, obj.data, space, np
        self.deadline = monotonic() + SELECTION_SECONDS
        data = self.data
        if sum(map(len, (data.vertices, data.edges, data.polygons, data.loops))) > MAX_SELECTION_ELEMENTS:
            raise BridgeError("BUDGET_EXCEEDED", "Mesh exceeds the selection topology budget.", status=409)
        self.local = self.array(data.vertices, "co", 3)
        self.edges = self.array(data.edges, "vertices", 2, np.int32)
        self.matrix = np.asarray(obj.matrix_world, dtype=float)
        self.orientation_sign = -1 if space == "world" and np.linalg.det(self.matrix[:3, :3]) < 0 else 1
        self.world = self.local @ self.matrix[:3, :3].T + self.matrix[:3, 3]
        self.points = self.world if space == "world" else self.local
        if not len(self.points) or not np.isfinite(self.points).all():
            raise BridgeError("GEOMETRY_REJECTED", "Selection requires finite mesh vertices.", status=409)
        self.diagonal = float(np.linalg.norm(np.ptp(self.points, axis=0)))
        self.domains = {"vertices": len(data.vertices), "edges": len(data.edges), "faces": len(data.polygons)}
        self.borderline = set()
        self.skipped_orientation = set()
        self.limitations = set()
        scale = np.linalg.norm(self.matrix[:3, :3], axis=0)
        if space == "world" and not np.allclose(scale, scale[0]):
            self.limitations.add("non_uniform_scale")

    def check_time(self):
        if monotonic() >= self.deadline:
            raise BridgeError("BUDGET_EXCEEDED", "Selection exceeds its time budget.", status=409)

    def array(self, collection, field, width, dtype=None):
        values = self.np.empty((len(collection), width), dtype=dtype or self.np.float32)
        collection.foreach_get(field, values.ravel())
        return values

    @cached_property
    def faces(self):
        loops = self.array(self.data.loops, "vertex_index", 1, self.np.int32).ravel()
        starts = self.array(self.data.polygons, "loop_start", 1, self.np.int32).ravel()
        sizes = self.array(self.data.polygons, "loop_total", 1, self.np.int32).ravel()
        return [loops[start:start + size] for start, size in zip(starts, sizes)]

    @cached_property
    def edge_indices(self):
        return {tuple(sorted(map(int, edge))): i for i, edge in enumerate(self.edges)}

    @cached_property
    def incidence(self):
        face_edges, edge_faces = [], [[] for _ in self.edges]
        for i, vertices in enumerate(self.faces):
            if i % 256 == 0:
                self.check_time()
            sides = []
            for j, a in enumerate(vertices):
                b = vertices[(j + 1) % len(vertices)]
                edge = self.edge_indices.get((min(a, b), max(a, b)))
                if edge is None:
                    raise BridgeError("GEOMETRY_REJECTED", "Mesh has inconsistent face edges.", status=409)
                edge_faces[edge].append((i, a < b))
                sides.append(edge)
            face_edges.append(sides)
        return face_edges, edge_faces

    @cached_property
    def vertex_edges(self):
        incident = [[] for _ in self.points]
        for i, (a, b) in enumerate(self.edges):
            incident[a].append(i)
            incident[b].append(i)
        return incident

    def element(self, domain, index):
        if domain == "vertices":
            return [index]
        return self.edges[index] if domain == "edges" else self.faces[index]

    def adjacent(self, domain, index):
        if domain == "vertices":
            return (int(b if a == index else a) for a, b in self.edges[self.vertex_edges[index]])
        if domain == "edges":
            a, b = self.edges[index]
            return (*self.vertex_edges[a], *self.vertex_edges[b])
        face_edges, edge_faces = self.incidence
        return (face for edge in face_edges[index] for face, _ in edge_faces[edge])

    def flood(self, domain, seed, permitted, depth=None):
        found, queue = {seed}, deque([(seed, 0)])
        while queue:
            index, distance = queue.popleft()
            self.check_time()
            if distance == depth:
                continue
            for other in self.adjacent(domain, index):
                if other not in found and permitted(index, other):
                    found.add(other)
                    queue.append((other, distance + 1))
        return found

    def components(self, domain, indexes):
        left = set(indexes)
        for seed in sorted(indexes):
            if seed in left:
                component = self.flood(domain, seed, lambda _, i: i in left)
                left.difference_update(component)
                yield component

    @cached_property
    def face_normals(self):
        return self.normals(self.data.polygons)

    def normals(self, collection):
        np = self.np
        values = self.array(collection, "normal", 3)
        if self.space == "world":
            try:
                values = values @ np.linalg.inv(self.matrix[:3, :3])
            except np.linalg.LinAlgError as error:
                raise BridgeError("GEOMETRY_REJECTED", "World normals require an invertible transform.",
                                  status=409) from error
        return values

    def direction(self, domain, criterion):
        axis = criterion.get("axis")
        vector = criterion.get("vector")
        if (axis is None) == (vector is None):
            _invalid("Provide exactly one direction axis or vector.")
        if axis is not None:
            vector = [0.0, 0.0, 0.0]
            vector["xyz".index(axis[1])] = 1.0 if axis[0] == "+" else -1.0
        np = self.np
        vector = np.asarray(vector, dtype=float)
        length = np.linalg.norm(vector)
        if not np.isfinite(length) or length == 0:
            _invalid("Direction vector must be finite and nonzero.")
        if domain == "edges":
            a, b = self.edges.T
            vectors = self.points[b] - self.points[a]
        else:
            if "edge_relation" in criterion:
                _invalid("edge_relation is valid only for edges.")
            vectors = self.face_normals if domain == "faces" else self.normals(self.data.vertices)
        lengths = np.linalg.norm(vectors, axis=1)
        dot = np.divide(vectors @ (vector / length), lengths, out=np.zeros(len(vectors)), where=lengths > 0)
        if domain == "edges":
            dot = np.abs(dot)
        angles = np.rad2deg(np.arccos(np.clip(dot, -1, 1)))
        if criterion.get("edge_relation") == "perpendicular":
            angles = 90 - angles
        threshold = criterion.get("within_deg", 20)
        valid = lengths > 0
        mask = valid & (angles <= threshold)
        near = valid & (np.abs(angles - threshold) <= max(1e-8, threshold * 0.05))
        self.borderline.update(map(int, np.flatnonzero(near)))
        misses = angles[valid & ~mask]
        detail = {"angle_deg": threshold}
        if len(misses):
            detail["nearest_miss"] = round(float(misses.min()), 6)
        return set(map(int, np.flatnonzero(mask))), detail

    def tag(self, domain, name):
        attr = self.data.attributes.get("mcp_tag_" + name)
        domain_name = {"vertices": "POINT", "edges": "EDGE", "faces": "FACE"}[domain]
        if attr is None or attr.domain != domain_name or attr.data_type != "BOOLEAN":
            _invalid("Tag is missing or belongs to a different element domain.")
        values = self.array(attr.data, "value", 1, self.np.bool_).ravel()
        return set(map(int, self.np.flatnonzero(values)))

    def dihedral(self, edge):
        adjacent = self.incidence[1][edge]
        if len(adjacent) != 2 or adjacent[0][1] == adjacent[1][1]:
            self.skipped_orientation.add(edge)
            return None
        np = self.np
        left, right = adjacent
        a, b = sorted(map(int, self.edges[edge]))
        if not left[1]:
            a, b = b, a
        first, second = self.face_normals[[left[0], right[0]]]
        length = float(np.linalg.norm(self.points[b] - self.points[a]))
        if not length or not np.linalg.norm(first) or not np.linalg.norm(second):
            self.skipped_orientation.add(edge)
            return None
        tangent = (self.points[b] - self.points[a]) / length
        return self.orientation_sign * math.degrees(
            math.atan2(float(np.dot(np.cross(first, second), tangent)), float(np.dot(first, second))))

    def rim(self, criterion):
        of = criterion["of"]
        region = self.tag("faces", of["name"]) if of["by"] == "tag" else self.direction("faces", of)[0]
        indexes = {i for i, neighbors in enumerate(self.incidence[1])
                   if sum(face in region for face, _ in neighbors) == 1}
        ring = criterion.get("ring", "all")
        if ring == "all":
            return indexes
        selected = set()
        for component in self.components("faces", region):
            sides = {edge for face in component for edge in self.incidence[0][face]} & indexes
            outgoing, incoming = {}, set()
            for edge in sides:
                # The selected face supplies the directed boundary edge.
                a, b = sorted(map(int, self.edges[edge]))
                _, forward = next((face, direct) for face, direct in self.incidence[1][edge] if face in component)
                if not forward:
                    a, b = b, a
                if a in outgoing or b in incoming:
                    raise BridgeError("GEOMETRY_REJECTED", "Rim loops meet at a branching vertex.", status=409)
                outgoing[a] = (b, edge)
                incoming.add(b)
            if outgoing.keys() != incoming:
                raise BridgeError("GEOMETRY_REJECTED", "Rim contains an open boundary loop.", status=409)
            if not outgoing:
                continue
            normal = self.face_normals[list(component)].sum(axis=0)
            length = self.np.linalg.norm(normal)
            if length == 0:
                raise BridgeError("GEOMETRY_REJECTED", "Rim requires a consistent region orientation.", status=409)
            normal /= length
            unvisited = set(outgoing)
            for first in sorted(outgoing):
                if first not in unvisited:
                    continue
                vertices, edges = [], []
                current = first
                while current in unvisited:
                    self.check_time()
                    unvisited.remove(current)
                    vertices.append(current)
                    current, edge = outgoing[current]
                    edges.append(edge)
                points = self.points[vertices] - self.points[first]
                span = float(self.np.ptp(points @ normal))
                area = float(self.np.cross(points, self.np.roll(points, -1, axis=0)).sum(axis=0) @ normal)
                if span > max(1e-5, self.diagonal * 1e-6) or area == 0:
                    raise BridgeError("GEOMETRY_REJECTED", "Rim classification requires planar, nonzero-area loops.",
                                      status=409)
                if (area * self.orientation_sign > 0) == (ring == "outer"):
                    selected.update(edges)
        return selected

    def criterion(self, domain, spec, roles, revision):
        by = spec["by"]
        size = self.domains[domain]
        np = self.np
        if by == "everything":
            return set(range(size)), {}
        if by in {"indices", "role"}:
            if by == "indices":
                if spec.get("mesh_revision", revision) != revision:
                    raise BridgeError("REVISION_CONFLICT", "The selected mesh revision changed.", status=409)
                indexes = spec["indices"]
            else:
                indexes = roles.get((spec["step_id"], spec["role"], domain))
                if indexes is None:
                    _invalid("Role is unavailable for this step and domain.")
            if any(not 0 <= index < size for index in indexes):
                _invalid("Index is outside the element domain.")
            return set(indexes), {}
        if by == "direction":
            return self.direction(domain, spec)
        if by == "tag":
            return self.tag(domain, spec["name"]), {}
        if by == "material":
            if domain != "faces":
                _invalid("Material selection requires faces.")
            material = self.array(self.data.polygons, "material_index", 1, np.int32).ravel()
            return set(map(int, np.flatnonzero(material == spec["slot_index"]))), {}
        if by in {"boundary", "non_manifold", "valence", "dihedral", "rim"}:
            return self.topological(domain, spec), {}
        if by in {"linked", "loop", "ring"}:
            return self.traverse(domain, spec), {}
        if by in {"box", "radius", "extreme"}:
            return self.spatial(domain, spec)
        _invalid("Unknown selection criterion.")

    def topological(self, domain, spec):
        by = spec["by"]
        if by == "valence" and domain == "vertices":
            return {i for i, edges in enumerate(self.vertex_edges) if spec["min"] <= len(edges) <= spec["max"]}
        if by == "non_manifold" and domain == "vertices":
            return self.non_manifold_vertices()
        if domain != "edges" or by == "valence":
            _invalid("Criterion is invalid for this element domain.")
        if by == "boundary":
            return {i for i, faces in enumerate(self.incidence[1]) if len(faces) == 1}
        if by == "non_manifold":
            return {i for i, faces in enumerate(self.incidence[1]) if len(faces) != 2}
        if by == "rim":
            return self.rim(spec)
        loop = set()
        for index in range(len(self.edges)):
            self.check_time()
            angle = self.dihedral(index)
            if angle is None:
                continue
            low, high = spec["min_deg"], spec["max_deg"]
            if any(abs(abs(angle) - bound) <= max(1e-8, bound * 0.05) for bound in (low, high)):
                self.borderline.add(index)
            sign = spec.get("convexity", "any")
            if low <= abs(angle) <= high and (sign == "any" or (angle > 0 if sign == "convex" else angle < 0)):
                loop.add(index)
        return loop

    def non_manifold_vertices(self):
        marked = set()
        edge_faces = self.incidence[1]
        for index, edges in enumerate(self.vertex_edges):
            self.check_time()
            if not edges or any(len(edge_faces[edge]) != 2 for edge in edges):
                marked.add(index)
                continue
            neighbors = defaultdict(set)
            for edge in edges:
                first, second = (face for face, _ in edge_faces[edge])
                neighbors[first].add(second)
                neighbors[second].add(first)
            pending = [next(iter(neighbors))]
            visited = set(pending)
            while pending:
                adjacent = neighbors[pending.pop()] - visited
                visited.update(adjacent)
                pending.extend(adjacent)
            if len(visited) != len(neighbors):
                marked.add(index)
        return marked

    def traverse(self, domain, spec):
        seed, by = spec["seed"], spec["by"]
        if not 0 <= seed < self.domains[domain]:
            _invalid("Seed is outside the element domain.")
        if by == "linked":
            limit = spec.get("limit_deg")
            if limit is None:
                return self.flood(domain, seed, lambda _, __: True)
            if domain != "faces":
                _invalid("Dihedral-limited linked selection requires faces.")
            face_edges, _ = self.incidence
            def permissible(first, second):
                for edge in set(face_edges[first]).intersection(face_edges[second]):
                    angle = self.dihedral(edge)
                    if angle is not None and abs(angle) <= limit:
                        return True
                return False
            return self.flood(domain, seed, permissible)
        if domain != "edges":
            _invalid("Loop and ring require edges.")
        face_edges, edge_faces = self.incidence
        found, queue = {seed}, deque([seed])
        while queue:
            self.check_time()
            edge = queue.popleft()
            if by == "ring":
                neighbors = []
                for face, _ in edge_faces[edge]:
                    sides = face_edges[face]
                    if len(sides) == 4:
                        neighbors.append(sides[(sides.index(edge) + 2) % 4])
            else:
                neighbors = []
                for vertex in self.edges[edge]:
                    incident = self.vertex_edges[vertex]
                    if len(incident) != 4 or any(len(edge_faces[i]) != 2 for i in incident):
                        continue
                    shared = {side for face, _ in edge_faces[edge] for side in face_edges[face]}
                    opposite = set(incident) - shared
                    if len(opposite) == 1:
                        neighbors.extend(opposite)
            for neighbor in sorted(set(neighbors) - found):
                found.add(neighbor)
                queue.append(neighbor)
        return found

    def spatial(self, domain, spec):
        np, by = self.np, spec["by"]
        indexes = range(self.domains[domain])
        if not indexes:
            return set(), {}
        axis = None
        if by == "extreme":
            token = spec["axis"]
            axis = "xyz".index(token[1])
            sign = 1 if token[0] == "+" else -1
            floor = self.diagonal * 1e-6
            tolerance = max(floor, spec.get("within", spec.get("within_rel", 1e-4) * self.diagonal))
            groups = self.components(domain, indexes) if spec.get("scope") == "component" else (indexes,)
            selected = set()
            nearest = math.inf
            for group in groups:
                anchors = []
                for index in group:
                    self.check_time()
                    values = self.points[self.element(domain, index), axis] * sign
                    if domain != "edges":
                        values = [float(np.mean(values))]
                    anchors.append((index, float(min(values)), float(max(values))))
                if spec["side"] == "max":
                    extreme = max(hi for _, _, hi in anchors)
                    misses = ((index, extreme - lo) for index, lo, _ in anchors)
                else:
                    extreme = min(lo for _, lo, _ in anchors)
                    misses = ((index, hi - extreme) for index, _, hi in anchors)
                for index, miss in misses:
                    if abs(miss - tolerance) <= tolerance * 0.05:
                        self.borderline.add(index)
                    if miss <= tolerance:
                        selected.add(index)
                    else:
                        nearest = min(nearest, miss)
            return selected, {"tolerance_abs": round(tolerance, 6), **({"nearest_miss": round(nearest, 6)}
                              if math.isfinite(nearest) else {})}
        selected = set()
        nearest = math.inf
        anchor = spec.get("anchor", "center")
        for index in indexes:
            self.check_time()
            vertices = self.points[self.element(domain, index)]
            anchors = vertices if anchor != "center" else vertices.mean(axis=0, keepdims=True)
            if by == "radius":
                distance = float(np.linalg.norm(anchors[0] - spec["center"]))
                radius = spec["radius"]
                if abs(distance - radius) <= radius * 0.05:
                    self.borderline.add(index)
                if distance <= radius:
                    selected.add(index)
                else:
                    nearest = min(nearest, distance)
            else:
                inside = ((anchors >= spec["min"]) & (anchors <= spec["max"])).all(axis=1)
                matches = inside.all() if anchor == "all_vertices" else inside.any()
                if matches:
                    selected.add(index)
                else:
                    outside = np.maximum(0, np.maximum(np.asarray(spec["min"]) - anchors,
                                                       anchors - np.asarray(spec["max"])))
                    misses = np.linalg.norm(outside, axis=1)
                    nearest = min(nearest, float(misses.max() if anchor == "all_vertices" else misses.min()))
        return selected, {"nearest_miss": round(nearest, 6)} if math.isfinite(nearest) else {}

    def vertex_indexes(self, domain, indexes):
        return sorted({int(vertex) for index in indexes for vertex in self.element(domain, index)})


def resolve_selection(obj, selection, *, offset=0, limit=4096, roles=None):
    """Resolve and page a validated selection without mutating the scene."""
    import numpy as np

    space = selection.get("space", "object")
    domain = selection["domain"]
    mesh = SelectionMesh(obj, space, np)
    if domain not in mesh.domains or space not in {"object", "world"}:
        _invalid("Unknown selection domain or coordinate space.")
    revision = mesh_revision(obj.data)
    rows = []
    selected = None
    for spec in selection["criteria"]:
        mesh.check_time()
        indexes, detail = mesh.criterion(domain, spec, roles or {}, revision)
        parameters = {key: value for key, value in spec.items() if key != "indices"}
        if spec["by"] == "indices":
            parameters["supplied_count"] = len(spec["indices"])
            parameters["indices_digest"] = sha256(json.dumps(sorted(spec["indices"]),
                                                             separators=(",", ":")).encode()).hexdigest()
        rows.append({**parameters, **detail, "matched": len(indexes)})
        if selected is None:
            selected = indexes
        elif selection.get("combine", "all") == "all":
            selected &= indexes
        else:
            selected |= indexes
    frontier = selected.copy()
    for _ in range(selection.get("grow", 0)):
        if not frontier:
            break
        neighbors = set()
        for index in frontier:
            mesh.check_time()
            neighbors.update(mesh.adjacent(domain, index))
        frontier = neighbors - selected
        selected.update(frontier)
    if selection.get("invert", False):
        selected = set(range(mesh.domains[domain])) - selected
    if not selected:
        raise BridgeError("SELECTION_EMPTY", "Selection matched no elements.", status=409,
                          details={"per_criterion": rows})
    expected = selection.get("expected_count")
    if expected is not None and not expected["min"] <= len(selected) <= expected["max"]:
        raise BridgeError("REVISION_CONFLICT", "Selection count differs from the expected range.", status=409,
                          details={"count": len(selected), "expected_count": expected})
    indexes = sorted(selected)
    vertices = mesh.vertex_indexes(domain, indexes)
    components, component_count = [], 0
    for component in mesh.components(domain, indexes):
        component_count += 1
        if component_count <= 16:
            components.append({"count": len(component),
                               "bounds": _bounds(mesh.points[mesh.vertex_indexes(domain, component)])})
    material = any(row["by"] == "material" for row in rows)
    tags = any(row["by"] == "tag" or row.get("of", {}).get("by") == "tag" for row in rows)
    digest_data = json.dumps([revision, domain, space, indexes, rows], sort_keys=True, separators=(",", ":"))
    result = {
        "domain": domain, "space": space, "count": len(indexes), "indices": indexes[offset:offset + limit],
        "offset": offset, "limit": limit, "truncated": offset + limit < len(indexes),
        "bounds": {"object": _bounds(mesh.local[vertices]), "world": _bounds(mesh.world[vertices])},
        "components": components, "components_total": component_count,
        "digest": sha256(digest_data.encode()).hexdigest(), "mesh_revision": revision, "resolved": rows,
        "diagnostics": {"borderline": len(mesh.borderline), "skipped_orientation": len(mesh.skipped_orientation),
                        "limitations": sorted(mesh.limitations)}
    }
    if material or space == "world":
        result["object_revision"] = object_revision(obj)
    if tags:
        result["tag_revision"] = tag_revision(obj.data)
    mesh.check_time()
    return result
