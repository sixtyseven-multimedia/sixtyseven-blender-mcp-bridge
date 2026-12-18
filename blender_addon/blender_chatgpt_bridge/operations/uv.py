"""Manage base-mesh UV layers with revision-bound, journaled writes."""
import math

from ..revision import mesh_revision, tag_revision
from ..transaction import Journal
from ..uv_context import write_operator
from .graph_edit_ops import fail
from .material_slots import face_selection, lookup

MAX_LOOPS = 500_000


def revisions(obj):
    mesh = obj.data
    return {"object_name": obj.name, "mesh_revision": mesh_revision(mesh), "tag_revision": tag_revision(mesh),
            "layers": [{"name": layer.name, "active": layer.active, "render_active": layer.active_render}
                       for layer in mesh.uv_layers]}


def layer_for(mesh, name):
    layer = mesh.uv_layers.get(name) if name is not None else mesh.uv_layers.active
    if layer is None:
        fail("VALIDATION_ERROR", "Select an existing UV layer.")
    return layer


def snapshot(mesh, geometry):
    import numpy as np

    stored = []
    for layer in mesh.uv_layers:
        flags = {}
        for prefix in (".vs.", ".es.", ".pn."):
            attribute = mesh.attributes.get(prefix + layer.name)
            if attribute is not None:
                values = np.empty(len(mesh.loops), dtype=np.bool_)
                attribute.data.foreach_get("value", values)
                flags[prefix] = values
        stored.append((layer.name, layer.active, layer.active_render,
                       geometry.read_uv(layer, len(mesh.loops)), flags))
    seams = np.empty(len(mesh.edges), dtype=np.bool_)
    mesh.edges.foreach_get("use_seam", seams)
    return stored, seams


def restore(mesh, previous, geometry):
    stored, seams = previous
    for layer in list(mesh.uv_layers):
        mesh.uv_layers.remove(layer)
    for name, _, _, values, flags in stored:
        layer = mesh.uv_layers.new(name=name, do_init=False)
        geometry.write_uv(layer, values)
        for key, data in flags.items():
            attribute = mesh.attributes.get(key + name)
            if attribute is None:
                attribute = mesh.attributes.new(key + name, "BOOLEAN", "CORNER")
            attribute.data.foreach_set("value", data)
    for name, active, rendered, _, _ in stored:
        layer = mesh.uv_layers[name]
        if active:
            layer.active = True
        if rendered:
            layer.active_render = True
    mesh.edges.foreach_set("use_seam", seams)
    mesh.update()


def seams(mesh, faces, args):
    threshold = args.get("angle_limit")
    explicit = args.get("edge_indices")
    if explicit is not None:
        edges = set(explicit)
        if any(index >= len(mesh.edges) for index in edges):
            fail("VALIDATION_ERROR", "Seam edge index is out of range.")
    else:
        adjacent = {}
        for face in mesh.polygons:
            for loop in face.loop_indices:
                adjacent.setdefault(mesh.loops[loop].edge_index, []).append(face.index)
        subset = set(faces)
        if threshold is None:
            edges = {index for index, incident in adjacent.items() if len(set(incident) & subset) == 1}
        else:
            angle = math.radians(threshold)
            edges = {index for index, incident in adjacent.items() if len(incident) == 2
                     and all(face in subset for face in incident)
                     and mesh.polygons[incident[0]].normal.angle(mesh.polygons[incident[1]].normal, 0) >= angle}
    if not edges:
        fail("SELECTION_EMPTY", "No edges matched the seam selection.")
    for index in edges:
        mesh.edges[index].use_seam = args.get("seam", True)


def edit_uv(bpy, obj, faces, args, geometry):
    action = args["action"]
    mesh = obj.data
    layers = mesh.uv_layers
    if action == "add_layer":
        name = args["layer"]
        if layers.get(name) is not None:
            fail("TARGET_ALREADY_EXISTS", "UV layer already exists.")
        if len(layers) >= 8:
            fail("BUDGET_EXCEEDED", "The UV layer limit has been reached.")
        layer = layers.new(name=name, do_init=args.get("copy_active", False))
        if layer is None or layer.name != name:
            fail("BLENDER_CONTEXT_ERROR", "Could not allocate the exact UV layer.")
        return
    if action == "mark_seams":
        seams(mesh, faces, args)
        return
    layer = layer_for(mesh, args.get("layer"))
    if action == "remove_layer":
        layers.remove(layer)
    elif action == "rename_layer":
        name = args["new_name"]
        if layers.get(name) is not None and layers[name] != layer:
            fail("TARGET_ALREADY_EXISTS", "UV layer already exists.")
        layer.name = name
        if layer.name != name:
            fail("VALIDATION_ERROR", "UV layer name could not be preserved.")
    elif action in {"set_active", "set_render_active"}:
        setattr(layer, "active" if action == "set_active" else "active_render", True)
    elif action in {"unwrap", "pack_islands"}:
        write_operator(bpy, obj, layer, faces, args, geometry)
    else:
        values = geometry.read_uv(layer, len(mesh.loops))
        if action == "project":
            geometry.projection(mesh, values, faces, args)
        else:
            geometry.transform(mesh, values, faces, args, density=action == "normalize_density")
        geometry.write_uv(layer, values)


def manage_uv(args, _context):
    import bpy
    from .. import uv_geometry as geometry

    obj = lookup(bpy, args["object_name"])
    if obj.type != "MESH":
        fail("VALIDATION_ERROR", "UV operations require a base mesh.")
    mesh = obj.data
    if len(mesh.loops) > MAX_LOOPS:
        fail("BUDGET_EXCEEDED", "The mesh exceeds the UV loop budget.")
    action = args["action"]
    before = revisions(obj)
    if action == "list_layers":
        return before
    if action == "analyze":
        layer = layer_for(mesh, args.get("layer"))
        values = geometry.read_uv(layer, len(mesh.loops))
        units = bpy.context.scene.unit_settings.scale_length
        return {**before, "layer": layer.name,
                **geometry.analyze(mesh, values, args.get("texture_size", 1024), units)}
    if before["mesh_revision"] != args["expected_mesh_revision"]:
        fail("REVISION_CONFLICT", "The base mesh revision changed.", mesh_revision=before["mesh_revision"])
    if mesh.shape_keys is not None or not obj.is_editable or not mesh.is_editable:
        fail("VALIDATION_ERROR", "UV writes require editable data without shape keys.")
    users = [user for user in bpy.data.objects if user.data == mesh]
    if any(user.mode != "OBJECT" for user in users):
        fail("BLENDER_CONTEXT_ERROR", "Objects sharing the mesh must be in Object Mode.")
    # allow_shared confirms sharing inside the active scene only; other scenes are never reached.
    from ..scene_scope import ensure_data_unshared
    ensure_data_unshared(obj, action="change the UV layers of")
    if len(users) > 1 and not args.get("allow_shared"):
        fail("VALIDATION_ERROR", "Confirm changes to shared mesh data.", shared_data_users=sorted(user.name for user in users))
    faces = face_selection(obj, args) if "face_tag" in args else list(range(len(mesh.polygons)))
    previous = snapshot(mesh, geometry)
    with Journal() as journal:
        def undo():
            if revisions(obj) != before:
                restore(mesh, previous, geometry)
            if revisions(obj) != before:
                raise RuntimeError("The UV rollback did not restore the mesh revision or layer state.")
        journal.rollback_with(obj.name, undo)
        edit_uv(bpy, obj, faces, args, geometry)
        mesh.update()
        after = revisions(obj)
        journal.commit()
    return {**after, "changed": after != before}
