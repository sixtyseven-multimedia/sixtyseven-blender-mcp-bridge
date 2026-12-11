"""Transported profile rings along bounded point, curve or helical paths."""
import math
from time import monotonic

from .protocol import BridgeError
from .solid_geometry import MAX_SOLID_FACES, MAX_SOLID_VERTICES, extrude_outline


def _reject(message, code="GEOMETRY_REJECTED"):
    raise BridgeError(code, message, status=409)


def _segments(radius, sweep, tolerance, minimum):
    angle = 2 * math.acos(max(-1, 1 - tolerance / radius))
    count = max(minimum, math.ceil(sweep / angle)) if angle else 4097
    if count > 2048:
        _reject("Sweep curve exceeds the chord-error sampling budget.", "BUDGET_EXCEEDED")
    return count


def _sample_curve(obj, chord_error, *, world):
    from mathutils import Vector

    if obj is None or obj.type != "CURVE" or len(obj.data.splines) != 1 or len(obj.modifiers):
        _reject("Sweep requires an unmodified single-spline curve object.")
    spline = obj.data.splines[0]
    transform = (lambda point: obj.matrix_world @ point) if world else (lambda point: point)
    if spline.type == "POLY":
        return [transform(Vector(point.co[:3])) for point in spline.points], spline.use_cyclic_u
    if spline.type != "BEZIER":
        _reject("Sweep curve sampling supports poly and Bezier splines.")
    knots = list(spline.bezier_points)
    last = len(knots) if spline.use_cyclic_u else len(knots) - 1
    sampled = [transform(knots[0].co)]

    def subdivision(a, b, c, d, depth):
        delta = d - a
        length = delta.length
        error = max((b - a).cross(delta).length, (c - a).cross(delta).length) / length if length else math.inf
        chord_polygon = (b-a).length + (c-b).length + (d-c).length
        if error <= chord_error and chord_polygon - length <= chord_error:
            sampled.append(d)
            if len(sampled) > 2049:
                _reject("Sweep curve exceeds its sample limit.", "BUDGET_EXCEEDED")
            return
        if depth == 12:
            _reject("Sweep Bezier sampling exceeds its subdivision budget.", "BUDGET_EXCEEDED")
        ab, bc, cd = (a + b) / 2, (b + c) / 2, (c + d) / 2
        abc, bcd = (ab + bc) / 2, (bc + cd) / 2
        middle = (abc + bcd) / 2
        subdivision(a, ab, abc, middle, depth + 1)
        subdivision(middle, bcd, cd, d, depth + 1)

    for i in range(last):
        a, b = knots[i], knots[(i + 1) % len(knots)]
        subdivision(transform(a.co), transform(a.handle_right), transform(b.handle_left), transform(b.co), 0)
    if spline.use_cyclic_u:
        sampled.pop()
    return sampled, spline.use_cyclic_u


def _path(spec, tolerance, closed, lookup):
    from mathutils import Vector

    kind = spec["kind"]
    if kind == "points":
        return [Vector(point) for point in spec["points"]]
    if kind == "curve_object":
        points, cyclic = _sample_curve(lookup(spec["name"]), tolerance, world=True)
        if cyclic != closed:
            _reject("The requested closure must match the source path curve.")
        return points
    if closed and (spec["pitch"] != 0 or spec["turns"] % 1):
        _reject("A closed helix requires zero pitch and whole turns.")
    sweep = 2 * math.pi * spec["turns"]
    count = _segments(spec["radius"], sweep, tolerance, 12)
    return [Vector((spec["radius"] * math.cos(sweep * i / count),
                    spec["radius"] * math.sin(sweep * i / count), spec["pitch"] * spec["turns"] * i / count))
            for i in range(count + (not closed))]


def _profile(spec, tolerance, lookup):
    kind = spec["kind"]
    if kind == "circle":
        r = spec["radius"]
        count = _segments(r, 2 * math.pi, tolerance, 12)
        return [{"point": [r * math.cos(i * 2 * math.pi / count), r * math.sin(i * 2 * math.pi / count)]}
                for i in range(count)], []
    if kind == "rounded_rect":
        x, y = spec["size"][0] / 2, spec["size"][1] / 2
        r = spec["radius"]
        if r >= min(x, y):
            _reject("Profile corner radius must be smaller than half the narrow side.")
        if not r:
            return [{"point": point} for point in [(-x, -y), (x, -y), (x, y), (-x, y)]], []
        positions = [((-x+r, -y), 0), ((x-r, -y), 90), ((x, -y+r), 0), ((x, y-r), 90),
                     ((x-r, y), 0), ((-x+r, y), 90), ((-x, y-r), 0), ((-x, -y+r), 90)]
        return [{"point": point, "arc_deg": turn} for point, turn in positions], []
    if kind == "polygon":
        return spec["outline"], spec["holes"]
    points, cyclic = _sample_curve(lookup(spec["name"]), tolerance, world=False)
    if not cyclic or any(abs(point.z - points[0].z) > 1e-5 for point in points):
        _reject("The profile curve must be cyclic and planar in its local XY frame.")
    return [{"point": [point.x, point.y]} for point in points], []


def _round_path(points, radius, tolerance, closed):
    from mathutils import Quaternion

    prepared = []
    for i, point in enumerate(points):
        if not closed and i in {0, len(points) - 1}:
            prepared.append(point)
            continue
        incoming, outgoing = point - points[i - 1], points[(i + 1) % len(points)] - point
        if min(incoming.length, outgoing.length) <= 1e-7:
            _reject("Sweep path has a zero-length segment.")
        turn = incoming.angle(outgoing)
        if turn <= 1e-7:
            prepared.append(point)
            continue
        if turn >= math.pi - 1e-5:
            _reject("Sweep path reverses direction.")
        distance = radius * math.tan(turn / 2)
        if distance >= 0.5 * min(incoming.length, outgoing.length):
            _reject("Round join does not fit the adjacent path segments.")
        t, n = incoming.normalized(), outgoing.normalized()
        start = point - t * distance
        normal = t.cross(n).normalized()
        center = start + normal.cross(t) * radius
        subdivisions = _segments(radius, turn, tolerance, 2)
        prepared.extend(center + Quaternion(normal, turn * j / subdivisions) @ (start - center)
                        for j in range(subdivisions + 1))
        if len(prepared) > 2048:
            _reject("Round joins exceed the path sampling budget.", "BUDGET_EXCEEDED")
    return prepared


def sweep_geometry(args, lookup):
    import numpy as np
    from mathutils import Quaternion, Vector

    deadline = monotonic() + 9
    tolerance, closed = args["max_chord_error"], args["closed"]
    points = _path(args["path"], tolerance, closed, lookup)
    if len(points) < (3 if closed else 2) or len(points) > 2048:
        _reject("Sweep path has an unsupported number of samples.")
    if args["join"] == "round":
        points = _round_path(points, args["round_radius"], tolerance, closed)
    raw_segments = [b - a for a, b in zip(points, points[1:] + (points[:1] if closed else []))]
    if any(segment.length <= 1e-7 for segment in raw_segments):
        _reject("Sweep path has a zero-length segment.")
    segments = [segment.normalized() for segment in raw_segments]
    lengths = np.concatenate(([0.0], np.cumsum([segment.length for segment in raw_segments])))
    parameters = lengths[:len(points)] / lengths[-1]
    joins = [(segments[(i - 1) % len(segments)] if closed or i else segments[0],
              segments[min(i, len(segments)-1)]) for i in range(len(points))]
    tangents = []
    for first, second in joins:
        if first.dot(second) < -0.99999:
            _reject("Sweep path reverses direction.")
        tangents.append((first + second).normalized())
    shape, holes = _profile(args["profile"], tolerance, lookup)
    cap_vertices, cap_triangles, _ = extrude_outline(
        {"outline": shape, "holes": holes, "max_chord_error": tolerance, "height": 1}, deadline)
    width = len(cap_vertices) // 2
    flat = [(x, y) for x, y, _ in cap_vertices[:width]]
    bottom = [face for face in cap_triangles if all(index < width for index in face)]
    walls = [face[:2] for face in cap_triangles if any(index < width for index in face)
             and any(index >= width for index in face)]
    if width * len(points) > MAX_SOLID_VERTICES:
        _reject("Sweep exceeds the vertex budget.", "BUDGET_EXCEEDED")
    tangent = tangents[0]
    axis = Vector(args["up"]) if "up" in args else min(
        (Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1))), key=lambda v: abs(v.dot(tangent)))
    axis = axis - tangent * axis.dot(tangent)
    if axis.length <= 1e-7:
        _reject("Sweep up direction must not be parallel to the path.")
    axis.normalize()
    frames = []
    for next_tangent in tangents:
        if tangent.dot(next_tangent) < -0.99999:
            _reject("Sweep frame reversal is unsupported.")
        axis = tangent.rotation_difference(next_tangent) @ axis
        axis = (axis - next_tangent * axis.dot(next_tangent)).normalized()
        tangent = next_tangent
        frames.append(axis.copy())
    holonomy = 0.0
    if closed:
        final = tangents[-1].rotation_difference(tangents[0]) @ frames[-1]
        holonomy = math.atan2(tangents[0].dot(final.cross(frames[0])), final.dot(frames[0]))
    stations = args["stations"]
    positions = [station["at"] for station in stations]
    scales = [station["scale"] for station in stations]
    twists = [station["twist_deg"] for station in stations]
    if closed and (scales[0] != scales[-1] or (twists[0] - twists[-1]) % 360):
        _reject("Closed sweep station scales and twists must agree at the seam.")
    vertices = []
    for i, (point, tangent, axis) in enumerate(zip(points, tangents, frames)):
        if monotonic() >= deadline:
            _reject("Sweep preparation exceeds its time budget.", "BUDGET_EXCEEDED")
        phase = parameters[i]
        scale = float(np.interp(phase, positions, scales))
        twist = math.radians(float(np.interp(phase, positions, twists))) + holonomy * phase
        axis = Quaternion(tangent, twist) @ axis
        right = tangent.cross(axis)
        first, second = joins[i]
        stretch = 1.0 / max(first.dot(tangent), 1e-8)
        if args["join"] == "miter" and stretch > args["miter_limit"]:
            _reject("Sweep miter exceeds its limit.")
        turn = second - first
        if turn.length > 1e-7:
            turn.normalize()
        for x, y in flat:
            radial = x * axis + y * right
            if args["join"] == "miter":
                radial += turn * (radial.dot(turn) * (stretch - 1))
            vertices.append(tuple(point + scale * radial))
    faces = []
    for i in range(len(points) - int(not closed)):
        j = (i + 1) % len(points)
        faces.extend([i * width + a, i * width + b, j * width + b, j * width + a] for a, b in walls)
    if args["caps"]:
        faces.extend(bottom)
        offset = (len(points) - 1) * width
        faces.extend([offset + index for index in reversed(face)] for face in bottom)
    if len(faces) > MAX_SOLID_FACES:
        _reject("Sweep exceeds the face budget.", "BUDGET_EXCEEDED")
    return vertices, faces, closed or args["caps"]
