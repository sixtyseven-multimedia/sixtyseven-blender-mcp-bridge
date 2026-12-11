"""Validation and RNA configuration for optional legacy modifier fields."""
import math

from .extra_modifier_validation import enum_value
from .protocol import BridgeError
from .validation import _bool, _int, _number


EXTENSIONS = {
    "bevel": {
        "offset_type": ("enum", ["offset","width","depth","percent","absolute"], "offset_type"),
        "width_pct": ("number", [0,100], "width_pct"),
        "affect": ("enum", ["vertices","edges"], "affect"),
        "angle_limit_deg": ("number", [0,180], "angle_limit"),
        "profile_shape": ("number", [0,1], "profile"),
        "profile_points": ("profile", [], None),
        "clamp_overlap": ("bool", [], "use_clamp_overlap"),
        "loop_slide": ("bool", [], "loop_slide"),
        "miter_outer": ("enum", ["sharp","patch","arc"], "miter_outer"),
        "miter_inner": ("enum", ["sharp","arc"], "miter_inner"),
        "spread": ("number", [0,10000], "spread"),
        "intersection_method": ("enum", ["adjacent","cutoff"], "vmesh_method"),
        "harden_normals": ("bool", [], "harden_normals"),
        "face_strength": ("enum", ["none","new","affected","all"], "face_strength_mode"),
        "material_slot": ("int", [-1,32767], "material"),
        "mark_sharp": ("bool", [], "mark_sharp"),
    },
    "subdivision_surface": {
        "use_creases": ("bool", [], "use_creases"),
        "boundary_smooth": ("enum", ["preserve_corners","all"], "boundary_smooth"),
    },
    "solidify": {
        "even_offset": ("bool", [], "use_even_offset"),
        "fill_rim": ("bool", [], "use_rim"),
        "thickness_clamp": ("number", [0,100], "thickness_clamp"),
        "material_offset": ("int", [-32768,32767], "material_offset"),
        "rim_material_offset": ("int", [-32768,32767], "material_offset_rim"),
    },
    "mirror": {
        "bisect_axis": ("bool3", [], "use_bisect_axis"),
        "flip_axis": ("bool3", [], "use_bisect_flip_axis"),
        "clipping": ("bool", [], "use_clip"),
    },
}


def _invalid(message):
    raise BridgeError("VALIDATION_ERROR", message, status=400)


def _profile_points(value):
    if not isinstance(value, list) or not 1 <= len(value) <= 16:
        _invalid("Provide one to sixteen Bevel profile interior points.")
    points = []
    for row in value:
        if not isinstance(row, list) or len(row) != 2:
            _invalid("Each Bevel profile point must have two components.")
        points.append([_number(c, "profile coordinate", 0.000001, 0.999999) for c in row])
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        if not (x1 > x2 and y1 < y2):
            _invalid("Order Bevel profile points with strictly decreasing X and increasing Y.")
    return points


def validate_modifier_extensions(kind, args, out):
    for field, (validator, limits, _) in EXTENSIONS[kind].items():
        if field not in args:
            continue
        value = args[field]
        if validator == "enum":
            out[field] = enum_value(value, field, limits)
        elif validator == "number":
            out[field] = _number(value, field, *limits)
        elif validator == "int":
            out[field] = _int(value, field, *limits)
        elif validator == "bool":
            out[field] = _bool(value)
        elif validator == "bool3":
            if not isinstance(value, list) or len(value) != 3 or not all(isinstance(item, bool) for item in value):
                _invalid(f"{field} must contain three booleans.")
            out[field] = value
        else:
            out[field] = _profile_points(value)
    if kind == "bevel":
        if "width_pct" in out and out.get("offset_type") != "percent":
            _invalid("width_pct requires the percent offset type.")
        if out.get("offset_type") == "percent" and "width_pct" not in out:
            _invalid("The percent offset type requires width_pct.")
        if "profile_points" in out and "profile_shape" in out:
            _invalid("Choose a custom profile or a profile shape.")


def configure_modifier_extensions(modifier, kind, args):
    for field, (validator, _, property_name) in EXTENSIONS[kind].items():
        if field not in args or field == "profile_points":
            continue
        value = args[field]
        if validator == "enum":
            value = value.upper()
        if field in {"miter_outer", "miter_inner"}:
            value = "MITER_" + value
        elif field == "face_strength":
            value = "FSTR_" + value
        elif field == "intersection_method" and value == "ADJACENT":
            value = "ADJ"
        elif field == "angle_limit_deg":
            value = math.radians(value)
        setattr(modifier, property_name, value)
    if kind == "bevel" and "profile_points" in args:
        modifier.profile_type = "CUSTOM"
        profile = modifier.custom_profile
        for x, y in args["profile_points"]:
            point = profile.points.add(x, y)
            point.handle_type_1 = point.handle_type_2 = "VECTOR"
        profile.update()
