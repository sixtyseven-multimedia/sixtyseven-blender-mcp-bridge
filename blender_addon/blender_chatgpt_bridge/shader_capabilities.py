"""Read-only shader capability discovery."""

import math
from collections import Counter


SUPPORTED_INPUT_TYPES = frozenset({
    "ShaderNodeBsdfPrincipled",
    "ShaderNodeBsdfDiffuse",
    "ShaderNodeBsdfGlass",
    "ShaderNodeBsdfTransparent",
    "ShaderNodeBsdfRefraction",
    "ShaderNodeEmission",
    "ShaderNodeMixShader",
    "ShaderNodeMix",
    "ShaderNodeMath",
    "ShaderNodeVectorMath",
    "ShaderNodeTexNoise",
})

SUPPORTED_OUTPUTS = frozenset({
    ("ShaderNodeValue", "Value"),
    ("ShaderNodeRGB", "Color"),
})

VALUE_TYPES = frozenset({
    "FLOAT", "INTEGER", "BOOLEAN",
    "VECTOR", "COLOR", "STRING", "ENUM",
})


def registered_shader_types():
    import bpy

    result = []
    for name in sorted(dir(bpy.types)):
        if not name.startswith("ShaderNode"):
            continue
        cls = getattr(bpy.types, name)
        if not isinstance(cls, type):
            continue
        if not issubclass(cls, bpy.types.ShaderNode):
            continue
        if cls.is_registered_node_type():
            result.append(name)
    return result


def node_capability(node_type):
    return {
        "node_type": node_type,
        "registered": True,
        "input_write_supported": node_type in SUPPORTED_INPUT_TYPES,
        "output_write_supported": any(
            t == node_type for t, _ in SUPPORTED_OUTPUTS
        ),
    }


def finite_number(value):
    return (
        type(value) in (int, float)
        and math.isfinite(value)
    )


def value_type(socket, prop):
    kind = socket.type

    if kind == "SHADER":
        return "SHADER"

    if prop is None:
        return "UNSUPPORTED"

    rna = getattr(prop, "type", None)
    length = getattr(prop, "array_length", None)

    if kind == "VALUE" and rna == "FLOAT" and length == 0:
        return "FLOAT"
    if kind == "INT" and rna == "INT" and length == 0:
        return "INTEGER"
    if kind == "BOOLEAN" and rna == "BOOLEAN" and length == 0:
        return "BOOLEAN"
    if kind == "VECTOR" and rna == "FLOAT" and length == 3:
        return "VECTOR"
    if kind == "RGBA" and rna == "FLOAT" and length == 4:
        return "COLOR"
    if kind == "STRING" and rna == "STRING":
        return "STRING"
    if kind == "MENU" and rna == "ENUM":
        return "ENUM"

    return "UNSUPPORTED"


def read_value(socket, kind):
    if kind not in VALUE_TYPES:
        return False, None

    try:
        value = socket.default_value

        if kind == "FLOAT" and finite_number(value):
            return True, value
        if kind == "INTEGER" and type(value) is int:
            return True, value
        if kind == "BOOLEAN" and type(value) is bool:
            return True, value
        if kind in ("STRING", "ENUM"):
            # Match the JavaScript/Zod UTF-16 length contract.
            if isinstance(value, str) and (
                len(value)
                + sum(ord(char) > 0xFFFF for char in value)
                <= 4096
            ):
                return True, value
        if kind in ("VECTOR", "COLOR"):
            values = list(value)
            expected = 3 if kind == "VECTOR" else 4
            if len(values) == expected and all(
                finite_number(v) for v in values
            ):
                return True, values

    except (AttributeError, TypeError, ValueError, RuntimeError,
            OverflowError, ReferenceError):
        pass

    return False, None


def read_bounds(prop, kind):
    result = {
        "hard_min": None,
        "hard_max": None,
        "soft_min": None,
        "soft_max": None,
        "array_length": None,
    }

    if prop is None:
        return result

    result["array_length"] = getattr(prop, "array_length", None)

    if kind not in ("FLOAT", "INTEGER", "VECTOR", "COLOR"):
        return result

    for key in ("hard_min", "hard_max", "soft_min", "soft_max"):
        value = getattr(prop, key, None)
        if finite_number(value):
            result[key] = value

    return result


def bridge_support(node_type, direction, identifier, kind):
    if kind not in VALUE_TYPES:
        return False

    if direction == "INPUT":
        return node_type in SUPPORTED_INPUT_TYPES

    if direction == "OUTPUT":
        return (node_type, identifier) in SUPPORTED_OUTPUTS

    return False


def inspect_socket(material, node, socket, direction, counts):
    identifier = socket.identifier
    prop = socket.bl_rna.properties.get("default_value")
    kind = value_type(socket, prop)
    readable, value = read_value(socket, kind)

    supported = bridge_support(
        node.bl_idname, direction, identifier, kind
    )

    enabled = getattr(socket, "enabled", None)
    unavailable = getattr(socket, "is_unavailable", None)
    linked = getattr(socket, "is_linked", None)

    readonly = None
    if prop is not None:
        try:
            instance_readonly = socket.is_property_readonly(
                "default_value"
            )
            declared_readonly = getattr(prop, "is_readonly", None)

            if instance_readonly is True or declared_readonly is True:
                readonly = True
            elif instance_readonly is False and declared_readonly is False:
                readonly = False
        except (AttributeError, RuntimeError, TypeError,
                ValueError, ReferenceError):
            pass

    reason = None

    if not identifier or counts[identifier] != 1:
        reason = "AMBIGUOUS_IDENTIFIER"
    elif getattr(material, "is_editable", None) is not True:
        reason = "MATERIAL_NOT_EDITABLE"
    elif getattr(material.node_tree, "is_editable", None) is not True:
        reason = "NODE_TREE_NOT_EDITABLE"
    elif enabled is not True or unavailable is not False:
        reason = "SOCKET_UNAVAILABLE"
    elif linked is not False:
        reason = "SOCKET_LINKED_OR_UNKNOWN"
    elif prop is None:
        reason = "NO_DEFAULT_VALUE"
    elif readonly is not False:
        reason = "RNA_READONLY_OR_UNKNOWN"
    elif not supported:
        reason = "UNSUPPORTED_CAPABILITY"
    elif not readable:
        reason = "VALUE_NOT_READABLE"

    return {
        "identifier": identifier,
        "name": socket.name,
        "direction": direction,
        "socket_type": socket.type,
        "socket_class": socket.bl_idname,
        "rna_type": getattr(prop, "type", None),
        "value_type": kind,
        "value": value,
        "readable": readable,
        "constraints": read_bounds(prop, kind),
        "enabled": enabled,
        "unavailable": unavailable,
        "linked": linked,
        "rna_readonly": readonly,
        "write_supported": supported,
        "write_eligible": reason is None,
        "blocked_reason": reason,
    }


def inspect_node(material, node):
    result = []

    for direction, sockets in (
        ("INPUT", node.inputs),
        ("OUTPUT", node.outputs),
    ):
        counts = Counter(s.identifier for s in sockets)

        for socket in sockets:
            result.append(
                inspect_socket(
                    material, node, socket, direction, counts
                )
            )

    return result
