"""Numerical UV projections and deterministic analysis on base-mesh loop data."""
import math

import numpy as np


def read_uv(layer, count):
    values = np.empty(count * 2, dtype=np.float32)
    layer.uv.foreach_get("vector", values)
    return values.reshape(-1, 2)


def write_uv(layer, values):
    layer.uv.foreach_set("vector", np.ascontiguousarray(values, dtype=np.float32).reshape(-1))


def loops_for(poly):
    return range(poly.loop_start, poly.loop_start + poly.loop_total)


def projection(mesh, values, faces, args):
    axis = {"x": (1, 2, 0), "y": (2, 0, 1), "z": (0, 1, 2)}
    indices = {"x": 0, "y": 1, "z": 2}
    coords = np.empty(len(mesh.vertices) * 3, dtype=np.float32)
    mesh.vertices.foreach_get("co", coords)
    coords = coords.reshape(-1, 3)
    method = args.get("method", "planar")
    default_axis = args.get("axis", "z")
    scale = np.asarray(args.get("scale", [1, 1]))
    angle = math.radians(args.get("rotation_degrees", 0))
    transform = np.array([[math.cos(angle), -math.sin(angle)], [math.sin(angle), math.cos(angle)]])
    offset = np.asarray(args.get("offset_uv", [0, 0]))
    for index in faces:
        face = mesh.polygons[index]
        loops = list(loops_for(face))
        selected_axis = default_axis
        if method == "box":
            selected_axis = "xyz"[int(np.argmax(np.abs(face.normal)))]
        points = coords[[mesh.loops[loop].vertex_index for loop in loops]][:, axis[selected_axis]]
        if method in {"cylinder", "sphere"}:
            angles = np.arctan2(points[:, 1], points[:, 0]) / (2 * math.pi) + 0.5
            if np.ptp(angles) > 0.5:
                angles = np.where(angles < 0.5, angles + 1, angles)
            if method == "cylinder":
                height = points[:, 2]
            else:
                radius = np.linalg.norm(points, axis=1)
                latitude = np.divide(points[:, 2], radius, out=np.zeros_like(radius), where=radius > 1e-12)
                height = np.arcsin(np.clip(latitude, -1, 1)) / math.pi + 0.5
            uv = np.column_stack((angles, height))
        else:
            uv = points[:, :2].copy()
            if method == "box" and face.normal[indices[selected_axis]] < 0:
                uv[:, 0] *= -1
        values[loops] = (uv * scale) @ transform.T + offset


def islands(mesh, values):
    parent = list(range(len(mesh.polygons)))
    edges = {}

    def root(index):
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    for face in mesh.polygons:
        loops = list(loops_for(face))
        for start, end in zip(loops, loops[1:] + loops[:1]):
            a, b = mesh.loops[start], mesh.loops[end]
            pair = sorted([(a.vertex_index, tuple(map(float, np.round(values[start], 6)))),
                           (b.vertex_index, tuple(map(float, np.round(values[end], 6))))])
            key = (a.edge_index, *pair)
            previous = edges.setdefault(key, face.index)
            parent[root(face.index)] = root(previous)
    groups = {}
    for face in mesh.polygons:
        groups.setdefault(root(face.index), []).append(face.index)
    return list(groups.values())


def face_areas(mesh, values):
    area_uv = np.zeros(len(mesh.polygons), dtype=np.float64)
    signed = np.zeros_like(area_uv)
    area_3d = np.array([face.area for face in mesh.polygons])
    mesh.calc_loop_triangles()
    for triangle in mesh.loop_triangles:
        a, b, c = values[list(triangle.loops)].astype(np.float64)
        cross = ((b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])) / 2
        area_uv[triangle.polygon_index] += abs(cross)
        signed[triangle.polygon_index] += cross
    return area_3d, area_uv, signed


def raster_overlap(mesh, values, resolution=256):
    covered = np.zeros((resolution, resolution), dtype=np.uint32)
    work = 0
    for triangle in mesh.loop_triangles:
        points = values[list(triangle.loops)].astype(np.float64)
        lo = np.floor(np.clip(points.min(axis=0), 0, 1) * resolution).astype(int)
        hi = np.ceil(np.clip(points.max(axis=0), 0, 1) * resolution).astype(int)
        if np.any(hi <= lo):
            continue
        work += int(np.prod(hi - lo))
        if work > 16_000_000:
            from .protocol import BridgeError

            raise BridgeError("BUDGET_EXCEEDED", "UV raster analysis exceeds the sampling budget.", status=409)
        x = (np.arange(lo[0], hi[0]) + 0.5) / resolution
        y = (np.arange(lo[1], hi[1]) + 0.5)[:, None] / resolution

        def side(a, b):
            return (b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0])

        a, b, c = points
        ab, bc, ca = side(a, b), side(b, c), side(c, a)
        mask = ((ab > 0) & (bc > 0) & (ca > 0)) | ((ab < 0) & (bc < 0) & (ca < 0))
        covered[lo[1]:hi[1], lo[0]:hi[0]] += mask
    occupied = int(np.count_nonzero(covered))
    return float(np.count_nonzero(covered > 1) / occupied) if occupied else 0.0


def transform(mesh, values, faces, args, *, density=False):
    selected = set(faces)
    area_3d, area_uv, _ = face_areas(mesh, values) if density else (None, None, None)
    if density:
        total_uv, total_3d = area_uv[faces].sum(), area_3d[faces].sum()
        target = math.sqrt(total_uv / total_3d) if total_3d > 0 else 0
    for group in islands(mesh, values):
        chosen = [face for face in group if face in selected]
        if not chosen:
            continue
        loop_ids = [loop for index in chosen for loop in loops_for(mesh.polygons[index])]
        uv = values[loop_ids]
        center = uv.mean(axis=0)
        if density:
            space, surface = area_uv[chosen].sum(), area_3d[chosen].sum()
            if space > 0 and surface > 0:
                values[loop_ids] = center + (uv - center) * target * math.sqrt(surface / space)
        else:
            angle = math.radians(args.get("rotation_degrees", 0))
            matrix = np.array([[math.cos(angle), -math.sin(angle)], [math.sin(angle), math.cos(angle)]])
            offset = np.asarray(args.get("offset_uv", [0, 0]))
            values[loop_ids] = center + ((uv - center) * args.get("scale", [1, 1])) @ matrix.T + offset


def analyze(mesh, values, texture_size, units):
    area_3d, area_uv, signed = face_areas(mesh, values)
    good = (area_3d > 0) & (area_uv > 0)
    stretch = area_3d[good] * units ** 2 / area_uv[good]
    p50, p95, maximum = np.percentile(stretch, (50, 95, 100)).tolist() if len(stretch) else (None, None, None)
    total_3d = float(area_3d[good].sum()) * units ** 2
    return {"island_count": len(islands(mesh, values)), "overlap_fraction": raster_overlap(mesh, values),
            "stretch": {"p50": p50, "p95": p95, "max": maximum},
            "outside_unit_faces": sum(bool(np.any((values[list(loops_for(poly))] < 0)
                                                 | (values[list(loops_for(poly))] > 1))) for poly in mesh.polygons),
            "mirrored_faces": int(np.count_nonzero(signed < 0)),
            "degenerate_faces": int(np.count_nonzero(~good)),
            "texel_density_px_per_m": texture_size * math.sqrt(float(area_uv[good].sum()) / total_3d) if total_3d else None}
