"""Bounded readback for the explicitly supported modifier parameters."""
from .revision import MODIFIER_TYPES


_FIELDS = {
    "BEVEL": ("width", "width_pct", "offset_type", "segments", "affect", "limit_method", "angle_limit",
              "profile", "profile_type", "use_clamp_overlap", "loop_slide", "miter_outer", "miter_inner",
              "spread", "vmesh_method", "harden_normals", "face_strength_mode", "material", "mark_sharp"),
    "SUBSURF": ("levels", "render_levels", "subdivision_type", "use_creases", "boundary_smooth"),
    "SOLIDIFY": ("thickness", "offset", "use_even_offset", "use_rim", "thickness_clamp", "material_offset",
                 "material_offset_rim"),
    "MIRROR": ("use_axis", "use_bisect_axis", "use_bisect_flip_axis", "use_clip", "use_mirror_merge",
               "merge_threshold"),
    "ARRAY": ("count", "use_relative_offset", "relative_offset_displace", "use_constant_offset",
              "constant_offset_displace", "use_merge_vertices", "merge_threshold"),
    "WELD": ("mode", "merge_threshold"),
    "TRIANGULATE": ("quad_method", "ngon_method", "min_vertices", "keep_custom_normals"),
    "BOOLEAN": ("solver", "operation"),
    "WEIGHTED_NORMAL": ("mode", "weight", "thresh", "keep_sharp", "use_face_influence"),
}
_DEG = {"angle_limit"}


def describe_modifiers(obj, full):
    from math import degrees

    descriptions = []
    for modifier in obj.modifiers:
        supported = modifier.type in MODIFIER_TYPES or modifier.type == "BOOLEAN"
        row = dict(name=modifier.name, type=modifier.type.lower(), supported=supported,
                   show_viewport=modifier.show_viewport, show_render=modifier.show_render)
        if full and supported:
            values = {}
            for name in _FIELDS.get(modifier.type, ()):
                prop = modifier.bl_rna.properties.get(name)
                if prop is None:
                    continue
                value = getattr(modifier, name)
                if getattr(prop, "is_array", False):
                    value = list(value)
                if name in _DEG:
                    name += "_deg"
                    value = degrees(value)
                values[name] = value
            if modifier.type == "MIRROR" and modifier.mirror_object is not None:
                values["mirror_object_name"] = modifier.mirror_object.name
            if modifier.type == "BEVEL" and modifier.profile_type == "CUSTOM" and modifier.custom_profile is not None:
                values["profile_points"] = [list(point.location) for point in modifier.custom_profile.points]
            if modifier.type == "BOOLEAN" and modifier.object is not None:
                values["operand_name"] = modifier.object.name
            row["parameters"] = values
        descriptions.append(row)
    return descriptions
