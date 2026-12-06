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


def _snapshot(mesh):
    _bounds(mesh)
    vertices = [[float(c) for c in v.co] for v in mesh.vertices]
    if any(not math.isfinite(c) or abs(c) > 1_000_000 for v in vertices for c in v):
        _fail("Mesh coordinates outside allowed range.")
    edges = [list(e.vertices) for e in mesh.edges]
    faces = [list(p.vertices) for p in mesh.polygons]
    smooth = [bool(p.use_smooth) for p in mesh.polygons]
    revision = hashlib.sha256(json.dumps([vertices, edges, faces, smooth], separators=(',', ':'), allow_nan=False).encode()).hexdigest()
    return revision, vertices, edges, faces, smooth


def _summary(obj):
    revision, vertices, edges, faces, smooth = _snapshot(obj.data)
    return {"name": obj.name, "revision": revision, "revision_kind": "base_mesh_local_v1", "coordinate_space": "object_local", "geometry": "base_mesh",
            "counts": {"vertices": len(vertices), "edges": len(edges), "faces": len(faces)},
            "smooth_faces": sum(smooth), "modifier_count": len(obj.modifiers)}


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
                  elements=[{"index": i, "value": values[i], **({"smooth": smooth[i]} if domain == "faces" else {})} for i in range(offset,end)])
    return result


def _check_geometry(mesh):
    _bounds(mesh)
    # validate() may repair an invalid mesh. Never publish a silently repaired result.
    if mesh.validate(verbose=False, clean_customdata=False):
        _fail("Blender detected invalid topology; result discarded.")
    mesh.update()
    if not len(mesh.vertices): _fail("Resulting mesh is empty.")
    for p in mesh.polygons:
        if not math.isfinite(p.area) or p.area <= 1e-12:
            _fail("Degenerate face; result discarded.")
    for e in mesh.edges:
        a,b = e.vertices
        if (mesh.vertices[a].co - mesh.vertices[b].co).length <= 1e-9:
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
        for p in mesh.polygons: p.use_smooth = args['shading'] == 'smooth'
        _check_geometry(mesh)
        return _publish(mesh, name, location=args['location'])
    except Exception:
        if mesh.users == 0: bpy.data.meshes.remove(mesh)
        raise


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
        for p in mesh.polygons: p.use_smooth = args['mode'] == 'smooth'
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
    # Fail closed if BMesh changes the indexing used by the read contract.
    for seq in (bm.verts, bm.edges, bm.faces):
        seq.ensure_lookup_table(); seq.index_update()
    if (len(bm.verts), len(bm.edges), len(bm.faces)) != (len(mesh.vertices), len(mesh.edges), len(mesh.polygons)):
        _fail("BMesh indexing does not match the read snapshot.")
    if (any(tuple(v.co) != tuple(mesh.vertices[i].co) for i,v in enumerate(bm.verts)) or
        any(sorted(v.index for v in e.verts) != sorted(mesh.edges[i].vertices) for i,e in enumerate(bm.edges)) or
        any(sorted(v.index for v in f.verts) != sorted(mesh.polygons[i].vertices) for i,f in enumerate(bm.faces))):
        _fail("BMesh indexing does not match the read snapshot.")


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
        if op in {'bevel','subdivide','extrude','inset','bisect'} and (len(bm.verts)>2048 or len(bm.edges)>4096 or len(bm.faces)>2048):
            _fail("Topology operation input exceeds conservative experimental limit (2048 vertices/faces, 4096 edges).")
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
