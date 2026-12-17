from __future__ import annotations

import math
import re
import uuid

from .h8_fields import H8_FIELDS
from typing import Any

from .protocol import MAX_PREVIEW_BYTES, PROTOCOL_VERSION, BridgeError

MAX_NAME_LENGTH = 128
OPERATION_NAMES = {
    "sweep_custom_profile",
    "evaluate_mesh",
    "analyze_geometry",
    "measure",
    "select_elements",
    "tag_elements",
    "create_solid",
    "organize_objects",
    "create_sweep",
    "mesh_deform",
    "mesh_construct",
    "mesh_cleanup",
    "manage_modifiers",
    "mesh_bevel",
    "apply_transform",
    "boolean",
    "create_text",
    "import_svg",
    "create_curve",
    "get_curve",
    "edit_curve",
    "sweep_profile",
    "loft_profiles",
    "convert_to_mesh",
    "get_mesh",
    "create_mesh",
    "edit_mesh",
    "set_shading",
    "start_export", "get_export", "cancel_export",
    "get_animation", "edit_animation", "evaluate_animation",
    "get_status",
    "get_operation_status",
    "get_scene_summary",
    "get_object",
    "create_primitive",
    "duplicate_object",
    "rename_object",
    "set_transform",
    "set_visibility",
    "list_materials",
    "get_material",
    "get_material_graph",
    "edit_material_graph",
    "manage_materials",
    "manage_images",
    "manage_uv",
    "analyze_material",
    "material_library",
    "manage_material_slots",
    "list_shader_capabilities",
    "get_shader_capabilities",
    "create_or_update_material",
    "assign_material",
    "create_light",
    "update_light",
    "create_or_update_camera",
    "set_world",
    "add_modifier",
    "remove_modifier",
    "delete_objects",
    "render_preview",
    "manage_lighting", "manage_atmosphere", "configure_compositor", "configure_render",
    "save_copy",
    "list_files", "manage_file", "manage_scenes", "purge_orphans",
    "scene_controls",
    "inspect_blend",
    "append",
}

OBJECT_TYPES = {
    "mesh",
    "curve",
    "surface",
    "meta",
    "font",
    "armature",
    "lattice",
    "empty",
    "light",
    "camera",
    "speaker",
    "volume",
    "grease_pencil",
}
PRIMITIVE_TYPES = {"cube", "plane", "uv_sphere", "ico_sphere", "cylinder", "cone", "torus"}
LIGHT_TYPES = {"point", "sun", "spot", "area"}


def validate_request_envelope(payload: Any) -> tuple[str, str, dict[str, Any]]:
    if not isinstance(payload, dict):
        raise BridgeError("INVALID_REQUEST", "Request must be a JSON object.", status=400)
    request_id = payload.get("request_id")
    if not isinstance(request_id, str) or len(request_id) > 80:
        raise BridgeError("INVALID_REQUEST", "request_id must be a string.", status=400)
    try:
        uuid.UUID(request_id)
    except ValueError as exc:
        raise BridgeError("INVALID_REQUEST", "request_id must be a UUID.", status=400) from exc
    protocol_version = payload.get("protocol_version")
    if protocol_version is not None and not str(protocol_version).startswith(PROTOCOL_VERSION.split(".")[0] + "."):
        raise BridgeError("PROTOCOL_VERSION_MISMATCH", "Protocol major version is not supported.", status=400)
    operation = payload.get("operation")
    if operation == "get_status" and protocol_version is not None and protocol_version != PROTOCOL_VERSION:
        raise BridgeError("PROTOCOL_VERSION_MISMATCH", "Restart with a server and add-on using protocol 1.9.0.",
                          status=400, details={"expected": PROTOCOL_VERSION})
    if operation not in OPERATION_NAMES:
        raise BridgeError("UNSUPPORTED_OPERATION", "Operation is not supported.", status=400)
    args = payload.get("args", {})
    if not isinstance(args, dict):
        raise BridgeError("INVALID_REQUEST", "args must be an object.", status=400)
    if operation == "import_svg":
        for key, value in args.items():
            reject_bad_scalars(value, 524288 if key == "svg_content" else 4096)
    elif operation == "material_library":
        document_limits = {"definition": 262144, "params": 16384}
        for key, value in args.items():
            reject_bad_scalars(value, document_limits.get(key, 4096) if isinstance(value, str) else 4096)
    else:
        reject_bad_scalars(args)
    return request_id, operation, validate_operation_args(operation, args)


def reject_bad_scalars(value: Any, max_string: int = 4096) -> None:
    if isinstance(value, float) and not math.isfinite(value):
        raise BridgeError("VALIDATION_ERROR", "NaN and Infinity are not allowed.", status=400)
    if isinstance(value, str):
        if "\0" in value:
            raise BridgeError("VALIDATION_ERROR", "Strings must not contain null bytes.", status=400)
        if len(value) > max_string:
            raise BridgeError("VALIDATION_ERROR", "String value is too long.", status=400)
    if isinstance(value, list):
        for item in value:
            reject_bad_scalars(item)
    if isinstance(value, dict):
        for item in value.values():
            reject_bad_scalars(item)


def validate_operation_args(operation: str, args: dict[str, Any]) -> dict[str, Any]:
    if operation in ("inspect_blend", "append"):
        from .operations.append import validate as validate_append
        return validate_append(operation, args)
    if operation == "scene_controls":
        from .operations.scene_controls import validate
        return validate(operation, args)
    if operation in ("list_files", "manage_file", "manage_scenes", "purge_orphans"):
        from .operations.documents import validate
        return validate(operation, args)
    if operation in ("start_export", "get_export", "cancel_export"):
        from .operations.exports import validate
        return validate(operation, args)
    if operation in ("get_animation", "edit_animation", "evaluate_animation"):
        from .animation_validation import validate
        return validate(operation, args)
    if operation == "manage_material_slots":
        from .material_slots_validation import validate_material_slots
        return validate_material_slots(args)
    if operation == "material_library":
        from .material_library_validation import validate_material_library
        return validate_material_library(args)
    if operation == "analyze_material":
        return _material_analysis(args)
    if operation in {"manage_lighting", "manage_atmosphere", "configure_compositor"}:
        from .h10_validation import validate
        return validate(operation, args)
    if operation == "configure_render":
        from .render_configuration_validation import validate_render_configuration
        return validate_render_configuration(args)
    if operation == "manage_uv":
        from .uv_validation import validate_uv
        return validate_uv(args)
    if operation == "manage_images":
        from .image_validation import validate_images
        return validate_images(args)
    if operation == "manage_materials":
        from .material_lifecycle_validation import validate_material_lifecycle
        return validate_material_lifecycle(args)
    if operation == "edit_material_graph":
        from .graph_validation import validate_graph_patch
        return validate_graph_patch(args)
    if operation == "select_elements":
        from .selection_validation import validate_select_elements
        return validate_select_elements(args)
    if operation == "tag_elements":
        from .selection_validation import validate_tag_elements
        return validate_tag_elements(args)
    if operation == "create_solid":
        from .solid_validation import validate_solid
        return validate_solid(args)
    if operation == "organize_objects":
        from .organize_validation import validate_organization
        return validate_organization(args)
    if operation == "apply_transform":
        from .operations.apply_transform import validate_transform
        return validate_transform(args)
    if operation == "mesh_bevel":
        from .mesh_bevel_validation import validate_mesh_bevel
        return validate_mesh_bevel(args)
    if operation == "manage_modifiers":
        from .manage_modifier_validation import validate_manage
        return validate_manage(args)
    if operation == "mesh_cleanup":
        from .cleanup_validation import validate_cleanup
        return validate_cleanup(args)
    if operation == "mesh_construct":
        from .construct_validation import validate_construct
        return validate_construct(args)
    if operation == "mesh_deform":
        from .deform_validation import validate_deform
        return validate_deform(args)
    if operation == "create_sweep":
        from .sweep_validation import validate_sweep
        return validate_sweep(args)
    if operation == "measure":
        from .measure_validation import validate_measure
        return validate_measure(args)
    from .shader_validation import OPS as SHADER_OPS, validate_shader_args
    if operation in SHADER_OPS:
        return validate_shader_args(operation, args)
    from .material_validation import OPS as MATERIAL_OPS, validate_material_args
    if operation in MATERIAL_OPS:
        return validate_material_args(operation, args)
    from .form_validation import OPS as FORM_OPS, validate_form_args
    if operation in FORM_OPS:
        return validate_form_args(operation, args)
    if operation in {"create_text", "import_svg"}:
        from .typography_validation import validate as validate_typography
        return validate_typography(operation, args)
    from .curve_validation import OPS, validate_curve_args
    if operation in OPS:
        return validate_curve_args(operation, args)
    if operation in {"get_mesh", "create_mesh", "edit_mesh", "set_shading"}:
        from .mesh_validation import validate_mesh_args
        return validate_mesh_args(operation, args)
    validators = {
        "get_status": _empty,
        "get_operation_status": _operation_status,
        "get_scene_summary": _scene_summary,
        "get_object": _get_object,
        "create_primitive": _create_primitive,
        "duplicate_object": _duplicate_object,
        "rename_object": _rename_object,
        "set_transform": _set_transform,
        "set_visibility": _set_visibility,
        "create_or_update_material": _material,
        "assign_material": _assign_material,
        "create_light": _create_light,
        "update_light": _update_light,
        "create_or_update_camera": _camera,
        "set_world": _world,
        "add_modifier": _add_modifier,
        "remove_modifier": _remove_modifier,
        "delete_objects": _delete_objects,
        "render_preview": _render_preview,
        "save_copy": _save_copy,
    }
    return validators[operation](dict(args))


def _operation_status(args: dict[str, Any]) -> dict[str, Any]:
    _allowed(args, {"operation_id", "request_id"})
    if len(args) != 1:
        raise BridgeError("VALIDATION_ERROR", "Supply exactly one operation_id or request_id.")
    key, value = next(iter(args.items()))
    if key == "operation_id":
        if not isinstance(value, str) or len(value) > H8_FIELDS["MAX_OPERATION_ID"] or re.fullmatch(r"[A-Za-z0-9_-]+", value) is None:
            raise BridgeError("VALIDATION_ERROR", "Invalid operation_id.")
    else:
        try:
            if not isinstance(value, str) or str(uuid.UUID(value)) != value.lower():
                raise ValueError()
        except ValueError as exc:
            raise BridgeError("VALIDATION_ERROR", "Invalid request_id.") from exc
        value = value.lower()
    return {key: value}


def _allowed(args: dict[str, Any], keys: set[str]) -> None:
    extra = set(args) - keys
    if extra:
        raise BridgeError("VALIDATION_ERROR", f"Unsupported field: {sorted(extra)[0]}", status=400)


def _name(value: Any, field: str = "name") -> str:
    if not isinstance(value, str) or not value or len(value) > MAX_NAME_LENGTH or "\0" in value:
        raise BridgeError("VALIDATION_ERROR", f"{field} must be a non-empty string up to 128 characters.", status=400)
    return value


def _bool(value: Any, default: bool | None = None) -> bool:
    if value is None and default is not None:
        return default
    if not isinstance(value, bool):
        raise BridgeError("VALIDATION_ERROR", "Boolean field is invalid.", status=400)
    return value


def _number(value: Any, field: str, minimum: float, maximum: float, default: float | None = None) -> float:
    if value is None and default is not None:
        return default
    if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(float(value)):
        raise BridgeError("VALIDATION_ERROR", f"{field} must be a finite number.", status=400)
    value = float(value)
    if value < minimum or value > maximum:
        raise BridgeError("VALIDATION_ERROR", f"{field} is outside the allowed range.", status=400)
    return value


def _int(value: Any, field: str, minimum: int, maximum: int, default: int | None = None) -> int:
    if value is None and default is not None:
        return default
    if not isinstance(value, int) or isinstance(value, bool) or value < minimum or value > maximum:
        raise BridgeError("VALIDATION_ERROR", f"{field} must be an integer in range.", status=400)
    return value


def _vec3(value: Any, field: str, default: list[float] | None = None) -> list[float]:
    if value is None and default is not None:
        return default
    if not isinstance(value, list) or len(value) != 3:
        raise BridgeError("VALIDATION_ERROR", f"{field} must contain exactly three numbers.", status=400)
    return [_number(component, field, -1_000_000, 1_000_000) for component in value]


def _color(value: Any, field: str, length: int, default: list[float] | None = None) -> list[float]:
    if value is None and default is not None:
        return default
    if not isinstance(value, list) or len(value) != length:
        raise BridgeError("VALIDATION_ERROR", f"{field} must contain {length} components.", status=400)
    return [_number(component, field, 0, 1) for component in value]


def _enum(value: Any, field: str, allowed: set[str], default: str | None = None) -> str:
    if value is None and default is not None:
        return default
    if value not in allowed:
        raise BridgeError("VALIDATION_ERROR", f"{field} has an unsupported value.", status=400)
    return str(value)


def _empty(args: dict[str, Any]) -> dict[str, Any]:
    _allowed(args, set())
    return {}


def _scene_summary(args: dict[str, Any]) -> dict[str, Any]:
    _allowed(args, {"include_hidden", "object_types", "max_objects"})
    object_types = args.get("object_types")
    if object_types is not None:
        if not isinstance(object_types, list) or any(item not in OBJECT_TYPES for item in object_types):
            raise BridgeError("VALIDATION_ERROR", "object_types contains an unsupported object type.", status=400)
    return {
        "include_hidden": _bool(args.get("include_hidden"), False),
        "object_types": object_types,
        "max_objects": _int(args.get("max_objects"), "max_objects", 1, 5000, 100),
    }


def _get_object(args: dict[str, Any]) -> dict[str, Any]:
    _allowed(args, {"name", "modifiers"})
    result = {"name": _name(args.get("name"))}
    if "modifiers" in args:
        value = args["modifiers"]
        if not isinstance(value, str) or value not in {"summary", "full"}:
            raise BridgeError("VALIDATION_ERROR", "Modifiers must be summary or full.")
        result["modifiers"] = value
    return result


def _create_primitive(args: dict[str, Any]) -> dict[str, Any]:
    base = {"primitive_type", "name", "location", "rotation_euler", "scale", "collection_name", "name_conflict"}
    per_type = {
        "cube": set(),
        "plane": {"radius"},
        "uv_sphere": {"segments", "ring_count", "radius"},
        "ico_sphere": {"segments", "radius"},
        "cylinder": {"vertices", "radius", "depth"},
        "cone": {"vertices", "radius", "depth"},
        "torus": {"major_radius", "minor_radius", "segments"},
    }
    primitive_type = _enum(args.get("primitive_type"), "primitive_type", PRIMITIVE_TYPES)
    _allowed(args, base | per_type[primitive_type])
    result = {
        "primitive_type": primitive_type,
        "name": _name(args.get("name")),
        "location": _vec3(args.get("location"), "location", [0, 0, 0]),
        "rotation_euler": _vec3(args.get("rotation_euler"), "rotation_euler", [0, 0, 0]),
        "scale": _vec3(args.get("scale"), "scale", [1, 1, 1]),
        "name_conflict": _enum(args.get("name_conflict"), "name_conflict", {"error", "unique"}, "error"),
    }
    if args.get("collection_name") is not None:
        result["collection_name"] = _name(args["collection_name"], "collection_name")
    for field in ("vertices", "segments", "ring_count"):
        if field in args:
            result[field] = _int(args[field], field, 3, 256)
    for field in ("radius", "major_radius", "minor_radius", "depth"):
        if field in args:
            result[field] = _number(args[field], field, 0.001, 10000)
    return result


def _duplicate_object(args: dict[str, Any]) -> dict[str, Any]:
    _allowed(args, {"source_name", "new_name", "linked_data", "location", "rotation_euler", "scale"})
    result = {
        "source_name": _name(args.get("source_name"), "source_name"),
        "new_name": _name(args.get("new_name"), "new_name"),
        "linked_data": _bool(args.get("linked_data"), False),
    }
    for field in ("location", "rotation_euler", "scale"):
        if field in args:
            result[field] = _vec3(args[field], field)
    return result


def _rename_object(args: dict[str, Any]) -> dict[str, Any]:
    _allowed(args, {"current_name", "new_name"})
    return {"current_name": _name(args.get("current_name"), "current_name"), "new_name": _name(args.get("new_name"), "new_name")}


def _set_transform(args: dict[str, Any]) -> dict[str, Any]:
    _allowed(args, {"name", "location", "rotation_euler", "scale", "allow_zero_scale"})
    if not any(field in args for field in ("location", "rotation_euler", "scale")):
        raise BridgeError("VALIDATION_ERROR", "At least one transform field is required.", status=400)
    allow_zero = _bool(args.get("allow_zero_scale"), False)
    result: dict[str, Any] = {"name": _name(args.get("name")), "allow_zero_scale": allow_zero}
    for field in ("location", "rotation_euler", "scale"):
        if field in args:
            result[field] = _vec3(args[field], field)
    if "scale" in result and not allow_zero and any(component == 0 for component in result["scale"]):
        raise BridgeError("VALIDATION_ERROR", "Zero scale requires allow_zero_scale.", status=400)
    return result


def _set_visibility(args: dict[str, Any]) -> dict[str, Any]:
    _allowed(args, {"name", "hide_viewport", "hide_render"})
    if "hide_viewport" not in args and "hide_render" not in args:
        raise BridgeError("VALIDATION_ERROR", "At least one visibility field is required.", status=400)
    result: dict[str, Any] = {"name": _name(args.get("name"))}
    if "hide_viewport" in args:
        result["hide_viewport"] = _bool(args["hide_viewport"])
    if "hide_render" in args:
        result["hide_render"] = _bool(args["hide_render"])
    return result


def _material(args: dict[str, Any]) -> dict[str, Any]:
    from .principled_fields import principled_fields
    extension = principled_fields()
    _allowed(args, {"material_name", "create_if_missing", "base_color", "metallic", "roughness", "specular_ior_level", "transmission_weight", "alpha", "emission_color", "emission_strength", "blend_method"} | extension.keys())
    result: dict[str, Any] = {"material_name": _name(args.get("material_name"), "material_name"), "create_if_missing": _bool(args.get("create_if_missing"), True)}
    if "base_color" in args:
        result["base_color"] = _color(args["base_color"], "base_color", 4)
    if "emission_color" in args:
        result["emission_color"] = _color(args["emission_color"], "emission_color", 3)
    for field in ("metallic", "roughness", "specular_ior_level", "transmission_weight", "alpha"):
        if field in args:
            result[field] = _number(args[field], field, 0, 1)
    if "emission_strength" in args:
        result["emission_strength"] = _number(args["emission_strength"], "emission_strength", 0, 1000)
    if "blend_method" in args:
        result["blend_method"] = _enum(args["blend_method"], "blend_method", {"opaque", "blend", "hashed", "clip"})
    for name in args.keys() & extension.keys():
        item = extension[name]
        value = args[name]
        kind = item["type"]
        if kind == "BOOLEAN":
            result[name] = _bool(value)
        elif kind == "ENUM":
            result[name] = _enum(value, name, set(item["choices"]))
        elif kind == "INT":
            result[name] = _int(value, name, item["minimum"], item["maximum"])
        elif kind == "RGBA":
            result[name] = _color(value, name, 3)
        elif kind == "VECTOR":
            if not isinstance(value, list) or len(value) != 3:
                raise BridgeError("VALIDATION_ERROR", f"{name} must contain three numbers.", status=400)
            result[name] = [_number(component, name, item["minimum"], item["maximum"]) for component in value]
        else:
            result[name] = _number(value, name, item["minimum"], item["maximum"])
    return result


def _assign_material(args: dict[str, Any]) -> dict[str, Any]:
    _allowed(args, {"object_name", "material_name", "slot_index", "replace_existing"})
    result = {"object_name": _name(args.get("object_name"), "object_name"), "material_name": _name(args.get("material_name"), "material_name"), "replace_existing": _bool(args.get("replace_existing"), False)}
    if "slot_index" in args:
        result["slot_index"] = _int(args["slot_index"], "slot_index", 0, 31)
    return result


LIGHT_EXTRAS = {"temperature_k":[1000,40000],"sun_angle_deg":[0,180],"area_shape":["SQUARE","RECTANGLE","DISK","ELLIPSE"],"size_y":[0.001,10000],"spread_deg":[0,180],"soft_falloff":True,"show_cone":True,"cast_shadow":True,"cutoff_distance":[0,1000000],"normalize":True,"exposure_ev":[-10,10],"diffuse_factor":[0,10],"specular_factor":[0,10],"transmission_factor":[0,10],"volume_factor":[0,10],"cycles_max_bounces":[0,1024,1],"cycles_mis":True,"cycles_portal":True,"cycles_caustics":True}
DOF_EXTRAS = {"dof_enabled":True,"dof_focus_object":"name","dof_focus_distance_m":[0.001,1000000],"dof_fstop":[0.1,128],"dof_blades":[0,16,1],"dof_rotation_deg":[-180,180],"dof_ratio":[0.1,10]}


def _extras(args, specs):
    result = {}
    for key, spec in specs.items():
        if key not in args:
            continue
        value = args[key]
        if spec is True:
            result[key] = _bool(value)
        elif spec == "name":
            result[key] = _name(value, key) if value != "" else ""
        elif isinstance(spec[0], str):
            if not isinstance(value, str):
                raise BridgeError("VALIDATION_ERROR", f"{key} must be a string.")
            result[key] = _enum(value, key, set(spec))
        elif len(spec) == 3:
            result[key] = _int(value, key, *spec[:2])
        else:
            result[key] = _number(value, key, *spec)
    if result.get("dof_blades") in (1, 2):
        raise BridgeError("VALIDATION_ERROR", "Use 0 or 3–16 blades.")
    return result


def _create_light(args: dict[str, Any]) -> dict[str, Any]:
    _allowed(args, {"name", "light_type", "location", "rotation_euler", "energy", "color", "size", "radius", "spot_size", "spot_blend"} | set(LIGHT_EXTRAS))
    result = {"name": _name(args.get("name")), "light_type": _enum(args.get("light_type"), "light_type", LIGHT_TYPES), "location": _vec3(args.get("location"), "location", [0, 0, 0]), "rotation_euler": _vec3(args.get("rotation_euler"), "rotation_euler", [0, 0, 0]), "energy": _number(args.get("energy"), "energy", 0, 1_000_000, 10), "color": _color(args.get("color"), "color", 3, [1, 1, 1])}
    for field in ("size", "radius"):
        if field in args:
            result[field] = _number(args[field], field, 0.001, 10000)
    for field in ("spot_size", "spot_blend"):
        if field in args:
            result[field] = _number(args[field], field, 0 if field == "spot_blend" else 0.001, 1 if field == "spot_blend" else math.pi)
    result.update(_extras(args, LIGHT_EXTRAS))
    return result


def _update_light(args: dict[str, Any]) -> dict[str, Any]:
    _allowed(args, {"name", "location", "rotation_euler", "energy", "color", "size", "radius", "spot_size", "spot_blend"} | set(LIGHT_EXTRAS))
    result: dict[str, Any] = {"name": _name(args.get("name"))}
    for field in ("location", "rotation_euler"):
        if field in args:
            result[field] = _vec3(args[field], field)
    if "energy" in args:
        result["energy"] = _number(args["energy"], "energy", 0, 1_000_000)
    if "color" in args:
        result["color"] = _color(args["color"], "color", 3)
    for field in ("size", "radius"):
        if field in args:
            result[field] = _number(args[field], field, 0.001, 10000)
    if "spot_size" in args:
        result["spot_size"] = _number(args["spot_size"], "spot_size", 0.001, math.pi)
    if "spot_blend" in args:
        result["spot_blend"] = _number(args["spot_blend"], "spot_blend", 0, 1)
    result.update(_extras(args, LIGHT_EXTRAS))
    return result


def _camera(args: dict[str, Any]) -> dict[str, Any]:
    _allowed(args, {"camera_name", "create_if_missing", "set_active", "location", "rotation_euler", "lens_mm", "sensor_width_mm", "clip_start", "clip_end", "camera_type", "ortho_scale"} | set(DOF_EXTRAS))
    result: dict[str, Any] = {"camera_name": _name(args.get("camera_name"), "camera_name"), "create_if_missing": _bool(args.get("create_if_missing"), True), "set_active": _bool(args.get("set_active"), True)}
    if "camera_type" in args:
        result["camera_type"] = _enum(args["camera_type"], "camera_type", {"perspective", "orthographic"})
    for field in ("location", "rotation_euler"):
        if field in args:
            result[field] = _vec3(args[field], field)
    ranges = {"lens_mm": (1, 500), "sensor_width_mm": (1, 100), "clip_start": (0.001, 10000), "clip_end": (0.01, 1_000_000), "ortho_scale": (0.001, 100000)}
    for field, (minimum, maximum) in ranges.items():
        if field in args:
            result[field] = _number(args[field], field, minimum, maximum)
    if "clip_start" in result and "clip_end" in result and result["clip_start"] >= result["clip_end"]:
        raise BridgeError("VALIDATION_ERROR", "clip_start must be less than clip_end.", status=400)
    result.update(_extras(args, DOF_EXTRAS))
    return result


def _world(args: dict[str, Any]) -> dict[str, Any]:
    _allowed(args, {"color", "strength"})
    if "color" not in args and "strength" not in args:
        raise BridgeError("VALIDATION_ERROR", "At least one world field is required.", status=400)
    result: dict[str, Any] = {}
    if "color" in args:
        result["color"] = _color(args["color"], "color", 3)
    if "strength" in args:
        result["strength"] = _number(args["strength"], "strength", 0, 1000)
    return result


def _add_modifier(args: dict[str, Any]) -> dict[str, Any]:
    modifier_type = _enum(args.get("modifier_type"), "modifier_type", {"bevel", "subdivision_surface", "solidify", "mirror", "weighted_normal", "array", "weld", "triangulate", "boolean"})
    common = {"object_name", "modifier_type", "modifier_name"}
    allowed = {
        "bevel": {"width", "segments", "limit_method"},
        "subdivision_surface": {"levels_viewport", "levels_render", "subdivision_type"},
        "solidify": {"thickness", "offset"},
        "mirror": {"use_axis", "merge", "merge_threshold", "mirror_object_name"},
        "weighted_normal": {"mode", "weight", "threshold", "keep_sharp", "face_influence"},
        "array": {"count", "relative_offset", "constant_offset", "merge", "merge_threshold"},
        "weld": {"weld_mode", "merge_threshold"},
        "triangulate": {"quad_method", "ngon_method", "min_vertices", "keep_custom_normals"},
        "boolean": {"operand_name", "solver", "operation"},
    }
    from .modifier_extensions import EXTENSIONS, validate_modifier_extensions

    _allowed(args, common | allowed[modifier_type] | EXTENSIONS.get(modifier_type, {}).keys())
    result: dict[str, Any] = {"object_name": _name(args.get("object_name"), "object_name"), "modifier_type": modifier_type}
    if "modifier_name" in args:
        result["modifier_name"] = _name(args["modifier_name"], "modifier_name")
    if modifier_type in {"array", "weld", "triangulate", "boolean"}:
        from .extra_modifier_validation import modifier_extra

        return modifier_extra(args, modifier_type, result)
    if modifier_type == "bevel":
        result["width"] = _number(args.get("width"), "width", 0, 10000, 0.1)
        result["segments"] = _int(args.get("segments"), "segments", 1, 64, 1)
        result["limit_method"] = _enum(args.get("limit_method"), "limit_method", {"none", "angle", "weight"}, "none")
    elif modifier_type == "subdivision_surface":
        result["levels_viewport"] = _int(args.get("levels_viewport"), "levels_viewport", 0, 6, 1)
        result["levels_render"] = _int(args.get("levels_render"), "levels_render", 0, 6, 1)
        result["subdivision_type"] = _enum(args.get("subdivision_type"), "subdivision_type", {"catmull_clark", "simple"}, "catmull_clark")
    elif modifier_type == "solidify":
        result["thickness"] = _number(args.get("thickness"), "thickness", -10000, 10000, 0.1)
        result["offset"] = _number(args.get("offset"), "offset", -1, 1, 0)
    elif modifier_type == "weighted_normal":
        if "mode" in args and not isinstance(args["mode"], str):
            raise BridgeError("VALIDATION_ERROR", "mode must be a string.", status=400)
        result.update(
            mode=_enum(args.get("mode"), "mode", {"face_area", "corner_angle", "face_area_with_angle"}, "face_area"),
            weight=_int(args.get("weight"), "weight", 1, 100, 50),
            threshold=_number(args.get("threshold"), "threshold", 0, 10, 0.01),
            keep_sharp=_bool(args.get("keep_sharp"), True),
            face_influence=_bool(args.get("face_influence"), False),
        )
    else:
        axis = args.get("use_axis", [True, False, False])
        if not isinstance(axis, list) or len(axis) != 3 or not all(isinstance(item, bool) for item in axis):
            raise BridgeError("VALIDATION_ERROR", "use_axis must contain exactly three booleans.", status=400)
        result["use_axis"] = axis
        result["merge"] = _bool(args.get("merge"), True)
        result["merge_threshold"] = _number(args.get("merge_threshold"), "merge_threshold", 0, 100, 0.001)
        if "mirror_object_name" in args:
            result["mirror_object_name"] = _name(args["mirror_object_name"], "mirror_object_name")
    if modifier_type in EXTENSIONS:
        validate_modifier_extensions(modifier_type, args, result)
    return result


def _remove_modifier(args: dict[str, Any]) -> dict[str, Any]:
    _allowed(args, {"object_name", "modifier_name"})
    return {"object_name": _name(args.get("object_name"), "object_name"), "modifier_name": _name(args.get("modifier_name"), "modifier_name")}


def _delete_objects(args: dict[str, Any]) -> dict[str, Any]:
    _allowed(args, {"names"})
    names = args.get("names")
    if not isinstance(names, list) or not 1 <= len(names) <= 50:
        raise BridgeError("VALIDATION_ERROR", "names must contain one to fifty exact names.", status=400)
    for name in names:
        _name(name)
    if len(set(names)) != len(names):
        raise BridgeError("VALIDATION_ERROR", "Duplicate names are not allowed.", status=400)
    return {"names": names}


def _render_preview(args: dict[str, Any]) -> dict[str, Any]:
    material_fields = {"material_names", "geometry", "lighting", "background", "exposure_ev", "engine", "uv_test", "layout"}
    modeling = {"matcap", "cavity", "section", "frame_names", "views", "azimuth_deg", "elevation_deg"}
    _allowed(args, modeling | {"frames", "width", "height", "samples", "format", "quality", "camera_name",
                    "transparent_background", "view_mode", "view", "focus_names", "stats", "rois", "evaluate_modifiers", "max_bytes"} | material_fields)
    width = _int(args.get("width"), "width", 64, 2048, 512)
    height = _int(args.get("height"), "height", 64, 2048, 512)
    if width * height > 4_194_304:
        raise BridgeError("VALIDATION_ERROR", "Preview pixel count is too high.", status=400)
    result = {"width": width, "height": height, "samples": _int(args.get("samples"), "samples", 1, 64, 16), "format": _enum(args.get("format"), "format", {"jpeg", "png"}, "jpeg"), "quality": _int(args.get("quality"), "quality", 30, 95, 85), "transparent_background": _bool(args.get("transparent_background"), False)}
    if "frames" in args:
        frames = args["frames"]
        if ("views" in args or not isinstance(frames, list) or not 1 <= len(frames) <= 8
                or any(type(f) is not int or not 1 <= f <= 3000 for f in frames)):
            raise BridgeError("VALIDATION_ERROR", "Choose one to eight integer frames without views.")
        result["frames"] = frames
    if "max_bytes" in args:
        if result["format"] != "jpeg":
            raise BridgeError("VALIDATION_ERROR", "An internal preview byte budget requires JPEG.", status=400)
        result["max_bytes"] = _int(args["max_bytes"], "max_bytes", 1, MAX_PREVIEW_BYTES)
    if "camera_name" in args:
        result["camera_name"] = _name(args["camera_name"], "camera_name")
    mode = _enum(args.get("view_mode", "scene"), "view_mode", set(H8_FIELDS["PREVIEW_MODES"]))
    view = _enum(args.get("view", "camera" if mode in {"scene", "lighting"} else "iso"), "view",
                 set(H8_FIELDS["PREVIEW_VIEWS"]) | {"custom"})
    if modeling.intersection(args):
        if mode in {"scene", "lighting", "material"}:
            raise BridgeError("VALIDATION_ERROR", "These fields require a modeling preview.")
        if "matcap" in args:
            if mode != "matcap":
                raise BridgeError("VALIDATION_ERROR", "Select matcap mode.")
            result["matcap"] = _enum(args["matcap"], "matcap", {"clay", "stripes_h", "stripes_v", "normals"})
        if "cavity" in args:
            result["cavity"] = _bool(args["cavity"])
        if "frame_names" in args:
            names = args["frame_names"]
            if "focus_names" in args or not isinstance(names, list) or not 1 <= len(names) <= 32:
                raise BridgeError("VALIDATION_ERROR", "Use frame or focus names.")
            result["frame_names"] = [_name(n, "frame_names") for n in names]
            if len(set(names)) != len(names):
                raise BridgeError("VALIDATION_ERROR", "Frame names must be distinct.")
        if "section" in args:
            section = args["section"]
            if not isinstance(section, dict) or set(section) != {"axis","offset","keep"}:
                raise BridgeError("VALIDATION_ERROR", "Supply section axis, offset and keep.")
            result["section"] = dict(axis=_enum(section["axis"], "axis", set("xyz")),
                                     keep=_enum(section["keep"], "keep", {"positive","negative"}),
                                     offset=_number(section["offset"], "offset", -1e6, 1e6))
        if "views" in args:
            views = args["views"]
            if "view" in args or not isinstance(views,list) or not 2 <= len(views) <= 4:
                raise BridgeError("VALIDATION_ERROR", "Use two to four views instead of view.")
            result["views"] = [_enum(v, "views", (set(H8_FIELDS["PREVIEW_VIEWS"])-{"camera"}) | {"custom"}) for v in views]
    if "custom" in result.get("views", [view]):
        result["azimuth_deg"] = _number(args.get("azimuth_deg"), "azimuth_deg", -180, 180)
        result["elevation_deg"] = _number(args.get("elevation_deg"), "elevation_deg", -89, 89)
    elif {"azimuth_deg","elevation_deg"}.intersection(args):
        raise BridgeError("VALIDATION_ERROR", "Angles require a custom view.")
    if mode in {"scene", "lighting"} and (view != "camera" or "focus_names" in args) or (
        mode not in {"scene", "lighting"} and (view == "camera" or "camera_name" in args)
    ):
        raise BridgeError("VALIDATION_ERROR", "Use a scene camera or a modeling view with optional focus objects.")
    if mode == "material":
        from .graph_validation import choice
        from .preview_geometry import LIGHTS

        names = args.get("material_names")
        if not isinstance(names, list) or not 1 <= len(names) <= 6 or "focus_names" in args or "view" in args:
            raise BridgeError("VALIDATION_ERROR", "Supply material names for the calibration view.", status=400)
        names = [_name(name, "material_names") for name in names]
        if len(set(names)) != len(names) or (args.get("layout") == "single" and len(names) != 1):
            raise BridgeError("VALIDATION_ERROR", "Material names must be distinct and sheets may contain multiple materials.", status=400)
        result["material_names"] = names
        options = {
            "geometry": {"sphere", "chamfered_box", "curved_panel", "plane", "cylinder", "torus"},
            "lighting": set(LIGHTS), "background": {"neutral_gray", "dark", "checker"},
            "engine": {"eevee", "cycles"}, "layout": {"single", "sheet"},
        }
        for field, choices in options.items():
            if field in args:
                result[field] = choice(args[field], field, choices)
        if "exposure_ev" in args:
            result["exposure_ev"] = _number(args["exposure_ev"], "exposure_ev", -6, 6)
        if "uv_test" in args:
            result["uv_test"] = _bool(args["uv_test"])
        result["view_mode"] = mode
    elif material_fields & args.keys():
        raise BridgeError("VALIDATION_ERROR", "Material fields require material view mode.", status=400)
    if "stats" in args:
        result["stats"] = _bool(args["stats"])
    if "rois" in args:
        regions = args["rois"]
        if not isinstance(regions, list) or len(regions) > 8:
            raise BridgeError("VALIDATION_ERROR", "Supply up to eight preview regions.")
        for region in regions:
            if not isinstance(region, dict):
                raise BridgeError("VALIDATION_ERROR", "Expected a region object.")
            _allowed(region, {"x0", "y0", "x1", "y1", "sharpness"})
            for field in ("x0","y0","x1","y1"):
                _number(region.get(field), field, 0, 1)
            if region["x0"] >= region["x1"] or region["y0"] >= region["y1"]:
                raise BridgeError("VALIDATION_ERROR","Empty preview region.")
            if "sharpness" in region:
                _bool(region["sharpness"])
        result.update(stats=True, rois=regions)
    if "evaluate_modifiers" in args:
        result["evaluate_modifiers"] = _bool(args["evaluate_modifiers"])
    if mode != "material" and ("view_mode" in args or "view" in args):
        result.update(view_mode=mode)
        if "views" not in args:
            result["view"] = view
    if "focus_names" in args:
        names = args["focus_names"]
        if not isinstance(names, list) or not 1 <= len(names) <= H8_FIELDS["MAX_FOCUS_NAMES"]:
            raise BridgeError("VALIDATION_ERROR", "Use one to 32 focus object names.")
        names = [_name(name, "focus_names") for name in names]
        if len(set(names)) != len(names):
            raise BridgeError("VALIDATION_ERROR", "Focus names must be distinct.")
        result["focus_names"] = names
    return result


def _save_copy(args: dict[str, Any]) -> dict[str, Any]:
    _allowed(args, {"relative_path", "compress", "create_directories"})
    path = args.get("relative_path")
    if not isinstance(path, str) or not path or "\0" in path or re.match(r"(?:[\\/]|[A-Za-z]:)", path) or ".." in re.split(r"[\\/]+", path) or not path.lower().endswith(".blend"):
        raise BridgeError("VALIDATION_ERROR", "relative_path must be a safe relative .blend path.", status=400)
    return {"relative_path": path, "compress": _bool(args.get("compress"), True), "create_directories": _bool(args.get("create_directories"), False)}


def _material_analysis(args):
    from .graph_validation import choice, invalid, record, string

    record(args, (), ("target_kind", "target_name", "offset", "limit", "finding_limit"))
    kind = choice(args.get("target_kind", "material"), "target_kind", {"material", "node_group", "world", "all"})
    if "target_name" in args:
        string(args["target_name"])
    if (kind in {"material", "node_group"} and "target_name" not in args
            or kind == "all" and "target_name" in args
            or kind != "all" and ("limit" in args or "offset" in args)):
        invalid("Supply a target name or paginate all targets.")
    for field, lo, hi in (("offset", 0, 100000), ("limit", 1, 8), ("finding_limit", 1, 64)):
        if field in args:
            _int(args[field], field, lo, hi)
    return dict(args)
