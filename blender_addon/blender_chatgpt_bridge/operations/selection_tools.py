"""Read-only selection and journaled mesh tag operations."""
from ..protocol import BridgeError
from ..selection import resolve_selection
from .objects import _bpy



def _selection_object(name):
    obj = _bpy().context.scene.objects.get(name)
    if obj is None:
        raise BridgeError("OBJECT_NOT_FOUND", "Selection target does not exist in the active scene.", status=409)
    if obj.type != "MESH":
        raise BridgeError("UNSUPPORTED_OBJECT_TYPE", "Selection target must be a mesh.", status=409)
    if obj.mode == "EDIT":
        raise BridgeError("BLENDER_CONTEXT_ERROR", "Selection target is in Edit Mode.", status=409)
    return obj


def select_elements(args, _context):
    obj = _selection_object(args["name"])
    result = resolve_selection(obj, args["selection"], offset=args["offset"], limit=args["limit"])
    result["unit_scale"] = float(_bpy().context.scene.unit_settings.scale_length)
    return result
