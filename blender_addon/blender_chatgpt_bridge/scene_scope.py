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
