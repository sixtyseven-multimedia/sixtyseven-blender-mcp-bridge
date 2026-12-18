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


def _strings(value: Any, out: set[str]) -> None:
    if isinstance(value, str):
        out.add(value)
    elif isinstance(value, dict):
        for item in value.values():
            _strings(item, out)
    elif isinstance(value, (list, tuple)):
        for item in value:
            _strings(item, out)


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
