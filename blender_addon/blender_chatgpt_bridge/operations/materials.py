from __future__ import annotations

from typing import Any

from ..principled_fields import principled_fields
from ..protocol import BridgeError
from ..serialization import material_slots


def _bpy() -> Any:
    import bpy

    return bpy


def _object(name: str) -> Any:
    from ..scene_scope import scene_object

    return scene_object(name)


def _material(name: str) -> Any:
    material = _bpy().data.materials.get(name)
    if material is None:
        raise BridgeError("MATERIAL_NOT_FOUND", f"Material not found: {name}", status=409)
    return material


def _snapshot(value: Any) -> Any:
    return tuple(value) if not isinstance(value, (str, bool, int, float)) else value


def _matches(actual: Any, expected: Any) -> bool:
    import math
    if isinstance(expected, (list, tuple)):
        return len(actual) == len(expected) and all(_matches(a, b) for a, b in zip(actual, expected))
    if isinstance(expected, (int, float)) and not isinstance(expected, bool):
        return math.isclose(actual, expected, rel_tol=1e-6, abs_tol=1e-7)
    return actual == expected


def create_or_update_material(args: dict[str, Any], _context: Any) -> dict[str, Any]:
    bpy = _bpy()
    name = args["material_name"]
    material = bpy.data.materials.get(name)
    created = material is None
    if created and not args.get("create_if_missing", True):
        raise BridgeError("MATERIAL_NOT_FOUND", f"Material not found: {name}", status=409)
    changes = []
    attempted = []
    try:
        if created:
            material = bpy.data.materials.new(name)
            if material.name != name:
                raise BridgeError("VALIDATION_ERROR", "Material name was changed by Blender.", status=409)
        tree = material.node_tree
        if tree is None:
            raise BridgeError("VALIDATION_ERROR", "Existing material must have an enabled node tree.", status=409)
        if getattr(material, "library", None) is not None:
            raise BridgeError("VALIDATION_ERROR", "Linked library material is not writable.", status=409)
        shaders = [n for n in tree.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled"]
        if len(shaders) != 1:
            raise BridgeError("VALIDATION_ERROR", "Exactly one top-level Principled BSDF is required. Use edit_material_graph for other graphs.", status=409)
        bsdf = shaders[0]
        fields = {"base_color": "Base Color", "metallic": "Metallic", "roughness": "Roughness",
                  "specular_ior_level": "Specular IOR Level", "transmission_weight": "Transmission Weight",
                  "alpha": "Alpha", "emission_color": "Emission Color", "emission_strength": "Emission Strength"}
        actual_fields = {}
        def plan(owner, attr, value):
            changes.append((owner, attr, _snapshot(getattr(owner, attr)), value))
        for field, socket_name in fields.items():
            if field not in args:
                continue
            socket = bsdf.inputs.get(socket_name)
            if socket is None or not hasattr(socket, "default_value"):
                raise BridgeError("VALIDATION_ERROR", f"Missing shader input: {socket_name}", status=409)
            if socket.is_linked:
                raise BridgeError("VALIDATION_ERROR", f"Linked shader input: {socket_name}", status=409)
            value = args[field]
            if field == "emission_color":
                value = (*value, 1.0)
            plan(socket, "default_value", value)
            actual_fields[field] = (socket, 'default_value')
        for field, spec in principled_fields().items():
            if field not in args:
                continue
            value = args[field]
            identifier = spec["identifier"]
            if spec["target"] == "socket":
                owner = next((socket for socket in bsdf.inputs if socket.identifier == identifier), None)
                if owner is None or not hasattr(owner, "default_value") or owner.is_linked:
                    raise BridgeError("VALIDATION_ERROR", f"Missing or linked shader input: {identifier}", status=409)
                attr = "default_value"
                if spec["type"] == "RGBA":
                    value = (*value, 1)
            else:
                owner = bsdf if spec["target"] == "shader" else material
                attr = identifier
                if not hasattr(owner, attr):
                    raise BridgeError("VALIDATION_ERROR", f"Material field is unavailable: {field}", status=409)
            plan(owner, attr, value)
            actual_fields[field] = (owner, attr)
        if "base_color" in args or "alpha" in args:
            color = list(args.get("base_color", material.diffuse_color))
            if "alpha" in args:
                color[3] = args["alpha"]
            plan(material, "diffuse_color", color)
        if "blend_method" in args:
            mode = args["blend_method"]
            if hasattr(material, "surface_render_method"):
                mapping = {"blend": "BLENDED", "hashed": "DITHERED"}
                if mode not in mapping:
                    raise BridgeError("VALIDATION_ERROR", f"No equivalent surface render method for {mode}.", status=409)
                plan(material, "surface_render_method", mapping[mode])
            elif hasattr(material, "blend_method"):
                plan(material, "blend_method", mode.upper())
            else:
                raise BridgeError("VALIDATION_ERROR", "Material transparency mode unavailable.", status=409)
        for owner, attr, old, value in changes:
            attempted.append((owner, attr, old))
            setattr(owner, attr, value)
        for owner, attr, old, value in changes:
            if not _matches(getattr(owner, attr), value):
                raise BridgeError("BLENDER_CONTEXT_ERROR", f"Material write readback mismatch: {attr}", status=409)
        return {"material_name": material.name, "base_color": list(material.diffuse_color),
                "blend_method": getattr(material, "blend_method", None),
                "surface_render_method": getattr(material, "surface_render_method", None),
                "use_nodes": tree is not None, "created": created,
                "shader_name": bsdf.name,
                "shader_values": {f: _snapshot(getattr(owner, attr)) for f, (owner, attr) in actual_fields.items()}}
    except Exception as exc:
        try:
            if created and material is not None:
                bpy.data.materials.remove(material)
            else:
                failures = []
                for owner, attr, old in reversed(attempted):
                    try:
                        setattr(owner, attr, old)
                        if not _matches(getattr(owner, attr), old):
                            failures.append(attr)
                    except Exception:
                        failures.append(attr)
                if failures:
                    raise RuntimeError("Material rollback failed")
        except Exception as rollback:
            raise BridgeError("INTERNAL_ERROR", "Material rollback failed; inspect material before further writes.", status=500) from rollback
        if isinstance(exc, BridgeError):
            raise
        raise BridgeError("BLENDER_CONTEXT_ERROR", "Material write failed; changes rolled back.", status=409) from exc


def assign_material(args: dict[str, Any], _context: Any) -> dict[str, Any]:
    obj = _object(args["object_name"])
    from ..scene_scope import ensure_data_unshared, ensure_unshared

    ensure_unshared(obj, action="assign a material to")
    ensure_data_unshared(obj, action="assign a material to")
    if obj.type not in {"MESH", "CURVE", "SURFACE", "FONT", "META"}:
        raise BridgeError("INVALID_OBJECT_TYPE", "Object does not support material slots.", status=409)
    material = _material(args["material_name"])
    slot_index = args.get("slot_index")
    replace_existing = args.get("replace_existing", False)
    if slot_index is None:
        if replace_existing and obj.data.materials:
            obj.data.materials[0] = material
        else:
            obj.data.materials.append(material)
    else:
        while len(obj.data.materials) <= slot_index:
            obj.data.materials.append(None)
        if obj.data.materials[slot_index] is not None and not replace_existing:
            raise BridgeError("VALIDATION_ERROR", "Material slot is occupied and replace_existing is false.", status=409)
        obj.data.materials[slot_index] = material
    result = {"object_name": obj.name, "material_slots": material_slots(obj)}
    if material.node_tree and any(n.bl_idname == "ShaderNodeTexCoord" and n.outputs["UV"].is_linked
                                  for n in material.node_tree.nodes):
        from .texture_material import uv_warning
        result["warnings"] = uv_warning(obj)
    return result
