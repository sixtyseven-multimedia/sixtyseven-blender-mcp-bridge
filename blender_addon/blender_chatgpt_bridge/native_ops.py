"""Internal context restoration for the future native-operator allowlist."""
from contextlib import contextmanager

from .protocol import BridgeError


@contextmanager
def object_mode_context(bpy, view_layer, target):
    context = bpy.context
    if context.view_layer != view_layer or view_layer.objects.get(target.name) != target:
        raise BridgeError("BLENDER_CONTEXT_ERROR", "Object is outside the active view layer.", status=409)
    if not target.visible_get(view_layer=view_layer) or target.hide_select:
        raise BridgeError("BLENDER_CONTEXT_ERROR", "Context target must be visible and selectable.", status=409)

    active = view_layer.objects.active
    selected = tuple(context.selected_objects)
    mode = active.mode if active is not None else "OBJECT"

    def set_mode(value):
        if not bpy.ops.object.mode_set.poll() or bpy.ops.object.mode_set(mode=value) != {"FINISHED"}:
            raise BridgeError("BLENDER_CONTEXT_ERROR", "Could not restore a native operator mode.", status=409)

    try:
        if mode != "OBJECT":
            set_mode("OBJECT")
        for obj in selected:
            obj.select_set(False, view_layer=view_layer)
        target.select_set(True, view_layer=view_layer)
        view_layer.objects.active = target
        with context.temp_override(view_layer=view_layer, active_object=target, object=target):
            yield
    finally:
        if view_layer.objects.active and view_layer.objects.active.mode != "OBJECT":
            set_mode("OBJECT")
        for obj in tuple(context.selected_objects):
            obj.select_set(False, view_layer=view_layer)
        for obj in selected:
            obj.select_set(True, view_layer=view_layer)
        view_layer.objects.active = active
        if mode != "OBJECT":
            set_mode(mode)
