from __future__ import annotations

from typing import Any

from ..protocol import BridgeError
from ..serialization import material_slots, modifier_summary, object_summary


def _bpy() -> Any:
    import bpy

    return bpy


def _get_object(name: str) -> Any:
    """Resolve an existing object inside the active scene (audit R02)."""
    from ..scene_scope import scene_object

    return scene_object(name)


def _get_mutable_object(name: str, action: str = "change") -> Any:
    """Active-scene object that is not also linked into another scene."""
    from ..scene_scope import ensure_unshared

    obj = _get_object(name)
    ensure_unshared(obj, action=action)
    return obj


def _ensure_no_object(name: str) -> None:
    bpy = _bpy()
    if bpy.data.objects.get(name) is not None:
        raise BridgeError("OBJECT_NAME_CONFLICT", f"Object already exists: {name}", status=409)


def _unique_name(base: str) -> str:
    bpy = _bpy()
    if bpy.data.objects.get(base) is None:
        return base
    for index in range(1, 1000):
        candidate = f"{base}.{index:03d}"
        if bpy.data.objects.get(candidate) is None:
            return candidate
    raise BridgeError("OBJECT_NAME_CONFLICT", "Unable to create a unique object name.", status=409)


def _collection(name: str | None) -> Any:
    bpy = _bpy()
    if not name:
        return bpy.context.scene.collection
    collection = bpy.data.collections.get(name)
    if collection is None:
        collection = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(collection)
    else:
        from ..scene_scope import ensure_collection_local
        ensure_collection_local(collection, action="add objects to")
    return collection


def _layer_collection(layer: Any, collection: Any) -> Any:
    if layer.collection == collection:
        return layer
    for child in layer.children:
        found = _layer_collection(child, collection)
        if found is not None:
            return found
    return None


def _run_add_operator(collection: Any, run: Any) -> Any:
    """Run a bpy.ops *_add operator so that it links only into `collection` (audit #852 R02).

    The operators link the new object into the active layer collection, which may be a
    collection that other scenes contain as well. Point the active layer collection at the
    local target (or the scene root) for the call and restore the user's choice afterwards.
    """
    bpy = _bpy()
    view_layer = bpy.context.view_layer
    previous = view_layer.active_layer_collection
    target = _layer_collection(view_layer.layer_collection, collection)
    if target is None or target.exclude:
        # The scene's own root collection is never part of another scene; the caller then
        # links the object into the target and removes it from every other collection.
        target = view_layer.layer_collection
    view_layer.active_layer_collection = target
    try:
        run()
        return bpy.context.object
    finally:
        try:
            view_layer.active_layer_collection = previous
        except (ReferenceError, TypeError):
            pass


def get_object(args: dict[str, Any], _context: Any) -> dict[str, Any]:
    obj = _get_object(args["name"])
    if "modifiers" not in args:
        return object_summary(obj)
    from ..modifier_details import describe_modifiers
    from ..revision import object_revision

    if len(obj.modifiers) > 64:
        raise BridgeError("BUDGET_EXCEEDED", "Modifier stack exceeds the inspection budget.", status=409)
    result = object_summary(obj, include_modifiers=False)
    result["modifiers"] = describe_modifiers(obj, args["modifiers"] == "full")
    if obj.type in ("FONT","CURVE"):
        from .animation import attachment_revision
        result["object_revision"] = attachment_revision(obj)
    if obj.type == "MESH":
        try:
            result["object_revision"] = object_revision(obj)
        except BridgeError as error:
            if error.code != "GEOMETRY_REJECTED":
                raise
    return result


def create_primitive(args: dict[str, Any], _context: Any) -> dict[str, Any]:
    bpy = _bpy()
    # Outside Object Mode, bpy.ops.mesh.primitive_*_add can merge into the open mesh,
    # and the code below would then rename and rescale the user's object.
    # Keep this ahead of every side effect and never switch modes for the user.
    if bpy.context.mode != "OBJECT":
        raise BridgeError("VALIDATION_ERROR", "create_primitive requires Object Mode.", status=409)
    name = args["name"] if args.get("name_conflict", "error") == "error" else _unique_name(args["name"])
    if args.get("name_conflict", "error") == "error":
        _ensure_no_object(name)
    collection = _collection(args.get("collection_name"))
    primitive_type = args["primitive_type"]
    if primitive_type not in _PRIMITIVES:
        raise BridgeError("VALIDATION_ERROR", "Unsupported primitive type.", status=400)
    common = {"location": args["location"], "rotation": args["rotation_euler"]}
    obj = _run_add_operator(collection, lambda: _add_primitive(bpy, primitive_type, args, common))
    obj.name = name
    obj.data.name = f"{name}Mesh"
    obj.scale = args["scale"]
    if collection.name not in {item.name for item in obj.users_collection}:
        collection.objects.link(obj)
    # Defensive: the new object must end up in the requested local collection only.
    for existing in list(obj.users_collection):
        if existing != collection:
            existing.objects.unlink(obj)
    return object_summary(obj)


_PRIMITIVES = frozenset({"cube", "plane", "uv_sphere", "ico_sphere", "cylinder", "cone", "torus"})


def _add_primitive(bpy: Any, primitive_type: str, args: dict[str, Any], common: dict[str, Any]) -> None:
    if primitive_type == "cube":
        bpy.ops.mesh.primitive_cube_add(size=2, **common)
    elif primitive_type == "plane":
        bpy.ops.mesh.primitive_plane_add(size=float(args.get("radius", 1.0)), **common)
    elif primitive_type == "uv_sphere":
        bpy.ops.mesh.primitive_uv_sphere_add(
            segments=int(args.get("segments", 32)),
            ring_count=int(args.get("ring_count", 16)),
            radius=float(args.get("radius", 1.0)),
            **common,
        )
    elif primitive_type == "ico_sphere":
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=int(args.get("segments", 2)), radius=float(args.get("radius", 1.0)), **common)
    elif primitive_type == "cylinder":
        bpy.ops.mesh.primitive_cylinder_add(vertices=int(args.get("vertices", 32)), radius=float(args.get("radius", 1.0)), depth=float(args.get("depth", 2.0)), **common)
    elif primitive_type == "cone":
        bpy.ops.mesh.primitive_cone_add(vertices=int(args.get("vertices", 32)), radius1=float(args.get("radius", 1.0)), depth=float(args.get("depth", 2.0)), **common)
    elif primitive_type == "torus":
        bpy.ops.mesh.primitive_torus_add(major_segments=int(args.get("segments", 48)), major_radius=float(args.get("major_radius", 1.0)), minor_radius=float(args.get("minor_radius", 0.25)), **common)


def duplicate_object(args: dict[str, Any], _context: Any) -> dict[str, Any]:
    _ensure_no_object(args["new_name"])
    source = _get_object(args["source_name"])
    from .animation import guard
    guard(source, duplicate=True)
    copy = source.copy()
    copy.name = args["new_name"]
    if source.data and not args.get("linked_data", False):
        copy.data = source.data.copy()
        copy.data.name = f"{args['new_name']}Data"
    for field in ("location", "rotation_euler", "scale"):
        if field in args:
            setattr(copy, field, args[field])
    from ..scene_scope import scene_collections

    in_scene = {id(item) for item in scene_collections()}
    collections = [item for item in source.users_collection if id(item) in in_scene] or [_bpy().context.scene.collection]
    for collection in collections:
        collection.objects.link(copy)
    return object_summary(copy)


def rename_object(args: dict[str, Any], _context: Any) -> dict[str, str]:
    obj = _get_mutable_object(args["current_name"], "rename")
    _ensure_no_object(args["new_name"])
    from .animation import protect_rename
    protect_rename(obj)
    old_name = obj.name
    obj.name = args["new_name"]
    return {"old_name": old_name, "new_name": obj.name}


def set_transform(args: dict[str, Any], _context: Any) -> dict[str, Any]:
    obj = _get_mutable_object(args["name"], "transform")
    from .animation import guard
    guard(obj)
    for field in ("location", "rotation_euler", "scale"):
        if field in args:
            setattr(obj, field, args[field])
    return {
        "name": obj.name,
        "location": list(obj.location),
        "rotation_euler": list(obj.rotation_euler),
        "scale": list(obj.scale),
    }


def set_visibility(args: dict[str, Any], _context: Any) -> dict[str, Any]:
    obj = _get_mutable_object(args["name"], "change visibility of")
    if "hide_viewport" in args:
        obj.hide_viewport = bool(args["hide_viewport"])
    if "hide_render" in args:
        obj.hide_render = bool(args["hide_render"])
    return {"name": obj.name, "hide_viewport": bool(obj.hide_viewport), "hide_render": bool(obj.hide_render)}


def bpy_object_is_linked(obj):
    return bool(obj.library or obj.override_library or obj.data.library or obj.data.override_library)


def add_modifier(args: dict[str, Any], _context: Any) -> dict[str, Any]:
    obj = _get_mutable_object(args["object_name"], "add a modifier to")
    modifier_type = args["modifier_type"]
    if modifier_type in {"array", "weld", "triangulate", "boolean"}:
        from ..extra_modifiers import add_extra_modifier

        return add_extra_modifier(_bpy(), obj, args)
    blender_types = {
        "bevel": "BEVEL",
        "subdivision_surface": "SUBSURF",
        "solidify": "SOLIDIFY",
        "mirror": "MIRROR",
        "weighted_normal": "WEIGHTED_NORMAL",
    }
    mirror_object_name = args.get("mirror_object_name")
    mirror_object = None
    if modifier_type == "mirror" and mirror_object_name:
        mirror_object = _get_object(mirror_object_name)
    modifier_name = args.get("modifier_name") or modifier_type
    if modifier_type == "weighted_normal":
        from .mesh import _bounds
        from ..modifier_details import describe_modifiers
        from ..transaction import Journal

        if obj.type != "MESH" or obj.mode != "OBJECT" or bpy_object_is_linked(obj):
            raise BridgeError("GEOMETRY_REJECTED", "Weighted Normal requires a local mesh in Object Mode.", status=409)
        _bounds(obj.data)
        if len(obj.data.loops) > 400_000:
            raise BridgeError("BUDGET_EXCEEDED", "Weighted Normal exceeds the corner budget.", status=409)
        with Journal() as journal:
            modifier = obj.modifiers.new(modifier_name, "WEIGHTED_NORMAL")
            journal.rollback_with(modifier.name, lambda: obj.modifiers.remove(modifier))
            modifier.mode = args["mode"].upper()
            modifier.weight = args["weight"]
            modifier.thresh = args["threshold"]
            modifier.keep_sharp = args["keep_sharp"]
            modifier.use_face_influence = args["face_influence"]
            result = describe_modifiers(obj, True)[-1]
            journal.note_change("modified", obj.name)
            result["changes"] = journal.changes()
            journal.commit()
            return result
    from ..modifier_extensions import EXTENSIONS, configure_modifier_extensions

    if modifier_type in EXTENSIONS and args.keys() & EXTENSIONS[modifier_type].keys():
        from ..extra_modifiers import _check_data
        from ..geometry_common import preflight_evaluation
        from ..modifier_details import describe_modifiers
        from ..transaction import Journal

        _check_data(obj)
        if "material_slot" in args and args["material_slot"] >= len(obj.material_slots):
            raise BridgeError("VALIDATION_ERROR", "Bevel material slot is out of range.", status=400)
        with Journal() as journal:
            modifier = obj.modifiers.new(modifier_name, blender_types[modifier_type])
            journal.rollback_with(modifier.name, lambda: obj.modifiers.remove(modifier))
            modifier.show_viewport = modifier.show_render = False
            _set_legacy_modifier(modifier, modifier_type, args, mirror_object)
            configure_modifier_extensions(modifier, modifier_type, args)
            preflight_evaluation(obj, pending=modifier)
            modifier.show_viewport = modifier.show_render = True
            result = describe_modifiers(obj, True)[-1]
            journal.note_change("modified", obj.name)
            result["changes"] = journal.changes()
            journal.commit()
            return result
    modifier = obj.modifiers.new(modifier_name, blender_types[modifier_type])
    _set_legacy_modifier(modifier, modifier_type, args, mirror_object)
    return modifier_summary(modifier)


def _set_legacy_modifier(modifier, modifier_type, args, mirror_object):
    if modifier_type == "bevel":
        modifier.width = args["width"]
        modifier.segments = args["segments"]
        modifier.limit_method = args["limit_method"].upper()
    elif modifier_type == "subdivision_surface":
        modifier.levels = args["levels_viewport"]
        modifier.render_levels = args["levels_render"]
        modifier.subdivision_type = "CATMULL_CLARK" if args["subdivision_type"] == "catmull_clark" else "SIMPLE"
    elif modifier_type == "solidify":
        modifier.thickness = args["thickness"]
        modifier.offset = args["offset"]
    elif modifier_type == "mirror":
        modifier.use_axis = args["use_axis"]
        modifier.use_mirror_merge = args["merge"]
        modifier.merge_threshold = args["merge_threshold"]
        if mirror_object is not None:
            modifier.mirror_object = mirror_object


def remove_modifier(args: dict[str, Any], _context: Any) -> dict[str, str]:
    bpy = _bpy()
    obj = _get_mutable_object(args["object_name"], "remove a modifier from")
    modifier = obj.modifiers.get(args["modifier_name"])
    if modifier is None:
        raise BridgeError("VALIDATION_ERROR", "Modifier not found.", status=409)
    try:
        bpy.ops.ed.undo_push(message="Remove modifier via MCP bridge")
    except Exception:
        pass
    removed_name = modifier.name
    obj.modifiers.remove(modifier)
    return {"object_name": obj.name, "removed_modifier_name": removed_name}


def delete_objects(args: dict[str, Any], _context: Any) -> dict[str, list[str]]:
    bpy = _bpy()
    names = args["names"]
    objects = []
    for name in names:
        from .animation import protect
        # Whole batch is validated before the first removal: an object outside the
        # active scene, or one that is also linked into another scene, rejects it all.
        objects.append(_get_mutable_object(name, "delete"))
        protect(objects[-1])
        from ..scene_scope import ensure_not_referenced_from_other_scenes
        ensure_not_referenced_from_other_scenes(objects[-1])
    try:
        bpy.ops.ed.undo_push(message="Delete objects via MCP bridge")
    except Exception:
        pass
    for obj in objects:
        bpy.data.objects.remove(obj, do_unlink=True)
    return {"deleted_names": names}


def slots_for_object(args: dict[str, Any], _context: Any) -> dict[str, Any]:
    obj = _get_object(args["object_name"])
    return {"object_name": obj.name, "material_slots": material_slots(obj)}
