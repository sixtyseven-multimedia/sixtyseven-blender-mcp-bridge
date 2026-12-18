from __future__ import annotations

from typing import Any

from ..protocol import BridgeError
from ..transaction import Journal
from .optics import DOF, apply_fields, read_fields
from ..serialization import object_summary


def _bpy() -> Any:
    import bpy

    return bpy


def create_or_update_camera(args: dict[str, Any], _context: Any) -> dict[str, Any]:
    bpy = _bpy()
    from ..scene_scope import ensure_data_unshared, ensure_unshared, scene_object

    obj = scene_object(args["camera_name"]) if bpy.data.objects.get(args["camera_name"]) is not None else None
    if obj is not None and obj.type == "CAMERA":
        ensure_unshared(obj, action="edit")
        ensure_data_unshared(obj, action="edit")
    focus = args.get("dof_focus_object")
    target = bpy.context.scene.objects.get(focus) if focus else None
    if focus and (target is None or target == obj):
        raise BridgeError("VALIDATION_ERROR", "Select an existing, distinct focus object.")
    with Journal() as journal:
        result = _configure(bpy, obj, args, target, journal)
        journal.commit()
        return result


def _configure(bpy, obj, args, target, journal):
    scene = bpy.context.scene
    original = scene.camera
    journal.rollback_with("active camera", lambda: setattr(scene, "camera", original))
    created = False
    if obj is None:
        if not args.get("create_if_missing", True):
            raise BridgeError("CAMERA_NOT_FOUND", f"Camera not found: {args['camera_name']}", status=409)
        data = bpy.data.cameras.new(args["camera_name"])
        journal.rollback_with(data.name, lambda: bpy.data.cameras.remove(data))
        obj = bpy.data.objects.new(args["camera_name"], data)
        journal.rollback_with(obj.name, lambda: bpy.data.objects.remove(obj, do_unlink=True))
        bpy.context.scene.collection.objects.link(obj)
        created = True
    if obj.type != "CAMERA":
        raise BridgeError("INVALID_OBJECT_TYPE", "Object is not a camera.", status=409)
    data = obj.data
    if not created:
        from .animation import guard
        if "location" in args or "rotation_euler" in args:
            guard(obj)
        if data.animation_data and any(k in args for k in ("lens_mm", "dof_focus_distance_m", "dof_focus_object")):
            raise BridgeError("ANIMATED_CHANNEL", "Edit animated camera data through edit_animation.")
        if not obj.is_editable or not data.is_editable:
            raise BridgeError("FOREIGN_TARGET", "Camera is read-only.")
        def remember(owner, field):
            previous = getattr(owner, field)
            if field in {"location", "rotation_euler"}:
                previous = previous.copy()
            journal.rollback_with(field, lambda: setattr(owner, field, previous))
        for field in ("location", "rotation_euler"):
            if field in args:
                remember(obj, field)
        for key, prop in {"lens_mm":"lens", "sensor_width_mm":"sensor_width", "camera_type":"type",
                          "clip_start":"clip_start", "clip_end":"clip_end", "ortho_scale":"ortho_scale"}.items():
            if key in args:
                remember(data, prop)
        for key, prop in dict(DOF, dof_focus_object="focus_object").items():
            if key in args:
                remember(data.dof, prop)
    for field in ("location", "rotation_euler"):
        if field in args:
            setattr(obj, field, args[field])
    if "lens_mm" in args:
        data.lens = args["lens_mm"]
    if "sensor_width_mm" in args:
        data.sensor_width = args["sensor_width_mm"]
    if "clip_start" in args:
        data.clip_start = args["clip_start"]
    if "clip_end" in args:
        data.clip_end = args["clip_end"]
    if created or "camera_type" in args:
        data.type = "ORTHO" if args.get("camera_type") == "orthographic" else "PERSP"
    if "ortho_scale" in args:
        data.ortho_scale = args["ortho_scale"]
    apply_fields(data.dof, DOF, args)
    if "dof_focus_object" in args:
        data.dof.focus_object = target
    if args.get("set_active", True):
        bpy.context.scene.camera = obj
    result = object_summary(obj)
    result["dof"] = read_fields(data.dof, DOF)
    result["dof"]["dof_focus_object"] = getattr(data.dof.focus_object, "name", "")
    if data.type == "PANO" and bpy.context.scene.render.engine == "BLENDER_EEVEE":
        result["warnings"] = ["PANORAMA_DOF_UNAVAILABLE"]
    result["created"] = created
    result["active"] = bpy.context.scene.camera == obj
    return result
