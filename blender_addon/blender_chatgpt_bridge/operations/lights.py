from __future__ import annotations

from typing import Any

from ..protocol import BridgeError
from .optics import LIGHT, CYCLES, configure_light, light_summary
from ..transaction import Journal
from ..serialization import object_summary


def _bpy() -> Any:
    import bpy

    return bpy


def _ensure_no_object(name: str) -> None:
    if _bpy().data.objects.get(name) is not None:
        raise BridgeError("OBJECT_NAME_CONFLICT", f"Object already exists: {name}", status=409)


def _light_object(name: str) -> Any:
    from ..scene_scope import ensure_data_unshared, ensure_unshared, scene_object

    obj = scene_object(name)
    if obj.type != "LIGHT":
        raise BridgeError("INVALID_OBJECT_TYPE", "Object is not a light.", status=409)
    ensure_unshared(obj, action="edit")
    ensure_data_unshared(obj, action="edit")
    return obj


def _apply_light_settings(obj: Any, args: dict[str, Any]) -> None:
    data = obj.data
    configure_light(data, args)
    for field in ("location", "rotation_euler"):
        if field in args:
            setattr(obj, field, args[field])
    if "energy" in args:
        data.energy = args["energy"]
    if "color" in args:
        data.color = args["color"]
    if "size" in args and hasattr(data, "size"):
        data.size = args["size"]
    if "radius" in args and hasattr(data, "shadow_soft_size"):
        data.shadow_soft_size = args["radius"]
    if "spot_size" in args and hasattr(data, "spot_size"):
        data.spot_size = args["spot_size"]
    if "spot_blend" in args and hasattr(data, "spot_blend"):
        data.spot_blend = args["spot_blend"]


def create_light(args: dict[str, Any], _context: Any) -> dict[str, Any]:
    bpy = _bpy()
    _ensure_no_object(args["name"])
    data = bpy.data.lights.new(args["name"], args["light_type"].upper())
    obj = None
    try:
        obj = bpy.data.objects.new(args["name"], data)
        bpy.context.scene.collection.objects.link(obj)
        _apply_light_settings(obj, args)
        return light_summary(obj, object_summary(obj), args, bpy.context.scene.render.engine)
    except Exception:
        if obj is not None:
            bpy.data.objects.remove(obj, do_unlink=True)
        bpy.data.lights.remove(data)
        raise


def update_light(args: dict[str, Any], _context: Any) -> dict[str, Any]:
    obj = _light_object(args["name"])
    data = obj.data
    properties = dict(LIGHT, energy="energy", color="color", size="size", radius="shadow_soft_size",
                      spot_size="spot_size", spot_blend="spot_blend")
    with Journal() as journal:
        def save(owner, prop):
            value = getattr(owner, prop)
            if hasattr(value, "copy"):
                value = value.copy()
            journal.rollback_with(prop, lambda: setattr(owner, prop, value))
        for prop in ("location", "rotation_euler"):
            if prop in args:
                save(obj, prop)
        for key, prop in properties.items():
            if key in args and hasattr(data, prop):
                save(data, prop)
        for key, prop in CYCLES.items():
            if key in args and hasattr(getattr(data, "cycles", None), prop):
                save(data.cycles, prop)
        for key, prop in (("temperature_k", "use_temperature"), ("cutoff_distance", "use_custom_distance")):
            if key in args and hasattr(data, prop):
                save(data, prop)
        _apply_light_settings(obj, args)
        result = light_summary(obj, object_summary(obj), args, _bpy().context.scene.render.engine)
        journal.commit()
        return result
