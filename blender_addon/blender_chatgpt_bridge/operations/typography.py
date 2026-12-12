"""Bounded text and SVG geometry, with transactional Blender publication."""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from . import mesh
from ..font_inspection import MAX_FONT_BYTES, inspect_font
from ..font_isolation import load_packed_font
from ..path_sandbox import SafeReadResolver
from ..protocol import BridgeError
from ..svg_preflight import MAX_BYTES, MAX_SEGMENTS, preflight

MAX_VERTICES = 100_000
WELD_METERS = 1e-5
_SVG_MAX_SUBDIVISIONS = 12
_SVG_MAX_RING_POINTS = 16384
_SVG_MAX_SWEEP_EDGES = 32768
_SVG_MAX_SWEEP_PAIRS = 300000
STATE = "_bridge_typography"


def _fail(code, message):
    raise BridgeError(code, message, status=409)


def _require_mode(bpy):
    if bpy.context.mode != "OBJECT":
        _fail("GEOMETRY_REJECTED", "Typography requires Object Mode.")


def _style(data, args):
    data.resolution_u = args["resolution"]
    data.render_resolution_u = args["resolution"]
    data.extrude = args["extrude"]
    data.bevel_depth = args["bevel_depth"]
    data.bevel_resolution = args["bevel_resolution"]


def _bounds(objects):
    from mathutils import Vector
    points = [obj.matrix_world @ Vector(point) for obj in objects for point in obj.bound_box]
    if not points or any(not math.isfinite(x) or abs(x) > 1e6 for p in points for x in p):
        _fail("GEOMETRY_REJECTED", "Typography bounds are outside the permitted range.")
    return [[min(p[i] for p in points) for i in range(3)], [max(p[i] for p in points) for i in range(3)]]


def _revision(obj):
    data = obj.data
    payload = [obj.type, [list(row) for row in obj.matrix_world], data.dimensions, data.extrude,
               data.bevel_depth, data.bevel_resolution, data.resolution_u, data.render_resolution_u,
               data.fill_mode, data.offset, [slot.material.name if slot.material else None for slot in obj.material_slots]]
    if obj.type == "FONT":
        payload += [data.body, data.size, data.align_x, data.align_y, data.space_character,
                    data.space_word, data.space_line, data.shear, data.font.name]
    else:
        payload += [[s.use_cyclic_u, s.resolution_u, s.material_index,
                     [[list(p.co), list(p.handle_left), list(p.handle_right), p.radius, p.tilt]
                      for p in s.bezier_points]] for s in data.splines]
    return hashlib.sha256(json.dumps(payload, allow_nan=False, separators=(",", ":")).encode()).hexdigest()


def _estimated_points(obj):
    if obj.type == "FONT":
        return max(len(obj.data.body) * 144, obj.get("_bridge_font_point_budget", 0))
    return sum(len(s.bezier_points) for s in obj.data.splines)


def _check_extrusion_volume(volume, span):
    if not math.isfinite(volume) or volume <= max(1e-18, math.prod(span)*1e-10):
        _fail("GEOMETRY_REJECTED", "Extruded typography must enclose positive manifold volume.")


def _unsafe_svg_triangle(face):
    if len(face.verts) != 3:
        return False
    # Compare Blender's polygon area with a translation-independent cross
    # product. A very small altitude relative to the span is also unsafe.
    a, b, c = (v.co for v in face.verts)
    u, v = b-a, c-a
    limit = max(1e-12, 1e-6 * max(u.length_squared, v.length_squared, (c-b).length_squared))
    return not (face.calc_area() > limit and u.cross(v).length > 2*limit)


def _retessellate_svg_caps(bm):
    """Rotate only internal cap diagonals when native tessellation leaves slivers."""
    import bmesh

    caps = [f for f in bm.faces if len(f.verts) == 3 and len({v.co.z for v in f.verts}) == 1]
    if not any(_unsafe_svg_triangle(f) for f in caps):
        return
    original = math.fsum(f.calc_area() for f in caps)
    cap_set = set(caps)
    edges = [e for e in bm.edges if e.is_manifold and all(f in cap_set for f in e.link_faces)]
    bmesh.ops.beautify_fill(bm, faces=caps, edges=edges, use_restrict_tag=False, method="AREA")
    area = math.fsum(f.calc_area() for f in bm.faces
                     if len(f.verts) == 3 and len({v.co.z for v in f.verts}) == 1)
    if not math.isclose(original, area, rel_tol=1e-5, abs_tol=1e-12):
        _fail("GEOMETRY_REJECTED", "SVG cap area changed during tessellation.")


def _mesh_data(bpy, source, weld_limit=WELD_METERS, *, holes=0, inverse=None):
    import bmesh

    data = source.data
    # Limit the native allocation separately from the welded publication limit.
    estimate = _estimated_points(source) * max(1, data.resolution_u) * (4 * data.bevel_resolution + 8)
    if estimate > 1_500_000:
        _fail("RESULT_TOO_LARGE", "Typography evaluation exceeds its allocation budget.")
    evaluated = source.evaluated_get(bpy.context.evaluated_depsgraph_get())
    result = bpy.data.meshes.new_from_object(evaluated)
    try:
        if inverse is not None:
            result.transform(inverse)
        if len(result.vertices) > 400_000:
            _fail("RESULT_TOO_LARGE", "Raw typography mesh exceeds its limit.")
        bm = bmesh.new()
        try:
            bm.from_mesh(result)
            if data.extrude > 0:
                tolerance = min(weld_limit, data.extrude / 10)
                bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=tolerance)
                bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
                if not bm.faces or any(not edge.is_manifold for edge in bm.edges):
                    _fail("GEOMETRY_REJECTED", "Extruded typography must enclose positive manifold volume.")
                span = [max(v.co[i] for v in bm.verts) - min(v.co[i] for v in bm.verts) for i in range(3)]
                _check_extrusion_volume(bm.calc_volume(signed=True), span)
            if source.type == "CURVE" and len(data.splines) > 1:
                _retessellate_svg_caps(bm)
                if data.extrude > 0 and any(not e.is_manifold for e in bm.edges):
                    _fail("GEOMETRY_REJECTED", "SVG caps must preserve manifold edges.")
            if holes:
                expected = (1-holes) * (2 if data.extrude else 1)
                if (len(bm.verts)-len(bm.edges)+len(bm.faces) != expected or
                        any(not v.is_manifold for v in bm.verts)):
                    _fail("GEOMETRY_REJECTED", "SVG cap topology does not preserve the openings.")
            if len(bm.verts) > MAX_VERTICES:
                _fail("RESULT_TOO_LARGE", "Typography mesh exceeds its vertex limit.")
            bm.to_mesh(result)
            if source.type == "CURVE" and len(data.splines) > 1:
                # Read back the published loop order. BMesh area can round
                # differently after conversion, even after a successful flip.
                bm.clear()
                bm.from_mesh(result)
                if any(_unsafe_svg_triangle(face) for face in bm.faces):
                    _fail("GEOMETRY_REJECTED", "SVG contains a zero-area or nearly collinear triangle after tessellation. Reduce the grid size or adjust hole spacing.")
        finally:
            bm.free()
        mesh._check_geometry(result)
        return result
    except Exception:
        bpy.data.meshes.remove(result)
        raise


def _round_grille_mesh(bpy, source):
    from mathutils import Matrix

    holes = len(source.data.splines)-1
    try:
        return _mesh_data(bpy, source, holes=holes)
    except BridgeError as error:
        if error.code not in {"GEOMETRY_REJECTED", "VALIDATION_ERROR"}:
            raise

    # Blender's planar scan fill can connect aligned extrema incorrectly.
    # Retry once with a different sweep direction on disposable curve data.
    rotation = Matrix.Rotation(math.radians(11), 4, "Z")
    temp = bpy.data.objects.new("_Bridge SVG retry", source.data.copy())
    try:
        temp.data.transform(rotation)
        bpy.context.scene.collection.objects.link(temp)
        bpy.context.view_layer.update()
        return _mesh_data(bpy, temp, holes=holes, inverse=rotation.transposed())
    finally:
        _remove_curve(bpy, temp)


def _lettering_mesh(bpy, source):
    if (source.type == "CURVE" and source.data.dimensions == "2D" and
            not source.data.bevel_depth and _separated_round_holes(list(source.data.splines))):
        return _round_grille_mesh(bpy, source)
    if source.type != "FONT" or source.data.bevel_depth <= 0 or source.data.extrude <= 0:
        return _mesh_data(bpy, source)
    for tolerance in (WELD_METERS, 1e-6, 3e-7):
        try:
            return _mesh_data(bpy, source, tolerance)
        except BridgeError as error:
            if error.code not in {"GEOMETRY_REJECTED", "VALIDATION_ERROR"}:
                raise
            failure = error
    raise BridgeError(
        "GEOMETRY_REJECTED",
        "This font and bevel do not produce a valid solid. Reduce bevel depth or resolution, "
        "or convert the unbeveled extrusion and bevel the resulting mesh.",
        status=409, details={"reason": "lettering_bevel_topology", "geometry_error": failure.message},
    ) from failure


def _create_mesh(bpy, source, name):
    data = _lettering_mesh(bpy, source)
    try:
        return mesh._publish(data, name, source)
    except Exception:
        bpy.data.meshes.remove(data)
        raise


def _summary(obj):
    return {"name": obj.name, "revision": _revision(obj), "type": obj.type, "bounds_m": _bounds([obj])}


def _fit(bpy, objects, width):
    bpy.context.view_layer.update()
    low, high = _bounds(objects)
    if high[0] <= low[0]:
        _fail("GEOMETRY_REJECTED", "Cannot fit geometry of zero width.")
    return width / (high[0] - low[0])


def _font_for_text(bpy, args, context):
    path = args["font"]
    if path != "builtin":
        source, snapshot = SafeReadResolver(context.project_root).read(
            path, directory="fonts", suffixes={".ttf", ".otf"}, max_bytes=MAX_FONT_BYTES)
        info = inspect_font(snapshot, args["text"], source.suffix)
        existing = None
        for font in bpy.data.fonts:
            if font.get("_bridge_font_sha256") != info.sha256 or font.packed_file is None:
                continue
            if len(font.packed_file.data) == len(snapshot) and hashlib.sha256(font.packed_file.data).hexdigest() == info.sha256:
                existing = font
                break
        with TemporaryDirectory(prefix="bridge-font-", dir=context.temp_dir) as directory:
            font = load_packed_font(bpy, Path(directory), snapshot, source.suffix, args["text"], info.sha256, existing)
        return font, info.summary(), existing is None, info.point_budget
    # Bfont has documented support here for this intentionally conservative repertoire.
    if any(not (0x20 <= ord(c) <= 0x7E or 0xA1 <= ord(c) <= 0xFF or c in "’‘“”–—€")
           for c in args["text"]):
        _fail("GLYPH_MISSING", "Built-in font coverage is limited to the supported character repertoire.")
    return None, {"kind": "builtin", "name": "Bfont"}, False, 0


def create_text(args, context):
    bpy = mesh._bpy()
    _require_mode(bpy)
    name = args["name"]
    mesh._name_available(name)
    data = bpy.data.curves.new(name, "FONT")
    obj = font = None
    new_font = success = False
    try:
        font, font_info, new_font, point_budget = _font_for_text(bpy, args, context)
        if font is not None:
            data.font = font
        data.body = args["text"]
        data.size = args["size"]
        data.align_x = args["align_x"]
        data.align_y = "TOP_BASELINE" if args["align_y"] == "BASELINE" else args["align_y"]
        data.space_character = args["character_spacing"]
        data.space_word = args["word_spacing"]
        data.space_line = args["line_spacing"]
        data.shear = args["shear"]
        _style(data, args)
        obj = bpy.data.objects.new(name, data)
        obj["_bridge_font_point_budget"] = point_budget
        bpy.context.scene.collection.objects.link(obj)
        if "fit_width" in args:
            factor = _fit(bpy, [obj], args["fit_width"])
            if not .001 <= data.size * factor <= 10:
                _fail("GEOMETRY_REJECTED", "Fitted font size exceeds its range.")
            data.size *= factor
        obj.location = args["location"]
        bpy.context.view_layer.update()
        if args["result"] == "curve":
            obj[STATE] = True
            reply = dict(_summary(obj), font=font_info)
            success = True
            return reply
        obj.name = "_Bridge typography source"
        summary = _create_mesh(bpy, obj, name)
        return dict(summary, font=font_info, bounds_m=_bounds([bpy.context.scene.objects[name]]))
    finally:
        if obj is not None and (args["result"] == "mesh" or not success):
            bpy.data.objects.remove(obj, do_unlink=True)
        if data.users == 0:
            bpy.data.curves.remove(data)
        if new_font and not success:
            bpy.data.fonts.remove(font)



def _orientation(a, b, p):
    return (b.x - a.x) * (p.y - a.y) - (b.y - a.y) * (p.x - a.x)


def _segments_overlap(a, b, c, d):
    if (max(a.x, b.x) < min(c.x, d.x) or max(c.x, d.x) < min(a.x, b.x) or
            max(a.y, b.y) < min(c.y, d.y) or max(c.y, d.y) < min(a.y, b.y)):
        return False
    return (_orientation(a, b, c) * _orientation(a, b, d) <= 0 and
            _orientation(c, d, a) * _orientation(c, d, b) <= 0)


def _inside(point, ring):
    return sum((a.y > point.y) != (b.y > point.y) and
               point.x < (b.x - a.x) * (point.y - a.y) / (b.y - a.y) + a.x
               for a, b in zip(ring, ring[1:] + ring[:1])) % 2



def _flat_svg_ring(spline):
    points = list(spline.bezier_points)
    if len(points) < 3 or not spline.use_cyclic_u:
        _fail("SVG_UNSUPPORTED_ELEMENT", "Filled SVG contours must close and enclose area.")
    extent = max(max(p.co[i] for p in points) - min(p.co[i] for p in points) for i in (0, 1))
    tolerance = max(1e-10, extent * 1e-5)
    ring = [points[0].co.copy()]

    def flatten(a, b, c, d, depth):
        chord = d - a
        if chord.length > 0:
            along = [((p - a).dot(chord) / chord.length_squared) for p in (b, c)]
            # The entire control hull must stay near the chord, without reversing.
            if 0 <= along[0] <= along[1] <= 1 and all(
                (p - a - chord * t).length <= tolerance for p, t in zip((b, c), along)
            ):
                ring.append(d.copy())
                if len(ring) > _SVG_MAX_RING_POINTS:
                    _fail("SVG_TOO_COMPLEX", "Filled SVG exceeds the contour validation budget.")
                return
        if depth == _SVG_MAX_SUBDIVISIONS:
            _fail("SVG_UNSUPPORTED_ELEMENT", "Could not verify a simple SVG curve at the required tolerance.")
        ab, bc, cd = (a+b)/2, (b+c)/2, (c+d)/2
        abc, bcd = (ab+bc)/2, (bc+cd)/2
        midpoint = (abc+bcd)/2
        flatten(a, ab, abc, midpoint, depth+1)
        flatten(midpoint, bcd, cd, d, depth+1)

    for a, b in zip(points, points[1:] + points[:1]):
        if a.handle_right_type == b.handle_left_type == "VECTOR":
            ring.append(b.co.copy())
        else:
            flatten(a.co, a.handle_right, b.handle_left, b.co, 0)
    return ring[:-1], tolerance


def _separated_round_holes(splines):
    """Certify a rectangular frame and disjoint, radially ordered cubic loops."""
    if len(splines) < 2:
        return False
    frame = splines[0]
    corners = list(frame.bezier_points)
    if not frame.use_cyclic_u or len(corners) != 4 or any(
        p.handle_left_type != "VECTOR" or p.handle_right_type != "VECTOR" for p in corners
    ):
        return False
    xy = [(p.co.x, p.co.y) for p in corners]
    if len(set(xy)) != 4 or any(a != x and b != y for (a,b),(x,y) in zip(xy, xy[1:]+xy[:1])):
        return False
    xs, ys = zip(*xy)
    if len(set(xs)) != 2 or len(set(ys)) != 2:
        return False
    margin = max(1e-10, max(max(xs)-min(xs), max(ys)-min(ys))*1e-5)
    boxes = []
    for spline in splines[1:]:
        points = list(spline.bezier_points)
        if not spline.use_cyclic_u or len(points) not in (8, 10):
            return False
        controls = [v for p in points for v in (p.handle_left, p.co, p.handle_right)]
        left, right = min(v.x for v in controls), max(v.x for v in controls)
        low, high = min(v.y for v in controls), max(v.y for v in controls)
        if not (min(xs)+2*margin < left < right < max(xs)-2*margin and
                min(ys)+2*margin < low < high < max(ys)-2*margin):
            return False
        cx, cy = (left+right)/2, (low+high)/2
        radius = max(right-left, high-low)/2
        if radius <= 10*margin:
            return False
        # Each span's four controls must be angularly ordered within a
        # sector narrower than pi. Bernstein weights then give a strictly
        # monotone polar angle. One revolution excludes self intersections.
        turn = 0
        for p, q in zip(points, points[1:]+points[:1]):
            angles = []
            for v in (p.co, p.handle_right, q.handle_left, q.co):
                if math.hypot(v.x-cx, v.y-cy) < radius/2:
                    return False
                angles.append(math.atan2(v.y-cy, v.x-cx))
            steps = [math.remainder(b-a, math.tau) for a,b in zip(angles, angles[1:])]
            direction = math.copysign(1, turn or steps[0])
            if not all(.05 < direction*step < .5 for step in steps):
                return False
            turn += sum(steps)
        if not math.isclose(abs(turn), math.tau):
            return False
        # Cubics lie inside their control boxes. Bound the pair count even
        # for adversarial inputs with every box in one column.
        if len(boxes) >= 400:
            return False
        for x0,x1,y0,y1 in boxes:
            if not (right+2*margin < x0 or x1+2*margin < left or
                    high+2*margin < y0 or y1+2*margin < low):
                return False
        boxes.append((left,right,low,high))
    return True


def _check_svg_rings(splines):
    if _separated_round_holes(splines):
        return
    entries = []
    for index, spline in enumerate(splines):
        ring, tolerance = _flat_svg_ring(spline)
        area = sum(a.x * b.y - a.y * b.x for a, b in zip(ring, ring[1:] + ring[:1]))
        if abs(area) <= tolerance ** 2:
            _fail("SVG_UNSUPPORTED_ELEMENT", "Filled SVG contour has no reliable area.")
        for edge, (a, b) in enumerate(zip(ring, ring[1:] + ring[:1])):
            if (a - b).length <= tolerance:
                _fail("SVG_UNSUPPORTED_ELEMENT", "Filled SVG contour has coincident points.")
            entries.append((min(a.x,b.x)-tolerance, max(a.x,b.x)+tolerance, index, edge, len(ring), a, b, tolerance))
            if len(entries) > _SVG_MAX_SWEEP_EDGES:
                _fail("SVG_TOO_COMPLEX", "Filled SVG exceeds the contour validation budget.")
    active = []
    comparisons = 0
    for current in sorted(entries, key=lambda row: row[0]):
        left, _, contour, edge, count, a, b, tolerance = current
        active = [row for row in active if row[1] >= left]
        comparisons += len(active)
        if comparisons > _SVG_MAX_SWEEP_PAIRS:
            _fail("SVG_TOO_COMPLEX", "Filled SVG exceeds the intersection validation budget.")
        for _, _, other, prior, _, c, d, margin in active:
            if contour == other and abs(edge-prior) in {1, count-1}:
                continue
            if _segments_overlap(a,b,c,d):
                _fail("SVG_UNSUPPORTED_ELEMENT", "Filled SVG contours intersect or touch.")
            # Chord separation must exceed the combined cubic approximation error.
            def distance(p, u, v):
                direction = v-u
                t = max(0, min(1, (p-u).dot(direction) / direction.length_squared))
                return (p-u-direction*t).length
            if min(distance(a,c,d), distance(b,c,d), distance(c,a,b), distance(d,a,b)) <= tolerance + margin:
                _fail("SVG_UNSUPPORTED_ELEMENT", "Filled SVG contours approach too closely to verify.")
        active.append(current)




def _normalized_splines(source, rule):
    """For nonzero, preserve only winding transitions verified on simple linear rings."""
    splines = list(source.data.splines)
    if source.data.dimensions == "2D":
        _check_svg_rings(splines)
    if rule != "nonzero" or source.data.dimensions != "2D" or len(splines) == 1:
        return splines
    if sum(len(s.bezier_points) for s in splines) > 256 or any(
        not s.use_cyclic_u or any(p.handle_left_type != "VECTOR" or p.handle_right_type != "VECTOR"
                                 for p in s.bezier_points) for s in splines
    ):
        _fail("SVG_UNSUPPORTED_ELEMENT", "Compound nonzero SVG requires simple closed linear contours; use evenodd for compound Bezier paths.")
    rings = [[p.co.copy() for p in spline.bezier_points] for spline in splines]
    edges = [list(zip(ring, ring[1:] + ring[:1])) for ring in rings]
    signs = []
    for index, ring in enumerate(rings):
        segments = edges[index]
        area = sum(a.x * b.y - a.y * b.x for a, b in segments)
        if len(ring) < 3 or area == 0:
            _fail("SVG_UNSUPPORTED_ELEMENT", "Compound nonzero SVG has a degenerate contour.")
        signs.append(1 if area > 0 else -1)
        for i, (a, b) in enumerate(segments):
            if a == b or any(_segments_overlap(a, b, c, d) for j, (c, d) in enumerate(segments)
                             if i + 1 < j and not (i == 0 and j == len(segments) - 1)):
                _fail("SVG_UNSUPPORTED_ELEMENT", "Self-intersecting SVG contour is unsupported.")
            if any(_segments_overlap(a, b, c, d) for prior in edges[:index] for c, d in prior):
                _fail("SVG_UNSUPPORTED_ELEMENT", "Intersecting nonzero SVG contours are unsupported.")
    result = []
    for i, spline in enumerate(splines):
        outer = sum(signs[j] for j, ring in enumerate(rings) if i != j and _inside(rings[i][0], ring))
        if (outer == 0) != (outer + signs[i] == 0):
            result.append(spline)
    return result


def _guard_join(sources):
    filled = [_bounds([obj]) for obj in sources if obj.data.dimensions == "2D"]
    for i, (low, high) in enumerate(filled):
        for other_low, other_high in filled[:i]:
            if all(low[axis] < other_high[axis] and other_low[axis] < high[axis] for axis in (0, 1)):
                _fail("SVG_UNSUPPORTED_ELEMENT", "Overlapping filled shapes require separate objects.")

def _copy_splines(target, sources, factor, origin, rules):
    for obj in sources:
        matrix = obj.matrix_world
        for source in _normalized_splines(obj, rules[obj.name]):
            if source.type != "BEZIER":
                _fail("GEOMETRY_REJECTED", "Unexpected native SVG spline type.")
            spline = target.splines.new("BEZIER")
            spline.bezier_points.add(len(source.bezier_points) - 1)
            spline.use_cyclic_u = source.use_cyclic_u
            spline.resolution_u = target.resolution_u
            for point, original in zip(spline.bezier_points, source.bezier_points):
                point.handle_left_type = point.handle_right_type = "FREE"
                point.co = (matrix @ original.co) * factor + origin
                point.handle_left = (matrix @ original.handle_left) * factor + origin
                point.handle_right = (matrix @ original.handle_right) * factor + origin
                point.handle_left_type = original.handle_left_type
                point.handle_right_type = original.handle_right_type


def _svg_curve(bpy, name, sources, args, factor, origin, rules):
    data = bpy.data.curves.new(name, "CURVE")
    obj = None
    try:
        filled = {source.data.dimensions == "2D" for source in sources}
        if len(filled) != 1 or (False in filled and args["extrude"] > 0):
            _fail("GEOMETRY_REJECTED", "Import filled and unfilled paths separately; extrusion requires filled paths.")
        data.dimensions = "2D" if True in filled else "3D"
        data.fill_mode = "BOTH" if data.dimensions == "2D" else "FULL"
        _style(data, args)
        _copy_splines(data, sources, factor, origin, rules)
        obj = bpy.data.objects.new(name, data)
        bpy.context.scene.collection.objects.link(obj)
        obj.location = args["location"]
        obj[STATE] = True
        return obj
    except Exception:
        if obj is not None:
            bpy.data.objects.remove(obj, do_unlink=True)
        bpy.data.curves.remove(data)
        raise


def _remove_curve(bpy, obj):
    data = obj.data
    bpy.data.objects.remove(obj, do_unlink=True)
    if data.users == 0:
        bpy.data.curves.remove(data)


def import_svg(args, context):
    from mathutils import Vector

    bpy = mesh._bpy()
    _require_mode(bpy)
    if "svg_content" in args:
        snapshot = args["svg_content"].encode("utf-8")
    else:
        _, snapshot = SafeReadResolver(context.project_root).read(
            args["path"], directory="svg", suffixes={".svg"}, max_bytes=MAX_BYTES)
    prefix = "BridgeSVG" + uuid4().hex[:16] + "-"
    safe = preflight(snapshot, units=args.get("units"), dpi=args["dpi"], shape_prefix=prefix)
    name = args["name"]
    mesh._name_available(name)
    tracked = {kind: {x.as_pointer() for x in getattr(bpy.data, kind)}
               for kind in ("objects", "curves", "materials", "collections")}
    scratch = bpy.data.scenes.new("_Bridge SVG import")
    sources = []
    output = []
    success = False
    try:
        with TemporaryDirectory(prefix="bridge-svg-", dir=context.temp_dir) as directory:
            filename = Path(directory) / "geometry.svg"
            filename.write_bytes(safe.xml)
            with bpy.context.temp_override(scene=scratch, view_layer=scratch.view_layers[0]):
                bpy.context.view_layer.update()
                try:
                    result = bpy.ops.import_curve.svg(filepath=str(filename))
                except (AttributeError, RuntimeError):
                    _fail("SVG_PARSE_ERROR", "The native SVG importer could not read the sanitized document.")
                if "FINISHED" not in result:
                    _fail("SVG_PARSE_ERROR", "The native SVG importer rejected the sanitized document.")
                bpy.context.view_layer.update()
                imported = list(scratch.objects)
                sources = [scratch.objects.get(f"{prefix}{i}") for i in range(1, safe.paths + 1)]
        if len(imported) != safe.paths or any(obj is None or obj.type != "CURVE" for obj in sources):
            _fail("SVG_EMPTY", "Native import did not produce every validated SVG shape.")
        if sum(_estimated_points(obj) for obj in sources) > MAX_SEGMENTS * 2:
            _fail("SVG_TOO_COMPLEX", "Native SVG spline count exceeds its limit.")
        if any(not obj.data.splines for obj in sources):
            _fail("SVG_EMPTY", "Native import produced an empty SVG shape.")
        if safe.segments > MAX_SEGMENTS and (
            len(sources) != 1 or sources[0].data.dimensions != "2D" or
            not _separated_round_holes(list(sources[0].data.splines))
        ):
            _fail("SVG_TOO_COMPLEX", "Extended arc budget requires separated round openings.")
        low, high = _bounds(sources)
        rules = {obj.name: rule for obj, rule in zip(sources, safe.shape_rules)}
        factor = safe.geometry_scale
        origin = Vector((*safe.origin_m, 0))
        if "target_width" in args:
            if high[0] <= low[0]:
                _fail("GEOMETRY_REJECTED", "Cannot fit SVG geometry of zero width.")
            factor = args["target_width"] / (high[0] - low[0])
            origin *= factor / safe.geometry_scale
        if not math.isfinite(factor) or any(abs(x) * factor + origin.length > 1e6 for corner in (low, high) for x in corner):
            _fail("SVG_TOO_COMPLEX", "Scaled SVG geometry is outside the permitted range.")
        if args["join"]:
            _guard_join(sources)
        groups = [sources] if args["join"] else [[source] for source in sources]
        names = [name] if len(groups) == 1 else [f"{name} {i + 1}" for i in range(len(groups))]
        for new_name in names:
            mesh._name_available(new_name)
        summaries = []
        for new_name, group in zip(names, groups):
            obj = _svg_curve(bpy, new_name, group, args, factor, origin, rules)
            output.append(obj)
            bpy.context.view_layer.update()
            if args["mode"] == "mesh":
                obj.name = "_Bridge SVG source"
                summaries.append(_create_mesh(bpy, obj, new_name))
                output.pop()
                output.append(bpy.context.scene.objects[new_name])
                _remove_curve(bpy, obj)
            else:
                summaries.append(_summary(obj))
        bpy.context.view_layer.update()
        summary = {"source": "inline" if "svg_content" in args else "file",
                   "source_sha256": hashlib.sha256(snapshot).hexdigest(), "paths": safe.paths,
                   "objects": summaries, "source_unit": safe.source_unit, "scale_applied": factor,
                   "bounds_m": _bounds(output), "segments": safe.segments, "warnings": ["svg_fill_color_not_imported"]}
        success = True
        return summary
    finally:
        keep = {obj.as_pointer() for obj in output} if success else set()
        for obj in list(bpy.data.objects):
            if obj.as_pointer() not in tracked["objects"] | keep:
                data = obj.data if obj.type == "MESH" else None
                bpy.data.objects.remove(obj, do_unlink=True)
                if data is not None and data.users == 0:
                    bpy.data.meshes.remove(data)
        bpy.data.scenes.remove(scratch)
        for kind in ("collections", "curves", "materials"):
            blocks = getattr(bpy.data, kind)
            for block in list(blocks):
                if block.as_pointer() not in tracked[kind] and block.users == 0:
                    blocks.remove(block)


def convert(args):
    bpy = mesh._bpy()
    _require_mode(bpy)
    source = bpy.context.scene.objects.get(args["name"])
    if source is None or not source.get(STATE):
        return None
    if (source.type not in {"FONT", "CURVE"} or source.modifiers or source.data.shape_keys or
            source.data.bevel_object or source.data.taper_object or source.data.bevel_mode != "ROUND"):
        _fail("GEOMETRY_REJECTED", "Unsupported modifiers or profiles on typography source.")
    if source.type == "CURVE" and any(s.type != "BEZIER" for s in source.data.splines):
        _fail("GEOMETRY_REJECTED", "Typography conversion requires supported splines.")
    if _revision(source) != args["expected_revision"]:
        _fail("REVISION_CONFLICT", "Typography source revision changed.")
    mesh._name_available(args["new_name"])
    return _create_mesh(bpy, source, args["new_name"])
