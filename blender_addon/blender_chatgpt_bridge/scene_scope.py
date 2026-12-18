"""Active-scene boundary for object-bound operations (audit R02).

Object names are unique per file, so name allocation stays global. Every
operation that *reads or changes an existing object* must, however, resolve its
target inside the active scene. An object that is linked into another scene as
well is a shared datablock: a change or deletion would silently reach scenes
the caller did not address. Those mutations are refused before anything is
touched.
"""
from __future__ import annotations

from typing import Any

from .protocol import BridgeError


def _bpy() -> Any:
    import bpy

    return bpy


def scene_object_or_none(name: str) -> Any:
    return _bpy().context.scene.objects.get(name)


def scene_object(name: str) -> Any:
    """Return the object named `name` if it lives in the active scene."""
    bpy = _bpy()
    scene = bpy.context.scene
    obj = scene.objects.get(name)
    if obj is not None:
        return obj
    if bpy.data.objects.get(name) is not None:
        raise BridgeError(
            "OBJECT_NOT_FOUND",
            f"Object is not in the active scene '{scene.name}': {name}. Switch the active scene first.",
            status=409,
        )
    raise BridgeError("OBJECT_NOT_FOUND", f"Object not found: {name}", status=409)


def other_scenes(obj: Any) -> list[str]:
    active = _bpy().context.scene
    return sorted(scene.name for scene in obj.users_scene if scene != active)


def ensure_unshared(obj: Any, *, action: str = "change") -> None:
    """Refuse to touch an object that is also linked into another scene."""
    scenes = other_scenes(obj)
    if scenes:
        raise BridgeError(
            "OBJECT_SHARED_ACROSS_SCENES",
            f"Cannot {action} '{obj.name}': it is also linked into scene(s) {', '.join(scenes)}. "
            "Unlink it there first or work on a copy.",
            status=409,
            details={"object": obj.name, "other_scenes": scenes},
        )


def ensure_data_unshared(obj: Any, *, action: str = "change") -> None:
    """Refuse to change object data that objects of other scenes also use."""
    data = getattr(obj, "data", None)
    if data is None or getattr(data, "users", 1) <= 1:
        return
    bpy = _bpy()
    active = bpy.context.scene
    scenes = sorted(
        {
            scene.name
            for other in bpy.data.objects
            if other is not obj and other.data is data
            for scene in other.users_scene
            if scene != active
        }
    )
    outside = [
        other.name
        for other in bpy.data.objects
        if other is not obj and other.data is data and not other.users_scene
    ]
    if scenes:
        raise BridgeError(
            "OBJECT_SHARED_ACROSS_SCENES",
            f"Cannot {action} '{obj.name}': its data '{data.name}' is also used by objects in scene(s) "
            f"{', '.join(scenes)}. Make the data single-user first.",
            status=409,
            details={"object": obj.name, "data": data.name, "other_scenes": scenes, "unscened_users": outside},
        )


def ensure_owner_unshared(owner: Any) -> None:
    """Refuse a property write whose owner (an object, or data used by objects) is shared across scenes."""
    bpy = _bpy()
    if isinstance(owner, bpy.types.Object):
        ensure_unshared(owner, action="change")
        return
    for obj in bpy.data.objects:
        if getattr(obj, "data", None) is owner:
            ensure_unshared(obj, action="change the data of")


def ensure_not_referenced_from_other_scenes(obj: Any, *, action: str = "delete") -> None:
    """Refuse to remove an object that objects of other scenes point to (modifiers, constraints, parent)."""
    bpy = _bpy()
    active = bpy.context.scene
    for other in bpy.data.objects:
        if other is obj:
            continue
        scenes = sorted(s.name for s in other.users_scene if s != active)
        if not scenes:
            continue
        refs = other.parent is obj or any(getattr(c, "target", None) is obj or getattr(c, "object", None) is obj
                                          for c in other.constraints)
        if not refs:
            for modifier in other.modifiers:
                for prop in modifier.bl_rna.properties:
                    if prop.type == "POINTER" and getattr(modifier, prop.identifier, None) is obj:
                        refs = True
        if refs:
            raise BridgeError(
                "OBJECT_SHARED_ACROSS_SCENES",
                f"Cannot {action} '{obj.name}': object '{other.name}' in scene(s) {', '.join(scenes)} refers to it.",
                status=409,
                details={"object": obj.name, "referrer": other.name, "other_scenes": scenes},
            )


def ensure_collection_local(collection: Any, *, action: str = "change") -> None:
    """Refuse to put objects into, or reorganize, a collection that another scene also contains."""
    bpy = _bpy()
    active = bpy.context.scene
    others = sorted(s.name for s in bpy.data.scenes if s != active and collection in scene_collections(s))
    if others:
        raise BridgeError(
            "OBJECT_SHARED_ACROSS_SCENES",
            f"Cannot {action} collection '{collection.name}': it is also part of scene(s) {', '.join(others)}.",
            status=409,
            details={"collection": collection.name, "other_scenes": others},
        )


def scene_collections(scene: Any | None = None) -> list[Any]:
    scene = scene or _bpy().context.scene
    return [scene.collection, *scene.collection.children_recursive]


# Operations whose string arguments are scene, file or library names rather than
# references to existing objects of the active scene.
_NON_OBJECT_OPERATIONS = frozenset({
    "manage_scenes", "scene_controls", "manage_file", "save_copy", "start_export", "cancel_export",
    "append", "purge_orphans", "manage_images", "material_library", "manage_materials",
    "create_or_update_material", "edit_material_graph", "set_world", "configure_render",
    "configure_compositor", "manage_atmosphere", "edit_animation",
})


_REF_WORDS = ("name", "object", "target", "source", "parent", "child", "camera", "light", "carrier", "to")
_NOT_REFS = ("new_", "collection", "material", "scene", "image", "file", "path", "library", "world", "modifier",
             "layer", "slot", "mode", "type", "kind", "action", "channel", "id")


def _key_names_object(key: str) -> bool:
    key = key.lower()
    if key.startswith(_NOT_REFS[0]) or any(word in key for word in _NOT_REFS[1:]):
        return False
    return key in _REF_WORDS or any(key.endswith(word) or key.endswith(word + "s") for word in _REF_WORDS[:9])


def _strings(value: Any, out: set[str], key: str = "") -> None:
    """Collect values that sit under argument keys naming objects (not every string of the call)."""
    if isinstance(value, str):
        if key and _key_names_object(key):
            out.add(value)
    elif isinstance(value, dict):
        for name, item in value.items():
            _strings(item, out, str(name))
    elif isinstance(value, (list, tuple)):
        for item in value:
            _strings(item, out, key)


def guard_shared_targets(operation: str, args: dict[str, Any]) -> None:
    """Safety net for every mutating, object-bound operation.

    Individual tools resolve their targets in the active scene. This check makes
    sure that none of them silently changes an object that another scene links
    too, whatever the tool: it fires before the operation starts.
    """
    if operation in _NON_OBJECT_OPERATIONS:
        return
    try:
        bpy = _bpy()
    except ImportError:  # outside Blender (unit tests with stand-ins) there is no scene to guard
        return
    shared = {obj.name: obj for obj in bpy.data.objects if len(obj.users_scene) > 1}
    if not shared:
        return
    named: set[str] = set()
    _strings(args, named)
    for name in sorted(named & shared.keys()):
        if bpy.context.scene in shared[name].users_scene:
            ensure_unshared(shared[name], action=f"run {operation} on")
