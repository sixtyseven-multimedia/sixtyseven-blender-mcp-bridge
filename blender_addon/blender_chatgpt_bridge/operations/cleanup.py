"""Journaled topology cleanup and detached component separation."""
from collections import deque
from math import radians
from time import monotonic

from ..mesh_transaction import build_mesh_variant
from ..protocol import BridgeError
from ..revision import mesh_revision, object_revision, tag_revision
from ..selection import resolve_selection
from .construct import WorkingObject, _DOMAINS, _indices, _size, _with_geometry
from . import mesh

_LIMIT = 400_000
_DOM_CONTEXT = {"vertices": "VERTS", "edges": "EDGES", "faces": "FACES"}


def _error(message, code="GEOMETRY_REJECTED", **details):
    raise BridgeError(code, message, status=409, details=details or None)


def _components(bm):
    remaining = set(bm.verts)
    for seed in bm.verts:
        if seed not in remaining:
            continue
        remaining.remove(seed)
        group, pending = {seed}, deque([seed])
        while pending:
            vertex = pending.popleft()
            for edge in vertex.link_edges:
                neighbor = edge.other_vert(vertex)
                if neighbor in remaining:
                    group.add(neighbor)
                    remaining.remove(neighbor)
                    pending.append(neighbor)
        yield group


def _separate(bmesh, bm, step, verts, chunks):
    bm.verts.index_update()
    groups = []
    rest = set()
    selected = set(verts)
    for group in _components(bm):
        portion = group & selected
        if not portion:
            rest.update(group)
            continue
        if portion != group:
            _error("Separation requires complete connected components to preserve boundary data.")
        if step["type"] == "separate_loose":
            groups.append(group)
        elif not groups:
            groups.append(group)
        else:
            groups[0].update(group)
        if len(groups) > 16:
            _error("Too many separated components.", "BUDGET_EXCEEDED")
    if not groups:
        _error("The selection contains no complete component.")
    if not rest:
        rest = groups.pop(0)
    if not groups:
        _error("Separation requires at least two retained components.")
    if len(chunks) + len(groups) > 15:
        _error("Too many mesh variants in this call.", "BUDGET_EXCEEDED")
    for group in groups:
        keep = {vert.index for vert in group}
        part = bm.copy()
        try:
            part.verts.index_update()
            bmesh.ops.delete(part, geom=[vert for vert in part.verts if vert.index not in keep], context="VERTS")
            part.normal_update()
            chunks.append(part)
        except Exception:
            part.free()
            raise
    bmesh.ops.delete(bm, geom=[vert for vert in bm.verts if vert not in rest], context="VERTS")


def _cleanup(bmesh, bm, obj, step, selected, chunks):
    from mathutils import Vector

    kind = step["type"]
    domain = step["selection"]["domain"]
    verts, edges, faces = _with_geometry(selected)
    if kind == "delete":
        bmesh.ops.delete(bm, geom=selected, context=_DOM_CONTEXT[domain])
    elif kind == "dissolve":
        operators = {"vertices": bmesh.ops.dissolve_verts, "edges": bmesh.ops.dissolve_edges,
                     "faces": bmesh.ops.dissolve_faces}
        operators[domain](bm, **{_DOMAINS[domain][0]: selected})
    elif kind == "merge_by_distance":
        bmesh.ops.remove_doubles(bm, verts=verts, dist=step["distance"])
    elif kind == "merge_to":
        if len(verts) < 2:
            _error("Merge to a point requires at least two vertices.")
        bmesh.ops.pointmerge(bm, verts=verts, merge_co=Vector(step["point"]))
    elif kind == "split":
        bmesh.ops.split(bm, geom=selected, use_only_faces=domain == "faces")
    elif kind in {"separate", "separate_loose"}:
        _separate(bmesh, bm, step, verts, chunks)
    elif kind == "triangulate":
        bmesh.ops.triangulate(bm, faces=faces, quad_method=step["quad_method"].upper(),
                              ngon_method=step["ngon_method"].upper())
    elif kind == "join_triangles":
        angle = radians(step["angle"])
        bmesh.ops.join_triangles(bm, faces=faces, angle_face_threshold=angle,
                                 angle_shape_threshold=angle, cmp_uvs=True, cmp_materials=True)
    elif kind == "recalculate_normals":
        bmesh.ops.recalc_face_normals(bm, faces=faces)
    elif kind == "flip_normals":
        bmesh.ops.reverse_faces(bm, faces=faces)
    elif kind == "shade":
        for face in faces:
            face.smooth = step["smooth"]
    elif kind == "mark":
        for edge in edges:
            if "sharp" in step:
                edge.smooth = not step["sharp"]
            if "seam" in step:
                edge.seam = step["seam"]
    elif kind == "assign_material_slot":
        if step["slot_index"] >= len(obj.material_slots):
            _error("Material slot is out of range.", "VALIDATION_ERROR")
        for face in faces:
            face.material_index = step["slot_index"]
    elif kind == "remove_degenerate":
        bmesh.ops.dissolve_degenerate(bm, edges=edges, dist=step["distance"])
    else:
        wires = [edge for edge in edges if edge.is_wire]
        if wires:
            bmesh.ops.delete(bm, geom=wires, context="EDGES")
        loose = [vert for vert in verts if vert.is_valid and not vert.link_edges]
        if loose:
            bmesh.ops.delete(bm, geom=loose, context="VERTS")


def mesh_cleanup(args, _context):
    import bmesh

    bpy = mesh._bpy()
    source = mesh._source(args["name"])
    bpy.context.view_layer.update()
    world = any(step["selection"]["space"] == "world" for step in args["steps"])
    criteria = [criterion for step in args["steps"] for criterion in step["selection"]["criteria"]]
    reads_tags = any(c["by"] == "tag" or c.get("of", {}).get("by") == "tag" for c in criteria)
    if (world and "expected_object_revision" not in args) or (reads_tags and "expected_tag_revision" not in args):
        _error("Selection requires an object or tag revision.", "VALIDATION_ERROR")
    if "expected_tag_revision" in args and tag_revision(source.data) != args["expected_tag_revision"]:
        _error("The tag revision changed.", "REVISION_CONFLICT")
    object_revision(source)
    parts, reports, separated = [], [], []
    deadline = monotonic() + 9

    def change(data):
        if sum(map(len, (data.vertices, data.edges, data.polygons, data.loops))) > _LIMIT:
            _error("Source exceeds cleanup topology budget.", "BUDGET_EXCEEDED")
        bm = bmesh.new()
        try:
            bm.from_mesh(data)
            working = WorkingObject(source, data)
            for i, step in enumerate(args["steps"]):
                try:
                    selection = step["selection"]
                    seq = getattr(bm, _DOMAINS[selection["domain"]][0])
                    _indices(bm, {})
                    selected = resolve_selection(working, selection, limit=len(seq))
                    if i == 0 and args.get("expected_selection_digest", selected["digest"]) != selected["digest"]:
                        _error("The selected set changed.", "REVISION_CONFLICT")
                    chosen = [seq[index] for index in selected["indices"]]
                    if monotonic() >= deadline or (step["type"] in {"triangulate", "split"} and
                        _size(bm) + 32 * len(chosen) > _LIMIT):
                        _error("Cleanup exceeds its transaction budget.", "BUDGET_EXCEEDED")
                    _cleanup(bmesh, bm, source, step, chosen, parts)
                    if monotonic() >= deadline or _size(bm) + sum(_size(part) for part in parts) > _LIMIT:
                        _error("Cleanup exceeds its transaction budget.", "BUDGET_EXCEEDED")
                    bm.normal_update()
                    bm.to_mesh(data)
                    data.update()
                    reports.append({"step_id": step["step_id"], "selected": len(chosen)})
                except BridgeError as error:
                    error.details = {**(error.details or {}), "failed_step": i, "step_id": step["step_id"], "reason": error.code}
                    raise
        finally:
            bm.free()

    def validate(data):
        mesh._check_geometry(data)
        if source.data.has_custom_normals and not data.has_custom_normals:
            _error("Cleanup would discard custom normal data.")

    def publish_parts(result, journal):
        for i, part in enumerate(parts, 1):
            suffix = f" Part {i:02d}"
            stem = result.name.encode()[:63-len(suffix)].decode(errors="ignore")
            name = stem + suffix
            mesh._name_available(name)
            data = source.data.copy()
            journal.rollback_with(data.name, lambda data=data: bpy.data.meshes.remove(data))
            part.to_mesh(data)
            validate(data)
            target = source.copy()
            journal.rollback_with(target.name, lambda target=target: bpy.data.objects.remove(target, do_unlink=True))
            target.name = name
            target.data = data
            for collection in source.users_collection:
                collection.objects.link(target)
            journal.note_change("created", target.name)
            separated.append({"name": target.name, "mesh_revision": mesh_revision(data)})

    try:
        result, revision, changes = build_mesh_variant(
            bpy, source, args["expected_mesh_revision"], change, validate,
            new_name=args.get("new_name"), retire_source=args["retire_source"],
            expected_object_revision=args.get("expected_object_revision"), publish_related=publish_parts)
    finally:
        for part in parts:
            part.free()
    return {"name": result.name, "mesh_revision": revision, "object_revision": object_revision(result),
            "changes": changes, "steps": reports, "separated": separated}
