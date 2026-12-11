"""Publish an allowlisted H8 modifier after checking its bounded write set."""
from .operations.mesh import _bounds
from .modifier_details import describe_modifiers
from .protocol import BridgeError
from .transaction import Journal

EXTRAS = {"array": "ARRAY", "weld": "WELD", "triangulate": "TRIANGULATE", "boolean": "BOOLEAN"}
PROBE_LIMIT = 400_000


def _check_data(obj):
    if (obj.type != "MESH" or obj.mode != "OBJECT" or obj.library or obj.override_library
            or obj.data.library or obj.data.override_library or obj.animation_data or obj.data.shape_keys
            or obj.constraints):
        raise BridgeError("GEOMETRY_REJECTED", "Modifier requires a local static mesh in Object Mode.", status=409)
    _bounds(obj.data)


def add_extra_modifier(bpy, obj, args):
    kind = args["modifier_type"]
    _check_data(obj)
    data = obj.data
    capacity = max(len(data.vertices), len(data.edges), len(data.loops))
    multiplier = args["count"] if kind == "array" else (3 if kind == "triangulate" else 1)
    target = None
    if kind == "boolean":
        target = bpy.context.scene.objects.get(args["operand_name"])
        if target is None or target == obj:
            raise BridgeError("GEOMETRY_REJECTED", "Boolean requires a distinct mesh operand in this scene.", status=409)
        _check_data(target)
        if target.modifiers or obj.modifiers or target.parent or obj.parent:
            raise BridgeError("GEOMETRY_REJECTED", "Boolean addition requires two unmodified unparented operands.", status=409)
        from .operations.forms import _diagnostic

        if len(data.polygons) + len(target.data.polygons) > 20_000:
            raise BridgeError("BUDGET_EXCEEDED", "Boolean operands exceed the combined face budget.", status=409)
        if not _diagnostic(data)["closed_oriented"] or not _diagnostic(target.data)["closed_oriented"]:
            raise BridgeError("GEOMETRY_REJECTED", "Boolean operands must be closed and oriented.", status=409)
    if capacity * multiplier > PROBE_LIMIT:
        raise BridgeError("BUDGET_EXCEEDED", "The modifier estimate exceeds the element budget.", status=409)

    with Journal() as journal:
        modifier = obj.modifiers.new(args.get("modifier_name") or kind, EXTRAS[kind])
        journal.rollback_with(modifier.name, lambda: obj.modifiers.remove(modifier))
        modifier.show_viewport = modifier.show_render = False
        if kind == "array":
            modifier.count = args["count"]
            modifier.relative_offset_displace = args["relative_offset"]
            if "constant_offset" in args:
                modifier.use_constant_offset = True
                modifier.constant_offset_displace = args["constant_offset"]
            modifier.use_merge_vertices = args["merge"]
            modifier.merge_threshold = args["merge_threshold"]
        elif kind == "weld":
            modifier.mode = args["weld_mode"].upper()
            modifier.merge_threshold = args["merge_threshold"]
        elif kind == "triangulate":
            modifier.quad_method = args["quad_method"].upper()
            modifier.ngon_method = args["ngon_method"].upper()
            modifier.min_vertices = args["min_vertices"]
            modifier.keep_custom_normals = args["keep_custom_normals"]
        else:
            modifier.object = target
            modifier.solver = args["solver"]
            modifier.operation = args["operation"].upper()
        if kind != "boolean":
            from .geometry_common import preflight_evaluation

            preflight_evaluation(obj, pending=modifier)
        modifier.show_viewport = modifier.show_render = True
        result = describe_modifiers(obj, True)[-1]
        journal.note_change("modified", obj.name)
        result["changes"] = journal.changes()
        journal.commit()
        return result
