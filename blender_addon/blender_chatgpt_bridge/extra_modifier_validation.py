"""Fixed, bounded parameter definitions for the H8 modifier variants."""
from .validation import _bool, _enum, _int, _name, _number, _vec3


def enum_value(value, name, options, default=None):
    if not isinstance(value, str) and value is not None:
        from .protocol import BridgeError

        raise BridgeError("VALIDATION_ERROR", f"{name} must be a string.", status=400)
    return _enum(value, name, options, default)


def modifier_extra(args, kind, output):
    if kind == "array":
        output.update(count=_int(args.get("count"), "count", 1, 128, 2),
                      relative_offset=_vec3(args.get("relative_offset"), "relative_offset", [1, 0, 0]),
                      merge=_bool(args.get("merge"), False),
                      merge_threshold=_number(args.get("merge_threshold"), "merge_threshold", 0, 100, 0.001))
        if "constant_offset" in args:
            output["constant_offset"] = _vec3(args["constant_offset"], "constant_offset")
    elif kind == "weld":
        output.update(weld_mode=enum_value(args.get("weld_mode"), "weld_mode", {"all", "connected"}, "all"),
                      merge_threshold=_number(args.get("merge_threshold"), "merge_threshold", 0, 100, 0.001))
    elif kind == "triangulate":
        output.update(
            quad_method=enum_value(args.get("quad_method"), "quad_method",
                {"beauty", "fixed", "fixed_alternate", "shortest_diagonal", "longest_diagonal"}, "shortest_diagonal"),
            ngon_method=enum_value(args.get("ngon_method"), "ngon_method", {"beauty", "clip"}, "beauty"),
            min_vertices=_int(args.get("min_vertices"), "min_vertices", 4, 128, 4),
            keep_custom_normals=_bool(args.get("keep_custom_normals"), False),
        )
    else:
        output.update(operand_name=_name(args.get("operand_name"), "operand_name"),
                      solver=enum_value(args.get("solver"), "solver", {"EXACT", "FLOAT", "MANIFOLD"}, "EXACT"),
                      operation=enum_value(args.get("operation"), "operation", {"union", "difference", "intersect"}, "difference"))
    return output
