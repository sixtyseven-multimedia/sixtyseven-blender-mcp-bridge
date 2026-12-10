"""Bounded local geometry for the H8 solid primitives."""
import math
from time import monotonic

from .protocol import BridgeError


MAX_OUTLINE_POINTS = 1024
MAX_SOLID_VERTICES = 65_536
MAX_SOLID_FACES = 65_536
SOLID_SECONDS = 9


def _reject(message, code="GEOMETRY_REJECTED"):
    raise BridgeError(code, message, status=409)


def _check_time(deadline):
    if monotonic() >= deadline:
        _reject("Solid preparation exceeds the time budget.", "BUDGET_EXCEEDED")


def _sign(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _segments_meet(a, b, c, d):
    if any(max(min(a[i], b[i]), min(c[i], d[i])) > min(max(a[i], b[i]), max(c[i], d[i]))
           for i in range(2)):
        return False
    return _sign(a, b, c) * _sign(a, b, d) <= 0 and _sign(c, d, a) * _sign(c, d, b) <= 0


def _outline_area(points):
    return sum(a[0] * b[1] - a[1] * b[0] for a, b in zip(points, points[1:] + points[:1])) * 0.5


def _edges(ring):
    return list(zip(ring, ring[1:] + ring[:1]))


def _inside(point, ring):
    x, y = point
    return sum((a[1] > y) != (b[1] > y) and
               x < (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]) + a[0]
               for a, b in _edges(ring)) % 2 == 1


def _validate_simple(ring, deadline, *, closed=True):
    edges = _edges(ring) if closed else list(zip(ring, ring[1:]))
    for i, (a, b) in enumerate(edges):
        _check_time(deadline)
        if math.dist(a, b) <= 1e-8:
            _reject("Solid profile contains coincident consecutive points.")
        end = len(edges) - int(closed and i == 0)
        for j in range(i + 2, end):
            c, d = edges[j]
            if _segments_meet(a, b, c, d):
                _reject("Solid profile crosses or touches itself.")


def _curve_ring(stations, chord_error, deadline):
    result = []
    for curr, nxt in _edges(stations):
        _check_time(deadline)
        a, b = tuple(curr["point"]), tuple(nxt["point"])
        sweep = math.radians(curr.get("arc_deg", 0))
        result.append(a)
        if sweep == 0:
            continue
        x, y = b[0] - a[0], b[1] - a[1]
        if math.hypot(x, y) <= 1e-8:
            _reject("Arc endpoints must be distinct.")
        offset = 0.5 / math.tan(sweep / 2)
        cx, cy = (a[0] + b[0]) * 0.5 - y * offset, (a[1] + b[1]) * 0.5 + x * offset
        radius = math.hypot(a[0] - cx, a[1] - cy)
        max_angle = min(math.pi / 4, 2 * math.acos(max(-1, 1 - chord_error / radius)))
        if not max_angle:
            _reject("Outline arc would exceed its chord-error budget.", "BUDGET_EXCEEDED")
        count = math.ceil(abs(sweep) / max_angle)
        if count > 128:
            _reject("Outline arc exceeds the subdivision budget.", "BUDGET_EXCEEDED")
        start = math.atan2(a[1] - cy, a[0] - cx)
        for index in range(1, count):
            angle = start + sweep * index / count
            result.append((cx + radius * math.cos(angle), cy + radius * math.sin(angle)))
    return result


def _grid_holes(pattern):
    center, spacing = pattern["origin"], pattern["spacing"]
    segments, radius = pattern["segments"], pattern["radius"]
    for row in range(pattern["rows"]):
        for col in range(pattern["columns"]):
            x, y = center[0] + spacing[0] * col, center[1] + spacing[1] * row
            yield [(x + radius * math.cos(2 * math.pi * i / segments),
                    y + radius * math.sin(2 * math.pi * i / segments)) for i in range(segments)]


def extrude_outline(args, deadline):
    from mathutils import Vector
    from mathutils.geometry import delaunay_2d_cdt

    rings = [_curve_ring(ring, args["max_chord_error"], deadline)
             for ring in [args["outline"], *args.get("holes", [])]]
    if "hole_pattern" in args:
        rings.extend(_grid_holes(args["hole_pattern"]))
    if sum(map(len, rings)) > MAX_OUTLINE_POINTS:
        _reject("Solid outline exceeds the sampled point budget.", "BUDGET_EXCEEDED")
    for index, ring in enumerate(rings):
        _validate_simple(ring, deadline)
        area = _outline_area(ring)
        if abs(area) < 1e-10:
            _reject("Solid outline contains a zero-area ring.")
        if (area > 0) != (index == 0):
            ring.reverse()
        if index:
            if not _inside(ring[0], rings[0]):
                _reject("Solid holes must be inside the outer contour.")
            for j, other in enumerate(rings[:index]):
                _check_time(deadline)
                if any(_segments_meet(a, b, c, d) for a, b in _edges(ring) for c, d in _edges(other)):
                    _reject("Solid hole boundaries must not touch or cross.")
                if j and (_inside(ring[0], other) or _inside(other[0], ring)):
                    _reject("Solid holes must be disjoint.")
    flat = [point for ring in rings for point in ring]
    constraints, offset = [], 0
    for ring in rings:
        constraints.extend((offset + i, offset + (i + 1) % len(ring)) for i in range(len(ring)))
        offset += len(ring)
    points, _edges_out, faces, provenance, *_ = delaunay_2d_cdt(
        [Vector(point) for point in flat], constraints, [], 0, 1e-7)
    _check_time(deadline)
    if len(points) != len(flat) or any(len(indices) != 1 for indices in provenance):
        _reject("Solid outline could not be triangulated without changing the boundary.")
    mapping = [entry[0] for entry in provenance]
    top = []
    for face in faces:
        _check_time(deadline)
        a, b, c = triangle = [mapping[i] for i in face]
        centroid = tuple(sum(flat[i][axis] for i in triangle) / 3 for axis in (0, 1))
        if _inside(centroid, rings[0]) and not any(_inside(centroid, hole) for hole in rings[1:]):
            top.append(triangle if _sign(flat[a], flat[b], flat[c]) > 0 else [c, b, a])
    if not top:
        _reject("Solid outline did not yield cap faces.")
    count = len(flat)
    vertices = [(x, y, z) for z in (0.0, args["height"]) for x, y in flat]
    faces = [list(reversed(face)) for face in top]
    faces.extend([i + count for i in face] for face in top)
    faces.extend([a, b, b + count, a + count] for a, b in constraints)
    return vertices, faces, True


def revolve(args, deadline):
    profile = [tuple(point) for point in args["profile"]]
    closed = args["close_profile"]
    steps = args["segments"]
    if steps * len(profile) > MAX_SOLID_VERTICES:
        _reject("Revolution exceeds the vertex budget.", "BUDGET_EXCEEDED")
    if closed and (len(profile) < 3 or any(radius == 0 for radius, _ in profile)):
        _reject("A closed revolution profile must avoid the rotation axis.")
    if any(radius == 0 for radius, _ in profile[1:-1]):
        _reject("Only open profile endpoints may touch the rotation axis.")
    _validate_simple(profile, deadline, closed=closed)
    if not closed and all(radius == 0 for radius, _ in profile):
        _reject("Revolution profile lies on the rotation axis.")
    modulation = args.get("radial_modulation")
    vertices, rings = [], []
    for radius, height in profile:
        _check_time(deadline)
        if radius == 0:
            rings.append([len(vertices)] * steps)
            vertices.append((0.0, 0.0, height))
            continue
        rings.append(list(range(len(vertices), len(vertices) + steps)))
        for index in range(steps):
            angle = 2 * math.pi * index / steps
            r = radius
            if modulation:
                r *= 1 + modulation["amplitude"] * math.cos(modulation["cycles"] * angle
                                                            + math.radians(modulation["phase_deg"]))
            vertices.append((r * math.cos(angle), r * math.sin(angle), height))
    faces = []
    for first, second in zip(rings, rings[1:] + (rings[:1] if closed else [])):
        _check_time(deadline)
        for i in range(steps):
            j = (i + 1) % steps
            faces.append(list(dict.fromkeys((first[i], first[j], second[j], second[i]))))
    if not closed and args["caps"]:
        for end, row in ((0, rings[0]), (-1, rings[-1])):
            if len(set(row)) == 1:
                continue
            center = len(vertices)
            vertices.append((0.0, 0.0, profile[end][1]))
            for i in range(steps):
                j = (i + 1) % steps
                faces.append([center, row[j], row[i]] if end == 0 else [center, row[i], row[j]])
    return vertices, faces, closed or args["caps"] or (profile[0][0] == profile[-1][0] == 0)


def _rounded_shell(size, radius, segments, deadline):
    import numpy as np

    half = np.asarray(size, dtype=float) / 2
    core = half - radius
    axes = [sorted(set(np.linspace(-b, b, 2 * segments + 1).tolist() + [-c, c]))
            if radius else [-b, b] for b, c in zip(half, core)]
    positions, indices, faces = [], {}, []
    for axis in range(3):
        u, v = (axis + 1) % 3, (axis + 2) % 3
        for sign in (-1, 1):
            grid = {}
            for i, a in enumerate(axes[u]):
                _check_time(deadline)
                for j, b in enumerate(axes[v]):
                    point = np.zeros(3)
                    point[axis], point[u], point[v] = sign * half[axis], a, b
                    key = tuple(point)
                    if key not in indices:
                        if radius:
                            nearest = np.clip(point, -core, core)
                            delta = point - nearest
                            point = nearest + radius * delta / np.linalg.norm(delta)
                        indices[key] = len(positions)
                        positions.append(point.tolist())
                    grid[i, j] = indices[key]
            for i in range(len(axes[u]) - 1):
                for j in range(len(axes[v]) - 1):
                    face = [grid[i, j], grid[i + 1, j], grid[i + 1, j + 1], grid[i, j + 1]]
                    faces.append(face if sign > 0 else list(reversed(face)))
    return positions, faces


def rounded_box(args, deadline):
    size, radius = args["size"], args["radius"]
    if radius >= min(size) / 2:
        _reject("Rounded-box radius must be smaller than half the narrowest dimension.")
    vertices, faces = _rounded_shell(size, radius, args["segments"], deadline)
    if "wall_thickness" in args:
        wall = args["wall_thickness"]
        if 2 * wall >= min(size):
            _reject("Rounded-box wall must leave a nonzero inner cavity.")
        inner, shell = _rounded_shell([width - 2 * wall for width in size], max(0, radius - wall),
                                      args["segments"], deadline)
        offset = len(vertices)
        vertices.extend(inner)
        faces.extend([offset + index for index in reversed(face)] for face in shell)
    return vertices, faces, True


def solid_geometry(args):
    import numpy as np

    deadline = monotonic() + SOLID_SECONDS
    build = {"extrude_outline": extrude_outline, "revolve": revolve, "rounded_box": rounded_box}[args["kind"]]
    vertices, faces, closed = build(args, deadline)
    _check_time(deadline)
    if len(vertices) > MAX_SOLID_VERTICES or len(faces) > MAX_SOLID_FACES:
        _reject("Solid geometry exceeds the output budget.", "BUDGET_EXCEEDED")
    if closed:
        edge_counts = {}
        for face in faces:
            for a, b in _edges(face):
                key = (min(a, b), max(a, b))
                count, direction = edge_counts.get(key, (0, 0))
                edge_counts[key] = count + 1, direction + (1 if a < b else -1)
        if any(value != (2, 0) for value in edge_counts.values()):
            _reject("Solid output is not consistently oriented and closed.")
        triangles = np.asarray([[face[0], face[j], face[j + 1]]
                                for face in faces for j in range(1, len(face) - 1)], dtype=np.int32)
        positions = np.asarray(vertices) - np.asarray(vertices[0])
        a, b, c = np.moveaxis(positions[triangles], 1, 0)
        volume = float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6)
        if abs(volume) < 1e-9:
            _reject("Solid output has zero enclosed volume.")
        if volume < 0:
            faces = [list(reversed(face)) for face in faces]
    _check_time(deadline)
    return vertices, faces, closed
