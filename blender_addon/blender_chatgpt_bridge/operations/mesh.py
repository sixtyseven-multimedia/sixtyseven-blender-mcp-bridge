"""Experimental mesh operations, using Blender Data API and detached BMesh.

Indices refer to the base mesh in local coordinates, not evaluated modifiers.
All writes create a new object; source objects and meshes are never modified.
"""
from __future__ import annotations
import hashlib
import json
import math
from ..protocol import BridgeError
from ..revision import mesh_revision
from ..mesh_validation import MAX_VERTICES, MAX_EDGES, MAX_FACES, MAX_CORNERS


def _fail(message, status=400):
    raise BridgeError("VALIDATION_ERROR", message, status=status)


def _bpy():
    import bpy
    return bpy


def _source(name):
    bpy = _bpy()
    obj = bpy.context.scene.objects.get(name)
    if obj is None:
        raise BridgeError("OBJECT_NOT_FOUND", f"Object not in active scene: {name}", status=409)
    if obj.type != "MESH":
        raise BridgeError("INVALID_OBJECT_TYPE", "Expected mesh object.", status=409)
    if bpy.context.mode != "OBJECT" or obj.mode != "OBJECT":
        _fail("Mesh operations require Object Mode.", 409)
    return obj


def _name_available(name):
    if _bpy().data.objects.get(name) is not None:
        raise BridgeError("OBJECT_NAME_CONFLICT", f"Object already exists: {name}", status=409)
    # Blender ID names have a byte limit; avoid silently truncated names.
    if len(name.encode('utf-8')) > 63:
        _fail("New object name must be at most 63 UTF-8 bytes.")


def _bounds(mesh):
    if (len(mesh.vertices) > MAX_VERTICES or len(mesh.edges) > MAX_EDGES or
        len(mesh.polygons) > MAX_FACES or len(mesh.loops) > MAX_CORNERS):
        _fail("Mesh exceeds experimental resource bounds.")


def _np():
    import numpy
    return numpy


def _get(sequence, prop, dtype, width=1):
    np = _np()
    out = np.empty(len(sequence) * width, dtype=dtype)
    if len(out):
        sequence.foreach_get(prop, out)
    return out


class _Rows:
    """Read-only row view over flat numpy data; converts only the requested rows to Python lists."""
    def __init__(self, flat, starts, ends=None, width=None):
        self.flat, self.starts, self.ends, self.width = flat, starts, ends, width

    def __len__(self):
        return len(self.starts)

    def __getitem__(self, index):
        if self.width is not None:
            row = self.flat[index * self.width:(index + 1) * self.width]
        else:
            row = self.flat[self.starts[index]:self.ends[index]]
        return row.tolist()


def _snapshot(mesh):
    """Return (revision, vertices, edges, faces, smooth) without per-element Python work.

    Revision is a SHA-256 over the raw little-endian arrays (base_mesh_local_v2)."""
    _bounds(mesh)
    np = _np()
    co = _get(mesh.vertices, "co", "float32", 3)
    if co.size and (not np.isfinite(co).all() or float(np.abs(co).max()) > 1_000_000):
        _fail("Mesh coordinates outside allowed range.")
    edges = _get(mesh.edges, "vertices", "int32", 2)
    totals = _get(mesh.polygons, "loop_total", "int32")
    loops = _get(mesh.loops, "vertex_index", "int32")
    smooth = _get(mesh.polygons, "use_smooth", "bool")
    digest = hashlib.sha256(b"base_mesh_local_v2")
    for label, array in (("v", co), ("e", edges), ("t", totals), ("l", loops), ("s", smooth)):
        digest.update(label.encode() + len(array).to_bytes(8, "big") + array.tobytes())
    ends = np.cumsum(totals, dtype=np.int64)
    starts = ends - totals
    return (digest.hexdigest(), _Rows(co, range(len(co) // 3), width=3), _Rows(edges, range(len(edges) // 2), width=2),
            _Rows(loops, starts, ends), smooth)


def _summary(obj):
    revision, vertices, edges, faces, smooth = _snapshot(obj.data)
    return {"name": obj.name, "revision": revision, "revision_kind": "base_mesh_local_v2", "coordinate_space": "object_local", "geometry": "base_mesh",
            "counts": {"vertices": len(vertices), "edges": len(edges), "faces": len(faces)},
            "smooth_faces": int(smooth.sum()), "modifier_count": len(obj.modifiers)}


def get_mesh(args, _context):
    obj = _source(args["name"])
    rev, verts, edges, faces, smooth = _snapshot(obj.data)
    domain = args["domain"]
    values = {"vertices": verts, "edges": edges, "faces": faces}[domain]
    offset = args["offset"]
    if offset > len(values): _fail("Offset exceeds element count.")
    end = min(offset + args["limit"], len(values))
    result = _summary(obj)
    result['mesh_revision'] = mesh_revision(obj.data)
    result.update(domain=domain, offset=offset, next_offset=end if end < len(values) else None,
                  elements=[{"index": i, "value": values[i], **({"smooth": bool(smooth[i])} if domain == "faces" else {})} for i in range(offset,end)])
    return result


def _check_geometry(mesh):
    _bounds(mesh)
    # validate() may repair an invalid mesh. Never publish a silently repaired result.
    if mesh.validate(verbose=False, clean_customdata=False):
        _fail("Blender detected invalid topology; result discarded.")
    mesh.update()
    if not len(mesh.vertices): _fail("Resulting mesh is empty.")
    np = _np()
    areas = _get(mesh.polygons, "area", "float32")
    if areas.size and not (np.isfinite(areas).all() and float(areas.min()) > 1e-12):
        _fail("Degenerate face; result discarded.")
    co = _get(mesh.vertices, "co", "float32", 3).reshape(-1, 3).astype("float64")
    ev = _get(mesh.edges, "vertices", "int32", 2).reshape(-1, 2)
    if len(ev) and float(np.linalg.norm(co[ev[:, 0]] - co[ev[:, 1]], axis=1).min()) <= 1e-9:
        _fail("Zero-length edge; result discarded.")
    _snapshot(mesh)


def _publish(mesh, name, source=None, location=None):
    bpy = _bpy()
    obj = None
    try:
        # Mesh-only variant: preserve source world transform and mesh materials;
        # do not copy animation, constraints, parent, or modifiers.
        obj = bpy.data.objects.new(name, mesh)
        if obj.name != name: _fail("Blender changed requested object name.")
        bpy.context.scene.collection.objects.link(obj)
        if source is not None:
            obj.matrix_world = source.matrix_world.copy()
            # Preserve object-level material overrides in addition to mesh materials.
            for i, slot in enumerate(source.material_slots):
                if slot.link == 'OBJECT' and i < len(obj.material_slots):
                    obj.material_slots[i].link = 'OBJECT'
                    obj.material_slots[i].material = slot.material
        else:
            obj.location = location
        return _summary(obj)
    except Exception:
        if obj is not None:
            bpy.data.objects.remove(obj, do_unlink=True)
        raise


def create_mesh(args, _context):
    bpy = _bpy()
    if bpy.context.mode != 'OBJECT': _fail("Mesh operations require Object Mode.", 409)
    name = args['name']; _name_available(name)
    mesh = bpy.data.meshes.new(name + "Mesh")
    try:
        mesh.from_pydata(args['vertices'], args['edges'], args['faces'])
        _set_smooth(mesh, args['shading'] == 'smooth')
        _check_geometry(mesh)
        return _publish(mesh, name, location=args['location'])
    except Exception:
        if mesh.users == 0: bpy.data.meshes.remove(mesh)
        raise


def _set_smooth(mesh, smooth):
    np = _np()
    if len(mesh.polygons):
        mesh.polygons.foreach_set("use_smooth", np.full(len(mesh.polygons), smooth, dtype="bool"))


def _copy_source(args):
    source = _source(args['name']); _name_available(args['new_name'])
    if _snapshot(source.data)[0] != args['expected_revision']:
        _fail("Stale mesh revision; read source again.", 409)
    if source.data.shape_keys is not None:
        _fail("Shape keys are not supported for experimental mesh variants.", 409)
    if len(source.vertex_groups):
        _fail("Vertex groups are not supported for experimental mesh variants.", 409)
    mesh = source.data.copy()
    mesh.use_fake_user = False
    return source, mesh


def set_shading(args, _context):
    bpy = _bpy(); source, mesh = _copy_source(args)
    try:
        _set_smooth(mesh, args['mode'] == 'smooth')
        _check_geometry(mesh)
        return _publish(mesh, args['new_name'], source)
    except Exception:
        if mesh.users == 0: bpy.data.meshes.remove(mesh)
        raise


def _select(seq, selection):
    seq.ensure_lookup_table()
    seq.index_update()
    if selection['mode'] == 'all': result = list(seq)
    else:
        if any(i >= len(seq) for i in selection['indices']): _fail("Selection index out of range.")
        result = [seq[i] for i in selection['indices']]
    if not result: _fail("Selection is empty.")
    return result


def _verify_bmesh_order(bm, mesh):
    # Fail closed if BMesh changes the indexing used by the read contract: round-trip through a scratch mesh
    # and compare the flat arrays (vectorised; a per-element Python walk is the bottleneck at 100k+ elements).
    bpy = _bpy(); np = _np()
    for seq in (bm.verts, bm.edges, bm.faces):
        seq.ensure_lookup_table(); seq.index_update()
    if (len(bm.verts), len(bm.edges), len(bm.faces)) != (len(mesh.vertices), len(mesh.edges), len(mesh.polygons)):
        _fail("BMesh indexing does not match the read snapshot.")
    scratch = bpy.data.meshes.new("Bridge Order Check")
    try:
        bm.to_mesh(scratch)
        same = (np.array_equal(_get(scratch.vertices, "co", "float32", 3), _get(mesh.vertices, "co", "float32", 3))
                and np.array_equal(np.sort(_get(scratch.edges, "vertices", "int32", 2).reshape(-1, 2), axis=1),
                                   np.sort(_get(mesh.edges, "vertices", "int32", 2).reshape(-1, 2), axis=1))
                and np.array_equal(_get(scratch.polygons, "loop_total", "int32"), _get(mesh.polygons, "loop_total", "int32"))
                and np.array_equal(_get(scratch.loops, "vertex_index", "int32"), _get(mesh.loops, "vertex_index", "int32")))
    finally:
        bpy.data.meshes.remove(scratch)
    if not same:
        _fail("BMesh indexing does not match the read snapshot.")


# Input budgets for topology-changing operations, sized from measured cost on one thread
# (bevel/inset/extrude/bisect scale about linearly; subdivision grows output quadratically in cuts).
TOPOLOGY_LIMITS = {"bevel": 1_500_000, "inset": 1_500_000, "extrude": 1_500_000, "bisect": 2_097_152, "subdivide": 500_000}


def _topology_budget(op, bm, args):
    limit = TOPOLOGY_LIMITS.get(op)
    if limit is None:
        return
    if len(bm.verts) > limit or len(bm.faces) > limit or len(bm.edges) > 3 * limit:
        _fail(f"{op} input exceeds the topology budget ({limit} vertices or faces, {3 * limit} edges).")
    if op == 'subdivide' and len(bm.faces) * (args['cuts'] + 1) ** 2 > MAX_FACES:
        _fail("Subdivision result would exceed the face bound.")


def edit_mesh(args, _context):
    import bmesh
    from mathutils import Vector
    bpy = _bpy(); source, mesh = _copy_source(args)
    bm = None
    try:
        bm = bmesh.new(); bm.from_mesh(mesh)
        _verify_bmesh_order(bm, mesh)
        op = args['operation']
        # Bound potentially expensive topology operations before allocation.
        _topology_budget(op, bm, args)
        if op == 'translate':
            bmesh.ops.translate(bm, verts=_select(bm.verts,args['selection']), vec=Vector(args['delta']))
        elif op == 'bevel':
            edges = _select(bm.edges,args['selection'])
            if any(not e.is_manifold for e in edges): _fail("Bevel requires manifold selected edges in this PoC.")
            out = bmesh.ops.bevel(bm, geom=edges, offset=args['offset'], segments=args['segments'], affect='EDGES', clamp_overlap=True)
            if not out.get('faces'): _fail("Bevel produced no faces.")
        elif op == 'subdivide':
            edges = _select(bm.edges,args['selection'])
            old = len(bm.verts)
            bmesh.ops.subdivide_edges(bm, edges=edges, cuts=args['cuts'], use_grid_fill=True)
            if len(bm.verts) <= old: _fail("Subdivision produced no new vertices.")
        elif op == 'extrude':
            faces = _select(bm.faces,args['selection'])
            out = bmesh.ops.extrude_face_region(bm, geom=faces)
            verts = [v for v in out['geom'] if isinstance(v,bmesh.types.BMVert)]
            if not verts: _fail("Extrusion produced no vertices.")
            bmesh.ops.translate(bm, verts=verts, vec=Vector(args['delta']))
        elif op == 'inset':
            faces = _select(bm.faces,args['selection'])
            old = len(bm.verts)
            bmesh.ops.inset_region(bm, faces=faces, thickness=args['thickness'], use_even_offset=True)
            if len(bm.verts) <= old: _fail("Inset produced no new vertices.")
        elif op == 'smooth':
            verts = _select(bm.verts,args['selection'])
            for _ in range(args['iterations']):
                bmesh.ops.smooth_vert(bm, verts=verts, factor=args['factor'], use_axis_x=True, use_axis_y=True, use_axis_z=True)
        elif op == 'recalculate_normals':
            if not bm.faces: _fail("Mesh has no faces.")
            bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        elif op == 'bisect':
            old = len(bm.verts)
            bmesh.ops.bisect_plane(bm, geom=list(bm.verts)+list(bm.edges)+list(bm.faces), dist=1e-6,
                                  plane_co=Vector(args['plane_point']), plane_no=Vector(args['plane_normal']).normalized())
            if len(bm.verts) <= old: _fail("Bisect produced no new vertices.")
        else: _fail("Unknown mesh operation.")
        if len(bm.verts)>MAX_VERTICES or len(bm.edges)>MAX_EDGES or len(bm.faces)>MAX_FACES or sum(len(f.verts) for f in bm.faces)>MAX_CORNERS:
            _fail("Operation exceeded experimental geometry bounds.")
        bm.normal_update(); bm.to_mesh(mesh)
        _check_geometry(mesh)
        result = _publish(mesh, args['new_name'], source)
        result.update(source_name=source.name, source_revision=args['expected_revision'], operation=op,
                      geometry_changed=result['revision'] != args['expected_revision'])
        return result
    except Exception:
        if mesh.users == 0: bpy.data.meshes.remove(mesh)
        raise
    finally:
        if bm is not None: bm.free()
